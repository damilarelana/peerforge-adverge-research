#!/usr/bin/env python3
"""The setup notes: one text, three places.

A desktop notification is a ping. The freedesktop specification promises no
persistence, no copyable body and no queue the user can re-open, so a notice
that lives only there is read once and lost. The same text is therefore
written to three places, and this module is the single source for all three:

1. ``docs/setup-notes.md``   - tracked, so it survives a clone;
2. the Guide (``docs/user-guide/index.html``) - selectable, printable, and
   ``Save as`` works in the browser and the native window;
3. ``/usr/share/doc/<pkg>/README.Debian`` and ``setup-notes.txt`` - the copy a
   terminal user finds with ``dpkg -L``.

The notification keeps one line and points at these. ``--check`` fails when a
copy has drifted from the source.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

def _research_data() -> list[tuple[str, str]]:
    """Research paths derived from the live resolvers, not copied prose.

    The generated note names the same defaults the code resolves: the XDG
    state root for runtime state and the curated shelf under it.
    """
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from adverge.paths import shelf_default_display, state_root_display
    return [
        ("Library shelf",
         "`$ADVERGE_LIBRARY`, else `references.dir` from config, else "
         "`%s` (the state root's references/)" % shelf_default_display()),
        ("Run state",
         "`$ADVERGE_STATE_DIR`, else `$XDG_STATE_HOME/peerforge/adverge-research`, "
         "default `%s` (tasks, ledgers, provider state and caches)" % state_root_display()),
        ("Optional user workspace",
         "Settings -> Data workspace (or `--workspace PATH` for one run) selects an "
         "absolute writable folder for curated writes; runtime state stays in the "
         "user state root"),
        ("Provider records", "written by Settings -> Providers; secrets never enter git or the package"),
    ]


# Per-product facts. Every path here is one the product really reads; a wrong
# path in a setup note is worse than no note at all.
PRODUCTS = {
    "peerforge-adverge-research": {
        "package": "peerforge-adverge",
        "name": "PeerForge Adverge (research)",
        "data": [],
        "extra": [],
    },
    "peerforge-adverge-coding": {
        "package": "peerforge-adverge-coding",
        "name": "PeerForge Adverge (coding)",
        "data": [
            ("Run state", "`$ADVERGE_STATE_DIR`, else the checkout when it is writable, "
                          "else `~/.local/state/peerforge-adverge-coding` (a packaged app "
                          "never needs sudo to write a task)"),
            ("References", "`references/` inside the install, read-only; your own shelf goes "
                           "where the state root is writable"),
            ("Provider records", "written by Settings -> Providers; secrets never enter git or the package"),
        ],
        "extra": [],
    },
    "job-search": {
        "package": "peerforge-job-search",
        "name": "PeerForge Job Search",
        "data": [
            ("Profile and CV", "Settings -> Profile, or `data/` if you run from a checkout"),
            ("Results and logs", "`results/`, `logs/` and `.cache/` under the install, made writable on install"),
            ("Provider records", "Settings -> Providers, stored beside the app"),
        ],
        "extra": [],
    },
    "supervisor-prep": {
        "package": "supervisor-prep",
        "name": "Supervisor Prep",
        "data": [
            ("Workspaces", "chosen in Mission Control; they live wherever you keep them"),
            ("Wiki and job records", "`data/` beside the app, created on first run"),
            ("Registries", "`data/registries/`, rebuilt with `scripts/script_registry.py`"),
        ],
        "extra": [],
    },
    "study-prep": {
        "package": "study-prep",
        "name": "Study Prep",
        "data": [
            ("Your question bank", "`~/.local/share/study-prep/seeds/ingestion/questions.json` (no sudo)"),
            ("Your coding problems", "`~/.local/share/study-prep/seeds/ingestion/coding_questions.json`"),
            ("Your wiki pages", "`~/.local/share/study-prep/exam-wiki/`"),
            ("An installed copy", "`/opt/study-prep/server/seeds/` - read-only; the package ships a small sample"),
        ],
        "extra": [
            "Nothing has to be run to load a bank you put there: the server seeds itself "
            "when the collection is empty, and a restart never wipes a bank you added.",
            "The full catalogue is a Release asset, not a git commit. Download it from "
            "the project's Release assets and extract it into the directory above - "
            "the app reads it on the next start. Maintainers build it from the source "
            "checkout with `scripts/build_data_pack.py` and publish it with the "
            "source-only `scripts/release_assets.sh <version>`; neither script ships "
            "in the package.",
        ],
    },
}

KEY_LINE = ("Provider keys: `~/.config/peerforge/secrets.env`, mode `0600`, outside every "
            "checkout; the installed service reads `/etc/peerforge/secrets.env` when it runs as "
            "its own user. A key already exported in the environment wins.")

RESEARCH_SPEC_DECK_SECTION = """## Default-enabled SpecDeck experimental evidence

SpecDeck is a default-enabled local service, not bundled in the package. After
installation the package's `peerforge-specdeck-provision.service` downloads and
verifies the pinned SpecDeck plugin, Node and scientific Python runtime into
read-only `/opt/specdeck`; `peerforge-specdeck.service` then keeps a warm MCP
child available to the workflow on loopback `127.0.0.1:8797`. The units are
enabled automatically and a failed/offline download is retried on the next boot
or with `sudo systemctl start peerforge-specdeck-provision.service`. The
Connections card and `GET /api/v3/specdeck/status` show readiness; they never
read spectra or call a model. System-service reports live under
`/var/lib/peerforge-specdeck`; user-run reports/sessions remain in
`${XDG_DATA_HOME:-~/.local/share}/SpecDeck2/`. Any MCP-capable harness can
still use the direct `/usr/bin/specdeck-mcp` command. The SpecDeck server makes
no model call, but a harness using it may send selected experimental data to its
configured provider, so follow institutional policy. See
`docs/SPEC_DECK_SERVICE.md`."""


def product_slug() -> str:
    """The repo this checkout is, by directory name."""
    return ROOT.parent.parent.name


def facts() -> dict:
    slug = product_slug()
    if slug not in PRODUCTS:
        raise SystemExit("setup_notes: unknown product %r" % slug)
    product = dict(PRODUCTS[slug])
    if slug == "peerforge-adverge-research":
        product["data"] = _research_data()
    return product


def render() -> str:
    product = facts()
    lines = [
        "# Setup notes",
        "",
        "**%s.** Read this once and keep the file: the desktop notification is a "
        "ping, not a record." % product["name"],
        "",
        "## Where your data goes",
        "",
    ]
    for label, where in product["data"]:
        lines.append("- **%s** - %s" % (label, where))
    if product["extra"]:
        lines.append("")
        for extra in product["extra"]:
            lines.append(extra)
    if product["package"] == "peerforge-adverge":
        lines += ["", RESEARCH_SPEC_DECK_SECTION]
    lines += [
        "",
        "## Keys",
        "",
        KEY_LINE,
        "",
        "## Nothing you add is uploaded",
        "",
        "These products run on this machine. Nothing under your home directory is "
        "committed, packaged or sent anywhere. `git status` in a checkout shows "
        "only tracked files; your data is ignored by path.",
        "",
        "## Where this text lives",
        "",
        "- the Guide page (Guide -> Setup notes) - selectable, printable, `Save as`",
        "- `docs/setup-notes.md` in the source tree",
        "- `/usr/share/doc/%s/setup-notes.txt` and `README.Debian`" % product["package"],
        "",
    ]
    return "\n".join(lines)


GUIDE_ANCHOR = "What your data is and where it goes"
GUIDE_BEGIN = "<!-- setup-notes:begin -->"
GUIDE_END = "<!-- setup-notes:end -->"


def _inline(text: str) -> str:
    """Minimal inline Markdown: `code` and **bold**, HTML-escaped first."""
    import html as _html
    import re
    out = _html.escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    return out


def html_section() -> str:
    product = facts()
    # A definition list is not rendered by the Markdown/PDF editions, and the
    # paths are the reason this section exists. A list survives every edition.
    rows = []
    for label, where in product["data"]:
        rows.append("<li><strong>%s</strong> - %s</li>" % (_inline(label), _inline(where)))
    extra = "".join("<p>%s</p>" % _inline(item) for item in product["extra"])
    return "\n".join([
        GUIDE_BEGIN,
        '<section class="card setup-notes" id="setup-notes">',
        '<h2>%s</h2>' % _inline(GUIDE_ANCHOR),
        '<p class="intro">%s</p>' % _inline("Keep this page. The desktop notification is a ping, not a record; "
                               "this section, docs/setup-notes.md and /usr/share/doc/%s/ are."
                               % product["package"]),
        "<ul class=\"where\">%s</ul>" % "".join(rows),
        extra,
        "<p>%s</p>" % _inline(KEY_LINE),
        "<p>%s</p>" % _inline("Nothing you add is uploaded: these products run on this machine, "
                               "and your data is ignored by path, not packaged."),
        "</section>",
        GUIDE_END,
    ])


def write_guide(root: Path) -> Path | None:
    guide = root / "docs" / "user-guide" / "index.html"
    if not guide.exists():
        return None
    html = guide.read_text(encoding="utf-8")
    block = html_section()
    # Strip any previous block first: an earlier insert may sit in the wrong
    # place, and re-inserting beside the markers would freeze that position.
    if GUIDE_BEGIN in html and GUIDE_END in html:
        head, rest = html.split(GUIDE_BEGIN, 1)
        _old, tail = rest.split(GUIDE_END, 1)
        html = head + tail
    anchor = "<footer" if "<footer" in html else "</main>"
    if anchor not in html:
        return guide
    html = html.replace(anchor, block + "\n" + anchor, 1)
    toc = '<a href="#setup-notes">%s</a>\n' % ("11 · " + GUIDE_ANCHOR)
    if 'href="#setup-notes"' not in html and "</nav>" in html:
        head, tail = html.split("</nav>", 1)
        html = head + toc + "</nav>" + tail
    guide.write_text(html, encoding="utf-8")
    return guide


def write_docs(root: Path) -> Path:
    path = root / "docs" / "setup-notes.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(), encoding="utf-8")
    write_guide(root)
    return path


def write_deb_docs(dest: Path) -> list[Path]:
    """Write the two files dpkg ships under /usr/share/doc/<pkg>/."""
    dest.mkdir(parents=True, exist_ok=True)
    text = render()
    readme = (
        "README.Debian for %s\n\n"
        "The file `setup-notes.txt` beside this one is the instruction sheet.\n"
        "It is generated by `scripts/setup_notes.py` in the source tree, and the\n"
        "same text is in the Guide page. It is safe to copy, print or move.\n\n"
        "Nothing under your home directory is packaged: the build refuses to\n"
        "ship operator data, and `scripts/check_tracked_data.py` refuses to\n"
        "commit it.\n\n"
        "-- %s\n" % (facts()["package"], facts()["name"])
    )
    a = dest / "README.Debian"
    b = dest / "setup-notes.txt"
    a.write_text(readme, encoding="utf-8")
    b.write_text(text, encoding="utf-8")
    return [a, b]


def check() -> int:
    """Fail when docs/setup-notes.md or the Guide copy has drifted."""
    expected = render()
    path = DOCS / "setup-notes.md"
    if not path.exists():
        print("setup_notes: docs/setup-notes.md is missing; run --write", file=sys.stderr)
        return 1
    if path.read_text(encoding="utf-8") != expected:
        print("setup_notes: docs/setup-notes.md has drifted; run --write", file=sys.stderr)
        return 1
    guide = DOCS / "user-guide" / "index.html"
    if guide.exists():
        html = guide.read_text(encoding="utf-8")
        if GUIDE_BEGIN not in html or GUIDE_END not in html:
            print("setup_notes: the Guide has no setup-notes section", file=sys.stderr)
            return 1
        head, rest = html.split(GUIDE_BEGIN, 1)
        _old, tail = rest.split(GUIDE_END, 1)
        if head + html_section() + tail != html:
            print("setup_notes: the Guide's setup-notes section has drifted; run --write",
                  file=sys.stderr)
            return 1
    print("setup_notes: clean")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write docs/setup-notes.md")
    parser.add_argument("--write-deb", metavar="DIR",
                        help="write README.Debian and setup-notes.txt into DIR")
    parser.add_argument("--check", action="store_true", help="fail when a copy drifted")
    parser.add_argument("--json", action="store_true", help="print the text as JSON")
    args = parser.parse_args(argv)
    if args.write:
        print(write_docs(ROOT))
        return 0
    if args.write_deb:
        for path in write_deb_docs(Path(args.write_deb)):
            print(path)
        return 0
    if args.check:
        return check()
    text = render()
    if args.json:
        print(json.dumps({"product": facts()["package"], "text": text}))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
