#!/usr/bin/env python3
"""Surgical merge v8.15 -> v8.16 (external-feedback closure, PART 174)."""
import difflib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path("/opt/peerforge")
BASE = ROOT / "design/spec/adverge_research_creation_plan_v8.15-spec.md"
OUT = ROOT / "design/spec/adverge_research_creation_plan_v8.16-spec.md"
IP = ROOT / "design/spec/archive/improvement-plans"
SA = IP / "v816-174a-core.md"
SB = IP / "v816-174b-system.md"
REPORT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/v8.16-report.json")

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
    base_lines = base.splitlines()
    assert len(base_lines) == 84645, f"base {len(base_lines)}"
    assert len(re.findall(r"^# PART 174\b", base, re.M)) == 0, "PART 174 clash"
    for label, txt in (("174a", sa), ("174b", sb)):
        v = banned_active(txt, label)
        assert not v, f"banned active in {label}: {v}"

    new_title = ("# PEERFORGE ADVERGE v8.16 — THE UNIFIED, IDIOT-PROOF, BUILD-READY MASTER SPECIFICATION "
                 "(v8.15 + EXTERNAL-FEEDBACK CLOSURE: API DEFINITIONS + AUTH + PLUGIN SIGNING + SANITIZER + UI/PERF FIXES)")
    out_text = base.replace(base_lines[0], new_title, 1)
    authority = (
        "\n> **v8.16 Authority (normative, additive over v8.15, fully self-contained):** "
        "v8.15 verbatim plus PART 174 (EXTERNAL-FEEDBACK CLOSURE). "
        "§A (§A source): D.0 verdict ledger (28 claims adjudicated with file:line evidence; "
        "REFUTED items unchanged), DiscoveryLog API (INV-57), orchestrated loop (INV-58), "
        "analyzer provenance (INV-59), path registry (INV-60), per-route authz + quarantine "
        "(INV-61/62), scrub (INV-63), NVD bounds (INV-64), freeze callable scope. "
        "§B: daemon token (INV-65), plugin signing (INV-66), ingest sanitizer (INV-67), "
        "index lock, SSE replay (INV-68), TOCTOU hook guard, MI/cache/race/locks/batch/cap "
        "fixes, GUI boot + Paper Mode + panels + rail, tree-cap, E2E smoke, conventions, "
        "glosses. §C: sequence + state diagrams, CSS, deltas, INV-CONT-57..68, T-CONT-56..65. "
        "Honest deferrals retained (Rust auditor, Ollama, neuro-symbolic, cross-mode "
        "consumption, secrets-template). Precedence: 174 > all earlier on conflict; "
        "earlier bytes untouched. Banned zero active; FREEZE-1 (callable scope) respected.\n"
    )
    out_text = out_text.replace("\n> **v8.15 Authority",
                                authority + "\n> **v8.15 Authority", 1)
    part174 = ("\n---\n# PART 174 — EXTERNAL-FEEDBACK CLOSURE (v8.16 NEW)\n\n"
               "> **Version:** 8.16-FEEDBACK-CLOSURE\n"
               "> **Date:** 2026-09-11\n"
               "> **Status:** BUILD-READY — FULLY SELF-CONTAINED; VERDICTS FIRST, PATCHES SECOND.\n"
               "> **Authority:** Every fix below traces to a D.0 verdict row; REFUTED rows "
               "received no change (phantom fixes refused). Additive; default-on.\n\n"
               + sa + "\n\n" + sb + "\n")
    full = out_text + part174 + "\n"
    OUT.write_text(full, encoding="utf-8")

    final = OUT.read_text(encoding="utf-8")
    new_lines = len(final.splitlines())
    idx = next(i for i, l in enumerate(final.splitlines()) if l.startswith("# PART 174"))
    head = final.splitlines()[:idx]
    headdiff = [d for d in difflib.unified_diff(base_lines, head, lineterm="", n=0)
                if d.startswith(("+", "-")) and not d.startswith(("+++", "---"))]
    hits174 = len(re.findall(r"^# PART 174\b", final, re.M))
    inv_new = [n for n in range(57, 69) if f"INV-CONT-{n}" in final]
    t_new = [n for n in range(56, 66) if f"T-CONT-{n}" in final]
    bv = banned_active(final, "v8.16")
    base_ph = len(REAL_PH.findall(base))
    new_ph = len(REAL_PH.findall(final)) - base_ph
    report = {
        "base_lines": 84645, "new_lines": new_lines, "line_delta": new_lines - 84645,
        "head_diff_changed_lines": len(headdiff),
        "part_174_hits": hits174,
        "inv_cont_57_68_present": inv_new,
        "t_cont_56_65_present": t_new,
        "placeholder_new": new_ph,
        "banned_violations_final": bv,
        "aliases_retained": {str(p): (f"# PART {p}" in final) for p in (199, 200, 202, 203, 204, 205)},
    }
    REPORT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    # Post-gate: syntax-check new-region code blocks (excerpt-tolerant:
    # method excerpts are dedented before compile — they patch host-class
    # bodies; Ellipsis-prose inside code is forbidden, see D.8 fix).
    import subprocess as _sp
    import tempfile as _tf
    import textwrap as _tw
    fails = []
    _blocks, _cur = [], None
    for _l in OUT.read_text(encoding="utf-8", errors="ignore").splitlines()[84645:]:
        _s = _l.strip()
        if _s.startswith("```"):
            if _cur is None:
                _cur = [_s[3:].strip().split()[0] if len(_s) > 3 else "", []]
            else:
                _blocks.append((_cur[0], "\n".join(_cur[1]))); _cur = None
        elif _cur is not None:
            _cur[1].append(_l)
    for _lang, _code in _blocks:
        if _lang == "python":
            try:
                compile(_tw.dedent(_code), "<new>", "exec")
            except SyntaxError as _e:
                fails.append(str(_e)[:120])
        elif _lang in ("bash", "sh"):
            with _tf.NamedTemporaryFile("w", suffix=".sh", delete=False) as _f:
                _f.write(_code); _p = _f.name
            _r = _sp.run(["bash", "-n", _p], capture_output=True, text=True)
            if _r.returncode:
                fails.append(_r.stderr[:120])
    report["syntax_fails"] = fails
    REPORT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({"syntax_fails": fails}, indent=1))
    ok = (hits174 == 1 and len(inv_new) == 12 and len(t_new) == 10
          and new_ph == 0 and not bv and len(headdiff) <= 8 and not fails)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
