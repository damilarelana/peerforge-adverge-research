"""Absolute path: /opt/peerforge

Platform guard suite: 8 real tests covering bitness detection, the
32-bit clamp contract, token normalisation and capped file reads.
"""

from __future__ import annotations

import sys

import pytest

from adverge.utils.platform_guards import (
    is_32bit,
    mmap_size_guard,
    normalize_token,
    safe_read,
)


def test_guards_bitness_matches_sys_maxsize():
    assert is_32bit() == (sys.maxsize <= (2**31 - 1))


def test_guards_mmap_passthrough_reports_no_clamp(tmp_path):
    verdict = mmap_size_guard(4096, cap_32bit=1 << 30)
    if is_32bit():
        assert verdict == {"size": 4096, "clamped": False, "note": verdict["note"]}
    else:
        assert verdict["size"] == 4096
        assert verdict["clamped"] is False
        assert "no clamp" in verdict["note"]


def test_guards_mmap_rejects_non_positive_requests():
    with pytest.raises(ValueError):
        mmap_size_guard(0)
    with pytest.raises(ValueError):
        mmap_size_guard(-8)
    with pytest.raises(TypeError):
        mmap_size_guard("4096")


def test_guards_normalize_token_nfkc_lowercase():
    assert normalize_token("CAFÉ X") == "café x"
    assert normalize_token("ＡＢＣ") == "abc"
    assert normalize_token("ﬁle") == "file"


def test_guards_normalize_token_non_english_passthrough():
    japanese = "日本語テスト"
    french = "Crème Brûlée déjà-vu"
    assert normalize_token(japanese) == japanese.lower()
    assert normalize_token(french) == "crème brûlée déjà-vu"
    with pytest.raises(TypeError):
        normalize_token(b"bytes")


def test_guards_safe_read_small_file_not_truncated(tmp_path):
    target = tmp_path / "small.txt"
    target.write_text("hello world", encoding="utf-8")
    result = safe_read(str(target))
    assert result["content"] == "hello world"
    assert result["truncated"] is False
    assert result["bytes_read"] == 11


def test_guards_safe_read_truncates_with_flag(tmp_path):
    target = tmp_path / "big.txt"
    target.write_bytes(b"x" * 100)
    result = safe_read(str(target), max_bytes=10)
    assert result["content"] == "x" * 10
    assert result["truncated"] is True
    assert result["bytes_read"] == 10


def test_guards_safe_read_rejects_bad_inputs(tmp_path):
    with pytest.raises(FileNotFoundError):
        safe_read(str(tmp_path / "missing.txt"))
    with pytest.raises(ValueError):
        safe_read(str(tmp_path))
    with pytest.raises(ValueError):
        safe_read(__file__, max_bytes=0)
