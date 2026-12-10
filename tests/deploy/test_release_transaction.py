"""Local transaction tests. The fake exchange is deliberately not atomic.

Run with: python -m unittest discover -s tests/deploy -p "test_*.py"
The Linux syscall and actual web-server behavior require separate testing.
"""

import contextlib
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("release_transaction", ROOT / "scripts/release_transaction.py")
release_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_module)


@contextlib.contextmanager
def fake_lock(_control):
    yield


def fake_exchange(left, right):
    temporary = left.parent / ".test-exchange"
    if temporary.exists():
        raise AssertionError("unexpected fake exchange temporary directory")
    left.rename(temporary)
    right.rename(left)
    temporary.rename(right)


def put(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="release-transaction-test-", dir=os.environ.get("RELEASE_TEST_BASE"))
        self.root = Path(self.temporary.name).resolve()
        self.site = self.root / "site"
        self.control = self.root / "control"
        self.public = self.site / "public_html"
        self.stage = self.site / ".deploy-stage-test1"
        self.public.mkdir(parents=True)
        self.control.mkdir(mode=0o700)
        self.stage.mkdir()
        put(self.public / "index.html", "old index")
        put(self.public / "obsolete.html", "old removed page")
        put(self.public / "_next/static/old.js", "old hashed js")
        put(self.public / "images/old.webp", "old image")
        put(self.public / ".well-known/acme-challenge/token", "challenge")
        put(self.public / "another-site/index.html", "another site")
        put(self.public / ".htaccess", "old settings")
        put(self.stage / "index.html", "new index")
        put(self.stage / "_next/static/new.js", "new hashed js")
        put(self.stage / "images/new.webp", "new image")
        self.policy = {
            "managed_roots": ["index.html", "obsolete.html", "_next", "images"],
            "static_passthrough_roots": [".well-known", "another-site", ".htaccess"],
            "retained_paths": ["_next/static", "images"],
        }
        self.write_policy()
        self.write_manifest()
        self.release = release_module.Release(self.site, self.control, fake_exchange, fake_lock)

    def tearDown(self):
        # TemporaryDirectory owns exactly the directory created by this test.
        self.temporary.cleanup()

    def write_policy(self):
        (self.control / "release-policy.json").write_text(json.dumps(self.policy), encoding="utf-8")

    def write_manifest(self):
        files = {}
        for path in self.stage.rglob("*"):
            if path.is_file():
                files[path.relative_to(self.stage).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        (self.control / "artifact-manifest-test1.json").write_text(json.dumps({"files": files}), encoding="utf-8")

    def prepare(self):
        return self.release.prepare("test1", self.stage)

    def test_confirmed_release_preserves_service_roots_and_old_assets(self):
        self.assertEqual(self.prepare()["layout"], "old_live")
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.release.activate()
        self.assertFalse(self.public.is_symlink())
        self.assertEqual((self.public / "index.html").read_text(), "new index")
        self.assertFalse((self.public / "obsolete.html").exists())
        self.assertEqual((self.public / "_next/static/old.js").read_text(), "old hashed js")
        self.assertEqual((self.public / "_next/static/new.js").read_text(), "new hashed js")
        self.assertEqual((self.public / ".well-known/acme-challenge/token").read_text(), "challenge")
        self.assertEqual((self.public / "another-site/index.html").read_text(), "another site")
        backup = self.control / "candidate-test1"
        self.assertEqual((backup / "index.html").read_text(), "old index")
        with self.assertRaises(release_module.ReleaseError):
            self.release.finalize(False)
        self.assertTrue(backup.is_dir())
        self.release.finalize(True)
        self.assertFalse(backup.exists())
        self.assertEqual(self.release.cleanup()["phase"], "cleaned")
        self.assertFalse((self.control / "release-state.json").exists())

    def test_rollback_restores_entire_original_tree(self):
        self.prepare()
        self.release.activate()
        self.release.rollback()
        self.assertFalse(self.public.is_symlink())
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.assertEqual((self.public / "obsolete.html").read_text(), "old removed page")
        self.assertFalse((self.public / "_next/static/new.js").exists())
        self.assertEqual((self.public / "another-site/index.html").read_text(), "another site")
        self.release.cleanup()
        self.assertFalse((self.control / "candidate-test1").exists())

    def test_recover_when_process_dies_after_exchange_before_state_write(self):
        self.prepare()
        fake_exchange(self.public, self.control / "candidate-test1")
        self.assertEqual(self.release.status(), {"phase": "prepared", "layout": "new_live"})
        self.release.rollback()
        self.assertEqual((self.public / "index.html").read_text(), "old index")

    def test_activation_error_attempts_rollback(self):
        self.prepare()
        calls = []

        def fail_after_first_exchange(left, right):
            fake_exchange(left, right)
            calls.append(1)
            if len(calls) == 1:
                raise OSError("simulated error immediately after exchange")

        self.release.exchange = fail_after_first_exchange
        with self.assertRaises(release_module.ReleaseError):
            self.release.activate()
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.assertEqual(self.release.status()["phase"], "rolled_back")

    def test_interruption_during_activation_attempts_rollback(self):
        self.prepare()
        calls = []

        def interrupt_after_first_exchange(left, right):
            fake_exchange(left, right)
            calls.append(1)
            if len(calls) == 1:
                raise KeyboardInterrupt()

        self.release.exchange = interrupt_after_first_exchange
        with self.assertRaises(release_module.ReleaseError):
            self.release.activate()
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.assertEqual(self.release.status()["phase"], "rolled_back")

    def test_unmanaged_root_in_stage_is_rejected(self):
        put(self.stage / "another-site/index.html", "do not overwrite")
        with self.assertRaises(release_module.ReleaseError):
            self.prepare()
        self.assertEqual((self.public / "another-site/index.html").read_text(), "another site")

    def test_uninventoried_existing_root_is_rejected(self):
        put(self.public / ".hidden-service", "untouched")
        with self.assertRaises(release_module.ReleaseError):
            self.prepare()
        self.assertEqual((self.public / ".hidden-service").read_text(), "untouched")

    def test_changed_protected_content_blocks_switch(self):
        self.prepare()
        put(self.public / ".well-known/acme-challenge/token", "changed after copy")
        with self.assertRaises(release_module.ReleaseError):
            self.release.activate()
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.assertTrue((self.control / "candidate-test1").is_dir())

    def test_changed_protected_content_blocks_destructive_rollback(self):
        self.prepare()
        self.release.activate()
        put(self.public / "another-site/index.html", "changed during verification")
        with self.assertRaises(release_module.ReleaseError):
            self.release.rollback()
        self.assertEqual((self.public / "another-site/index.html").read_text(), "changed during verification")
        self.assertTrue((self.control / "candidate-test1").is_dir())

    def test_changed_immutable_resource_url_is_rejected(self):
        put(self.stage / "_next/static/old.js", "different content at same URL")
        self.write_manifest()
        with self.assertRaises(release_module.ReleaseError):
            self.prepare()
        self.assertEqual((self.public / "index.html").read_text(), "old index")

    def test_tampered_staging_is_rejected_against_trusted_manifest(self):
        put(self.stage / "index.html", "tampered while uploading")
        with self.assertRaises(release_module.ReleaseError):
            self.prepare()
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.assertFalse((self.control / "candidate-test1").exists())

    def test_candidate_is_rechecked_against_manifest(self):
        original_copy = release_module.shutil.copy2

        def altered_copy(source, destination, *args, **kwargs):
            result = original_copy(source, destination, *args, **kwargs)
            if Path(source) == self.stage / "index.html":
                put(Path(destination), "changed during copy")
            return result

        with mock.patch.object(release_module.shutil, "copy2", side_effect=altered_copy):
            with self.assertRaises(release_module.ReleaseError):
                self.prepare()
        self.assertEqual((self.public / "index.html").read_text(), "old index")

    def test_candidate_changed_after_preparation_is_not_activated(self):
        self.prepare()
        put(self.control / "candidate-test1/index.html", "unexpected change")
        with self.assertRaises(release_module.ReleaseError):
            self.release.activate()
        self.assertEqual((self.public / "index.html").read_text(), "old index")

    def test_live_file_changed_after_activation_blocks_backup_deletion(self):
        self.prepare()
        self.release.activate()
        put(self.public / "index.html", "unexpected live change")
        with self.assertRaises(release_module.ReleaseError):
            self.release.finalize(True)
        self.assertTrue((self.control / "candidate-test1").is_dir())
        self.release.rollback()
        self.assertEqual((self.public / "index.html").read_text(), "old index")

    def test_changed_trusted_manifest_blocks_activation(self):
        self.prepare()
        put(self.control / "artifact-manifest-test1.json", '{"files": {}}')
        with self.assertRaises(release_module.ReleaseError):
            self.release.activate()
        self.assertEqual((self.public / "index.html").read_text(), "old index")

    def test_hardlinked_staged_files_are_refused(self):
        target = self.stage / "linked.txt"
        try:
            os.link(self.public / "index.html", target)
        except OSError as error:
            self.skipTest(f"hard links unavailable in test directory: {error}")
        self.policy["managed_roots"].append("linked.txt")
        self.write_policy()
        self.write_manifest()
        with self.assertRaises(release_module.ReleaseError):
            self.prepare()

    def test_interrupted_finalization_can_resume_after_confirmation(self):
        self.prepare()
        self.release.activate()
        state = self.release.state()
        state["phase"] = "finalizing"
        release_module.durable_json(self.release.state_file, state)
        self.assertEqual(self.release.finalize(True)["phase"], "confirmed")
        self.assertFalse((self.control / "candidate-test1").exists())

    def test_unsupported_atomic_exchange_fails_without_fallback(self):
        self.prepare()

        def unsupported_exchange(_left, _right):
            raise OSError(38, "renameat2 is unavailable")

        self.release.exchange = unsupported_exchange
        with self.assertRaises(release_module.ReleaseError):
            self.release.activate()
        self.assertEqual((self.public / "index.html").read_text(), "old index")
        self.assertEqual(self.release.status()["phase"], "rolled_back")

    def test_missing_index_and_invalid_paths_fail_before_switch(self):
        (self.stage / "index.html").unlink()
        with self.assertRaises(release_module.ReleaseError):
            self.prepare()
        with self.assertRaises(release_module.ReleaseError):
            self.release.prepare("../escape", self.stage)
        self.assertEqual((self.public / "index.html").read_text(), "old index")


@unittest.skipUnless(sys.platform == "linux", "real renameat2 and flock require Linux")
class LinuxKernelIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.fixture = ReleaseTest("test_confirmed_release_preserves_service_roots_and_old_assets")
        self.fixture.setUp()
        self.fixture.release = release_module.Release(self.fixture.site, self.fixture.control)

    def tearDown(self):
        self.fixture.tearDown()

    def test_real_kernel_exchange_and_rollback(self):
        fixture = self.fixture
        fixture.prepare()
        old_inode = fixture.public.stat().st_ino
        fixture.release.activate()
        self.assertNotEqual(fixture.public.stat().st_ino, old_inode)
        self.assertEqual((fixture.public / "index.html").read_text(), "new index")
        fixture.release.rollback()
        self.assertEqual(fixture.public.stat().st_ino, old_inode)
        self.assertEqual((fixture.public / "index.html").read_text(), "old index")

    def test_real_kernel_lock_rejects_another_operation(self):
        with release_module.operation_lock(self.fixture.control):
            with self.assertRaises(release_module.ReleaseError):
                with release_module.operation_lock(self.fixture.control):
                    pass


if __name__ == "__main__":
    unittest.main()
