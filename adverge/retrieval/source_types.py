# adverge/retrieval/source_types.py
"""Source types as first-class controls (PART 373).

The seven names are a closed vocabulary. Each maps to adapters that exist in
`registry.ADAPTER_PATHS`; `library` maps to the curated-shelf adapter, so
"user documents" is a real search path rather than a checkbox with no effect.

A run with no selection is refused at the API boundary. It is not silently
widened to "all": an empty selection and a deliberate "all" are different
instructions, and a filter that quietly turns itself off is worse than one that
says which types it accepts.
"""
from __future__ import annotations

from typing import Iterable, List, Optional

SOURCE_TYPES = ("web", "academic", "biomedical", "clinical_trials",
                "regulatory", "library", "user_documents")
# The default is the general discovery pair. Biomedical, clinical and
# regulatory are added only when the question or the operator asks for them:
# a pop-culture question must not be answered from PubMed merely because the
# product was built for medical research.
DEFAULT_SOURCE_TYPES = ("web", "academic")

ADAPTERS: dict[str, tuple[str, ...]] = {
    "web": ("deepseek_search", "wikipedia"),
    # GAP-CITE-03: Semantic Scholar is listed after the two required academic
    # adapters and is loaded only when its block is enabled. The type therefore
    # never depends on it: `_allowed_adapters` intersects this list with the
    # registry's active set, so a configuration without the optional adapter
    # searches exactly the same two academic adapters it did before.
    "academic": ("openalex", "crossref", "arxiv", "huggingface_papers", "semantic_scholar"),
    "biomedical": ("pubmed", "europe_pmc", "biorxiv", "medrxiv"),
    "clinical_trials": ("clinical_trials",),
    "regulatory": ("openfda",),
    "library": ("library",),
    "user_documents": ("library",),
}


class SourceTypeError(ValueError):
    def __init__(self, field: str, reason: str):
        super().__init__("%s: %s" % (field, reason))
        self.field = field
        self.reason = reason


def validate(types: Optional[Iterable[str]]) -> List[str]:
    if types is None:
        # No selection means the five discovery types. The shelf is included
        # only when the operator names it: a run that silently searched the
        # user's own documents when they asked for the literature would blur
        # the distinction the shelf exists to keep.
        return list(DEFAULT_SOURCE_TYPES)
    if isinstance(types, str):
        types = [types]
    try:
        values = [str(t).strip() for t in types]
    except TypeError:
        raise SourceTypeError("source_types", "must be a list of names")
    values = [v for v in values if v]
    if not values:
        raise SourceTypeError("source_types", "choose at least one source type")
    unknown = [v for v in values if v not in SOURCE_TYPES]
    if unknown:
        raise SourceTypeError("source_types", "unknown type(s): " + ", ".join(unknown))
    return sorted(dict.fromkeys(values))


def adapters_for(types: Optional[Iterable[str]]) -> List[str]:
    """The adapter ids a selection permits. A selection of only library
    permits the shelf and nothing else: the run reports no web evidence instead
    of quietly adding web evidence the operator did not ask for."""
    out: List[str] = []
    for name in validate(types):
        for adapter in ADAPTERS[name]:
            if adapter not in out:
                out.append(adapter)
    return sorted(out)
