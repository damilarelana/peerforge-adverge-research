"""Document decomposition for citation auditing and dataset curation.

Stdlib plus optional PyMuPDF (``fitz``) / ``pdftotext`` for PDFs, and zip/XML
for DOCX/XLSX. Nothing here calls a model or network. Page/offset coordinates
are kept so later stages can attach deterministic provenance.
"""
from __future__ import annotations

import csv
import io
import re
import shutil
import subprocess
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".text", ".csv", ".tsv"}
TABULAR_SUFFIXES = {".csv", ".tsv", ".xlsx"}
REFERENCE_HEADING = re.compile(
    r"(?im)^[ \t]*(?:#{1,6}[ \t]*)?"
    r"(?:references|bibliography|works[ \t]+cited|reference[ \t]+list|"
    r"cited[ \t]+literature)[ \t]*:?[ \t]*$")
_MD_HEADING_LINE = re.compile(r"^\s{0,3}#{1,6}\s+\S")
HEADING_NAMES = {
    "abstract", "summary", "introduction", "background", "related work",
    "materials and methods", "methods", "methodology", "experimental setup",
    "experiments", "results", "results and discussion", "discussion",
    "conclusion", "conclusions", "limitations", "future work", "references",
    "bibliography", "acknowledgements", "acknowledgments", "appendix",
    "supplementary information", "data availability", "code availability",
}
SKIP_SECTIONS = {"references", "bibliography", "works cited", "reference list"}
SENTENCE_ABBREVIATIONS = {
    "al", "e.g", "i.e", "fig", "figs", "eq", "eqs", "vs", "dr", "prof",
    "mr", "mrs", "ms", "no", "vol", "pp", "p", "ca", "approx", "et",
}
DOI_RE = re.compile(r"(?i)(?<![A-Za-z0-9])(10\.\d{4,9}/[^\s\]\)>,;\"']+)")
ARXIV_RE = re.compile(r"(?i)arxiv[:\s]*(\d{4}\.\d{4,5})(?:v\d+)?")
URL_RE = re.compile(r"https?://[^\s\]\)>,;\"']+")


# ---------------------------------------------------------------------------
# Binary/document readers
# ---------------------------------------------------------------------------

def _pdf_document(path: Path) -> Dict[str, Any]:
    pages: List[Dict[str, Any]] = []
    title = ""
    try:
        import fitz  # type: ignore
    except Exception:  # pragma: no cover - fallback depends on host binary
        fitz = None
    if fitz is not None:
        try:
            document = fitz.open(str(path))
            try:
                title = str((document.metadata or {}).get("title") or "")
                for index, page in enumerate(document, start=1):
                    text = page.get_text("text") or ""
                    blocks = []
                    try:
                        for block in page.get_text("blocks") or []:
                            if len(block) >= 5 and str(block[6] if len(block) > 6 else 0) in ("0", ""):
                                value = str(block[4] or "").strip()
                                if value:
                                    blocks.append(value)
                    except Exception:
                        blocks = []
                    links = []
                    try:
                        for link in page.get_links() or []:
                            uri = str((link or {}).get("uri") or "").strip()
                            if uri:
                                links.append(uri)
                    except Exception:
                        links = []
                    pages.append({"page": index, "text": text, "blocks": blocks,
                                  "links": links})
            finally:
                document.close()
            if pages:
                return {"name": path.name, "kind": "pdf", "pages": pages,
                        "title": title, "path": str(path)}
        except Exception:
            pass
    # Fallback: pdftotext when PyMuPDF is unavailable; one page, no blocks/links.
    executable = shutil.which("pdftotext")
    if executable:
        try:
            proc = subprocess.run(
                [executable, "-layout", "-nopgbrk", str(path), "-"],
                capture_output=True, timeout=30, check=False)
            text = proc.stdout.decode("utf-8", "replace").strip()
            if text:
                return {"name": path.name, "kind": "pdf", "pages": [
                    {"page": 1, "text": text, "blocks": [], "links": []}],
                    "title": title, "path": str(path)}
        except (OSError, subprocess.SubprocessError):
            pass
    return {"name": path.name, "kind": "pdf", "pages": [], "title": title,
            "path": str(path), "unreadable": "could not extract text"}


def _docx_text(path: Path) -> str:
    """Extract paragraphs/tables text from a DOCX zip (stdlib only)."""
    chunks: List[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        root = ET.fromstring(xml)
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for para in root.iter(ns + "p"):
            parts = [node.text or "" for node in para.iter(ns + "t")]
            line = "".join(parts).strip()
            if line:
                chunks.append(line)
    except Exception:
        return ""
    return "\n".join(chunks)


def load_document(path: Path | str) -> Dict[str, Any]:
    """Load a PDF, DOCX or text/markdown file into page records."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _pdf_document(path)
    if suffix == ".docx":
        text = _docx_text(path)
        return {"name": path.name, "kind": "docx", "title": "",
                "pages": [{"page": 1, "text": text, "blocks": [b.strip() for b in text.split("\n\n") if b.strip()],
                           "links": []}], "path": str(path),
                **({} if text else {"unreadable": "no readable text in DOCX"})}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"name": path.name, "kind": "text", "title": "", "pages": [],
                "path": str(path), "unreadable": "could not read: %s" % exc}
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    links = URL_RE.findall(text)
    return {"name": path.name, "kind": "text", "title": "",
            "pages": [{"page": 1, "text": text, "blocks": blocks, "links": links}],
            "path": str(path)}


def text_document(text: str, name: str = "input.md") -> Dict[str, Any]:
    """Build the same page shape for pasted text without touching the filesystem."""
    text = str(text or "")
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    return {"name": name, "kind": "text", "title": "",
            "pages": [{"page": 1, "text": text, "blocks": blocks,
                       "links": URL_RE.findall(text)}], "path": ""}


def flatten_document(document: Mapping[str, Any]) -> Tuple[str, List[Tuple[int, int, int]]]:
    """Return (full text, [(start, end, page_number)])."""
    pieces: List[str] = []
    ranges: List[Tuple[int, int, int]] = []
    cursor = 0
    for page in document.get("pages") or []:
        number = int(page.get("page") or len(ranges) + 1)
        text = str(page.get("text") or "")
        if pieces:
            pieces.append("\n")
            cursor += 1
        start = cursor
        pieces.append(text)
        cursor += len(text)
        ranges.append((start, cursor, number))
    return "".join(pieces), ranges


def page_for_offset(ranges: Sequence[Tuple[int, int, int]], offset: int) -> Optional[int]:
    for start, end, page in ranges:
        if start <= offset <= end:
            return page
    if ranges:
        return ranges[-1][2] if offset > ranges[-1][1] else ranges[0][2]
    return None


def document_links(document: Mapping[str, Any]) -> List[str]:
    out: List[str] = []
    for page in document.get("pages") or []:
        for link in page.get("links") or []:
            value = str(link or "").strip()
            if value and value not in out:
                out.append(value)
    return out


# ---------------------------------------------------------------------------
# References and citation contexts
# ---------------------------------------------------------------------------

def _page_of_match(full_text: str, ranges: Sequence[Tuple[int, int, int]],
                   needle: str, start_hint: int = 0) -> Optional[int]:
    if not needle:
        return None
    offset = full_text.find(needle, max(0, start_hint))
    if offset < 0:
        offset = full_text.find(needle)
    return page_for_offset(ranges, offset) if offset >= 0 else None


def _cut_reference_block(text: str) -> str:
    """Stop a Markdown reference block at the next heading line."""
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if index == 0:
            continue
        if _MD_HEADING_LINE.match(line):
            return "".join(lines[:index])
    return text


def _reference_section(full_text: str) -> Tuple[str, Optional[int]]:
    matches = list(REFERENCE_HEADING.finditer(full_text))
    for match in reversed(matches):
        # Take the last real references heading; ignore a heading with nothing after.
        tail = _cut_reference_block(full_text[match.end():])
        if tail.strip():
            return tail, match.start()
    # Standalone bibliography without a heading: numbered entries or lines with DOI/year.
    lines = full_text.splitlines(keepends=True)
    numbered = [i for i, line in enumerate(lines)
                if re.match(r"^\s*\[?\d+\]?[.)]?\s+\S", line)]
    if len(numbered) >= 2:
        start = sum(len(line) for line in lines[:numbered[0]])
        return full_text[start:], start
    if len(re.findall(r"https?://|10\.\d{4,9}/|arXiv:", full_text, re.I)) >= 2 and \
            not re.search(r"\[[0-9]+\]", full_text[:500]):
        return full_text, 0
    return "", None


def _clean_line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _split_reference_entries(reference_text: str) -> List[Tuple[str, int]]:
    """Return [(raw_entry, relative_offset)] preserving ordering."""
    lines = reference_text.splitlines(keepends=True)
    if not lines:
        return []
    entries: List[Tuple[str, int]] = []
    numbered = re.compile(r"^\s*(?:\[(\d+)\]|(\d+)[.)])\s+(?=\S)")
    if any(numbered.match(line) for line in lines):
        current: List[str] = []
        current_start = 0
        cursor = 0
        current_number: Optional[str] = None
        for line in lines:
            if _MD_HEADING_LINE.match(line) and (current or entries):
                break
            match = numbered.match(line)
            if match:
                if current:
                    entries.append(("".join(current).strip(), current_start))
                    current = []
                current_start = cursor
                current_number = match.group(1) or match.group(2)
                comment = line.strip()
                if match.group(1):
                    comment = "[" + current_number + "] " + line[match.end():].strip()
                current = [comment + "\n"]
            elif line.strip():
                if not current:
                    current_start = cursor
                current.append(line)
            cursor += len(line)
        if current:
            entries.append(("".join(current).strip(), current_start))
        return [(raw, offset) for raw, offset in entries if raw]
    chunks: List[Tuple[str, int]] = []
    cursor = 0
    buffer: List[str] = []
    buffer_start = 0
    for line in lines:
        if _MD_HEADING_LINE.match(line) and (chunks or buffer):
            break
        if line.strip():
            if not buffer:
                buffer_start = cursor
            buffer.append(line)
        elif buffer:
            chunks.append(("".join(buffer).strip(), buffer_start))
            buffer = []
        cursor += len(line)
    if buffer:
        chunks.append(("".join(buffer).strip(), buffer_start))
    if len(chunks) == 1 and len(lines) >= 2:
        # One long block with one entry per line.
        line_entries = [(line.strip(), sum(len(x) for x in lines[:i]))
                        for i, line in enumerate(lines) if line.strip()]
        if sum(1 for raw, _ in line_entries if re.search(r"\b(19|20)\d{2}\b", raw)) >= 2:
            return line_entries
    return chunks


_INITIALS_TOKEN_RE = re.compile(r"^(?:[A-Z]\.?){1,4}$")
_SURNAME_WORD = r"[^\W\d_][\w'\-]*"


def _authors_before(prefix: str) -> List[str]:
    text = _clean_line(prefix)
    text = re.sub(r"^\[?\d+\]?[.)]?\s*", "", text)
    text = text.replace("&", " and ")
    text = re.sub(r"\bet\s+al\.?", "", text, flags=re.I)
    # Split "Jumper, J., Evans, R., and Pritzel, A." into author chunks.
    # Surname words are Unicode-aware so "Navarro-Vázquez" is not truncated at
    # the accented vowel, and trailing initials without a comma ("Boiko D.A.",
    # "Wang Q.") are separated from the surname instead of becoming part of it.
    parts: List[str] = []
    for segment in re.split(r";|\band\b|,\s*and\b", text):
        segment = segment.strip(" ,")
        if not segment:
            continue
        chunks = re.findall(
            r"(" + _SURNAME_WORD + r")"
            r"(?:\s+((?:[A-Z]\.\s*)+|[A-Z]{1,4})(?=[\s,.]|$))?"
            r"(?:,\s*((?:[A-Z]\.\s*)+))?", segment)
        for surname, space_initials, comma_initials in chunks:
            surname = surname.strip()
            initials = (comma_initials or space_initials or "").strip()
            if initials:
                parts.append("%s, %s" % (surname, initials))
                continue
            tokens = [token for token in surname.split() if token]
            while tokens and _INITIALS_TOKEN_RE.match(tokens[-1]):
                tokens.pop()
            if tokens:
                parts.append(" ".join(tokens))
        if not chunks:
            parts.extend(piece.strip(" ,") for piece in re.split(r",\s*(?=[A-Z])", segment)
                         if piece.strip(" ,"))
    clean: List[str] = []
    for part in parts:
        part = re.sub(r"\s+", " ", part).strip(" ,.")
        if part and part.lower() not in {"et al", "al"} and part not in clean:
            clean.append(part)
    return clean[:50]


DOI_LABEL_RE = re.compile(r"(?i)(?<![a-z0-9])doi\s*:?\s*(?=$|[.,;:)])")
_ANNOTATION_RE = re.compile(
    r"(?i)\b(?:(?:doi|metadata|volume|pages)[\s:/,&-]*"
    r"(?:(?:doi|metadata|volume|pages)\b[\s:/,&-]*)?)?"
    r"(?:unverified|not\s+verified|unconfirm(?:ed)?|no\s+doi)\b")


def _strip_identifiers(text: str) -> str:
    text = re.sub(r"\[[^\]]*\]\([^)]*\)", "", text)
    text = URL_RE.sub("", text)
    text = DOI_RE.sub("", text)
    text = _ANNOTATION_RE.sub("", text)
    text = DOI_LABEL_RE.sub("", text)
    text = ARXIV_RE.sub("", text)
    text = re.sub(r"\(\s*\)", "", text)
    return _clean_line(text).strip(" .,;:")


def parse_reference_entry(raw: str, index: int, *, page: Optional[int] = None) -> Dict[str, Any]:
    """Parse one bibliography entry into the extraction schema."""
    original = str(raw or "").strip()
    text = _clean_line(original)
    number_match = re.match(r"^\s*\[(\d+)\]\s*", text)
    number = int(number_match.group(1)) if number_match else index
    body = re.sub(r"^\s*(?:\[\d+\]|\d+[.)])\s*", "", text)
    dois = [m.group(1).rstrip(".,;") for m in DOI_RE.finditer(original)]
    arxiv = [m.group(1) for m in ARXIV_RE.finditer(original)]
    urls = [u.rstrip(".,;") for u in URL_RE.findall(original)]
    for doi in dois:
        url = "https://doi.org/" + doi
        if url not in urls:
            urls.append(url)
    if arxiv:
        for ident in arxiv:
            url = "https://arxiv.org/abs/" + ident
            if url not in urls:
                urls.append(url)
    doi = dois[0] if dois else ""
    year: Optional[int] = None
    paren_year = re.search(r"\((19\d{2}|20\d{2})[a-z]?\)", body)
    if paren_year:
        year = int(paren_year.group(1))
    else:
        any_year = re.search(r"\b(19\d{2}|20\d{2})\b", body)
        if any_year:
            year = int(any_year.group(1))
    authors: List[str] = []
    rest = body
    if paren_year:
        before_raw = body[:paren_year.start()]
        after_raw = body[paren_year.end():]
        before = _strip_identifiers(before_raw).strip(" .,;:")
        after = _strip_identifiers(after_raw).strip(" .,;:()")
        front_author_list = not re.search(r"[A-Za-z]{4,}\.\s+", before)
        if front_author_list:
            authors = _authors_before(before_raw)
            rest = after_raw.strip(" .")
        else:
            # Year appears after the title: "Journal (Year) 12:34-56",
            # "Journal 12, 34-56 (Year)" or "Journal 12:34-56".
            chunks = [chunk.strip(" .,") for chunk in
                      re.split(r"\.\s+(?=[A-Z0-9\"'(])", before) if chunk.strip(" .,")]
            if len(chunks) >= 2:
                authors = _authors_before(chunks[0])
                title_part = chunks[1]
                remainder_part = ". ".join(chunks[2:])
                if after:
                    remainder_part = (remainder_part + " " + after).strip()
                rest = (title_part + ". " + remainder_part).strip(" .")
            else:
                authors = _authors_before(before)
                rest = after_raw.strip(" .")
    else:
        # Year may follow an unparenthesized author list.
        author_year = re.search(r"^(.{2,180}?)\s+(19\d{2}|20\d{2})\b[.]?\s*(.+)$", body)
        if author_year and re.search(r"[A-Z][a-z]", author_year.group(1)):
            authors = _authors_before(author_year.group(1))
            year = int(author_year.group(2))
            rest = author_year.group(3).strip(" .")
    if not rest:
        rest = body
    rest_clean = _strip_identifiers(rest)
    # Title is the first sentence-like chunk after the year/authors.
    chunks = [chunk.strip(" .") for chunk in re.split(r"\.\s+(?=[A-Z0-9\"'(])", rest_clean) if chunk.strip(" .")]
    title = chunks[0] if chunks else ""
    remainder = ". ".join(chunks[1:]) if len(chunks) > 1 else ""
    if not title:
        title = _strip_identifiers(body)
    if title and not remainder and ". " in title and len(title) > 120:
        first, tail = title.split(". ", 1)
        title, remainder = first, tail
    venue = ""
    volume = ""
    pages = ""
    venue_clean = _clean_line(remainder).strip(" .;,")
    # `*Nature*, 596, 583-589.` or `Nature, 596(1), 1-2.` or `Nature 596, 583-589`.
    venue_parts = [part.strip(" .*") for part in re.split(r",\s*", venue_clean) if part.strip(" .*")]
    if venue_parts:
        venue = venue_parts[0]
        tail_parts = list(venue_parts[1:])
        inline_volume = re.match(r"^(.*\S)\s+(\d+[A-Za-z]?)(?::\s*(\S.*))?$", venue)
        if inline_volume and (tail_parts or inline_volume.group(3)):
            venue = inline_volume.group(1).strip(" .*")
            volume = inline_volume.group(2)
            if inline_volume.group(3):
                pages = inline_volume.group(3).strip(" .")
        if tail_parts:
            volume_match = re.match(r"^(\d+[A-Za-z]?)(?:\s*\([^)]*\))?$", tail_parts[0])
            if not volume and volume_match:
                volume = volume_match.group(1)
                tail_parts = tail_parts[1:]
            if tail_parts:
                pages = tail_parts[0]
    if venue.lower() in ("n/a", "na", "none"):
        venue = ""
    if not venue and re.search(r"arxiv", remainder, re.I):
        venue = "arXiv"
    if not venue and len(chunks) > 1:
        venue = chunks[1].strip(" *")
    resource_type = "paper"
    if not title:
        resource_type = "other"
    elif not doi and not arxiv:
        # Classify non-paper resources only from the venue or URLs: ordinary
        # article titles routinely contain words such as "database" or "dataset".
        evidence = (venue + " " + " ".join(urls)).lower()
        if re.search(r"\b(dataset|data set|figshare|zenodo|dryad|dataverse|osf\.io)\b", evidence):
            resource_type = "dataset"
        elif (re.search(r"\b(github|gitlab|software package|software release|source code|"
                        r"pypi|npm package|cran|bioconductor)\b", evidence)
              or any(re.search(r"(github\.com|gitlab\.com|pypi\.org|npmjs\.com|readthedocs\.io)",
                               url or "", re.I) for url in urls)):
            resource_type = "software"
        elif re.search(r"\b(blog|blog post|website|web page|webpage|documentation|manual|"
                       r"readme|wiki)\b", evidence):
            resource_type = "blog" if re.search(r"\b(blog|blog post)\b", evidence) else "other"
    if arxiv and not doi:
        resource_type = "preprint"
    return {
        "id": "ref-%d" % number,
        "number": number,
        "raw": original,
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "volume": volume,
        "pages": pages,
        "doi": doi,
        "arxiv": arxiv[0] if arxiv else "",
        "urls": urls,
        "resource_type": resource_type,
        "page": page,
    }


def parse_references(document: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], Optional[int], str]:
    """Return (references, reference_section_offset, full_text)."""
    full_text, ranges = flatten_document(document)
    ref_text, ref_start = _reference_section(full_text)
    if not ref_text:
        return [], None, full_text
    entries = _split_reference_entries(ref_text)
    references: List[Dict[str, Any]] = []
    for index, (raw, relative) in enumerate(entries, start=1):
        page = page_for_offset(ranges, (ref_start or 0) + relative)
        parsed = parse_reference_entry(raw, index, page=page)
        # Attach links embedded in the page annotation when the text has no URL/DOI.
        if not parsed["urls"] and page is not None:
            for page_row in document.get("pages") or []:
                if int(page_row.get("page") or 0) == page:
                    parsed["urls"] = list(page_row.get("links") or [])[:8]
                    break
        references.append(parsed)
    # Stable order by number/id; duplicate numbers (rare) get a suffix.
    seen = set()
    for ref in references:
        base = ref["id"]
        suffix = 2
        while ref["id"] in seen:
            ref["id"] = "%s-%d" % (base, suffix)
            suffix += 1
        seen.add(ref["id"])
    return references, ref_start, full_text


# ---------------------------------------------------------------------------
# In-text citation contexts
# ---------------------------------------------------------------------------

def _sentence_offsets(text: str, base: int = 0) -> List[Tuple[int, int]]:
    """Split prose into sentence (start, end) offsets without losing spans."""
    spans: List[Tuple[int, int]] = []
    start = 0
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in ".!?":
            boundary = index + 1
            # Skip closing quotes/brackets after punctuation.
            while boundary < length and text[boundary] in "\"')]":
                boundary += 1
            if boundary >= length or text[boundary].isspace():
                prev_word_match = re.search(r"([A-Za-z][A-Za-z.]*)$", text[start:index])
                prev_word = (prev_word_match.group(1) if prev_word_match else "").lower()
                next_pos = boundary
                while next_pos < length and text[next_pos].isspace():
                    next_pos += 1
                next_char = text[next_pos] if next_pos < length else ""
                if prev_word not in SENTENCE_ABBREVIATIONS and (
                        next_char == "" or next_char.isupper() or next_char.isdigit()
                        or next_char in "(\"'"):
                    piece = text[start:boundary].strip()
                    if piece:
                        lead = len(text[start:boundary]) - len(text[start:boundary].lstrip())
                        spans.append((base + start + lead,
                                      base + start + lead + len(piece)))
                    start = boundary
        index += 1
    tail = text[start:].strip()
    if tail:
        lead = len(text[start:]) - len(text[start:].lstrip())
        spans.append((base + start + lead, base + start + lead + len(tail)))
    return spans


def _surname(name: str) -> str:
    text = _clean_line(name)
    if "," in text:
        return text.split(",", 1)[0].strip(" .")
    parts = [part for part in re.split(r"\s+", text) if part]
    while parts and (parts[-1].lower() in ("et", "al", "al.")
                     or _INITIALS_TOKEN_RE.match(parts[-1])):
        parts.pop()
    return parts[-1].strip(" .") if parts else ""


def _reference_number_map(references: Sequence[Mapping[str, Any]]) -> Dict[int, Mapping[str, Any]]:
    out: Dict[int, Mapping[str, Any]] = {}
    for index, ref in enumerate(references, start=1):
        number = ref.get("number")
        if isinstance(number, int) and number > 0:
            out.setdefault(number, ref)
        out.setdefault(index, ref)
    return out


def _expand_bracket_numbers(body: str) -> List[int]:
    numbers: List[int] = []
    for piece in re.split(r"[,;]", body):
        piece = piece.strip()
        if not piece:
            continue
        range_match = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", piece)
        if range_match:
            left, right = int(range_match.group(1)), int(range_match.group(2))
            if 0 < left <= right <= 200:
                numbers.extend(range(left, right + 1))
            continue
        if piece.isdigit():
            value = int(piece)
            if 0 < value <= 500:
                numbers.append(value)
    return numbers


def _match_author_year(sentence: str, references: Sequence[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    matched: List[Mapping[str, Any]] = []
    # Parenthetical or narrative citations: "(Smith et al., 2024)" / "Smith (2024)".
    pattern = re.compile(
        r"\b([A-Z][A-Za-z'\-]+)(?:\s+et\s+al\.?)?"
        r"(?:\s*(?:,|and|&)\s*[A-Z][A-Za-z'\-]+)*"
        r"\s*(?:\((\d{4})[a-z]?\)|,\s*(\d{4})[a-z]?)\b")
    for match in pattern.finditer(sentence):
        surname = match.group(1)
        year = int(match.group(2) or match.group(3))
        for ref in references:
            if ref.get("year") != year:
                continue
            surnames = [_surname(author).lower() for author in (ref.get("authors") or [])]
            if any(name and name == surname.lower() for name in surnames):
                if ref not in matched:
                    matched.append(ref)
                break
    return matched


def _attribution_flags(sentence: str, marker_text: str, claim_text: str) -> Tuple[bool, bool, str]:
    low = sentence.lower().strip()
    meta_only = bool(re.match(
        r"^(?:see|for example|for a review|as reviewed|reviewed in|background|"
        r"further reading|discussed in)\b", low))
    ambiguous_cues = ("reviewed in", "for a review", "further reading",
                      "see also", "as summarized", "as summarised")
    if meta_only or any(cue in low for cue in ambiguous_cues):
        return False, False, "meta/background citation heuristic"
    words = [word for word in re.findall(r"[A-Za-z0-9]+", claim_text) if len(word) > 2]
    if len(words) < 3:
        return False, False, "too short to verify as a factual claim"
    if len(claim_text.strip()) > 3 and claim_text.strip().endswith("?"):
        return True, True, "question form still carries the cited assertion"
    return True, True, "attributed assertion heuristic"


def parse_claims(document: Mapping[str, Any],
                 references: Sequence[Mapping[str, Any]],
                 ref_start: Optional[int] = None) -> List[Dict[str, Any]]:
    """Extract in-text citation contexts and attach attributed claims."""
    full_text, ranges = flatten_document(document)
    if not references:
        return []
    end = ref_start if ref_start is not None else len(full_text)
    body = full_text[:end]
    # Blank out Markdown headings without changing character offsets.
    body = re.sub(r"(?m)^[ \t]*#{1,6}[^\n]*$", lambda match: " " * len(match.group(0)), body)
    raw_spans = _sentence_offsets(body)
    by_number = _reference_number_map(references)
    sentences: List[Tuple[int, int, str]] = [
        (start, stop, body[start:stop]) for start, stop in raw_spans
    ]
    claims: List[Dict[str, Any]] = []
    counter = 0
    last_sentence = ""
    for start, stop, sentence in sentences:
        found: List[Tuple[Mapping[str, Any], str]] = []
        for match in re.finditer(r"\[([0-9][0-9,\s\-–]*)\]", sentence):
            for number in _expand_bracket_numbers(match.group(1)):
                ref = by_number.get(number)
                if ref is not None:
                    found.append((ref, match.group(0)))
        # Author-year markers only when the sentence has no bracket numeric marker.
        if not found:
            for ref in _match_author_year(sentence, references):
                first_surname = _surname((ref.get("authors") or [""])[0])
                marker_match = re.search(
                    r"\b" + re.escape(first_surname)
                    + r".{0,80}?(?:\(?(19\d{2}|20\d{2})\)?)", sentence)
                found.append((ref, marker_match.group(0) if marker_match else ""))
        # De-duplicate repeated citations of the same reference in one sentence.
        seen_refs = set()
        unique: List[Tuple[Mapping[str, Any], str]] = []
        for ref, marker in found:
            if ref.get("id") in seen_refs:
                continue
            seen_refs.add(ref.get("id"))
            unique.append((ref, marker))
        for ref, marker in unique:
            counter += 1
            claim_text = re.sub(r"\[[0-9][0-9,\s\-–]*\]", " ", sentence)
            if marker and not marker.startswith("["):
                claim_text = re.sub(
                    r"\(?\b[A-Z][A-Za-z'\-]+(?:\s+et\s+al\.?)?"
                    r"(?:\s*(?:,|and|&)\s*[A-Z][A-Za-z'\-]+)*"
                    r"\s*,\s*(?:19|20)\d{2}[a-z]?\)?", " ", claim_text)
            claim_text = _clean_line(claim_text).strip(" .,;")
            if not claim_text:
                continue
            attributed, verifiable, reason = _attribution_flags(sentence, marker, claim_text)
            page = page_for_offset(ranges, start)
            claims.append({
                "id": "claim-%d" % counter,
                "ref_id": ref.get("id"),
                "citing_quote": _clean_line(sentence),
                "claim_text": claim_text,
                "general_context": _clean_line(last_sentence)[:400],
                "unambiguously_attributed": attributed,
                "directly_verifiable": verifiable,
                "attribution_reason": reason,
                "citing_span": [start, stop],
                "citing_page": page,
            })
        last_sentence = sentence
    return claims


# ---------------------------------------------------------------------------
# Hierarchical sentence index for a cited paper
# ---------------------------------------------------------------------------

def _heading_title(line: str) -> Optional[str]:
    stripped = line.strip()
    if not stripped or len(stripped) > 90:
        return None
    if stripped.startswith("#"):
        title = stripped.lstrip("#").strip()
        return title or None
    key = re.sub(r"^\d+(?:\.\d+)*\s+", "", stripped).strip(" :").lower()
    if key in HEADING_NAMES:
        return stripped.strip(" :")
    if (stripped.isupper() and 2 <= len(stripped.split()) <= 8
            and not stripped.endswith(".")):
        if re.search(r"[A-Z]", stripped) and not re.search(r"\d", stripped):
            return stripped.title()
    return None


def _paragraph_texts(document: Mapping[str, Any]) -> List[Tuple[str, Optional[int]]]:
    out: List[Tuple[str, Optional[int]]] = []
    for page in document.get("pages") or []:
        number = int(page.get("page") or 1)
        blocks = [str(block).strip() for block in (page.get("blocks") or []) if str(block).strip()]
        if blocks:
            for block in blocks:
                out.append((block, number))
        else:
            text = str(page.get("text") or "")
            for chunk in re.split(r"\n\s*\n", text):
                if chunk.strip():
                    out.append((chunk.strip(), number))
    return out


def index_document(document: Mapping[str, Any]) -> Dict[str, Any]:
    """Build a [section, paragraph, sentence] (1-based) index, omitting refs."""
    sections: List[Dict[str, Any]] = []
    current_section: Optional[Dict[str, Any]] = None
    paragraphs = _paragraph_texts(document)
    if not paragraphs:
        full_text, _ = flatten_document(document)
        if full_text.strip():
            paragraphs = [(full_text.strip(), 1)]
    for block, page in paragraphs:
        lines = block.splitlines()
        # Split a block at an internal heading line when possible.
        buffer: List[str] = []
        chunks: List[Tuple[Optional[str], str]] = []
        for line in lines:
            heading = _heading_title(line)
            if heading is not None:
                if buffer:
                    chunks.append((None, "\n".join(buffer).strip()))
                    buffer = []
                chunks.append((heading, ""))
            else:
                buffer.append(line)
        if buffer:
            chunks.append((None, "\n".join(buffer).strip()))
        for heading, para_text in chunks:
            if heading is not None:
                low = heading.lower()
                if low in SKIP_SECTIONS:
                    current_section = {"title": heading, "skipped": True}
                    continue
                current_section = {"title": heading, "index": len(sections) + 1,
                                   "paragraphs": []}
                sections.append(current_section)
                continue
            para_text = para_text.strip()
            if not para_text:
                continue
            if current_section is None or current_section.get("skipped"):
                if current_section is not None and current_section.get("skipped"):
                    continue
                current_section = {"title": "Body", "index": len(sections) + 1,
                                   "paragraphs": []}
                sections.append(current_section)
            sentences = []
            spans = _sentence_offsets(para_text)
            if not spans:
                sentences.append({"index": 1, "text": _clean_line(para_text)})
            else:
                for sentence_index, (start, stop) in enumerate(spans, start=1):
                    text = _clean_line(para_text[start:stop])
                    if text:
                        sentences.append({"index": sentence_index, "text": text})
            if not sentences:
                continue
            paragraph_index = len(current_section["paragraphs"]) + 1
            current_section["paragraphs"].append({
                "index": paragraph_index,
                "page": page,
                "text": _clean_line(para_text),
                "sentences": sentences,
            })
    clean_sections = [section for section in sections
                      if not section.get("skipped") and section.get("paragraphs")]
    for index, section in enumerate(clean_sections, start=1):
        section["index"] = index
    return {"document": document.get("name") or "", "title": document.get("title") or "",
            "sections": clean_sections}


def iter_index_sentences(index: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for section in index.get("sections") or []:
        sec_index = int(section.get("index") or 0)
        for paragraph in section.get("paragraphs") or []:
            para_index = int(paragraph.get("index") or 0)
            for sentence in paragraph.get("sentences") or []:
                rows.append({
                    "coords": [sec_index, para_index, int(sentence.get("index") or 0)],
                    "text": str(sentence.get("text") or ""),
                    "page": paragraph.get("page"),
                    "section": section.get("title") or "",
                })
    return rows


def resolve_coords(index: Mapping[str, Any], coords: Sequence[int]) -> Optional[str]:
    if not (isinstance(coords, Sequence) and len(coords) == 3):
        return None
    try:
        sec, para, sent = (int(item) for item in coords)
    except (TypeError, ValueError):
        return None
    for section in index.get("sections") or []:
        if int(section.get("index") or 0) != sec:
            continue
        for paragraph in section.get("paragraphs") or []:
            if int(paragraph.get("index") or 0) != para:
                continue
            for sentence in paragraph.get("sentences") or []:
                if int(sentence.get("index") or 0) == sent:
                    return str(sentence.get("text") or "")
    return None


# ---------------------------------------------------------------------------
# Tabular / spreadsheet readers for dataset curation
# ---------------------------------------------------------------------------

def _column_letter(number: int) -> str:
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def read_csv_source(path: Path | str, delimiter: Optional[str] = None) -> Dict[str, Any]:
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if delimiter is None:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [list(row) for row in reader]
    return {"name": path.name, "kind": "table", "sheets": [{
        "name": path.stem,
        "rows": rows,
        "cells": [{"row": r + 1, "column": c + 1, "cell": "%s%d" % (_column_letter(c + 1), r + 1),
                   "value": value}
                  for r, row in enumerate(rows) for c, value in enumerate(row)],
    }]}


def read_xlsx_source(path: Path | str) -> Dict[str, Any]:
    """Read XLSX sheets/cells without openpyxl (zipfile + ElementTree)."""
    path = Path(path)
    ns_main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    ns_rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    ns_pkg_rel = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    sheets: List[Dict[str, Any]] = []
    try:
        with zipfile.ZipFile(path) as archive:
            shared: List[str] = []
            if "xl/sharedStrings.xml" in archive.namelist():
                root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                for item in root.iter(ns_main + "si"):
                    shared.append("".join(node.text or "" for node in item.iter(ns_main + "t")))
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            targets = {rel.get("Id"): rel.get("Target") for rel in rels.iter(ns_pkg_rel + "Relationship")}
            for sheet in workbook.iter(ns_main + "sheet"):
                name = sheet.get("name") or "Sheet"
                rel_id = sheet.get(ns_rel + "id")
                target = targets.get(rel_id or "") or ""
                if not target:
                    continue
                member = target.lstrip("/")
                if not member.startswith("xl/"):
                    member = "xl/" + member
                if member not in archive.namelist():
                    continue
                sheet_root = ET.fromstring(archive.read(member))
                cells: List[Dict[str, Any]] = []
                rows_map: Dict[int, List[Tuple[int, str]]] = {}
                for cell in sheet_root.iter(ns_main + "c"):
                    ref = str(cell.get("r") or "")
                    match = re.match(r"^([A-Z]+)(\d+)$", ref)
                    if not match:
                        continue
                    column = 0
                    for ch in match.group(1):
                        column = column * 26 + (ord(ch) - 64)
                    row_number = int(match.group(2))
                    cell_type = cell.get("t") or ""
                    value_node = cell.find(ns_main + "v")
                    inline = cell.find(ns_main + "is")
                    value = ""
                    if cell_type == "inlineStr" and inline is not None:
                        value = "".join(node.text or "" for node in inline.iter(ns_main + "t"))
                    elif cell_type == "s" and value_node is not None:
                        try:
                            value = shared[int(value_node.text or "0")]
                        except (ValueError, IndexError):
                            value = ""
                    elif value_node is not None and value_node.text is not None:
                        value = value_node.text
                    cells.append({"row": row_number, "column": column, "cell": ref,
                                  "value": value})
                    rows_map.setdefault(row_number, []).append((column, value))
                rows: List[List[str]] = []
                if rows_map:
                    for row_number in sorted(rows_map):
                        max_col = max(col for col, _ in rows_map[row_number])
                        row = [""] * max_col
                        for col, value in rows_map[row_number]:
                            row[col - 1] = value
                        rows.append(row)
                sheets.append({"name": name, "rows": rows, "cells": cells})
    except Exception as exc:
        return {"name": path.name, "kind": "xlsx", "sheets": [],
                "unreadable": "could not read XLSX: %s" % exc}
    return {"name": path.name, "kind": "xlsx", "sheets": sheets}


def read_tabular_source(path: Path | str) -> Dict[str, Any]:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return read_xlsx_source(path)
    return read_csv_source(path)
