# adverge/retrieval/registry.py
import importlib
import os
import threading
import time
from typing import Dict, List

from .contract import SourceRecord


class TokenBucket:
    def __init__(self, rps: float, capacity: float = None):
        self.rps = max(float(rps), 0.001)
        self.capacity = capacity or max(1.0, self.rps * 2)
        self.tokens = self.capacity
        self.last = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rps)
                self.last = now
                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return
                wait = (1.0 - self.tokens) / self.rps
            time.sleep(max(wait, 0.001))


ADAPTER_PATHS = {
    "europe_pmc": "adverge.retrieval.adapters:EuropePmcAdapter",
    "pubmed": "adverge.retrieval.adapters:PubMedAdapter",
    "openalex": "adverge.retrieval.adapters:OpenAlexAdapter",
    "crossref": "adverge.retrieval.adapters:CrossrefAdapter",
    "arxiv": "adverge.retrieval.adapters:ArxivAdapter",
    "biorxiv": "adverge.retrieval.adapters:BioRxivAdapter",
    "medrxiv": "adverge.retrieval.adapters:MedRxivAdapter",
    "huggingface_papers": "adverge.retrieval.adapters:HuggingFacePapersAdapter",
    "clinical_trials": "adverge.retrieval.adapters:ClinicalTrialsAdapter",
    "openfda": "adverge.retrieval.adapters:OpenFdaAdapter",
    "wikipedia": "adverge.retrieval.adapters:WikipediaAdapter",
    "deepseek_search": "adverge.retrieval.adapters:DeepSeekSearchAdapter",
    "deepseek_fetch": "adverge.retrieval.adapters:DeepSeekFetchAdapter",
    # The operator's own shelf (PART 373). It is a search source, not a fetch
    # path: selecting `library` fans out to this adapter and nowhere else.
    "library": "adverge.retrieval.adapters:CuratedAdapter",
    # GAP-CITE-03: Semantic Scholar is the optional academic adapter. Its class
    # lives in its own module so the shipped adapter module keeps its size; it
    # is loaded only when `retrieval.precision.semantic_scholar.enabled` is true,
    # so the `academic` source type still answers from OpenAlex and Crossref in
    # a configuration that never opts in.
    "semantic_scholar": "adverge.retrieval.s2_adapter:SemanticScholarAdapter",
}

# Adapters that are a fetch path rather than a search source: they are loaded,
# reported when disabled, and never placed in the search fan-out.
FETCH_ONLY = ("deepseek_fetch",)


class RetrievalRegistry:
    """Adapters, their token buckets and their honest disablement.

    The whole `retrieval` block is kept on `self.cfg` so a method other than
    `__init__` can read a cap without a second config lookup (the earlier draft
    referenced a local named `r` inside `_load`, which raised `NameError` on the
    first construction and made every run fail before a request was issued).
    """

    def __init__(self, config: Dict):
        r = config.get("retrieval", {}) or {}
        self.cfg = r
        self.enabled = bool(r.get("enabled", True))
        self.profile = r.get("profile", "medical")
        self.profiles = r.get("profiles", {}) or {}
        if self.profile not in self.profiles:
            raise ValueError(f"Unknown retrieval profile: {self.profile!r}")
        self.profile_cfg = self.profiles.get(self.profile, {}) or {}
        self.breadth = r.get("breadth", {}) or {}
        self.precision = r.get("precision", {}) or {}
        weights = self.profile_cfg.get("weights") or {}
        if weights:
            if "code_availability" in weights:
                raise ValueError("code_availability is not a profile weight")
            total = sum(float(v) for v in weights.values())
            if abs(total - 1.0) > 1e-6:
                raise ValueError(
                    f"retrieval profile {self.profile!r} weights sum to {total}, not 1.0")
        self.weights = {k: float(v) for k, v in weights.items()}
        self.identity = r.get("identity", {"merge_on": ["doi", "pmid", "pmcid", "arxiv"],
                                           "prefer": "pmcid"})
        self.budget = r.get("budget", {"max_requests_per_run": 120,
                                       "max_fetches_per_run": 80,
                                       "max_cost_usd": 0.50})
        self.price = r.get("price_usd_per_request", {}) or {}
        self._adapters: Dict[str, object] = {}
        self._buckets: Dict[str, TokenBucket] = {}
        self._disabled: List[Dict] = []
        self._load()

    def _block(self, adapter_id: str) -> Dict:
        """The adapter's own config block: breadth for a DeepSeek adapter,
        precision for a scholarly one, `retrieval.library` for the shelf. A
        copy, so a caller cannot mutate the configuration by writing to the
        dict it was handed."""
        if adapter_id == "library":
            return dict(self.cfg.get("library") or {"enabled": True,
                                                    "max_results": 10})
        source = self.breadth if adapter_id.startswith("deepseek") else self.precision
        return dict((source or {}).get(adapter_id) or {})

    def _load(self) -> None:
        private = self.profile == "private"
        for adapter_id, path in ADAPTER_PATHS.items():
            if private and adapter_id.startswith("deepseek"):
                # `profiles.private` sends no query to the breadth provider.
                # It is a disabled source with a named reason, not a silent
                # omission, so the status panel can state why.
                self._disabled.append({"adapter": adapter_id,
                                       "reason": "profile_private"})
                continue
            block = self._block(adapter_id)
            # The caps live once in `retrieval`; an adapter block may override.
            block.setdefault("max_bytes", self.cfg.get("max_bytes", 2_000_000))
            block.setdefault("max_redirects", self.cfg.get("max_redirects", 5))
            if not self.enabled or not block.get("enabled", False):
                self._disabled.append({"adapter": adapter_id, "reason": "disabled"})
                continue
            key_env = block.get("api_key_env")
            if key_env:
                from adverge.security import secrets_store
                if not secrets_store.retrieval_secret(str(key_env)):
                    self._disabled.append({"adapter": adapter_id,
                                           "reason": f"key_unset:{key_env}"})
                    continue
            module_name, cls_name = path.split(":")
            cls = getattr(importlib.import_module(module_name), cls_name)
            # A breadth adapter calls an endpoint that is *supplied* (§339.5.1).
            # Without one it is a disabled source with a named reason, not a
            # request to a path nobody published. The requirement is a property
            # of the class, not of the config block: it cannot be forgotten by
            # a deployment that copies an older block.
            if getattr(cls, "requires_endpoint", False) and not block.get("endpoint"):
                self._disabled.append({"adapter": adapter_id,
                                       "reason": "endpoint_unset"})
                continue
            adapter = cls(block, self.profile, self.profile_cfg)
            self._adapters[adapter_id] = adapter
            self._buckets[adapter_id] = TokenBucket(rps=getattr(adapter, "rps", 1.0))

    def max_results_for(self, adapter_id: str) -> int:
        """The cap the cache key uses; the adapter's own block is the truth."""
        return int(self._block(adapter_id).get("max_results", 25))

    def price_for(self, adapter_id: str) -> float:
        """The operator-declared price of one successful request, or 0.0.

        `null` means "not measurably priced": the accountant then records no
        spend for this adapter and the status payload says `budget_measured:
        false`. A number the operator did not declare is never invented.
        """
        value = self.price.get(adapter_id)
        try:
            return float(value) if value is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    def priced(self) -> bool:
        """True when at least one active adapter has a declared price."""
        return any(self.price_for(a) > 0.0 for a in self.active())

    def active(self) -> List[str]:
        """Search-capable adapters. `deepseek_fetch` is a fetch path, not a
        search source, and is deliberately excluded from the fan-out."""
        return [a for a in self._adapters if a not in FETCH_ONLY]

    def disabled(self) -> List[Dict]:
        return list(self._disabled)

    def get(self, adapter_id: str):
        return self._adapters.get(adapter_id)

    def bucket(self, adapter_id: str) -> TokenBucket:
        return self._buckets[adapter_id]


def load_registry(config: Dict) -> RetrievalRegistry:
    return RetrievalRegistry(config)
