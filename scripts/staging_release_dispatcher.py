#!/usr/bin/env python3
"""Staging-only forced SSH command, with production-root isolation.

Install with release_dispatcher.py and release_transaction.py in the protected
staging control directory. This file does not configure SSH, FTP or hosting.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import signal
import stat
import sys
import uuid
from pathlib import Path


ORIGIN = "https://staging.olgabelkova.ru"
HTTP_ORIGIN = "http://staging.olgabelkova.ru"
COMMAND = "release-staging-v1"
WORKFLOW_PATH = ".github/workflows/ci.yml"
EXPECTED_REPOSITORY = "shugnightt/executive-brand-website"
MAX_EVIDENCE_BYTES = 4 * 1024 * 1024 + 65536
MAX_ARCHIVES = 1024


def load_dispatcher_module():
    path = Path(__file__).absolute().with_name("release_dispatcher.py")
    spec = importlib.util.spec_from_file_location("trusted_staging_base_dispatcher", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load dispatcher")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = load_dispatcher_module()


def fail(message):
    raise base.DispatchError(message)


def real_directory(value):
    if not isinstance(value, str) or not value:
        fail("invalid isolation path")
    path = Path(value)
    if not path.is_absolute():
        fail("isolation path must be absolute")
    current = path
    while True:
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode):
            fail("isolation path must not contain symlinks")
        if current == path and not stat.S_ISDIR(info.st_mode):
            fail("isolation path must be a directory")
        if current.parent == current:
            break
        current = current.parent
    return path.resolve(strict=True)


def verify_disjoint(stage_site, production_root):
    """Reject equal, nested or directly aliased site roots."""
    stage_site = real_directory(str(stage_site))
    production_root = real_directory(str(production_root))
    if base.is_within(stage_site, production_root) or base.is_within(production_root, stage_site):
        fail("staging and production roots are not independent")
    if any(os.path.samefile(stage_site, path) for path in (production_root, *production_root.parents)):
        fail("staging aliases production or an ancestor")
    if any(os.path.samefile(production_root, path) for path in (stage_site, *stage_site.parents)):
        fail("production aliases staging or an ancestor")
    return stage_site, production_root


def load_staging_config(config_path, script_path):
    config_path = base.check_secure_chain(config_path)
    script_path = base.check_secure_chain(script_path)
    base.check_secure_chain(script_path.with_name("release_dispatcher.py"))
    if not config_path.is_file() or not script_path.is_file():
        fail("trusted configuration or program is not a regular file")
    with config_path.open("rb") as source:
        config = base.parse_json(base.read_bounded(source, base.MAX_CONFIG_BYTES))
    required = {"site", "control", "production_root", "origin", "repository", "workflow_path"}
    if not isinstance(config, dict) or set(config) != required:
        fail("invalid staging configuration")
    if config["origin"] != ORIGIN or config["workflow_path"] != WORKFLOW_PATH:
        fail("invalid staging origin or workflow")
    repository = config["repository"]
    if repository != EXPECTED_REPOSITORY:
        fail("invalid trusted repository")
    site, production = verify_disjoint(config["site"], config["production_root"])
    # The stage site parent may be independent while its document root is an
    # alias or nested mount of production; check the actual publication root too.
    verify_disjoint(site / "public_html", production)
    control = base.check_secure_chain(config["control"], require_private=True)
    if (not control.is_dir() or base.is_within(site, control) or base.is_within(control, site)
            or base.is_within(production, control) or base.is_within(control, production)):
        fail("staging control must be separate from both sites")
    verify_disjoint(control, site)
    verify_disjoint(control, production)
    if config_path.parent != control or script_path.parent != control:
        fail("staging configuration and program must be in the trusted control directory")
    return site, control, repository


def validate_request(value):
    if not isinstance(value, dict):
        fail("request must be an object")
    operation = value.get("op")
    if operation == "identify":
        if set(value) != {"op", "id"}:
            fail("invalid identify request")
        base.validate_id(value["id"])
        return value
    if operation == "archive":
        if set(value) != {"op", "id", "repository", "workflow_path", "artifact", "verification_origin"}:
            fail("invalid archive request")
        base.validate_id(value["id"])
        if value["repository"] != EXPECTED_REPOSITORY:
            fail("invalid repository")
        if value["workflow_path"] != WORKFLOW_PATH:
            fail("invalid workflow path")
        if value["verification_origin"] not in (ORIGIN, HTTP_ORIGIN):
            fail("invalid staging verification origin")
        artifact = value["artifact"]
        if not isinstance(artifact, dict) or set(artifact) != {"id", "name", "digest"}:
            fail("invalid artifact metadata")
        if type(artifact["id"]) is not int or artifact["id"] < 1:
            fail("invalid artifact ID")
        if not isinstance(artifact["name"], str) or not re.fullmatch(r"static-site-[0-9]{1,24}-[0-9]{1,12}", artifact["name"]):
            fail("invalid artifact name")
        if not isinstance(artifact["digest"], str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"]):
            fail("invalid artifact digest")
        return value
    return base.validate_request(value)


def validate_marker(value, release_id, artifact):
    if not isinstance(value, dict) or set(value) != {"version", "commit", "run_id", "run_attempt"}:
        fail("invalid staging marker")
    if type(value["version"]) is not int or value["version"] != 1:
        fail("invalid staging marker version")
    commit, run_id, attempt = value["commit"], value["run_id"], value["run_attempt"]
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        fail("invalid staging commit")
    if (not isinstance(run_id, str) or not re.fullmatch(r"[0-9]{1,24}", run_id)
            or not isinstance(attempt, str) or not re.fullmatch(r"[0-9]{1,12}", attempt)):
        fail("invalid staging run identity")
    if release_id != "r" + run_id + "a" + attempt or artifact["name"] != "static-site-" + run_id + "-" + attempt:
        fail("artifact and staging run identity do not match")
    return value


def read_regular(path, limit):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            fail("trusted file is not a standalone regular file")
        return base.read_bounded(source, limit)


def store_evidence(control, release_id, evidence, publish=base.publish_exclusive, verify_directory=base.check_secure_chain):
    data = (json.dumps(evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")
    if len(data) > MAX_EVIDENCE_BYTES:
        fail("staging evidence exceeds size limit")
    directory = control / "evidence"
    if not directory.exists() and not directory.is_symlink():
        directory.mkdir(mode=0o700)
    directory = verify_directory(directory, require_private=True)
    if not directory.is_dir() or directory.parent != control:
        fail("invalid private evidence directory")
    final = directory / (release_id + ".json")
    if final.exists() or final.is_symlink():
        if read_regular(final, MAX_EVIDENCE_BYTES) != data:
            fail("different staging evidence already exists for this release")
        return {"id": release_id, "archived": True, "existing": True}
    if sum(1 for _ in directory.glob("*.json")) >= MAX_ARCHIVES:
        fail("staging evidence limit reached")
    temporary = directory / (".evidence-" + uuid.uuid4().hex)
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
            if read_regular(final, MAX_EVIDENCE_BYTES) != data:
                fail("different staging evidence already exists for this release")
            return {"id": release_id, "archived": True, "existing": True}
        if sys.platform == "linux":
            dir_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        return {"id": release_id, "archived": True, "existing": False}
    finally:
        if temporary.exists():
            temporary.unlink()


class StagingDispatcher:
    def __init__(self, site, control, repository, release_module, lock=base.dispatcher_lock,
                 publish=base.publish_exclusive, verify_directory=base.check_secure_chain,
                 stage_remover=base.remove_staging):
        self.site = Path(site)
        self.control = Path(control)
        self.repository = repository
        self.release_module = release_module
        self.lock = lock
        self.publish = publish
        self.verify_directory = verify_directory
        self.stage_remover = stage_remover

    def dispatch(self, request):
        request = validate_request(request)
        operation, release_id = request["op"], request["id"]
        if operation == "identify":
            return {"id": release_id, "scope": "staging", "origin": ORIGIN, "protocol": 1}
        if operation != "archive":
            return base.Dispatcher(self.site, self.control, self.release_module.Release, self.lock,
                                   self.publish, self.stage_remover).dispatch(request)
        if request["repository"] != self.repository:
            fail("repository does not match trusted staging configuration")
        with self.lock(self.control):
            release = self.release_module.Release(self.site, self.control)
            with release.lock(release.control):
                state = release.state()
                if (state.get("id") != release_id or state.get("phase") != "confirmed"
                        or release.layout(state) != "confirmed"):
                    fail("staging release has not been confirmed")
                manifest_path = self.control / ("artifact-manifest-" + release_id + ".json")
                manifest_data = read_regular(manifest_path, base.MAX_REQUEST_BYTES)
                if hashlib.sha256(manifest_data).hexdigest() != state.get("manifest_hash"):
                    fail("trusted artifact manifest changed")
                manifest = base.validate_manifest(base.parse_json(manifest_data))
                self.release_module.verify_live_artifact(release.public, manifest_path, state["manifest_hash"])
                marker_data = read_regular(release.public / "deploy-version.json", 8192)
                if hashlib.sha256(marker_data).hexdigest() != manifest["files"].get("deploy-version.json"):
                    fail("staging marker differs from manifest")
                marker = validate_marker(base.parse_json(marker_data), release_id, request["artifact"])
                evidence = {"version": 1, "release_id": release_id, "origin": ORIGIN,
                            "verification_origin": request["verification_origin"],
                            "repository": request["repository"], "workflow_path": WORKFLOW_PATH,
                            "artifact": request["artifact"], "marker": marker, "manifest": manifest}
                return store_evidence(self.control, release_id, evidence, self.publish, self.verify_directory)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="fixed trusted staging configuration path")
    args = parser.parse_args(argv)
    if os.environ.get("SSH_ORIGINAL_COMMAND") != COMMAND:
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
            request = validate_request(base.parse_json(base.read_bounded(sys.stdin.buffer, base.MAX_REQUEST_BYTES)))
        finally:
            if sys.platform == "linux":
                signal.alarm(0)
        script_path = Path(__file__).absolute()
        site, control, repository = load_staging_config(args.config, script_path)
        release_module = base.load_release_module(script_path, site)
        result = StagingDispatcher(site, control, repository, release_module).dispatch(request)
        print(json.dumps({"ok": True, "result": result}, sort_keys=True))
        return 0
    except base.DispatchError as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 1
    except Exception:
        print('{"ok":false,"error":"staging operation failed; retain state for recovery"}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
