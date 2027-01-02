"""Secrets live outside every checkout — the rule, not the scrub.

Four of the five products shipped live provider keys inside their packages, because
the keys were stored in the working tree. A build-time scrub treats the symptom;
these tests hold the cause: the default location of every key store is outside the
repository, and a key file cannot be read from inside one by accident.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from adverge.routing import provider_store
from adverge.security import secrets_store

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO = _repo_root(1)


@pytest.fixture()
def config_home(tmp_path, monkeypatch):
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.delenv("PEERFORGE_SECRETS", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "config"


def test_the_state_directory_is_never_inside_the_checkout(config_home):
    target = secrets_store.state_dir()
    assert target.is_relative_to(config_home), target
    assert secrets_store.never_in_repo(target, REPO)
    assert "peerforge" in target.parts and "state" in target.parts


def test_the_provider_seam_uses_that_directory(config_home):
    assert provider_store.state_dir() == secrets_store.state_dir()
    assert secrets_store.never_in_repo(provider_store.state_dir(), REPO)


def test_an_explicit_state_directory_still_wins(config_home, tmp_path, monkeypatch):
    explicit = tmp_path / "installed-state"
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(explicit))
    assert secrets_store.state_dir() == explicit
    assert provider_store.state_dir() == explicit


def test_the_secrets_file_is_outside_the_repo_and_can_be_pointed_elsewhere(
        config_home, tmp_path, monkeypatch):
    default = secrets_store.secrets_file()
    assert default.is_relative_to(config_home)
    assert secrets_store.never_in_repo(default, REPO)
    other = tmp_path / "elsewhere.env"
    monkeypatch.setenv("PEERFORGE_SECRETS", str(other))
    assert secrets_store.secrets_file() == other


def test_the_env_file_parses_shell_syntax_and_quotes(config_home):
    path = secrets_store.ensure_dir() / "secrets.env"
    path.write_text(
        "# a comment\n"
        "DEEPSEEK_API_KEY=abc123\n"
        "export OPENAI_API_KEY=\"quoted value\"\n"
        "EMPTY=\n"
        "not a pair\n",
        encoding="utf-8")
    values = secrets_store.read_env_file()
    assert values["DEEPSEEK_API_KEY"] == "abc123"
    assert values["OPENAI_API_KEY"] == "quoted value"
    assert "not a pair" not in values


def test_the_process_environment_wins_unless_override_is_asked(
        config_home, monkeypatch):
    path = secrets_store.ensure_dir() / "secrets.env"
    path.write_text("DEEPSEEK_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "from-shell")
    assert secrets_store.load_env_file() == []
    assert os.environ["DEEPSEEK_API_KEY"] == "from-shell"
    assert secrets_store.load_env_file(override=True) == ["DEEPSEEK_API_KEY"]
    assert os.environ["DEEPSEEK_API_KEY"] == "from-file"


def test_a_product_env_file_overrides_the_shared_one(config_home, monkeypatch):
    shared = secrets_store.ensure_dir() / "secrets.env"
    shared.write_text("DEEPSEEK_MODEL=shared-model\n", encoding="utf-8")
    own = secrets_store.ensure_dir(secrets_store.product_env_file().parent) / \
        secrets_store.product_env_file().name
    own.write_text("DEEPSEEK_MODEL=own-model\n", encoding="utf-8")
    assert secrets_store.read_env_file()["DEEPSEEK_MODEL"] == "own-model"


def test_the_directory_is_repaired_to_0700(config_home):
    target = secrets_store.home()
    target.mkdir(parents=True)
    target.chmod(0o755)
    secrets_store.ensure_dir()
    assert stat.S_IMODE(target.stat().st_mode) == 0o700


def test_a_key_is_never_rendered_whole():
    assert secrets_store.mask(None) == "(not set)"
    rendered = secrets_store.mask("sk-0123456789abcdef")
    assert "0123456789" not in rendered and "19 chars" in rendered


def test_a_secrets_path_inside_the_checkout_is_refused(tmp_path):
    inside = REPO / "development" / "code" / "workspace" / "provider_state" / "credentials.json"
    with pytest.raises(ValueError) as caught:
        secrets_store.require_outside_repo(inside, REPO)
    assert "inside the checkout" in str(caught.value)
    assert secrets_store.require_outside_repo(tmp_path / "x", REPO)


def test_the_explanation_names_both_locations(config_home):
    text = secrets_store.explain()
    assert str(secrets_store.secrets_file()) in text
    assert str(secrets_store.state_dir()) in text
    assert "/etc/peerforge/secrets.env" in text


def test_no_key_store_lives_in_the_checkout():
    """The code-red assertion: nothing in the tree is a key file."""
    offenders = [
        str(path.relative_to(REPO))
        for path in REPO.rglob("credentials*.json")
        if not any(part in str(path) for part in
                   ("/.venv/", "/node_modules/", "/build/", "/dist/", "/tests/"))
    ]
    assert offenders == [], offenders
