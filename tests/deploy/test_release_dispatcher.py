"""Tests for the forced-command protocol; all paths are test-owned temporary paths."""

import contextlib
import errno
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("release_dispatcher", ROOT / "scripts/release_dispatcher.py")
dispatcher_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dispatcher_module)


@contextlib.contextmanager
def fake_lock(_control):
    yield


def fake_publish(temporary, final):
    # Windows tests cannot make hard links in the sandbox; O_EXCL still tests no overwrite.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(final, flags, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(temporary.read_bytes())


def fake_stage_remover(site, release_id):
    # Used only for test-owned temporary trees on Windows.
    stage = site / (".deploy-stage-" + release_id)
    if stage.exists():
        shutil.rmtree(stage)


def acl_bytes(entries, version=2):
    return struct.pack("<I", version) + b"".join(struct.pack("<HHI", *entry) for entry in entries)


class PosixAclTest(unittest.TestCase):
    UID = 12476
    UNDEFINED = 0xFFFFFFFF

    def safe_home(self):
        # user::---, nginx:--x, current user:rwx, group::---, mask::rwx, other::---.
        return [(1, 0, self.UNDEFINED), (2, 1, 998), (2, 7, self.UID),
                (4, 0, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)]

    def check(self, entries, mode=0o070, private=False, uid=None, owner=0):
        info = SimpleNamespace(st_mode=mode, st_uid=owner)
        with mock.patch.object(dispatcher_module.os, "getxattr", create=True, return_value=acl_bytes(entries)):
            dispatcher_module.check_access_permissions("/trusted", info, self.UID if uid is None else uid, require_private=private)

    def test_real_host_acl_mask_grants_only_approved_user_write(self):
        self.check(self.safe_home())

    def test_other_named_user_write_is_refused(self):
        entries = self.safe_home()
        entries.insert(3, (2, 2, 13000))
        with self.assertRaises(dispatcher_module.DispatchError):
            self.check(entries)

    def test_root_and_current_named_users_can_write(self):
        entries = [(1, 0, self.UNDEFINED), (2, 7, 0), (2, 7, self.UID),
                   (4, 0, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)]
        self.check(entries)

    def test_mask_removes_untrusted_write_permission(self):
        entries = [(1, 0, self.UNDEFINED), (2, 7, 998), (2, 5, self.UID),
                   (4, 2, self.UNDEFINED), (8, 2, 100), (16, 5, self.UNDEFINED), (32, 0, self.UNDEFINED)]
        self.check(entries, mode=0o050)

    def test_owning_group_named_group_and_other_writes_are_refused(self):
        fixtures = [
            ([(1, 0, self.UNDEFINED), (2, 7, self.UID), (4, 2, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)], 0o070),
            ([(1, 0, self.UNDEFINED), (2, 7, self.UID), (4, 0, self.UNDEFINED), (8, 2, 100), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)], 0o070),
            ([(1, 0, self.UNDEFINED), (2, 7, self.UID), (4, 0, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 2, self.UNDEFINED)], 0o072),
        ]
        for entries, mode in fixtures:
            with self.subTest(entries=entries), self.assertRaises(dispatcher_module.DispatchError):
                self.check(entries, mode)

    def test_private_control_refuses_others_even_read_or_search(self):
        with self.assertRaises(dispatcher_module.DispatchError):
            self.check(self.safe_home(), private=True)
        private_acl = [(1, 7, self.UNDEFINED), (2, 7, self.UID), (4, 0, self.UNDEFINED),
                       (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)]
        self.check(private_acl, mode=0o770, private=True)

    def test_acl_mode_mismatch_or_untrusted_owner_is_refused(self):
        with self.assertRaises(dispatcher_module.DispatchError):
            self.check(self.safe_home(), mode=0o050)
        with self.assertRaises(dispatcher_module.DispatchError):
            self.check(self.safe_home(), owner=13000)

    def test_missing_acl_uses_mode_but_unreadable_acl_fails_closed(self):
        info = SimpleNamespace(st_mode=0o700, st_uid=self.UID)
        with mock.patch.object(dispatcher_module.os, "getxattr", create=True, side_effect=OSError(errno.ENODATA, "no acl")):
            dispatcher_module.check_access_permissions("/trusted", info, self.UID, require_private=True)
            info.st_mode = 0o720
            with self.assertRaises(dispatcher_module.DispatchError):
                dispatcher_module.check_access_permissions("/trusted", info, self.UID)
        with mock.patch.object(dispatcher_module.os, "getxattr", create=True, side_effect=OSError(errno.EACCES, "denied")):
            with self.assertRaises(dispatcher_module.DispatchError):
                dispatcher_module.check_access_permissions("/trusted", info, self.UID)

    def test_malformed_unknown_incomplete_or_duplicate_acl_is_refused(self):
        valid = self.safe_home()
        malformed = [
            b"", b"\x02\x00", acl_bytes(valid, version=3), acl_bytes(valid)[:-1],
            acl_bytes([(1, 0, self.UNDEFINED), (2, 7, self.UID), (4, 0, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
            acl_bytes([(1, 0, self.UNDEFINED), (1, 0, self.UNDEFINED), (4, 0, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
            acl_bytes([(1, 0, self.UNDEFINED), (2, 7, self.UID), (2, 7, self.UID), (4, 0, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
            acl_bytes([(1, 0, self.UNDEFINED), (2, 8, self.UID), (4, 0, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
            acl_bytes([(1, 0, 0), (4, 0, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
            acl_bytes([(1, 0, self.UNDEFINED), (2, 7, self.UNDEFINED), (4, 0, self.UNDEFINED), (16, 7, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
            acl_bytes([(1, 0, self.UNDEFINED), (64, 0, self.UNDEFINED), (4, 0, self.UNDEFINED), (32, 0, self.UNDEFINED)]),
        ]
        for data in malformed:
            with self.subTest(length=len(data)), self.assertRaises(dispatcher_module.DispatchError):
                dispatcher_module.parse_posix_acl(data)


class FakeRelease:
    def __init__(self, site, control):
        self.site = site
        self.control = control
        self.state_file = control / "release-state.json"
        self.calls = []
        self.status_result = {"phase": "prepared", "layout": "old_live"}

    def state(self):
        self.calls.append(("state",))
        return {"id": "ok123"}

    def prepare(self, release_id, stage):
        self.calls.append(("prepare", release_id, stage))
        return {"phase": "prepared", "layout": "old_live"}

    def activate(self):
        self.calls.append(("activate",))
        return {"phase": "awaiting_verification", "layout": "new_live"}

    def status(self):
        self.calls.append(("status",))
        return self.status_result

    def rollback(self):
        self.calls.append(("rollback",))
        return {"phase": "rolled_back", "layout": "old_live"}

    def finalize(self, verification_confirmed):
        self.calls.append(("finalize", verification_confirmed))
        return {"phase": "confirmed", "layout": "new_live"}

    def cleanup(self):
        self.calls.append(("cleanup",))
        return {"phase": "cleaned"}


class DispatcherTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="dispatcher-test-", dir=os.environ.get("RELEASE_TEST_BASE"))
        self.root = Path(self.temporary.name).resolve()
        self.site = self.root / "site"
        self.control = self.root / "control"
        self.site.mkdir()
        self.control.mkdir(mode=0o700)
        self.release = FakeRelease(self.site, self.control)
        self.dispatcher = dispatcher_module.Dispatcher(self.site, self.control, lambda _site, _control: self.release, fake_lock, fake_publish, fake_stage_remover)
        self.manifest = {"version": 1, "files": {"index.html": hashlib.sha256(b"hello").hexdigest()}}

    def tearDown(self):
        self.temporary.cleanup()

    def request(self, operation, release_id="ok123", **extra):
        return {"op": operation, "id": release_id, **extra}

    def test_only_fixed_operations_are_routed_and_id_is_returned(self):
        state_file = self.control / "release-state.json"
        state_file.write_text("{}", encoding="utf-8")
        expected = {
            "activate": "awaiting_verification",
            "status": "prepared",
            "rollback": "rolled_back",
            "finalize": "confirmed",
            "cleanup": "cleaned",
        }
        for operation, phase in expected.items():
            if operation == "cleanup":
                self.release.status_result = {"phase": "rolled_back", "layout": "old_live"}
            extra = {"verification_confirmed": True} if operation == "finalize" else {}
            result = self.dispatcher.dispatch(self.request(operation, **extra))
            self.assertEqual(result["id"], "ok123")
            self.assertEqual(result["phase"], phase)
        self.assertIn(("finalize", True), self.release.calls)

    def test_prepare_derives_stage_from_trusted_site_and_id(self):
        result = self.dispatcher.dispatch(self.request("prepare"))
        self.assertEqual(result["phase"], "prepared")
        self.assertIn(("prepare", "ok123", self.site / ".deploy-stage-ok123"), self.release.calls)

    def test_different_id_never_reaches_mutating_release_method(self):
        (self.control / "release-state.json").write_text("{}", encoding="utf-8")
        for operation in ("activate", "status", "rollback", "finalize", "cleanup"):
            with self.subTest(operation=operation):
                self.release.calls.clear()
                extra = {"verification_confirmed": True} if operation == "finalize" else {}
                with self.assertRaises(dispatcher_module.DispatchError):
                    self.dispatcher.dispatch(self.request(operation, "another", **extra))
                self.assertEqual(self.release.calls, [("state",)])

    def test_status_without_state_reports_none(self):
        self.assertEqual(self.dispatcher.dispatch(self.request("status")), {"id": "ok123", "phase": "none", "layout": "none"})

    def test_cleanup_without_state_removes_only_matching_stage_and_manifest(self):
        self.dispatcher.dispatch(self.request("manifest", manifest=self.manifest))
        stage = self.site / ".deploy-stage-ok123"
        stage.mkdir()
        (stage / "index.html").write_text("uploaded", encoding="utf-8")
        other = self.site / ".deploy-stage-someone-else"
        other.mkdir()
        result = self.dispatcher.dispatch(self.request("cleanup"))
        self.assertEqual(result["phase"], "cleaned")
        self.assertFalse(stage.exists())
        self.assertFalse((self.control / "artifact-manifest-ok123.json").exists())
        self.assertTrue(other.is_dir())
        self.assertEqual(self.dispatcher.dispatch(self.request("cleanup"))["phase"], "cleaned")

    def test_cleanup_refuses_unmatched_stage_without_manifest(self):
        stage = self.site / ".deploy-stage-ok123"
        stage.mkdir()
        with self.assertRaises(dispatcher_module.DispatchError):
            self.dispatcher.dispatch(self.request("cleanup"))
        self.assertTrue(stage.is_dir())

    def test_candidate_without_state_is_not_deleted_or_mistaken_for_success(self):
        candidate = self.control / "candidate-ok123"
        candidate.mkdir()
        self.dispatcher.dispatch(self.request("manifest", manifest=self.manifest))
        self.assertEqual(self.dispatcher.dispatch(self.request("status"))["phase"], "orphaned")
        with self.assertRaises(dispatcher_module.DispatchError):
            self.dispatcher.dispatch(self.request("cleanup"))
        self.assertTrue(candidate.is_dir())
        self.assertTrue((self.control / "artifact-manifest-ok123.json").is_file())

    def test_cleanup_cannot_remove_active_transaction_artifacts(self):
        self.dispatcher.dispatch(self.request("manifest", manifest=self.manifest))
        (self.control / "release-state.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(dispatcher_module.DispatchError):
            self.dispatcher.dispatch(self.request("cleanup"))
        self.assertTrue((self.control / "artifact-manifest-ok123.json").is_file())

    def test_interrupted_cleanup_is_retryable_before_state_removal(self):
        self.dispatcher.dispatch(self.request("manifest", manifest=self.manifest))
        stage = self.site / ".deploy-stage-ok123"
        stage.mkdir()
        (self.control / "release-state.json").write_text("{}", encoding="utf-8")
        self.release.status_result = {"phase": "rolled_back", "layout": "old_live"}
        with mock.patch.object(self.release, "cleanup", side_effect=[dispatcher_module.DispatchError("interrupted"), {"phase": "cleaned"}]):
            with self.assertRaises(dispatcher_module.DispatchError):
                self.dispatcher.dispatch(self.request("cleanup"))
            self.assertFalse(stage.exists())
            self.assertFalse((self.control / "artifact-manifest-ok123.json").exists())
            self.assertEqual(self.dispatcher.dispatch(self.request("cleanup"))["phase"], "cleaned")

    def test_arbitrary_operation_path_and_invalid_ids_are_refused(self):
        invalid = [
            {"op": "exec", "id": "ok123", "command": "id"},
            {"op": "prepare", "id": "ok123", "path": "/etc"},
            {"op": "prepare", "id": "ok123", "site": "/tmp"},
            {"op": "prepare", "id": "../other"},
            {"op": "prepare", "id": "-bad"},
            {"op": "prepare", "id": "x" * 65},
            {"op": "prepare", "id": 123},
        ]
        for request in invalid:
            with self.subTest(request=request):
                with self.assertRaises(dispatcher_module.DispatchError):
                    self.dispatcher.dispatch(request)
        self.assertEqual(self.release.calls, [])

    def test_finalize_requires_explicit_boolean_confirmation(self):
        for invalid in (False, "true", 1, None):
            with self.assertRaises(dispatcher_module.DispatchError):
                self.dispatcher.dispatch(self.request("finalize", verification_confirmed=invalid))
        self.assertEqual(self.release.calls, [])

    def test_manifest_retry_is_idempotent_but_different_data_never_overwrites(self):
        request = self.request("manifest", manifest=self.manifest)
        self.assertFalse(self.dispatcher.dispatch(request)["existing"])
        stored = self.control / "artifact-manifest-ok123.json"
        before = stored.read_bytes()
        self.assertTrue(self.dispatcher.dispatch(request)["existing"])
        other = {"version": 1, "files": {"index.html": "0" * 64}}
        with self.assertRaises(dispatcher_module.DispatchError):
            self.dispatcher.dispatch(self.request("manifest", manifest=other))
        self.assertEqual(stored.read_bytes(), before)

    def test_concurrent_manifest_requests_do_not_overwrite(self):
        mutex = threading.Lock()

        @contextlib.contextmanager
        def lock(_control):
            with mutex:
                yield

        dispatcher = dispatcher_module.Dispatcher(self.site, self.control, lambda _s, _c: self.release, lock, fake_publish)
        barrier = threading.Barrier(3)
        outcomes = []

        def run():
            barrier.wait()
            try:
                outcomes.append(dispatcher.dispatch(self.request("manifest", manifest=self.manifest)))
            except Exception as error:
                outcomes.append(error)

        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(len(outcomes), 2)
        self.assertEqual(sorted(item["existing"] for item in outcomes), [False, True])

    def test_conflicting_concurrent_manifests_preserve_first_winner(self):
        mutex = threading.Lock()

        @contextlib.contextmanager
        def lock(_control):
            with mutex:
                yield

        dispatcher = dispatcher_module.Dispatcher(self.site, self.control, lambda _s, _c: self.release, lock, fake_publish)
        barrier = threading.Barrier(3)
        other = {"version": 1, "files": {"index.html": "0" * 64}}
        outcomes = []

        def run(manifest):
            barrier.wait()
            try:
                dispatcher.dispatch(self.request("manifest", manifest=manifest))
                outcomes.append(("stored", manifest))
            except dispatcher_module.DispatchError:
                outcomes.append(("refused", manifest))

        threads = [threading.Thread(target=run, args=(value,)) for value in (self.manifest, other)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(sorted(status for status, _ in outcomes), ["refused", "stored"])
        winner = next(manifest for status, manifest in outcomes if status == "stored")
        self.assertEqual(json.loads((self.control / "artifact-manifest-ok123.json").read_bytes()), winner)

    def test_manifest_rejects_bad_paths_types_and_hashes(self):
        bad_files = [
            {"../outside": "0" * 64, "index.html": "1" * 64},
            {"/absolute": "0" * 64, "index.html": "1" * 64},
            {"path\\evil": "0" * 64, "index.html": "1" * 64},
            {"index.html": "G" * 64},
            {"index.html": "0" * 64, "INDEX.HTML": "1" * 64},
            {"index.html": "0" * 64, "dir": "1" * 64, "dir/file": "2" * 64},
            {"index.html": "0" * 64, "Dir/file1": "1" * 64, "dir/file2": "2" * 64},
            {"index.html": "0" * 64, "x" * 129: "1" * 64},
            {"missing-index.txt": "0" * 64},
        ]
        for files in bad_files:
            with self.subTest(files=files):
                with self.assertRaises(dispatcher_module.DispatchError):
                    self.dispatcher.dispatch(self.request("manifest", manifest={"version": 1, "files": files}))
        self.assertEqual(list(self.control.iterdir()), [])

    def test_manifest_count_limit_stops_new_ids_not_identical_retry(self):
        with mock.patch.object(dispatcher_module, "MAX_MANIFESTS", 1):
            self.dispatcher.dispatch(self.request("manifest", manifest=self.manifest))
            self.assertTrue(self.dispatcher.dispatch(self.request("manifest", manifest=self.manifest))["existing"])
            with self.assertRaises(dispatcher_module.DispatchError):
                self.dispatcher.dispatch(self.request("manifest", "another", manifest=self.manifest))

    def test_request_size_bad_utf8_duplicate_keys_and_invalid_json_fail(self):
        with self.assertRaises(dispatcher_module.DispatchError):
            dispatcher_module.read_bounded(io.BytesIO(b"x" * (dispatcher_module.MAX_REQUEST_BYTES + 1)), dispatcher_module.MAX_REQUEST_BYTES)
        for data in (b"\xff", b"{", b'{"op":"status","op":"cleanup","id":"x"}', b'{"x": NaN}'):
            with self.subTest(data=data):
                with self.assertRaises(dispatcher_module.DispatchError):
                    dispatcher_module.parse_json(data)

    def test_ssh_original_command_rejects_arbitrary_shell_command_before_read(self):
        class NoRead:
            @property
            def buffer(self):
                raise AssertionError("stdin must not be read")

        stderr = io.StringIO()
        with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "rm -rf /"}), mock.patch.object(sys, "stdin", NoRead()), contextlib.redirect_stderr(stderr):
            self.assertEqual(dispatcher_module.main(["--config", "not-used"]), 1)
        self.assertIn("not allowed", stderr.getvalue())


@unittest.skipUnless(sys.platform == "linux", "real file publication and flock require Linux")
class LinuxDispatcherIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="dispatcher-linux-test-", dir=os.environ.get("RELEASE_TEST_BASE"))
        self.root = Path(self.temporary.name).resolve()
        self.site = self.root / "site"
        self.control = self.root / "control"
        (self.site / "public_html").mkdir(parents=True)
        self.control.mkdir(mode=0o700)
        stage = self.site / ".deploy-stage-test1"
        stage.mkdir()
        (self.site / "public_html/index.html").write_text("old", encoding="utf-8")
        (stage / "index.html").write_text("new", encoding="utf-8")
        (self.control / "release-policy.json").write_text(json.dumps({"managed_roots": ["index.html"], "static_passthrough_roots": [], "retained_paths": []}), encoding="utf-8")
        module_spec = importlib.util.spec_from_file_location("release_transaction", ROOT / "scripts/release_transaction.py")
        self.release_module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(self.release_module)
        self.dispatcher = dispatcher_module.Dispatcher(self.site, self.control, self.release_module.Release)

    def tearDown(self):
        self.temporary.cleanup()

    def test_real_manifest_publish_lock_exchange_and_rollback(self):
        manifest = {"version": 1, "files": {"index.html": hashlib.sha256(b"new").hexdigest()}}
        self.assertFalse(self.dispatcher.dispatch({"op": "manifest", "id": "test1", "manifest": manifest})["existing"])
        self.assertTrue(self.dispatcher.dispatch({"op": "manifest", "id": "test1", "manifest": manifest})["existing"])
        self.assertEqual(self.dispatcher.dispatch({"op": "prepare", "id": "test1"})["phase"], "prepared")
        self.assertEqual(self.dispatcher.dispatch({"op": "activate", "id": "test1"})["layout"], "new_live")
        self.assertEqual((self.site / "public_html/index.html").read_text(), "new")
        self.assertEqual(self.dispatcher.dispatch({"op": "rollback", "id": "test1"})["layout"], "old_live")
        self.assertEqual((self.site / "public_html/index.html").read_text(), "old")
        self.assertEqual(self.dispatcher.dispatch({"op": "cleanup", "id": "test1"})["phase"], "cleaned")

    def test_real_dispatcher_lock_rejects_another_request(self):
        with dispatcher_module.dispatcher_lock(self.control):
            with self.assertRaises(dispatcher_module.DispatchError):
                self.dispatcher.dispatch({"op": "status", "id": "test1"})

    def test_manifest_symlink_does_not_overwrite_external_file(self):
        target = self.root / "external.txt"
        target.write_text("untouched", encoding="utf-8")
        (self.control / "artifact-manifest-test1.json").symlink_to(target)
        manifest = {"version": 1, "files": {"index.html": hashlib.sha256(b"new").hexdigest()}}
        with self.assertRaises((OSError, dispatcher_module.DispatchError)):
            self.dispatcher.dispatch({"op": "manifest", "id": "test1", "manifest": manifest})
        self.assertEqual(target.read_text(), "untouched")

    def test_cleanup_rejects_stage_root_symlink(self):
        stage = self.site / ".deploy-stage-test1"
        stage.rename(self.site / "original-stage")
        target = self.root / "external-dir"
        target.mkdir()
        (target / "keep.txt").write_text("untouched", encoding="utf-8")
        stage.symlink_to(target, target_is_directory=True)
        manifest = {"version": 1, "files": {"index.html": hashlib.sha256(b"new").hexdigest()}}
        self.dispatcher.dispatch({"op": "manifest", "id": "test1", "manifest": manifest})
        with self.assertRaises(dispatcher_module.DispatchError):
            self.dispatcher.dispatch({"op": "cleanup", "id": "test1"})
        self.assertEqual((target / "keep.txt").read_text(), "untouched")

    def test_cleanup_unlinks_nested_symlinks_without_following_them(self):
        stage = self.site / ".deploy-stage-test1"
        target = self.root / "external-dir"
        target.mkdir()
        (target / "keep.txt").write_text("untouched", encoding="utf-8")
        (stage / "link").symlink_to(target, target_is_directory=True)
        manifest = {"version": 1, "files": {"index.html": hashlib.sha256(b"new").hexdigest()}}
        self.dispatcher.dispatch({"op": "manifest", "id": "test1", "manifest": manifest})
        self.dispatcher.dispatch({"op": "cleanup", "id": "test1"})
        self.assertFalse(stage.exists())
        self.assertEqual((target / "keep.txt").read_text(), "untouched")

    def test_cleanup_resumes_if_discarded_candidate_was_already_removed(self):
        manifest = {"version": 1, "files": {"index.html": hashlib.sha256(b"new").hexdigest()}}
        self.dispatcher.dispatch({"op": "manifest", "id": "test1", "manifest": manifest})
        self.dispatcher.dispatch({"op": "prepare", "id": "test1"})
        self.dispatcher.dispatch({"op": "activate", "id": "test1"})
        self.dispatcher.dispatch({"op": "rollback", "id": "test1"})
        self.release_module.remove_owned(self.control / "candidate-test1", self.control, "candidate-test1")
        status = self.dispatcher.dispatch({"op": "status", "id": "test1"})
        self.assertEqual((status["phase"], status["layout"], status["cleanup_pending"]), ("rolled_back", "old_live", True))
        self.assertEqual(self.dispatcher.dispatch({"op": "cleanup", "id": "test1"})["phase"], "cleaned")
        self.assertEqual(self.dispatcher.dispatch({"op": "status", "id": "test1"})["phase"], "none")

    def test_isolated_cli_reads_only_trusted_config_and_exact_ssh_command(self):
        script = self.control / "release_dispatcher.py"
        shutil.copy2(ROOT / "scripts/release_dispatcher.py", script)
        library = self.control / "release_transaction.py"
        shutil.copy2(ROOT / "scripts/release_transaction.py", library)
        # Model a protected installation even when the source checkout has permissive modes.
        script.chmod(0o600)
        library.chmod(0o600)
        config = self.control / "dispatcher.json"
        config.write_text(json.dumps({"site": str(self.site), "control": str(self.control)}), encoding="utf-8")
        config.chmod(0o600)
        env = dict(os.environ, SSH_ORIGINAL_COMMAND="release-v1")
        command = [sys.executable, "-I", "-S", str(script), "--config", str(config)]
        output = subprocess.run(command, input=b'{"op":"status","id":"test1"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=15, check=False)
        self.assertEqual(output.returncode, 0, output.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(json.loads(output.stdout)["result"], {"id": "test1", "phase": "none", "layout": "none"})
        env["SSH_ORIGINAL_COMMAND"] = "id"
        refused = subprocess.run(command, input=b'{"op":"status","id":"test1"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=15, check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertFalse(json.loads(refused.stderr)["ok"])

    def test_trusted_code_chain_rejects_world_writable_file(self):
        script = self.control / "unsafe.py"
        script.write_text("pass\n", encoding="utf-8")
        script.chmod(0o666)
        with self.assertRaises(dispatcher_module.DispatchError):
            dispatcher_module.check_secure_chain(script)


if __name__ == "__main__":
    unittest.main()
