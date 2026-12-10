#!/usr/bin/env python3
"""Prepare and exchange static-site directories without replacing public_html by a symlink.

See docs/release-transaction.md before using this tool.  The caller is responsible
for trusted artifact transport and for verifying the actual site after activation.
"""

import argparse
import contextlib
import ctypes
import errno
import filecmp
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import stat
import sys
import uuid
from pathlib import Path


class ReleaseError(RuntimeError):
    pass


def fail(message):
    raise ReleaseError(message)


def real_directory(path, label):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        fail(f"{label} must be an existing absolute, real directory")
    return path.resolve(strict=True)


def contains(parent, child):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def identity(path):
    if path.is_symlink() or not path.is_dir():
        fail(f"not a real directory: {path}")
    info = path.stat()
    return [info.st_dev, info.st_ino]


def safe_relative(value):
    if not isinstance(value, str) or not value or "\\" in value:
        fail("policy paths must be nonempty relative POSIX paths")
    parts = value.split("/")
    if any(not p or p in (".", "..") or not re.fullmatch(r"[A-Za-z0-9._-]+", p) for p in parts):
        fail(f"invalid policy path: {value!r}")
    return tuple(parts)


def scan_tree(root, allow_symlinks):
    """Reject non-regular objects and crossed filesystems without following links."""
    device = root.lstat().st_dev
    for current, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            path = Path(current) / name
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                if not allow_symlinks:
                    fail(f"symlink is not allowed in staged or retained files: {path}")
                continue
            if info.st_dev != device:
                fail(f"cross-filesystem entry is not allowed: {path}")
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                fail(f"special file is not supported: {path}")
            if not allow_symlinks and stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
                fail(f"hard-linked staged or retained file is not allowed: {path}")


def rename_exchange(left, right):
    """Linux RENAME_EXCHANGE; x86_64 syscall fallback for older glibc."""
    if sys.platform != "linux":
        fail("atomic exchange requires Linux")
    libc = ctypes.CDLL(None, use_errno=True)
    a, b = os.fsencode(left), os.fsencode(right)
    if hasattr(libc, "renameat2"):
        fn = libc.renameat2
        fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        fn.restype = ctypes.c_int
        result = fn(-100, a, -100, b, 2)
    elif platform.machine().lower() in ("x86_64", "amd64"):
        # Older CentOS glibc does not export renameat2, though the kernel can support it.
        fn = libc.syscall
        fn.restype = ctypes.c_long
        result = fn(ctypes.c_long(316), ctypes.c_int(-100), ctypes.c_char_p(a),
                    ctypes.c_int(-100), ctypes.c_char_p(b), ctypes.c_uint(2))
    else:
        fail("renameat2 is unavailable on this architecture and libc")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


@contextlib.contextmanager
def operation_lock(control):
    if sys.platform != "linux":
        fail("deployment operations require Linux")
    import fcntl
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(control / ".release.lock", flags, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fail("another release operation is running")
        yield
    finally:
        os.close(fd)


def durable_json(path, value):
    temporary = path.parent / (".release-state-" + uuid.uuid4().hex)
    try:
        with temporary.open("x", encoding="utf-8") as out:
            json.dump(value, out, sort_keys=True)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
        if sys.platform == "linux":
            fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        if temporary.exists():
            temporary.unlink()


def remove_owned(path, parent, expected_name):
    """Removal is restricted to a known direct child of the validated control dir."""
    if path.parent != parent or path.name != expected_name or path.is_symlink():
        fail("unsafe candidate removal refused")
    if path.exists():
        if not path.is_dir():
            fail("candidate is not a real directory")
        shutil.rmtree(path)


def remove_managed(path, parent):
    if path.parent != parent:
        fail("unsafe managed path refused")
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        fail(f"unsupported managed path: {path}")


def merge_retained(old, new):
    """Retain old resources; reject incompatible JS/CSS/font/wasm URL collisions."""
    if not old.exists():
        return
    if old.is_symlink():
        fail(f"retained path is a symlink: {old}")
    if old.is_file():
        if not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, new)
        elif not new.is_file():
            fail(f"retained file conflicts with a directory: {new}")
        elif old.suffix.lower() in {".js", ".mjs", ".css", ".woff", ".woff2", ".ttf", ".otf", ".wasm"} and not filecmp.cmp(old, new, shallow=False):
            fail(f"immutable resource URL has different content: {new}")
        return
    if not old.is_dir():
        fail(f"unsupported retained path: {old}")
    scan_tree(old, allow_symlinks=False)
    if new.exists() and not new.is_dir():
        fail(f"retained directory conflicts with a file: {new}")
    new.mkdir(parents=True, exist_ok=True)
    for item in old.iterdir():
        merge_retained(item, new / item.name)


def tree_digest(root):
    """Fingerprint protected entries without following symbolic links."""
    digest = hashlib.sha256()

    def field(value):
        digest.update(len(value).to_bytes(8, "big"))
        digest.update(value)

    def add(path, relative):
        info = path.lstat()
        field(os.fsencode(relative))
        field(str(stat.S_IMODE(info.st_mode)).encode())
        if stat.S_ISLNK(info.st_mode):
            field(b"link")
            field(os.fsencode(os.readlink(path)))
        elif stat.S_ISREG(info.st_mode):
            field(b"file")
            field(bytes.fromhex(file_sha256(path)))
        elif stat.S_ISDIR(info.st_mode):
            field(b"directory")
            for entry in sorted(path.iterdir(), key=lambda p: os.fsencode(p.name)):
                add(entry, relative + "/" + entry.name)
        else:
            fail(f"unsupported protected path: {path}")

    add(root, "")
    return digest.digest()


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verified_artifact(stage, manifest_path):
    """The manifest must arrive through a trusted channel, outside FTP's root."""
    if manifest_path.is_symlink() or not manifest_path.is_file():
        fail("trusted artifact manifest is missing")
    with manifest_path.open(encoding="utf-8") as source:
        manifest = json.load(source)
    expected = manifest.get("files")
    if not isinstance(expected, dict) or not expected:
        fail("artifact manifest must contain a nonempty files mapping")
    for relative, value in expected.items():
        safe_relative(relative)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            fail("artifact manifest contains an invalid SHA-256 value")
    actual = {}
    for current, _dirs, files in os.walk(stage, followlinks=False):
        for name in files:
            path = Path(current) / name
            relative = path.relative_to(stage).as_posix()
            safe_relative(relative)
            actual[relative] = file_sha256(path)
    if actual != expected:
        fail("staged files do not match the trusted artifact manifest")
    return expected


def verify_live_artifact(root, manifest_path, manifest_hash):
    if manifest_path.is_symlink() or not manifest_path.is_file() or file_sha256(manifest_path) != manifest_hash:
        fail("trusted artifact manifest changed after preparation")
    with manifest_path.open(encoding="utf-8") as source:
        expected = json.load(source)["files"]
    for relative, expected_hash in expected.items():
        parts = safe_relative(relative)
        for i in range(1, len(parts) + 1):
            if root.joinpath(*parts[:i]).is_symlink():
                fail("active artifact unexpectedly contains a symlink")
        path = root.joinpath(*parts)
        if not path.is_file() or file_sha256(path) != expected_hash:
            fail("active files do not match the trusted artifact manifest")


class Release:
    def __init__(self, site, control, exchange=rename_exchange, lock=operation_lock):
        self.site = real_directory(site, "site directory")
        self.control = real_directory(control, "control directory")
        if contains(self.site, self.control) or contains(self.control, self.site):
            fail("site and control directories must not contain one another")
        if sys.platform == "linux" and stat.S_IMODE(self.control.stat().st_mode) & 0o022:
            fail("control directory must not be writable by group or others")
        if self.site.stat().st_dev != self.control.stat().st_dev:
            fail("site and control directory must be on the same filesystem")
        self.public = self.site / "public_html"
        if identity(self.public)[0] != self.site.stat().st_dev:
            fail("public_html must be on the site directory's filesystem")
        self.state_file = self.control / "release-state.json"
        self.exchange = exchange
        self.lock = lock

    def state(self):
        if self.state_file.is_symlink() or not self.state_file.is_file():
            fail("no release transaction exists")
        with self.state_file.open(encoding="utf-8") as source:
            state = json.load(source)
        if state.get("site") != str(self.site) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", state.get("id", "")):
            fail("invalid transaction state")
        return state

    def candidate(self, state):
        return self.control / ("candidate-" + state["id"])

    def layout(self, state):
        candidate = self.candidate(state)
        missing = not candidate.exists() and not candidate.is_symlink()
        if state.get("phase") == "confirmed" and missing:
            if identity(self.public) != state["new_id"]:
                fail("confirmed live directory identity changed")
            return "confirmed"
        if state.get("phase") == "finalizing" and missing:
            if identity(self.public) != state["new_id"]:
                fail("live directory identity changed during finalization")
            return "new_live"
        live, other = identity(self.public), identity(candidate)
        if live == state["old_id"] and other == state["new_id"]:
            return "old_live"
        if live == state["new_id"] and other == state["old_id"]:
            return "new_live"
        fail("directory identities changed; manual inspection is required")

    def check_passthrough(self, state):
        candidate = self.candidate(state)
        for name in state["protected"]:
            old, new = self.public / name, candidate / name
            old_exists = old.exists() or old.is_symlink()
            new_exists = new.exists() or new.is_symlink()
            if old_exists != new_exists or (old_exists and tree_digest(old) != tree_digest(new)):
                fail("protected contents changed during the release; manual inspection is required")

    def prepare(self, release_id, stage):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", release_id):
            fail("release ID must use letters, digits, underscore or hyphen")
        stage = real_directory(stage, "stage directory")
        if stage.parent != self.site or stage.name != ".deploy-stage-" + release_id:
            fail("stage must be the expected direct child of the site directory")
        with self.lock(self.control):
            if self.state_file.exists() or self.state_file.is_symlink():
                fail("an earlier transaction must be resolved first")
            policy_path = self.control / "release-policy.json"
            if policy_path.is_symlink() or not policy_path.is_file():
                fail("trusted release-policy.json is missing")
            with policy_path.open(encoding="utf-8") as source:
                policy = json.load(source)
            managed = [safe_relative(x) for x in policy.get("managed_roots", [])]
            protected = [safe_relative(x) for x in policy.get("static_passthrough_roots", [])]
            retained = [safe_relative(x) for x in policy.get("retained_paths", [])]
            if not managed or any(len(x) != 1 for x in managed + protected):
                fail("managed and static passthrough entries must be top-level names")
            managed_names = {x[0] for x in managed}
            protected_names = {x[0] for x in protected}
            if ".well-known" in managed_names or managed_names & protected_names:
                fail("protected roots cannot also be managed")
            if any(x[0] not in managed_names for x in retained):
                fail("retained paths must be inside managed roots")
            old_names = {p.name for p in self.public.iterdir()}
            new_names = {p.name for p in stage.iterdir()}
            if not new_names <= managed_names:
                fail("stage contains roots not explicitly managed by the policy")
            if not old_names <= managed_names | protected_names:
                fail("existing roots must be inventoried in the trusted policy")
            if not (stage / "index.html").is_file() or (stage / "index.html").stat().st_size == 0:
                fail("stage must include a nonempty index.html")
            scan_tree(self.public, allow_symlinks=True)
            scan_tree(stage, allow_symlinks=False)
            manifest_path = self.control / ("artifact-manifest-" + release_id + ".json")
            artifact = verified_artifact(stage, manifest_path)
            manifest_hash = file_sha256(manifest_path)
            candidate = self.control / ("candidate-" + release_id)
            if candidate.exists() or candidate.is_symlink():
                fail("candidate already exists")
            try:
                shutil.copytree(self.public, candidate, symlinks=True, copy_function=shutil.copy2)
                old_meta, new_meta = self.public.stat(), candidate.stat()
                if (old_meta.st_uid, old_meta.st_gid, stat.S_IMODE(old_meta.st_mode)) != (new_meta.st_uid, new_meta.st_gid, stat.S_IMODE(new_meta.st_mode)):
                    fail("candidate ownership or mode differs from public_html")
                for name in managed_names:
                    remove_managed(candidate / name, candidate)
                # Copy only trusted manifest entries, never newly introduced FTP files.
                for relative, expected_hash in sorted(artifact.items()):
                    source = stage.joinpath(*safe_relative(relative))
                    target = candidate.joinpath(*safe_relative(relative))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    parent = target.parent
                    while parent != candidate:
                        if parent.is_symlink():
                            fail("candidate path unexpectedly contains a symlink")
                        parent.chmod(0o755)
                        parent = parent.parent
                    shutil.copy2(source, target, follow_symlinks=False)
                    if target.is_symlink() or not target.is_file() or file_sha256(target) != expected_hash:
                        fail("candidate differs from the trusted artifact manifest")
                    target.chmod(0o644)
                for parts in retained:
                    for i in range(1, len(parts) + 1):
                        if self.public.joinpath(*parts[:i]).is_symlink():
                            fail("retained paths cannot pass through symlinks")
                    merge_retained(self.public.joinpath(*parts), candidate.joinpath(*parts))
                state = {"id": release_id, "site": str(self.site), "phase": "prepared", "protected": sorted(protected_names), "manifest_hash": manifest_hash,
                         "old_id": identity(self.public), "new_id": identity(candidate)}
                durable_json(self.state_file, state)
            except BaseException:
                if candidate.exists() and not self.state_file.exists():
                    remove_owned(candidate, self.control, "candidate-" + release_id)
                raise
            return {"phase": "prepared", "layout": self.layout(state)}

    def activate(self):
        with self.lock(self.control):
            state = self.state()
            if state["phase"] != "prepared" or self.layout(state) != "old_live":
                fail("transaction is not in the prepared state")
            self.check_passthrough(state)
            verify_live_artifact(self.candidate(state), self.control / ("artifact-manifest-" + state["id"] + ".json"), state["manifest_hash"])
            try:
                self.exchange(self.public, self.candidate(state))
                if self.layout(state) != "new_live":
                    fail("exchange result is unexpected; retain both directories")
                state["phase"] = "awaiting_verification"
                durable_json(self.state_file, state)
                return {"phase": state["phase"], "layout": "new_live"}
            except BaseException as original:
                try:
                    if self.layout(state) == "new_live":
                        self.check_passthrough(state)
                        self.exchange(self.public, self.candidate(state))
                    if self.layout(state) != "old_live":
                        fail("old version was not restored")
                    state["phase"] = "rolled_back"
                    durable_json(self.state_file, state)
                except BaseException as restore_error:
                    raise ReleaseError("activation failed and automatic rollback could not be verified; retain both directories") from restore_error
                raise ReleaseError("activation failed; the old directory was restored") from original

    def rollback(self):
        with self.lock(self.control):
            state = self.state()
            if state["phase"] in ("finalizing", "confirmed"):
                fail("backup deletion has begun; automatic rollback is unavailable")
            layout = self.layout(state)
            if layout == "new_live":
                self.check_passthrough(state)
                self.exchange(self.public, self.candidate(state))
            if self.layout(state) != "old_live":
                fail("rollback result is unexpected; retain both directories")
            state["phase"] = "rolled_back"
            durable_json(self.state_file, state)
            return {"phase": state["phase"], "layout": "old_live"}

    def finalize(self, verification_confirmed):
        if not verification_confirmed:
            fail("explicit successful verification confirmation is required")
        with self.lock(self.control):
            state = self.state()
            if state["phase"] == "awaiting_verification":
                if self.layout(state) != "new_live":
                    fail("cannot confirm without an active new version and intact old backup")
                verify_live_artifact(self.public, self.control / ("artifact-manifest-" + state["id"] + ".json"), state["manifest_hash"])
                state["phase"] = "finalizing"
                durable_json(self.state_file, state)
            elif state["phase"] != "finalizing" or self.layout(state) != "new_live":
                fail("transaction cannot be finalized")
            remove_owned(self.candidate(state), self.control, "candidate-" + state["id"])
            state["phase"] = "confirmed"
            durable_json(self.state_file, state)
            return {"phase": "confirmed", "layout": "new_live"}

    def status(self):
        with self.lock(self.control):
            state = self.state()
            return {"phase": state["phase"], "layout": self.layout(state)}

    def cleanup(self):
        """Clear a completed or rolled-back transaction, never an old backup."""
        with self.lock(self.control):
            state = self.state()
            candidate = self.candidate(state)
            if state["phase"] == "rolled_back" and self.layout(state) == "old_live":
                remove_owned(candidate, self.control, "candidate-" + state["id"])
            elif state["phase"] == "confirmed" and self.layout(state) == "confirmed":
                pass
            else:
                fail("only confirmed or rolled-back transactions can be cleaned up")
            self.state_file.unlink()
            return {"phase": "cleaned"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True)
    parser.add_argument("--control", required=True)
    actions = parser.add_subparsers(dest="action", required=True)
    prepare = actions.add_parser("prepare")
    prepare.add_argument("--id", required=True)
    prepare.add_argument("--stage", required=True)
    actions.add_parser("activate")
    actions.add_parser("rollback")
    actions.add_parser("status")
    actions.add_parser("cleanup")
    finalize = actions.add_parser("finalize")
    finalize.add_argument("--verification-confirmed", action="store_true")
    args = parser.parse_args()
    def request_shutdown(signum, _frame):
        raise ReleaseError(f"termination requested (signal {signum})")
    if sys.platform == "linux":
        signal.signal(signal.SIGTERM, request_shutdown)
        signal.signal(signal.SIGHUP, request_shutdown)
    try:
        release = Release(args.site, args.control)
        if args.action == "prepare":
            result = release.prepare(args.id, args.stage)
        elif args.action == "finalize":
            result = release.finalize(args.verification_confirmed)
        else:
            result = getattr(release, args.action)()
        print(json.dumps(result, sort_keys=True))
    except (ReleaseError, OSError, ValueError, json.JSONDecodeError) as error:
        print(f"release error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
