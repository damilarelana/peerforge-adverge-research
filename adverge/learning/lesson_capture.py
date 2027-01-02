#!/usr/bin/env python3
# adverge/learning/lesson_capture.py — v9.7 PART 289 (INV-5041..5052)
"""
Lesson Capture & Injection. Self-contained.
FREEZE-1: read-only wrapper on GENERATE prompt construction.
Deterministic: set-difference + verification score. No LLM.
"""
import json, hashlib, re, time
from pathlib import Path

from adverge.paths import state_location
from typing import Dict, List, Optional

from adverge.integrity import harness_trust

LEDGER = Path("adverge/ledger/lessons.jsonl")
#: SHR-05: a lesson carries the search that would find the same mistake again.
SEARCHES = Path("adverge/ledger/lesson_searches.jsonl")
#: INV-SHR-10: a rejected lesson is a decision, and a decision is recorded.
REJECTIONS = Path("adverge/ledger/lesson_rejections.jsonl")

#: The minimum length a distinctive line needs before it can be a recurrence
#: pattern. Below this a "match" is noise: two characters appear everywhere.
MIN_PATTERN_CHARS = 12

#: PART 413: the excluded identifiers this sink refuses to absorb. A lesson is
#: replayed into later prompts, so a lesson that names an excluded vendor would
#: re-introduce it through the learning path — the one path a purge audit that
#: only reads code would miss. The set is the policy module's, not a copy.
BANNED = harness_trust.PROHIBITED_NAMES

#: Code-shaped lines can be grepped for. Prose cannot: a distinctive *sentence*
#: from a draft will not appear in the tree, so replaying it would match nothing
#: and pass a gate that measured nothing.
_CODE_MARKERS = re.compile(r"[(){}\[\]=:]|\bdef\b|\bclass\b|::|->|_[a-z]")
BANNED = ("[REMOVED:[REMOVED:deepseek-pro-claude]]", "[REMOVED:[REMOVED:codex]]", "[REMOVED:[REMOVED:agy]]")

def _sha16(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]

def _has_banned(s: str) -> bool:
    return bool(harness_trust.scan_prose(s))

def _confidence(verification: Dict) -> float:
    """INV-5043: deterministic from verification scores, 0.0–1.0."""
    if not verification:
        return 0.5
    passes = sum([
        verification.get("pytest", 1) == 0,
        verification.get("coverage_line", 0) >= 0.8,
        verification.get("coverage_branch", 0) >= 0.7,
        verification.get("canary_all_failed", False),
        verification.get("mypy_exit", 1) == 0,
        verification.get("ruff_exit", 1) == 0,
    ])
    return round(passes / 6.0, 3)

def recurrence_spec(evidence: List[str]) -> Optional[Dict]:
    """The deterministic grep that would find this mistake again (SHR-05).

    Two outcomes, and the second is the honest one. A code-shaped line becomes a
    real pattern over the product tree. A prose line becomes `scope: none` with a
    reason, because a sentence from an agent draft is not in the tree and a replay
    that matches nothing has measured nothing — it must be counted as `skipped`,
    never as a pass.

    Returns None when the evidence cannot support either: no line long enough to
    be a signal. The caller rejects such a lesson (INV-SHR-10).
    """
    lines = [str(line).strip() for line in evidence or [] if str(line).strip()]
    usable = [line for line in lines if len(line) >= MIN_PATTERN_CHARS]
    if not usable:
        return None
    code = [line for line in usable if _CODE_MARKERS.search(line)]
    if not code:
        return {"scope": "none", "reason": "lesson_is_prose",
                "pattern": "", "exclude": [], "evidence": usable[:3]}
    pattern = "|".join(re.escape(line) for line in code[:3])
    return {"scope": "tree", "reason": "", "pattern": pattern,
            # E1: the ledger's own rows name the evidence, so a replay would match
            # the lesson itself. Excluded by path, not by content.
            "exclude": [str(state_location(SEARCHES).parent) + "/", "docs/plans/"],
            "evidence": code[:3]}


def _node_exists(node: str, root: Optional[Path] = None) -> bool:
    """INV-SHR-11: a stored node id must name a test that exists."""
    if not node or "::" not in node:
        return False
    path = Path(root or Path(".")) / node.split("::", 1)[0]
    if not path.is_file():
        return False
    name = node.rsplit("::", 1)[-1].split("[", 1)[0]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return re.search(r"^\s*def %s\(" % re.escape(name), text, re.MULTILINE) is not None


def capture_lesson(
    task_id: str,
    category: str,
    winner_agent: str,
    winner_draft: str,
    loser_drafts: List[str],
    verification: Dict,
    *,
    test_node: Optional[str] = None,
    refusal: str = "",
    ledger: Optional[Path] = None,
    rejections: Optional[Path] = None,
) -> Optional[Dict]:
    """
    INV-5041: lesson requires evidence (distinctive lines).
    INV-5042: lesson text bounded to 500 chars.
    INV-5053: refuses lessons containing banned agent identifiers.
    """
    if not winner_draft or not loser_drafts:
        return None
    winner_lines = {l.strip() for l in winner_draft.splitlines() if l.strip()}
    loser_union: set = set()
    for d in loser_drafts:
        loser_union.update(l.strip() for l in d.splitlines() if l.strip())
    distinctive = sorted(winner_lines - loser_union)[:3]
    if not distinctive:
        return None
    lesson_text = "; ".join(l[:100] for l in distinctive)[:500]
    if _has_banned(lesson_text):
        return None
    spec = recurrence_spec(distinctive)
    if spec is None:
        _reject(task_id, category, "no_recurrence_spec",
                "no distinctive line is long enough to be a recurrence signal",
                rejections)
        return None
    # E5: a lesson learned from a run that later refused is keyed with the refusal,
    # so the same text from a clean run is a different lesson.
    lesson = {
        "lesson_id": _sha16(f"{task_id}|{category}|{lesson_text}|{refusal}"),
        "task_id": task_id,
        "category": category,
        "winner_agent": winner_agent,
        "lesson": lesson_text,
        "evidence": distinctive,
        "confidence": _confidence(verification),
        "search": spec,
        "test": test_node or None,
        "refusal": refusal or "",
        "count": 1,
        "state": "active",
        "timestamp": time.time(),
    }
    ledger_path = Path(ledger or state_location(LEDGER))
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    # E3: the same lesson twice is a no-op keyed by `lesson_id`, and the existing
    # row's count increments — a duplicate is evidence the mistake recurs, which is
    # the one thing the ledger exists to show.
    existing = _read(ledger_path)
    for row in existing:
        if row.get("lesson_id") == lesson["lesson_id"]:
            _bump_count(ledger_path, existing, lesson["lesson_id"])
            return lesson
    with ledger_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(lesson, sort_keys=True) + "\n")
    return lesson

def _read(path: Path) -> List[Dict]:
    if not path.is_file():
        return []
    rows: List[Dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _bump_count(path: Path, rows: List[Dict], lesson_id: str) -> None:
    """E3: rewrite the ledger with one row's count incremented.

    This is the one place the ledger is rewritten rather than appended, and it is
    the count only: the lesson text, its evidence and its search are untouched, so
    replaying an older row cannot silently become a claim about a newer one.
    """
    out: List[Dict] = []
    for row in rows:
        if row.get("lesson_id") == lesson_id:
            row = dict(row, count=int(row.get("count") or 1) + 1,
                       last_seen=time.time())
        out.append(row)
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in out) + "\n",
                    encoding="utf-8")


def _reject(task_id: str, category: str, code: str, detail: str,
            path: Optional[Path] = None) -> Dict:
    """INV-SHR-10: never stored silently — the rejection is a row with a reason."""
    row = {"task_id": task_id, "category": category, "code": code,
           "detail": detail, "at": time.time()}
    target = Path(path or state_location(REJECTIONS))
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def emit_search(lesson: Dict, searches: Optional[Path] = None) -> Optional[Dict]:
    """Write a lesson's recurrence spec to `lesson_searches.jsonl` (SHR-05)."""
    spec = (lesson or {}).get("search")
    if not isinstance(spec, dict) or not spec:
        return None
    if not spec.get("pattern") and spec.get("scope") != "none":
        return None
    row = {"lesson_id": str(lesson.get("lesson_id") or ""),
           "task_id": str(lesson.get("task_id") or ""),
           "category": str(lesson.get("category") or ""),
           "scope": str(spec.get("scope") or "tree"),
           "pattern": str(spec.get("pattern") or ""),
           "exclude": list(spec.get("exclude") or []),
           "reason": str(spec.get("reason") or ""),
           "test": lesson.get("test"),
           "emitted_at": time.time()}
    target = Path(searches or state_location(SEARCHES))
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = _read(target)
    if any(old.get("lesson_id") == row["lesson_id"] for old in existing):
        return row
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def retire(lesson_id: str, reason: str, ledger: Optional[Path] = None) -> Optional[Dict]:
    """E4: retirement is a ledger row with a reason, never a deletion."""
    if not str(reason or "").strip():
        return None
    path = Path(ledger or state_location(LEDGER))
    rows = _read(path)
    for row in rows:
        if row.get("lesson_id") == lesson_id:
            break
    else:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    retirement = {"lesson_id": lesson_id, "state": "retired",
                  "reason": str(reason), "retired_at": time.time()}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(retirement, sort_keys=True) + "\n")
    return retirement


def get_relevant_lessons(category: str, max_lessons: int = 3,
                         min_confidence: float = 0.7) -> List[Dict]:
    """INV-5044: min-confidence filter. INV-5045: bounded count.
    INV-5048: category-scoped. INV-5049: deterministic sort."""
    if not state_location(LEDGER).exists():
        return []
    out: List[Dict] = []
    with state_location(LEDGER).open() as f:
        for line in f:
            try: rec = json.loads(line)
            except json.JSONDecodeError: continue
            if rec.get("category") != category: continue
            if rec.get("confidence", 0) < min_confidence: continue
            out.append(rec)
    out.sort(key=lambda r: (-r.get("confidence", 0), r.get("lesson_id", "")))
    return out[:max_lessons]

def format_lessons_for_prompt(lessons: List[Dict]) -> str:
    """INV-5046: bounded block. INV-5047: advisory framing."""
    if not lessons:
        return ""
    lines = ["# Lessons from Prior Runs (Advisory — spec wins on conflict)\n"]
    for i, l in enumerate(lessons, 1):
        lines.append(f"{i}. [{l.get('category','')}] {l.get('lesson','')} "
                     f"(confidence: {l.get('confidence',0):.0%})")
    lines.append("\nIf any lesson conflicts with the spec, follow the spec.")
    return "\n".join(lines)
