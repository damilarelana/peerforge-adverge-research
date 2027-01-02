# adverge/retrieval/binding.py
"""Deterministic claim→source binding (INV-5754, CHK-1196, CHK-1197).

No model call. A quotation is `entailed` only on an exact substring match; a
quantitative claim is `partial` only when the same number *and* the same unit
appear on a token boundary. Everything else is `unsupported`, which is
reported and struck through — never deleted.
"""
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .contract import SourceRecord

_QUOTE_RE = re.compile(r'"([^"]{8,})"|\u201c([^\u201d]{8,})\u201d')
_UNIT = r"(?:%|mg|mcg|g|kg|ml|l|mmol|h|hrs?|days?|weeks?|months?|years?)"
# The trailing `\b` of the draft could never follow a symbol unit: there is no
# word boundary between "%" and a space, so "reduced events by 26%" matched
# nothing and every percentage claim was silently unbound. `(?![\w])` keeps
# the "5 must not match 15" guard without requiring a word character after
# the unit.
_CLAIM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(" + _UNIT + r")(?![\w])",
                       re.IGNORECASE)
# A citation marker is an identifier or a URL. A `[n]` marker is resolved
# through the draft's own bibliography by the slop gate; here it is carried as
# the source so an unresolved `[n]` is reported by name (E47).
_MARKER_RE = re.compile(
    r"(doi:[^\s\]\)>,;\"']+|pmid:\d+|pmcid:(?:PMC)?\d+|trial:NCT\d{8}"
    r"|openalex:[A-Za-z0-9]+|https?://[^\s\]\)>,;\"']+|\[\d{1,3}\])")


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _extract_claims(sentence: str) -> List[Tuple[str, str]]:
    return [(m.group(1), m.group(2).lower()) for m in _CLAIM_RE.finditer(sentence)]


def _claim_in_text(number: str, unit: str, text: str) -> bool:
    """The same number *with the same unit*, on a token boundary.

    Substring matching made `5` match `15` and made `5 mg` match `5 %`, which
    is the unit-conversion failure E45 forbids. The boundary prevents the
    first; the captured unit prevents the second.
    """
    pattern = (r"(?<![\d.])" + re.escape(number) + r"\s*"
               + re.escape(unit) + r"(?![\w])")
    return re.search(pattern, text, re.IGNORECASE) is not None


@dataclass
class Binding:
    sentence: int
    claim: str
    source: str
    section: str
    span: List[int]
    support: str  # entailed | partial | unsupported

    def as_dict(self) -> Dict:
        return {"sentence": self.sentence, "claim": self.claim,
                "source": self.source, "section": self.section,
                "span": list(self.span), "support": self.support}


def _extract_quote(sentence: str) -> Optional[str]:
    m = _QUOTE_RE.search(sentence)
    if m:
        return m.group(1) or m.group(2)
    return None


def bind_sentence(
    sentence: str,
    sentence_index: int,
    record: SourceRecord,
    section: str = "results",
) -> Binding:
    """Bind one sentence to one source; deterministic.

    A quotation is entailed only on an exact substring match (E46: one altered
    word is `unsupported`, never "close enough"). A quantitative claim is
    `partial` only when the same number **and unit** appear on a token
    boundary; a different unit is `unsupported` (E45).
    """
    text = record.sections.get(section) or record.text or ""
    if not text:
        return Binding(sentence=sentence_index, claim=sentence[:200],
                       source=record.id, section=section,
                       span=[0, 0], support="unsupported")

    quote = _extract_quote(sentence)
    if quote is not None and quote in text:
        start = text.index(quote)
        return Binding(sentence=sentence_index, claim=quote[:200],
                       source=record.id, section=section,
                       span=[start, start + len(quote)], support="entailed")

    claims = _extract_claims(sentence)
    if claims:
        first = None
        for number, unit in claims:
            pattern = (r"(?<![\d.])" + re.escape(number) + r"\s*"
                       + re.escape(unit) + r"(?![\w])")
            match = re.search(pattern, text, re.IGNORECASE)
            if match is None:
                return Binding(sentence=sentence_index, claim=sentence[:200],
                               source=record.id, section=section,
                               span=[0, 0], support="unsupported")
            if first is None:
                first = [match.start(), match.end()]
        return Binding(sentence=sentence_index, claim=sentence[:200],
                       source=record.id, section=section,
                       span=first or [0, 0], support="partial")

    return Binding(sentence=sentence_index, claim=sentence[:200],
                   source=record.id, section=section,
                   span=[0, 0], support="unsupported")


def bind_claims(draft: str, store: Dict[str, SourceRecord],
                section: str = "results") -> List[Binding]:
    """Bind every material claim in a draft to a record in the store.

    A *material claim* is a sentence that carries a citation marker, a direct
    quotation, or a quantitative claim. A sentence with none of those is prose,
    not a claim, and is not reported as unsupported — otherwise every paragraph
    would be flagged and the measure would be noise.

    A claim whose marker does not resolve is `unsupported` with the marker
    named (E25, E47): it is reported and struck through, never silently
    dropped.
    """
    out: List[Binding] = []
    for index, sentence in enumerate(_sentences(draft)):
        markers = _MARKER_RE.findall(sentence)
        # A DOI or URL that ends a sentence is followed by its full stop, and the
        # character class cannot exclude it without also forbidding dots inside
        # the identifier. Unstripped, "doi:10.1/x." is not the store key
        # "doi:10.1/x" and a claim that really is bound reads as unsupported —
        # measured against a one-record store, 2026-11-05.
        marker = markers[0].rstrip(".,;:") if markers else ""
        quote = _extract_quote(sentence)
        quantities = _extract_claims(sentence)
        if not markers and quote is None and not quantities:
            continue
        record = store.get(marker) if marker else None
        if record is None and marker.startswith("http"):
            record = next((r for r in store.values()
                           if getattr(r, "url", "") == marker
                           or getattr(r, "source_url", "") == marker), None)
        if record is None:
            out.append(Binding(sentence=index, claim=sentence[:200],
                               source=marker, section=section,
                               span=[0, 0], support="unsupported"))
            continue
        out.append(bind_sentence(sentence, index, record, section))
    return out


def unsupported_bindings(bindings: List[Binding]) -> List[Binding]:
    return [b for b in bindings if b.support == "unsupported"]
