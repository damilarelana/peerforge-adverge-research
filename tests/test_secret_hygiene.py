"""Secret-hygiene gate: scanner behaviour and dotenv permissions.

These tests pin the three things the secret-hygiene wave promises:

* ``scripts/check_secrets.py`` really flags a planted credential (so the build
  gate is not a no-op) and never echoes the value it found;
* the gate is green on the current tree (so a leak has to be introduced
  deliberately, not inherited);
* a worktree ``.env`` is not readable by group or other (skipped when the
  local secret file is absent, e.g. in a clean clone).

The planted values are built by concatenation inside the test so this file
never contains a contiguous credential shape of its own.
"""

from __future__ import annotations

import ast
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO = _repo_root(1)
SCANNER = REPO / "development" / "code" / "scripts" / "check_secrets.py"


def _run_scanner(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCANNER), *args],
        cwd=str(cwd or REPO),
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def test_scanner_exists_and_uses_only_the_stdlib() -> None:
    assert SCANNER.is_file(), f"missing secret gate: {SCANNER}"
    source = SCANNER.read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_level: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_level.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            top_level.add(node.module.split(".")[0])
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    non_stdlib = sorted(name for name in top_level if name not in stdlib)
    assert not non_stdlib, f"scanner imports non-stdlib modules: {non_stdlib}"


def test_current_tree_is_clean() -> None:
    result = _run_scanner()
    assert result.returncode == 0, (
        "secret gate flagged the current tree; fix the leak or add an "
        f"allowlist entry:\n{result.stdout}{result.stderr}")


def test_scanner_flags_planted_fake_secret(tmp_path: Path) -> None:
    fake = "sk-" + "Z9y8X7w6V5u4T3s2R1q0"
    target = tmp_path / "oops_config.py"
    target.write_text(f'CLIENT_TOKEN = "{fake}"\n', encoding="utf-8")

    result = _run_scanner(str(target))

    assert result.returncode == 1, f"scanner did not flag a planted key: {result.stdout}"
    combined = result.stdout + result.stderr
    assert "oops_config.py" in combined, "finding must name the file"
    assert "REDACTED" in combined, "finding must redact the value"
    assert fake not in combined, "scanner echoed the secret value"


def test_scanner_flags_planted_pem_and_env_assignment(tmp_path: Path) -> None:
    pem = (
        "-----BEGIN " + "RSA PRIVATE KEY" + "-----\n"
        + "MIIEowIBAAKCAQEA" + "x" * 32 + "\n"
        + "-----END " + "RSA PRIVATE KEY" + "-----\n"
    )
    key_file = tmp_path / "leaked.pem"
    key_file.write_text(pem, encoding="utf-8")

    pem_result = _run_scanner(str(key_file))
    assert pem_result.returncode == 1
    assert "pem_private_key" in pem_result.stdout

    env_file = tmp_path / ".env.leaked"
    # Split so this test file never carries a contiguous credential pattern.
    env_file.write_text("DEEPSEEK" + "_API" + "_KEY=" + "Zx8Qw7Er6Ty5Ui4Op3As2Df1\n",
                        encoding="utf-8")
    env_result = _run_scanner(str(env_file))
    assert env_result.returncode == 1
    assert "live_assignment" in env_result.stdout


def test_scanner_passes_placeholders_and_inline_allowlist(tmp_path: Path) -> None:
    fake = "sk-" + "Z9y8X7w6V5u4T3s2R1q0"
    clean = tmp_path / "documentation.md"
    clean.write_text(
        "API_KEY=your-api-key-here\n"
        f"example-only: {fake}  # check_secrets: allow -- synthetic fixture\n",
        encoding="utf-8")
    result = _run_scanner(str(clean))
    assert result.returncode == 0, result.stdout


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_scanner_flags_staged_secret(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True, text=True)
    staged = repo / "app.py"
    fake = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    staged.write_text(f'GITHUB_TOKEN = "{fake}"\n', encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "app.py"], check=True,
                   capture_output=True, text=True)

    result = _run_scanner("--staged", cwd=repo)

    assert result.returncode == 1, "staged mode missed a staged credential"
    assert "app.py" in result.stdout
    assert fake not in (result.stdout + result.stderr)


def test_dotenv_is_not_group_or_world_readable() -> None:
    dotenv = REPO / ".env"
    if not dotenv.exists():
        pytest.skip("no .env in this worktree")
    mode = stat.S_IMODE(dotenv.stat().st_mode)
    exposed = mode & 0o077
    assert not exposed, (
        f"{dotenv} is mode {mode:04o}; group/other bits {exposed:04o} must be "
        "cleared (chmod 600). Local dotenv files carry live provider keys.")

# ── the checkout `.env` is never read; no shipped module names a dotenv loader ──
#: Directories that hold shipped product code. Anything under a `tests/`,
#: `dist/`, `build/`, `.venv/` or `node_modules/` component is not shipped.
SHIPPED_TREES = ("adverge", "scripts", "src", "native_gui", "peerforge")
_EXCLUDED_PARTS = {"tests", "dist", "build", ".venv", "node_modules", "__pycache__"}

#: Split so this test file never carries the banned symbol as one token.
_DOTENV_LOADER = "load_" + "dotenv"


def _shipped_python_files():
    for tree in SHIPPED_TREES:
        root = REPO / tree
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            if any(part in _EXCLUDED_PARTS for part in path.relative_to(REPO).parts):
                continue
            yield path


def _names_bare_dotenv_loader(node: ast.AST) -> bool:
    """True when the AST node imports or calls the bare dotenv loader."""
    if isinstance(node, ast.Import):
        return any(alias.name == "dotenv" or alias.name.startswith("dotenv.")
                   for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        module = node.module or ""
        if module == "dotenv" or module.startswith("dotenv."):
            return True
        return any(alias.name == _DOTENV_LOADER for alias in node.names)
    if isinstance(node, ast.Call):
        func = node.func
        return ((isinstance(func, ast.Name) and func.id == _DOTENV_LOADER)
                or (isinstance(func, ast.Attribute) and func.attr == _DOTENV_LOADER))
    return False


def test_shipped_code_never_names_the_bare_dotenv_loader() -> None:
    """A bare dotenv load searches the CWD upward and reads a checkout `.env`."""
    offenders = []
    for path in _shipped_python_files():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if _names_bare_dotenv_loader(node):
                offenders.append(f"{path.relative_to(REPO)}:{node.lineno}")
    assert offenders == [], (
        "shipped code still reads a checkout .env through the bare dotenv "
        f"loader; use adverge.security.secrets_store.load_env_file(): {offenders}")


def test_systemd_inline_comment_env_values_are_repaired(tmp_path, monkeypatch):
    from adverge.security import secrets_store

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("PEERFORGE_SECRETS", raising=False)
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.setenv("USE_VLLM", "true   # Enable vLLM as backup")
    env_dir = tmp_path / "peerforge" / "env"
    env_dir.mkdir(parents=True)
    (env_dir / (secrets_store.product() + ".env")).write_text(
        "USE_VLLM=true   # Enable vLLM as backup\n", encoding="utf-8")
    secrets_store.load_env_file()
    assert secrets_store.secret("USE_VLLM") == "true"


def test_a_checkout_dotenv_is_never_read(tmp_path, monkeypatch) -> None:
    """The store reads only the operator's config files, never the CWD."""
    from adverge.security import secrets_store

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("PEERFORGE_SECRETS", raising=False)
    monkeypatch.delenv("PEERFORGE_PRODUCT", raising=False)
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.delenv("PEERFORGE_LEAK_CANARY", raising=False)
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / ".env").write_text("PEERFORGE_LEAK_CANARY=1\n", encoding="utf-8")
    monkeypatch.chdir(checkout)

    values = secrets_store.read_env_file()
    assert "PEERFORGE_LEAK_CANARY" not in values
    assert secrets_store.load_env_file() == []
    assert not os.environ.get("PEERFORGE_LEAK_CANARY")


def test_an_explicit_secrets_path_inside_the_checkout_is_refused(monkeypatch) -> None:
    """The failure this module exists to prevent is refused, not warned about."""
    from adverge.security import secrets_store

    for culprit in (REPO / ".env", REPO / "secrets.env", REPO / "development" / "code" / "config" / "secrets.env"):
        monkeypatch.setenv("PEERFORGE_SECRETS", str(culprit))
        with pytest.raises(secrets_store.SecretsPathInRepo):
            secrets_store.secrets_file()
        with pytest.raises(secrets_store.SecretsPathInRepo):
            secrets_store.read_env_file()
        with pytest.raises(secrets_store.SecretsPathInRepo):
            secrets_store.load_env_file()
    with pytest.raises(secrets_store.SecretsPathInRepo) as caught:
        secrets_store.read_env_file(REPO / "secrets.env")
    assert "inside the checkout" in str(caught.value)
