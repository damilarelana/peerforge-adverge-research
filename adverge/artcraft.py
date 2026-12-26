"""ArtCraft deterministic tools, discovered from the host (2026-12-10).

ArtCraft is a suite of locally installed, agent-native applications (PhotoCraft,
FilmCraft, VectorCraft, DesignCraft, PdfCraft, WordCraft, DeckCraft, …).  They
are deterministic where a generative model is not: PDF inspection, text
extraction, rendering, checks, composition and document layout are repeatable
operations with a command registry and MCP bridge.

This module is the *only* place the product names those executables.  It
discovers what is installed, exposes an allowlisted command surface, and keeps
every path inside the caller's read/write roots.  It never installs, downloads
or opens a GUI; a missing executable is a typed unavailable result.

The catalog is capability metadata, not a promise: ``available`` is measured
with ``shutil.which`` at call time.  The writer-facing operations implemented
here are the ones with a stable CLI contract (PdfCraft).  Every application
also exposes ``mcp`` (JSON-RPC on stdio); ``mcp_command`` returns the argv for
an agent runner without starting it.
"""
from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

SCHEMA_VERSION = 1

#: Every installed ArtCraft application, its executable and the capability
#: vocabulary the skill documents declare.  A row is metadata; availability is
#: measured, never inferred from this table.
APPS: Dict[str, Dict[str, Any]] = {
    "photocraft": {"label": "PhotoCraft", "binary": "photocraft-cli",
                   "capabilities": ("images", "layers", "selections", "text", "workflows")},
    "lightcraft": {"label": "LightCraft", "binary": "lightcraft-cli",
                   "capabilities": ("photos", "library", "develop", "crop", "export")},
    "filmcraft": {"label": "FilmCraft", "binary": "filmcraft-cli",
                  "capabilities": ("video", "timeline", "audio", "colour", "export")},
    "vectorcraft": {"label": "VectorCraft", "binary": "vectorcraft-cli",
                    "capabilities": ("vector", "paths", "svg", "pdf", "effects")},
    "designcraft": {"label": "DesignCraft", "binary": "designcraft-cli",
                    "capabilities": ("layout", "text-frames", "styles", "data-merge", "png", "pdf")},
    "deckcraft": {"label": "DeckCraft", "binary": "deckcraft-cli",
                  "capabilities": ("slides", "presentation", "export")},
    "wordcraft": {"label": "WordCraft", "binary": "wordcraft-cli",
                  "capabilities": ("documents", "text", "styles", "export")},
    "pdfcraft": {"label": "PdfCraft", "binary": "pdfcraft-cli",
                 "capabilities": ("pdf-info", "pdf-text", "pdf-render", "pdf-check",
                                  "pdf-audit", "pdf-combine", "pdf-extract", "pdf-split")},
    "figcraft": {"label": "FigCraft", "binary": "figcraft-cli",
                 "capabilities": ("figures", "diagrams", "export")},
    "gridcraft": {"label": "GridCraft", "binary": "gridcraft-cli",
                  "capabilities": ("grids", "layout", "export")},
    "effectcraft": {"label": "EffectCraft", "binary": "effectcraft-cli",
                    "capabilities": ("effects", "compositing", "export")},
    "soundcraft": {"label": "SoundCraft", "binary": "soundcraft-cli",
                   "capabilities": ("audio", "editing", "export")},
    "anicraft": {"label": "AniCraft", "binary": "anicraft-cli",
                 "capabilities": ("animation", "timeline", "export")},
    "cadcraft": {"label": "CadCraft", "binary": "cadcraft-cli",
                 "capabilities": ("cad", "technical-drawings", "export")},
    "solidcraft": {"label": "SolidCraft", "binary": "solidcraft-cli",
                   "capabilities": ("solid-modelling", "3d", "export")},
    "materialcraft": {"label": "MaterialCraft", "binary": "materialcraft-cli",
                      "capabilities": ("materials", "textures", "export")},
    "texturecraft": {"label": "TextureCraft", "binary": "texturecraft-cli",
                     "capabilities": ("textures", "images", "export")},
}

#: PdfCraft verbs this module will execute.  The list is closed: a new verb is a
#: deliberate edit, not a passthrough from a model.
PDF_VERBS = frozenset(("info", "text", "render", "check", "audit",
                       "combine", "extract", "split"))


class ArtCraftError(ValueError):
    """A refused or unavailable ArtCraft operation."""


def binary(app: str) -> str:
    row = APPS.get(str(app or "").lower())
    if row is None:
        raise ArtCraftError("unknown ArtCraft application: %r" % app)
    return str(row["binary"])


def available(app: str) -> bool:
    try:
        return bool(shutil.which(binary(app)))
    except ArtCraftError:
        return False


def available_apps() -> List[str]:
    return sorted(name for name in APPS if available(name))


def catalog() -> List[Dict[str, Any]]:
    """One measured row per application; no row claims an absent executable."""
    rows: List[Dict[str, Any]] = []
    for name, row in sorted(APPS.items()):
        bin_name = str(row["binary"])
        found = shutil.which(bin_name)
        rows.append({
            "id": name,
            "label": str(row["label"]),
            "kind": "artcraft",
            "binary": bin_name,
            "available": bool(found),
            "path": found or "",
            "capabilities": list(row["capabilities"]),
        })
    return rows


def _inside(path: Path, roots: Sequence[Path]) -> bool:
    try:
        target = path.resolve()
    except OSError:
        return False
    for root in roots:
        try:
            target.relative_to(root.resolve())
            return True
        except (OSError, ValueError):
            continue
    return False


def _roots(read_roots: Optional[Iterable[str | Path]],
           write_roots: Optional[Iterable[str | Path]]) -> tuple[List[Path], List[Path]]:
    read = [Path(root).expanduser().resolve() for root in (read_roots or ())]
    write = [Path(root).expanduser().resolve() for root in (write_roots or ())]
    return read, write


def _run(argv: Sequence[str], *, timeout: float = 30.0,
         cwd: Optional[str | Path] = None) -> Dict[str, Any]:
    try:
        proc = subprocess.run(list(argv), capture_output=True, text=True,
                              timeout=timeout, cwd=str(cwd) if cwd else None,
                              check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc),
                "argv": list(argv)}
    return {"ok": proc.returncode == 0, "code": proc.returncode,
            "stdout": proc.stdout, "stderr": proc.stderr, "argv": list(argv)}


def pdf_info(path: str | Path, *, read_roots: Optional[Iterable[str | Path]] = None,
             timeout: float = 30.0) -> Dict[str, Any]:
    """PdfCraft ``info`` as parsed JSON; path must be under a read root."""
    target = Path(path)
    read, _ = _roots(read_roots, ())
    if read and not _inside(target, read):
        return {"ok": False, "error": "path outside the read roots", "path": str(target)}
    if not target.is_file():
        return {"ok": False, "error": "file not found", "path": str(target)}
    if not available("pdfcraft"):
        return {"ok": False, "error": "pdfcraft-cli is not installed"}
    result = _run([binary("pdfcraft"), "info", str(target)], timeout=timeout)
    if result.get("ok"):
        try:
            result["data"] = json.loads(result.get("stdout") or "{}")
        except ValueError:
            result["ok"] = False
            result["error"] = "pdfcraft info returned non-JSON"
    result["tool"] = "pdfcraft"
    return result


def pdf_text(path: str | Path, *, page: Optional[int] = None,
             read_roots: Optional[Iterable[str | Path]] = None,
             timeout: float = 30.0) -> Dict[str, Any]:
    target = Path(path)
    read, _ = _roots(read_roots, ())
    if read and not _inside(target, read):
        return {"ok": False, "error": "path outside the read roots"}
    if not target.is_file():
        return {"ok": False, "error": "file not found"}
    if not available("pdfcraft"):
        return {"ok": False, "error": "pdfcraft-cli is not installed"}
    argv = [binary("pdfcraft"), "text", str(target)]
    if page is not None:
        argv += ["--page", str(int(page))]
    result = _run(argv, timeout=timeout)
    result["tool"] = "pdfcraft"
    return result


def pdf_check(paths: Sequence[str | Path], *, read_roots: Optional[Iterable[str | Path]] = None,
              timeout: float = 60.0) -> Dict[str, Any]:
    """PdfCraft ``check`` over files/directories, bounded to the read roots."""
    read, _ = _roots(read_roots, ())
    targets: List[str] = []
    for item in paths:
        target = Path(item)
        if read and not _inside(target, read):
            return {"ok": False, "error": "path outside the read roots", "path": str(target)}
        if target.exists():
            targets.append(str(target))
    if not targets:
        return {"ok": False, "error": "no existing path to check"}
    if not available("pdfcraft"):
        return {"ok": False, "error": "pdfcraft-cli is not installed"}
    result = _run([binary("pdfcraft"), "check", *targets], timeout=timeout)
    result["tool"] = "pdfcraft"
    try:
        result["data"] = json.loads(result.get("stdout") or "{}")
    except ValueError:
        pass
    return result


def pdf_audit(path: str | Path, *, read_roots: Optional[Iterable[str | Path]] = None,
              timeout: float = 30.0) -> Dict[str, Any]:
    target = Path(path)
    read, _ = _roots(read_roots, ())
    if read and not _inside(target, read):
        return {"ok": False, "error": "path outside the read roots"}
    if not target.is_file():
        return {"ok": False, "error": "file not found"}
    if not available("pdfcraft"):
        return {"ok": False, "error": "pdfcraft-cli is not installed"}
    result = _run([binary("pdfcraft"), "audit", str(target)], timeout=timeout)
    result["tool"] = "pdfcraft"
    return result


def pdf_combine(inputs: Sequence[str | Path], out: str | Path, *,
                read_roots: Optional[Iterable[str | Path]] = None,
                write_roots: Optional[Iterable[str | Path]] = None,
                timeout: float = 60.0) -> Dict[str, Any]:
    """Combine PDFs into ``out``; every input is read-rooted and the output written-rooted."""
    read, write = _roots(read_roots, write_roots)
    target = Path(out)
    if read:
        for item in inputs:
            if not _inside(Path(item), read):
                return {"ok": False, "error": "input outside the read roots", "path": str(item)}
    if write and not _inside(target, write):
        return {"ok": False, "error": "output outside the write roots", "path": str(target)}
    if not target.parent.is_dir():
        return {"ok": False, "error": "output parent does not exist"}
    if not available("pdfcraft"):
        return {"ok": False, "error": "pdfcraft-cli is not installed"}
    result = _run([binary("pdfcraft"), "combine", *[str(p) for p in inputs],
                   "--out", str(target)], timeout=timeout)
    result["tool"] = "pdfcraft"
    return result


def pdf_render(path: str | Path, out: str | Path, *, page: int = 1, dpi: int = 96,
               read_roots: Optional[Iterable[str | Path]] = None,
               write_roots: Optional[Iterable[str | Path]] = None,
               timeout: float = 60.0) -> Dict[str, Any]:
    read, write = _roots(read_roots, write_roots)
    src, dst = Path(path), Path(out)
    if read and not _inside(src, read):
        return {"ok": False, "error": "source outside the read roots"}
    if write and not _inside(dst, write):
        return {"ok": False, "error": "output outside the write roots"}
    if not src.is_file() or not dst.parent.is_dir():
        return {"ok": False, "error": "source missing or output parent missing"}
    if not available("pdfcraft"):
        return {"ok": False, "error": "pdfcraft-cli is not installed"}
    result = _run([binary("pdfcraft"), "render", str(src), "--page", str(int(page)),
                   "--dpi", str(int(dpi)), "--out", str(dst)], timeout=timeout)
    result["tool"] = "pdfcraft"
    return result


def wordcraft_convert(src: str | Path, out: str | Path, *,
                      read_roots: Optional[Iterable[str | Path]] = None,
                      write_roots: Optional[Iterable[str | Path]] = None,
                      timeout: float = 120.0) -> Dict[str, Any]:
    """WordCraft ``convert`` (Markdown/HTML/DOCX -> PDF/DOCX/…).

    The operation is deterministic and local; both paths are confined to the
    caller's roots. This is the one content-generation CLI used by the plan.
    """
    source, target = Path(src), Path(out)
    read, write = _roots(read_roots, write_roots)
    if read and not _inside(source, read):
        return {"ok": False, "error": "source outside the read roots", "path": str(source)}
    if write and not _inside(target, write):
        return {"ok": False, "error": "output outside the write roots", "path": str(target)}
    if not source.is_file():
        return {"ok": False, "error": "source not found", "path": str(source)}
    if not target.parent.is_dir():
        return {"ok": False, "error": "output parent does not exist"}
    if not available("wordcraft"):
        return {"ok": False, "error": "wordcraft-cli is not installed"}
    result = _run([binary("wordcraft"), "convert", str(source), str(target)],
                  timeout=timeout)
    result["tool"] = "wordcraft"
    if result.get("ok") and not target.is_file():
        result["ok"] = False
        result["error"] = "wordcraft reported success without an output file"
    return result


def mcp_command(app: str) -> List[str]:
    """The stdio MCP argv for an application, or a refused result.

    The caller owns the process, its roots and its lifetime.  This function
    never starts it; a missing executable is refused before anything runs.
    """
    name = str(app or "").lower()
    bin_name = binary(name)
    found = shutil.which(bin_name)
    if not found:
        raise ArtCraftError("%s is not installed" % bin_name)
    if name == "pdfcraft":
        return [found, "mcp", "--compact"]
    return [found, "mcp", "--headless"]


def _mcp_process(app: str, read_roots: Optional[Iterable[str | Path]],
                 write_roots: Optional[Iterable[str | Path]]) -> subprocess.Popen:
    argv = mcp_command(app)
    read, write = _roots(read_roots, write_roots)
    if read or write:
        for root in read:
            argv += ["--automation-read-root", str(root)]
        for root in write:
            argv += ["--automation-write-root", str(root)]
    return subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, bufsize=1)


def _mcp_send(proc: subprocess.Popen, payload: Mapping[str, Any]) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
    proc.stdin.flush()


def _mcp_read(proc: subprocess.Popen, request_id: int, timeout: float) -> Dict[str, Any]:
    assert proc.stdout is not None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([proc.stdout], [], [], max(0.0, deadline - time.monotonic()))
        if not ready:
            break
        line = proc.stdout.readline()
        if not line:
            break
        try:
            payload = json.loads(line)
        except ValueError:
            continue
        if payload.get("id") == request_id:
            return payload
    return {"error": {"message": "MCP response timed out"}}


def mcp_tools(app: str, *, read_roots: Optional[Iterable[str | Path]] = None,
              write_roots: Optional[Iterable[str | Path]] = None,
              timeout: float = 30.0) -> Dict[str, Any]:
    """List one application's MCP tools without leaving a process behind."""
    try:
        proc = _mcp_process(app, read_roots, write_roots)
    except (ArtCraftError, OSError) as exc:
        return {"ok": False, "error": str(exc), "tool": app}
    try:
        _mcp_send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                    "clientInfo": {"name": "peerforge", "version": "1"}}})
        _mcp_read(proc, 1, timeout)
        _mcp_send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        _mcp_send(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        reply = _mcp_read(proc, 2, timeout)
        tools = ((reply.get("result") or {}).get("tools") or [])
        return {"ok": bool(tools), "tool": app,
                "tools": [{"name": row.get("name"), "description": row.get("description")}
                          for row in tools if isinstance(row, Mapping)]}
    except Exception as exc:  # noqa: BLE001 - a probe reports, it does not crash
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc), "tool": app}
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass


def mcp_call(app: str, tool: str, arguments: Optional[Mapping[str, Any]] = None, *,
             read_roots: Optional[Iterable[str | Path]] = None,
             write_roots: Optional[Iterable[str | Path]] = None,
             timeout: float = 60.0) -> Dict[str, Any]:
    """Call one MCP tool by name; the caller owns the arguments and roots.

    This is the deterministic path an agent uses for an ArtCraft operation that
    has no dedicated CLI verb. The process is started for this call only and is
    terminated in ``finally``; a missing app or an unknown tool is a typed
    refusal, never a fallback to another application.
    """
    if not str(tool or "").strip():
        return {"ok": False, "error": "tool name is required", "app": app}
    try:
        proc = _mcp_process(app, read_roots, write_roots)
    except (ArtCraftError, OSError) as exc:
        return {"ok": False, "error": str(exc), "app": app, "tool": tool}
    try:
        _mcp_send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                    "clientInfo": {"name": "peerforge", "version": "1"}}})
        _mcp_read(proc, 1, timeout)
        _mcp_send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        _mcp_send(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                         "params": {"name": str(tool), "arguments": dict(arguments or {})}})
        reply = _mcp_read(proc, 2, timeout)
        result = reply.get("result")
        error = reply.get("error")
        if error:
            return {"ok": False, "error": error.get("message") if isinstance(error, Mapping)
                    else str(error), "app": app, "tool": tool}
        return {"ok": True, "app": app, "tool": tool, "result": result}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc),
                "app": app, "tool": tool}
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass


def probe() -> Dict[str, Any]:
    """Measured availability for the whole suite."""
    rows = catalog()
    return {
        "schema_version": SCHEMA_VERSION,
        "applications": rows,
        "available": [row["id"] for row in rows if row["available"]],
        "missing": [row["id"] for row in rows if not row["available"]],
        "available_count": sum(1 for row in rows if row["available"]),
        "total": len(rows),
    }


__all__ = [
    "SCHEMA_VERSION", "APPS", "PDF_VERBS", "ArtCraftError", "binary",
    "available", "available_apps", "catalog", "pdf_info", "pdf_text",
    "pdf_check", "pdf_audit", "pdf_combine", "pdf_render", "wordcraft_convert",
    "mcp_command",
    "mcp_tools", "mcp_call", "probe",
]
