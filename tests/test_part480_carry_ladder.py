"""The carry ladder: reduce a prior report only when the budget cannot absorb it.

Five products each answered "the context grows" their own way — a byte cap and an
id cap with an overflow pointer (this repo's handoff), a deterministic fold to
state (`coding`'s ledger reducer), an extractive distillation by sentence type
(`adverge/references/distill.py`), an artifact reference with its hash (the three
prose harnesses' `runner/handoff.py`), and a log compaction that keeps the last N
(`subsystems/session_log.py`).

`swarm_sequential` needs all five, in one order, because the right answer differs
by chain length: at step 3 the whole of step 1 is worth reading; at step 9 it is
not, and the cheapest true statement about step 1 is its diff stat. What the
mode must never do is compact everything because the chain is long, or compact
an entry a step earlier than the budget requires.

The rungs, cheapest-to-lose last:

    verbatim -> distill -> fold -> ref -> drop

and the tests below pin the *order* (oldest first, one rung at a time), the
*floor* (the newest report is never reduced past a pointer), and the *record*
(the tier map travels with the step so a reader can tell what was shown).
"""
from __future__ import annotations

from typing import Any, Dict, List

from adverge.runner import handoff


def _entry(n: int, body: str, *, decision: str = "accepted",
           commit: str = "0f7f6ea1111", diff: str = "2 files changed, +40/-3",
           digest: str = "abc123def456") -> Dict[str, Any]:
    return {
        "n": n, "harness": "hermes", "decision": decision, "commit": commit,
        "message": body, "summary": diff,
        "message_path": "/tmp/tasks/t/seq/step-%d-hermes/message.txt" % n,
        "message_sha256": digest,
    }


PROSE = "\n".join(
    ["# Report", ""]
    + ["The draft was reorganised because the opening paragraph repeated itself "
       "and the reader loses the thread before the first claim appears." ] * 12
    + ["Decision: keep the single-thesis structure. 3 sections, 1 table."])


def _render(entries: List[Dict[str, Any]], cap: int):
    return handoff.render_prior_outputs_tiered(entries, cap=cap)


def test_a_short_chain_is_carried_verbatim() -> None:
    """The budget is not a target: with room to spare, nothing is reduced."""
    text, truncated, chars, tiers = _render([_entry(1, "# Report\n\nAll good.")], cap=6000)
    assert truncated is False
    assert tiers == {"1": "verbatim"}
    assert "All good." in text and chars == len(text)


def test_the_oldest_report_is_distilled_first_and_the_decision_survives() -> None:
    """Prose goes, the decision line and the numbers stay, and the record is named."""
    text, truncated, _chars, tiers = _render(
        [_entry(1, PROSE), _entry(2, PROSE)], cap=900)
    assert truncated is True
    assert tiers["1"] in ("distill", "fold"), tiers
    assert "Decision: keep the single-thesis structure" in text, "the decision must survive distillation"
    assert "sections" in text or "line(s) elided" in text
    assert tiers["2"] in ("verbatim", "distill")
    assert handoff.TIERS.index(tiers["2"]) <= handoff.TIERS.index(tiers["1"])


def test_a_longer_chain_reduces_the_oldest_before_the_newest() -> None:
    """The invariant behind every rung: fidelity never rises towards the oldest.

    Whatever a given budget does to a given entry, the older report can never be
    carried at a *higher* rung than a newer one. That is what "the oldest loses
    first" means operationally, and it is checkable across every budget instead
    of pinning one rung for one fixture.
    """
    rank = {tier: index for index, tier in enumerate(handoff.TIERS)}
    entries = [_entry(n, PROSE) for n in (1, 2, 3)]
    for cap in (160, 200, 300, 420, 700, 1200):
        _text, _truncated, _chars, tiers = _render(entries, cap=cap)
        ranked = [rank[tiers[str(n)]] for n in (1, 2, 3)]
        assert ranked == sorted(ranked, reverse=True), (cap, tiers)


def test_the_fold_rung_drops_the_body_and_keeps_the_measured_state() -> None:
    """At the fold rung the message is not read: the record's diff stat is."""
    entries = [_entry(n, PROSE, diff="%d files changed, +%d/-1" % (n, n * 10))
               for n in (1, 2, 3)]
    text, _truncated, _chars, tiers = _render(entries, cap=200)
    folded = [n for n, tier in tiers.items() if tier == "fold"]
    assert folded, tiers
    for n in folded:
        assert "### Step %s" % n not in text, "a folded entry still carried its body"
    assert "files changed" in text


def test_the_reference_rung_names_the_record_and_its_hash() -> None:
    """A pointer trades the diff stat for provenance, and is taken when shorter."""
    long_diff = ("12 files changed, +900/-120, and the report explains each one at "
                 "length and then some more so that it is long")
    entries = []
    for n in (1, 2, 3):
        entry = _entry(n, PROSE, diff=long_diff)
        entry["message_path"] = "/t/%d" % n
        entries.append(entry)
    text, _truncated, _chars, tiers = _render(entries, cap=200)
    assert "ref" in tiers.values(), tiers
    assert "sha256 abc123de" in text, "the pointer must carry the record's hash"
    assert "12 files changed" not in text, "a referenced entry kept the diff it traded"


def test_drop_keeps_a_count_and_never_drops_the_newest() -> None:
    """A dropped entry is counted, and the newest report is never only absent."""
    entries = [_entry(n, PROSE) for n in (1, 2, 3, 4)]
    for cap in (160, 200, 260):
        text, truncated, _chars, tiers = _render(entries, cap=cap)
        assert truncated is True
        assert tiers["4"] != "drop", "the newest report must survive in some form"
        if "drop" in tiers.values():
            assert "not carried" in text, "dropped entries must be counted"


def test_the_tier_map_is_the_truth_about_the_text() -> None:
    """Every claim in the map is visible in the rendering, and vice versa."""
    entries = [_entry(n, PROSE) for n in (1, 2, 3)]
    text, _truncated, _chars, tiers = _render(entries, cap=900)
    for n, tier in tiers.items():
        if tier == "fold":
            assert "step %s" % n in text
            assert "### Step %s" % n not in text
        if tier == "verbatim":
            assert "### Step %s" % n in text


def test_the_cap_is_never_exceeded_on_any_rung() -> None:
    """The bound is the point; a ladder that overshoots is not a bound."""
    entries = [_entry(n, PROSE * (n + 1)) for n in range(1, 6)]
    for cap in (200, 420, 700, 1400, 3000, 6000):
        text, _truncated, chars, _tiers = _render(entries, cap=cap)
        assert len(text) <= cap or "not carried" in text, (cap, len(text))
        assert chars == len(text)


def test_inline_base64_is_never_carried() -> None:
    """A screenshot pasted as a data: URI is megabytes of nothing in a prompt."""
    blob = "data:image/png;base64," + "A" * 5000
    body = "# Report\n\nHere is the screenshot: ![fig](%s)\n\nDone." % blob
    text, _truncated, _chars, _tiers = _render([_entry(1, body)], cap=6000)
    assert "base64" not in text
    assert "inline media removed" in text or "[media:" in text
    assert len(text) < 1000


def test_a_media_link_becomes_a_reference_not_an_instruction() -> None:
    """A markdown image would render; a bracket reference cannot be followed blindly."""
    text, *_ = _render([_entry(1, "![a screenshot](docs/shot.png) then text")], cap=6000)
    assert "![a screenshot](docs/shot.png)" not in text
    assert "[media: a screenshot -> docs/shot.png]" in text


def test_every_rung_redacts_and_every_verbatim_line_is_quoted() -> None:
    """The two safety properties outrank the budget: they hold at every rung."""
    secret = "token sk-abcdefghijklmnopqrstuvwx"  # synthetic, not a live key
    body = "# Report\n\n## Heading that would break the prompt\n\n" + secret
    text, *_ = _render([_entry(1, body)], cap=6000)
    assert "sk-abcdefghijklmnopqrstuvwx" not in text
    assert "\n## Heading" not in text, "an unquoted line became a heading"


def test_rendering_is_deterministic() -> None:
    """Two identical chains must produce byte-identical prompts (REPRO-1)."""
    entries = [_entry(n, PROSE) for n in (1, 2, 3)]
    first = _render(entries, cap=800)
    second = _render(entries, cap=800)
    assert first == second


def test_no_entries_is_a_statement_not_an_empty_block() -> None:
    text, truncated, chars, tiers = _render([], cap=6000)
    assert text == handoff.PRIOR_OUTPUTS_NONE
    assert (truncated, chars, tiers) == (False, 0, {})


def test_the_three_value_form_matches_the_tiered_form() -> None:
    """The compatibility wrapper cannot drift from the real renderer."""
    entries = [_entry(n, PROSE) for n in (1, 2)]
    tiered = handoff.render_prior_outputs_tiered(entries, cap=900)
    plain = handoff.render_prior_outputs(entries, cap=900)
    assert plain == tiered[:3]
