"""The generated user-guide reference must match the product source."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FEATURES = CHECKOUT / "development" / "code" / "docs" / "user-guide" / "features.json"
GUIDE = CHECKOUT / "development" / "code" / "docs" / "user-guide" / "index.html"


def test_the_generated_reference_is_current():
    proc = subprocess.run([sys.executable, str(CHECKOUT / "development" / "code" / "scripts" / "user_guide_contract.py"),
                           "--check"], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_every_feature_names_an_existing_source_and_test():
    payload = json.loads(FEATURES.read_text(encoding="utf-8"))
    assert payload["features"], "the reference has no features"
    for row in payload["features"]:
        source = row["source"].split(":", 1)[0]
        # The generated reference labels sources relative to the application root.
        assert (ROOT / source).is_file(), row
        for test in row["tests"]:
            assert (ROOT / test).is_file(), row


def test_the_download_editions_are_current():
    proc = subprocess.run([sys.executable, str(CHECKOUT / "development" / "code" / "scripts" / "user_guide_pdf.py"),
                           "--check"], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_narrative_guide_links_every_edition():
    text = GUIDE.read_text(encoding="utf-8")
    for target in ("reference.html", "REFERENCE.md", "USER-GUIDE.md", "user-guide.pdf"):
        assert 'href="%s"' % target in text, target


def test_the_guide_is_served_and_linked_from_the_app():
    config = json.loads((CHECKOUT / "development" / "code" / "docs" / "user-guide" / "sources.json").read_text(encoding="utf-8"))
    access = config.get("access") or {}
    assert access.get("server"), "sources.json must name the server file"
    assert access.get("navigation"), "sources.json must name the navigation file"
    for role in ("server", "navigation"):
        for name in access[role]:
            text = (ROOT / name).read_text(encoding="utf-8")
            assert "/docs/user-guide" in text, (role, name)
            if role == "navigation":
                assert "/docs/user-guide/" in text, (role, name)


def test_the_man_page_is_current():
    proc = subprocess.run([sys.executable, str(CHECKOUT / "development" / "code" / "scripts" / "user_guide_man.py"),
                           "--check"], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_french_guide_is_current():
    proc = subprocess.run([sys.executable, str(CHECKOUT / "development" / "code" / "scripts" / "build_guide_fr.py"),
                           "--check"], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    french = (CHECKOUT / "development" / "code" / "docs" / "user-guide" / "index.fr.html").read_text(encoding="utf-8")
    assert 'lang="fr"' in french
    assert 'href="index.html"' in french
    assert 'href="user-guide.pdf"' in french
