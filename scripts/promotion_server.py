#!/usr/bin/env python3
"""Manual production-promotion service; never accepts paths from the client.

This file is not installed automatically. See docs/MANUAL_PROMOTION.md.
"""

import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import stat
import sys
from pathlib import Path, PurePosixPath


STAGING_ORIGIN = "https://staging.olgabelkova.ru"
REPOSITORY = "shugnightt/executive-brand-website"
WORKFLOW_PATH = ".github/workflows/ci.yml"
MAX_FILE = 128 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
RELEASE = re.compile(r"r([0-9]{1,24})a([0-9]{1,12})\Z")
PROMOTION = re.compile(r"p[0-9a-f]{32}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")


class PromotionError(RuntimeError):
    pass


def fail(message):
    raise PromotionError(message)


def valid_release_id(value):
    if not isinstance(value, str) or not RELEASE.fullmatch(value):
        fail("invalid staging release ID")
    return value


def valid_promotion_id(value):
    if not isinstance(value, str) or not PROMOTION.fullmatch(value):
        fail("invalid production promotion ID")
    return value


def private_component(name):
    name = name.lower()
    return (name in (".git", ".ssh", "olga-belkova-cv.pdf")
            or name.startswith(".env") or name.endswith((".pem", ".key")))


def validate_evidence(value, staging_id, helper):
    valid_release_id(staging_id)
    fields = {"version", "release_id", "origin", "verification_origin", "marker", "manifest", "repository", "workflow_path", "artifact"}
    if not isinstance(value, dict) or set(value) != fields or type(value["version"]) is not int or value["version"] != 1:
        fail("invalid staging evidence")
    if value["release_id"] != staging_id or value["origin"] != STAGING_ORIGIN or value["repository"] != REPOSITORY or value["workflow_path"] != WORKFLOW_PATH:
        fail("staging evidence origin or repository does not match")
    if value["verification_origin"] not in (STAGING_ORIGIN, "http://staging.olgabelkova.ru"):
        fail("staging verification origin is not allowed")
    marker = value["marker"]
    if not isinstance(marker, dict) or set(marker) != {"version", "commit", "run_id", "run_attempt"}:
        fail("invalid staging marker")
    match = RELEASE.fullmatch(staging_id)
    if (type(marker["version"]) is not int or marker["version"] != 1
            or marker["run_id"] != match.group(1) or marker["run_attempt"] != match.group(2)
            or not isinstance(marker["commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", marker["commit"])):
        fail("staging marker identity does not match")
    artifact = value["artifact"]
    if (not isinstance(artifact, dict) or set(artifact) != {"id", "name", "digest"}
            or type(artifact["id"]) is not int or artifact["id"] <= 0
            or artifact["name"] != "static-site-" + marker["run_id"] + "-" + marker["run_attempt"]
            or not isinstance(artifact["digest"], str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"])):
        fail("invalid staging artifact identity")
    helper.validate_manifest(value["manifest"])
    files = value["manifest"]["files"]
    if "deploy-version.json" not in files:
        fail("staging evidence has no release marker")
    if any(private_component(part) for path in files for part in path.split("/")):
        fail("staging evidence contains a private path")
    return value


def checked_directory(path, helper, private=False):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        fail("configured path must be an absolute real directory")
    if private:
        return helper.check_secure_chain(path, require_private=True)
    return path.resolve(strict=True)


def read_linux_mounts():
    """Return Linux mount identities, including bind mount roots."""
    try:
        with open("/proc/self/mountinfo", "r", encoding="utf-8") as source:
            data = source.read(4 * 1024 * 1024 + 1)
    except OSError:
        fail("cannot establish filesystem mount boundaries")
    if len(data) > 4 * 1024 * 1024:
        fail("filesystem mount table is too large")
    mounts = []
    def unescape(value):
        return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), value)
    for line in data.splitlines():
        parts = line.split(" ")
        if len(parts) < 10 or "-" not in parts or not re.fullmatch(r"[0-9]+:[0-9]+", parts[2]):
            fail("filesystem mount table is malformed")
        root, point = PurePosixPath(unescape(parts[3])), PurePosixPath(unescape(parts[4]))
        if not root.is_absolute() or not point.is_absolute():
            fail("filesystem mount path is invalid")
        mounts.append((parts[2], root, point))
    if not mounts:
        fail("filesystem mount table is empty")
    return mounts


def physical_mount_path(path, mounts):
    path = PurePosixPath(str(path))
    matching = []
    for device, root, point in mounts:
        try:
            relative = path.relative_to(point)
        except ValueError:
            continue
        matching.append((len(point.parts), device, root / relative))
    if not matching:
        fail("path is not covered by a filesystem mount")
    longest = max(item[0] for item in matching)
    candidates = {(device, physical) for length, device, physical in matching if length == longest}
    if len(candidates) != 1:
        fail("filesystem mount identity is ambiguous")
    device, physical = next(iter(candidates))
    return device, physical


def verify_mount_isolation(paths, mounts):
    paths = [PurePosixPath(str(path)) for path in paths]
    for _device, _root, point in mounts:
        for path in paths:
            try:
                descendant = point.relative_to(path)
            except ValueError:
                continue
            if descendant.parts:
                fail("nested mounts inside deployment paths are not supported")
    mapped = [physical_mount_path(path, mounts) for path in paths]
    for i, (device, first) in enumerate(mapped):
        for other_device, second in mapped[i + 1:]:
            if device != other_device:
                continue
            try:
                first.relative_to(second)
                fail("deployment paths overlap through a filesystem mount")
            except ValueError:
                pass
            try:
                second.relative_to(first)
                fail("deployment paths overlap through a filesystem mount")
            except ValueError:
                pass


def check_isolation(staging_root, staging_control, production_site, production_control, helper):
    paths = [staging_root, staging_control, production_site, production_control]
    for i, first in enumerate(paths):
        for second in paths[i + 1:]:
            if helper.is_within(first, second) or helper.is_within(second, first):
                fail("staging, production and their private controls must be disjoint")
    if sys.platform == "linux":
        verify_mount_isolation(paths, read_linux_mounts())
    public = production_site / "public_html"
    if public.is_symlink() or not public.is_dir():
        fail("production public_html must be a real directory")


def read_bounded_file(path, limit, helper):
    if path.is_symlink():
        fail("trusted file is a symlink")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            fail("trusted file is not regular")
        data = helper.read_bounded(source, limit)
    return data


@contextlib.contextmanager
def safe_staging_file(root, relative):
    """Use dirfd/O_NOFOLLOW on Linux; test-only fallback is not used by main."""
    parts = relative.split("/")
    fds = []
    try:
        if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY"):
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fds.append(os.open(root, flags))
            root_device = os.fstat(fds[0]).st_dev
            for name in parts[:-1]:
                fds.append(os.open(name, flags, dir_fd=fds[-1]))
                if os.fstat(fds[-1]).st_dev != root_device:
                    fail("staging file crosses a filesystem")
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fds[-1])
        else:
            if sys.platform == "linux":
                fail("safe directory-relative open is unavailable")
            path = root
            for name in parts:
                path = path / name
                if path.is_symlink():
                    fail("staging path contains a symlink")
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
            root_device = root.stat().st_dev
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_dev != root_device or info.st_size > MAX_FILE:
                fail("staging file is not a safe regular file")
            yield source
    finally:
        for fd in reversed(fds):
            os.close(fd)


def stream_verified(root, relative, expected, target=None):
    digest, length = hashlib.sha256(), 0
    with safe_staging_file(root, relative) as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            length += len(block)
            if length > MAX_FILE:
                fail("staging file exceeds size limit")
            digest.update(block)
            if target is not None:
                target.write(block)
    if digest.hexdigest() != expected:
        fail("staging file no longer matches approved evidence")
    return length


def verify_marker(root, evidence, helper):
    with safe_staging_file(root, "deploy-version.json") as source:
        data = helper.read_bounded(source, 4096)
    if hashlib.sha256(data).hexdigest() != evidence["manifest"]["files"]["deploy-version.json"]:
        fail("staging marker hash differs")
    if helper.parse_json(data) != evidence["marker"]:
        fail("staging marker identity differs")


def verify_staging(root, evidence, helper):
    verify_marker(root, evidence, helper)
    total = 0
    for relative, expected in evidence["manifest"]["files"].items():
        total += stream_verified(root, relative, expected)
        if total > MAX_TOTAL:
            fail("staging artifact exceeds size limit")


def remove_owned_stage(stage, site, promotion_id):
    if stage.parent != site or stage.name != ".deploy-stage-" + promotion_id or stage.is_symlink():
        fail("unsafe stage removal refused")
    if stage.exists():
        if not stage.is_dir() or (sys.platform == "linux" and not shutil.rmtree.avoids_symlink_attacks):
            fail("safe stage removal unavailable")
        shutil.rmtree(stage)


class PromotionService:
    def __init__(self, staging_root, staging_control, production_site, production_control, helper, release_module,
                 stage_lock=None, production_dispatcher=None):
        self.helper, self.release_module = helper, release_module
        self.staging_root = checked_directory(staging_root, helper)
        self.staging_control = checked_directory(staging_control, helper, private=True)
        self.production_site = checked_directory(production_site, helper)
        self.production_control = checked_directory(production_control, helper, private=True)
        check_isolation(self.staging_root, self.staging_control, self.production_site, self.production_control, helper)
        self.stage_lock = stage_lock or helper.dispatcher_lock
        self.production = production_dispatcher or helper.Dispatcher(self.production_site, self.production_control, release_module.Release)

    def _no_staging_transaction(self):
        state = self.staging_control / "release-state.json"
        if state.exists() or state.is_symlink():
            fail("staging has an unfinished release")

    def _evidence(self, staging_id, expected_hash=None):
        valid_release_id(staging_id)
        folder = self.staging_control / "evidence"
        checked_directory(folder, self.helper, private=True)
        path = folder / (staging_id + ".json")
        self.helper.check_secure_chain(path)
        data = read_bounded_file(path, self.helper.MAX_REQUEST_BYTES, self.helper)
        digest = hashlib.sha256(data).hexdigest()
        if expected_hash is not None and digest != expected_hash:
            fail("staging evidence changed")
        evidence = validate_evidence(self.helper.parse_json(data), staging_id, self.helper)
        return evidence, digest

    def inspect(self, staging_id):
        with self.stage_lock(self.staging_control):
            self._no_staging_transaction()
            evidence, digest = self._evidence(staging_id)
            verify_marker(self.staging_root, evidence, self.helper)
            return {"staging_id": staging_id, "evidence_sha256": digest, "evidence": evidence}

    def prepare(self, staging_id, promotion_id, evidence_hash):
        valid_release_id(staging_id); valid_promotion_id(promotion_id)
        if not isinstance(evidence_hash, str) or not HEX.fullmatch(evidence_hash):
            fail("invalid evidence digest")
        stage = self.production_site / (".deploy-stage-" + promotion_id)
        meta = self.production_control / ("promotion-" + promotion_id + ".json")
        manifest_path = self.production_control / ("artifact-manifest-" + promotion_id + ".json")
        if any(path.exists() or path.is_symlink() for path in (stage, meta, manifest_path)):
            fail("production promotion ID already exists")
        created_stage = created_manifest = created_meta = False
        with self.stage_lock(self.staging_control):
            self._no_staging_transaction()
            evidence, _ = self._evidence(staging_id, evidence_hash)
            verify_staging(self.staging_root, evidence, self.helper)
            try:
                stage.mkdir(mode=0o700)
                created_stage = True
                total = 0
                for relative, expected in sorted(evidence["manifest"]["files"].items()):
                    target = stage.joinpath(*relative.split("/"))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as output:
                        total += stream_verified(self.staging_root, relative, expected, output)
                    if total > MAX_TOTAL:
                        fail("staging artifact exceeds size limit")
                self._no_staging_transaction()
                verify_staging(self.staging_root, evidence, self.helper)
                self.helper.store_manifest(self.production_control, promotion_id, evidence["manifest"])
                created_manifest = True
                record = {"version": 1, "staging_id": staging_id, "promotion_id": promotion_id, "evidence_sha256": evidence_hash}
                with meta.open("x", encoding="utf-8") as output:
                    json.dump(record, output, sort_keys=True)
                    output.write("\n"); output.flush(); os.fsync(output.fileno())
                created_meta = True
                result = self.production.dispatch({"op": "prepare", "id": promotion_id})
                return {"promotion_id": promotion_id, "staging_id": staging_id, **result}
            except BaseException:
                state = self.production_control / "release-state.json"
                if not state.exists() and not state.is_symlink():
                    if created_stage:
                        remove_owned_stage(stage, self.production_site, promotion_id)
                    if created_manifest and manifest_path.is_file() and not manifest_path.is_symlink():
                        manifest_path.unlink()
                    if created_meta and meta.is_file() and not meta.is_symlink():
                        meta.unlink()
                raise

    def _record(self, promotion_id):
        valid_promotion_id(promotion_id)
        path = self.production_control / ("promotion-" + promotion_id + ".json")
        record = self.helper.parse_json(read_bounded_file(path, 4096, self.helper))
        if (not isinstance(record, dict) or set(record) != {"version", "staging_id", "promotion_id", "evidence_sha256"}
                or record["version"] != 1 or record["promotion_id"] != promotion_id
                or not isinstance(record["evidence_sha256"], str) or not HEX.fullmatch(record["evidence_sha256"])):
            fail("invalid production promotion record")
        valid_release_id(record["staging_id"])
        return record

    def operate(self, operation, promotion_id, confirmation=False):
        valid_promotion_id(promotion_id)
        if operation not in ("status", "activate", "rollback", "finalize", "cleanup"):
            fail("operation is not allowed")
        record_path = self.production_control / ("promotion-" + promotion_id + ".json")
        if operation == "status" and not record_path.exists() and not record_path.is_symlink():
            remnants = [self.production_control / "release-state.json",
                        self.production_control / ("candidate-" + promotion_id),
                        self.production_control / ("artifact-manifest-" + promotion_id + ".json"),
                        self.production_site / (".deploy-stage-" + promotion_id)]
            if any(path.exists() or path.is_symlink() for path in remnants):
                return {"promotion_id": promotion_id, "phase": "orphaned", "layout": "unknown"}
            return {"promotion_id": promotion_id, "phase": "none", "layout": "none"}
        record = self._record(promotion_id)
        request = {"op": operation, "id": promotion_id}
        if operation == "finalize":
            if confirmation is not True:
                fail("external production verification is required")
            request["verification_confirmed"] = True
        if operation == "activate":
            with self.stage_lock(self.staging_control):
                self._no_staging_transaction()
                evidence, _ = self._evidence(record["staging_id"], record["evidence_sha256"])
                verify_staging(self.staging_root, evidence, self.helper)
                result = self.production.dispatch(request)
        else:
            result = self.production.dispatch(request)
        if operation == "cleanup":
            path = self.production_control / ("promotion-" + promotion_id + ".json")
            if path.is_symlink() or not path.is_file():
                fail("promotion record is not a regular file")
            path.unlink()
        return {"promotion_id": promotion_id, "staging_id": record["staging_id"], **result}


def validate_request(value):
    if not isinstance(value, dict) or not isinstance(value.get("op"), str):
        fail("invalid request")
    op = value["op"]
    expected = {"inspect": {"op", "staging_id"},
                "prepare": {"op", "staging_id", "promotion_id", "evidence_sha256"},
                "activate": {"op", "promotion_id"}, "status": {"op", "promotion_id"},
                "rollback": {"op", "promotion_id"}, "cleanup": {"op", "promotion_id"},
                "finalize": {"op", "promotion_id", "verification_confirmed"}}
    if op not in expected or set(value) != expected[op]:
        fail("operation or request fields are not allowed")
    if "staging_id" in value:
        valid_release_id(value["staging_id"])
    if "promotion_id" in value:
        valid_promotion_id(value["promotion_id"])
    if op == "finalize" and value["verification_confirmed"] is not True:
        fail("external production verification is required")
    return value


def trusted_modules(script_path):
    """Caller has checked this private code directory before import."""
    modules = []
    for name in ("release_dispatcher", "release_transaction"):
        path = script_path.parent / (name + ".py")
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o022):
            fail("required module is not a trusted file")
        spec = importlib.util.spec_from_file_location("promotion_trusted_" + name, path)
        if spec is None or spec.loader is None:
            fail("cannot load required trusted module")
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); modules.append(module)
    return modules


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--config", required=True); args = parser.parse_args(argv)
    if sys.platform != "linux" or os.environ.get("SSH_ORIGINAL_COMMAND") != "promote-v1":
        print('{"ok":false,"error":"SSH command is not allowed"}', file=sys.stderr); return 1
    try:
        def terminate(signum, _frame):
            fail("termination requested")
        signal.signal(signal.SIGTERM, terminate); signal.signal(signal.SIGHUP, terminate)
        script = Path(__file__).absolute()
        # Modules must be installed with the dispatcher in an operator-controlled 0700 directory.
        parent_info = script.parent.lstat()
        script_info = script.lstat()
        if (not stat.S_ISREG(script_info.st_mode) or script_info.st_uid not in (0, os.geteuid()) or script_info.st_mode & 0o022
                or not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid not in (0, os.geteuid()) or parent_info.st_mode & 0o077):
            fail("untrusted promotion program directory")
        helper, release_module = trusted_modules(script)
        helper.check_secure_chain(script); helper.check_secure_chain(script.parent / "release_dispatcher.py"); helper.check_secure_chain(script.parent / "release_transaction.py")
        config_path = helper.check_secure_chain(args.config)
        config = helper.parse_json(read_bounded_file(config_path, 16384, helper))
        required = {"staging_root", "staging_control", "production_site", "production_control"}
        if not isinstance(config, dict) or set(config) != required or not all(isinstance(config[k], str) for k in required):
            fail("invalid trusted promotion configuration")
        service = PromotionService(**config, helper=helper, release_module=release_module)
        if config_path.parent != service.production_control or script.parent != service.production_control:
            fail("promotion code and configuration must be in private production control")
        signal.signal(signal.SIGALRM, lambda _s, _f: fail("request timed out")); signal.alarm(30)
        try:
            request = validate_request(helper.parse_json(helper.read_bounded(sys.stdin.buffer, helper.MAX_REQUEST_BYTES)))
        finally:
            signal.alarm(0)
        if request["op"] == "inspect":
            result = service.inspect(request["staging_id"])
        elif request["op"] == "prepare":
            result = service.prepare(request["staging_id"], request["promotion_id"], request["evidence_sha256"])
        else:
            result = service.operate(request["op"], request["promotion_id"], request.get("verification_confirmed", False))
        print(json.dumps({"ok": True, "result": result}, sort_keys=True)); return 0
    except PromotionError as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr); return 1
    except Exception:
        print('{"ok":false,"error":"promotion failed; retain state for inspection"}', file=sys.stderr); return 1


if __name__ == "__main__":
    sys.exit(main())
