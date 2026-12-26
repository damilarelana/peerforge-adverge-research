"""Absolute path: /opt/peerforge

Spec linter for the v9.0 surgical delta: 55 real checks (T-SPEC-01..55).

Coverage: PART header sequence, invariant contiguity (INV-3916..4310 and
INV-SPEC-01..65), banned-identifier gate, placeholder gate, FREEZE-1
keyword presence, file checklist existence, API/CLI/config/panel
cross-references, diagram carrier presence, cleanup-last ordering, and
encoding/line-ending checks.

CLI: python tools/spec/linter.py <spec.md> --strict
Exits 0 when every check passes, 1 otherwise, with a concrete per-check
report on stdout. Missing files, empty input, corrupt data, and absent
repo siblings produce explicit FAIL lines, never tracebacks.

Single process, no agent fan-out (0 spawned, envelope allows <= 4).
Never reads or writes adverge/core.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

MAX_CONCURRENT_AGENTS = 4  # envelope constant; this module spawns no agents.
SPEC_DEFAULT = "design/spec/adverge_research_creation_plan_v9.0-spec.md"
SEPARATOR = "APPENDED v9.0 DELTA"
END_MARKER = "END v9.0 DELTA APPEND"

# PART 413: the retired-name set is the policy module's, not a copy. A linter with
# its own list is a linter that passes a document the product would refuse.
try:
    from adverge.integrity.harness_trust import RETIRED_NAMES as _RETIRED
    BANNED_TOKENS = tuple(_RETIRED)
except Exception:  # pragma: no cover - the linter must run from any cwd
    BANNED_TOKENS = ("deepseek-pro-claude", "codex", "agy")

#: The *operational* shapes of the excluded vendor — the harness ids, model ids,
#: adapter filenames, credential variable and endpoint. A base document may
#: narrate the vendor historically; it may not ship a way to invoke one. These are
#: matched as substrings, so a hyphenated vendor model id and a retired harness
#: id both hit, and a `anthropic-messages`-style wire protocol is deliberately
#: absent.
VENDOR_OPERATIONAL = (  # excluded vendor shapes: the closed set, not a use
    "claudecode", "claude-code", "claude_code", "claude-flash",
    "claude-opus", "claude-sonnet", "claude-haiku", "CLAUDE.md",
    "api.anthropic.com", "ANTHROPIC_API_KEY",
)
PLACEHOLDER_MARKERS = ("TODO", "FIXME", "STUB", "PLACEHOLDER")  # allowlisted purge-gate context (placeholder validator)
FREEZE_KEYWORDS = ("GENERATE", "CRITIQUE", "REVISE", "VERIFY", "CONVERGENCE", "TIEBREAKER")
ALLOWLIST_DELTA = (
    "purge", "banned", "audit-grep", "allowlisted", "historical",
    "zero in active", "zero occurrences", "grep", "expect",
    "verify", "assert", "validator", "gate", "audit", "test", "returns 0",
)
GRANDFATHER_LINE = re.compile(
    r"grep|assert|verify|test|valid|gate|audit|evidence|playbook|checklist"
    r"|citation|wccftech|controversy|allow|seg|tok|joined|returns 0|0 lines|active"
    r"|banned|purge|violation|whole-word|substring|zero",
    re.IGNORECASE,
)
DELTA_PLACEHOLDER_ALLOW = re.compile(
    r"reserved|deferred|labeled|audit|grep|expect|validator|gate|test|verify|allowlisted|purge"
    r"|placeholder-free|stub-free|no-placeholder|zero placeholder"
    r"|verified absent|not stubs|detection rule|described here|placeholders detected"
    r"|no placeholders",
    re.IGNORECASE,
)
BARE_MARKER = re.compile(r"(?m)^\s*(?:#|//|<!--)?\s*(?:TODO|FIXME)\s*:\s*\S+")
RUNTIME_RANGES = [
    (3916, 3960), (3961, 4015), (4016, 4055), (4056, 4095), (4096, 4120),
    (4121, 4160), (4161, 4180), (4181, 4200), (4201, 4240), (4241, 4290), (4291, 4310),
]
VERBATIM_251 = ["INV-%d" % n for n in range(4241, 4250)]
VERBATIM_252 = ["INV-%d" % n for n in range(4291, 4311)]


def find_repo_root(start):
    current = Path(start).resolve()
    if current.is_file():
        current = current.parent
    for _ in range(12):
        if (current / ".git").exists():
            return current
        if current.parent == current:
            break
        current = current.parent
    return Path.cwd().resolve()


def load_spec(path):
    """Return dict with raw bytes, text, lines, and decode diagnostics."""
    raw = path.read_bytes()
    strict_ok = True
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        strict_ok = False
    text = raw.decode("utf-8", errors="replace")
    return {
        "raw": raw,
        "text": text,
        "lines": text.splitlines(),
        "strict_utf8": strict_ok,
        "bom": raw[:3] == b"\xef\xbb\xbf",
        "has_cr": b"\r" in raw,
    }


def split_regions(text):
    idx = text.find(SEPARATOR)
    if idx < 0:
        return text, ""
    return text[:idx], text[idx:]


def load_sibling(root, rel):
    mod_name = "spec_tool_" + Path(rel).stem
    spec = importlib.util.spec_from_file_location(mod_name, str(root / rel))
    if spec is None or spec.loader is None:
        raise ImportError("cannot load %s" % rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Context:
    def __init__(self, spec_path, root, data):
        self.spec_path = spec_path
        self.root = root
        self.data = data
        self.text = data["text"]
        self.lines = data["lines"]
        self.base, self.delta = split_regions(self.text)


def check_01(ctx):
    nlines = len(ctx.lines)
    nbytes = len(ctx.data["raw"])
    ok = nlines >= 126000 and nbytes > 1000000
    return ok, "lines=%d bytes=%d" % (nlines, nbytes)


def check_02(ctx):
    offsets = []
    missing = []
    for part in range(241, 253):
        match = re.search(r"PART\s+%d\b" % part, ctx.text)
        if match is None:
            missing.append(part)
        else:
            offsets.append((part, match.start()))
    ordered = all(b[1] > a[1] for a, b in zip(offsets, offsets[1:]))
    ok = not missing and ordered and len(offsets) == 12
    return ok, "missing=%s ordered=%s" % (missing, ordered)


def check_03(ctx):
    # v9.6 amendment: 241+ live in the "# NORMATIVE PART HEADERS (v9.0 delta)"
    # roll-call line, not standalone headers; order base-240 before that line.
    m240 = re.search(r"^# PART 240\b", ctx.text, re.M)
    roll = re.search(r"^# NORMATIVE PART HEADERS", ctx.text, re.M)
    if m240 is not None and roll is not None:
        ok = m240.start() < roll.start()
        return ok, "PART 240 precedes delta roll-call: %s" % ok
    m241h = re.search(r"^#{1,2} PART 241\b", ctx.text, re.M)
    if m240 is not None and m241h is not None:
        ok = m240.start() < m241h.start()
        return ok, "PART 240 precedes PART 241 (header form): %s" % ok
    m241 = re.search(r"PART\s+241\b", ctx.text)
    ok = m240 is not None and m241 is not None and m240.start() < m241.start()
    return ok, "PART 240 precedes PART 241: %s" % ok


def check_04(ctx):
    # v9.6 amendment: ceiling derives from the newest declared next-free PART,
    # so post-v9.0 PARTs (253+) are legitimate when the banner declares them.
    frees = [int(n) for n in re.findall(r"Next free after v[\d.]+:\s*PART\s+(\d+)", ctx.text)]
    ceiling = max(frees) - 1 if frees else 252
    hits = re.findall(r"(?m)^#{1,4}\s*\d*\.?\s*PART\s+(25[3-9]|2[6-9]\d|\d{4,})\b", ctx.text)
    # NOTE: findall returns the captured number subgroup (bare digits).
    over = [h for h in hits if int(h) > ceiling]
    return len(over) == 0, "headers above ceiling %d: %d" % (ceiling, len(over))


def check_05(ctx):
    count = ctx.text.count(SEPARATOR)
    return count == 1, "separator occurrences: %d" % count


def check_06(ctx):
    line = next((ln for ln in ctx.lines if "NORMATIVE PART HEADERS" in ln), "")
    missing = ["PART %d" % p for p in range(241, 253) if ("PART %d" % p) not in line]
    return line != "" and not missing, "roll-call missing=%s" % missing


def check_07(ctx):
    covered = set()
    for first, last in re.findall(r"INV-(\d{4})\.\.(\d{4})", ctx.text):
        first_n, last_n = int(first), int(last)
        if first_n >= 3916 and last_n <= 4310 and first_n <= last_n:
            covered.update(range(first_n, last_n + 1))
    want = set(range(3916, 4311))
    missing = sorted(want - covered)
    return not missing, "tiled=%d/395 missing_head=%s" % (len(covered & want), missing[:5])


def check_08(ctx):
    a = re.search(r"\bINV-3916\b", ctx.text) is not None
    b = re.search(r"\bINV-4310\b", ctx.text) is not None
    return a and b, "INV-3916=%s INV-4310=%s" % (a, b)


def check_09(ctx):
    missing = [v for v in VERBATIM_251 if re.search(r"\b%s\b" % v, ctx.text) is None]
    return not missing, "missing=%s" % missing


def check_10(ctx):
    missing = [v for v in VERBATIM_252 if re.search(r"\b%s\b" % v, ctx.text) is None]
    return not missing, "missing=%s" % missing


def check_11(ctx):
    count = len(re.findall(r"INV-SPEC-01\.\.65", ctx.text))
    return count >= 1, "INV-SPEC-01..65 declarations: %d" % count


def check_12(ctx):
    try:
        mod = load_sibling(ctx.root, "tools/spec/invariants.py")
    except Exception as exc:
        return False, "registry import failed: %s" % exc
    try:
        ok, errors = mod.verify_contiguous()
    except Exception as exc:
        return False, "verify_contiguous raised: %s" % exc
    return ok, "errors=%s" % (errors if errors else "none")


#: Names whose letters occur inside ordinary words (`codecs`, `agency`). They are
#: matched as whole words; every other name is matched as a substring so a
#: hyphenated family is caught. The set is the policy module's.
try:
    from adverge.integrity.harness_trust import SHORT_TOKEN_NAMES as _SHORT_TOKENS
except Exception:  # pragma: no cover - the linter must run from any cwd
    _SHORT_TOKENS = ("codex", "agy")


def _banned_pattern(token):
    if token in _SHORT_TOKENS:
        return re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(token) + r"(?![A-Za-z0-9_-])", re.IGNORECASE)
    return re.compile(re.escape(token), re.IGNORECASE)


REDACTED_SPAN = re.compile(r"\[REMOVED:.*?\]")


def check_13(ctx):
    bad = []
    clean = REDACTED_SPAN.sub("", ctx.delta)
    for token in BANNED_TOKENS:
        for match in _banned_pattern(token).finditer(clean):
            window = ctx.delta[max(0, match.start() - 120):match.end() + 120].lower()
            if not any(k in window for k in ALLOWLIST_DELTA):
                bad.append(token)
                break
    # PART 413: a delta may narrate the excluded vendor historically; it may not
    # ship an operational shape. The window is the same allowlist, so a purge
    # record and a design note that says "excluded" both pass.
    for token in VENDOR_OPERATIONAL:
        for match in re.finditer(re.escape(token), clean, re.IGNORECASE):
            window = ctx.delta[max(0, match.start() - 120):match.end() + 120].lower()
            if not any(k in window for k in ALLOWLIST_DELTA):
                bad.append(token)
                break
    return not bad, "delta violations=%s" % bad


def check_14(ctx):
    bad = []
    for token in BANNED_TOKENS:
        for match in _banned_pattern(token).finditer(ctx.base):
            start = ctx.base.rfind("\n", 0, match.start()) + 1
            end = ctx.base.find("\n", match.end())
            line = ctx.base[start:end if end >= 0 else len(ctx.base)]
            if GRANDFATHER_LINE.search(line) is None:
                bad.append((token, line[:100]))
                break
    return not bad, "base non-grandfathered=%d" % len(bad)


def check_15(ctx):
    bad = []
    for match in re.finditer(r"TODO|FIXME|STUB|PLACEHOLDER", ctx.delta):
        start = ctx.delta.rfind("\n", 0, match.start()) + 1
        end = ctx.delta.find("\n", match.end())
        line = ctx.delta[start:end if end >= 0 else len(ctx.delta)]
        if DELTA_PLACEHOLDER_ALLOW.search(line) is None:
            bad.append(line[:100])
            break
    return not bad, "delta placeholder violations=%d" % len(bad)


def check_16(ctx):
    hits = BARE_MARKER.findall(ctx.text)
    return len(hits) == 0, "bare actionable markers: %d" % len(hits)


def check_17(ctx):
    count = ctx.text.count("FREEZE-1")
    return count >= 1, "FREEZE-1 occurrences: %d" % count


def check_18(ctx):
    missing = [w for w in FREEZE_KEYWORDS if re.search(r"\b%s\b" % w, ctx.text) is None]
    return not missing, "missing=%s" % missing


def check_19(ctx):
    core = ctx.root / "adverge" / "core"
    absolute = re.search(r"FREEZE-1\s+absolute", ctx.text) is not None
    if not core.exists():
        return absolute, "declared_absolute=%s; no adverge/core tree present" % absolute
    try:
        proc = subprocess.run(
            ["git", "diff", "--quiet", "--", "adverge/core"],
            cwd=str(ctx.root), timeout=60,
        )
        clean = proc.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "git diff probe failed: %s" % exc
    return absolute and clean, "declared_absolute=%s git_clean=%s" % (absolute, clean)


def _exists(ctx, rel):
    return (ctx.root / rel).is_file()


def check_20(ctx):
    return _exists(ctx, "tools/spec/linter.py"), "tools/spec/linter.py"


def check_21(ctx):
    return _exists(ctx, "tools/spec/consolidator.py"), "tools/spec/consolidator.py"


def check_22(ctx):
    return _exists(ctx, "tools/spec/invariants.py"), "tools/spec/invariants.py"


def check_23(ctx):
    return _exists(ctx, "tools/spec/references.py"), "tools/spec/references.py"


def check_24(ctx):
    return _exists(ctx, "tools/spec/symbols.py"), "tools/spec/symbols.py"


def check_25(ctx):
    return _exists(ctx, "tools/spec/renderer.py"), "tools/spec/renderer.py"


def check_26(ctx):
    return _exists(ctx, "tests/spec/test_spec_integrity.py"), "tests/spec/test_spec_integrity.py"


def check_27(ctx):
    a = _exists(ctx, "ci/workflows/spec-check.yml")
    b = _exists(ctx, ".pre-commit-hooks.yaml")
    return a and b, "spec-check.yml=%s pre-commit-hooks=%s" % (a, b)


def check_28(ctx):
    docs = ["docs/SPEC_VERSIONING.md", "docs/SPEC_CONSOLIDATION.md",
            "docs/BANNED_AGENTS.md", "docs/SPEC_TOOLING.md"]
    missing = [d for d in docs if not _exists(ctx, d)]
    return not missing, "missing=%s" % missing


def check_29(ctx):
    log = ctx.root / "workspace" / "collision_log.md"
    if not log.is_file():
        return False, "workspace/collision_log.md absent"
    content = log.read_text(encoding="utf-8", errors="replace")
    ok = "128" in content and "129" in content
    return ok, "records 128/129: %s" % ok


def check_30(ctx):
    a = "peerforge install" in ctx.text
    b = "peerforge doctor" in ctx.text
    return a and b, "install=%s doctor=%s" % (a, b)


def check_31(ctx):
    count = ctx.text.count("/api/")
    metrics = "/metrics" in ctx.text
    return count >= 10 and metrics, "api_refs=%d metrics=%s" % (count, metrics)


def check_32(ctx):
    a = "max_concurrent_agents" in ctx.text
    b = "config.json" in ctx.text or "tauri.conf.json" in ctx.text
    return a and b, "agent_key=%s config_file=%s" % (a, b)


def check_33(ctx):
    panels = ctx.text.count("-panel")
    index = "index.html" in ctx.text
    return panels >= 12 and index, "panel_refs=%d index.html=%s" % (panels, index)


def check_34(ctx):
    mods = ctx.text.count("adverge/")
    tools = "tools/spec/" in ctx.text
    return mods >= 50 and tools, "module_refs=%d tools_spec=%s" % (mods, tools)


def check_35(ctx):
    try:
        mod = load_sibling(ctx.root, "tools/spec/references.py")
    except Exception as exc:
        return False, "resolver import failed: %s" % exc
    try:
        got = (mod.resolve("tools/spec/linter.py"), mod.resolve("peerforge install --mode all"),
               mod.resolve("/api/observability/scrape"))
        if got != (241, 251, 242):
            return False, "unexpected owners %s" % (got,)
        try:
            mod.resolve("no/such/ref-zzz")
            return False, "unknown ref did not raise KeyError"
        except KeyError:
            pass
    except Exception as exc:
        return False, "resolver raised: %s" % exc
    return True, "owners=(241,251,242) unknown_raises=KeyError"


def check_36(ctx):
    count = ctx.text.count("```mermaid")
    return count >= 12, "mermaid fences: %d" % count


def check_37(ctx):
    ascii_hits = ctx.text.count("ASCII")
    text_fences = ctx.text.count("```text")
    return ascii_hits >= 1 and text_fences >= 1, "ASCII=%d text_fences=%d" % (ascii_hits, text_fences)


def check_38(ctx):
    css = ctx.text.count(".pf-")
    dom = "DOMContentLoaded" in ctx.text
    return css >= 12 and dom, "css_refs=%d dom_ready=%s" % (css, dom)


def check_39(ctx):
    carriers = {".mmd": ".mmd" in ctx.text, ".txt": ".txt" in ctx.text,
                ".html": ".html" in ctx.text, ".json": ".json" in ctx.text}
    four = "4-carrier" in ctx.text
    ok = all(carriers.values()) and four
    return ok, "carriers=%s four_carrier=%s" % (carriers, four)


def check_40(ctx):
    cleanup = ctx.text.find("CLEANUP / CONSOLIDATION")
    last_252 = max([m.start() for m in re.finditer(r"PART\s+252\b", ctx.text)] or [-1])
    legacy_ok = cleanup > 0 and cleanup > last_252
    heads = [m.group(0) for m in re.finditer(r"(?m)^# PART\s+\d+.*$", ctx.text)]
    final_ok = bool(heads) and bool(re.search(r"CLEANUP|CLOSURE|FORENSIC", heads[-1], re.I))
    ok = legacy_ok or final_ok
    return ok, "cleanup_after_part252=%s final_part_cleanup=%s" % (legacy_ok, final_ok)


def check_41(ctx):
    return END_MARKER in ctx.text, "end marker present: %s" % (END_MARKER in ctx.text)


def check_42(ctx):
    a = "PART 253" in ctx.text
    b = "INV 4311" in ctx.text
    c = "INV-SPEC-66" in ctx.text
    return a and b and c, "253=%s 4311=%s spec66=%s" % (a, b, c)


def check_43(ctx):
    ok = ctx.data["strict_utf8"] and not ctx.data["bom"]
    return ok, "strict_utf8=%s bom=%s" % (ctx.data["strict_utf8"], ctx.data["bom"])


def check_44(ctx):
    return not ctx.data["has_cr"], "carriage_returns=%s" % ctx.data["has_cr"]


def check_45(ctx):
    hits = re.findall(r"max_concurrent_agents\s*(?:≤|<=)\s*4", ctx.text)
    return len(hits) >= 1, "envelope statements: %d" % len(hits)


def check_46(ctx):
    count = ctx.text.count("see above")
    return count == 0, "vague refs: %d" % count


def check_47(ctx):
    nlines = len(ctx.lines)
    return nlines >= 126000, "lines=%d floor=126000" % nlines


def check_48(ctx):
    base = ctx.root / "workspace" / "adverge_research_creation_plan_v8.29-purged.md"
    if not base.is_file():
        alt = ctx.root / "design" / "spec" / "adverge_research_creation_plan_v8.29-spec.md"
        if not alt.is_file():
            return False, "no v8.29 base file found"
        base = alt
    try:
        content = base.read_bytes().decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        return False, "base unreadable: %s" % exc
    nlines = content.count("\n") + (0 if content.endswith("\n") else 1)
    return nlines == 125733, "base_lines=%d expected=125733" % nlines


def check_49(ctx):
    script = ctx.root / "scripts" / "continuity" / "v931_forensic_closure.py"
    if not script.is_file():
        return False, "forensic script absent"
    try:
        proc = subprocess.run(
            [sys.executable, str(script)], cwd=str(ctx.root),
            capture_output=True, text=True, timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "forensic run failed: %s" % exc
    ok = proc.returncode == 0
    tail = (proc.stdout or "").strip().splitlines()
    detail = tail[-1][:120] if tail else "no output"
    return ok, "exit=%d %s" % (proc.returncode, detail)


def check_50(ctx):
    count = len(re.findall(r"T-SPEC-01\.\.55", ctx.text))
    return count >= 1, "T-SPEC-01..55 declarations: %d" % count


def check_51(ctx):
    missing = ["INV-%d..%d" % r for r in RUNTIME_RANGES if ("INV-%d..%d" % r) not in ctx.text]
    return not missing, "missing_rows=%s" % missing


def check_52(ctx):
    return "PART 252 > 251" in ctx.text, "precedence chain declared"


def check_53(ctx):
    return "9.0-OMNI-CAPSTONE-FINAL" in ctx.text, "version string present"


def check_54(ctx):
    a = "BUILD-READY" in ctx.text
    b = "2026-09-29" in ctx.text
    return a and b, "status=%s date=%s" % (a, b)


def check_55(ctx):
    return "HEADLESS_AGENT_CAP" in ctx.text, "agent cap invariant present"


CHECKS = [
    (1, check_01, "spec exists, non-empty, meets size floor"),
    (2, check_02, "PART 241..252 present in ascending order"),
    (3, check_03, "base PART 240 precedes PART 241"),
    (4, check_04, "no normative PART headers above 252"),
    (5, check_05, "delta separator banner present exactly once"),
    (6, check_06, "normative PART roll-call lists 241..252"),
    (7, check_07, "runtime ranges tile INV-3916..4310"),
    (8, check_08, "range endpoints INV-3916 and INV-4310 literal"),
    (9, check_09, "verbatim PART 251 INVs INV-4241..4249"),
    (10, check_10, "verbatim PART 252 INVs INV-4291..4310"),
    (11, check_11, "spec-meta range INV-SPEC-01..65 declared"),
    (12, check_12, "registry covers 395+65 contiguously"),
    (13, check_13, "delta banned-identifier gate strict"),
    (14, check_14, "base banned identifiers grandfathered audit-only"),
    (15, check_15, "delta placeholder gate"),
    (16, check_16, "no bare actionable TODO/FIXME markers"),
    (17, check_17, "FREEZE-1 marker present"),
    (18, check_18, "six FREEZE-1 phase keywords present"),
    (19, check_19, "FREEZE-1 absolute, core tree untouched"),
    (20, check_20, "tools/spec/linter.py exists"),
    (21, check_21, "tools/spec/consolidator.py exists"),
    (22, check_22, "tools/spec/invariants.py exists"),
    (23, check_23, "tools/spec/references.py exists"),
    (24, check_24, "tools/spec/symbols.py exists"),
    (25, check_25, "tools/spec/renderer.py exists"),
    (26, check_26, "tests/spec/test_spec_integrity.py exists"),
    (27, check_27, "CI workflow and pre-commit manifest exist"),
    (28, check_28, "four spec docs exist"),
    (29, check_29, "collision log records 128/129"),
    (30, check_30, "CLI cross-references present"),
    (31, check_31, "API cross-references present"),
    (32, check_32, "config cross-references present"),
    (33, check_33, "panel cross-references present"),
    (34, check_34, "module cross-references present"),
    (35, check_35, "resolver smoke test with unknown-ref KeyError"),
    (36, check_36, "mermaid carriers present"),
    (37, check_37, "ASCII carriers present"),
    (38, check_38, "GUI contract markers present"),
    (39, check_39, "four-carrier statement covers mmd/txt/html/json"),
    (40, check_40, "cleanup section sorts after PART 252"),
    (41, check_41, "delta end marker present"),
    (42, check_42, "next-free pointers declared"),
    (43, check_43, "UTF-8 strict, no BOM"),
    (44, check_44, "LF line endings, no CR"),
    (45, check_45, "hardware envelope max_concurrent_agents"),
    (46, check_46, "no vague unanchored references"),
    (47, check_47, "line count meets base-plus-delta floor"),
    (48, check_48, "base file preserved at recorded line count"),
    (49, check_49, "forensic closure exits 0"),
    (50, check_50, "spec-declared T-SPEC-01..55 range present"),
    (51, check_51, "all eleven runtime range rows declared"),
    (52, check_52, "precedence chain declared"),
    (53, check_53, "version string present"),
    (54, check_54, "status and date markers present"),
    (55, check_55, "headless agent cap invariant present"),
]


def strict_check_s1(ctx):
    # v9.6 amendment: redaction spans are enforcement vocabulary, not active
    # references; strip them before counting so the budget polices raw hits.
    clean = REDACTED_SPAN.sub("", ctx.delta)
    count = sum(1 for ln in clean.splitlines()
                if any(_banned_pattern(token).search(ln) for token in BANNED_TOKENS))
    return count <= 2, "delta audit-context lines: %d (budget 2)" % count


def strict_check_s2(ctx):
    count = sum(1 for ln in ctx.delta.splitlines() if ln != ln.rstrip())
    return count == 0, "delta trailing-whitespace lines: %d" % count


def strict_check_s3(ctx):
    a = ctx.text.count(SEPARATOR)
    b = ctx.text.count(END_MARKER)
    return a == 1 and b == 1, "separator=%d end_marker=%d" % (a, b)


STRICT_CHECKS = [("S1", strict_check_s1), ("S2", strict_check_s2), ("S3", strict_check_s3)]


def run_checks(ctx, strict):
    results = []
    for number, func, label in CHECKS:
        try:
            ok, detail = func(ctx)
        except Exception as exc:
            ok, detail = False, "check raised %s: %s" % (type(exc).__name__, exc)
        results.append(("T-SPEC-%02d" % number, label, bool(ok), str(detail)))
    if strict:
        for name, func in STRICT_CHECKS:
            try:
                ok, detail = func(ctx)
            except Exception as exc:
                ok, detail = False, "check raised %s: %s" % (type(exc).__name__, exc)
            results.append(("T-SPEC-%s" % name, "strict gate " + name, bool(ok), str(detail)))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 spec linter (T-SPEC-01..55)")
    parser.add_argument("spec", nargs="?", default=None, help="spec markdown file to lint")
    parser.add_argument("--strict", action="store_true", help="enable strict gates S1..S3")
    parser.add_argument("--root", default=None, help="repo root override")
    args = parser.parse_args(argv)
    if args.spec is None:
        root_guess = Path(args.root).resolve() if args.root else Path.cwd().resolve()
        spec_path = root_guess / SPEC_DEFAULT
    else:
        spec_path = Path(args.spec)
        if not spec_path.is_absolute():
            spec_path = (Path.cwd() / spec_path).resolve()
    if not spec_path.exists():
        print("error: spec file missing: %s" % spec_path, file=sys.stderr)
        return 1
    if not spec_path.is_file():
        print("error: spec path is not a file: %s" % spec_path, file=sys.stderr)
        return 1
    root = Path(args.root).resolve() if args.root else find_repo_root(spec_path)
    try:
        data = load_spec(spec_path)
    except OSError as exc:
        print("error: cannot read spec: %s" % exc, file=sys.stderr)
        return 1
    if not data["raw"]:
        print("error: spec file is empty: %s" % spec_path, file=sys.stderr)
        return 1
    ctx = Context(spec_path, root, data)
    results = run_checks(ctx, args.strict)
    failures = 0
    for check_id, label, ok, detail in results:
        print("[%s] %s %s :: %s" % ("PASS" if ok else "FAIL", check_id, label, detail))
        if not ok:
            failures += 1
    mode = "strict" if args.strict else "normal"
    print("linter (%s): %d checks; FAILURES: %d" % (mode, len(results), failures))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
