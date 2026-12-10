#!/usr/bin/env python3
"""Constrained FTP staging over a forced SSH command, without SSH forwarding."""

import ftplib
import hashlib
import json
import os
import re
import struct
import sys

MAX_MESSAGE = 16384
MAX_FILE = 128 * 1024 * 1024
BLOCK = 128 * 1024
NAME = re.compile(r"[A-Za-z0-9._-]+\Z")
ROOT = re.compile(r"\.deploy-stage-[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


class ProtocolError(Exception):
    pass


def read_exact(reader, count):
    chunks = []
    while count:
        chunk = reader.read(min(count, BLOCK))
        if not chunk:
            raise ProtocolError("incomplete request")
        chunks.append(chunk)
        count -= len(chunk)
    return b"".join(chunks)


def read_message(reader):
    size = struct.unpack("!I", read_exact(reader, 4))[0]
    if not 0 < size <= MAX_MESSAGE:
        raise ProtocolError("invalid request size")
    try:
        value = json.loads(read_exact(reader, size).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ProtocolError("invalid request") from None
    if not isinstance(value, dict):
        raise ProtocolError("invalid request")
    return value


def send_message(writer, value):
    data = json.dumps(value, separators=(",", ":")).encode("utf-8")
    writer.write(struct.pack("!I", len(data)) + data)
    writer.flush()


def validate_path(path, root, root_only=False):
    if not isinstance(path, str) or len(path) > 1024:
        raise ProtocolError("invalid path")
    parts = path.split("/")
    if (not parts or any(not NAME.fullmatch(p) or p in (".", "..") for p in parts)
            or not ROOT.fullmatch(parts[0])):
        raise ProtocolError("invalid path")
    if root_only:
        if len(parts) != 1:
            raise ProtocolError("invalid stage")
    elif root is None or parts[0] != root or len(parts) < 2:
        raise ProtocolError("path outside this stage")
    return path


class LimitedReader:
    def __init__(self, source, size):
        self.source = source
        self.remaining = size
        self.digest = hashlib.sha256()

    def read(self, size=-1):
        if not self.remaining:
            return b""
        size = min(self.remaining, BLOCK if size < 0 else size)
        data = read_exact(self.source, size)
        self.remaining -= len(data)
        self.digest.update(data)
        return data


def serve(reader, writer, ftp_factory=ftplib.FTP):
    ftp = None
    stage = None
    try:
        hello = read_message(reader)
        username, password = hello.get("username"), hello.get("password")
        if (set(hello) != {"op", "username", "password"} or hello.get("op") != "login"
                or not isinstance(username, str) or not username
                or not isinstance(password, str) or not password
                or any(c in username + password for c in "\r\n\x00")):
            raise ProtocolError("invalid login")
        ftp = ftp_factory()
        ftp.connect("127.0.0.1", 21, timeout=30)
        ftp.login(username, password)
        ftp.set_pasv(False)
        del password, username, hello
        send_message(writer, {"ok": True})
        while True:
            request = read_message(reader)
            operation = request.get("op")
            if operation == "quit" and set(request) == {"op"}:
                send_message(writer, {"ok": True})
                return 0
            if operation == "mkdir" and set(request) == {"op", "path"}:
                path = validate_path(request["path"], stage, root_only=stage is None)
                ftp.mkd(path)
                if stage is None:
                    stage = path
                send_message(writer, {"ok": True})
            elif operation == "store" and set(request) == {"op", "path", "size"}:
                path = validate_path(request["path"], stage)
                size = request["size"]
                if type(size) is not int or not 0 <= size <= MAX_FILE:
                    raise ProtocolError("invalid file size")
                source = LimitedReader(reader, size)
                ftp.storbinary("STOR " + path, source, blocksize=BLOCK)
                if source.remaining:
                    raise ProtocolError("incomplete file")
                send_message(writer, {"ok": True, "sha256": source.digest.hexdigest()})
            elif operation == "digest" and set(request) == {"op", "path"}:
                path = validate_path(request["path"], stage)
                digest = hashlib.sha256()
                ftp.retrbinary("RETR " + path, digest.update, blocksize=BLOCK)
                send_message(writer, {"ok": True, "sha256": digest.hexdigest()})
            else:
                raise ProtocolError("unsupported operation")
    except Exception:
        try:
            send_message(writer, {"ok": False, "error": "FTP relay request failed"})
        except Exception:
            pass
        return 1
    finally:
        if ftp is not None:
            try:
                ftp.close()
            except Exception:
                pass


def main():
    if os.environ.get("SSH_ORIGINAL_COMMAND") != "ftp-relay-v1":
        return 1
    return serve(sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    sys.exit(main())
