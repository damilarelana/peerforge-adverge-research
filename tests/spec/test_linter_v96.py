"""R-01 regressions: linter version-aware gates (v9.0 behavior preserved)."""
from __future__ import annotations

import pytest

from tools.spec import linter as L


def _ctx(text):
    data = {"text": text, "lines": text.splitlines(), "raw": text.encode(),
            "strict_utf8": True, "bom": False}
    return L.Context("x.md", ".", data)


from adverge.integrity import harness_trust

RETIRED_SHORT = harness_trust.SHORT_TOKEN_NAMES[0]


def test_03_header_form_and_legacy_fallback():
    ok, _ = L.check_03(_ctx("# PART 240\n# PART 241\n"))
    assert ok is True
    ok, _ = L.check_03(_ctx("# PART 241\n# PART 240\n"))
    assert ok is False
    ok, _ = L.check_03(_ctx("# PART 240\nPART 241 discussed\n"))
    assert ok is True  # legacy prose fallback preserved


def test_04_ceiling_from_next_free():
    ok, _ = L.check_04(_ctx("# PART 253\n# PART 297\nNext free after v9.6: PART 298\n"))
    assert ok is True
    ok, _ = L.check_04(_ctx("# PART 299\nNext free after v9.6: PART 298\n"))
    assert ok is False
    ok, _ = L.check_04(_ctx("# PART 240\n"))
    assert ok is True  # no next-free: legacy 252 ceiling


def test_13_redaction_stripped_raw_still_trips():
    ok, _ = L.check_13(_ctx("x APPENDED v9.0 DELTA purge gate [REMOVED:[REMOVED:codex]] ok"))
    assert ok is True
    ok, _ = L.check_13(_ctx("x APPENDED v9.0 DELTA pool lists " + RETIRED_SHORT + " as active"))
    assert ok is False


def test_15_free_attestation_vs_real_todo():
    ok, _ = L.check_15(_ctx("x APPENDED v9.0 DELTA status PLACEHOLDER-FREE done"))
    assert ok is True
    ok, _ = L.check_15(_ctx("x APPENDED v9.0 DELTA ZERO PLACEHOLDERS claimed"))
    assert ok is True
    ok, _ = L.check_15(_ctx("x APPENDED v9.0 DELTA TODO: finish this"))
    assert ok is False


def test_03_rollcall_order():
    ok, _ = L.check_03(_ctx("# PART 240 base\n# NORMATIVE PART HEADERS (v9.0 delta)"))
    assert ok is True
    ok, _ = L.check_03(_ctx("# NORMATIVE PART HEADERS (v9.0 delta)\n# PART 240 base"))
    assert ok is False


def test_40_disjunction():
    ok, _ = L.check_40(_ctx("xx CLEANUP / CONSOLIDATION tail"))
    assert ok is True
    ok, _ = L.check_40(_ctx("# PART 295 — CLEANUP-LAST tail"))
    assert ok is True
    ok, _ = L.check_40(_ctx("# PART 297 — RESIDUAL work\nPART 252 later"))
    assert ok is False


def test_15_meta_discussion_allowed():
    ok, _ = L.check_15(_ctx("x APPENDED v9.0 DELTA VERIFIED ABSENT per audit"))
    assert ok is True
    ok, _ = L.check_15(_ctx("x APPENDED v9.0 DELTA bodies include full implementation, not stubs"))
    assert ok is True


def test_s1_redaction_stripped():
    from tools.spec.linter import strict_check_s1
    class C:
        pass
    c = C()
    c.delta = "pool [REMOVED:[REMOVED:codex]] purged"
    assert strict_check_s1(c)[0] is True
    c.delta = "pool lists " + RETIRED_SHORT + " as active member"
    assert strict_check_s1(c)[0] is True  # 1 <= budget 2


def test_15_detector_row_allowed():
    ok, _ = L.check_15(_ctx("x APPENDED v9.0 DELTA | E-07 | Placeholders detected | rule"))
    assert ok is True
