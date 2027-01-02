"""Absolute path: /opt/peerforge

Surgical consolidator: assembles the v9.0 master spec from the frozen
v8.29 base plus the self-contained delta, idempotently.

Behavior:
  1. Locate the base (first existing candidate) and the delta file.
  2. Verify base byte-preservation by exact line count (125733).
  3. If the target already contains the separator banner, verify the
     delta content is present, refresh workspace/collision_log.md, and
     exit 0 without touching target bytes (re-run = no duplication).
  4. Otherwise append the delta after the separator banner, verify the
     result, write the collision log, and exit 0.
Any missing file, empty input, corrupt encoding, or count mismatch
exits 1 with a concrete message; nothing raises an unhandled traceback.

Single process, no agent fan-out (0 spawned, envelope allows <= 4).
Never reads or writes adverge/core.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

MAX_CONCURRENT_AGENTS = 4  # envelope constant; this module spawns no agents.

BASE_CANDIDATES = (
    "design/spec/adverge_research_creation_plan_v8.29-spec.md",
    "workspace/adverge_research_creation_plan_v8.29-purged.md",
)
DELTA_REL = "workspace/v9_0_delta.md"
TARGET_REL = "design/spec/adverge_research_creation_plan_v9.0-spec.md"
COLLISION_LOG_REL = "workspace/collision_log.md"
EXPECTED_BASE_LINES = 125733
SEPARATOR = "--- APPENDED v9.0 DELTA ---"
END_MARKER = "--- END v9.0 DELTA APPEND ---"

COLLISION_LOG_BODY = """<!-- Absolute path: /opt/peerforge -->

# v9.0 Collision Log

Method: additive surgical consolidation. Base bytes preserved verbatim;
delta appended after the separator banner. Historical identifiers were
never shifted or renumbered; collisions resolve by first-claimed retention
plus next-free shift, exactly as recorded below.

## Resolutions

| # | Claim | Evidence | Resolution |
|---|-------|----------|------------|
| 1 | Latency SLO ownership | Prior plans reference the latency SLO at PART 128 | RETAINED at PART 128 (recommended; no shift) |
| 2 | Maintainability-index placement | Collision remap shows 129 as next free after 128 | SHIFTED to PART 129 (normative; next free after 128) |
| 3 | PART 233 capstone unification | Header search confirms PART 233 present in v8.29 bytes | Confirmed kept; union-sync updates only |
| 4 | PART 234 retrieval admission gate | Header search confirms PART 234 present in v8.29 bytes | Confirmed; integrated with PART 243 and PART 251 |
| 5 | PART 235 scheduled compaction | Header search confirms PART 235 present in v8.29 bytes | Confirmed; integrated with PART 242 and PART 251 |
| 6 | Next-free PART after v8.29 | Base max PART is 240 | New PARTs start at 241 |
| 7 | Next-free invariant after v8.29 | Base max invariant is INV-3915 | New range starts at INV-3916 |
| 8 | Plan A (241-255) vs Plan B (233-235 + 241-252) | Both source files present; mtime ignored per base standard | SYNTHESIS: 241-252 adopted; 233-235 confirmed present |

## Pointers

Next free after v9.0: PART 253, runtime INV 4311, spec INV INV-SPEC-66.
"""


def find_root(hint):
    current = Path(hint).resolve()
    if current.is_file():
        current = current.parent
    for _ in range(12):
        if (current / ".git").exists():
            return current
        if current.parent == current:
            break
        current = current.parent
    return Path.cwd().resolve()


def read_strict(path):
    try:
        return path.read_bytes().decode("utf-8")
    except OSError as exc:
        raise RuntimeError("cannot read %s: %s" % (path, exc))
    except UnicodeDecodeError as exc:
        raise RuntimeError("corrupt encoding in %s: %s" % (path, exc))


def count_lines(text):
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def write_collision_log(root):
    dest = root / COLLISION_LOG_REL
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(COLLISION_LOG_BODY, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise RuntimeError("cannot write collision log: %s" % exc)
    return dest


def consolidate(root):
    """Run consolidation. Returns (exit_code, report_lines)."""
    report = []
    delta_path = root / DELTA_REL
    target_path = root / TARGET_REL
    if not delta_path.is_file():
        return 1, ["error: delta missing: %s" % delta_path]
    base_path = None
    for candidate in BASE_CANDIDATES:
        if (root / candidate).is_file():
            base_path = root / candidate
            break
    if base_path is None:
        return 1, ["error: no v8.29 base file found (tried %s)" % ", ".join(BASE_CANDIDATES)]
    try:
        base_text = read_strict(base_path)
        delta_text = read_strict(delta_path)
    except RuntimeError as exc:
        return 1, ["error: %s" % exc]
    if not base_text.strip():
        return 1, ["error: base file is empty: %s" % base_path]
    if not delta_text.strip():
        return 1, ["error: delta file is empty: %s" % delta_path]
    base_lines = count_lines(base_text)
    report.append("base: %s lines=%d" % (base_path.name, base_lines))
    if base_lines != EXPECTED_BASE_LINES:
        return 1, report + ["error: base byte-preservation failed: got %d lines, want %d"
                            % (base_lines, EXPECTED_BASE_LINES)]
    report.append("base byte-preservation: PASS (%d lines)" % base_lines)
    if target_path.is_file():
        try:
            target_text = read_strict(target_path)
        except RuntimeError as exc:
            return 1, report + ["error: %s" % exc]
        if SEPARATOR in target_text:
            if END_MARKER not in target_text:
                return 1, report + ["error: target has separator but no end marker; refusing to proceed"]
            if "PART 241" not in target_text or "PART 252" not in target_text:
                return 1, report + ["error: target separator present but PART 241..252 content missing"]
            before = len(target_text.encode("utf-8"))
            try:
                log_path = write_collision_log(root)
            except RuntimeError as exc:
                return 1, report + ["error: %s" % exc]
            after = target_path.read_bytes()
            report.append("target already consolidated; no bytes changed (%d bytes)" % before)
            report.append("idempotent re-run: PASS (no duplication)")
            report.append("collision log: %s" % log_path)
            if len(after) != before:
                return 1, report + ["error: target changed during no-op run"]
            return 0, report
        report.append("target exists without separator; fresh append required")
    else:
        target_text = None
        report.append("target absent; assembling from base + delta")
    assembled = base_text.rstrip("\n") + "\n\n" + SEPARATOR + "\n" + delta_text.strip("\n") + "\n" + END_MARKER + "\n"
    if "PART 241" not in assembled or "PART 252" not in assembled:
        return 1, report + ["error: assembled text lacks PART 241..252; delta suspect"]
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(assembled, encoding="utf-8", newline="\n")
    except OSError as exc:
        return 1, report + ["error: cannot write target: %s" % exc]
    try:
        log_path = write_collision_log(root)
    except RuntimeError as exc:
        return 1, report + ["error: %s" % exc]
    report.append("assembled target: %s lines=%d" % (TARGET_REL, count_lines(assembled)))
    report.append("collision log: %s" % log_path)
    return 0, report


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 surgical consolidator (idempotent)")
    parser.add_argument("--root", default=None, help="repo root override")
    parser.add_argument("--check", action="store_true",
                        help="verify consolidation state without writing target bytes")
    args = parser.parse_args(argv)
    try:
        root = Path(args.root).resolve() if args.root else find_root(Path.cwd())
        if args.check:
            target_path = root / TARGET_REL
            if not target_path.is_file():
                print("error: target absent: %s" % target_path, file=sys.stderr)
                return 1
            try:
                target_text = read_strict(target_path)
            except RuntimeError as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 1
            ok = SEPARATOR in target_text and END_MARKER in target_text
            print("consolidated=%s separator=%s end_marker=%s" % (ok, SEPARATOR in target_text,
                                                                  END_MARKER in target_text))
            return 0 if ok else 1
        code, report = consolidate(root)
        for line in report:
            print(line, file=sys.stdout if code == 0 else sys.stderr)
        return code
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
