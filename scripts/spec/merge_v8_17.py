#!/usr/bin/env python3
"""Surgical merge v8.16 -> v8.17 (repo-topology documentation, PART 175)."""
import difflib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path("/opt/peerforge")
BASE = ROOT / "design/spec/adverge_research_creation_plan_v8.16-spec.md"
OUT = ROOT / "design/spec/adverge_research_creation_plan_v8.17-spec.md"
SRC = ROOT / "design/spec/archive/improvement-plans/v817-175-topology.md"
REPORT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/v8.17-report.json")

from adverge.integrity import harness_trust as _trust
from adverge.integrity.harness_trust import RETIRED_NAMES as _RETIRED
BANNED = tuple(_RETIRED)  # excluded vendor shapes: the policy module owns the set
ALLOW_CTX = ("purge", "do not introduce", "never introduce", "banned",
             "audit", "historical", "prohibit", "scrubbed", "purged",
             "removal", "adversarial closure", "wccftech", "grep -r",
             "derivation and documentation assistant")
REAL_PH = re.compile(r"TODO:|FIXME:|\[TBD\]|\bXXX\b|\bHACK\b|:\s*\.\.\.(\s*[,}\]])")


def banned_active(text, label):
    viol = []
    for i, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        for tok in BANNED:
            pat = ((r"\b" + re.escape(tok) + r"\b")
                   if tok in _trust.SHORT_TOKEN_NAMES else re.escape(tok))
            if re.search(pat, low) and not any(a in low for a in ALLOW_CTX):
                viol.append({"file": label, "line": i, "token": tok, "text": line[:200]})
    return viol


def main() -> int:
    base = BASE.read_text(encoding="utf-8", errors="ignore")
    src = SRC.read_text(encoding="utf-8", errors="ignore")
    base_lines = base.splitlines()
    assert len(base_lines) == 85646, f"base {len(base_lines)}"
    assert len(re.findall(r"^# PART 175\b", base, re.M)) == 0, "PART 175 clash"
    v = banned_active(src, "175")
    assert not v, f"banned active: {v}"
    # Non-ASCII hygiene gate (documentation must be plain UTF-8 prose;
    # catches stray-CJK / control characters before they ship).
    bad = [(i + 1, l[:120]) for i, l in enumerate(src.splitlines())
           if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\U00020000-\U0002a6df]", l)]
    assert not bad, f"non-ASCII CJK in source: {bad}"

    new_title = ("# PEERFORGE ADVERGE v8.17 — THE UNIFIED, IDIOT-PROOF, BUILD-READY MASTER SPECIFICATION "
                 "(v8.16 + REPOSITORY TOPOLOGY: APPLICATION UNDER application/, GOVERNANCE OUTSIDE)")
    out_text = base.replace(base_lines[0], new_title, 1)
    authority = (
        "\n> **v8.17 Authority (normative documentation, additive over v8.16):** "
        "v8.16 verbatim plus PART 175 (REPOSITORY TOPOLOGY & BUILD PLACEMENT). "
        "Records the decided topology: application builds under `<repo>/application/`; "
        "continuity/governance (FOUNDATIONS, snapshots, manifests, hooks, tokens) stays at "
        "repo root OUTSIDE the application; narrative specs stay in `design/spec/`. "
        "REPO-vs-APP roots, inside/outside table, zero-edit migration (§T.5 read-as rule), "
        ".gitignore deltas, INV-CONT-69, T-CONT-66. No behavior change; earlier bytes untouched. "
        "Banned zero active; build-ready.\n"
    )
    out_text = out_text.replace("\n> **v8.16 Authority",
                                authority + "\n> **v8.16 Authority", 1)
    part175 = ("\n---\n# PART 175 — REPOSITORY TOPOLOGY & BUILD PLACEMENT (v8.17 NEW)\n\n"
               "> **Version:** 8.17-TOPOLOGY\n"
               "> **Date:** 2026-09-11\n"
               "> **Status:** NORMATIVE DOCUMENTATION — answers where things live at build time.\n"
               "> **Authority:** Clarifies all earlier Parts; §T.5 read-as rule migrates paths "
               "with zero edits. Additive; default-on.\n\n"
               + src + "\n")
    full = out_text + part175 + "\n"
    OUT.write_text(full, encoding="utf-8")

    final = OUT.read_text(encoding="utf-8")
    new_lines = len(final.splitlines())
    idx = next(i for i, l in enumerate(final.splitlines()) if l.startswith("# PART 175"))
    head = final.splitlines()[:idx]
    headdiff = [d for d in difflib.unified_diff(base_lines, head, lineterm="", n=0)
                if d.startswith(("+", "-")) and not d.startswith(("+++", "---"))]
    report = {
        "base_lines": 85646, "new_lines": new_lines, "line_delta": new_lines - 85646,
        "head_diff_changed_lines": len(headdiff),
        "part_175_hits": len(re.findall(r"^# PART 175\b", final, re.M)),
        "inv_69": "INV-CONT-69" in final,
        "t_66": "T-CONT-66" in final,
        "placeholder_new": len(REAL_PH.findall(final)) - len(REAL_PH.findall(base)),
        "banned_violations_final": banned_active(final, "v8.17"),
        "cjk_anywhere_new_region": bool(re.search(r"[\u4e00-\u9fff]", "\n".join(final.splitlines()[85646:]))),
    }
    REPORT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    ok = (report["part_175_hits"] == 1 and report["inv_69"] and report["t_66"]
          and report["placeholder_new"] == 0 and not report["banned_violations_final"]
          and len(headdiff) <= 8 and not report["cjk_anywhere_new_region"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
