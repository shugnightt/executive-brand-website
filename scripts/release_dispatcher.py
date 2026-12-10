#!/usr/bin/env python3
"""Restricted SSH forced-command interface for release_transaction.py.

Install only in a server-side directory outside the FTP account's root. Invoke
with an absolute interpreter path and Python's -I -S flags. The only accepted
SSH_ORIGINAL_COMMAND is the literal 'release-v1'; requests arrive on stdin.
See docs/release-dispatcher.md for the protocol and its security assumptions.
"""

import argparse
import contextlib
import errno
import importlib.util
import json
import os
import re
import shutil
import signal
import stat
import struct
import sys
import uuid
from pathlib import Path


MAX_REQUEST_BYTES = 4 * 1024 * 1024
MAX_CONFIG_BYTES = 16 * 1024
MAX_FILES = 20000
MAX_MANIFESTS = 256
MAX_PATH_LENGTH = 512
MAX_COMPONENT_LENGTH = 128
MAX_DEPTH = 16
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
COMPONENT_PATTERN = re.compile(r"[A-Za-z0-9._-]+\Z")
HASH_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
ACL_XATTR_VERSION = 0x0002
ACL_UNDEFINED_ID = 0xFFFFFFFF
ACL_USER_OBJ, ACL_USER, ACL_GROUP_OBJ, ACL_GROUP, ACL_MASK, ACL_OTHER = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20)
MAX_ACL_ENTRIES = 1024


class DispatchError(RuntimeError):
    pass


def fail(message):
    raise DispatchError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail("duplicate JSON field")
        result[key] = value
    return result


def reject_constant(_value):
    fail("non-finite JSON numbers are not allowed")


def parse_json(data):
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError):
        fail("invalid UTF-8 JSON")


def read_bounded(stream, limit):
    data = stream.read(limit + 1)
    if not isinstance(data, bytes) or len(data) > limit:
        fail("request exceeds the size limit")
    return data


def validate_id(value):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        fail("invalid release ID")
    return value


def validate_manifest(value):
    if not isinstance(value, dict) or set(value) != {"version", "files"}:
        fail("invalid manifest fields")
    if type(value["version"]) is not int or value["version"] != 1:
        fail("unsupported manifest version")
    files = value["files"]
    if not isinstance(files, dict) or not files or len(files) > MAX_FILES or "index.html" not in files:
        fail("invalid manifest file list")
    folded = set()
    prefixes = {}
    all_files = {name.casefold() for name in files if isinstance(name, str)}
    for relative, digest in files.items():
        if not isinstance(relative, str) or len(relative) > MAX_PATH_LENGTH:
            fail("invalid manifest path")
        parts = relative.split("/")
        if len(parts) > MAX_DEPTH or any(not part or part in (".", "..") or len(part) > MAX_COMPONENT_LENGTH or not COMPONENT_PATTERN.fullmatch(part) for part in parts):
            fail("invalid manifest path")
        if any("/".join(parts[:index]).casefold() in all_files for index in range(1, len(parts))):
            fail("manifest file and directory paths conflict")
        for index in range(1, len(parts) + 1):
            prefix = "/".join(parts[:index])
            key = prefix.casefold()
            if key in prefixes and prefixes[key] != prefix:
                fail("manifest contains case-colliding paths")
            prefixes[key] = prefix
        folded_name = relative.casefold()
        if folded_name in folded:
            fail("manifest contains case-colliding paths")
        folded.add(folded_name)
        if not isinstance(digest, str) or not HASH_PATTERN.fullmatch(digest):
            fail("invalid manifest SHA-256")
    return {"version": 1, "files": files}


def validate_request(value):
    if not isinstance(value, dict):
        fail("request must be a JSON object")
    op = value.get("op")
    if not isinstance(op, str):
        fail("invalid operation")
    allowed = {"manifest", "prepare", "activate", "status", "rollback", "finalize", "cleanup"}
    if op not in allowed:
        fail("operation is not allowed")
    required = {"op", "id"}
    if op == "manifest":
        required.add("manifest")
    if op == "finalize":
        required.add("verification_confirmed")
    if set(value) != required:
        fail("unexpected or missing request fields")
    validate_id(value["id"])
    if op == "manifest":
        validate_manifest(value["manifest"])
    if op == "finalize" and value["verification_confirmed"] is not True:
        fail("external verification confirmation is required")
    return value


def canonical_manifest(value):
    return (json.dumps(validate_manifest(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


def is_within(parent, child):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def parse_posix_acl(data):
    """Decode and validate Linux system.posix_acl_access xattr v2."""
    if not isinstance(data, bytes) or len(data) < 4 or (len(data) - 4) % 8:
        fail("invalid POSIX access ACL encoding")
    count = (len(data) - 4) // 8
    if count < 3 or count > MAX_ACL_ENTRIES or struct.unpack_from("<I", data, 0)[0] != ACL_XATTR_VERSION:
        fail("unsupported POSIX access ACL")
    order = {ACL_USER_OBJ: 0, ACL_USER: 1, ACL_GROUP_OBJ: 2, ACL_GROUP: 3, ACL_MASK: 4, ACL_OTHER: 5}
    singletons, named = {}, []
    last_order = -1
    last_ids = {ACL_USER: -1, ACL_GROUP: -1}
    for offset in range(4, len(data), 8):
        tag, permissions, identifier = struct.unpack_from("<HHI", data, offset)
        if tag not in order or permissions & ~0x7 or order[tag] < last_order:
            fail("invalid POSIX access ACL entry")
        last_order = order[tag]
        if tag in (ACL_USER, ACL_GROUP):
            if identifier == ACL_UNDEFINED_ID or identifier <= last_ids[tag]:
                fail("invalid POSIX access ACL qualifier")
            last_ids[tag] = identifier
            named.append((tag, identifier, permissions))
        else:
            if identifier != ACL_UNDEFINED_ID or tag in singletons:
                fail("invalid POSIX access ACL singleton")
            singletons[tag] = permissions
    if any(tag not in singletons for tag in (ACL_USER_OBJ, ACL_GROUP_OBJ, ACL_OTHER)):
        fail("incomplete POSIX access ACL")
    if named and ACL_MASK not in singletons:
        fail("POSIX access ACL mask is missing")
    return singletons, named


def check_access_permissions(path, info, uid, require_private=False):
    """Permit writes only for root/current UID; private control grants no other access."""
    if info.st_uid not in (0, uid):
        fail("trusted path has an unexpected owner")
    try:
        raw_acl = os.getxattr(path, "system.posix_acl_access", follow_symlinks=False)
    except OSError as error:
        no_acl = {getattr(errno, "ENODATA", -1), getattr(errno, "ENOATTR", -1),
                  getattr(errno, "ENOTSUP", -1), getattr(errno, "EOPNOTSUPP", -1)}
        if error.errno not in no_acl:
            fail("cannot read POSIX access ACL")
        allowed_mask = 0o077 if require_private else 0o022
        if info.st_mode & allowed_mask:
            fail("trusted path has unsafe permissions")
        return
    entries, named = parse_posix_acl(raw_acl)
    mode = stat.S_IMODE(info.st_mode)
    mask = entries.get(ACL_MASK, entries[ACL_GROUP_OBJ])
    if ((mode >> 6) & 7) != entries[ACL_USER_OBJ] or ((mode >> 3) & 7) != mask or (mode & 7) != entries[ACL_OTHER]:
        fail("POSIX access ACL does not match the file mode")
    forbidden = 0o7 if require_private else 0o2
    if entries[ACL_OTHER] & forbidden or entries[ACL_GROUP_OBJ] & mask & forbidden:
        fail("trusted path grants unsafe group or other access")
    for tag, identifier, permissions in named:
        if tag == ACL_GROUP or (tag == ACL_USER and identifier not in (0, uid)):
            if permissions & mask & forbidden:
                fail("trusted path grants unsafe named ACL access")


def check_secure_chain(path, require_private=False):
    """Reject mutable or symlinked trusted paths on Linux."""
    path = Path(path)
    if not path.is_absolute():
        fail("trusted path must be absolute")
    if sys.platform != "linux":
        fail("the forced-command interface requires Linux")
    current = path
    uid = os.geteuid()
    while True:
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode):
            fail("trusted path must not contain symlinks")
        if info.st_uid not in (0, uid):
            fail("trusted path has an unexpected owner")
        # A root-owned sticky directory protects entries owned by other users.
        sticky_root_dir = stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and bool(info.st_mode & stat.S_ISVTX)
        private_here = current == path and require_private
        if not sticky_root_dir or private_here:
            check_access_permissions(current, info, uid, require_private=private_here)
        if current.parent == current:
            break
        current = current.parent
    return path.resolve(strict=True)


def load_config(config_path, script_path):
    config_path = check_secure_chain(config_path)
    script_path = check_secure_chain(script_path)
    if not config_path.is_file() or not script_path.is_file():
        fail("trusted configuration or program is not a regular file")
    with config_path.open("rb") as source:
        config = parse_json(read_bounded(source, MAX_CONFIG_BYTES))
    if not isinstance(config, dict) or set(config) != {"site", "control"}:
        fail("invalid trusted configuration")
    if not all(isinstance(config[k], str) and config[k] for k in ("site", "control")):
        fail("invalid trusted configuration paths")
    raw_site = Path(config["site"])
    if not raw_site.is_absolute() or raw_site.is_symlink() or not raw_site.is_dir():
        fail("configured site must be a real absolute directory")
    site = raw_site.resolve(strict=True)
    control = check_secure_chain(config["control"], require_private=True)
    if not control.is_dir() or is_within(site, control) or is_within(control, site):
        fail("site and private control directories must be separate")
    if config_path.parent != control or is_within(site, script_path):
        fail("trusted configuration and program must be outside the FTP root")
    return site, control


def load_release_module(script_path, site):
    library = check_secure_chain(Path(script_path).parent / "release_transaction.py")
    if not library.is_file() or is_within(site, library):
        fail("release library must be trusted and outside the FTP root")
    spec = importlib.util.spec_from_file_location("trusted_release_transaction", library)
    if spec is None or spec.loader is None:
        fail("cannot load release library")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextlib.contextmanager
def dispatcher_lock(control):
    if sys.platform != "linux":
        fail("dispatcher lock requires Linux")
    import fcntl
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(control / ".dispatcher.lock", flags, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fail("another dispatcher request is running")
        yield
    finally:
        os.close(fd)


def publish_exclusive(temporary, final):
    # link() creates the final name atomically, and fails if anything is there.
    os.link(temporary, final, follow_symlinks=False)


def read_existing_manifest(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            fail("existing manifest is not a regular file")
        return read_bounded(source, MAX_REQUEST_BYTES)


def store_manifest(control, release_id, manifest, publish=publish_exclusive):
    data = canonical_manifest(manifest)
    if len(data) > MAX_REQUEST_BYTES:
        fail("manifest exceeds the size limit")
    final = control / ("artifact-manifest-" + release_id + ".json")
    if final.exists() or final.is_symlink():
        if read_existing_manifest(final) != data:
            fail("an incompatible manifest already exists for this ID")
        return {"id": release_id, "stored": True, "existing": True}
    count = sum(1 for _ in control.glob("artifact-manifest-*.json"))
    if count >= MAX_MANIFESTS:
        fail("manifest storage limit reached; operator cleanup is required")
    temporary = control / (".release-manifest-tmp-" + uuid.uuid4().hex)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        try:
            publish(temporary, final)
        except FileExistsError:
            if read_existing_manifest(final) != data:
                fail("an incompatible manifest already exists for this ID")
            return {"id": release_id, "stored": True, "existing": True}
        if sys.platform == "linux":
            dir_fd = os.open(control, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        return {"id": release_id, "stored": True, "existing": False}
    finally:
        if temporary.exists():
            temporary.unlink()


def remove_staging(site, release_id):
    """Remove only the fixed direct-child stage, without following symlinks."""
    stage = site / (".deploy-stage-" + release_id)
    if not stage.exists() and not stage.is_symlink():
        return
    if stage.parent != site or stage.is_symlink() or not stage.is_dir():
        fail("staging path is not a real direct-child directory")
    if not getattr(shutil.rmtree, "avoids_symlink_attacks", False):
        fail("safe staging cleanup is unavailable on this platform")
    device = site.stat().st_dev
    if stage.lstat().st_dev != device:
        fail("staging path is on a different filesystem")
    def walk_error(error):
        raise error
    for current, dirs, _files in os.walk(stage, followlinks=False, onerror=walk_error):
        for name in dirs:
            path = Path(current) / name
            info = path.lstat()
            if not stat.S_ISLNK(info.st_mode) and info.st_dev != device:
                fail("staging contains a different filesystem")
    shutil.rmtree(stage)


def cleanup_artifacts(site, control, release_id, stage_remover=remove_staging):
    manifest_path = control / ("artifact-manifest-" + release_id + ".json")
    stage = site / (".deploy-stage-" + release_id)
    manifest_exists = manifest_path.exists() or manifest_path.is_symlink()
    stage_exists = stage.exists() or stage.is_symlink()
    if not manifest_exists and stage_exists:
        fail("unmatched staging directory requires operator inspection")
    if manifest_exists:
        validate_manifest(parse_json(read_existing_manifest(manifest_path)))
        stage_remover(site, release_id)
        manifest_path.unlink()


def cleanup_is_safe(result):
    return ((result.get("phase") == "confirmed" and result.get("layout") == "confirmed")
            or (result.get("phase") == "rolled_back" and result.get("layout") == "old_live"))


def rollback_cleanup_interrupted(release, state):
    """Detect old version live after cleanup removed the discarded candidate."""
    if state.get("phase") != "rolled_back":
        return False
    candidate = release.candidate(state)
    if candidate.exists() or candidate.is_symlink():
        return False
    public = release.public
    if public.is_symlink() or not public.is_dir():
        fail("cannot verify the live directory after interrupted cleanup")
    info = public.stat()
    if [info.st_dev, info.st_ino] != state.get("old_id"):
        fail("live directory changed after interrupted cleanup")
    return True


class Dispatcher:
    def __init__(self, site, control, release_factory, lock=dispatcher_lock, publish=publish_exclusive,
                 stage_remover=remove_staging):
        self.site = Path(site)
        self.control = Path(control)
        self.release_factory = release_factory
        self.lock = lock
        self.publish = publish
        self.stage_remover = stage_remover

    def dispatch(self, request):
        request = validate_request(request)
        operation, release_id = request["op"], request["id"]
        with self.lock(self.control):
            if operation == "manifest":
                return store_manifest(self.control, release_id, request["manifest"], self.publish)
            release = self.release_factory(self.site, self.control)
            if operation == "prepare":
                result = release.prepare(release_id, self.site / (".deploy-stage-" + release_id))
            else:
                no_state = not release.state_file.exists() and not release.state_file.is_symlink()
                orphan = self.control / ("candidate-" + release_id)
                orphan_exists = orphan.exists() or orphan.is_symlink()
                if no_state and operation == "status":
                    if orphan_exists:
                        return {"id": release_id, "phase": "orphaned", "layout": "unknown"}
                    return {"id": release_id, "phase": "none", "layout": "none"}
                if no_state and operation == "cleanup":
                    if orphan_exists:
                        fail("candidate exists without state; operator inspection is required")
                    cleanup_artifacts(self.site, self.control, release_id, self.stage_remover)
                    return {"id": release_id, "phase": "cleaned"}
                state = release.state()
                if state.get("id") != release_id:
                    fail("request ID does not match the current transaction")
                if operation == "status":
                    if rollback_cleanup_interrupted(release, state):
                        result = {"phase": "rolled_back", "layout": "old_live", "cleanup_pending": True}
                    else:
                        result = release.status()
                elif operation == "activate":
                    result = release.activate()
                elif operation == "rollback":
                    result = release.rollback()
                elif operation == "finalize":
                    result = release.finalize(True)
                elif operation == "cleanup":
                    interrupted = rollback_cleanup_interrupted(release, state)
                    if not interrupted and not cleanup_is_safe(release.status()):
                        fail("only confirmed or rolled-back transactions can be cleaned")
                    cleanup_artifacts(self.site, self.control, release_id, self.stage_remover)
                    if interrupted:
                        with release.lock(release.control):
                            fresh = release.state()
                            if fresh.get("id") != release_id or not rollback_cleanup_interrupted(release, fresh):
                                fail("transaction changed during cleanup")
                            release.state_file.unlink()
                        result = {"phase": "cleaned"}
                    else:
                        result = release.cleanup()
                else:
                    fail("operation is not allowed")
            if not isinstance(result, dict) or "id" in result:
                fail("invalid release operation result")
            return {"id": release_id, **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="fixed trusted server-side configuration path")
    args = parser.parse_args(argv)
    if os.environ.get("SSH_ORIGINAL_COMMAND") != "release-v1":
        print('{"ok":false,"error":"SSH command is not allowed"}', file=sys.stderr)
        return 1
    try:
        def timeout_handler(_signum, _frame):
            fail("request input timed out")
        def shutdown_handler(signum, _frame):
            fail("termination requested (signal " + str(signum) + ")")
        if sys.platform == "linux":
            signal.signal(signal.SIGTERM, shutdown_handler)
            signal.signal(signal.SIGHUP, shutdown_handler)
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(30)
        try:
            request = validate_request(parse_json(read_bounded(sys.stdin.buffer, MAX_REQUEST_BYTES)))
        finally:
            if sys.platform == "linux":
                signal.alarm(0)
        site, control = load_config(args.config, Path(__file__).absolute())
        release_module = load_release_module(Path(__file__).absolute(), site)
        dispatcher = Dispatcher(site, control, release_module.Release)
        result = dispatcher.dispatch(request)
        print(json.dumps({"ok": True, "result": result}, sort_keys=True))
        return 0
    except DispatchError as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 1
    except Exception:
        # Avoid leaking inputs, server paths, credentials, or stack traces to the client.
        print('{"ok":false,"error":"release operation failed; retain state for recovery"}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
