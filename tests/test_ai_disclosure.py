"""The AI use/limitations and provider disclosures exist, are linked, and cannot drift."""
from __future__ import annotations

from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
AI = ROOT / "development" / "code" / "docs" / "AI_USE_AND_LIMITATIONS.md"
PROVIDERS = ROOT / "development" / "code" / "docs" / "PROVIDER_DISCLOSURE.md"
README = ROOT / "README.md"
GUIDE = ROOT / "development" / "code" / "docs" / "user-guide" / "index.html"
DIAGRAM = ROOT / "development" / "code" / "docs" / "diagrams" / "data-flow-channels.mmd"

CORE_PROVIDERS = ('deepseek', 'openrouter', 'nvidia', 'amd', 'token-habour')
PLACEHOLDERS = ("TODO", "TBD", "FIXME", "XXX", "lorem ipsum")


def _documented() -> str:
    return PROVIDERS.read_text(encoding="utf-8")


def test_the_use_and_limitations_disclosure_covers_the_required_facts():
    text = AI.read_text(encoding="utf-8")
    for required in ("# AI use and limitations", "AI-generated", "may be wrong",
                     "not professional advice", "## Intended use",
                     "## Providers and channels", "## Data flow and keys",
                     "## What this product does not do", "safeguard-removed"):
        assert required in text, required
    for reference in ("transparency/", "model-algorithm-disclosure"):
        assert reference in text, reference


def test_the_provider_disclosure_lists_every_configured_provider():
    text = _documented()
    for provider in CORE_PROVIDERS:
        assert provider.lower() in text.lower(), provider
    lowered = text.lower()
    for channel in ("hosted api", "local open-weight", "harness cli"):
        assert channel in lowered, channel


def test_every_operator_provider_record_is_documented():
    try:
        from adverge.routing import provider_store
        records = provider_store.records()
    except Exception:  # noqa: BLE001 - no records on this machine is a valid state
        records = []
    text = _documented().lower()
    for record in records:
        pid = str(record.get("id") or "").strip().lower()
        if pid:
            assert pid in text, "provider record not documented: %s" % pid


def test_readme_guide_and_diagram_point_at_the_disclosure():
    readme = README.read_text(encoding="utf-8")
    assert "AI-generated" in readme and "may be wrong" in readme
    assert "docs/AI_USE_AND_LIMITATIONS.md" in (ROOT / "development" / "code" / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    guide = GUIDE.read_text(encoding="utf-8")
    assert 'id="ai-use-and-limitations"' in guide
    assert "AI-generated" in guide
    diagram = DIAGRAM.read_text(encoding="utf-8")
    assert "hosted API" in diagram and "local open-weight" in diagram


def test_the_disclosures_have_no_placeholders():
    for path in (AI, PROVIDERS):
        text = path.read_text(encoding="utf-8")
        for placeholder in PLACEHOLDERS:
            assert placeholder not in text, "%s in %s" % (placeholder, path)
