#!/usr/bin/env python3
# tools/spec/render_mermaid.py — R-06 diagram rendering gate scaffolding.
# Extracts mermaid fences, renders via `mmdc` when available, else SKIP.
# Known historical fragments (frozen bytes) live in diagram_allowlist.json
# keyed by sha256 of the normalized body — line numbers are never used.

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ALLOWLIST = REPO / "tools" / "spec" / "diagram_allowlist.json"
HDR = ("graph ", "graph\n", "flowchart ", "sequenceDiagram", "classDiagram",
       "stateDiagram", "erDiagram", "gantt", "pie", "journey", "mindmap",
       "timeline")


def _sha(body: str) -> str:
    norm = "\n".join(ln.rstrip() for ln in body.splitlines()).strip() + "\n"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def load_allowlist() -> dict:
    if ALLOWLIST.is_file():
        return json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    return {"fragments": {}}


def extract(spec_path) -> list:
    """[(open_line, body)] for every mermaid fence (line-based)."""
    lines = Path(spec_path).read_text(encoding="utf-8").splitlines()
    out = []
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("```"):
            lang = lines[i].strip()[3:].strip().split()[0] if len(lines[i].strip()) > 3 else ""
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            if j < len(lines) and lang == "mermaid":
                out.append((i + 1, lines[i + 1:j]))
            if j < len(lines):
                i = j + 1
                continue
            break
        i += 1
    return out


def classify(body: list) -> str:
    """headed | fragment | init (%% header with diagram on line 2)."""
    text = [ln for ln in body if ln.strip()]
    if not text:
        return "fragment"
    first = text[0].strip()
    if first.startswith(HDR):
        return "headed"
    if first.startswith("%%") and len(text) > 1 and text[1].strip().startswith(HDR):
        return "headed"
    return "fragment"


def render(spec_path, out_dir, mmdc: str | None = None) -> dict:
    """Render headed blocks. Returns report dict; never raises."""
    blocks = extract(spec_path)
    allow = load_allowlist().get("fragments", {})
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = mmdc or shutil.which("mmdc")
    report: dict = {"blocks": len(blocks), "rendered": 0, "skipped": [],
                    "failed": [], "status": "ok"}
    if exe is None:
        report["status"] = "skipped"
        report["reason"] = "mmdc not installed (npm i -g @mermaid-js/mermaid-cli)"
        return report
    for ln, body in blocks:
        digest = _sha("\n".join(body))
        cls = classify(body)
        if cls == "fragment":
            if digest in allow:
                report["skipped"].append({"line": ln, "sha": digest[:12],
                                         "record": allow[digest]})
                continue
            report["failed"].append({"line": ln, "reason": "unallowlisted fragment"})
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".mmd", delete=False) as fh:
            fh.write("\n".join(body) + "\n")
            src = fh.name
        dst = str(out_dir / f"diagram_L{ln}.svg")
        try:
            proc = subprocess.run([exe, "-i", src, "-o", dst],
                                  capture_output=True, text=True, timeout=120)
            if proc.returncode == 0 and Path(dst).is_file() \
                    and Path(dst).stat().st_size > 0:
                report["rendered"] += 1
            else:
                report["failed"].append({"line": ln, "reason": proc.stderr.strip()[-200:]})
        except Exception as exc:  # noqa: BLE001 - record, don't crash
            report["failed"].append({"line": ln, "reason": str(exc)[:200]})
        finally:
            Path(src).unlink(missing_ok=True)
    if report["failed"]:
        report["status"] = "failed"
    return report


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Render spec mermaid blocks")
    ap.add_argument("spec", nargs="?", default=str(
        REPO / "design" / "spec" / "adverge_research_creation_plan_v9.6-spec.md"))
    ap.add_argument("--out", default="workspace/diagrams")
    ap.add_argument("--mmdc", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    rep = render(args.spec, REPO / args.out, args.mmdc)
    if args.json:
        print(json.dumps(rep, indent=2, sort_keys=True))
    else:
        print("mermaid: %(blocks)d blocks, %(rendered)d rendered, "
              "%(skipped)d skipped, %(failed)d failed [%(status)s]"
              % {**rep, "skipped": len(rep["skipped"]), "failed": len(rep["failed"])})
    return 0 if rep["status"] in ("ok", "skipped") else 1


if __name__ == "__main__":
    raise SystemExit(main())
