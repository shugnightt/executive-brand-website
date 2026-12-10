import hashlib
import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from scripts import ftp_stage


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class FakeFTP:
    def __init__(self):
        self.directories = set()
        self.files = {}
        self.corrupt = False
        self.operations = []

    def mkdir(self, remote):
        self.operations.append(("mkdir", remote))
        if remote in self.directories:
            raise ftp_stage.StageError("FTP server rejected a request")
        self.directories.add(remote)

    def store(self, remote, source):
        self.operations.append(("store", remote))
        self.files[remote] = source.read()
        return sha256(self.files[remote])

    def digest(self, remote):
        self.operations.append(("read", remote))
        return sha256(b"corrupt" if self.corrupt else self.files[remote])


class Reader:
    def __init__(self, transport):
        self.transport = transport
        self.closed = False

    def readline(self, limit):
        return self.transport.replies.pop(0) if self.transport.replies else b""

    def close(self):
        self.closed = True


class ControlChannel:
    def __init__(self, transport):
        self.transport = transport
        self.closed = False
        self.reader = Reader(transport)

    def settimeout(self, timeout):
        self.timeout = timeout

    def makefile(self, mode):
        assert mode == "rb"
        return self.reader

    def sendall(self, value):
        command = value.decode("utf-8").rstrip("\r\n")
        self.transport.commands.append(command)
        verb, _, argument = command.partition(" ")
        if verb == "USER":
            reply = b"331 Password required\r\n"
        elif verb == "PASS":
            reply = b"230 Logged in\r\n"
        elif verb == "CWD":
            reply = b"250 Directory changed\r\n"
        elif verb in ("TYPE", "EPRT"):
            reply = b"200 OK\r\n"
        elif verb == "MKD":
            reply = b"257 Created\r\n"
        elif verb in ("STOR", "RETR"):
            self.transport.pending = (verb, argument)
            self.transport.replies.extend([b"150 Data connection\r\n", b"226 Complete\r\n"])
            return
        elif verb == "QUIT":
            reply = b"221 Goodbye\r\n"
        else:
            raise AssertionError("unexpected FTP request")
        self.transport.replies.append(reply)

    def close(self):
        self.closed = True


class DataChannel:
    def __init__(self, transport):
        self.transport = transport
        self.verb, self.path = transport.pending
        self.sent = bytearray()
        self.data = io.BytesIO(transport.remote_files.get(self.path, b""))
        self.shutdown = False
        self.closed = False

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.extend(data)

    def shutdown_write(self):
        self.shutdown = True
        self.transport.remote_files[self.path] = bytes(self.sent)

    def recv(self, count):
        return self.data.read(count)

    def close(self):
        self.closed = True


class FakeTransport:
    def __init__(self):
        self.replies = [b"220-Welcome\r\n", b"Service ready\r\n", b"220 Ready\r\n"]
        self.commands = []
        self.control = ControlChannel(self)
        self.remote_files = {}
        self.forwarded = []
        self.cancelled = []
        self.channels = []
        self.pending = None

    def open_channel(self, kind, target, source, timeout):
        assert (kind, target, source) == ("direct-tcpip", ("127.0.0.1", 21), ("127.0.0.1", 0))
        return self.control

    def request_port_forward(self, address, port):
        self.forwarded.append((address, port))
        return 42000 + len(self.forwarded)

    def accept(self, timeout):
        channel = DataChannel(self)
        self.channels.append(channel)
        return channel

    def cancel_port_forward(self, address, port):
        self.cancelled.append((address, port))


class StageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.build = self.root / "out"
        self.build.mkdir()
        (self.build / "index.html").write_bytes(b"<html>ok</html>\n")
        (self.build / ".hidden").mkdir()
        (self.build / ".hidden" / "nested").mkdir()
        self.binary = b"\x00\xff\xfe\r\n" + bytes(range(256))
        (self.build / ".hidden" / "nested" / "asset.bin").write_bytes(self.binary)
        self.manifest = self.root / "manifest.json"
        self.ftp = FakeFTP()

    def test_upload_and_verify_nested_hidden_binary_files(self):
        result = ftp_stage.stage_build(self.build, self.manifest, "abc_123", self.ftp)
        self.assertEqual(result["stage"], ".deploy-stage-abc_123")
        remote = ".deploy-stage-abc_123/.hidden/nested/asset.bin"
        self.assertEqual(self.ftp.files[remote], self.binary)
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], 1)
        self.assertEqual(manifest["files"][".hidden/nested/asset.bin"], sha256(self.binary))
        self.assertEqual(len([op for op in self.ftp.operations if op[0] == "read"]), 2)
        self.assertTrue(all(path.startswith(".deploy-stage-abc_123") for _, path in self.ftp.operations))

    def test_refuses_symlink_and_preserves_everything(self):
        link = self.build / "linked"
        link.write_text("stand-in", encoding="utf-8")
        real_lstat = Path.lstat

        def link_lstat(path):
            result = real_lstat(path)
            if path == link:
                fields = list(result)
                fields[0] = stat.S_IFLNK | 0o777
                return os.stat_result(fields)
            return result

        with mock.patch.object(Path, "lstat", link_lstat):
            with self.assertRaises(ftp_stage.StageError):
                ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.ftp.operations, [])
        self.assertFalse(self.manifest.exists())

    def test_refuses_real_symlink_when_available(self):
        link = self.build / "linked"
        try:
            link.symlink_to(self.build / "index.html")
        except (OSError, NotImplementedError):
            self.skipTest("creating symlinks requires operating system permission")
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.ftp.operations, [])
        self.assertFalse(self.manifest.exists())

    def test_refuses_hardlinks(self):
        linked = self.build / "index.html"
        real_lstat = Path.lstat

        def linked_lstat(path):
            result = real_lstat(path)
            if path == linked:
                fields = list(result)
                fields[3] = 2
                return os.stat_result(fields)
            return result

        with mock.patch.object(Path, "lstat", linked_lstat):
            with self.assertRaises(ftp_stage.StageError):
                ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.ftp.operations, [])

    def test_refuses_private_files_before_reading_or_uploading_them(self):
        for name in (".env.secrets", "olga-belkova-cv.pdf", "private.pem"):
            with self.subTest(name=name):
                private = self.build / name
                private.write_bytes(b"not for publishing")
                with mock.patch.object(ftp_stage, "safe_file", wraps=ftp_stage.safe_file) as safe_open:
                    with self.assertRaises(ftp_stage.StageError):
                        ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
                self.assertNotIn(private, [call.args[0] for call in safe_open.call_args_list])
                self.assertEqual(self.ftp.operations, [])
                private.unlink()

    def test_posix_opens_ancestor_directories_without_following_links(self):
        opened, closed = [], []

        def fake_open(path, flags, *, dir_fd=None):
            opened.append((str(path), flags, dir_fd))
            if dir_fd is None:
                return 123456
            raise OSError("simulated replaced directory")

        with mock.patch.object(ftp_stage.os, "open", side_effect=fake_open) as open_mock, \
             mock.patch.object(ftp_stage.os, "close", side_effect=closed.append), \
             mock.patch.object(ftp_stage.os, "supports_dir_fd", {open_mock}), \
             mock.patch.object(ftp_stage.os, "O_DIRECTORY", 0x100000, create=True), \
             mock.patch.object(ftp_stage.os, "O_NOFOLLOW", 0x200000, create=True):
            with self.assertRaises(OSError):
                with ftp_stage.safe_file(self.build / ".hidden" / "nested" / "asset.bin", self.build):
                    self.fail("a replaced directory must never be followed")
        self.assertEqual(len(opened), 2)
        self.assertTrue(all(flags & 0x200000 for _, flags, _ in opened))
        self.assertEqual(opened[1][2], 123456)
        self.assertEqual(closed, [123456])

    def test_rejects_traversal_and_ambiguous_names(self):
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "../public_html", self.ftp)
        (self.build / "unsafe name.txt").write_text("no", encoding="utf-8")
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.ftp.operations, [])

    def test_rejects_names_colliding_on_case_insensitive_filesystems(self):
        fake_walk = [(str(self.build), [], ["index.html", "INDEX.HTML"])]
        with mock.patch.object(ftp_stage.os, "walk", return_value=fake_walk):
            with self.assertRaises(ftp_stage.StageError):
                ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.ftp.operations, [])

    def test_invalid_remote_hash_never_creates_ready_manifest(self):
        self.ftp.corrupt = True
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertFalse(self.manifest.exists())
        self.assertIn(".deploy-stage-abc", self.ftp.directories)

    def test_existing_stage_never_overwritten_or_removed(self):
        self.ftp.directories.add(".deploy-stage-abc")
        self.ftp.files[".deploy-stage-abc/existing"] = b"keep"
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.ftp.files, {".deploy-stage-abc/existing": b"keep"})
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.ftp.operations, [("mkdir", ".deploy-stage-abc")])

    def test_existing_manifest_is_not_overwritten(self):
        self.manifest.write_bytes(b"keep")
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertEqual(self.manifest.read_bytes(), b"keep")
        self.assertEqual(self.ftp.operations, [])

    def test_manifest_cannot_be_written_inside_build(self):
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.build / "manifest.json", "abc", self.ftp)
        self.assertEqual(self.ftp.operations, [])

    def test_changed_source_during_transfer_never_creates_ready_manifest(self):
        self.ftp.store = lambda remote, source: sha256(b"different source")
        with self.assertRaises(ftp_stage.StageError):
            ftp_stage.stage_build(self.build, self.manifest, "abc", self.ftp)
        self.assertFalse(self.manifest.exists())

    def test_secret_values_are_not_printed_on_connection_error(self):
        secret = "unique-password-never-in-log"
        settings = {
            "DEPLOY_SSH_HOST": "host.example", "DEPLOY_SSH_USER": "ssh-user",
            "DEPLOY_SSH_PRIVATE_KEY": secret, "DEPLOY_SSH_HOST_KEY": "ssh-ed25519 AA==",
            "DEPLOY_FTP_USER": "ftp-user", "DEPLOY_FTP_PASSWORD": secret,
        }
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, settings, clear=True), \
             mock.patch.object(ftp_stage, "connect_ssh", side_effect=RuntimeError(secret)), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            status = ftp_stage.main(["--build", str(self.build), "--manifest-output", str(self.manifest)])
        self.assertEqual(status, 1)
        self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())
        self.assertEqual(stdout.getvalue(), "")
        self.assertFalse(self.manifest.exists())

    def test_cli_success_returns_json_only_after_remote_verification(self):
        settings = {
            "DEPLOY_SSH_HOST": "host.example", "DEPLOY_SSH_USER": "ssh-user",
            "DEPLOY_SSH_PRIVATE_KEY": "secret-key", "DEPLOY_SSH_HOST_KEY": "ssh-ed25519 AA==",
            "DEPLOY_FTP_USER": "ftp-user", "DEPLOY_FTP_PASSWORD": "secret-password",
        }
        transport = FakeTransport()
        client = mock.Mock()
        client.get_transport.return_value = transport
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, settings, clear=True), \
             mock.patch.object(ftp_stage, "connect_ssh", return_value=client), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            status = ftp_stage.main(["--build", str(self.build), "--manifest-output", str(self.manifest),
                                     "--stage-id", "abc"])
        result = json.loads(stdout.getvalue())
        self.assertEqual(status, 0)
        self.assertEqual(result["stage"], ".deploy-stage-abc")
        self.assertEqual(stderr.getvalue(), "")
        self.assertNotIn("secret", stdout.getvalue())
        self.assertEqual(transport.remote_files[".deploy-stage-abc/.hidden/nested/asset.bin"], self.binary)
        client.close.assert_called_once()


class TunnelTests(unittest.TestCase):
    def test_binary_transfer_uses_only_tunnel_and_loopback_reverse_ports(self):
        transport = FakeTransport()
        client = ftp_stage.TunnelFTP(transport)
        client.login("user", "secret")
        client.mkdir(".deploy-stage-abc")
        data = b"\x00binary\xff" * 100
        self.assertEqual(client.store(".deploy-stage-abc/index.html", io.BytesIO(data)), sha256(data))
        self.assertEqual(client.digest(".deploy-stage-abc/index.html"), sha256(data))
        client.close()
        self.assertEqual(transport.forwarded, [("127.0.0.1", 0), ("127.0.0.1", 0)])
        self.assertEqual(transport.cancelled, [("127.0.0.1", 42001), ("127.0.0.1", 42002)])
        self.assertIn("EPRT |1|127.0.0.1|42001|", transport.commands)
        self.assertIn("EPRT |1|127.0.0.1|42002|", transport.commands)
        self.assertTrue(transport.channels[0].shutdown)
        self.assertTrue(all(channel.closed for channel in transport.channels))
        self.assertTrue(transport.control.closed)
        self.assertTrue(transport.control.reader.closed)

    def test_transfer_failure_closes_forward(self):
        transport = FakeTransport()
        client = ftp_stage.TunnelFTP(transport)
        client.login("user", "secret")
        transport.accept = lambda timeout: None
        with self.assertRaises(ftp_stage.StageError):
            client.store(".deploy-stage-abc/index.html", io.BytesIO(b"data"))
        self.assertEqual(transport.cancelled, [("127.0.0.1", 42001)])
        client.close()


@unittest.skipUnless(importlib.util.find_spec("paramiko"), "Paramiko not installed")
class SSHConfigurationTests(unittest.TestCase):
    def test_pins_host_and_uses_only_supplied_private_key_without_network(self):
        import paramiko

        key = paramiko.RSAKey.generate(1024)
        host_key = paramiko.RSAKey.generate(1024)
        encoded = io.StringIO()
        key.write_private_key(encoded)
        settings = {
            "DEPLOY_SSH_HOST": "host.example", "DEPLOY_SSH_PORT": 2222,
            "DEPLOY_SSH_USER": "ssh-user", "DEPLOY_SSH_PRIVATE_KEY": encoded.getvalue(),
            "DEPLOY_SSH_HOST_KEY": host_key.get_name() + " " + host_key.get_base64(),
            "DEPLOY_SSH_KEY_PASSPHRASE": None,
        }
        transport = mock.Mock()
        transport.is_active.return_value = True
        with mock.patch.object(paramiko.SSHClient, "connect") as connect, \
             mock.patch.object(paramiko.SSHClient, "get_transport", return_value=transport):
            client = ftp_stage.connect_ssh(settings)
        self.assertIsInstance(client._policy, paramiko.RejectPolicy)
        self.assertEqual(client.get_host_keys()["[host.example]:2222"][host_key.get_name()], host_key)
        self.assertEqual(connect.call_args.kwargs["pkey"], key)
        self.assertFalse(connect.call_args.kwargs["allow_agent"])
        self.assertFalse(connect.call_args.kwargs["look_for_keys"])
        with mock.patch.object(client, "_log"), self.assertRaises(paramiko.SSHException):
            client._policy.missing_host_key(client, "unknown.example", host_key)
        client.close()


if __name__ == "__main__":
    unittest.main()
