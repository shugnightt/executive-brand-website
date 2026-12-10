#!/usr/bin/env python3
"""Mark and release the CI artifact through a fixed SSH dispatcher.

Deployments must be enabled explicitly in GitHub; the credentials are supplied
in the job environment.  This client never sends a shell command containing
credentials, paths, or request data.  The server receives one JSON request on
stdin of the literal ``release-v1`` command.
"""

import argparse
import contextlib
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

try:
    from . import ftp_relay_client, ftp_stage
except ImportError:
    import ftp_relay_client
    import ftp_stage


MARKER = "deploy-version.json"
MAX_REPLY = 4 * 1024 * 1024
MAX_RESOURCE = 64 * 1024 * 1024


class ReleaseClientError(Exception):
    pass


class ReleaseInterrupted(ReleaseClientError):
    pass


class BrowserSmokeError(ReleaseClientError):
    pass


def fail(message):
    raise ReleaseClientError(message)


def run_identity(environment):
    commit = environment.get("GITHUB_SHA", "")
    run_id = environment.get("GITHUB_RUN_ID", "")
    attempt = environment.get("GITHUB_RUN_ATTEMPT", "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        fail("invalid GitHub commit identity")
    if not re.fullmatch(r"[0-9]{1,24}", run_id) or not re.fullmatch(r"[0-9]{1,12}", attempt):
        fail("invalid GitHub run identity")
    release_id = "r" + run_id + "a" + attempt
    ftp_stage.validate_release_id(release_id)
    return release_id, {"version": 1, "commit": commit, "run_id": run_id, "run_attempt": attempt}


def check_no_sensitive_artifacts(files):
    # Keep the preflight limits in sync with the server-side dispatcher.
    if not files or len(files) > 20000:
        fail("build has an unsupported number of files")
    for relative in files:
        parts = relative.lower().split("/")
        if len(relative) > 512 or len(parts) > 16 or any(len(part) > 128 for part in parts):
            fail("build contains a path unsupported by the dispatcher")
        if any(ftp_stage.private_component(part) for part in parts):
            fail("build contains a private or credential-like file")


def create_marker(build, environment):
    _release_id, marker = run_identity(environment)
    root, _directories, files = ftp_stage.scan_build(build)
    check_no_sensitive_artifacts(files)
    if MARKER in files or (root / MARKER).exists() or (root / MARKER).is_symlink():
        fail("build already contains a deployment marker")
    with (root / MARKER).open("x", encoding="utf-8", newline="\n") as output:
        json.dump(marker, output, sort_keys=True)
        output.write("\n")
    return marker


def verify_marker(build, environment):
    release_id, expected = run_identity(environment)
    marker = Path(build) / MARKER
    if marker.is_symlink() or not marker.is_file():
        fail("artifact deployment marker is missing")
    with marker.open(encoding="utf-8") as source:
        actual = json.load(source)
    if actual != expected:
        fail("artifact does not match this GitHub run")
    return release_id, expected


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_url(request, timeout=20):
    return urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout)


def require_current_develop(environment, opener=open_url):
    repository = environment.get("GITHUB_REPOSITORY", "")
    token = environment.get("DEPLOY_GITHUB_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) or not token:
        fail("GitHub branch check is not configured")
    request = urllib.request.Request(
        "https://api.github.com/repos/" + repository + "/git/ref/heads/develop",
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                 "User-Agent": "website-release-check"},
    )
    with opener(request) as response:
        data = response.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        fail("GitHub branch response is too large")
    result = json.loads(data)
    if result.get("object", {}).get("sha") != environment.get("GITHUB_SHA"):
        fail("a newer develop commit exists; this release was not activated")


def validate_site_url(value):
    parsed = urllib.parse.urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment):
        fail("site URL must be a canonical HTTPS origin")
    try:
        _port = parsed.port
    except ValueError:
        fail("site URL has an invalid port")
    return value.rstrip("/")


def fetch_resource(url, opener=open_url):
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache, no-store",
                                                  "Accept-Encoding": "identity",
                                                  "User-Agent": "website-release-check"})
    with opener(request) as response:
        if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
            fail("site returned an unexpected response")
        body = response.read(MAX_RESOURCE + 1)
    if len(body) > MAX_RESOURCE:
        fail("site response is too large")
    return body


class AssetFinder(HTMLParser):
    def __init__(self):
        super().__init__()
        self.javascript = []
        self.stylesheets = []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "script" and attributes.get("src"):
            self.javascript.append(attributes["src"])
        if tag == "link" and "stylesheet" in attributes.get("rel", "").split() and attributes.get("href"):
            self.stylesheets.append(attributes["href"])


def expected_assets(html, manifest):
    parser = AssetFinder()
    parser.feed(html.decode("utf-8"))
    selected = []
    seen = set()
    for candidates in (parser.javascript, parser.stylesheets):
        found = False
        for value in candidates:
            parsed = urllib.parse.urlsplit(value)
            if parsed.scheme or parsed.netloc or not parsed.path.startswith("/_next/static/"):
                continue
            relative = parsed.path.lstrip("/")
            if any(not ftp_stage.valid_component(part) for part in relative.split("/")):
                fail("artifact references an unsafe static path")
            if relative not in manifest["files"]:
                fail("artifact references a missing static file")
            found = True
            if relative not in seen:
                selected.append(relative)
                seen.add(relative)
        if not found:
            fail("artifact has no verifiable JavaScript or stylesheet")
    return selected


def smoke_site(build, manifest, marker, site_url, release_id, fetcher=fetch_resource):
    site = validate_site_url(site_url)
    files = manifest.get("files", {})
    html = (Path(build) / "index.html").read_bytes()
    if hashlib.sha256(html).hexdigest() != files.get("index.html"):
        fail("local artifact changed before site verification")
    assets = expected_assets(html, manifest)
    probe = urllib.parse.urlencode({"release_probe": release_id})

    def verify(path, expected):
        url = site + "/" + urllib.parse.quote(path, safe="/._-") + "?" + probe
        if hashlib.sha256(fetcher(url)).hexdigest() != expected:
            fail("published content does not match the release artifact")

    marker_bytes = fetcher(site + "/" + MARKER + "?" + probe)
    if (hashlib.sha256(marker_bytes).hexdigest() != files.get(MARKER)
            or json.loads(marker_bytes) != marker):
        fail("published release marker does not match this run")
    verify("", files["index.html"])
    for asset in assets:
        verify(asset, files[asset])


def browser_environment(site_url, environment):
    """Pass only the process settings needed by npm and Playwright."""
    allowed = ("PATH", "HOME", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL", "SYSTEMROOT", "WINDIR")
    result = {key: environment[key] for key in allowed if key in environment}
    result["BASE_URL"] = validate_site_url(site_url) + "/"
    result["CI"] = "true"
    return result


def stop_browser_process(process):
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=2)
    except Exception:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait(timeout=2)
        except Exception:
            pass


def browser_smoke(site_url, environment=None):
    """Run the existing Playwright suites without passing deployment secrets."""
    child_env = browser_environment(site_url, os.environ if environment is None else environment)
    process = subprocess.Popen(["npm", "run", "test:e2e"], env=child_env,
                               start_new_session=(os.name == "posix"))
    try:
        code = process.wait(timeout=180)
    except subprocess.TimeoutExpired as error:
        stop_browser_process(process)
        raise BrowserSmokeError("production browser smoke timed out") from error
    except BaseException:
        stop_browser_process(process)
        raise
    if code != 0:
        raise BrowserSmokeError("production browser smoke failed")


@contextlib.contextmanager
def ftp_factory(settings):
    """Use a forced-command relay, with no SSH port forwarding."""
    ssh = ftp = None
    try:
        ssh = ftp_stage.connect_ssh(settings)
        ftp = ftp_relay_client.RelayFTP(ssh.get_transport())
        ftp.login(settings["DEPLOY_FTP_USER"], settings["DEPLOY_FTP_PASSWORD"])
        yield ftp
    finally:
        if ftp is not None:
            try:
                ftp.close()
            except Exception:
                pass
        if ssh is not None:
            try:
                ssh.close()
            except Exception:
                pass


class Dispatcher:
    def __init__(self, settings):
        self.settings = settings
        self.ssh = None

    def close(self):
        if self.ssh is not None:
            try:
                self.ssh.close()
            except Exception:
                pass
            self.ssh = None

    def _transport(self):
        if self.ssh is None or self.ssh.get_transport() is None or not self.ssh.get_transport().is_active():
            self.close()
            self.ssh = ftp_stage.connect_ssh(self.settings)
        return self.ssh.get_transport()

    def request(self, operation, release_id, **fields):
        ftp_stage.validate_release_id(release_id)
        payload = json.dumps({"op": operation, "id": release_id, **fields},
                             sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(payload) > MAX_REPLY:
            fail("dispatcher request is too large")
        channel = None
        try:
            channel = self._transport().open_session(timeout=30)
            channel.settimeout(30)
            channel.exec_command("release-v1")
            channel.sendall(payload)
            channel.shutdown_write()
            stdout = bytearray()
            stderr_size = 0
            deadline = time.monotonic() + 180
            while True:
                if channel.recv_ready():
                    stdout.extend(channel.recv(65536))
                if channel.recv_stderr_ready():
                    stderr_size += len(channel.recv_stderr(65536))
                if len(stdout) > MAX_REPLY or stderr_size > MAX_REPLY:
                    fail("dispatcher response is too large")
                if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
                    break
                if time.monotonic() >= deadline:
                    fail("dispatcher request timed out")
                time.sleep(0.05)
            if channel.recv_exit_status() != 0:
                fail("dispatcher rejected the release operation")
            reply = json.loads(stdout)
            if (not isinstance(reply, dict) or reply.get("ok") is not True
                    or not isinstance(reply.get("result"), dict)
                    or reply["result"].get("id") != release_id):
                fail("invalid dispatcher response")
            return reply["result"]
        except Exception:
            self.close()
            raise
        finally:
            if channel is not None:
                channel.close()


def log(message):
    print(message, flush=True)


def recover_release(dispatcher, release_id, sleeper=time.sleep, report=log):
    """Inspect state before rollback; never undo another release or guess state."""
    state = None
    for attempt in range(3):
        try:
            state = dispatcher.request("status", release_id)
            break
        except Exception:
            if attempt < 2:
                sleeper(2)
    if state is None:
        report("Release state is unknown; inspect the server before another deployment.")
        return False
    phase, layout = state.get("phase"), state.get("layout")
    if phase == "none":
        try:
            dispatcher.request("cleanup", release_id)
            report("No active transaction remains; its registered staging was cleaned up.")
            return True
        except Exception:
            report("No active transaction was found; staging cleanup could not be confirmed.")
            return False
    if phase == "orphaned":
        report("Preparation was interrupted; retain the candidate and inspect the server.")
        return False
    if phase in ("prepared", "awaiting_verification", "rolled_back") and layout in ("old_live", "new_live"):
        try:
            if phase != "rolled_back" or layout != "old_live":
                dispatcher.request("rollback", release_id)
            confirmed = dispatcher.request("status", release_id)
            if confirmed.get("phase") != "rolled_back" or confirmed.get("layout") != "old_live":
                raise ReleaseClientError("rollback was not confirmed")
            dispatcher.request("cleanup", release_id)
            report("Previous version restored and verified on the server.")
            return True
        except Exception:
            report("Rollback could not be confirmed; inspect the server before another deployment.")
            return False
    report("Release may be finalizing or already confirmed; inspect the server before another deployment.")
    return False


@contextlib.contextmanager
def interruption_handlers():
    previous = {}

    def interrupt(_signum, _frame):
        raise ReleaseInterrupted("release interrupted")

    for kind in (signal.SIGINT, signal.SIGTERM):
        previous[kind] = signal.getsignal(kind)
        signal.signal(kind, interrupt)
    try:
        yield
    finally:
        for kind, handler in previous.items():
            signal.signal(kind, handler)


@contextlib.contextmanager
def ignore_interruptions():
    previous = {}
    for kind in (signal.SIGINT, signal.SIGTERM):
        previous[kind] = signal.getsignal(kind)
        signal.signal(kind, signal.SIG_IGN)
    try:
        yield
    finally:
        for kind, handler in previous.items():
            signal.signal(kind, handler)


def perform_release(dispatcher, release_id, manifest, branch_check, smoke, report=log, sleeper=time.sleep,
                    browser_check=None):
    attempted_registration = False
    try:
        # A lost manifest response can still mean the server registered it.
        attempted_registration = True
        dispatcher.request("manifest", release_id, manifest=manifest)
        prepared = dispatcher.request("prepare", release_id)
        if prepared.get("phase") != "prepared" or prepared.get("layout") != "old_live":
            fail("unexpected prepared release state")
        branch_check()
        report("Verified release is ready; activating it atomically.")
        activated = dispatcher.request("activate", release_id)
        if activated.get("phase") != "awaiting_verification" or activated.get("layout") != "new_live":
            fail("unexpected active release state")
        for attempt in range(3):
            try:
                smoke()
                break
            except Exception:
                if attempt == 2:
                    raise
                sleeper(2)
        report("HTTPS marker, page and static assets match the artifact.")
        if browser_check is not None:
            report("Running browser smoke tests against the published HTTPS site.")
            browser_check()
            report("Published site passed the browser smoke tests.")
        finalized = dispatcher.request("finalize", release_id, verification_confirmed=True)
        if finalized.get("phase") != "confirmed":
            fail("release finalization was not confirmed")
        dispatcher.request("cleanup", release_id)
        report("Release confirmed and transaction cleaned up.")
    except BaseException:
        if attempted_registration:
            with ignore_interruptions():
                recover_release(dispatcher, release_id, sleeper=sleeper, report=report)
        raise


def deploy(build, environment, stage_factory=ftp_factory, dispatcher_factory=Dispatcher,
           branch_check=None, smoke=None, report=log, browser_check=None):
    with interruption_handlers():
        _deploy(build, environment, stage_factory, dispatcher_factory, branch_check, smoke, report, browser_check)


def _deploy(build, environment, stage_factory, dispatcher_factory, branch_check, smoke, report, browser_check):
    release_id, marker = verify_marker(build, environment)
    _root, _directories, source_files = ftp_stage.scan_build(build)
    check_no_sensitive_artifacts(source_files)
    if branch_check is None:
        branch_check = lambda: require_current_develop(environment)
    branch_check()
    settings = ftp_stage.read_settings(environment)
    control_key = environment.get("DEPLOY_CONTROL_SSH_PRIVATE_KEY")
    if not control_key:
        fail("dispatcher SSH key is missing")
    control_settings = dict(settings)
    control_settings["DEPLOY_SSH_PRIVATE_KEY"] = control_key
    control_settings["DEPLOY_SSH_KEY_PASSPHRASE"] = environment.get("DEPLOY_CONTROL_SSH_KEY_PASSPHRASE") or None
    site_url = validate_site_url(environment.get("DEPLOY_SITE_URL", ""))
    with tempfile.TemporaryDirectory(prefix="website-release-") as temp:
        manifest_path = Path(temp) / "manifest.json"
        report("Uploading the artifact to a new staging directory.")
        with stage_factory(settings) as ftp:
            result = ftp_stage.stage_build(build, manifest_path, release_id, ftp)
        if result["stage_id"] != release_id:
            fail("invalid staging result")
        with manifest_path.open(encoding="utf-8") as source:
            manifest = json.load(source)
        check_no_sensitive_artifacts(manifest["files"])
        if smoke is None:
            smoke = lambda: smoke_site(build, manifest, marker, site_url, release_id)
        if browser_check is None:
            browser_check = lambda: browser_smoke(site_url, environment)
        dispatcher = dispatcher_factory(control_settings)
        try:
            perform_release(dispatcher, release_id, manifest, branch_check, smoke, report=report,
                            browser_check=browser_check)
        finally:
            dispatcher.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("mark", "deploy"))
    parser.add_argument("--build", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "mark":
            create_marker(args.build, os.environ)
        else:
            deploy(args.build, os.environ)
        return 0
    except (ReleaseClientError, ftp_stage.StageError) as error:
        print("Release failed: " + str(error), file=sys.stderr)
        return 1
    except Exception:
        # SSH/HTTP exceptions and server replies may contain sensitive data.
        print("Release failed: connection, verification or local file error", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
