#!/usr/bin/env python3
"""Upload a verified static build to a new FTP directory over an SSH tunnel.

No live site is changed by this command.  Connection settings and credentials
are read from the environment, never command-line arguments:

  DEPLOY_SSH_HOST, DEPLOY_SSH_USER, DEPLOY_SSH_PRIVATE_KEY,
  DEPLOY_SSH_HOST_KEY ("key-type base64-key"), DEPLOY_FTP_USER,
  DEPLOY_FTP_PASSWORD; optionally DEPLOY_SSH_PORT and
  DEPLOY_SSH_KEY_PASSPHRASE.

The host key must already have been independently verified.  Paramiko is an
optional runtime dependency; the offline tests do not require it.
"""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import stat
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path


TIMEOUT = 30
BLOCK_SIZE = 128 * 1024
COMPONENT = re.compile(r"[A-Za-z0-9._-]+\Z")
RELEASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


class StageError(Exception):
    """An error whose message is safe for the operator to see."""


def fail(message):
    raise StageError(message)


def valid_component(name):
    return bool(COMPONENT.fullmatch(name)) and name not in (".", "..")


def private_component(name):
    value = name.lower()
    return (value in (".git", ".ssh", "olga-belkova-cv.pdf")
            or value.startswith(".env") or value.endswith((".pem", ".key")))


def validate_release_id(value):
    if not RELEASE_ID.fullmatch(value):
        fail("invalid staging identifier")
    return value


@contextmanager
def safe_file(path, root):
    """Open a regular file without following links and verify its identity.

    On POSIX, each directory is opened relative to its already verified parent
    with O_NOFOLLOW, so replacing an ancestor with a symlink during a transfer
    cannot redirect reads outside the build.  Other platforms still validate all
    components and the file identity, without claiming the POSIX race guarantee.
    """
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        fail("build contains a link or unsupported file")
    relative = path.relative_to(root)
    if not relative.parts or any(not valid_component(part) for part in relative.parts):
        fail("build contains an unsafe filename")
    file_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    directory_fds = []
    fd = None
    try:
        if (os.open in os.supports_dir_fd and hasattr(os, "O_DIRECTORY")
                and hasattr(os, "O_NOFOLLOW")):
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            directory_fds.append(os.open(root, flags))
            for part in relative.parts[:-1]:
                directory_fds.append(os.open(part, flags, dir_fd=directory_fds[-1]))
            fd = os.open(relative.parts[-1], file_flags, dir_fd=directory_fds[-1])
        else:
            for parent in (root, *[root.joinpath(*relative.parts[:i])
                                   for i in range(1, len(relative.parts))]):
                if not stat.S_ISDIR(parent.lstat().st_mode):
                    fail("build contains a link or unsupported directory")
            fd = os.open(path, file_flags)
        with os.fdopen(fd, "rb") as stream:
            fd = None  # The stream now owns the file descriptor.
            actual = os.fstat(stream.fileno())
            if (not stat.S_ISREG(actual.st_mode) or actual.st_nlink != 1
                    or not os.path.samestat(before, actual)):
                fail("build changed while opening a file")
            yield stream
    finally:
        if fd is not None:
            os.close(fd)
        for directory_fd in reversed(directory_fds):
            os.close(directory_fd)


def hash_stream(stream):
    digest = hashlib.sha256()
    while True:
        data = stream.read(BLOCK_SIZE)
        if not data:
            return digest.hexdigest()
        digest.update(data)


def scan_build(build):
    """Return sorted directory paths and a SHA-256 manifest without following links."""
    root = Path(build)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or root.is_symlink():
        fail("build must be a real directory")
    root = root.resolve(strict=True)
    directories, files = [], {}

    def walk_error(_error):
        fail("cannot read build directory")

    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False, onerror=walk_error):
        dirnames.sort()
        filenames.sort()
        names = dirnames + filenames
        if len({name.casefold() for name in names}) != len(names):
            fail("build contains ambiguous names")
        for name in names:
            if not valid_component(name):
                fail("build contains an unsafe filename")
            if private_component(name):
                fail("build contains a private or credential-like file")
            path = Path(current) / name
            entry = path.lstat()
            relative = path.relative_to(root).as_posix()
            if stat.S_ISDIR(entry.st_mode):
                if name not in dirnames:
                    fail("build changed while scanning")
                directories.append(relative)
            elif stat.S_ISREG(entry.st_mode):
                if name not in filenames:
                    fail("build changed while scanning")
                with safe_file(path, root) as source:
                    files[relative] = hash_stream(source)
            else:
                fail("build contains a link or unsupported file")

    index = root / "index.html"
    if not files or "index.html" not in files or index.stat().st_size == 0:
        fail("build must contain a nonempty index.html")
    return root, sorted(directories, key=lambda p: (p.count("/"), p)), dict(sorted(files.items()))


def validate_manifest_output(build, output):
    path = Path(output).absolute()
    if not path.parent.is_dir() or path.exists() or path.is_symlink():
        fail("manifest output must be a new file in an existing directory")
    try:
        path.resolve(strict=False).relative_to(build)
    except ValueError:
        return path
    fail("manifest output must be outside the build")


def read_settings(environment):
    required = ("DEPLOY_SSH_HOST", "DEPLOY_SSH_USER", "DEPLOY_SSH_PRIVATE_KEY",
                "DEPLOY_SSH_HOST_KEY", "DEPLOY_FTP_USER", "DEPLOY_FTP_PASSWORD")
    if any(not environment.get(key) for key in required):
        fail("required connection settings are missing")
    settings = {key: environment[key] for key in required}
    settings["DEPLOY_SSH_KEY_PASSPHRASE"] = environment.get("DEPLOY_SSH_KEY_PASSPHRASE") or None
    try:
        settings["DEPLOY_SSH_PORT"] = int(environment.get("DEPLOY_SSH_PORT", "22"))
    except ValueError:
        fail("invalid SSH port")
    if not 1 <= settings["DEPLOY_SSH_PORT"] <= 65535:
        fail("invalid SSH port")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", settings["DEPLOY_SSH_HOST"]):
        fail("invalid SSH host")
    for key in ("DEPLOY_FTP_USER", "DEPLOY_FTP_PASSWORD"):
        if "\r" in settings[key] or "\n" in settings[key]:
            fail("invalid FTP connection settings")
    return settings


def connect_ssh(settings):
    """Authenticate with a supplied key and an independently pinned host key."""
    import paramiko  # CI runtime only; offline tests use an injected transport.

    fields = settings["DEPLOY_SSH_HOST_KEY"].strip().split()
    if len(fields) < 2:
        fail("invalid pinned SSH host key")
    try:
        host_key = paramiko.PKey.from_type_string(fields[0], base64.b64decode(fields[1], validate=True))
    except (ValueError, TypeError, paramiko.SSHException):
        fail("invalid pinned SSH host key")

    private_key = None
    for key_class in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
        try:
            private_key = key_class.from_private_key(
                io.StringIO(settings["DEPLOY_SSH_PRIVATE_KEY"]),
                password=settings["DEPLOY_SSH_KEY_PASSPHRASE"],
            )
            break
        except (ValueError, TypeError, paramiko.SSHException):
            continue
    if private_key is None:
        fail("invalid SSH private key or passphrase")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.RejectPolicy())
    host = settings["DEPLOY_SSH_HOST"]
    port = settings["DEPLOY_SSH_PORT"]
    host_name = host if port == 22 else f"[{host}]:{port}"
    client.get_host_keys().add(host_name, host_key.get_name(), host_key)
    try:
        client.connect(hostname=host, port=port, username=settings["DEPLOY_SSH_USER"], pkey=private_key,
                       timeout=TIMEOUT, banner_timeout=TIMEOUT, auth_timeout=TIMEOUT,
                       allow_agent=False, look_for_keys=False)
        if client.get_transport() is None or not client.get_transport().is_active():
            fail("SSH connection is unavailable")
        return client
    except Exception:
        client.close()
        raise


class TunnelFTP:
    """Minimal binary FTP client: loopback control and reverse-forwarded data."""

    def __init__(self, transport):
        self.transport = transport
        self.control = transport.open_channel("direct-tcpip", ("127.0.0.1", 21),
                                              ("127.0.0.1", 0), timeout=TIMEOUT)
        self.control.settimeout(TIMEOUT)
        self.reader = self.control.makefile("rb")
        self._expect(self._reply(), {220})

    @staticmethod
    def _expect(code, accepted):
        if code not in accepted:
            fail("FTP server rejected a request")

    def _line(self):
        line = self.reader.readline(8193)
        if not line or len(line) > 8192 or not line.endswith(b"\n"):
            fail("invalid FTP server response")
        return line.rstrip(b"\r\n")

    def _reply(self):
        line = self._line()
        if len(line) < 3 or not line[:3].isdigit():
            fail("invalid FTP server response")
        code = int(line[:3])
        if len(line) > 3 and line[3:4] == b"-":
            prefix = line[:3] + b" "
            for _ in range(100):
                if self._line().startswith(prefix):
                    break
            else:
                fail("invalid FTP server response")
        elif len(line) > 3 and line[3:4] != b" ":
            fail("invalid FTP server response")
        return code

    def _command(self, command):
        if "\r" in command or "\n" in command:
            fail("invalid FTP request")
        self.control.sendall((command + "\r\n").encode("utf-8"))
        return self._reply()

    def login(self, username, password):
        reply = self._command("USER " + username)
        if reply == 331:
            reply = self._command("PASS " + password)
        self._expect(reply, {230})
        self._expect(self._command("CWD /"), {250})
        self._expect(self._command("TYPE I"), {200})

    def mkdir(self, remote):
        self._expect(self._command("MKD " + remote), {257, 250})

    def _transfer(self, command, source=None, consume=None):
        port = self.transport.request_port_forward("127.0.0.1", 0)
        if not isinstance(port, int) or not 1 <= port <= 65535:
            fail("invalid forwarded FTP data port")
        channel = None
        try:
            self._expect(self._command(f"EPRT |1|127.0.0.1|{port}|"), {200})
            reply = self._command(command)
            if 200 <= reply < 300:
                reply = self._reply()
            self._expect(reply, {125, 150})
            channel = self.transport.accept(TIMEOUT)
            if channel is None:
                fail("FTP data connection timed out")
            channel.settimeout(TIMEOUT)
            if source is not None:
                digest = hashlib.sha256()
                while True:
                    block = source.read(BLOCK_SIZE)
                    if not block:
                        break
                    channel.sendall(block)
                    digest.update(block)
                channel.shutdown_write()
                result = digest.hexdigest()
            else:
                while True:
                    block = channel.recv(BLOCK_SIZE)
                    if not block:
                        break
                    consume(block)
                result = None
            channel.close()
            channel = None
            self._expect(self._reply(), {226, 250})
            return result
        finally:
            if channel is not None:
                channel.close()
            self.transport.cancel_port_forward("127.0.0.1", port)

    def store(self, remote, source):
        return self._transfer("STOR " + remote, source=source)

    def digest(self, remote):
        digest = hashlib.sha256()
        self._transfer("RETR " + remote, consume=digest.update)
        return digest.hexdigest()

    def close(self):
        try:
            self._expect(self._command("QUIT"), {221})
        except Exception:
            pass
        finally:
            self.reader.close()
            self.control.close()


def stage_build(build, manifest_output, release_id, ftp):
    """Create and verify a release; partial stages are intentionally retained."""
    release_id = validate_release_id(release_id)
    root, directories, files = scan_build(build)
    manifest_path = validate_manifest_output(root, manifest_output)
    stage_name = ".deploy-stage-" + release_id
    ftp.mkdir(stage_name)  # Atomic MKD must fail if a directory already exists.
    for relative in directories:
        ftp.mkdir(stage_name + "/" + relative)
    for relative, expected in files.items():
        remote = stage_name + "/" + relative
        with safe_file(root.joinpath(*relative.split("/")), root) as source:
            if ftp.store(remote, source) != expected:
                fail("build changed during upload")
        if ftp.digest(remote) != expected:
            fail("uploaded file failed verification")
    manifest = {"version": 1, "files": files}
    with manifest_path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(manifest, output, ensure_ascii=True, sort_keys=True, indent=2)
        output.write("\n")
    return {"stage_id": release_id, "stage": stage_name, "manifest": str(manifest_path)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, help="local exported site directory")
    parser.add_argument("--manifest-output", required=True, help="new local manifest outside the build")
    parser.add_argument("--stage-id", default=None, help="optional unique release identifier")
    args = parser.parse_args(argv)
    client = ftp = None
    try:
        release_id = validate_release_id(args.stage_id or uuid.uuid4().hex)
        # Reject invalid builds and output paths before opening a network connection.
        root, _directories, _files = scan_build(args.build)
        validate_manifest_output(root, args.manifest_output)
        settings = read_settings(os.environ)
        client = connect_ssh(settings)
        ftp = TunnelFTP(client.get_transport())
        ftp.login(settings["DEPLOY_FTP_USER"], settings["DEPLOY_FTP_PASSWORD"])
        result = stage_build(args.build, args.manifest_output, release_id, ftp)
    except StageError as error:
        print("Staging failed: " + str(error), file=sys.stderr)
        return 1
    except Exception:
        # Network/library exceptions can include credentials or server responses.
        print("Staging failed: connection, transfer, or local file error", file=sys.stderr)
        return 1
    finally:
        if ftp is not None:
            try:
                ftp.close()
            except Exception:
                pass
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
