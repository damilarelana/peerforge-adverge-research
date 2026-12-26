"""Scientific literature audit: citation checking and dataset curation.

Two provenance-first capabilities adapted from the hybrid deterministic/LLM
pattern described by DeepMind's Antigravity literature skills:

* ``citation-audit`` parses a manuscript's bibliography and in-text citations,
  verifies reference metadata against Crossref/OpenAlex, retrieves cited full
  text when available, and checks attributed claims against sentence-indexed
  source passages. Evidence quotes are resolved from the index, never invented.
* ``dataset-curator`` takes a user-approved schema, decomposes tabular or text
  sources, extracts normalized values with verbatim provenance, and verifies
  every quote/location against the source before marking a record verified.

Both workflows write schema-validated JSON artifacts and keep explicit
``NO_FULLTEXT`` / ``UNVERIFIED`` / warning states rather than filling gaps.
"""

from .citations import run_citation_audit, write_citation_artifacts
from .datasets import curate_dataset, write_dataset_artifacts
from .schemas import SchemaError, validate_citation_audit, validate_dataset_result

__all__ = [
    "SchemaError",
    "curate_dataset",
    "run_citation_audit",
    "validate_citation_audit",
    "validate_dataset_result",
    "write_citation_artifacts",
    "write_dataset_artifacts",
]
