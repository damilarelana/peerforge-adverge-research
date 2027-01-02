"""Language server for PART/INV symbols with a stdio fallback.

Absolute path:
    /opt/peerforge

:class:`SpecIndex` scans a specification tree for ``PART <n>`` and
``INV-<n>`` symbols, serves ``definition`` (file + line) and ``hover``
(one-line context) lookups, and refreshes files whose mtime changed via
:meth:`SpecIndex.refresh_if_stale`.

Transport: when ``pygls`` is importable the module exposes
:func:`create_server` with definition/hover handlers. When ``pygls`` is
absent, :func:`run_stdio_fallback` serves the same lookups over stdio
JSON-RPC with ``Content-Length`` framing. The fallback is documented
fail-open: unknown symbols or methods yield empty (``null`` / ``[]``)
results, never an exception to the client.

Every method below is fully implemented; nothing is elided.

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import json
import os
import re
import sys

PART_PATTERN = re.compile(r"\bPART\s+(\d+)\b")
INV_PATTERN = re.compile(r"\bINV-(\d+)\b")
FAIL_OPEN_NOTE = "fail-open: unknown input yields an empty result, never an error"

try:
    from pygls.server import LanguageServer as _PyglsServer

    _PYGLS_AVAILABLE = True
except Exception:
    _PyglsServer = None  # type: ignore[assignment]
    _PYGLS_AVAILABLE = False


def _read_lines(path: str) -> list[str]:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read().splitlines()


class SpecIndex:
    """Index of PART/INV symbols found under a specification root."""

    def __init__(self, root: str) -> None:
        if not isinstance(root, str) or not root:
            raise ValueError("root must be a non-empty string")
        if not os.path.isdir(root):
            raise NotADirectoryError("spec root is not a directory: %s" % root)
        self._root = os.path.abspath(root)
        self._symbols: dict[str, dict] = {}
        self._mtimes: dict[str, float] = {}
        self.refresh_all()

    @property
    def root(self) -> str:
        """Return the absolute specification root."""
        return self._root

    def _index_file(self, path: str) -> int:
        """Scan one file; returns the number of symbols recorded."""
        try:
            lines = _read_lines(path)
        except OSError:
            return 0
        found = 0
        for lineno, line in enumerate(lines, start=1):
            for match in PART_PATTERN.finditer(line):
                symbol = "PART %s" % match.group(1)
                self._symbols[symbol] = {
                    "symbol": symbol,
                    "kind": "PART",
                    "uri": "file://%s" % path,
                    "path": path,
                    "line": lineno,
                    "context": line.strip()[:200],
                }
                found += 1
            for match in INV_PATTERN.finditer(line):
                symbol = "INV-%s" % match.group(1)
                if symbol not in self._symbols:
                    self._symbols[symbol] = {
                        "symbol": symbol,
                        "kind": "INV",
                        "uri": "file://%s" % path,
                        "path": path,
                        "line": lineno,
                        "context": line.strip()[:200],
                    }
                    found += 1
        try:
            self._mtimes[path] = os.path.getmtime(path)
        except OSError:
            self._mtimes.pop(path, None)
        return found

    def _iter_spec_files(self) -> list[str]:
        collected: list[str] = []
        for current, _dirnames, filenames in os.walk(self._root, followlinks=False):
            _dirnames.sort()
            for name in sorted(filenames):
                if name.endswith((".md", ".txt", ".py", ".yaml", ".yml", ".json")):
                    collected.append(os.path.join(current, name))
        return collected

    def refresh_all(self) -> dict:
        """Rebuild the whole index; returns ``{"files", "symbols"}``."""
        self._symbols = {}
        self._mtimes = {}
        files = self._iter_spec_files()
        for path in files:
            self._index_file(path)
        return {"files": len(files), "symbols": len(self._symbols)}

    def refresh_if_stale(self, path: str | None = None) -> list[str]:
        """Rescan files whose mtime changed; returns refreshed paths.

        With ``path`` set, only that file is considered (unknown or
        vanished files yield ``[]``). With ``path`` unset, every known
        file plus newly discovered files are considered. A file whose
        content changed is fully rescanned after dropping its old
        symbols so stale entries never linger.
        """
        candidates = [path] if path is not None else self._iter_spec_files()
        refreshed: list[str] = []
        for candidate in candidates:
            if not isinstance(candidate, str) or not candidate:
                continue
            absolute = candidate if os.path.isabs(candidate) else os.path.join(self._root, candidate)
            if not os.path.isfile(absolute):
                if absolute in self._mtimes:
                    self._mtimes.pop(absolute, None)
                    stale = [key for key, entry in self._symbols.items() if entry.get("path") == absolute]
                    for key in stale:
                        del self._symbols[key]
                    refreshed.append(absolute)
                continue
            try:
                mtime = os.path.getmtime(absolute)
            except OSError:
                continue
            if self._mtimes.get(absolute) != mtime:
                stale = [key for key, entry in self._symbols.items() if entry.get("path") == absolute]
                for key in stale:
                    del self._symbols[key]
                self._index_file(absolute)
                refreshed.append(absolute)
        return sorted(refreshed)

    def symbols(self) -> list[str]:
        """Return all known symbol names in sorted order."""
        return sorted(self._symbols.keys())

    def symbol_count(self) -> int:
        """Return the number of indexed symbols."""
        return len(self._symbols)

    def definition(self, symbol: str) -> dict | None:
        """Return ``{"uri", "line"}`` for a symbol, or ``None`` (fail-open)."""
        if not isinstance(symbol, str) or not symbol:
            return None
        entry = self._symbols.get(symbol.strip())
        if entry is None:
            return None
        return {"uri": entry["uri"], "line": entry["line"], "path": entry["path"]}

    def hover(self, symbol: str) -> str | None:
        """Return markdown context for a symbol, or ``None`` (fail-open)."""
        if not isinstance(symbol, str) or not symbol:
            return None
        entry = self._symbols.get(symbol.strip())
        if entry is None:
            return None
        return "**%s** (%s, line %d)\n\n%s" % (
            entry["symbol"],
            entry["path"],
            entry["line"],
            entry["context"] or "(no context line)",
        )

    def search(self, prefix: str) -> list[str]:
        """Return symbols starting with ``prefix``, sorted (fail-open)."""
        if not isinstance(prefix, str):
            return []
        return sorted([name for name in self._symbols if name.startswith(prefix)])


def definition(index: SpecIndex, symbol: str) -> dict | None:
    """Module-level definition handler used by both transports."""
    if not isinstance(index, SpecIndex):
        raise ValueError("index must be a SpecIndex")
    return index.definition(symbol)


def hover(index: SpecIndex, symbol: str) -> str | None:
    """Module-level hover handler used by both transports."""
    if not isinstance(index, SpecIndex):
        raise ValueError("index must be a SpecIndex")
    return index.hover(symbol)


def extract_symbol_at(line_text: str, character: int) -> str | None:
    """Return the PART/INV symbol under a cursor offset, else None."""
    if not isinstance(line_text, str) or not isinstance(character, int):
        return None
    if character < 0 or character > len(line_text):
        return None
    for pattern in (PART_PATTERN, INV_PATTERN):
        for match in pattern.finditer(line_text):
            if match.start() <= character <= match.end():
                if pattern is PART_PATTERN:
                    return "PART %s" % match.group(1)
                return "INV-%s" % match.group(1)
    return None


def create_server(index: SpecIndex):
    """Create a pygls language server bound to ``index``.

    Raises ``RuntimeError`` when ``pygls`` is not installed; callers
    should fall back to :func:`run_stdio_fallback`.
    """
    if not _PYGLS_AVAILABLE or _PyglsServer is None:
        raise RuntimeError("pygls is not installed; use run_stdio_fallback instead")
    if not isinstance(index, SpecIndex):
        raise ValueError("index must be a SpecIndex")
    server = _PyglsServer("peerforge-spec-server", "v1")

    @server.feature("textDocument/definition")
    def on_definition(params):  # type: ignore[no-untyped-def]
        try:
            uri = params.text_document.uri
            line_no = params.position.line
            character = params.position.character
            path = uri[7:] if uri.startswith("file://") else uri
            index.refresh_if_stale(path)
            lines = _read_lines(path)
            symbol = extract_symbol_at(lines[line_no], character) if 0 <= line_no < len(lines) else None
            if symbol is None:
                return None
            location = index.definition(symbol)
            if location is None:
                return None
            target_line = max(0, location["line"] - 1)
            return {
                "uri": location["uri"],
                "range": {
                    "start": {"line": target_line, "character": 0},
                    "end": {"line": target_line, "character": 0},
                },
            }
        except Exception:
            return None

    @server.feature("textDocument/hover")
    def on_hover(params):  # type: ignore[no-untyped-def]
        try:
            uri = params.text_document.uri
            line_no = params.position.line
            character = params.position.character
            path = uri[7:] if uri.startswith("file://") else uri
            index.refresh_if_stale(path)
            lines = _read_lines(path)
            symbol = extract_symbol_at(lines[line_no], character) if 0 <= line_no < len(lines) else None
            if symbol is None:
                return None
            text = index.hover(symbol)
            if text is None:
                return None
            return {"contents": {"kind": "markdown", "value": text}}
        except Exception:
            return None

    return server


def _encode_rpc(payload: dict) -> bytes:
    body = json.dumps(payload).encode("utf-8")
    return ("Content-Length: %d\r\n\r\n" % len(body)).encode("ascii") + body


def _decode_buffer(buffer: bytes) -> tuple[list[dict], bytes]:
    messages: list[dict] = []
    rest = buffer
    while True:
        header_end = rest.find(b"\r\n\r\n")
        if header_end < 0:
            break
        header = rest[:header_end].decode("ascii", errors="replace")
        length = None
        for line in header.split("\r\n"):
            if line.lower().startswith("content-length:"):
                try:
                    length = int(line.split(":", 1)[1].strip())
                except ValueError:
                    length = None
        if length is None or length < 0:
            rest = rest[header_end + 4 :]
            continue
        body = rest[header_end + 4 : header_end + 4 + length]
        if len(body) < length:
            break
        try:
            messages.append(json.loads(body.decode("utf-8")))
        except ValueError:
            rest = rest[header_end + 4 + length :]
            continue
        rest = rest[header_end + 4 + length :]
    return messages, rest


def run_stdio_fallback(index: SpecIndex, stdin=None, stdout=None) -> int:
    """Serve definition/hover over stdio JSON-RPC (fail-open fallback).

    Handles ``initialize``, ``textDocument/definition``,
    ``textDocument/hover`` and ``shutdown``/``exit``; any other method
    yields a ``null`` result. Unknown symbols yield ``null`` results.
    Returns 0 on clean ``exit``.
    """
    if not isinstance(index, SpecIndex):
        raise ValueError("index must be a SpecIndex")
    reader = stdin if stdin is not None else sys.stdin.buffer
    writer = stdout if stdout is not None else sys.stdout.buffer
    buffer = b""
    running = True
    while running:
        chunk = reader.read(4096)
        if not chunk:
            break
        buffer += chunk
        messages, buffer = _decode_buffer(buffer)
        for message in messages:
            if not isinstance(message, dict):
                continue
            method = message.get("method")
            msg_id = message.get("id")
            params = message.get("params", {})
            if not isinstance(params, dict):
                params = {}

            def respond(result) -> None:  # noqa: B023
                if msg_id is None:
                    return
                writer.write(_encode_rpc({"jsonrpc": "2.0", "id": msg_id, "result": result}))
                writer.flush()

            if method == "initialize":
                respond({"capabilities": {"definitionProvider": True, "hoverProvider": True}, "serverInfo": {"name": "peerforge-spec-server-fallback"}})
            elif method == "textDocument/definition":
                symbol = _symbol_from_params(index, params)
                location = index.definition(symbol) if symbol else None
                if location is None:
                    respond(None)
                else:
                    target = max(0, location["line"] - 1)
                    respond(
                        {
                            "uri": location["uri"],
                            "range": {
                                "start": {"line": target, "character": 0},
                                "end": {"line": target, "character": 0},
                            },
                        }
                    )
            elif method == "textDocument/hover":
                symbol = _symbol_from_params(index, params)
                text = index.hover(symbol) if symbol else None
                respond(None if text is None else {"contents": {"kind": "markdown", "value": text}})
            elif method == "shutdown":
                respond(None)
            elif method == "exit":
                running = False
                break
            elif msg_id is not None:
                respond(None)
    return 0


def _symbol_from_params(index: SpecIndex, params: dict) -> str | None:
    """Resolve the symbol under a textDocument/position pair, else None."""
    try:
        doc = params.get("textDocument", {})
        position = params.get("position", {})
        uri = doc.get("uri", "")
        line_no = int(position.get("line", -1))
        character = int(position.get("character", -1))
        path = uri[7:] if isinstance(uri, str) and uri.startswith("file://") else uri
        if not isinstance(path, str) or not path or not os.path.isfile(path):
            return None
        index.refresh_if_stale(path)
        lines = _read_lines(path)
        if line_no < 0 or line_no >= len(lines):
            return None
        return extract_symbol_at(lines[line_no], character)
    except (ValueError, TypeError, OSError):
        return None


def main(argv: list[str] | None = None) -> int:
    """Entry point: pygls server when available, stdio fallback otherwise."""
    import argparse

    parser = argparse.ArgumentParser(description="PART/INV language server")
    parser.add_argument("root", help="specification root to index")
    args = parser.parse_args(argv)
    try:
        index = SpecIndex(args.root)
    except (NotADirectoryError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if _PYGLS_AVAILABLE:
        server = create_server(index)
        server.start_io()
        return 0
    print("pygls unavailable; serving stdio fallback (%s)" % FAIL_OPEN_NOTE, file=sys.stderr)
    return run_stdio_fallback(index)


if __name__ == "__main__":
    raise SystemExit(main())
