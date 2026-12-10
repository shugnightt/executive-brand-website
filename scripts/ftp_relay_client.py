#!/usr/bin/env python3
"""FTP staging client for the constrained server-side SSH relay."""

import hashlib
import json
import os
import re
import struct

try:
    from . import ftp_relay_server
except ImportError:
    import ftp_relay_server


class RelayError(Exception):
    pass


class RelayFTP:
    def __init__(self, transport):
        self.channel = transport.open_session(timeout=30)
        self.channel.settimeout(30)
        self.channel.exec_command("ftp-relay-v1")
        self.reader = self.channel.makefile("rb")

    def _send(self, value):
        data = json.dumps(value, separators=(",", ":")).encode("utf-8")
        if not 0 < len(data) <= ftp_relay_server.MAX_MESSAGE:
            raise RelayError("invalid relay request")
        self.channel.sendall(struct.pack("!I", len(data)) + data)

    def _receive(self):
        response = ftp_relay_server.read_message(self.reader)
        if response.get("ok") is not True:
            raise RelayError("FTP relay rejected request")
        return response

    def login(self, username, password):
        self._send({"op": "login", "username": username, "password": password})
        self._receive()

    def mkdir(self, remote):
        self._send({"op": "mkdir", "path": remote})
        self._receive()

    def store(self, remote, source):
        try:
            size = os.fstat(source.fileno()).st_size - source.tell()
        except (AttributeError, OSError):
            position = source.tell()
            source.seek(0, 2)
            size = source.tell() - position
            source.seek(position)
        if not 0 <= size <= ftp_relay_server.MAX_FILE:
            raise RelayError("unsupported file size")
        self._send({"op": "store", "path": remote, "size": size})
        digest = hashlib.sha256()
        remaining = size
        while remaining:
            block = source.read(min(remaining, ftp_relay_server.BLOCK))
            if not block:
                raise RelayError("source changed during upload")
            self.channel.sendall(block)
            digest.update(block)
            remaining -= len(block)
        if source.read(1):
            raise RelayError("source changed during upload")
        actual = self._receive().get("sha256")
        if actual != digest.hexdigest():
            raise RelayError("FTP relay upload verification failed")
        return actual

    def digest(self, remote):
        self._send({"op": "digest", "path": remote})
        value = self._receive().get("sha256")
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise RelayError("invalid FTP relay digest")
        return value

    def close(self):
        try:
            self._send({"op": "quit"})
            self._receive()
        except Exception:
            pass
        finally:
            self.reader.close()
            self.channel.close()
