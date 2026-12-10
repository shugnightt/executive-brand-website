import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from scripts import ftp_relay_client, ftp_stage, release_client, release_dispatcher, release_transaction


IDENTITY = {
    "GITHUB_SHA": "a" * 40,
    "GITHUB_RUN_ID": "123",
    "GITHUB_RUN_ATTEMPT": "2",
    "GITHUB_REPOSITORY": "owner/repository",
    "DEPLOY_GITHUB_TOKEN": "private-test-token",
}


class FakeDispatcher:
    def __init__(self):
        self.calls = []
        self.phase = "none"
        self.layout = "none"
        self.fail_after = set()
        self.fail_finalize_in_progress = False
        self.closed = False

    def request(self, operation, release_id, **fields):
        self.calls.append(operation)
        if operation == "prepare":
            self.phase, self.layout = "prepared", "old_live"
        elif operation == "activate":
            self.phase, self.layout = "awaiting_verification", "new_live"
        elif operation == "rollback":
            self.phase, self.layout = "rolled_back", "old_live"
        elif operation == "finalize":
            if fields.get("verification_confirmed") is not True:
                raise AssertionError("finalize requires verification")
            if self.fail_finalize_in_progress:
                self.phase, self.layout = "finalizing", "new_live"
                raise RuntimeError("lost finalize response")
            self.phase, self.layout = "confirmed", "confirmed"
        elif operation == "cleanup":
            self.phase, self.layout = "none", "none"
        result = {"id": release_id, "phase": self.phase, "layout": self.layout}
        if operation in self.fail_after:
            self.fail_after.remove(operation)
            raise RuntimeError("response was lost")
        return result

    def close(self):
        self.closed = True


class DummyFTP:
    def __init__(self):
        self.dirs = set()
        self.files = {}

    def mkdir(self, remote):
        if remote in self.dirs:
            raise RuntimeError("exists")
        self.dirs.add(remote)

    def store(self, remote, source):
        self.files[remote] = source.read()
        return hashlib.sha256(self.files[remote]).hexdigest()

    def digest(self, remote):
        return hashlib.sha256(self.files[remote]).hexdigest()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.build = self.root / "out"
        self.build.mkdir()
        (self.build / "_next" / "static").mkdir(parents=True)
        self.html = (b'<link rel="stylesheet" href="/_next/static/main.css">'
                     b'<script src="/_next/static/app.js"></script>'
                     b'<script src="/_next/static/extra.js"></script><main>Page</main>')
        (self.build / "index.html").write_bytes(self.html)
        (self.build / "_next" / "static" / "main.css").write_bytes(b"body{color:black}")
        (self.build / "_next" / "static" / "app.js").write_bytes(b"void 0;")
        (self.build / "_next" / "static" / "extra.js").write_bytes(b"void 1;")
        self.dispatcher = FakeDispatcher()

    def marked_manifest(self):
        marker = release_client.create_marker(self.build, IDENTITY)
        _root, _dirs, files = ftp_stage.scan_build(self.build)
        return marker, {"version": 1, "files": files}

    def test_marker_identifies_the_exact_run_and_refuses_overwrite(self):
        expected = release_client.create_marker(self.build, IDENTITY)
        release_id, actual = release_client.verify_marker(self.build, IDENTITY)
        self.assertEqual(release_id, "r123a2")
        self.assertEqual(actual, expected)
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.create_marker(self.build, IDENTITY)
        other = dict(IDENTITY, GITHUB_RUN_ATTEMPT="3")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.verify_marker(self.build, other)

    def test_marker_refuses_private_export_files(self):
        (self.build / ".env.secrets").write_text("private", encoding="utf-8")
        with self.assertRaises((release_client.ReleaseClientError, ftp_stage.StageError)):
            release_client.create_marker(self.build, IDENTITY)
        self.assertFalse((self.build / release_client.MARKER).exists())

    def test_marker_refuses_local_cv(self):
        (self.build / "olga-belkova-cv.pdf").write_bytes(b"private")
        with self.assertRaises((release_client.ReleaseClientError, ftp_stage.StageError)):
            release_client.create_marker(self.build, IDENTITY)

    def test_artifact_preflight_observes_dispatcher_path_limits(self):
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.check_no_sensitive_artifacts({"x" * 129: "a" * 64})
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.check_no_sensitive_artifacts({"/".join(["x"] * 17): "a" * 64})

    def test_success_only_finalizes_after_smoke_check(self):
        events = []
        release_client.perform_release(self.dispatcher, "r123a2", {"files": {}},
                                       lambda: events.append("branch"), lambda: events.append("smoke"),
                                       report=events.append, sleeper=lambda _: None)
        self.assertEqual(self.dispatcher.calls, ["manifest", "prepare", "activate", "finalize", "cleanup"])
        self.assertLess(events.index("smoke"), events.index("HTTPS marker, page and static assets match the artifact."))
        self.assertEqual(self.dispatcher.phase, "none")

    def test_browser_smoke_failure_rolls_back_before_finalize(self):
        def browser_failure():
            raise release_client.BrowserSmokeError("browser test failed")

        with self.assertRaises(release_client.BrowserSmokeError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                           lambda: None, report=lambda _: None, sleeper=lambda _: None,
                                           browser_check=browser_failure)
        self.assertIn("rollback", self.dispatcher.calls)
        self.assertNotIn("finalize", self.dispatcher.calls)

    def test_failed_smoke_rolls_back_without_finalizing(self):
        def broken():
            raise release_client.ReleaseClientError("wrong release")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None, broken,
                                           report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual(self.dispatcher.calls,
                         ["manifest", "prepare", "activate", "status", "rollback", "status", "cleanup"])
        self.assertNotIn("finalize", self.dispatcher.calls)

    def test_lost_activation_response_checks_state_then_rolls_back(self):
        self.dispatcher.fail_after.add("activate")
        with self.assertRaises(RuntimeError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                           lambda: None, report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual(self.dispatcher.calls,
                         ["manifest", "prepare", "activate", "status", "rollback", "status", "cleanup"])

    def test_lost_prepare_response_cleans_up_prepared_transaction(self):
        self.dispatcher.fail_after.add("prepare")
        with self.assertRaises(RuntimeError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                           lambda: None, report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual(self.dispatcher.calls, ["manifest", "prepare", "status", "rollback", "status", "cleanup"])

    def test_lost_manifest_response_cleans_registered_staging_without_rollback(self):
        self.dispatcher.fail_after.add("manifest")
        with self.assertRaises(RuntimeError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                           lambda: None, report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual(self.dispatcher.calls, ["manifest", "status", "cleanup"])

    def test_stale_branch_is_not_activated(self):
        def stale():
            raise release_client.ReleaseClientError("newer commit")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, stale, lambda: None,
                                           report=lambda _: None, sleeper=lambda _: None)
        self.assertNotIn("activate", self.dispatcher.calls)
        self.assertIn("rollback", self.dispatcher.calls)

    def test_finalization_in_progress_is_not_rolled_back(self):
        self.dispatcher.fail_finalize_in_progress = True
        reports = []
        with self.assertRaises(RuntimeError):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                           lambda: None, report=reports.append, sleeper=lambda _: None)
        self.assertEqual(self.dispatcher.phase, "finalizing")
        self.assertNotIn("rollback", self.dispatcher.calls)
        self.assertIn("inspect the server", reports[-1])

    def test_interrupt_after_activation_attempts_rollback(self):
        def interrupted():
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                           interrupted, report=lambda _: None, sleeper=lambda _: None)
        self.assertIn("rollback", self.dispatcher.calls)

    def test_transient_smoke_error_is_retried_before_finalizing(self):
        attempts = []

        def sometimes_unready():
            attempts.append(True)
            if len(attempts) < 3:
                raise RuntimeError("not ready")

        release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                       sometimes_unready, report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual(len(attempts), 3)
        self.assertIn("finalize", self.dispatcher.calls)

    def test_unknown_status_never_triggers_a_blind_rollback(self):
        self.dispatcher.request = mock.Mock(side_effect=RuntimeError("no connection"))
        reports = []
        recovered = release_client.recover_release(self.dispatcher, "r123a2", sleeper=lambda _: None,
                                                    report=reports.append)
        self.assertFalse(recovered)
        self.assertEqual([call.args[0] for call in self.dispatcher.request.call_args_list], ["status"] * 3)
        self.assertIn("unknown", reports[-1])

    def test_interrupted_prepare_without_state_is_retained_for_inspection(self):
        self.dispatcher.phase, self.dispatcher.layout = "orphaned", "unknown"
        reports = []
        recovered = release_client.recover_release(self.dispatcher, "r123a2", sleeper=lambda _: None,
                                                    report=reports.append)
        self.assertFalse(recovered)
        self.assertEqual(self.dispatcher.calls, ["status"])
        self.assertIn("retain the candidate", reports[-1])

    def test_smoke_checks_marker_html_javascript_and_stylesheet(self):
        marker, manifest = self.marked_manifest()
        content = {
            "/": self.html,
            "/" + release_client.MARKER: (self.build / release_client.MARKER).read_bytes(),
            "/_next/static/app.js": (self.build / "_next" / "static" / "app.js").read_bytes(),
            "/_next/static/extra.js": (self.build / "_next" / "static" / "extra.js").read_bytes(),
            "/_next/static/main.css": (self.build / "_next" / "static" / "main.css").read_bytes(),
        }
        requested = []

        def fetch(url):
            parsed = urllib.parse.urlsplit(url)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.query, "release_probe=r123a2")
            requested.append(parsed.path)
            return content[parsed.path]

        release_client.smoke_site(self.build, manifest, marker, "https://example.test/", "r123a2", fetch)
        self.assertEqual(set(requested), set(content))
        content["/_next/static/extra.js"] = b"missing or stale asset"
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.smoke_site(self.build, manifest, marker, "https://example.test", "r123a2", fetch)
        content["/_next/static/extra.js"] = (self.build / "_next" / "static" / "extra.js").read_bytes()
        content["/"] = b"old version"
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.smoke_site(self.build, manifest, marker, "https://example.test", "r123a2", fetch)

    def test_smoke_refuses_changed_local_artifact_and_insecure_url(self):
        marker, manifest = self.marked_manifest()
        (self.build / "index.html").write_bytes(b"changed")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.smoke_site(self.build, manifest, marker, "https://example.test", "r123a2", lambda _: b"")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.validate_site_url("http://example.test")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.validate_site_url("https://user:password@example.test")

    def test_branch_check_uses_github_api_and_refuses_stale_sha(self):
        seen = []

        def opener(request):
            seen.append(request)
            return io.BytesIO(json.dumps({"object": {"sha": "b" * 40}}).encode())

        with self.assertRaises(release_client.ReleaseClientError):
            release_client.require_current_develop(IDENTITY, opener)
        self.assertEqual(seen[0].full_url, "https://api.github.com/repos/owner/repository/git/ref/heads/develop")
        self.assertNotIn(IDENTITY["DEPLOY_GITHUB_TOKEN"], seen[0].full_url)

    def test_end_to_end_orchestration_with_injected_offline_ftp(self):
        release_client.create_marker(self.build, IDENTITY)
        ftp = DummyFTP()
        dispatcher = self.dispatcher
        environment = dict(IDENTITY, DEPLOY_SSH_HOST="host.example", DEPLOY_SSH_USER="user",
                           DEPLOY_SSH_PRIVATE_KEY="ftp-key", DEPLOY_SSH_HOST_KEY="ssh-ed25519 AA==",
                           DEPLOY_FTP_USER="ftp-user", DEPLOY_FTP_PASSWORD="private-password",
                           DEPLOY_CONTROL_SSH_PRIVATE_KEY="control-key", DEPLOY_SITE_URL="https://example.test")
        branches, smokes, browsers, reports = [], [], [], []

        @contextlib.contextmanager
        def stage_factory(settings):
            self.assertEqual(settings["DEPLOY_SSH_PRIVATE_KEY"], "ftp-key")
            yield ftp

        def dispatcher_factory(settings):
            self.assertEqual(settings["DEPLOY_SSH_PRIVATE_KEY"], "control-key")
            return dispatcher

        release_client.deploy(self.build, environment, stage_factory, dispatcher_factory,
                              lambda: branches.append("checked"), lambda: smokes.append("checked"), reports.append,
                              browser_check=lambda: browsers.append("checked"))
        self.assertEqual(len(branches), 2)
        self.assertEqual(smokes, ["checked"])
        self.assertEqual(browsers, ["checked"])
        self.assertIn(".deploy-stage-r123a2/index.html", ftp.files)
        self.assertTrue(dispatcher.closed)
        self.assertNotIn("private-password", " ".join(reports))

    def test_private_artifact_is_refused_before_network_or_ftp(self):
        release_client.create_marker(self.build, IDENTITY)
        (self.build / ".env.secrets").write_text("private", encoding="utf-8")
        branch_check = mock.Mock()
        stage_factory = mock.Mock()
        with self.assertRaises((release_client.ReleaseClientError, ftp_stage.StageError)):
            release_client.deploy(self.build, IDENTITY, stage_factory=stage_factory, branch_check=branch_check)
        branch_check.assert_not_called()
        stage_factory.assert_not_called()


class BrowserSmokeTests(unittest.TestCase):
    def test_child_receives_only_allowlisted_environment(self):
        environment = {"PATH": "fake-path", "HOME": "fake-home", "DEPLOY_FTP_PASSWORD": "private",
                       "GITHUB_TOKEN": "private-token", "DEPLOY_CONTROL_SSH_PRIVATE_KEY": "private-key",
                       "GITHUB_SHA": "a" * 40, "NODE_OPTIONS": "unsafe"}
        process = mock.Mock()
        process.wait.return_value = 0
        with mock.patch.object(release_client.subprocess, "Popen", return_value=process) as popen:
            release_client.browser_smoke("https://example.test", environment)
        self.assertEqual(popen.call_args.args[0], ["npm", "run", "test:e2e"])
        passed = popen.call_args.kwargs["env"]
        self.assertEqual(passed, {"PATH": "fake-path", "HOME": "fake-home",
                                  "BASE_URL": "https://example.test/", "CI": "true"})
        process.wait.assert_called_once_with(timeout=180)

    def test_browser_timeout_stops_process_and_fails(self):
        process = mock.Mock()
        process.wait.side_effect = subprocess.TimeoutExpired("npm", 180)
        with mock.patch.object(release_client.subprocess, "Popen", return_value=process), \
             mock.patch.object(release_client, "stop_browser_process") as stop:
            with self.assertRaises(release_client.BrowserSmokeError):
                release_client.browser_smoke("https://example.test", {"PATH": "fake-path"})
        stop.assert_called_once_with(process)

    def test_browser_nonzero_exit_fails_the_release_check(self):
        process = mock.Mock()
        process.wait.return_value = 1
        with mock.patch.object(release_client.subprocess, "Popen", return_value=process):
            with self.assertRaises(release_client.BrowserSmokeError):
                release_client.browser_smoke("https://example.test", {"PATH": "fake-path"})

    def test_interrupt_stops_browser_before_rollback_can_start(self):
        process = mock.Mock()
        process.wait.side_effect = release_client.ReleaseInterrupted("cancelled")
        with mock.patch.object(release_client.subprocess, "Popen", return_value=process), \
             mock.patch.object(release_client, "stop_browser_process") as stop:
            with self.assertRaises(release_client.ReleaseInterrupted):
                release_client.browser_smoke("https://example.test", {"PATH": "fake-path"})
        stop.assert_called_once_with(process)


class RelayFactoryTests(unittest.TestCase):
    def test_default_factory_uses_only_fixed_command_relay(self):
        ssh, transport, relay = mock.Mock(), mock.Mock(), mock.Mock()
        ssh.get_transport.return_value = transport
        settings = {"DEPLOY_FTP_USER": "user", "DEPLOY_FTP_PASSWORD": "private"}
        with mock.patch.object(ftp_stage, "connect_ssh", return_value=ssh), \
             mock.patch.object(ftp_relay_client, "RelayFTP", return_value=relay) as relay_type, \
             mock.patch.object(ftp_stage, "TunnelFTP") as tunnel_type:
            with release_client.ftp_factory(settings) as ftp:
                self.assertIs(ftp, relay)
            relay_type.assert_called_once_with(transport)
            tunnel_type.assert_not_called()
        relay.login.assert_called_once_with("user", "private")
        relay.close.assert_called_once()
        ssh.close.assert_called_once()

    def test_relay_and_ssh_close_when_login_fails(self):
        ssh, relay = mock.Mock(), mock.Mock()
        relay.login.side_effect = RuntimeError("rejected")
        settings = {"DEPLOY_FTP_USER": "user", "DEPLOY_FTP_PASSWORD": "private"}
        with mock.patch.object(ftp_stage, "connect_ssh", return_value=ssh), \
             mock.patch.object(ftp_relay_client, "RelayFTP", return_value=relay):
            with self.assertRaises(RuntimeError):
                with release_client.ftp_factory(settings):
                    self.fail("login must succeed before staging")
        relay.close.assert_called_once()
        ssh.close.assert_called_once()

class OfflineComponentIntegrationTests(unittest.TestCase):
    """Real client, dispatcher and release transaction; exchange is a test fake."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.site = self.root / "site"
        self.control = self.root / "control"
        self.public = self.site / "public_html"
        self.public.mkdir(parents=True)
        self.control.mkdir(mode=0o700)
        (self.public / "index.html").write_bytes(b"old page")
        (self.public / "_next" / "static").mkdir(parents=True)
        (self.public / "_next" / "static" / "old.js").write_bytes(b"old asset")
        (self.public / ".well-known").mkdir()
        (self.public / ".well-known" / "token").write_bytes(b"keep")
        self.stage = self.site / ".deploy-stage-r123a2"
        self.stage.mkdir()
        (self.stage / "index.html").write_bytes(b"new page")
        (self.stage / "deploy-version.json").write_bytes(b"{}")
        (self.stage / "_next" / "static").mkdir(parents=True)
        (self.stage / "_next" / "static" / "new.js").write_bytes(b"new asset")
        policy = {"managed_roots": ["index.html", "_next", "deploy-version.json"],
                  "static_passthrough_roots": [".well-known"], "retained_paths": ["_next/static"]}
        (self.control / "release-policy.json").write_text(json.dumps(policy), encoding="utf-8")
        files = {path.relative_to(self.stage).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in self.stage.rglob("*") if path.is_file()}
        self.manifest = {"version": 1, "files": files}

        @contextlib.contextmanager
        def fake_lock(_control):
            yield

        def fake_exchange(left, right):
            temp = left.parent / ".test-exchange"
            left.rename(temp)
            right.rename(left)
            temp.rename(right)

        def fake_publish(source, target):
            with target.open("xb") as output:
                output.write(source.read_bytes())

        def fake_remove(site, release_id):
            stage = site / (".deploy-stage-" + release_id)
            if stage.exists():
                shutil.rmtree(stage)

        server = release_dispatcher.Dispatcher(
            self.site, self.control,
            lambda site, control: release_transaction.Release(site, control, fake_exchange, fake_lock),
            fake_lock, fake_publish, fake_remove,
        )

        class Adapter:
            def request(_self, operation, release_id, **fields):
                return server.dispatch({"op": operation, "id": release_id, **fields})

        self.dispatcher = Adapter()

    def test_components_confirm_release_and_clean_up_staging(self):
        def smoke():
            self.assertEqual((self.public / "index.html").read_bytes(), b"new page")
            self.assertEqual((self.public / "_next" / "static" / "old.js").read_bytes(), b"old asset")

        release_client.perform_release(self.dispatcher, "r123a2", self.manifest, lambda: None, smoke,
                                       report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual((self.public / "index.html").read_bytes(), b"new page")
        self.assertEqual((self.public / ".well-known" / "token").read_bytes(), b"keep")
        self.assertFalse(self.stage.exists())
        self.assertFalse((self.control / "artifact-manifest-r123a2.json").exists())
        self.assertFalse((self.control / "release-state.json").exists())

    def test_components_rollback_failed_smoke_and_restore_old_site(self):
        def fail_smoke():
            raise release_client.ReleaseClientError("verification failed")

        with self.assertRaises(release_client.ReleaseClientError):
            release_client.perform_release(self.dispatcher, "r123a2", self.manifest, lambda: None, fail_smoke,
                                           report=lambda _: None, sleeper=lambda _: None)
        self.assertEqual((self.public / "index.html").read_bytes(), b"old page")
        self.assertEqual((self.public / "_next" / "static" / "old.js").read_bytes(), b"old asset")
        self.assertFalse(self.stage.exists())
        self.assertFalse((self.control / "release-state.json").exists())


class Channel:
    def __init__(self, response, stderr=b"", exit_code=0):
        self.output = io.BytesIO(response)
        self.error = io.BytesIO(stderr)
        self.code = exit_code
        self.commands = []
        self.input = bytearray()
        self.closed = False

    def settimeout(self, value):
        self.timeout = value

    def exec_command(self, command):
        self.commands.append(command)

    def sendall(self, value):
        self.input.extend(value)

    def shutdown_write(self):
        pass

    def recv_ready(self):
        return self.output.tell() < len(self.output.getvalue())

    def recv(self, count):
        return self.output.read(count)

    def recv_stderr_ready(self):
        return self.error.tell() < len(self.error.getvalue())

    def recv_stderr(self, count):
        return self.error.read(count)

    def exit_status_ready(self):
        return True

    def recv_exit_status(self):
        return self.code

    def close(self):
        self.closed = True


class DispatcherTests(unittest.TestCase):
    def client(self, channel):
        transport = mock.Mock()
        transport.is_active.return_value = True
        transport.open_session.return_value = channel
        ssh = mock.Mock()
        ssh.get_transport.return_value = transport
        dispatcher = release_client.Dispatcher({"secret": "do-not-print"})
        dispatcher.ssh = ssh
        return dispatcher

    def test_only_fixed_command_is_run_and_request_is_sent_on_stdin(self):
        response = json.dumps({"ok": True, "result": {"id": "r123a2", "phase": "prepared"}}).encode()
        channel = Channel(response)
        dispatcher = self.client(channel)
        result = dispatcher.request("manifest", "r123a2", manifest={"files": {"index.html": "a" * 64}})
        self.assertEqual(result["phase"], "prepared")
        self.assertEqual(channel.commands, ["release-v1"])
        self.assertEqual(json.loads(channel.input)["op"], "manifest")
        self.assertNotIn(b"do-not-print", channel.input)
        self.assertTrue(channel.closed)

    def test_server_errors_are_not_echoed_and_wrong_id_is_rejected(self):
        channel = Channel(b"{}", b"sensitive-server-error", 1)
        dispatcher = self.client(channel)
        with self.assertRaises(release_client.ReleaseClientError) as error:
            dispatcher.request("status", "r123a2")
        self.assertNotIn("sensitive-server-error", str(error.exception))
        reply = json.dumps({"ok": True, "result": {"id": "another", "phase": "prepared"}}).encode()
        with self.assertRaises(release_client.ReleaseClientError):
            self.client(Channel(reply)).request("status", "r123a2")


if __name__ == "__main__":
    unittest.main()
