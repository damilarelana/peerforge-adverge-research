# adverge/retrieval/contract.py
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class SourceRecord:
    id: str                       # "doi:10.1056/NEJMoa2032183" | "pmid:33475702"
    title: str = ""
    url: str = ""
    retrieved_by: str = ""        # adapter id; never empty
    retrieved_at: float = 0.0
    verdict: str = "ok"           # ok | empty | blocked | rate_limited | error |
                                  # unsupported | budget_exhausted | key_unset |
                                  # endpoint_unset | policy_blocked | disabled |
                                  # too_large
    verdict_reason: str = ""      # required when verdict != "ok"
    authority: Optional[int] = None    # 0..4, None when unknown
    rerank: Optional[float] = None     # 0..3, None when unknown
    # GAP-CITE-09: the provider's own citation count when it publishes one
    # (OpenAlex `cited_by_count`). None means "not reported", never 0: an
    # adapter that does not map the field leaves it None, and a source with a
    # reported zero stays 0 because zero is a measurement.
    citation_count: Optional[int] = None
    # GAP-UI-05: the author names a provider published, in order. [] means "the
    # provider did not supply them", never an invented name. Bounded here so a
    # pathological record cannot carry a hundred thousand characters into the
    # report or a prefab card.
    authors: List[str] = field(default_factory=list)
    evidence_level: int = 0            # 0..5, 0 = unknown; 1..5 = defined levels
    retracted: Optional[bool] = None   # None = not checked
    preprint: bool = False
    peer_reviewed: Optional[bool] = None
    text: str = ""
    sections: Dict[str, str] = field(default_factory=dict)
    identifiers: Dict[str, str] = field(default_factory=dict)
    kind: str = ""                # paper | trial | label | guideline | page |
                                  # chemical; "" = unknown
    lang: str = ""                # ISO-639-1 when known
    license: str = "unknown"      # SPDX id or "unknown"
    source_url: str = ""
    retained_until: Optional[float] = None
    origin: str = "discovered"    # "curated" | "discovered"
    injection_suspected: bool = False
    cached: bool = False
    # DOI/PMID/arXiv identifiers named in the source's own reference list.
    # Round 2 uses them for citation snowball; an absent list is empty, never
    # an invented citation.
    references: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.retrieved_by:
            raise ValueError("SourceRecord.retrieved_by is required")
        if self.verdict != "ok" and not self.verdict_reason:
            raise ValueError(
                f"verdict={self.verdict!r} requires a non-empty verdict_reason"
            )
        if self.verdict == "ok" and not self.id:
            raise ValueError("SourceRecord.id is required when verdict is ok")
        # Adapters MUST normalise negative sentinels to None at construction.
        if self.authority is not None and self.authority < 0:
            raise ValueError("authority must be None or 0..4; adapters map -1 to None")
        if self.rerank is not None and self.rerank < 0:
            raise ValueError("rerank must be None or 0..3; adapters map -1 to None")
        if self.citation_count is not None and (
                isinstance(self.citation_count, bool)
                or not isinstance(self.citation_count, int)
                or self.citation_count < 0):
            raise ValueError("citation_count must be None or a non-negative integer")
        if not isinstance(self.authors, (list, tuple)):
            raise ValueError("authors must be a list of names; [] means unknown")
        clean: List[str] = []
        for name in self.authors:
            text = str(name or "").strip()[:120]
            if text and text not in clean:
                clean.append(text)
        object.__setattr__(self, "authors", clean[:20])
        if self.preprint and self.evidence_level != 0:
            object.__setattr__(self, "evidence_level", 0)

    def all_identifiers(self) -> Dict[str, str]:
        """Every identifier this record carries: the explicit map plus the one
        implied by `id`. The merge uses this so a record that names its doi in
        `id` and its pmid in `identifiers` joins both."""
        out: Dict[str, str] = {}
        if ":" in self.id:
            prefix, _, value = self.id.partition(":")
            if value and prefix in ("doi", "pmid", "pmcid", "arxiv", "trial",
                                    "label", "openalex"):
                out[prefix] = value
        for key, value in (self.identifiers or {}).items():
            if value:
                out[str(key)] = str(value)
        return out


# Level names. Key 0 is "unknown"; keys 1..5 are defined. No key 6.
EVIDENCE_LEVEL_NAMES = {
    0: "unknown or not determinable",
    1: "systematic review / meta-analysis of RCTs",
    2: "randomised controlled trial",
    3: "cohort / case-control",
    4: "case series / case report",
    5: "expert opinion / mechanistic",
}
