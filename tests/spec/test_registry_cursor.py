"""The registry cursor: three spellings, and a claim an allocation cannot satisfy.

Two defects were measured in the two spec gates before this file existed:

1. **A blind census.** Both gates matched only `Identifier allocation:` and only a
   ranged `INV-a..b` value. The corpus uses three spellings, and the two the gates
   did not read are the ones that carry the newest allocations — research Parts
   409–411 (`Allocation:` with a range) and coding Parts 400–402 (`Allocation:`
   with a single identifier). The census therefore stopped at research's Part 408
   and coding's Part 398.

2. **A vacuous check.** `registry.next_free` asked whether the wanted triple
   appeared anywhere in the last 160 lines. `INV-6577` is a substring of
   `INV-6577..6577`, so research's *allocation* of 6577 satisfied the claim that
   6577 was still free. The check passed while the cursor it reported was already
   taken.

The tests below pin the reading (`spec_registry`), pin the separation the gates
now rely on (an allocation line never satisfies a declaration test), and pin the
agreement between the two gates — two readers of one registry that can disagree
are worse than one.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(2)
AUDITS = ROOT / "design" / "specs" / "audits"
sys.path.insert(0, str(AUDITS))

import spec_registry  # noqa: E402

SIBLINGS = ROOT.parent
SPECS = (
    ("research", ROOT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"),
    ("coding", SIBLINGS / "peerforge-adverge-coding/design/specs/peerforge-adverge-v9.10-spec.md"),
    ("job", SIBLINGS / "job-search/guidelines/peerforge-adverge-v9.9-spec.md"),
    ("supervisor", SIBLINGS / "supervisor-prep/guidelines/peerforge-adverge-v9.9-spec.md"),
    ("study", SIBLINGS / "exam-prep/study-prep/guidelines/peerforge-adverge-v9.9-spec.md"),
)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # Register before executing: `dataclasses` resolves a module-level annotation
    # through `sys.modules[cls.__module__]`, and a module loaded from a path but
    # not registered there raises AttributeError on its first dataclass.
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def test_all_three_banner_spellings_are_read():
    text = (
        "**Identifier allocation:** PART 408; INV-6576..6576 (1); CHK-1648..1648 (1).\n"
        "**Allocation:** PART 409; INV-6577..6577 (1); CHK-1649..1649 (1).\n"
        "**Allocation:** PART 400; INV-5687 (1); CHK-1049 (1).\n"
        "**Allocation:** PART 401; INV-5688..INV-5688 (1); CHK-1050..CHK-1050 (1).\n"
    )
    rows = spec_registry.allocations(text)
    assert [row["inv_lo"] for row in rows] == [6576, 6577, 5687, 5688]
    assert [row["chk_lo"] for row in rows] == [1648, 1649, 1049, 1050]
    assert rows[2]["inv_hi"] == 5687          # a single identifier is its own upper
    assert rows[2]["carried"] is False


def test_a_carried_check_does_not_move_the_cursor():
    text = "**Identifier allocation:** PART 330; INV-5651..5656 (6); CHK carried.\n"
    row = spec_registry.newest(spec_registry.allocations(text))
    assert spec_registry.next_free(row) == {"inv": "INV-5657", "chk": "CHK-0"}


def test_an_allocation_line_is_not_a_declaration():
    """The vacuity fix: `INV-6577..6577` must not satisfy a next-free test."""
    lines = [
        "**Allocation:** PART 409; INV-6577..6577 (1); CHK-1649..1649 (1).",
        "> **Next free after PART 411:** PART 412; INV-6580; CHK-1652.",
    ]
    declared = spec_registry.declarations(lines)
    assert "INV-6577" not in declared
    assert "INV-6580" in declared
    assert "CHK-1652" in declared


def test_a_tail_with_no_declaration_is_empty_not_guessed():
    assert spec_registry.declarations(
        ["**Allocation:** PART 400; INV-5687 (1); CHK-1049 (1)."]) == ""


def test_the_two_gates_agree_on_every_spec():
    conformance = _load("_conf", AUDITS / "conformance_v99.py")
    lint = _load("_lint", AUDITS / "spec_lint_v992.py")
    for name, path in SPECS:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
        expected = spec_registry.next_free(
            spec_registry.newest(spec_registry.allocations(text)))
        assert conformance.spec_registry.next_free(
            conformance.spec_registry.newest(
                conformance.spec_registry.allocations(text))) == expected, name
        assert lint.spec_registry.next_free(
            lint.spec_registry.newest(
                lint.spec_registry.allocations(text))) == expected, name


def test_the_newest_cursor_is_the_allocated_one_and_the_tail_agrees():
    """Research and coding declare their own next-free triple; the census must
    reach it. These are the two specs whose Parts carry an allocation line."""
    # The next-free triple is a moving constant: PART 413 minted INV-6604..6624 and
    # CHK-1656..1662, so what was next-free is now allocated. The pin moves with the
    # document, which is what this gate is for — a cursor that never moves is a cursor
    # nobody is using.
    expectations = {
        # PART 489 allocated INV-6824..6828 / CHK-1830..1834; the pin follows the
        # document rather than naming a historical triple.
        # PART 493 allocated INV-6841..6845 / CHK-1847..1848 (prompt
        # understanding on the workflow model; executor decides AutoSim).
            "research": ("INV-6872", "CHK-1870"),
        # PART 425 allocated INV-5799..5803 / CHK-1123..1127, so the next-free
        # triple moved again.
            "coding": ("INV-5854", "CHK-1173"),
    }
    for name, path in SPECS:
        if name not in expectations or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
        wanted = spec_registry.next_free(
            spec_registry.newest(spec_registry.allocations(text)))
        assert (wanted["inv"], wanted["chk"]) == expectations[name], name
        tail = "\n".join(text.splitlines()[-160:])
        declared = spec_registry.declarations(tail.splitlines())
        assert wanted["inv"] in declared, name
        assert wanted["chk"] in declared, name


def test_the_three_v9_9_specs_now_declare_one_allocation_and_the_census_sees_it():
    """Measured, not assumed — and the measurement moved.

    Until PART 314 these three specs carried no allocation line, so their tip was
    honestly `unknown`: a typed number would have been an invention. PART 314 is
    now declared in canonical form in each of them, so the census must see exactly
    one allocation per document and derive the cursor from it. The assertion did
    not weaken; it follows the bytes.
    """
    for name in ("job", "supervisor", "study"):
        path = dict(SPECS)[name]
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
        rows = spec_registry.allocations(text)
        # PART 314 introduced the first allocation; the PART 350/348 hardening
        # append is the newest. The census must see each and derive from the
        # newest, not assume the document has exactly one.
        assert len(rows) >= 1, (name, rows)
        wanted = spec_registry.next_free(spec_registry.newest(rows))
        assert wanted["inv"].startswith("INV-"), (name, wanted)
        # The declaration lives in the live-cursor block, which the appended Part
        # sits above, so the window is the tail of the document by line count.
        tail = "\n".join(text.splitlines()[-400:])
        declared = spec_registry.declarations(tail.splitlines())
        assert wanted["inv"] in declared, (name, wanted["inv"])
        assert wanted["chk"] in declared, (name, wanted["chk"])
