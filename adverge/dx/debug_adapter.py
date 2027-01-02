"""Debug adapter with Content-Length framing and a birth-token guard.

Absolute path:
    /opt/peerforge

:class:`MessageBuffer` implements DAP framing: messages are
``Content-Length: <n>`` headers followed by exactly ``n`` body bytes.
Partial frames are buffered until complete; corrupt headers are
reported as errors and the buffer resynchronises at the next header
marker instead of crashing.

:class:`DebugAdapter` supports ``launch`` (spawn a child with a random
birth token), ``attach`` (adopt a live child only when the token
matches), ``set_breakpoints`` (validated line lists) and
``disconnect`` (terminates the child, but only when the caller presents
the verified birth token — the guard refuses to kill processes it did
not start).

Every method below is fully implemented; nothing is elided.

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid


class ProtocolError(Exception):
    """Raised for corrupt DAP headers or unparseable frames."""


def encode_message(payload: dict) -> bytes:
    """Encode one DAP message with a ``Content-Length`` header."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")
    body = json.dumps(payload).encode("utf-8")
    return ("Content-Length: %d\r\n\r\n" % len(body)).encode("ascii") + body


class MessageBuffer:
    """Incremental DAP frame parser with resynchronisation."""

    HEADER_MARKER = b"Content-Length:"

    def __init__(self) -> None:
        self._buffer = b""
        self.errors: list[str] = []

    def feed(self, data: bytes) -> list[dict]:
        """Consume bytes; return newly completed messages.

        Partial frames stay buffered. A corrupt header (missing or
        non-numeric length) records an entry in ``errors`` and the
        buffer resynchronises at the next header marker, so one bad
        frame cannot wedge the stream.
        """
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("data must be bytes")
        self._buffer += bytes(data)
        messages: list[dict] = []
        while True:
            marker_at = self._buffer.find(self.HEADER_MARKER)
            if marker_at < 0:
                if len(self._buffer) > 65536:
                    self.errors.append("no header marker within 64 KiB; discarding buffer")
                    self._buffer = b""
                break
            if marker_at > 0:
                self.errors.append("resynchronised: skipped %d stray bytes" % marker_at)
                self._buffer = self._buffer[marker_at:]
            header_end = self._buffer.find(b"\r\n\r\n")
            alt_end = self._buffer.find(b"\n\n")
            if header_end < 0 and alt_end >= 0:
                header_end = alt_end
                sep_len = 2
            elif header_end >= 0:
                sep_len = 4
            else:
                break
            header = self._buffer[:header_end].decode("ascii", errors="replace")
            length: int | None = None
            for line in header.replace("\r\n", "\n").split("\n"):
                if line.lower().startswith("content-length:"):
                    try:
                        length = int(line.split(":", 1)[1].strip())
                    except ValueError:
                        length = None
            if length is None or length < 0:
                self.errors.append("corrupt header discarded: %r" % header[:120])
                self._buffer = self._buffer[header_end + sep_len :]
                continue
            if length > 64 * 1024 * 1024:
                self.errors.append("frame of %d bytes exceeds 64 MiB cap; discarded" % length)
                self._buffer = self._buffer[header_end + sep_len :]
                continue
            body = self._buffer[header_end + sep_len : header_end + sep_len + length]
            if len(body) < length:
                break
            try:
                message = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                self.errors.append("unparseable body discarded: %s" % exc)
                self._buffer = self._buffer[header_end + sep_len + length :]
                continue
            messages.append(message)
            self._buffer = self._buffer[header_end + sep_len + length :]
        return messages

    def pending_bytes(self) -> int:
        """Return the number of buffered (incomplete) bytes."""
        return len(self._buffer)

    def clear(self) -> None:
        """Drop buffered bytes and recorded errors."""
        self._buffer = b""
        self.errors = []


class DebugAdapter:
    """Minimal DAP session manager for one child process at a time."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._birth_token: str | None = None
        self._breakpoints: dict[str, list[int]] = {}
        self._seq = 0

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def is_alive(self) -> bool:
        """Return True when the managed child is still running."""
        if self._process is None:
            return False
        return self._process.poll() is None

    def launch(self, command, birth_token: str | None = None) -> dict:
        """Spawn ``command`` and bind it to a fresh birth token.

        Fails closed when a live child already exists. Returns
        ``{"pid", "birth_token"}``; the token must be presented to
        :meth:`disconnect`.
        """
        if self.is_alive():
            raise RuntimeError("a child is already running; disconnect first")
        if command is None:
            raise ValueError("command must be a sequence of program arguments")
        try:
            argv = list(command)
        except TypeError as exc:
            raise ValueError("command must be a sequence of strings") from exc
        if not argv or not all(isinstance(part, str) and part for part in argv):
            raise ValueError("command must be a non-empty sequence of non-empty strings")
        token = birth_token if isinstance(birth_token, str) and birth_token else uuid.uuid4().hex
        env = dict(os.environ)
        env["PEERFORGE_DAP_BIRTH_TOKEN"] = token
        try:
            process = subprocess.Popen(argv, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise RuntimeError("failed to spawn child: %s" % exc) from exc
        self._process = process
        self._birth_token = token
        self._breakpoints = {}
        return {"pid": process.pid, "birth_token": token, "seq": self._next_seq()}

    def attach(self, pid: int, birth_token: str) -> dict:
        """Adopt a live child only when ``birth_token`` matches.

        Refuses unknown tokens without touching any process, so this
        adapter can never take ownership of a foreign PID.
        """
        if not isinstance(pid, int) or pid <= 0:
            raise ValueError("pid must be a positive int")
        if not isinstance(birth_token, str) or not birth_token:
            raise ValueError("birth_token must be a non-empty string")
        if self._process is None or self._birth_token is None:
            raise RuntimeError("no launched child to attach to")
        if self._process.pid != pid or self._birth_token != birth_token:
            raise RuntimeError("birth token does not match the managed child; attach refused")
        if not self.is_alive():
            raise RuntimeError("managed child has already exited")
        return {"pid": pid, "attached": True, "seq": self._next_seq()}

    def set_breakpoints(self, source: str, lines) -> dict:
        """Validate and store breakpoints; returns verified entries."""
        if not isinstance(source, str) or not source:
            raise ValueError("source must be a non-empty string")
        if lines is None:
            raise ValueError("lines must be a sequence, not None")
        try:
            requested = list(lines)
        except TypeError as exc:
            raise ValueError("lines must be a sequence of ints") from exc
        verified: list[dict] = []
        for lineno in requested:
            if isinstance(lineno, bool) or not isinstance(lineno, int) or lineno < 1:
                verified.append({"line": lineno, "verified": False, "message": "line must be an int >= 1"})
                continue
            verified.append({"line": lineno, "verified": True})
        self._breakpoints[source] = [entry["line"] for entry in verified if entry["verified"]]
        return {"source": source, "breakpoints": verified, "seq": self._next_seq()}

    def breakpoints(self) -> dict:
        """Return all stored breakpoints keyed by source."""
        return {source: list(lines) for source, lines in self._breakpoints.items()}

    def disconnect(self, birth_token: str) -> dict:
        """Terminate the child, guarded by the verified birth token.

        The token must exactly match the token issued at :meth:`launch`
        (or accepted at :meth:`attach`); a mismatch raises
        ``RuntimeError`` and the child is left untouched. A missing or
        already-exited child still clears adapter state and reports
        ``killed: False`` honestly.
        """
        if not isinstance(birth_token, str) or not birth_token:
            raise ValueError("birth_token must be a non-empty string")
        if self._process is None or self._birth_token is None:
            return {"killed": False, "reason": "no child managed", "seq": self._next_seq()}
        if birth_token != self._birth_token:
            raise RuntimeError("birth token mismatch; refusing to kill pid %d" % self._process.pid)
        process, pid = self._process, self._process.pid
        killed = False
        if process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=5)
                killed = True
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
                killed = True
            except OSError:
                killed = process.poll() is not None
        self._process = None
        self._birth_token = None
        self._breakpoints = {}
        return {"killed": killed, "pid": pid, "seq": self._next_seq()}

    def send_event(self, event: str, body: dict | None = None) -> bytes:
        """Encode a DAP event frame (for transports built on this file)."""
        if not isinstance(event, str) or not event:
            raise ValueError("event must be a non-empty string")
        payload: dict = {"seq": self._next_seq(), "type": "event", "event": event}
        if body is not None:
            if not isinstance(body, dict):
                raise ValueError("body must be a dict or None")
            payload["body"] = body
        return encode_message(payload)


def main(argv: list[str] | None = None) -> int:
    """Self-test entry point: frame round-trip over a byte stream."""
    import argparse

    parser = argparse.ArgumentParser(description="DAP framing self-test")
    parser.add_argument("--frames", type=int, default=3, help="frames to round-trip")
    args = parser.parse_args(argv)
    if args.frames < 1:
        print("error: --frames must be >= 1", file=sys.stderr)
        return 2
    buffer = MessageBuffer()
    stream = b"".join(encode_message({"seq": i, "type": "event", "event": "pong"}) for i in range(args.frames))
    halfway = len(stream) // 2
    first = buffer.feed(stream[:halfway])
    second = buffer.feed(stream[halfway:])
    total = len(first) + len(second)
    print("decoded %d/%d frames, errors=%d" % (total, args.frames, len(buffer.errors)))
    return 0 if total == args.frames and not buffer.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
