"""Automatic workflow completion gate for the adversarial reviewer.

Every completed product run gets one read-only adversarial review of its
delivered artifact/text against the operator's task and the packaged product
contract.  Critic lanes use the product's configured provider by default; no
external harness command or per-run paths are required from a nominal user.

The gate is fail-closed: ``FAIL`` and ``NEEDS_REVIEW`` block acceptance by
default.  An operator can tune it under ``adversarial_gate`` in config or set
``ADVERGE_ADVERSARIAL_AUTO=0`` for a one-off opt-out.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from . import providers as _providers
from . import review as _review

SUCCESS_STATUSES = {"completed", "winner_selected", "success", "ok", "done"}
DEFAULT_BLOCKING = ("FAIL", "NEEDS_REVIEW")
DEFAULT_MAX_ARTIFACT_CHARS = 120_000
DEFAULT_MAX_ARTIFACT_LINES = 3_500


def _config_block(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    block = (config or {}).get("adversarial_gate") if isinstance(config, Mapping) else None
    return block if isinstance(block, Mapping) else {}


def _skip_reason(config: Optional[Mapping[str, Any]],
                 session_config: Optional[Mapping[str, Any]]) -> str:
    if os.environ.get("ADVERGE_ADVERSARIAL_AUTO", "").strip().lower() in {
            "0", "false", "off", "no"}:
        return "env_disabled"
    if isinstance(session_config, Mapping) and session_config.get("_skip_adversarial_gate"):
        return "session_disabled"
    block = _config_block(config)
    if block.get("enabled") is False:
        return "config_disabled"
    return ""


def _contract_path() -> Optional[Path]:
    root = Path(__file__).resolve().parents[2]
    for candidate in (root / "docs" / "adversarial_contract.md",
                      Path.cwd() / "docs" / "adversarial_contract.md"):
        if candidate.is_file():
            return candidate
    return None


def _read_bounded(path: Path, max_chars: int = DEFAULT_MAX_ARTIFACT_CHARS) -> str:
    try:
        if not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
            return ""
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    text = raw.strip()
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [truncated; artifact exceeds review bound]"
    return text


def _artifact_text(result: Mapping[str, Any],
                   task_dir: Optional[Path]) -> tuple[str, str]:
    for key in ("final_output", "final_artifact"):
        value = result.get(key)
        if isinstance(value, (str, Path)) and str(value).strip():
            path = Path(str(value)).expanduser()
            if path.is_file():
                text = _read_bounded(path)
                if text:
                    return text, path.name
    for key in ("report", "report_text", "final_report", "output", "final_answer",
                "answer", "summary", "text", "message"):
        value = result.get(key)
        if isinstance(value, Mapping):
            text = json.dumps(value, indent=2, sort_keys=True, default=str)
            if text.strip() and text.strip() != "{}":
                return text[:DEFAULT_MAX_ARTIFACT_CHARS], "%s.json" % key
        elif isinstance(value, str) and len(value.strip()) >= 20:
            return value.strip()[:DEFAULT_MAX_ARTIFACT_CHARS], "%s.md" % key
    if isinstance(task_dir, Path):
        for rel in ("final_output.md", "report.md", "result.md", "output.md"):
            path = task_dir / rel
            if path.is_file():
                text = _read_bounded(path)
                if text:
                    return text, path.name
    return "", ""


def _synthetic_diff(name: str, text: str) -> str:
    lines = text.splitlines()[:DEFAULT_MAX_ARTIFACT_LINES]
    if not lines:
        return ""
    added = "\n".join("+" + line for line in lines)
    return ("diff --git a/%s b/%s\n--- /dev/null\n+++ b/%s\n@@ -0,0 +1,%d @@\n%s\n"
            % (name, name, name, len(lines), added))


def _write_reports(task_dir: Optional[Path], report: Mapping[str, Any]) -> str:
    if not isinstance(task_dir, Path):
        return ""
    try:
        if not task_dir.is_dir():
            return ""
        json_path = task_dir / "adversarial_review.json"
        md_path = task_dir / "adversarial_review.md"
        json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
        md_path.write_text(_review.render_markdown(report), encoding="utf-8")
        return str(json_path)
    except OSError:
        return ""


def _default_identities(invoke: Any) -> Dict[str, Dict[str, str]]:
    if invoke is None:
        return {}
    return {
        str(lane["id"]): {
            "harness": "custom",
            "model": "custom",
            "session": "adversarial-%s-%s" % (lane["id"], uuid.uuid4().hex[:10]),
        }
        for lane in _review.LANES
    }


def apply_workflow_gate(
    task_id: str,
    task_description: str,
    result: Any,
    *,
    config: Optional[Mapping[str, Any]] = None,
    session_config: Optional[Mapping[str, Any]] = None,
    task_dir: Optional[Path] = None,
    invoke: Any = None,
    critic_identities: Optional[Mapping[str, Any]] = None,
    timeout: float = _review.DEFAULT_TIMEOUT,
) -> Any:
    """Run one automatic adversarial review on a completed workflow result.

    Returns the same result object with an ``adversarial_review`` receipt.
    ``FAIL``/``NEEDS_REVIEW`` turn an otherwise completed result into
    ``status="blocked"`` with a structured blocker unless the caller supplies
    ``blocking_verdicts`` in config or overrides the gate.
    """
    if not isinstance(result, dict):
        return result
    if result.get("adversarial_review"):
        return result
    reason = _skip_reason(config, session_config)
    if reason:
        result["adversarial_review"] = {"status": "skipped", "reason": reason}
        return result
    if str(result.get("status") or "").lower() not in SUCCESS_STATUSES:
        result["adversarial_review"] = {"status": "skipped", "reason": "non_success_result"}
        return result

    tdir = Path(task_dir).resolve() if task_dir is not None else None
    if tdir is not None and not tdir.is_dir():
        tdir = None
    artifact, name = _artifact_text(result, tdir)
    if not artifact:
        result["adversarial_review"] = {"status": "skipped", "reason": "no_reviewable_artifact"}
        return result

    provider_info: Dict[str, Any] = {}
    if invoke is None:
        invoke, provider_identities, provider_info = _providers.build_provider_invoke(
            saved_only=False, timeout=timeout)
        if critic_identities is None:
            critic_identities = provider_identities or None
    if critic_identities is None:
        critic_identities = _default_identities(invoke)

    contract_doc = _contract_path()
    constitution_texts: Dict[str, str] = {}
    if contract_doc is not None:
        text = _read_bounded(contract_doc, 24_000)
        if text:
            constitution_texts[contract_doc.name] = text
    diff_text = _synthetic_diff(name or "workflow_output.md", artifact)
    report = _review.run_adversarial_review(
        spec_text=str(task_description or ""),
        diff_text=diff_text,
        contract={"title": "workflow-output", "require_tests": False},
        constitution_texts=constitution_texts,
        builder_identity={"harness": "workflow", "model": "workflow",
                          "session": "workflow-%s-%s" % (task_id, uuid.uuid4().hex[:10])},
        critic_identities=critic_identities,
        invoke=invoke,
        scope="workflow:%s" % task_id,
        timeout=timeout,
    )
    if provider_info:
        report["provider"] = provider_info
    path = _write_reports(tdir, report)
    if path:
        report["artifact_path"] = path
    result["adversarial_review"] = report

    block = _config_block(config)
    configured = block.get("blocking_verdicts")
    if configured is None:
        blocking = set(DEFAULT_BLOCKING)
    elif isinstance(configured, str):
        blocking = {configured.upper()}
    else:
        blocking = {str(v).upper() for v in configured}
    if block.get("blocking") is False:
        blocking = set()

    if str(report.get("verdict") or "").upper() in blocking:
        verdict = str(report.get("verdict") or "").upper()
        result["previous_status"] = result.get("status")
        result["status"] = "blocked"
        blockers = list(result.get("blockers") or [])
        blockers.append({
            "code": "ADVERSARIAL_REVIEW_%s" % verdict,
            "detail": "automatic adversarial review returned %s for the delivered artifact"
                      % verdict,
            "verdict": verdict,
            "review_path": path or "",
        })
        result["blockers"] = blockers
        result["adversarial_review_blocked"] = True
    return result
