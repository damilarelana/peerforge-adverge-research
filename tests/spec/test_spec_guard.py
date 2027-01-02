"""Guard-tool self-tests: the incident must be structurally unrepeatable.

All tests run against tmp copies (monkeypatched SPEC/BASE/BACKUP_DIR).
The real spec is never written by this file.
"""
from __future__ import annotations

import pytest

from tools.spec import guard as G


@pytest.fixture()
def mini(tmp_path, monkeypatch):
    base = tmp_path / "v95.md"
    base.write_text("BASE-HEAD-0123456789\n" + "body-line\n" * 10, encoding="utf-8")
    spec = tmp_path / "v96.md"
    spec.write_text(
        "# banner\n<!-- v9.6 APPEND:frag_scion -->\n" + base.read_text(encoding="utf-8")
        + "<!-- v9.6 APPEND:frag_diverse -->\n<!-- v9.6 APPEND:frag_auto -->\n"
          "<!-- v9.6 APPEND:frag_291 -->\n<!-- v9.6 APPEND:frag_292 -->\n"
          "<!-- v9.6 APPEND:frag_293 -->\n<!-- v9.6 APPEND:frag_294 -->\n"
          "<!-- v9.6 APPEND:frag_295296 -->\n<!-- v9.6 APPEND:frag_297 -->\n"
          "```python\n#!/x\n# adverge/tools/code_act.py — note\nprint(1)\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(G, "SPEC", spec)
    monkeypatch.setattr(G, "BASE", base)
    monkeypatch.setattr(G, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(G, "LINE_FLOOR", 5)
    return spec


def test_replace_once_exact_count(mini):
    lines = G.read_spec()
    with pytest.raises(G.GuardViolation):
        G.replace_once(lines, "no-such-string", "x", "t")
    out = G.replace_once(lines, "# banner", "# BANNER", "t")
    assert out[0] == "# BANNER"


def test_splice_block_never_spans(mini):
    lines = G.read_spec()
    out = G.splice_block(lines, "adverge/tools/code_act.py", ["print(2)"])
    text = "\n".join(out)
    assert "print(2)" in text and "print(1)" not in text
    assert text.count("<!-- v9.6 APPEND:") == 9
    with pytest.raises(G.GuardViolation):
        G.splice_block(lines, "adverge/does/not-exist.py", ["x"])


def test_write_guarded_rolls_back_truncation(mini):
    before = mini.read_text(encoding="utf-8")
    with pytest.raises(G.GuardViolation):
        G.write_guarded(["only-one-line"], reason="simulated truncation")
    assert mini.read_text(encoding="utf-8") == before  # untouched
    backups = list((mini.parent / "backups").glob("*.md"))
    assert len(backups) == 1  # backup still taken before refusal


def test_write_guarded_accepts_clean_edit(mini):
    lines = G.read_spec()
    out = G.replace_once(lines, "# banner", "# BANNER", "t")
    backup = G.write_guarded(out, reason="clean edit")
    assert backup.is_file()
    assert mini.read_text(encoding="utf-8").splitlines()[0] == "# BANNER"


def test_verify_catches_marker_loss(mini):
    lines = G.read_spec()
    broken = [l for l in lines if "frag_297" not in l]
    with pytest.raises(G.GuardViolation):
        G.write_guarded(broken, reason="marker loss")


def test_prune_backups_keep_newest(tmp_path, monkeypatch):
    from tools.spec import guard as G
    monkeypatch.setattr(G, "BACKUP_DIR", tmp_path)
    import time
    for i in range(5):
        (tmp_path / f"b{i}.md").write_text("x")
        time.sleep(0.01)
    assert G.prune_backups(keep=3) == 2
    assert sorted(p.name for p in tmp_path.glob("*.md")) == ["b2.md", "b3.md", "b4.md"]
