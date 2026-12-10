import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts import (ftp_relay_client, ftp_stage, release_client, release_dispatcher, release_transaction,
                     staging_release_dispatcher)


IDENTITY = {
    "GITHUB_SHA": "a" * 40,
    "GITHUB_RUN_ID": "123",
    "GITHUB_RUN_ATTEMPT": "2",
    "GITHUB_REPOSITORY": release_client.EXPECTED_REPOSITORY,
    "DEPLOY_GITHUB_TOKEN": "private-test-token",
}


class FakeDispatcher:
    def __init__(self):
        self.calls = []
        self.payloads = []
        self.phase = "none"
        self.layout = "none"
        self.fail_after = set()
        self.fail_finalize_in_progress = False
        self.closed = False

    def request(self, operation, release_id, **fields):
        self.calls.append(operation)
        self.payloads.append((operation, fields))
        if operation == "identify":
            return {"id": release_id, "scope": "staging", "origin": release_client.STAGING_ORIGIN, "protocol": 1}
        if operation == "archive":
            return {"id": release_id, "archived": True}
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
        self.assertLess(events.index("smoke"), events.index("Staging marker and every artifact file match the release."))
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

    def test_missing_noindex_header_is_reported_without_blocking_staging(self):
        reports = []
        release_client.perform_release(self.dispatcher, "r123a2", {"files": {}}, lambda: None,
                                       lambda: None, report=reports.append, sleeper=lambda _: None,
                                       noindex_check=lambda: False)
        self.assertIn("finalize", self.dispatcher.calls)
        self.assertIn("Warning: staging noindex header was not confirmed.", reports)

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

    def test_smoke_checks_every_file_including_unreferenced_images(self):
        (self.build / "images").mkdir()
        (self.build / "images" / "photo.jpg").write_bytes(b"\x00\xffphoto")
        (self.build / "unlinked.txt").write_bytes(b"not referenced by the page")
        marker, manifest = self.marked_manifest()
        content = {"/" + name: (self.build / name).read_bytes() for name in manifest["files"]}
        content["/"] = self.html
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

        content["/"] = self.html
        content["/images/photo.jpg"] = b"different image"
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.perform_release(
                self.dispatcher, "r123a2", manifest, lambda: None,
                lambda: release_client.smoke_site(self.build, manifest, marker, "https://example.test", "r123a2", fetch),
                report=lambda _: None, sleeper=lambda _: None,
            )
        self.assertIn("rollback", self.dispatcher.calls)
        self.assertNotIn("finalize", self.dispatcher.calls)

    def test_smoke_refuses_changed_local_artifact_and_insecure_url(self):
        marker, manifest = self.marked_manifest()
        (self.build / "index.html").write_bytes(b"changed")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.smoke_site(self.build, manifest, marker, "https://example.test", "r123a2", lambda _: b"")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.validate_site_url("http://example.test")
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.validate_site_url("https://user:password@example.test")

    def test_bad_content_after_working_https_never_falls_back_to_http(self):
        marker, manifest = self.marked_manifest()
        probe_urls, content_urls = [], []

        def opener(request):
            probe_urls.append(request.full_url)
            return contextlib.nullcontext(object())

        def fetch(url):
            content_urls.append(url)
            if urllib.parse.urlsplit(url).path.endswith(release_client.MARKER):
                return (self.build / release_client.MARKER).read_bytes()
            return b"wrong page"

        origin = release_client.choose_verification_origin(True, opener)
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.smoke_site(self.build, manifest, marker, origin, "r123a2", fetch)
        self.assertEqual(probe_urls, [release_client.STAGING_ORIGIN + "/"])
        self.assertTrue(all(url.startswith(release_client.STAGING_ORIGIN + "/") for url in content_urls))

    def test_deploy_refuses_every_other_origin_before_any_network_or_ftp(self):
        invalid_origins = ["", "https://olgabelkova.ru", "http://staging.olgabelkova.ru",
                           "https://staging.olgabelkova.ru/", "https://staging.olgabelkova.ru:443",
                           "https://staging.olgabelkova.ru.evil.example", "https://another.example"]
        for origin in invalid_origins:
            with self.subTest(origin=origin):
                branch_check, stage_factory, dispatcher_factory = mock.Mock(), mock.Mock(), mock.Mock()
                environment = dict(IDENTITY, DEPLOY_SITE_URL=origin)
                with mock.patch.object(release_client, "open_url") as network, \
                     mock.patch.object(ftp_stage, "connect_ssh") as ssh:
                    with self.assertRaises(release_client.ReleaseClientError):
                        release_client.deploy(self.build, environment, stage_factory=stage_factory,
                                              dispatcher_factory=dispatcher_factory, branch_check=branch_check)
                branch_check.assert_not_called()
                stage_factory.assert_not_called()
                dispatcher_factory.assert_not_called()
                network.assert_not_called()
                ssh.assert_not_called()

    def test_exact_staging_origin_is_allowed(self):
        origin = "https://staging.olgabelkova.ru"
        self.assertEqual(release_client.require_staging_origin(origin), origin)

    def test_artifact_metadata_is_derived_from_this_run(self):
        marker = release_client.run_identity(IDENTITY)[1]
        environment = dict(IDENTITY, DEPLOY_ARTIFACT_ID="42", DEPLOY_ARTIFACT_DIGEST="b" * 64)
        data = release_client.staging_artifact_metadata(environment, marker)
        self.assertEqual(data["artifact"], {"id": 42, "name": "static-site-123-2", "digest": "sha256:" + "b" * 64})
        for field in ("DEPLOY_ARTIFACT_ID", "DEPLOY_ARTIFACT_DIGEST"):
            with self.subTest(field=field), self.assertRaises(release_client.ReleaseClientError):
                release_client.staging_artifact_metadata(dict(environment, **{field: ""}), marker)

    def test_branch_check_uses_github_api_and_refuses_stale_sha(self):
        seen = []

        def opener(request):
            seen.append(request)
            return io.BytesIO(json.dumps({"object": {"sha": "b" * 40}}).encode())

        with self.assertRaises(release_client.ReleaseClientError):
            release_client.require_current_develop(IDENTITY, opener)
        self.assertEqual(seen[0].full_url, "https://api.github.com/repos/" + release_client.EXPECTED_REPOSITORY + "/git/ref/heads/develop")
        self.assertNotIn(IDENTITY["DEPLOY_GITHUB_TOKEN"], seen[0].full_url)

    def test_end_to_end_orchestration_with_injected_offline_ftp(self):
        release_client.create_marker(self.build, IDENTITY)
        ftp = DummyFTP()
        dispatcher = self.dispatcher
        environment = dict(IDENTITY, DEPLOY_SSH_HOST="host.example", DEPLOY_SSH_USER="user",
                           DEPLOY_SSH_PRIVATE_KEY="ftp-key", DEPLOY_SSH_HOST_KEY="ssh-ed25519 AA==",
                           DEPLOY_FTP_USER="ftp-user", DEPLOY_FTP_PASSWORD="private-password",
                           DEPLOY_CONTROL_SSH_PRIVATE_KEY="control-key", DEPLOY_SITE_URL=release_client.STAGING_ORIGIN,
                           DEPLOY_ARTIFACT_ID="42", DEPLOY_ARTIFACT_DIGEST="b" * 64)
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
                              browser_check=lambda: browsers.append("checked"),
                              origin_selector=lambda _allow: release_client.STAGING_ORIGIN,
                              noindex_check=lambda: True)
        self.assertEqual(len(branches), 2)
        self.assertEqual(smokes, ["checked"])
        self.assertEqual(browsers, ["checked"])
        self.assertEqual(dispatcher.calls, ["identify", "manifest", "prepare", "activate", "finalize", "archive", "cleanup"])
        archived = dict(dispatcher.payloads)["archive"]
        self.assertEqual(archived["verification_origin"], release_client.STAGING_ORIGIN)
        self.assertIn(".deploy-stage-r123a2/index.html", ftp.files)
        self.assertTrue(dispatcher.closed)
        self.assertNotIn("private-password", " ".join(reports))

    def test_explicit_http_fallback_reaches_only_staging_and_is_archived(self):
        release_client.create_marker(self.build, IDENTITY)
        ftp, dispatcher = DummyFTP(), self.dispatcher
        environment = dict(IDENTITY, DEPLOY_SSH_HOST="host.example", DEPLOY_SSH_USER="user",
                           DEPLOY_SSH_PRIVATE_KEY="ftp-key", DEPLOY_SSH_HOST_KEY="ssh-ed25519 AA==",
                           DEPLOY_FTP_USER="ftp-user", DEPLOY_FTP_PASSWORD="private-password",
                           DEPLOY_CONTROL_SSH_PRIVATE_KEY="control-key", DEPLOY_SITE_URL=release_client.STAGING_ORIGIN,
                           DEPLOY_ARTIFACT_ID="42", DEPLOY_ARTIFACT_DIGEST="b" * 64, STAGING_ALLOW_HTTP="true")

        @contextlib.contextmanager
        def stage_factory(_settings):
            yield ftp

        with mock.patch.object(release_client, "smoke_site") as smoke, \
             mock.patch.object(release_client, "browser_smoke") as browser:
            release_client.deploy(self.build, environment, stage_factory, lambda _: dispatcher,
                                  branch_check=lambda: None, report=lambda _: None,
                                  origin_selector=lambda allow: release_client.STAGING_HTTP_ORIGIN if allow else "",
                                  noindex_check=lambda: True)
        self.assertEqual(smoke.call_args.args[3], release_client.STAGING_HTTP_ORIGIN)
        browser.assert_not_called()
        self.assertEqual(dict(dispatcher.payloads)["archive"]["verification_origin"], release_client.STAGING_HTTP_ORIGIN)

    def test_private_artifact_is_refused_before_network_or_ftp(self):
        release_client.create_marker(self.build, IDENTITY)
        (self.build / ".env.secrets").write_text("private", encoding="utf-8")
        branch_check = mock.Mock()
        stage_factory = mock.Mock()
        environment = dict(IDENTITY, DEPLOY_SITE_URL=release_client.STAGING_ORIGIN,
                           DEPLOY_ARTIFACT_ID="42", DEPLOY_ARTIFACT_DIGEST="b" * 64)
        with self.assertRaises((release_client.ReleaseClientError, ftp_stage.StageError)):
            release_client.deploy(self.build, environment, stage_factory=stage_factory, branch_check=branch_check)
        branch_check.assert_not_called()
        stage_factory.assert_not_called()

    def test_unverified_or_production_dispatcher_stops_before_ftp(self):
        release_client.create_marker(self.build, IDENTITY)
        environment = dict(IDENTITY, DEPLOY_SSH_HOST="host.example", DEPLOY_SSH_USER="user",
                           DEPLOY_SSH_PRIVATE_KEY="ftp-key", DEPLOY_SSH_HOST_KEY="ssh-ed25519 AA==",
                           DEPLOY_FTP_USER="ftp-user", DEPLOY_FTP_PASSWORD="private-password",
                           DEPLOY_CONTROL_SSH_PRIVATE_KEY="control-key", DEPLOY_SITE_URL=release_client.STAGING_ORIGIN,
                           DEPLOY_ARTIFACT_ID="42", DEPLOY_ARTIFACT_DIGEST="b" * 64)
        stage_factory = mock.Mock()
        dispatcher = mock.Mock()
        dispatcher.request.return_value = {"id": "r123a2", "scope": "production", "origin": "https://olgabelkova.ru", "protocol": 1}
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.deploy(self.build, environment, stage_factory=stage_factory,
                                  dispatcher_factory=lambda _: dispatcher, branch_check=lambda: None)
        stage_factory.assert_not_called()
        dispatcher.request.assert_called_once_with("identify", "r123a2")
        dispatcher.close.assert_called_once()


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

    def test_browser_allows_http_only_for_the_exact_staging_origin(self):
        environment = release_client.browser_environment(release_client.STAGING_HTTP_ORIGIN, {"PATH": "x"})
        self.assertEqual(environment["BASE_URL"], release_client.STAGING_HTTP_ORIGIN + "/")
        self.assertEqual(environment["STAGING_VERIFY_ORIGIN"], release_client.STAGING_HTTP_ORIGIN)
        for origin in ("http://olgabelkova.ru", "http://other.example", "http://staging.olgabelkova.ru/"):
            with self.subTest(origin=origin), self.assertRaises(release_client.ReleaseClientError):
                release_client.browser_environment(origin, {"PATH": "x"})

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


class StagingHTTPFallbackTests(unittest.TestCase):
    class Response:
        def __init__(self, status):
            self.status = status

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    def test_https_is_always_preferred_when_tls_works(self):
        requests = []

        def opener(request):
            requests.append(request)
            return self.Response(200)

        self.assertEqual(release_client.choose_verification_origin(True, opener), release_client.STAGING_ORIGIN)
        self.assertEqual([request.full_url for request in requests], [release_client.STAGING_ORIGIN + "/"])
        self.assertEqual(requests[0].get_method(), "HEAD")
        self.assertNotIn("authorization", {name.lower() for name, _ in requests[0].header_items()})

    def test_http_fallback_requires_explicit_opt_in(self):
        requests = []

        def opener(request):
            requests.append(request.full_url)
            if request.full_url.startswith("https:"):
                raise urllib.error.URLError("certificate unavailable")
            return self.Response(200)

        with self.assertRaises(release_client.ReleaseClientError):
            release_client.choose_verification_origin(False, opener)
        self.assertEqual(requests, [release_client.STAGING_ORIGIN + "/"])
        requests.clear()
        self.assertEqual(release_client.choose_verification_origin(True, opener), release_client.STAGING_HTTP_ORIGIN)
        self.assertEqual(requests, [release_client.STAGING_ORIGIN + "/", release_client.STAGING_HTTP_ORIGIN + "/"])

    def test_https_http_error_or_redirect_never_causes_downgrade(self):
        for status in (301, 404, 500):
            requests = []

            def opener(request):
                requests.append(request.full_url)
                raise urllib.error.HTTPError(request.full_url, status, "response", {}, io.BytesIO())

            with self.subTest(status=status):
                self.assertEqual(release_client.choose_verification_origin(True, opener), release_client.STAGING_ORIGIN)
                self.assertEqual(requests, [release_client.STAGING_ORIGIN + "/"])

    def test_http_redirect_fails_closed(self):
        requests = []

        def opener(request):
            requests.append(request.full_url)
            if request.full_url.startswith("https:"):
                raise urllib.error.URLError("certificate unavailable")
            raise urllib.error.HTTPError(request.full_url, 301, "redirect", {}, io.BytesIO())

        with self.assertRaises(release_client.ReleaseClientError):
            release_client.choose_verification_origin(True, opener)
        self.assertEqual(requests, [release_client.STAGING_ORIGIN + "/", release_client.STAGING_HTTP_ORIGIN + "/"])

    def test_no_production_or_unapproved_http_origin_can_be_selected(self):
        for origin, allow in (("https://olgabelkova.ru", True), ("http://olgabelkova.ru", True),
                              (release_client.STAGING_HTTP_ORIGIN, False), ("http://other.example", True)):
            with self.subTest(origin=origin, allow=allow), self.assertRaises(release_client.ReleaseClientError):
                release_client.require_verification_origin(origin, allow)
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.allow_staging_http({"STAGING_ALLOW_HTTP": "yes"})

    def test_noindex_check_reads_only_staging_and_handles_absence(self):
        class Headers:
            def __init__(self, value):
                self.value = value

            def get_all(self, _key, _default):
                return self.value

        response = self.Response(200)
        response.headers = Headers(["noindex, nofollow"])
        requests = []

        def opener(request):
            requests.append(request)
            return response

        self.assertTrue(release_client.staging_noindex_visible(release_client.STAGING_HTTP_ORIGIN, opener))
        self.assertEqual(requests[0].full_url, release_client.STAGING_HTTP_ORIGIN + "/")
        self.assertEqual(requests[0].get_method(), "GET")
        self.assertNotIn("authorization", {name.lower() for name, _ in requests[0].header_items()})
        response.headers = Headers([])
        self.assertFalse(release_client.staging_noindex_visible(release_client.STAGING_HTTP_ORIGIN, opener))
        response.headers = Headers(["googlebot: noindex"])
        self.assertFalse(release_client.staging_noindex_visible(release_client.STAGING_HTTP_ORIGIN, opener))
        with self.assertRaises(release_client.ReleaseClientError):
            release_client.staging_noindex_visible("http://olgabelkova.ru", opener)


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
        marker = release_client.run_identity(IDENTITY)[1]
        (self.stage / "deploy-version.json").write_text(json.dumps(marker, sort_keys=True) + "\n", encoding="utf-8")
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
        release_module = SimpleNamespace(
            Release=lambda site, control: release_transaction.Release(site, control, fake_exchange, fake_lock),
            verify_live_artifact=release_transaction.verify_live_artifact,
        )
        stage_server = staging_release_dispatcher.StagingDispatcher(
            self.site, self.control, release_client.EXPECTED_REPOSITORY, release_module,
            fake_lock, fake_publish, lambda path, require_private=False: Path(path).resolve(strict=True), fake_remove,
        )

        class StageAdapter:
            def request(_self, operation, release_id, **fields):
                return stage_server.dispatch({"op": operation, "id": release_id, **fields})

        self.stage_dispatcher = StageAdapter()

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

    def test_confirmed_staging_archives_manifest_before_cleanup(self):
        artifact = {"id": 42, "name": "static-site-123-2", "digest": "sha256:" + "b" * 64}
        archive = {"repository": release_client.EXPECTED_REPOSITORY, "workflow_path": release_client.WORKFLOW_PATH,
                   "artifact": artifact, "verification_origin": release_client.STAGING_HTTP_ORIGIN}
        release_client.perform_release(self.stage_dispatcher, "r123a2", self.manifest, lambda: None, lambda: None,
                                       report=lambda _: None, sleeper=lambda _: None, archive_fields=archive)
        evidence = json.loads((self.control / "evidence" / "r123a2.json").read_text(encoding="utf-8"))
        self.assertEqual(evidence["manifest"], self.manifest)
        self.assertEqual(evidence["artifact"], artifact)
        self.assertEqual(evidence["verification_origin"], release_client.STAGING_HTTP_ORIGIN)
        self.assertFalse(self.stage.exists())
        self.assertFalse((self.control / "artifact-manifest-r123a2.json").exists())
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
        self.assertEqual(channel.commands, ["release-staging-v1"])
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
