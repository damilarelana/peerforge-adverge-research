#!/usr/bin/env python3
"""Build the packaged user-guide editions: Markdown + print-quality PDF.

The narrative guide is authored as ``docs/user-guide/index.html``; the
generated reference is ``reference.html``.  This script does not invent prose:
it converts those two shipped pages, adds a cover and page numbers, and writes

    docs/user-guide/USER-GUIDE.md   Markdown edition of the narrative
    docs/user-guide/user-guide.pdf  cover + narrative + reference

Tooling (all free/open source, no network service):
  * Python 3.10+ and BeautifulSoup4 (HTML -> Markdown)
  * Playwright + Chromium (HTML -> PDF; ``playwright install chromium``)
  * PyMuPDF/fitz (merge, page numbers, PDF outline)

Usage:
    python3 scripts/user_guide_pdf.py
    python3 scripts/user_guide_pdf.py --check
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Iterable, Optional

ROOT = _repo_root(1)
GUIDE_DIR = ROOT / "development" / "code" / "docs" / "user-guide"
INDEX = GUIDE_DIR / "index.html"
REFERENCE = GUIDE_DIR / "reference.html"
OUT_MD = GUIDE_DIR / "USER-GUIDE.md"
OUT_PDF = GUIDE_DIR / "user-guide.pdf"


def _title() -> str:
    try:
        return json.loads((GUIDE_DIR / "features.json").read_text(encoding="utf-8"))["title"]
    except (OSError, ValueError, KeyError):
        return ROOT.name


def _version() -> str:
    for name in ("VERSION",):
        path = ROOT / name
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
    pyproject = ROOT / "pyproject.toml"
    if pyproject.is_file():
        match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
        if match:
            return match.group(1)
    package = ROOT / "package.json"
    if package.is_file():
        try:
            return json.loads(package.read_text(encoding="utf-8")).get("version", "")
        except ValueError:
            pass
    return ""


def _clean(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", str(text)).strip()


def _inline(node) -> str:
    """Render one DOM node as inline Markdown, preserving links and images."""
    from bs4 import NavigableString, Tag

    if isinstance(node, NavigableString):
        return str(node)
    if not isinstance(node, Tag):
        return ""
    name = node.name.lower()
    if name in {"script", "style", "svg", "button"}:
        return ""
    if "bubble" in (node.get("class") or []) or "target" in (node.get("class") or []):
        return ""
    if name == "img":
        alt = _clean(node.get("alt") or "screenshot")
        src = node.get("src") or ""
        return "![%s](%s)" % (alt, src) if src else ""
    if name == "br":
        return "\n"
    if name == "a":
        label = _clean("".join(_inline(child) for child in node.children))
        href = node.get("href") or ""
        return "[%s](%s)" % (label, href) if href else label
    if name in {"strong", "b"}:
        text = _clean("".join(_inline(child) for child in node.children))
        return "**%s**" % text if text else ""
    if name in {"em", "i"}:
        text = _clean("".join(_inline(child) for child in node.children))
        return "*%s*" % text if text else ""
    if name == "code":
        text = _clean("".join(_inline(child) for child in node.children))
        return "`%s`" % text if text else ""
    return "".join(_inline(child) for child in node.children)


def _text(node) -> str:
    return _clean(_inline(node)).replace(" \n", "\n").strip()


def _render_list(node, ordered: bool, out: list[str]) -> None:
    for index, item in enumerate(node.find_all("li", recursive=False), 1):
        text = _text(item)
        if not text:
            continue
        prefix = "%d." % index if ordered else "-"
        out.append("%s %s" % (prefix, text))
    out.append("")


def _render(node, out: list[str]) -> None:
    from bs4 import Tag

    if not isinstance(node, Tag):
        return
    name = node.name.lower()
    classes = set(node.get("class") or [])
    if name in {"script", "style", "svg", "button"} or "bubble" in classes or "target" in classes:
        return
    if name in {"h1", "h2", "h3", "h4"}:
        text = _text(node)
        if text:
            out.append("%s %s\n" % ("#" * int(name[1]), text))
        return
    if name == "p":
        text = _text(node)
        if text:
            if "meta" in classes:
                text = "*%s*" % text
            out.append(text + "\n")
        return
    if name in {"ol", "ul"}:
        _render_list(node, name == "ol", out)
        return
    if name == "li":
        text = _text(node)
        if text:
            out.append("- %s" % text)
        return
    if name == "figure":
        image = node.find("img")
        if image is not None:
            out.append(_inline(image) + "\n")
        for bubble in node.select(".bubble"):
            text = _clean(bubble.get_text(" ", strip=True))
            if text:
                out.append("- %s" % text)
        out.append("")
        return
    if name == "blockquote":
        text = _text(node)
        if text:
            out.extend("> " + line for line in text.splitlines())
            out.append("")
        return
    if name == "div" and ("note" in classes or "callout" in classes):
        text = _text(node)
        if text:
            out.extend("> " + line for line in text.splitlines())
            out.append("")
        return
    if name == "pre":
        text = node.get_text("\n", strip=False).strip("\n")
        if text:
            out.extend(["```", text, "```", ""])
        return
    if name == "nav":
        links = [a for a in node.find_all("a") if _text(a)]
        if links:
            out.append("## Contents\n")
            for link in links:
                out.append("- %s" % _inline(link))
            out.append("")
        return
    if name == "table":
        rows = []
        for tr in node.find_all("tr"):
            cells = [_text(cell) for cell in tr.find_all(["th", "td"])]
            if cells:
                rows.append("| " + " | ".join(cells) + " |")
        if rows:
            out.extend(rows)
            out.append("")
        return
    for child in node.children:
        _render(child, out)


def markdown_edition() -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(INDEX.read_text(encoding="utf-8"), "html.parser")
    for tag in soup.find_all(["script", "style", "svg"]):
        tag.decompose()
    out: list[str] = []
    _render(soup.body or soup, out)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    header = (
        "# %s — user guide (Markdown edition)\n\n"
        "This is the Markdown edition of `index.html`. It is generated by "
        "`scripts/user_guide_pdf.py`; the HTML remains the source of truth.\n\n"
        "Also available: [`REFERENCE.md`](REFERENCE.md) (generated CLI/API/UI "
        "reference), [`reference.html`](reference.html), and "
        "[`user-guide.pdf`](user-guide.pdf) (print edition).\n\n"
        "---\n\n" % _title()
    )
    return header + text


def _cover_html(title: str, version: str) -> str:
    built = dt.date.today().isoformat()
    subtitle = "User guide"
    version_line = ("Version %s" % version) if version else ""
    return """<!doctype html><html><head><meta charset="utf-8"><style>
@page { size: A4; margin: 0; }
html,body{margin:0;padding:0;background:#fff;color:#111;
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;}
.cover{height:297mm;box-sizing:border-box;padding:42mm 28mm 30mm;display:flex;flex-direction:column;}
.kicker{font-size:10pt;letter-spacing:.18em;text-transform:uppercase;color:#0b6bcb;font-weight:700;}
h1{font-size:34pt;line-height:1.08;margin:18mm 0 4mm;font-weight:750;letter-spacing:-.02em;}
.sub{font-size:18pt;color:#333;margin:0 0 22mm;}
.rule{height:2px;background:#0b6bcb;width:34mm;margin:0 0 18mm;}
.meta{font-size:10.5pt;color:#555;line-height:1.7;margin-top:auto;}
.meta b{color:#111;font-weight:600;}
.contents{margin-top:14mm;font-size:11pt;color:#333;}
.contents li{margin:2mm 0;}
</style></head><body><div class="cover">
<p class="kicker">PeerForge · local-first</p>
<h1>%(title)s</h1>
<p class="sub">%(subtitle)s</p>
<div class="rule"></div>
<div class="contents"><b>In this edition</b><ol>
<li>Narrative guide — the walkthrough, with screenshots</li>
<li>Generated reference — every CLI command, API route, UI destination,
AC mode and orchestration capability</li>
</ol></div>
<p class="meta"><b>%(title)s</b><br>%(version_line)s<br>Built %(built)s<br>
Generated from the shipped HTML; no model and no invented feature.</p>
</div></body></html>""" % {
        "title": _escape(title), "subtitle": subtitle,
        "version_line": _escape(version_line), "built": built,
    }


def _escape(value: str) -> str:
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


PRINT_CSS = """
@media print {
  html, body, .wrap, header, nav, main, section, article, .hero, .card, .note,
  .callout, .shot, figure, table { background:#fff !important; color:#111 !important; }
  *, *::before, *::after { color:#111 !important; text-shadow:none !important;
    box-shadow:none !important; }
  body { font-size: 10.5pt !important; line-height: 1.55 !important; }
  .wrap { max-width: none !important; margin: 0 !important; padding: 0 !important; }
  header, nav, .pf-skip, button, select { box-shadow:none !important; }
  a { color:#0b5cad !important; text-decoration:none !important; }
  h1,h2,h3 { color:#111 !important; break-after: avoid; }
  img { max-width:100% !important; height:auto !important; break-inside: avoid; }
  .card, section, figure, table, pre { break-inside: avoid; }
  .note, .callout, .hero, .card { border:1px solid #ccc !important; }
  .shot { display:block !important; width:100% !important; }
  .shot-media, .shot-media img { width:100% !important; }
  .shot-labels { position:static !important; display:block !important; }
  .bubble { position:static !important; display:block !important; width:auto !important;
    transform:none !important; margin:4px 0 0 !important; font-size:9pt !important;
    text-align:left !important; background:#fff !important; color:#111 !important;
    border:1px solid #ccc !important; border-left:3px solid #b91c1c !important; }
  .bubble b { color:#b91c1c !important; }
  .bubble::after { display:none !important; }
  .shot-media svg { display:none !important; }
  .pf-skip { display:none !important; }
}
"""


def _pdf_page(page, html_path: Path, out_path: Path) -> int:
    page.goto(html_path.as_uri(), wait_until="load")
    page.emulate_media(media="print")
    page.add_style_tag(content=PRINT_CSS)
    page.wait_for_timeout(250)
    page.pdf(path=str(out_path), format="A4", print_background=True,
             margin={"top": "16mm", "right": "15mm", "bottom": "16mm", "left": "15mm"})
    import fitz
    with fitz.open(str(out_path)) as doc:
        return doc.page_count


def _merge(parts: Iterable[Path], out_path: Path, title: str) -> None:
    import fitz

    target = fitz.open()
    marks: list[tuple[int, str]] = []
    for part in parts:
        with fitz.open(str(part)) as source:
            marks.append((target.page_count + 1, part.stem))
            target.insert_pdf(source)
    total = target.page_count
    for index, page in enumerate(target, 1):
        page.insert_text((page.rect.width - 42, page.rect.height - 18),
                         "%d / %d" % (index, total), fontsize=8,
                         color=(0.42, 0.42, 0.42))
    # A printed page keeps its links, and Chrome turns a relative `file:` href
    # into an absolute /Launch action — which embeds the builder's home path in
    # a shipped PDF. Drop those: the print edition is self-contained, and the
    # other edition sits beside the file for anyone who wants it.
    for page in target:
        for link in page.get_links():
            # The kind number for a file launch differs between PyMuPDF
            # releases; an absolute `file` is the fact that matters.
            location = str(link.get("file") or "")
            if location.startswith("/"):
                page.delete_link(link)
    target.set_metadata({"title": title + " — user guide", "author": "PeerForge",
                         "subject": "User guide, narrative and generated reference",
                         "creator": "scripts/user_guide_pdf.py"})
    target.set_toc([[1, "Cover", 1], [1, "Narrative guide", marks[1][0] if len(marks) > 1 else 2],
                    [1, "Generated reference", marks[2][0] if len(marks) > 2 else total]])
    target.save(str(out_path), garbage=3, deflate=True)
    target.close()


def build() -> None:
    for path in (INDEX, REFERENCE):
        if not path.is_file():
            raise SystemExit("missing guide source: %s" % path)
    markdown = markdown_edition()
    OUT_MD.write_text(markdown, encoding="utf-8")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("Playwright is required: pip install playwright && playwright install chromium") from exc
    try:
        import fitz  # noqa: F401
    except ImportError as exc:
        raise SystemExit("PyMuPDF is required: pip install pymupdf") from exc

    import tempfile
    with tempfile.TemporaryDirectory(prefix="pf-guide-") as tmp:
        tmp_path = Path(tmp)
        cover = tmp_path / "cover.html"
        cover.write_text(_cover_html(_title(), _version()), encoding="utf-8")
        with sync_playwright() as p:
            executable = (os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
                          or shutil.which("chromium") or shutil.which("chromium-browser")
                          or shutil.which("google-chrome"))
            launch = {"executable_path": executable} if executable else {}
            browser = p.chromium.launch(**launch)
            page = browser.new_page()
            _pdf_page(page, cover, tmp_path / "cover.pdf")
            _pdf_page(page, INDEX, tmp_path / "narrative.pdf")
            _pdf_page(page, REFERENCE, tmp_path / "reference.pdf")
            browser.close()
        _merge([tmp_path / "cover.pdf", tmp_path / "narrative.pdf",
                tmp_path / "reference.pdf"], OUT_PDF, _title())
    print("wrote %s (%d bytes), %s (%d bytes)" % (
        OUT_MD.relative_to(ROOT), OUT_MD.stat().st_size,
        OUT_PDF.relative_to(ROOT), OUT_PDF.stat().st_size))


def check() -> int:
    failures = []
    if not OUT_MD.is_file():
        failures.append("missing %s" % OUT_MD.relative_to(ROOT))
    else:
        expected = markdown_edition()
        if OUT_MD.read_text(encoding="utf-8") != expected:
            failures.append("drifted %s" % OUT_MD.relative_to(ROOT))
    if not OUT_PDF.is_file() or OUT_PDF.stat().st_size < 10_000:
        failures.append("missing or too-small %s" % OUT_PDF.relative_to(ROOT))
    else:
        # Two readers, one verdict. PyMuPDF parses the page tree and counts real
        # pages; when it is absent the structural reader below still proves the
        # file is a PDF whose page tree declares at least three pages. Neither is
        # a skip: an edition that cannot be opened and counted is a failure.
        try:
            import fitz
        except ImportError:
            fitz = None
        if fitz is not None:
            try:
                with fitz.open(str(OUT_PDF)) as doc:
                    if doc.page_count < 3:
                        failures.append("%s has only %d pages" % (OUT_PDF.relative_to(ROOT), doc.page_count))
            except Exception as exc:
                failures.append("%s is not a readable PDF: %s" % (OUT_PDF.relative_to(ROOT), exc))
        else:
            ok, reason = _pdf_structure(OUT_PDF)
            if not ok:
                failures.append("%s is not a usable PDF: %s" % (OUT_PDF.relative_to(ROOT), reason))
            else:
                print("NOTE %s checked structurally (%s); install pymupdf to parse it"
                      % (OUT_PDF.relative_to(ROOT), reason))
    for failure in failures:
        print("FAIL %s" % failure)
    return 1 if failures else 0


def _pdf_structure(path: Path) -> tuple[bool, str]:
    """A page-tree reading that needs no third-party module.

    Checks the two markers every PDF carries and the largest declared page-tree
    count. It is a structural check, not a render: it proves the edition is a PDF
    that declares at least three pages, and it cannot see whether those pages
    look right. That is why the PyMuPDF path is preferred when it is installed.
    """
    try:
        data = path.read_bytes()
    except OSError as exc:
        return False, "unreadable: %s" % exc
    if not data.startswith(b"%PDF-1."):
        return False, "no %PDF-1.x header"
    if not data.rstrip().endswith(b"%%EOF"):
        return False, "no %%EOF trailer"
    counts = [int(match) for match in re.findall(rb"/Count\s+(\d+)", data)]
    pages = max(counts) if counts else 0
    if pages < 3:
        return False, "page tree declares %d page(s)" % pages
    return True, "%d pages declared" % pages


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="verify the Markdown and PDF editions are current")
    args = parser.parse_args(argv)
    if args.check:
        return check()
    build()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
