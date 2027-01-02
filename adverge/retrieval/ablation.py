"""The retrieval-off arm: run the same request with no evidence source.

A report is extractive — every finding is a sentence quoted from a retrieved
record — so the question "how much of this came from the evidence rather than from
the model's prior?" has a factual answer: run the same request twice, once with the
sources and once without, and compare the claim sets.

This module owns the three pieces of that:

* `off_config(config)` — a copy of the run configuration with **every** adapter and
  the curated shelf disabled. The adapters are disabled individually rather than
  by setting `retrieval.enabled = false`, because that flag short-circuits the
  whole capability: the off arm must still *run* — plan, rounds, synthesis — and
  simply find nothing. Every disabled adapter is recorded by the registry with the
  reason `disabled`, so the off arm's trace says why it was empty instead of
  looking like a network failure.
* `arms(task_dir)` — the two `report.json` claim lists, when both exist.
* `measure(on_dir, off_dir)` / `write_pair(task_dir, on_dir, off_dir)` — the
  attribution from `adverge.research.ablation.attribute` and its artefacts.

The pair is the unit. One arm alone is `attribution_ready: false` with a named
reason; it is never reported as a zero.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from adverge.research.ablation import (RETRIEVAL_LEVELS, attribute,
                                       retrieval_ablation_plan)

SCHEMA = "peerforge-ablation/1"
ARTEFACT_DIR = "ablation"


def off_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Every source disabled, everything else identical.

    The request, the plan, the prompts, the model and the ceilings are untouched:
    the only difference between the arms is where evidence could come from.
    """
    off = copy.deepcopy(config if isinstance(config, dict) else {})
    retrieval = off.setdefault("retrieval", {})
    # `enabled: False` here would return `absent` before a request is issued and
    # measure nothing. The ablation needs the loop to run.
    retrieval["enabled"] = True
    library = dict(retrieval.get("library") or {})
    library["enabled"] = False
    retrieval["library"] = library
    for block_name in ("precision", "breadth"):
        block = dict(retrieval.get(block_name) or {})
        for adapter_id, adapter_block in list(block.items()):
            if isinstance(adapter_block, dict):
                updated = dict(adapter_block)
                updated["enabled"] = False
                block[adapter_id] = updated
        retrieval[block_name] = block
    return off


def _claims(task_dir: Path) -> Optional[List[str]]:
    """The accepted findings of one arm, or None when the arm did not finish."""
    path = Path(task_dir) / "report.json"
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    findings = document.get("findings")
    if not isinstance(findings, list):
        return None
    texts: List[str] = []
    for finding in findings:
        if isinstance(finding, dict):
            text = finding.get("text") or finding.get("statement") or ""
        else:
            text = finding
        if text:
            texts.append(str(text))
    return texts


def arms(on_dir: Path, off_dir: Path) -> Dict[str, Any]:
    on = _claims(on_dir)
    off = _claims(off_dir)
    return {"on": on, "off": off,
            "on_report": (Path(on_dir) / "report.json").is_file(),
            "off_report": (Path(off_dir) / "report.json").is_file()}


def measure(on_dir: Path, off_dir: Path) -> Dict[str, Any]:
    """The attribution, plus why it is or is not ready."""
    found = arms(on_dir, off_dir)
    if found["on"] is None or found["off"] is None:
        missing = [name for name in ("on", "off") if found[name] is None]
        return {"schema": SCHEMA, "attribution_ready": False,
                "reason": "arm_report_absent:%s" % ",".join(missing),
                "on_dir": str(on_dir), "off_dir": str(off_dir),
                "n_on": None, "n_off": None, "without_retrieval": None,
                "only_on": None, "only_off": None, "shared": None,
                "only_on_claims": [], "only_off_claims": []}
    result = attribute(found["on"], found["off"])
    result.update({"schema": SCHEMA, "on_dir": str(on_dir),
                   "off_dir": str(off_dir)})
    return result


def _lines(result: Dict[str, Any]) -> str:
    if not result.get("attribution_ready"):
        return ("# Retrieval ablation\n\n"
                "**Not measured.** %s\n\n"
                "A comparison against an arm that produced no report is not "
                "evidence, so no number is reported.\n"
                % result.get("reason", "unknown"))
    lines = [
        "# Retrieval ablation",
        "",
        "The same request, plan, prompts, model and ceilings. The only difference",
        "is that the `off` arm had every evidence source disabled.",
        "",
        "| measure | value |",
        "| --- | --- |",
        "| grounded findings with retrieval | %s |" % result["n_on"],
        "| grounded findings without retrieval | %s |" % result["without_retrieval"],
        "| findings the evidence is responsible for | %s |" % result["only_on"],
        "| findings only the off arm produced | %s |" % result["only_off"],
        "| findings in both arms | %s |" % result["shared"],
        "",
    ]
    if result["only_off"]:
        lines += [
            "A non-zero `only the off arm` count means the claims gate accepted "
            "something with no source. In this product that is a defect to look "
            "at, not a capability:", "",
        ]
        lines += ["- %s" % claim for claim in result["only_off_claims"][:10]]
        lines.append("")
    return "\n".join(lines) + "\n"


def write_pair(task_dir: Path, on_dir: Path, off_dir: Path,
               levels: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Write the two arm records, the attribution and the human table."""
    task_dir = Path(task_dir)
    out = task_dir / ARTEFACT_DIR
    out.mkdir(parents=True, exist_ok=True)
    result = measure(on_dir, off_dir)
    (out / "retrieval_on.json").write_text(
        json.dumps({"level": "on", "dir": str(on_dir),
                    "claims": arms(on_dir, off_dir)["on"] or []},
                   indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "retrieval_off.json").write_text(
        json.dumps({"level": "off", "dir": str(off_dir),
                    "claims": arms(on_dir, off_dir)["off"] or []},
                   indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "retrieval_summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(_lines(result), encoding="utf-8")
    return result


def attribution_for(task_dir: Path) -> Optional[Dict[str, Any]]:
    """The recorded attribution, or None when this run had no pair."""
    path = Path(task_dir) / ARTEFACT_DIR / "retrieval_summary.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = ["ARTEFACT_DIR", "RETRIEVAL_LEVELS", "SCHEMA", "arms", "attribution_for",
           "measure", "off_config", "retrieval_ablation_plan", "write_pair"]
