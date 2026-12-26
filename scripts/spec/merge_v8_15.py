#!/usr/bin/env python3
"""Surgical merge v8.14 -> v8.15 (continuity enforcement closure).

Appends PART 172 (§A validator/hash/robustness + §B claims/security) and
PART 173 (consolidated sync). Fails closed. Emits JSON report (argv[1]).
"""
import difflib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path("/opt/peerforge")
BASE = ROOT / "design/spec/adverge_research_creation_plan_v8.14-spec.md"
OUT = ROOT / "design/spec/adverge_research_creation_plan_v8.15-spec.md"
IP = ROOT / "design/spec/archive/improvement-plans"
SA = IP / "v815-172a-validator.md"
SB = IP / "v815-172b-claims.md"
SC = IP / "v815-173-sync.md"
REPORT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/v8.15-report.json")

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
    sa = SA.read_text(encoding="utf-8", errors="ignore")
    sb = SB.read_text(encoding="utf-8", errors="ignore")
    sc = SC.read_text(encoding="utf-8", errors="ignore")
    base_lines = base.splitlines()
    assert len(base_lines) == 82991, f"base {len(base_lines)}"
    for p in (168, 169, 170, 171):
        assert len(re.findall(rf"^# PART {p}\b", base, re.M)) == 1, f"base PART {p}"
    for p in (172, 173):
        assert f"# PART {p}" not in base, f"PART {p} clash"
    for label, txt in (("172a", sa), ("172b", sb), ("173", sc)):
        v = banned_active(txt, label)
        assert not v, f"banned active in {label}: {v}"

    la, lb, lc = len(sa.splitlines()), len(sb.splitlines()), len(sc.splitlines())
    new_title = ("# PEERFORGE ADVERGE v8.15 — THE UNIFIED, IDIOT-PROOF, BUILD-READY MASTER SPECIFICATION "
                 "(v8.14 + CONTINUITY ENFORCEMENT CLOSURE: 21-CHECK VALIDATOR + CLAIM INTEGRITY + HASH LIFECYCLE + H1-H4 + SYNC COMPLETION)")
    out_text = base.replace(base_lines[0], new_title, 1)
    authority = (
        "\n> **v8.15 Authority (normative, additive over v8.14, fully self-contained):** "
        "v8.14 verbatim plus PARTs 172–173. "
        f"PART 172 = ENFORCEMENT CLOSURE (§A validator/hash/robustness, {la} lines; §B claims/scheduler/snapshots/security, {lb} lines): "
        "hash recompute in postflight (INV-45), 21-entry CHECKS + checks 13–19 code (INV-46), "
        "H2 TRANSPORT-constant + H4 matrix + expanded H1/H3 (INV-47), claim conflict/expiry/lock/release-403 (INV-48/49), "
        "fail-closed loaders (INV-50), on_change/scheduler wiring (INV-51), snapshot keep-5 + restore (INV-52), "
        "volatile-read validation (INV-55), hook-bypass honesty + trailer gate (INV-56). "
        f"PART 173 = consolidated sync ({lc} lines): CSS bodies, 13 GUI surfaces, SSE envelope + reconnect, "
        "disclosure order, typed CLI, completed API/config, 22-node diagrams v2, Archify IR + delta rule, "
        "INV-CONT-45..56, T-CONT-46..55. Precedence: 172/173 > 168–171 on conflict; "
        "168–171 bytes untouched. Presentational corrections to v8.14: source line counts are "
        "1354/994/293 (wc -l; v8.14 text said 1355/995/294); hash-vs-gitignore correspondence is "
        "exact plus hash.txt itself. Banned agents zero active; FREEZE-1 respected; build-ready.\n"
    )
    out_text = out_text.replace("\n> **v8.14 Authority",
                                authority + "\n> **v8.14 Authority", 1)

    part172 = ("\n---\n# PART 172 — CONTINUITY ENFORCEMENT CLOSURE (v8.15 NEW)\n\n"
               "> **Version:** 8.15-ENFORCEMENT-CLOSURE\n"
               "> **Date:** 2026-09-11\n"
               "> **Status:** BUILD-READY — FULLY SELF-CONTAINED; ZERO PLACEHOLDERS; ALL EDGE CASES COVERED.\n"
               "> **Authority:** Closes every blocker/medium from the v8.15 five-audit program. "
               "§A = validator/hash/robustness; §B = claims/scheduler/snapshots/security. "
               "Supersedes PARTs 168–170 on conflict (index tables A.0/B.0). Additive; FREEZE-1; default-on.\n\n"
               + sa + "\n\n" + sb + "\n")
    part173 = ("\n---\n# PART 173 — v8.15 CONSOLIDATED SYNC COMPLETION (v8.15 NEW)\n\n"
               "> **Version:** 8.15-SYNC-FINAL\n"
               "> **Date:** 2026-09-11\n"
               "> **Status:** BUILD-READY — FULLY SELF-CONTAINED; completes PART 171 surfaces.\n"
               "> **Authority:** Superset completion of PART 171 (which remains normative where "
               "not contradicted). Closes UI-audit U1–U10.\n\n"
               + sc + "\n")
    full = out_text + part172 + part173 + "\n"
    OUT.write_text(full, encoding="utf-8")

    final = OUT.read_text(encoding="utf-8")
    new_lines = len(final.splitlines())
    idx = next(i for i, l in enumerate(final.splitlines()) if l.startswith("# PART 172"))
    head = final.splitlines()[:idx]
    headdiff = [d for d in difflib.unified_diff(base_lines, head, lineterm="", n=0)
                if d.startswith(("+", "-")) and not d.startswith(("+++", "---"))]
    # allowed head diffs: title line + authority insert (+ separators)
    part_hits = {p: len(re.findall(rf"^# PART {p}\b", final, re.M)) for p in (172, 173)}
    inv_new = [n for n in range(45, 57) if f"INV-CONT-{n}" in final]
    t_new = [n for n in range(46, 56) if f"T-CONT-{n}" in final]
    bv = banned_active(final, "v8.15")
    base_ph = len(REAL_PH.findall(base))
    new_ph = len(REAL_PH.findall(final)) - base_ph
    checks = len(re.findall(r"def check_\d+_", final))
    checks_entries = len(re.findall(r'^\s*\("[a-z_]+", check_\d+_\w+\)', final, re.M))
    report = {
        "base_lines": 82991, "new_lines": new_lines, "line_delta": new_lines - 82991,
        "src_lines": {"172a": la, "172b": lb, "173": lc},
        "head_diff_changed_lines": len(headdiff),
        "parts_172_173_hits": part_hits,
        "inv_cont_45_56_present": inv_new,
        "t_cont_46_55_present": t_new,
        "check_defs": checks, "checks_entries": checks_entries,
        "transport_const": 'TRANSPORT = "stdio"' in final,
        "placeholder_new": new_ph,
        "banned_violations_final": bv,
        "aliases_retained": {str(p): (f"# PART {p}" in final) for p in (199, 200, 202, 203, 204, 205)},
    }
    REPORT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    ok = (all(v == 1 for v in part_hits.values())
          and len(inv_new) == 12 and len(t_new) == 10
          and 'TRANSPORT = "stdio"' in final
          and new_ph == 0 and not bv
          and len(headdiff) <= 8)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
