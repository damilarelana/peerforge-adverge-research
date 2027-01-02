"""One local-model policy across the five repositories (PART 391)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/

def _sibling(repo: str, *parts: str) -> Path:
    """A path inside a sibling checkout, in whichever layout that repo uses.

    coding and study are four-root (``development/code/...``); job-search and
    supervisor-prep keep the application tree at their checkout root until their
    own migration lands. The first existing base wins, so the same read is
    correct in both and needs no revisit when they move.
    """
    base = SIBLINGS / repo
    app = base / "development" / "code"
    return (app if app.is_dir() else base).joinpath(*parts)

SIBLINGS = CHECKOUT.parent
REPOS = ("peerforge-adverge-research", "peerforge-adverge-coding",
         "job-search", "supervisor-prep", "exam-prep/study-prep")
POLICY_SHA = "3a9923cb981a4aa502d0a5582ac6fd0a7b346dc34165074e30ac4f8143306d10"


def _sibling_file(repo: str, relative: str) -> Path:
    """The sibling's file in whichever layout that repo uses (root or dev/code)."""
    base = SIBLINGS / repo
    for candidate in (base / "development" / "code" / relative, base / relative):
        if candidate.is_file():
            return candidate
    return base / "development" / "code" / relative


def _policy_path(repo: str) -> Path:
    return _sibling_file(repo, "config/local_model_policy.json")


def test_the_policy_file_is_identical_in_all_five_repositories():
    digests = set()
    for repo in REPOS:
        path = _policy_path(repo)
        assert path.is_file(), repo
        digests.add(hashlib.sha256(path.read_bytes()).hexdigest())
    assert len(digests) == 1, digests
    assert digests.pop() == POLICY_SHA


def test_the_loader_is_identical_in_all_five_repositories():
    digests = set()
    for repo in REPOS:
        path = _sibling_file(repo, "scripts/local_model_policy.py")
        assert path.is_file(), repo
        digests.add(hashlib.sha256(path.read_bytes()).hexdigest())
    assert len(digests) == 1, digests


def test_the_policy_names_the_measured_values():
    data = json.loads(_policy_path("peerforge-adverge-research").read_text())
    assert data["active"] == {"engine": "ollama", "model": "minicpm5-2b:q4",
                              "context_window": 4096}
    assert data["fallback_roster"] == ["minicpm5-2b:q4", "lfm2.5-thinking:1.2b"]
    assert data["context"]["local_window"] == 4096
    assert data["context"]["local_ceiling"] == 8192
    assert data["strata"] == {"mode": "manual", "exclusive": True,
                              "context_window": 32768, "fallback": False}
    for name in ("ollama", "llamacpp", "vllm"):
        assert data["providers"][name]["context_window"] == 4096
    for name in ("token-harbour", "nvidia", "amd", "openrouter"):
        assert data["providers"][name]["base_url"].startswith("https://")


def test_the_loader_validates_and_answers_context():
    from scripts import local_model_policy

    assert local_model_policy.context_window("ollama", "minicpm5-2b:q4") == 4096
    assert local_model_policy.context_window("ollama", "not-in-policy") == 4096
    assert local_model_policy.context_window("strata", "qwen4-35b-a3b-compact") == 32768
    assert local_model_policy.context_window("vllm", "Qwen/Qwen2.5-1.5B-Instruct") == 4096
    summary = local_model_policy.summary()
    assert summary["strata"]["exclusive"] is True
    assert "token-harbour" in summary["providers"]


def test_the_job_and_study_configs_match_the_policy():
    job = _sibling("job-search")
    default = (job / "config/default.yaml").read_text(encoding="utf-8")
    overlay = (job / "config/providers.local.yaml").read_text(encoding="utf-8")
    assert "minicpm5-2b:q4" in default and "lfm2.5-thinking:1.2b" in default
    assert "token-harbour" in default
    assert "mimo-v2.6-flash:free" in default
    assert "minicpm5-2b:q4" in overlay
    assert "token-harbour" in overlay
    study = (_sibling("exam-prep/study-prep", "config/llm_providers.json")).read_text(
        encoding="utf-8")
    study_local = (_sibling("exam-prep/study-prep", "config/llm_providers.local.json")).read_text(
        encoding="utf-8")
    assert "minicpm5-2b:q4" in study and "lfm2.5-thinking:1.2b" in study
    assert '"context_window": 4096' in study
    assert "tokenharbor" in study
    assert "tokenharbor" in study_local


def test_supervisor_keeps_strata_manual_and_exclusive():
    text = (_sibling("supervisor-prep", "adverge/routing/config.yaml")).read_text(
        encoding="utf-8")
    assert "http://127.0.0.1:8080/v1" in text
    assert "context_window: 32768" in text
    # Strata is defined but never named in a model chain: it is manual.
    chain_part = text[text.index("model_chains:"):]
    assert "strata/" not in chain_part


def test_the_cli_show_and_validate_run():
    script = ROOT / "scripts/local_model_policy.py"
    valid = subprocess.run([sys.executable, str(script), "validate"],
                           capture_output=True, text=True)
    assert valid.returncode == 0, valid.stderr
    shown = subprocess.run([sys.executable, str(script), "show", "--json"],
                           capture_output=True, text=True)
    assert shown.returncode == 0, shown.stderr
    payload = json.loads(shown.stdout)
    assert payload["active"]["context_window"] == 4096
