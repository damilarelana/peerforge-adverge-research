"""The package carries the program and its documentation, never operator state.

`tasks/` holds every run this checkout executed (hundreds of megabytes, and the
operator's own questions and reports); `workspace/provider_state/credentials.json`
holds the operator's provider keys. Both were staged into the payload by the
build script's tree list, so every deb built from a used checkout shipped run
history and live API keys to whoever installed it.

This test pins the two halves of the repair: the tree list, and the gate that
holds if someone edits it back.
"""
from __future__ import annotations

from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
BUILD = CHECKOUT / "development" / "code" / "scripts" / "build_deb.sh"


def _script() -> str:
    return BUILD.read_text(encoding="utf-8")


def test_the_payload_tree_list_excludes_run_history_and_operator_state() -> None:
    text = _script()
    # Clean-up: only the runtime trees are staged; the operator's shelf
    # (`references/`), design material, guidelines and the docs tree beyond the
    # user guide are excluded explicitly, and `tasks/`/`workspace/` are not
    # staged at all (the service creates them under ADVERGE_STATE_DIR).
    staged = [line for line in text.splitlines() if line.startswith("for tree in ")]
    assert staged, "the runtime tree list is gone"
    trees = staged[0].split("in ", 1)[1].split(";", 1)[0].split()
    assert set(trees) == {"adverge", "adverge_tui", "gui", "peerforge", "scripts", "config", "assets"}, trees
    for forbidden in ("tasks", "workspace", "references", "design", "guidelines"):
        assert forbidden not in trees, forbidden
    assert 'cp -a "$SRC/docs/user-guide" "$BUILD$PREFIX/docs/"' in text
    assert 'install -d "$BUILD$PREFIX/references"' in text


def test_the_payload_gate_refuses_operator_state_and_key_material() -> None:
    text = _script()
    assert "REFUSING to package operator state" in text
    assert "-name 'credentials*'" in text
    assert "-name '.env'" in text
    assert "*/usr/lib/peerforge/tasks/*" in text
    assert "REFUSING to package files that contain key material" in text
    # The gate must run before the archive is built, not after.
    gate = text.index("REFUSING to package operator state")
    archive = text.index("--build --root-owner-group")
    assert gate < archive, "the gate runs after the archive is written"


def test_an_existing_credential_file_is_named_by_the_gate_patterns() -> None:
    """The gate's patterns match the real path, so the check cannot pass vacuously."""
    text = _script()
    real = "/usr/lib/peerforge/workspace/provider_state/credentials.json"
    assert "*/usr/lib/peerforge/workspace/*" in text
    import fnmatch

    patterns = ["*/usr/lib/peerforge/workspace/*", "credentials*"]
    assert any(fnmatch.fnmatch(real, pattern) for pattern in patterns)


SCAN = ("sk-[A-Za-z0-9]{16,}|BEGIN [A-Z ]*PRIVATE KEY")


def _keylike_scan(staged: Path) -> str:
    """The build's scan, run exactly as `build_deb.sh` runs it."""
    import re
    import subprocess

    includes = re.findall(r"--include='([^']+)'", _script())
    assert includes, "the key-material scan lost its extension scope"
    command = ["grep", "-rIlE", SCAN, *sum((["--include", p] for p in includes), []),
               str(staged)]
    done = subprocess.run(command, capture_output=True, text=True)
    return done.stdout


def test_the_key_scan_covers_data_and_leaves_program_source_to_check_secrets(
        tmp_path: Path) -> None:
    """Scoped by extension on purpose, and the reason is tested, not assumed.

    An unscoped grep matched the product's own fixtures
    (`adverge/security/redteam.py`, `adverge/chaos/scenario_matrix.py`) and refused
    every build. Program source is `check_secrets.py`'s job; this gate is for the
    data a package can carry. Both halves are asserted so neither can be dropped:
    a key in a `.json` is still caught, a synthetic key in a `.py` is not
    re-litigated here.
    """
    text = _script()
    assert "--include='*.json'" in text and "--include='*.md'" in text
    assert "--include='*.py'" not in text, "program source belongs to check_secrets.py"

    (tmp_path / "config.json").write_text('{"key": "sk-abcdefghijklmnopqrstuvwx"}\n')
    (tmp_path / "fixture.py").write_text('TOKEN = "sk-abcdefghijklmnopqrstuvwx"\n')
    (tmp_path / "notes.md").write_text("header: -----BEGIN RSA PRIVATE KEY-----\n")

    hits = _keylike_scan(tmp_path)
    assert "config.json" in hits, "a key in a shipped data file must still stop the build"
    assert "notes.md" in hits, "a private-key header in a shipped document must stop the build"
    assert "fixture.py" not in hits, "the scan reached program source again"

    # And the two real fixtures that broke the build are program source, so the
    # scoped scan passes on them.
    for fixture in ("adverge/security/redteam.py", "adverge/chaos/scenario_matrix.py"):
        assert (ROOT / fixture).is_file(), f"{fixture} moved; re-check the scope"
    staged = tmp_path / "second-build"
    build = staged / "usr" / "lib" / "peerforge" / "adverge"
    build.mkdir(parents=True)
    for fixture in ("adverge/security/redteam.py", "adverge/chaos/scenario_matrix.py"):
        target = build / Path(fixture).name
        target.write_text((ROOT / fixture).read_text(encoding="utf-8"), encoding="utf-8")
    assert _keylike_scan(staged) == "", "the product's own fixtures stop the build again"


def test_check_secrets_runs_before_the_gate() -> None:
    """The division of labour the scope depends on: source is scanned first."""
    text = _script()
    assert "check_secrets" in text
    assert text.index("check_secrets") < text.index("REFUSING to package files that contain key material")


def test_a_clean_key_scan_does_not_abort_the_build() -> None:
    """`grep` exits 1 on no match; under `set -e` that aborted the build silently.

    The first version of this gate ran `KEYLIKE="$(grep … | head)"`. With nothing
    to find, grep's 1 became the assignment's status and `set -e` ended the script
    after "window binary included" with no message and no package — the gate
    "worked" only when it matched. The `|| true` is what makes a clean payload the
    success case, so it is pinned here rather than left to a reader of the shell.
    """
    text = _script()
    line = next(l for l in text.splitlines() if "BEGIN [A-Z ]*PRIVATE KEY" in l and "grep" in l)
    block = text[text.index(line):text.index(line) + 600]
    assert "|| true" in block, "a clean scan aborts the build again"


def test_the_payload_gate_catches_a_marker_in_a_staged_tree(tmp_path: Path) -> None:
    """Run the build's own gate expression: the check is not a vacuous comment.

    The predicate is sliced out of `build_deb.sh` and executed against a tree
    containing one file per pattern it claims to scrub. A marker the gate does
    not name would survive the package; a gate that matched everything would be
    caught by the clean-tree half.
    """
    import shlex
    import subprocess

    text = _script()
    predicate = text[text.index('FORBIDDEN="$(find "$BUILD"'):
                     text.index('if [ -n "$FORBIDDEN" ]')]

    def scan(root: Path) -> set:
        script = "BUILD=%s\n%s\nprintf '%%s\\n' \"$FORBIDDEN\"" % (
            shlex.quote(str(root)), predicate)
        done = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        return {line.rsplit("/", 1)[-1] for line in done.stdout.splitlines() if line}

    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "keep.py").write_text("print('program')\n", encoding="utf-8")
    assert scan(clean) == set(), "the gate fires on a clean payload"

    staged = tmp_path / "staged"
    markers = (".env", "id_rsa", "server.pem", "tls.key", "credentials.json",
               "credentials_processed.json", "state.json.relocated", "api_key")
    for name in markers:
        target = staged / "usr/lib/peerforge" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x", encoding="utf-8")
    assert scan(staged) == set(markers)
