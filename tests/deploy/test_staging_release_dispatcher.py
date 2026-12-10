import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts import staging_release_dispatcher as staging


@contextlib.contextmanager
def fake_lock(_control):
    yield


def fake_publish(source, target):
    with target.open("xb") as output:
        output.write(source.read_bytes())


def fake_secure_directory(path, require_private=False):
    del require_private
    path = Path(path)
    if path.is_symlink():
        raise staging.base.DispatchError("symlink not allowed")
    return path.resolve(strict=True)


class StagingDispatcherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.site = self.root / "stage-site"
        self.public = self.site / "public_html"
        self.control = self.root / "stage-control"
        self.production = self.root / "production" / "public_html"
        self.public.mkdir(parents=True)
        self.control.mkdir()
        self.production.mkdir(parents=True)
        self.marker = {"version": 1, "commit": "a" * 40, "run_id": "123", "run_attempt": "2"}
        self.marker_data = (json.dumps(self.marker, sort_keys=True) + "\n").encode()
        (self.public / "index.html").write_bytes(b"stage page")
        (self.public / "deploy-version.json").write_bytes(self.marker_data)
        self.manifest = {"version": 1, "files": {
            "index.html": hashlib.sha256(b"stage page").hexdigest(),
            "deploy-version.json": hashlib.sha256(self.marker_data).hexdigest(),
        }}
        self.manifest_path = self.control / "artifact-manifest-r123a2.json"
        data = (json.dumps(self.manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
        self.manifest_path.write_bytes(data)
        self.state = {"id": "r123a2", "phase": "confirmed", "manifest_hash": hashlib.sha256(data).hexdigest()}
        self.layout = "confirmed"
        case = self

        class FakeRelease:
            def __init__(_self, site, control):
                _self.site, _self.control = site, control
                _self.public = site / "public_html"
                _self.lock = fake_lock

            def state(_self):
                return case.state

            def layout(_self, _state):
                return case.layout

        def verify_live(public, manifest_path, manifest_hash):
            if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != manifest_hash:
                raise staging.base.DispatchError("manifest changed")
            for name, digest in case.manifest["files"].items():
                if hashlib.sha256((public / name).read_bytes()).hexdigest() != digest:
                    raise staging.base.DispatchError("active file changed")

        module = SimpleNamespace(Release=FakeRelease, verify_live_artifact=verify_live)
        self.dispatcher = staging.StagingDispatcher(self.site, self.control, staging.EXPECTED_REPOSITORY, module,
                                                    fake_lock, fake_publish, fake_secure_directory)
        self.request = {"op": "archive", "id": "r123a2", "repository": staging.EXPECTED_REPOSITORY,
                        "workflow_path": ".github/workflows/ci.yml",
                        "verification_origin": staging.ORIGIN,
                        "artifact": {"id": 42, "name": "static-site-123-2", "digest": "sha256:" + "b" * 64}}

    def test_identify_is_read_only_and_returns_only_staging_scope(self):
        result = self.dispatcher.dispatch({"op": "identify", "id": "r123a2"})
        self.assertEqual(result, {"id": "r123a2", "scope": "staging", "origin": staging.ORIGIN, "protocol": 1})
        self.assertFalse((self.control / "evidence").exists())

    def test_confirmed_release_archives_evidence_idempotently_without_overwrite(self):
        first = self.dispatcher.dispatch(self.request)
        self.assertFalse(first["existing"])
        evidence = json.loads((self.control / "evidence" / "r123a2.json").read_text(encoding="utf-8"))
        self.assertEqual(evidence["manifest"], self.manifest)
        self.assertEqual(evidence["marker"], self.marker)
        self.assertEqual(evidence["artifact"], self.request["artifact"])
        self.assertEqual(evidence["origin"], staging.ORIGIN)
        self.assertEqual(evidence["verification_origin"], staging.ORIGIN)
        self.assertEqual(evidence["repository"], staging.EXPECTED_REPOSITORY)
        self.assertTrue(self.dispatcher.dispatch(self.request)["existing"])
        changed = dict(self.request, artifact=dict(self.request["artifact"], id=43))
        with self.assertRaises(staging.base.DispatchError):
            self.dispatcher.dispatch(changed)
        self.assertEqual(json.loads((self.control / "evidence" / "r123a2.json").read_text())["artifact"]["id"], 42)

    def test_unconfirmed_or_changed_files_never_create_evidence(self):
        self.state["phase"] = "awaiting_verification"
        with self.assertRaises(staging.base.DispatchError):
            self.dispatcher.dispatch(self.request)
        self.state["phase"] = "confirmed"
        (self.public / "index.html").write_bytes(b"tampered")
        with self.assertRaises(staging.base.DispatchError):
            self.dispatcher.dispatch(self.request)
        self.assertFalse((self.control / "evidence" / "r123a2.json").exists())

    def test_changed_manifest_or_marker_is_rejected(self):
        self.manifest_path.write_bytes(b"{}")
        with self.assertRaises(staging.base.DispatchError):
            self.dispatcher.dispatch(self.request)
        self.assertFalse((self.control / "evidence").exists())

    def test_archive_rejects_wrong_repository_artifact_or_identity(self):
        bad = [dict(self.request, repository="other/repo"),
               dict(self.request, workflow_path=".github/workflows/other.yml"),
               dict(self.request, verification_origin="http://olgabelkova.ru"),
               dict(self.request, artifact=dict(self.request["artifact"], name="static-site-999-2")),
               dict(self.request, artifact=dict(self.request["artifact"], digest="not-a-digest")),
               dict(self.request, id="r999a2")]
        for request in bad:
            with self.subTest(request=request), self.assertRaises(staging.base.DispatchError):
                self.dispatcher.dispatch(request)
        self.assertFalse((self.control / "evidence").exists())

    def test_http_verification_is_explicitly_recorded_in_evidence(self):
        request = dict(self.request, verification_origin=staging.HTTP_ORIGIN)
        self.dispatcher.dispatch(request)
        evidence = json.loads((self.control / "evidence" / "r123a2.json").read_text(encoding="utf-8"))
        self.assertEqual(evidence["origin"], staging.ORIGIN)
        self.assertEqual(evidence["verification_origin"], staging.HTTP_ORIGIN)

    def test_site_roots_must_be_disjoint(self):
        self.assertEqual(staging.verify_disjoint(self.site, self.production), (self.site, self.production))
        for stage, production in ((self.site, self.site), (self.site, self.public),
                                  (self.production, self.production.parent)):
            with self.subTest(stage=stage, production=production), self.assertRaises(staging.base.DispatchError):
                staging.verify_disjoint(stage, production)

    def test_trusted_config_binds_origin_repository_and_disjoint_roots(self):
        script = self.control / "staging_release_dispatcher.py"
        script.write_text("# fixture", encoding="utf-8")
        (self.control / "release_dispatcher.py").write_text("# fixture", encoding="utf-8")
        config_path = self.control / "staging-config.json"
        config = {"site": str(self.site), "control": str(self.control), "production_root": str(self.production),
                  "origin": staging.ORIGIN, "repository": staging.EXPECTED_REPOSITORY,
                  "workflow_path": staging.WORKFLOW_PATH}
        config_path.write_text(json.dumps(config), encoding="utf-8")
        with mock.patch.object(staging.base, "check_secure_chain", side_effect=fake_secure_directory):
            site, control, repository = staging.load_staging_config(config_path, script)
            self.assertEqual((site, control, repository), (self.site, self.control, staging.EXPECTED_REPOSITORY))
            samefile = os.path.samefile

            def aliased_document_root(left, right):
                if Path(left) == self.public and Path(right) == self.production:
                    return True
                return samefile(left, right)

            with mock.patch.object(staging.os.path, "samefile", side_effect=aliased_document_root):
                with self.assertRaises(staging.base.DispatchError):
                    staging.load_staging_config(config_path, script)
            for key, value in (("origin", "https://olgabelkova.ru"), ("repository", "other/repo"),
                               ("production_root", str(self.public))):
                config_path.write_text(json.dumps(dict(config, **{key: value})), encoding="utf-8")
                with self.subTest(key=key), self.assertRaises(staging.base.DispatchError):
                    staging.load_staging_config(config_path, script)

    def test_old_production_command_and_new_staging_command_are_not_interchangeable(self):
        stderr = io.StringIO()
        with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "release-v1"}), redirect_stderr(stderr):
            self.assertEqual(staging.main(["--config", "ignored"]), 1)
        with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "release-staging-v1"}), redirect_stderr(stderr):
            self.assertEqual(staging.base.main(["--config", "ignored"]), 1)


if __name__ == "__main__":
    unittest.main()
