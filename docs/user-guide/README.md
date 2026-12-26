# User guide: narrative, reference and download editions

The guide ships with the application and is linked from the app header as
**Guide**. Nothing has to be found under `/opt` or `/usr` by hand.

## What is in this directory

| File | Edition | Source |
|---|---|---|
| `index.html` | illustrated narrative tutorial | hand-authored; screenshots are from the running build |
| `reference.html` | generated reference | product source; no model writes a row |
| `REFERENCE.md` | generated reference, Markdown | same rows as `reference.html` |
| `USER-GUIDE.md` | narrative, Markdown | generated from `index.html` |
| `user-guide.pdf` | print edition | cover + narrative + generated reference |
| `<app>.1` | man page | generated from `features.json`; installed to `man1` |
| `features.json` | machine-readable feature/source/test ledger | generated |
| `sources.json` | extractor configuration and app-access contract | maintained by hand |
| `images/` | screenshots used by the narrative | hand-authored |

The HTML pages are the source of truth for the narrative. The Markdown and PDF
editions are derived; do not edit them by hand.

## In-app access

Every application serves the directory at:

```
/docs/user-guide/
```

The header link opens that page. The page links every other edition:

* `user-guide.pdf` — printable A4 edition
* `USER-GUIDE.md` — Markdown narrative
* `REFERENCE.md` — Markdown reference
* `reference.html` — generated HTML reference

The packaged `.deb` contains the same files under the application's install
prefix, but the in-app URL is the supported entry point.

## Tooling

All tools are free/open source; no hosted service, model or network call is
involved in generation:

| Tool | Used for | Required |
|---|---|---|
| Python 3.10+ | generator and checks | yes |
| BeautifulSoup4 | HTML → Markdown conversion | yes, for the Markdown edition |
| Playwright + Chromium | HTML → PDF | yes, for the PDF edition |
| PyMuPDF (`fitz`) | merge, page numbers and PDF outline | yes, for the PDF edition |
| pytest | the gate | yes |

No Pandoc, WeasyPrint, LibreOffice or paid PDF service is required. Chromium is
already the browser used for the manual UI QA, so the PDF path adds no second
rendering engine.

Install the two non-stdlib build dependencies in a virtual environment:

```bash
python3 -m pip install beautifulsoup4 playwright pymupdf
python3 -m playwright install chromium
```

## Regenerate and verify

```bash
# Source-backed reference: features.json, REFERENCE.md, reference.html
python3 scripts/user_guide_contract.py

# Download editions: USER-GUIDE.md, user-guide.pdf
python3 scripts/user_guide_pdf.py
python3 scripts/user_guide_man.py

# Gates: drift, missing source/test evidence, broken guide links, missing PDF
python3 scripts/user_guide_contract.py --check
python3 scripts/user_guide_pdf.py --check
python3 scripts/user_guide_man.py --check
python3 -m pytest tests/test_user_guide_contract.py -q
# Narrow layout: 375/768/1440, fail on page-level horizontal overflow
python3 scripts/qa_guide_breakpoints.py

```

`user-guide.pdf` is deterministic in content, not byte-for-byte: it carries a
build date and Chromium may embed timestamps. The gate therefore checks that
the Markdown is current and that the PDF is a readable document with a cover,
narrative and reference. The reference gate is byte-exact for
`features.json`, `REFERENCE.md` and `reference.html`.

## What the gate proves

* every generated reference row names an existing source file and test file;
* `index.html` links `reference.html`, `REFERENCE.md`, `USER-GUIDE.md` and
  `user-guide.pdf`;
* every guide image and in-page anchor resolves;
* the app source names `/docs/user-guide/` in both the server route and the
  navigation, so the header link cannot silently disappear;
* the Markdown edition is current and the PDF is present and readable.
