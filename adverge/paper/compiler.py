"""Optional local TeX compiler for exported LaTeX manuscripts.

The product does not require a TeX installation: `render_latex` produces a
deterministic source file everywhere, and `compile_tex` uses `pdflatex` only
when it is present, with `-no-shell-escape` and a bounded timeout. A missing
compiler or a TeX error is an explicit status, never a fake PDF or a crash.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict

MAX_TEX_BYTES = 2_000_000
COMPILER = "pdflatex"
_GRAPHIC_RE = re.compile(
    r"\\includegraphics(?:\[[^\]]*\])?\{\\detokenize\{([^}]+)\}\}"
    r"|\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")


def _stage_assets(source: str, work: Path,
                  resource_dir: os.PathLike | str | None) -> str:
    """Copy relative ``\\includegraphics`` assets into the compile directory."""
    if not resource_dir:
        return source
    root = Path(resource_dir).resolve()

    def replace(match: "re.Match[str]") -> str:
        raw = (match.group(1) or match.group(2) or "").strip()
        if not raw:
            return match.group(0)
        candidate = Path(raw)
        if candidate.is_absolute():
            return match.group(0)
        target = (root / candidate).resolve()
        try:
            relative = target.relative_to(root)
        except ValueError:
            return match.group(0)
        if not target.is_file():
            return match.group(0)
        destination = work / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, destination)
        return match.group(0)

    return _GRAPHIC_RE.sub(replace, source)


def status() -> Dict[str, Any]:
    """Whether a local compiler is available, with a named reason when not."""
    executable = shutil.which(COMPILER)
    if executable:
        return {"available": True, "compiler": COMPILER, "path": executable,
                "reason": ""}
    return {"available": False, "compiler": "", "path": "",
            "reason": "pdflatex_not_installed"}


def compile_tex(tex: str, out_pdf: Path | str, *,
                timeout: float = 60.0,
                resource_dir: os.PathLike | str | None = None) -> Dict[str, Any]:
    """Compile one TeX source to `out_pdf` atomically.

    Returns `{"status": "built", "path", "bytes", "compiler"}` on success,
    `{"status": "unavailable", "reason": "pdflatex_not_installed"}` when no
    compiler exists, or `{"status": "failed", "reason", "detail", ...}`.
    """
    out = Path(out_pdf)
    executable = shutil.which(COMPILER)
    if not executable:
        return {"status": "unavailable", "reason": "pdflatex_not_installed",
                "compiler": "", "path": "", "bytes": 0}
    source = str(tex or "")
    encoded = source.encode("utf-8", errors="replace")
    if not source.strip():
        return {"status": "failed", "reason": "empty_source",
                "compiler": COMPILER, "path": "", "bytes": 0}
    if len(encoded) > MAX_TEX_BYTES:
        return {"status": "failed", "reason": "source_too_large",
                "compiler": COMPILER, "path": "", "bytes": 0}
    with tempfile.TemporaryDirectory(prefix="peerforge-tex-") as directory:
        work = Path(directory)
        tex_path = work / "paper.tex"
        staged_source = _stage_assets(source, work, resource_dir)
        tex_path.write_bytes(staged_source.encode("utf-8", errors="replace"))
        command = [executable, "-interaction=nonstopmode", "-halt-on-error",
                   "-no-shell-escape", "-output-directory", str(work),
                   str(tex_path)]
        try:
            proc = subprocess.run(
                command, cwd=str(work), capture_output=True, text=True,
                timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"status": "failed", "reason": "compile_timeout",
                    "compiler": COMPILER, "path": "", "bytes": 0}
        except OSError as exc:
            return {"status": "failed",
                    "reason": "compile_exec_error:" + type(exc).__name__,
                    "compiler": COMPILER, "path": "", "bytes": 0}
        first_output = ((proc.stdout or "") + "\n" + (proc.stderr or ""))
        if proc.returncode == 0 and re.search(
                r"undefined references|Citation .* undefined|Rerun to get",
                first_output, re.I):
            try:
                proc = subprocess.run(
                    command, cwd=str(work), capture_output=True, text=True,
                    timeout=timeout)
            except subprocess.TimeoutExpired:
                return {"status": "failed", "reason": "compile_timeout",
                        "compiler": COMPILER, "path": "", "bytes": 0}
            except OSError as exc:
                return {"status": "failed",
                        "reason": "compile_exec_error:" + type(exc).__name__,
                        "compiler": COMPILER, "path": "", "bytes": 0}
        produced = work / "paper.pdf"
        if proc.returncode != 0 or not produced.is_file():
            output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            return {"status": "failed", "reason": "compile_failed",
                    "returncode": proc.returncode,
                    "detail": output[-1200:], "compiler": COMPILER,
                    "path": "", "bytes": 0}
        data = produced.read_bytes()
        out.parent.mkdir(parents=True, exist_ok=True)
        staging = out.with_name(out.name + ".tmp.%d" % os.getpid())
        staging.write_bytes(data)
        os.replace(staging, out)
    return {"status": "built", "path": str(out), "bytes": len(data),
            "compiler": COMPILER}


__all__ = ["COMPILER", "MAX_TEX_BYTES", "compile_tex", "status"]
