"""PART 484 — the composed context plan for a sequential step.

The composition is the aggregation of the mitigations the five products already
shipped: the carry ladder (verbatim → distill → fold → ref → drop), the
per-model window fitter, the identifier/constraint guard, and the invocation
threshold vocabulary. These tests pin the four properties a chain relies on:

* the ladder's cap is a hard cap, and the provenance footer is inside it;
* a pointer the ladder dropped is named in a bounded footer (information is
  never silently gone while the record can still be named);
* an unknown window is not zero (the prompt is unchanged and says why), and a
  small window is fitted with a reserve, not cut at the edge;
* the measured utilisation maps to the shared `continue/refresh/compact/stop`
  action vocabulary.
"""

from __future__ import annotations

import pytest

from adverge.runner import context_plan, handoff


def _entry(n: int, *, commit: str = "", message: str = "", ref: str = "",
           sha: str = "") -> dict:
    return {
        "n": n,
        "harness": "harness-%d" % n,
        "decision": "accepted",
        "commit": commit,
        "message": message,
        "message_path": ref,
        "message_sha256": sha,
        "summary": "",
    }


def test_the_ladder_cap_is_hard_and_the_footer_is_inside_it() -> None:
    entries = [_entry(1, commit="a" * 40, ref="/tmp/one.txt", sha="b" * 64,
                      message="word " * 500)]
    composed = context_plan.compose(entries, cap=120)
    assert composed["chars"] <= 120
    assert composed["truncated"] is True
    assert composed["cap"] == 120


def test_a_dropped_pointer_is_named_in_a_bounded_footer() -> None:
    entries = [
        _entry(1, commit="1" * 40, ref="/records/one.md", sha="a" * 64,
               message="first report " * 100),
        _entry(2, commit="2" * 40, ref="/records/two.md", sha="b" * 64,
               message="second report " * 100),
    ]
    composed = context_plan.compose(entries, cap=400)
    text = composed["text"]
    # The cap holds, and every commit is still reachable from the block.
    assert len(text) <= 400
    assert "1" * 12 in text
    assert "2" * 12 in text
    assert "Provenance" in text
    assert context_plan.TRIGGER_GUARD in composed["triggers"]


def test_required_identifiers_are_derived_from_the_records() -> None:
    entries = [_entry(1, commit="a" * 40, ref="/r/1.md", sha="b" * 64)]
    ids = context_plan.required_identifiers(entries, head_commit="c" * 40)
    assert "a" * 12 in ids
    assert "a" * 40 in ids
    assert "/r/1.md" in ids
    assert "b" * 64 in ids
    assert "c" * 12 in ids
    assert context_plan.missing_identifiers("nothing here", ids) == ids


def test_an_empty_chain_renders_the_pinned_none_text() -> None:
    composed = context_plan.compose([], cap=6000)
    assert composed["truncated"] is False
    assert composed["provenance"] is False
    assert composed["text"]


def test_an_unknown_window_is_not_zero() -> None:
    prompt = "task " * 1000
    fitted, facts = context_plan.fit(prompt, None)
    assert fitted == prompt
    assert facts["applied"] is False
    assert facts["window"] is None
    assert facts["reason"] == "window_not_published"
    assert facts["action"] == "continue"


def test_a_small_window_is_fitted_with_a_reserve() -> None:
    prompt = "sentence about a decision. " * 4000
    fitted, facts = context_plan.fit(prompt, 4096)
    assert facts["applied"] is True
    assert facts["window"] == 4096
    assert len(fitted) < len(prompt)
    assert "context-budget cut" in fitted
    # The reserve keeps the fitted prompt under the compaction threshold.
    assert facts["util"] is not None and facts["util"] < 0.85
    assert facts["action"] in ("continue", "refresh")
    assert facts["triggers"] == [context_plan.TRIGGER_FIT,
                                 context_plan.TRIGGER_BUDGET]


def test_a_large_window_leaves_the_prompt_alone() -> None:
    prompt = "short task"
    fitted, facts = context_plan.fit(prompt, 200000)
    assert fitted == prompt
    assert facts["applied"] is False
    assert facts["reason"] == "fits"
    assert facts["action"] == "continue"


def test_a_row_may_declare_its_window() -> None:
    assert context_plan.window_for_row({"context_window": 8192}) == 8192
    assert context_plan.window_for_row({"model_context_window": 32768}) == 32768
    assert context_plan.window_for_row({"context_length": 0}) is None
    assert context_plan.window_for_row({}) is None
    assert context_plan.window_for_row({"context_window": True}) is None


def test_the_plan_is_the_fit() -> None:
    prompt = "x " * 10000
    fitted, facts = context_plan.plan(prompt, 2048)
    assert isinstance(fitted, str)
    assert facts["window"] == 2048
    assert facts["reserve_tokens"] >= 1024


@pytest.mark.parametrize("util,expected", [
    (None, "continue"), (0.10, "continue"), (0.70, "refresh"),
    (0.85, "compact"), (0.95, "stop"),
])
def test_the_threshold_vocabulary_is_the_invocation_one(util, expected) -> None:
    assert context_plan._action_for(util) == expected


# ── PART 485: the carry contract is format-agnostic ──────────────────────
def test_html_media_with_an_embedded_payload_is_never_carried() -> None:
    body = ('<p>see <img alt="shot" src="data:image/png;base64,' + "A" * 4000
            + '"> now</p>')
    out, removed = handoff.strip_inline_media(body)
    assert removed == 1
    assert "base64" not in out
    assert "inline media removed: img not carried" in out
    assert "A" * 100 not in out


def test_a_reference_style_image_becomes_a_pointer() -> None:
    out, removed = handoff.strip_inline_media("![diagram][fig1]\n\n[fig1]: ./fig.svg")
    assert removed == 0
    assert "[media: diagram -> reference fig1]" in out


def test_a_bare_base64_block_is_removed_but_a_commit_sha_is_not() -> None:
    import hashlib

    blob = "QUJD" * 80 + "+/=="          # 324 chars, has + / =
    sha = hashlib.sha256(b"x").hexdigest()
    out, removed = handoff.strip_inline_media(
        "payload:\n%s\ncommit: %s\nsha256: %s" % (blob, "a" * 40, sha))
    assert removed == 1
    assert blob[:60] not in out
    assert "a" * 40 in out
    assert sha in out


def test_redaction_covers_every_published_credential_family() -> None:
    families = [
        "sk-" + "a1" * 20, "sk_" + "b2" * 20, "rc-" + "c3" * 20,
        "nvapi-" + "d4" * 20, "thk_" + "e5" * 20, "AKIAIOSFODNN7EXAMPLE",
        "ghp_" + "f6" * 20, "xoxb-" + "g7" * 12, "AIza" + "h8" * 20,
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "i9" * 20,
    ]
    text = " ".join(families)
    redacted = handoff.redact(text)
    for family in families:
        assert family not in redacted, family
    assert redacted.count("[REDACTED]") == len(families)


def test_redaction_never_touches_an_identity_hash() -> None:
    commit = "a" * 40
    digest = "b" * 64
    text = "commit %s sha256 %s" % (commit, digest)
    assert handoff.redact(text) == text


def test_decode_for_carry_separates_text_from_dense_content() -> None:
    text, facts = context_plan.decode_for_carry("hello".encode("utf-8"))
    assert text == "hello" and facts["binary"] is False

    text, facts = context_plan.decode_for_carry(b"\x00\x01\x02binary")
    assert text == "" and facts["binary"] is True and facts["reason"] == "nul"

    text, facts = context_plan.decode_for_carry(b"\xff\xfe" * 400)
    assert text == "" and facts["binary"] is True

    # A single bad byte in a long text is tolerated, not treated as binary.
    text, facts = context_plan.decode_for_carry(b"ok " * 200 + b"\xff")
    assert facts["binary"] is False and text.startswith("ok ")


# ── PART 486: one pre-send rule for every non-chain prompt ──────────────
def test_prepare_prompt_strips_payloads_and_secrets_everywhere() -> None:
    prompt = ("task\n<img src=\"data:image/png;base64," + "A" * 500 + "\">\n"
              "key sk-c3abcdefghijklmnop")
    out, facts = context_plan.prepare_prompt(prompt)
    assert "A" * 100 not in out
    assert "sk-c3" not in out
    assert "[REDACTED]" in out
    assert facts["media_removed"] >= 1


def test_bound_text_keeps_both_ends_and_says_what_it_omitted() -> None:
    body = "HEAD " + ("middle " * 5000) + " TAIL"
    out, facts = context_plan.bound_text(body, max_chars=2000)
    assert len(out) <= 2000
    assert out.startswith("HEAD")
    assert out.endswith("TAIL")
    assert "characters omitted" in out
    assert facts["truncated"] is True


def test_prepare_prompt_caps_a_runaway_prompt_when_no_window_is_published() -> None:
    out, facts = context_plan.prepare_prompt("x" * 500_000)
    assert len(out) <= context_plan.MAX_PROMPT_CHARS
    assert facts["fitted"] is False
    assert facts["fit_reason"] == "window_not_published"


def test_prepare_prompt_preserves_an_identity_hash() -> None:
    commit = "a" * 40
    digest = "b" * 64
    out, _facts = context_plan.prepare_prompt("commit %s sha256 %s" % (commit, digest))
    assert commit in out and digest in out
