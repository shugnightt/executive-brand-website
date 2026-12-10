"""Safety tests for manual promotion; all filesystem fixtures are temporary."""

import contextlib
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import promotion_server as server
import promote_release as client
import release_dispatcher as helper


@contextlib.contextmanager
def fake_lock(_path):
    yield


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FakeProduction:
    def __init__(self):
        self.calls = []

    def dispatch(self, request):
        self.calls.append(request)
        phases = {"prepare": ("prepared", "old_live"), "activate": ("awaiting_verification", "new_live"),
                  "status": ("prepared", "old_live"), "rollback": ("rolled_back", "old_live"),
                  "finalize": ("confirmed", "confirmed"), "cleanup": ("cleaned", "none")}
        phase, layout = phases[request["op"]]
        return {"id": request["id"], "phase": phase, "layout": layout}


class PromotionServerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="promotion-test-")
        self.root = Path(self.temp.name).resolve()
        self.staging = self.root / "staging"
        self.stage_control = self.root / "staging-control"
        self.production = self.root / "production"
        self.prod_control = self.root / "production-control"
        for path in (self.staging, self.stage_control / "evidence", self.production / "public_html", self.prod_control):
            path.mkdir(parents=True)
        self.release_id = "r123a1"
        self.promotion_id = "p" + "a" * 32
        self.marker = {"version": 1, "commit": "a" * 40, "run_id": "123", "run_attempt": "1"}
        marker_bytes = (json.dumps(self.marker, sort_keys=True) + "\n").encode()
        self.files = {"index.html": b"<html>ok</html>", "deploy-version.json": marker_bytes,
                      "_next/static/site.js": b"console.log('ok')"}
        for name, data in self.files.items():
            path = self.staging.joinpath(*name.split("/")); path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        self.evidence = {"version": 1, "release_id": self.release_id, "origin": server.STAGING_ORIGIN,
                         "verification_origin": server.STAGING_ORIGIN,
                         "repository": server.REPOSITORY, "workflow_path": server.WORKFLOW_PATH,
                         "marker": self.marker, "manifest": {"version": 1, "files": {name: sha(data) for name, data in self.files.items()}},
                         "artifact": {"id": 88, "name": "static-site-123-1", "digest": "sha256:" + "b" * 64}}
        self.write_evidence()
        self.patches = [mock.patch.object(helper, "check_secure_chain", side_effect=lambda path, **_kw: Path(path).resolve()),
                        mock.patch.object(helper, "store_manifest", side_effect=self.store_manifest)]
        for patch in self.patches: patch.start()
        self.production_fake = FakeProduction()
        self.service = server.PromotionService(self.staging, self.stage_control, self.production, self.prod_control,
                                               helper, None, stage_lock=fake_lock, production_dispatcher=self.production_fake)

    def tearDown(self):
        for patch in reversed(self.patches): patch.stop()
        self.temp.cleanup()

    def write_evidence(self):
        data = (json.dumps(self.evidence, sort_keys=True) + "\n").encode()
        path = self.stage_control / "evidence" / (self.release_id + ".json")
        path.write_bytes(data)
        path.chmod(0o600)
        self.evidence_sha = sha(data)

    def store_manifest(self, control, release_id, manifest):
        (control / ("artifact-manifest-" + release_id + ".json")).write_text(json.dumps(manifest), encoding="utf-8")

    def test_prepare_copies_only_manifest_files_and_keeps_production_untouched(self):
        (self.staging / "unmanaged.txt").write_text("leave outside", encoding="utf-8")
        result = self.service.prepare(self.release_id, self.promotion_id, self.evidence_sha)
        stage = self.production / (".deploy-stage-" + self.promotion_id)
        self.assertEqual(result["phase"], "prepared")
        for name, data in self.files.items(): self.assertEqual(stage.joinpath(*name.split("/")).read_bytes(), data)
        self.assertFalse((stage / "unmanaged.txt").exists())
        self.assertEqual(list((self.production / "public_html").iterdir()), [])

    def test_modified_staging_file_or_marker_fails_before_copy(self):
        (self.staging / "index.html").write_text("modified", encoding="utf-8")
        with self.assertRaises(server.PromotionError): self.service.prepare(self.release_id, self.promotion_id, self.evidence_sha)
        self.assertFalse((self.production / (".deploy-stage-" + self.promotion_id)).exists())
        self.assertEqual(self.production_fake.calls, [])

    def test_evidence_digest_mismatch_and_unfinished_staging_fail(self):
        with self.assertRaises(server.PromotionError): self.service.prepare(self.release_id, self.promotion_id, "0" * 64)
        (self.stage_control / "release-state.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(server.PromotionError): self.service.inspect(self.release_id)

    def test_unknown_transaction_reports_none_or_orphaned_without_deleting(self):
        self.assertEqual(self.service.operate("status", self.promotion_id)["phase"], "none")
        stage = self.production / (".deploy-stage-" + self.promotion_id)
        stage.mkdir()
        self.assertEqual(self.service.operate("status", self.promotion_id)["phase"], "orphaned")
        self.assertTrue(stage.is_dir())

    def test_stage_change_after_prepare_prevents_activation(self):
        self.service.prepare(self.release_id, self.promotion_id, self.evidence_sha)
        (self.staging / "index.html").write_text("changed after prepare", encoding="utf-8")
        with self.assertRaises(server.PromotionError): self.service.operate("activate", self.promotion_id)
        self.assertFalse(any(call["op"] == "activate" for call in self.production_fake.calls))

    def test_nested_or_shared_paths_are_rejected(self):
        nested = self.production / "public_html" / "nested-staging"; nested.mkdir()
        with self.assertRaises(server.PromotionError):
            server.PromotionService(nested, self.stage_control, self.production, self.prod_control,
                                    helper, None, stage_lock=fake_lock, production_dispatcher=self.production_fake)

    def test_bind_mount_alias_and_nested_mount_are_rejected(self):
        from pathlib import PurePosixPath as P
        normal = [("8:1", P("/"), P("/"))]
        server.verify_mount_isolation([P("/srv/staging"), P("/private/staging"), P("/srv/production"), P("/private/production")], normal)
        aliased = normal + [("8:1", P("/srv/production/public_html/staging"), P("/srv/staging"))]
        with self.assertRaises(server.PromotionError):
            server.verify_mount_isolation([P("/srv/staging"), P("/private/staging"), P("/srv/production"), P("/private/production")], aliased)
        nested = normal + [("8:2", P("/"), P("/srv/production/public_html/nested"))]
        with self.assertRaises(server.PromotionError):
            server.verify_mount_isolation([P("/srv/staging"), P("/private/staging"), P("/srv/production"), P("/private/production")], nested)

    def test_untrusted_or_private_paths_and_invalid_ids_are_rejected(self):
        bad = dict(self.evidence); bad["manifest"] = {"version": 1, "files": {**self.evidence["manifest"]["files"], ".env.secrets": "0" * 64}}
        with self.assertRaises(server.PromotionError): server.validate_evidence(bad, self.release_id, helper)
        for request in ({"op": "prepare", "staging_id": self.release_id, "promotion_id": self.promotion_id, "evidence_sha256": self.evidence_sha, "path": "/etc"},
                        {"op": "activate", "promotion_id": "../../other"}, {"op": "exec", "command": "id"},
                        {"op": "finalize", "promotion_id": self.promotion_id, "verification_confirmed": False}):
            with self.assertRaises(server.PromotionError): server.validate_request(request)

    def test_http_staging_evidence_is_accepted_but_only_for_exact_origin(self):
        candidate = {**self.evidence, "verification_origin": "http://staging.olgabelkova.ru"}
        self.assertEqual(server.validate_evidence(candidate, self.release_id, helper)["verification_origin"], "http://staging.olgabelkova.ru")
        candidate["verification_origin"] = "http://other.example"
        with self.assertRaises(server.PromotionError): server.validate_evidence(candidate, self.release_id, helper)

    def test_failed_copy_cleans_only_own_stage(self):
        original = server.stream_verified; calls = []
        def fail_during_copy(*args, **kwargs):
            calls.append(1)
            if len(calls) == len(self.files) + 1: raise server.PromotionError("simulated copy failure")
            return original(*args, **kwargs)
        with mock.patch.object(server, "stream_verified", side_effect=fail_during_copy):
            with self.assertRaises(server.PromotionError): self.service.prepare(self.release_id, self.promotion_id, self.evidence_sha)
        self.assertFalse((self.production / (".deploy-stage-" + self.promotion_id)).exists())
        self.assertTrue((self.production / "public_html").is_dir())


class GitHubVerificationTest(unittest.TestCase):
    def setUp(self):
        self.marker = {"version": 1, "commit": "a" * 40, "run_id": "123", "run_attempt": "1"}
        self.evidence = {"marker": self.marker, "artifact": {"id": 88, "name": "static-site-123-1", "digest": "sha256:" + "b" * 64}}
        self.run = {"id": 123, "run_attempt": 1, "head_sha": "a" * 40, "event": "push", "head_branch": "develop",
                    "path": client.WORKFLOW_PATH, "status": "completed", "conclusion": "success",
                    "repository": {"full_name": client.REPOSITORY}, "head_repository": {"full_name": client.REPOSITORY}}
        self.jobs = [{"name": name, "run_id": 123, "head_sha": "a" * 40, "status": "completed", "conclusion": "success"}
                     for name in ("build-test", "deploy-staging")]
        self.artifact = {"id": 88, "name": "static-site-123-1", "digest": "sha256:" + "b" * 64, "expired": False,
                         "workflow_run": {"id": 123, "head_sha": "a" * 40}}

    def getter(self, path):
        if "/jobs?" in path: return {"total_count": len(self.jobs), "jobs": self.jobs}
        if "/artifacts/" in path: return self.artifact
        return self.run

    def test_exact_successful_push_and_both_jobs(self):
        self.assertEqual(client.verify_github(self.evidence, self.getter)["artifact_metadata"], "verified")
        for suffix in ("@develop", "@refs/heads/develop"):
            self.run["path"] = client.WORKFLOW_PATH + suffix
            self.assertEqual(client.verify_github(self.evidence, self.getter)["artifact_metadata"], "verified")

    def test_workflow_path_with_another_ref_is_rejected(self):
        self.run["path"] = client.WORKFLOW_PATH + "@main"
        with self.assertRaises(client.ClientError): client.verify_github(self.evidence, self.getter)

    def test_wrong_branch_commit_attempt_event_or_run_status_fails(self):
        for key, value in (("head_branch", "main"), ("head_sha", "b" * 40), ("run_attempt", 2),
                           ("event", "pull_request"), ("conclusion", "failure"), ("path", "other.yml")):
            with self.subTest(key=key):
                original = self.run[key]; self.run[key] = value
                with self.assertRaises(client.ClientError): client.verify_github(self.evidence, self.getter)
                self.run[key] = original

    def test_failed_missing_duplicate_or_wrong_commit_jobs_fail(self):
        for replacement in ([self.jobs[0]], self.jobs + [self.jobs[1]],
                            [self.jobs[0], {**self.jobs[1], "conclusion": "failure"}],
                            [self.jobs[0], {**self.jobs[1], "head_sha": "b" * 40}]):
            with self.subTest(replacement=replacement):
                old = self.jobs; self.jobs = replacement
                with self.assertRaises(client.ClientError): client.verify_github(self.evidence, self.getter)
                self.jobs = old

    def test_mismatched_artifact_metadata_is_rejected(self):
        self.artifact["digest"] = "sha256:" + "c" * 64
        with self.assertRaises(client.ClientError): client.verify_github(self.evidence, self.getter)

    def test_expired_artifact_with_matching_metadata_is_accepted(self):
        self.artifact["expired"] = True
        self.assertEqual(client.verify_github(self.evidence, self.getter)["artifact_metadata"], "verified")

    def test_expired_artifact_still_requires_matching_metadata(self):
        self.artifact["expired"] = True
        self.artifact["workflow_run"]["head_sha"] = "b" * 40
        with self.assertRaises(client.ClientError): client.verify_github(self.evidence, self.getter)

    def test_malformed_artifact_expiry_is_rejected(self):
        for value in (None, "true", 1):
            with self.subTest(value=value):
                self.artifact["expired"] = value
                with self.assertRaises(client.ClientError): client.verify_github(self.evidence, self.getter)


class StagingEvidenceContractTest(unittest.TestCase):
    def test_real_staging_archive_is_accepted_by_promotion_schema(self):
        # Exercise the staging dispatcher's actual archive output, not a duplicate fixture.
        from test_staging_release_dispatcher import StagingDispatcherTests
        fixture = StagingDispatcherTests("test_confirmed_release_archives_evidence_idempotently_without_overwrite")
        fixture.setUp()
        try:
            fixture.dispatcher.dispatch(fixture.request)
            data = (fixture.control / "evidence" / "r123a2.json").read_bytes()
            result = server.validate_evidence(helper.parse_json(data), "r123a2", helper)
            self.assertEqual(result["marker"]["run_attempt"], "2")
        finally:
            fixture.doCleanups()


class ClientSafetyTest(unittest.TestCase):
    def test_ci_environment_cannot_open_production_connection(self):
        with self.assertRaises(client.ClientError): client.Connection({"GITHUB_ACTIONS": "true"})

    def test_key_path_must_not_be_tracked_by_repository(self):
        with self.assertRaises(client.ClientError): client.require_local_private_key(ROOT / "package.json", ROOT)
        # The interpreter itself is an existing file outside this test checkout;
        # this check does not read or treat it as an actual private key.
        outside = Path(sys.executable).resolve()
        client.require_local_private_key(outside, ROOT)

    def test_service_response_must_match_requested_ids(self):
        request = {"staging_id": "r123a1", "promotion_id": "p" + "a" * 32}
        with self.assertRaises(client.ClientError):
            client.validate_service_result({"staging_id": "r999a1", "promotion_id": request["promotion_id"]}, request)
        with self.assertRaises(client.ClientError):
            client.validate_service_result({"staging_id": "r123a1", "promotion_id": "p" + "b" * 32}, request)

    def test_browser_network_guard_rejects_http_redirects_and_other_hosts(self):
        node = shutil.which("node")
        guard = ROOT / "scripts/promotion_network_guard.mjs"
        if not node or not guard.is_file(): self.skipTest("Node or browser guard is unavailable in this test subset")
        code = """import {isAllowedProductionRequest as allowed} from './scripts/promotion_network_guard.mjs';
const cases = [
 ['https://olgabelkova.ru/', 'GET', false, true],
 ['https://olgabelkova.ru/a', 'HEAD', false, true],
 ['http://olgabelkova.ru/', 'GET', false, false],
 ['https://staging.olgabelkova.ru/', 'GET', false, false],
 ['https://olgabelkova.ru.evil.example/', 'GET', false, false],
 ['https://user@olgabelkova.ru/', 'GET', false, false],
 ['https://olgabelkova.ru/', 'POST', false, false],
 ['https://olgabelkova.ru/', 'GET', true, false],
];
if (cases.some(([url, method, redirected, expected]) => allowed(url, method, redirected) !== expected)) process.exit(1);"""
        result = subprocess.run([node, "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, timeout=20, check=False)
        self.assertEqual(result.returncode, 0)

    def test_wrong_origin_rejected_without_fetching(self):
        with self.assertRaises(client.ClientError): client.verify_https("https://other.example", {}, lambda *_: b"")

    def test_https_revalidates_all_manifest_files_and_rejects_mismatch(self):
        marker = {"version": 1, "commit": "a" * 40, "run_id": "123", "run_attempt": "1"}
        files = {"deploy-version.json": (json.dumps(marker) + "\n").encode(),
                 "index.html": b'<link rel="stylesheet" href="/_next/static/a.css"><script src="/_next/static/a.js"></script>',
                 "_next/static/a.css": b"body{}", "_next/static/a.js": b"1", "images/photo.jpg": b"photo"}
        evidence = {"release_id": "r123a1", "marker": marker, "manifest": {"files": {path: sha(data) for path, data in files.items()}}}
        visited = []
        def getter(url, _limit):
            path = client.urllib.parse.urlsplit(url).path.lstrip("/") or "index.html"
            visited.append(url)
            return files[path]
        for origin in (client.STAGING_ORIGIN, client.PRODUCTION_ORIGIN):
            with self.subTest(origin=origin):
                visited.clear()
                client.verify_https(origin, evidence, getter)
                self.assertTrue(all(url.startswith(origin + "/") for url in visited))
                self.assertTrue(any("images/photo.jpg" in url for url in visited))
                files["images/photo.jpg"] = b"tampered"
                with self.assertRaises(client.ClientError): client.verify_https(origin, evidence, getter)
                files["images/photo.jpg"] = b"photo"

    def test_production_https_verification_gates_finalization_and_failure_rolls_back(self):
        marker = {"version": 1, "commit": "a" * 40, "run_id": "123", "run_attempt": "1"}
        evidence = {"version": 1, "release_id": "r123a1", "origin": server.STAGING_ORIGIN,
                    "verification_origin": "http://staging.olgabelkova.ru", "repository": server.REPOSITORY,
                    "workflow_path": server.WORKFLOW_PATH, "marker": marker,
                    "manifest": {"version": 1, "files": {"index.html": "a" * 64, "deploy-version.json": "b" * 64}},
                    "artifact": {"id": 88, "name": "static-site-123-1", "digest": "sha256:" + "c" * 64}}
        for production_fails in (False, True):
            with self.subTest(production_fails=production_fails):
                events = []
                class FakeConnection:
                    def __init__(self): self.rolled = False
                    def request(self, operation, **_values):
                        events.append(operation)
                        if operation == "inspect": return {"evidence": evidence, "evidence_sha256": "d" * 64}
                        if operation == "prepare": return {"phase": "prepared", "layout": "old_live"}
                        if operation == "activate": return {"phase": "awaiting_verification", "layout": "new_live"}
                        if operation == "rollback": self.rolled = True; return {"phase": "rolled_back", "layout": "old_live"}
                        if operation == "status":
                            return {"phase": "rolled_back", "layout": "old_live"} if self.rolled else {"phase": "awaiting_verification", "layout": "new_live"}
                        if operation == "finalize": return {"phase": "confirmed"}
                        if operation == "cleanup": return {"phase": "cleaned"}
                        raise AssertionError("unexpected operation")
                connection = FakeConnection()
                def verify_run(_evidence): events.append("github")
                def verify_site(origin, _evidence):
                    events.append(origin)
                    if origin == client.PRODUCTION_ORIGIN and production_fails:
                        raise client.ClientError("production content mismatch")
                if production_fails:
                    with self.assertRaises(client.ClientError):
                        client.promote(connection, "r123a1", verify_run=verify_run, verify_site=verify_site, report=lambda _x: None)
                    self.assertTrue(connection.rolled)
                    self.assertNotIn("finalize", events)
                    self.assertEqual(events[-3:], ["rollback", "status", "cleanup"])
                else:
                    client.promote(connection, "r123a1", verify_run=verify_run, verify_site=verify_site, report=lambda _x: None)
                    self.assertLess(events.index(client.PRODUCTION_ORIGIN), events.index("finalize"))
                    self.assertEqual(events[-2:], ["finalize", "cleanup"])
                self.assertEqual([event for event in events if event in (client.STAGING_ORIGIN, client.PRODUCTION_ORIGIN)],
                                 [client.STAGING_ORIGIN, client.STAGING_ORIGIN, client.PRODUCTION_ORIGIN])
                self.assertLess(events.index("github"), events.index("prepare"))


@unittest.skipUnless(sys.platform == "linux", "real file locking and rename exchange require Linux")
class LinuxPromotionIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.fixture = PromotionServerTest("test_prepare_copies_only_manifest_files_and_keeps_production_untouched")
        self.fixture.setUp()
        for patch in reversed(self.fixture.patches): patch.stop()
        self.fixture.patches = []
        for path in (self.fixture.stage_control, self.fixture.stage_control / "evidence", self.fixture.prod_control): path.chmod(0o700)
        (self.fixture.production / "public_html" / "index.html").write_text("old", encoding="utf-8")
        (self.fixture.prod_control / "release-policy.json").write_text(json.dumps({
            "managed_roots": ["index.html", "deploy-version.json", "_next"],
            "static_passthrough_roots": [], "retained_paths": ["_next/static"]}), encoding="utf-8")
        import release_transaction
        self.service = server.PromotionService(self.fixture.staging, self.fixture.stage_control, self.fixture.production,
                                               self.fixture.prod_control, helper, release_transaction)

    def tearDown(self):
        self.fixture.tearDown()

    def test_real_copy_exchange_and_rollback(self):
        f = self.fixture
        self.service.prepare(f.release_id, f.promotion_id, f.evidence_sha)
        self.service.operate("activate", f.promotion_id)
        self.assertEqual((f.production / "public_html/index.html").read_bytes(), f.files["index.html"])
        self.service.operate("rollback", f.promotion_id)
        self.assertEqual((f.production / "public_html/index.html").read_text(), "old")
        self.service.operate("cleanup", f.promotion_id)
        self.assertFalse((f.production / (".deploy-stage-" + f.promotion_id)).exists())

    def test_staging_symlink_cannot_escape_or_touch_production(self):
        f = self.fixture
        external = f.root / "external.txt"; external.write_text("protected", encoding="utf-8")
        index = f.staging / "index.html"; index.unlink(); index.symlink_to(external)
        with self.assertRaises((server.PromotionError, OSError)):
            self.service.prepare(f.release_id, f.promotion_id, f.evidence_sha)
        self.assertEqual(external.read_text(), "protected")
        self.assertEqual((f.production / "public_html/index.html").read_text(), "old")

    def test_hardlinked_staging_file_is_refused(self):
        f = self.fixture
        os.link(f.staging / "index.html", f.root / "hardlink-copy")
        with self.assertRaises(server.PromotionError):
            self.service.prepare(f.release_id, f.promotion_id, f.evidence_sha)
        self.assertEqual((f.production / "public_html/index.html").read_text(), "old")


if __name__ == "__main__":
    unittest.main()
