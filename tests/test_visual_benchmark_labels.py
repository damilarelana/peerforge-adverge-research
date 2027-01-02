import json
from pathlib import Path

import pytest

from scripts.benchmark_visual_g8 import load_cases


def test_manifest_loads_only_explicit_existing_labels(tmp_path):
    image = tmp_path / "frame.png"
    image.write_bytes(b"not-an-image-but-a-file")
    manifest = tmp_path / "labels.json"
    manifest.write_text(json.dumps({
        "subject": "a red circle",
        "cases": [{"image": str(image), "expected": "YES"}],
    }), encoding="utf-8")
    subject, cases = load_cases(str(manifest))
    assert subject == "a red circle"
    assert cases == [{"image": str(image), "expected": "yes"}]


def test_manifest_refuses_missing_image_and_invented_label(tmp_path):
    manifest = tmp_path / "labels.json"
    manifest.write_text(json.dumps({
        "subject": "a red circle",
        "cases": [{"image": str(tmp_path / "missing.png"), "expected": "yes"}],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="image does not exist"):
        load_cases(str(manifest))

    image = tmp_path / "frame.png"
    image.write_bytes(b"x")
    manifest.write_text(json.dumps({
        "subject": "a red circle",
        "cases": [{"image": str(image), "expected": "maybe"}],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="yes/no"):
        load_cases(str(manifest))
