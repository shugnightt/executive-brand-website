import io
import json
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import ftp_relay_client as client
import ftp_relay_server as server
import ftp_stage


def frame(value):
    payload = json.dumps(value).encode()
    return struct.pack("!I", len(payload)) + payload


class FakeFTP:
    def __init__(self):
        self.files = {}
        self.dirs = set()
        self.requests = []

    def connect(self, host, port, timeout):
        self.requests.append(("connect", host, port))

    def login(self, username, password):
        self.requests.append(("login",))

    def set_pasv(self, enabled):
        self.requests.append(("passive", enabled))

    def mkd(self, path):
        if path in self.dirs:
            raise RuntimeError("exists")
        self.dirs.add(path)

    def storbinary(self, command, source, blocksize):
        self.files[command[5:]] = b"".join(iter(lambda: source.read(blocksize), b""))

    def retrbinary(self, command, callback, blocksize):
        callback(self.files[command[5:]])

    def close(self):
        pass


class SocketChannel:
    def __init__(self, sock):
        self.sock = sock
        self.command = None

    def settimeout(self, value):
        self.sock.settimeout(value)

    def exec_command(self, command):
        self.command = command

    def makefile(self, mode):
        return self.sock.makefile(mode)

    def sendall(self, value):
        self.sock.sendall(value)

    def close(self):
        self.sock.close()


class SocketTransport:
    def __init__(self, channel):
        self.channel = channel

    def open_session(self, timeout):
        return self.channel


class RelayTests(unittest.TestCase):
    def test_client_and_server_stage_and_verify_binary_artifact(self):
        left, right = socket.socketpair()
        ftp = FakeFTP()
        results = []

        def run_server():
            with right.makefile("rb") as reader, right.makefile("wb") as writer:
                results.append(server.serve(reader, writer, lambda: ftp))
            right.close()

        thread = threading.Thread(target=run_server, daemon=True)
        thread.start()
        channel = SocketChannel(left)
        relay = client.RelayFTP(SocketTransport(channel))
        try:
            relay.login("account", "secret")
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                build = root / "out"
                (build / "images").mkdir(parents=True)
                (build / "index.html").write_bytes(b"<html>ok</html>")
                (build / "images" / "binary.png").write_bytes(bytes(range(256)) * 3000)
                ftp_stage.stage_build(build, root / "manifest.json", "release1", relay)
                self.assertEqual(ftp.files[".deploy-stage-release1/index.html"], b"<html>ok</html>")
                self.assertEqual(ftp.files[".deploy-stage-release1/images/binary.png"], bytes(range(256)) * 3000)
        finally:
            relay.close()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, [0])
        self.assertEqual(channel.command, "ftp-relay-v1")
        self.assertEqual(ftp.requests[:1], [("connect", "127.0.0.1", 21)])
        self.assertIn(("passive", False), ftp.requests)

    def test_rejects_paths_outside_new_stage(self):
        ftp = FakeFTP()
        source = b"".join([
            frame({"op": "login", "username": "u", "password": "p"}),
            frame({"op": "mkdir", "path": ".deploy-stage-one"}),
            frame({"op": "store", "path": ".deploy-stage-one/../public_html/index.html", "size": 1}),
        ])
        output = io.BytesIO()
        self.assertEqual(server.serve(io.BytesIO(source), output, lambda: ftp), 1)
        self.assertEqual(ftp.files, {})
        self.assertNotIn(b"password", output.getvalue())

    def test_rejects_different_stage_and_arbitrary_operations(self):
        for request in ({"op": "mkdir", "path": ".deploy-stage-two/dir"},
                        {"op": "shell", "command": "id"},
                        {"op": "store", "path": "public_html/index.html", "size": 0}):
            with self.subTest(request=request):
                ftp = FakeFTP()
                source = (frame({"op": "login", "username": "u", "password": "p"})
                          + frame({"op": "mkdir", "path": ".deploy-stage-one"}) + frame(request))
                self.assertEqual(server.serve(io.BytesIO(source), io.BytesIO(), lambda: ftp), 1)
                self.assertEqual(ftp.files, {})

    def test_truncated_or_oversized_input_is_rejected(self):
        for source in (b"\x00\x00", struct.pack("!I", server.MAX_MESSAGE + 1), frame({"op": "login"})):
            with self.subTest(source=source):
                self.assertEqual(server.serve(io.BytesIO(source), io.BytesIO(), FakeFTP), 1)

    def test_forced_command_refuses_shell_and_missing_command(self):
        for command in ("", "id", "ftp-relay-v1 extra"):
            with mock.patch.dict("os.environ", {"SSH_ORIGINAL_COMMAND": command}):
                self.assertEqual(server.main(), 1)


if __name__ == "__main__":
    unittest.main()
