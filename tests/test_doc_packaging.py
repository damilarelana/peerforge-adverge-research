"""The documentation packaging gate.

A package must ship operator documentation and nothing internal. Two disclosures
`check_secrets.py` cannot see:

* an internal document reaching the payload — the open-gap register tells a
  reader which defects are still unfixed, the handoff is a session resume, the
  architecture describes the security mechanisms;
* a shipped page naming the build machine, or carrying active markup that the
  product's own shell would execute.

These tests pin the gate's decisions and the shipped allowlist, so a future
`cp -a docs` cannot silently widen either.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "scripts" / "check_docs.py"

# What this repo ships. Kept next to the build script's own list; a file added
# to the package without a line here still meets the staged gate at build time.
SHIPPED = (
    "docs/user-guide",
    "docs/KEY_SECURITY.md",
    "docs/AI_USE_AND_LIMITATIONS.md",
    "docs/PROVIDER_DISCLOSURE.md",
    "docs/UPLOAD_GUIDE.md",
    "docs/AUTOSIM_SERVICE.md",
    "docs/PROGRAM_ARTIFACT.md",
    "docs/EFFICIENCY_GATE.md",
    "docs/literature_provenance.md",
)


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GATE), *args],
                          cwd=str(ROOT), text=True,
                          capture_output=True, check=False)


def test_the_shipped_documents_are_clean() -> None:
    paths = [p for p in SHIPPED if (ROOT / p).exists()]
    assert paths, "the shipped allowlist must name at least one existing path"
    result = _run(*paths)
    assert result.returncode == 0, result.stdout + result.stderr


def test_an_internal_document_in_a_payload_is_refused(tmp_path: Path) -> None:
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "OPEN_GAPS.md").write_text("# open gaps\n", encoding="utf-8")
    result = _run("--staged", str(payload))
    assert result.returncode == 1
    assert "internal document must not ship" in result.stdout


def test_a_developer_home_path_is_refused(tmp_path: Path) -> None:
    doc = tmp_path / "guide.md"
    doc.write_text("read it from /home/someoneelse/docs\n", encoding="utf-8")
    result = _run(str(doc))
    assert result.returncode == 1
    assert "developer home path" in result.stdout


def test_the_canonical_placeholder_is_allowed(tmp_path: Path) -> None:
    doc = tmp_path / "guide.md"
    doc.write_text("read it from /home/user/docs\n", encoding="utf-8")
    assert _run(str(doc)).returncode == 0


def test_a_page_that_reaches_off_machine_is_refused(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    page = docs / "index.html"
    page.write_text('<img src="https://cdn.example/x.png">\n', encoding="utf-8")
    result = _run(str(page))
    assert result.returncode == 1
    assert "remote resource" in result.stdout


def test_an_interactive_page_with_local_scripts_is_allowed(tmp_path: Path) -> None:
    # The product ships its own interactive guide previews; a local script is not
    # a finding, a remote fetch is.
    docs = tmp_path / "docs"
    docs.mkdir()
    page = docs / "index.html"
    page.write_text('<html><script src="/gui/app.js"></script></html>\n',
                    encoding="utf-8")
    assert _run(str(page)).returncode == 0


def test_a_corpus_bank_in_the_payload_is_refused(tmp_path: Path) -> None:
    staged = tmp_path / "stage" / "server" / "seeds" / "ingestion"
    staged.mkdir(parents=True)
    (staged / "questions.json").write_text("x" * 70_000, encoding="utf-8")
    result = _run("--staged", str(tmp_path / "stage"))
    assert result.returncode == 1
    assert "corpus" in result.stdout


def test_the_synthetic_sample_may_ship(tmp_path: Path) -> None:
    staged = tmp_path / "stage" / "server" / "seeds" / "ingestion"
    staged.mkdir(parents=True)
    (staged / "questions.json").write_text('[{"id": "s1"}]', encoding="utf-8")
    (staged.parent / "README.md").write_text("put your corpus here\n", encoding="utf-8")
    assert _run("--staged", str(tmp_path / "stage")).returncode == 0


def test_markdown_may_discuss_markup(tmp_path: Path) -> None:
    doc = tmp_path / "guide.md"
    doc.write_text("Do not paste `<script>` into a field.\n", encoding="utf-8")
    assert _run(str(doc)).returncode == 0


def test_the_build_runs_the_gate() -> None:
    builder = (ROOT / "scripts" / "build_deb.sh")
    if not builder.exists():
        builder = ROOT / "packaging" / "build_deb.py"
    text = builder.read_text(encoding="utf-8")
    assert "check_docs.py" in text, (
        f"{builder.name} must run the documentation gate before packaging")


def test_the_build_derives_host_paths_instead_of_hardcoding_them() -> None:
    builder = ROOT / "scripts" / "build_deb.sh"
    if not builder.is_file():
        builder = ROOT / "packaging" / "build_deb.py"
    text = builder.read_text(encoding="utf-8")
    for literal in (str(Path.home()), "/media/" + Path.home().name + "/"):
        assert literal not in text, (
            f"{builder.name} hardcodes this machine's path {literal}; "
            f"derive it from $HOME / Path.home()")


def test_a_runtime_cache_in_the_payload_is_refused(tmp_path: Path) -> None:
    # Operator state, not product: a model-response cache must never ride along.
    cache = tmp_path / "scripts" / ".cache"
    cache.mkdir(parents=True)
    (cache / "response.json").write_text('{"text": "x"}\n', encoding="utf-8")
    result = _run(str(tmp_path))
    assert result.returncode == 1
    assert "runtime cache must not ship" in result.stdout
