#!/usr/bin/env python3
"""Manually promote one verified staging release; never runs from GitHub Actions.

Production SSH identity and key path are read from local environment only.
See docs/MANUAL_PROMOTION.md. No production key is stored in this repository.
"""

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html.parser import HTMLParser
from pathlib import Path

try:
    from . import promotion_server, release_dispatcher
except ImportError:
    import promotion_server
    import release_dispatcher


REPOSITORY = promotion_server.REPOSITORY
WORKFLOW_PATH = promotion_server.WORKFLOW_PATH
STAGING_ORIGIN = promotion_server.STAGING_ORIGIN
PRODUCTION_ORIGIN = "https://olgabelkova.ru"
MAX_RESPONSE = 4 * 1024 * 1024
MAX_RESOURCE = 64 * 1024 * 1024


class ClientError(RuntimeError):
    pass


def fail(message):
    raise ClientError(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_bytes(url, limit, opener=None):
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "Accept-Encoding": "identity",
                                                  "Cache-Control": "no-cache, no-store", "User-Agent": "manual-site-promotion"})
    opener = opener or urllib.request.build_opener(NoRedirect()).open
    with opener(request, timeout=30) as response:
        if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
            fail("unexpected HTTPS response")
        data = response.read(limit + 1)
    if len(data) > limit:
        fail("HTTPS response exceeds limit")
    return data


def github_json(path, getter=get_bytes):
    if not path.startswith("/repos/" + REPOSITORY + "/"):
        fail("unexpected GitHub API path")
    return release_dispatcher.parse_json(getter("https://api.github.com" + path, MAX_RESPONSE))


def verify_github(evidence, get_json=github_json):
    """Check this exact push/attempt and both successful jobs, without a token."""
    marker = evidence["marker"]
    run_id, attempt, commit = marker["run_id"], marker["run_attempt"], marker["commit"]
    prefix = "/repos/" + REPOSITORY + "/actions"
    run = get_json(prefix + "/runs/" + run_id + "/attempts/" + attempt)
    # GitHub can append the workflow ref to its path, e.g. ".../ci.yml@develop".
    allowed_paths = {WORKFLOW_PATH, WORKFLOW_PATH + "@develop", WORKFLOW_PATH + "@refs/heads/develop"}
    if (not isinstance(run, dict) or run.get("id") != int(run_id) or run.get("run_attempt") != int(attempt)
            or run.get("head_sha") != commit or run.get("event") != "push" or run.get("head_branch") != "develop"
            or run.get("path") not in allowed_paths or run.get("status") != "completed" or run.get("conclusion") != "success"
            or run.get("repository", {}).get("full_name") != REPOSITORY
            or run.get("head_repository", {}).get("full_name") != REPOSITORY):
        fail("GitHub run identity or result does not match staging")
    reply = get_json(prefix + "/runs/" + run_id + "/attempts/" + attempt + "/jobs?per_page=100&page=1")
    if not isinstance(reply, dict) or type(reply.get("total_count")) is not int or not isinstance(reply.get("jobs"), list):
        fail("GitHub job list is invalid")
    jobs = reply["jobs"]
    if reply["total_count"] != len(jobs) or len(jobs) > 100:
        fail("GitHub job list is incomplete")
    for name in ("build-test", "deploy-staging"):
        selected = [job for job in jobs if isinstance(job, dict) and job.get("name") == name]
        if (len(selected) != 1 or selected[0].get("run_id") != int(run_id)
                or selected[0].get("head_sha") != commit or selected[0].get("status") != "completed"
                or selected[0].get("conclusion") != "success"):
            fail("required GitHub job did not succeed for this run")
    # Artifact metadata is checked if the public API exposes it. Its absence is
    # not proof of failure; this design explicitly trusts the staging controller.
    try:
        artifact = get_json(prefix + "/artifacts/" + str(evidence["artifact"]["id"]))
    except urllib.error.HTTPError as error:
        if error.code not in (401, 403, 404):
            raise
        return {"artifact_metadata": "unavailable"}
    item = evidence["artifact"]
    artifact_run = artifact.get("workflow_run", {}) if isinstance(artifact, dict) else {}
    if (not isinstance(artifact, dict) or artifact.get("id") != item["id"] or artifact.get("name") != item["name"]
            or artifact.get("digest") != item["digest"] or type(artifact.get("expired")) is not bool
            or artifact_run.get("id") != int(run_id) or artifact_run.get("head_sha") != commit):
        fail("GitHub artifact metadata does not match staging")
    return {"artifact_metadata": "verified"}


class AssetFinder(HTMLParser):
    def __init__(self):
        super().__init__(); self.paths = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        value = attrs.get("src") if tag == "script" else attrs.get("href") if tag == "link" and "stylesheet" in attrs.get("rel", "").split() else None
        if value:
            parsed = urllib.parse.urlsplit(value)
            if not parsed.scheme and not parsed.netloc and parsed.path.startswith("/_next/static/"):
                self.paths.add(parsed.path.lstrip("/"))


def verify_https(origin, evidence, getter=get_bytes):
    if origin not in (STAGING_ORIGIN, PRODUCTION_ORIGIN):
        fail("unexpected site origin")
    files = evidence["manifest"]["files"]
    probe = "?promotion_check=" + urllib.parse.quote(evidence["release_id"], safe="")
    def fetch(relative, expected):
        url = origin + "/" + urllib.parse.quote(relative, safe="/._-") + probe
        data = getter(url, MAX_RESOURCE)
        if hashlib.sha256(data).hexdigest() != expected:
            fail("HTTPS content differs from staging evidence")
        return data
    marker = fetch("deploy-version.json", files["deploy-version.json"])
    if release_dispatcher.parse_json(marker) != evidence["marker"]:
        fail("HTTPS release marker differs")
    html = fetch("", files["index.html"])
    parser = AssetFinder(); parser.feed(html.decode("utf-8"))
    if not parser.paths or not any(p.endswith(".js") for p in parser.paths) or not any(p.endswith(".css") for p in parser.paths):
        fail("cannot identify required site assets")
    for path in sorted(parser.paths):
        if path not in files:
            fail("HTML asset is absent from staging evidence")
    # Recheck the entire exported artifact through the live HTTPS origin. This
    # is mandatory even if staging was initially smoke-tested over HTTP.
    for path in sorted(files):
        if path not in ("index.html", "deploy-version.json"):
            fetch(path, files[path])
    fetch("index.html", files["index.html"])


def check_browser_prerequisites(commit, cwd):
    node = shutil.which("node")
    if not node or not (cwd / "node_modules" / "@playwright" / "test").is_dir():
        fail("local browser test dependencies are missing")
    def git(*args):
        result = subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20, check=False)
        if result.returncode:
            fail("cannot verify local browser test checkout")
        return result.stdout.decode("utf-8", errors="strict").strip()
    if git("rev-parse", "HEAD") != commit:
        fail("local browser tests do not match the staging commit")
    if git("status", "--porcelain", "--", "tests/e2e", "playwright.config.ts", "scripts/promotion_browser_smoke.mjs", "scripts/promotion_network_guard.mjs", "package.json", "package-lock.json"):
        fail("local browser test files have uncommitted changes")
    return node


def browser_smoke(node, cwd):
    names = ("PATH", "HOME", "USERPROFILE", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL", "SYSTEMROOT", "WINDIR", "CHROME_CHANNEL")
    environment = {key: os.environ[key] for key in names if key in os.environ}
    environment.update({"BASE_URL": PRODUCTION_ORIGIN + "/", "CI": "true"})
    result = subprocess.run([node, "scripts/promotion_browser_smoke.mjs"], cwd=cwd, env=environment, timeout=240, check=False)
    if result.returncode:
        fail("production browser smoke failed")


def require_local_private_key(key_path, repository_root):
    if not key_path.is_file():
        fail("production private key must be a local file")
    try:
        relative = key_path.relative_to(repository_root)
    except ValueError:
        return
    result = subprocess.run(["git", "check-ignore", "-q", "--", str(relative)], cwd=repository_root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False)
    if result.returncode != 0:
        fail("production private key must be outside Git or ignored")
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "--", str(relative)], cwd=repository_root,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False)
    if tracked.returncode != 1:
        fail("production private key must not be tracked")


def validate_service_result(result, request_values):
    if not isinstance(result, dict):
        fail("invalid promotion response")
    for field in ("staging_id", "promotion_id"):
        if field in request_values and result.get(field) != request_values[field]:
            fail("promotion response identity does not match request")
    return result


class Connection:
    def __init__(self, environment):
        if environment.get("GITHUB_ACTIONS"):
            fail("production promotion cannot run in GitHub Actions")
        required = ("PROMOTION_SSH_HOST", "PROMOTION_SSH_USER", "PROMOTION_SSH_KEY_PATH")
        if any(not environment.get(key) for key in required):
            fail("local production SSH settings are missing")
        host, user = environment[required[0]], environment[required[1]]
        if not re.fullmatch(r"[A-Za-z0-9._-]+", host) or any(c in user for c in "\r\n\x00"):
            fail("invalid production SSH settings")
        key_path = Path(environment[required[2]]).expanduser().resolve(strict=True)
        require_local_private_key(key_path, Path(__file__).resolve().parents[1])
        known_hosts = Path(environment.get("PROMOTION_KNOWN_HOSTS", str(Path.home() / ".ssh" / "known_hosts"))).expanduser().resolve(strict=True)
        import paramiko
        self.paramiko = paramiko
        self.host, self.user, self.known_hosts = host, user, known_hosts
        self.key = paramiko.Ed25519Key.from_private_key_file(str(key_path))
        self.client = None
        self._connect()

    def _connect(self):
        self.close()
        client = self.paramiko.SSHClient(); client.load_host_keys(str(self.known_hosts)); client.set_missing_host_key_policy(self.paramiko.RejectPolicy())
        try:
            client.connect(hostname=self.host, username=self.user, pkey=self.key, timeout=20, auth_timeout=20, banner_timeout=20,
                           allow_agent=False, look_for_keys=False)
            self.client = client
        except Exception:
            client.close()
            raise

    def _transport(self):
        if self.client is None or self.client.get_transport() is None or not self.client.get_transport().is_active():
            self._connect()
        return self.client.get_transport()

    def close(self):
        if self.client is not None:
            self.client.close(); self.client = None

    def request(self, operation, **values):
        payload = json.dumps({"op": operation, **values}, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(payload) > MAX_RESPONSE:
            fail("promotion request exceeds limit")
        channel = None
        try:
            channel = self._transport().open_session(timeout=30)
            channel.settimeout(30); channel.exec_command("promote-v1"); channel.sendall(payload); channel.shutdown_write()
            out, errors = bytearray(), bytearray(); deadline = time.monotonic() + 240
            while True:
                if channel.recv_ready(): out.extend(channel.recv(65536))
                if channel.recv_stderr_ready(): errors.extend(channel.recv_stderr(65536))
                if len(out) > MAX_RESPONSE or len(errors) > MAX_RESPONSE: fail("promotion response exceeds limit")
                if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready(): break
                if time.monotonic() >= deadline: fail("promotion response timed out")
                time.sleep(0.05)
            if channel.recv_exit_status() != 0: fail("promotion service rejected the operation")
            result = release_dispatcher.parse_json(bytes(out))
            if not isinstance(result, dict) or result.get("ok") is not True or not isinstance(result.get("result"), dict):
                fail("invalid promotion response")
            return validate_service_result(result["result"], values)
        except Exception:
            self.close()
            raise
        finally:
            if channel is not None:
                channel.close()


def recover(connection, promotion_id, report=print):
    try:
        state = connection.request("status", promotion_id=promotion_id)
        phase, layout = state.get("phase"), state.get("layout")
        if phase == "none":
            report("No production transaction was created.")
            return True
        if phase in ("prepared", "awaiting_verification", "rolled_back") and layout in ("old_live", "new_live"):
            if phase != "rolled_back" or layout != "old_live":
                connection.request("rollback", promotion_id=promotion_id)
            checked = connection.request("status", promotion_id=promotion_id)
            if checked.get("phase") != "rolled_back" or checked.get("layout") != "old_live":
                fail("rollback could not be confirmed")
            connection.request("cleanup", promotion_id=promotion_id)
            report("Previous production version restored.")
            return True
    except Exception:
        pass
    report("Production state requires manual inspection; retain all backups.")
    return False


@contextlib.contextmanager
def interrupt_guard(ignore=False):
    previous = {}
    def interrupted(_signum, _frame):
        fail("promotion interrupted")
    for kind in (signal.SIGINT, signal.SIGTERM):
        previous[kind] = signal.getsignal(kind)
        signal.signal(kind, signal.SIG_IGN if ignore else interrupted)
    try:
        yield
    finally:
        for kind, handler in previous.items():
            signal.signal(kind, handler)


def promote(connection, staging_id, node, cwd, verify_run=verify_github, verify_site=verify_https, run_browser=browser_smoke, report=print):
    promotion_server.valid_release_id(staging_id)
    inspected = connection.request("inspect", staging_id=staging_id)
    evidence = promotion_server.validate_evidence(inspected.get("evidence"), staging_id, release_dispatcher)
    evidence_hash = inspected.get("evidence_sha256")
    if not isinstance(evidence_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", evidence_hash):
        fail("invalid staging evidence digest")
    verify_run(evidence)
    verify_site(STAGING_ORIGIN, evidence)
    check_browser_prerequisites(evidence["marker"]["commit"], cwd)
    promotion_id = "p" + uuid.uuid4().hex
    attempted = False
    try:
        attempted = True
        prepared = connection.request("prepare", staging_id=staging_id, promotion_id=promotion_id, evidence_sha256=evidence_hash)
        if prepared.get("phase") != "prepared" or prepared.get("layout") != "old_live":
            fail("unexpected prepared production state")
        verify_site(STAGING_ORIGIN, evidence)
        active = connection.request("activate", promotion_id=promotion_id)
        if active.get("phase") != "awaiting_verification" or active.get("layout") != "new_live":
            fail("unexpected active production state")
        verify_site(PRODUCTION_ORIGIN, evidence)
        run_browser(node, cwd)
        confirmed = connection.request("finalize", promotion_id=promotion_id, verification_confirmed=True)
        if confirmed.get("phase") != "confirmed":
            fail("production verification was not confirmed")
        connection.request("cleanup", promotion_id=promotion_id)
        report("Production promotion verified and completed.")
    except BaseException:
        if attempted:
            with interrupt_guard(ignore=True):
                recover(connection, promotion_id, report=report)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--staging-id", required=True); args = parser.parse_args(argv)
    connection = None
    try:
        if os.environ.get("GITHUB_ACTIONS"):
            fail("production promotion cannot run in GitHub Actions")
        node = shutil.which("node")
        if not node:
            fail("Node.js is required for browser smoke tests")
        connection = Connection(os.environ)
        with interrupt_guard():
            promote(connection, args.staging_id, node, Path(__file__).resolve().parents[1])
        return 0
    except (ClientError, promotion_server.PromotionError, release_dispatcher.DispatchError) as error:
        print("Promotion failed: " + str(error), file=sys.stderr); return 1
    except Exception:
        print("Promotion failed: network, verification or local configuration error", file=sys.stderr); return 1
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    sys.exit(main())
