"""Config-driven assurance gate for the canonical research pipeline.

The :mod:`adverge.assurance` package is a library: every checker there answers a
question about an artifact directory and returns a report.  Nothing wired those
answers into a *run*.  This module is the one adapter that does, and it is
deliberately small, additive and **default-off**: with no ``assurance`` block in
the configuration (and no environment/run override) it attaches nothing to the
result and touches no file, so every existing run is byte-identical.

What it does when enabled
-------------------------
1. Resolves the gate configuration (see :func:`resolve_assurance_config`) with
   the precedence documented below.
2. Discovers formal-artifact sources under
   ``assurance.artifact_subdir`` (default: the task directory itself) with the
   existing :func:`adverge.assurance.proof_manifest.scan`.
3. Only if sources exist, runs :func:`adverge.assurance.assess` with the
   configured claim file / main theorem / axiom-receipt requirement.
4. When ``assurance.require_axiom_receipt`` is true, also runs
   :func:`adverge.assurance.generator_contract.require_receipt` over the same
   artifact root: the artifact must carry a parsed ``#print axioms <main
   theorem>`` *output* (a bare command line is not a receipt), must not report a
   declared disallowed axiom (``sorryAx`` et al.), and — when a claim file
   supplies the expected statement — must declare exactly one theorem with the
   main theorem's name whose frozen statement hash matches.  Its blockers are
   folded into this gate's reasons and force ``state: "failed"``; with the
   requirement off, nothing extra runs and the report shape is unchanged.
5. Writes ``<task_dir>/assurance_report.json`` atomically (temp file in the same
   directory, ``fsync``, ``os.replace``) and attaches::

       result["assurance"] = {
           "state", "verdict", "blocked", "report_path", "reasons",
           "residual_trust", "strict", "artifact_subdir", "report_sha256",
           # only when blocked:
           "downgrade_reason", "downgraded",
       }

States are honest and never upgraded:

===============  ===========================================================
state            meaning
===============  ===========================================================
``disabled``     only when a run explicitly turned the gate off
                 (``session_config["assurance"]=False``); a default-off run
                 attaches **no key at all**
``no_formal_artifact``  no readable formal source was found under the artifact
                 root; nothing was assessed, so nothing is blocked and the
                 status is untouched (this is never "clean")
``clean``        ``assess()`` returned ``clean``; not blocked
``findings``     ``assess()`` returned ``assumptions_present`` (e.g. a trust
                 token, a kernel-bypass marker, a non-required missing receipt)
``failed``       ``assess()`` returned ``failed`` (a hard failure: fidelity
                 mismatch, open dependency closure, missing required receipt),
                 **or** the generator receipt contract required by
                 ``assurance.require_axiom_receipt`` failed (missing/foreign
                 receipt, disallowed axiom, or statement-hook mismatch)
``error``        the gate itself could not complete (invalid config, scan or
                 assessment crash, report write failure)
===============  ===========================================================

Strict policy
-------------
``assurance.strict`` defaults to **true when enabled**.  Under strict, a
``findings``/``failed`` verdict on a **proof-shaped** result (a result whose
artifact root contains at least one readable formal source) is ``blocked:
true``; the run result's ``status`` is set to ``"failed"`` only when it was not
already a failure/refusal status, and ``downgrade_reason`` records the action.
A successful result with no formal artifact is never mutated and never blocked.

Gate errors (``state: "error"``) follow one documented rule: they are
``blocked: true`` **only** when ``strict`` is true *and* formal sources were
found.  An error on a non-proof run, on a non-strict run, or before the scan
proved a proof shape is reported but does not block.  A config error (the
gate could not even resolve what to scan) is reported but never blocks: no
artifact was assessed, so failing the run would be an unverifiable claim.

Generator receipt contract
--------------------------
``assurance.require_axiom_receipt: true`` keeps ``assess()``'s existing
``#print axioms`` line check and adds the contract check of
:mod:`adverge.assurance.generator_contract`: a parsed receipt *output* for the
declared ``main_theorem`` (a bare command line is not a receipt), no declared
disallowed axiom (``sorryAx``, ``Lean.ofReduceBool``, ``Lean.trustCompiler``),
and — when ``claim_file`` supplies the expected statement — exactly one
theorem/lemma with that name whose frozen statement hash matches.  A contract
failure forces ``state: "failed"`` (so the strict policy blocks it) and its
blockers are appended to ``reasons``; the report adds a
``generator_contract`` object and the run attachment carries its summary under
the same key.  The raw ``verdict`` stays the ``assess()`` verdict, so
``verdict == "clean"`` next to ``state == "failed"`` is possible and means
"the lexical assessment was clean, the contract was not".  With the
requirement off (the default) the contract never runs and no new report or
attachment key appears.

A clean contract is evidence that the artifact *text* carries a receipt-shaped
output for the named theorem; it is not evidence that the command was run, that
the statement is the intended one beyond text equality, or that the theorem is
true.  The whole contract is lexical and single-host; independent replay and a
second host remain separate layers.

Configuration (JSON; the ``assurance`` object lives in the global config)
-----------------------------------------------------------------------
=======================  ==========  ========================================
key                      default     meaning
=======================  ==========  ========================================
``enabled``              ``false``   master switch; the gate is off unless this
                                     (or an override) turns it on
``strict``               ``true``    fail a proof-shaped run on a non-clean
                                     verdict (see above)
``artifact_subdir``      ``"."``     formal-source root, relative to the task
                                     directory and contained by it
``claim_file``           ``null``    statement file relative to the task
                                     directory, compared by ``assess()``
``main_theorem``         ``null``    declaration name for fidelity / receipt
                                     matching
``require_axiom_receipt`` ``false``  make a missing ``#print axioms`` receipt a
                                     hard failure (``assess()``'s line check
                                     **and** the generator contract above)
=======================  ==========  ========================================

Unknown keys in the block are ignored (forward compatibility); a key of the
wrong type is a named configuration error.  Unknown keys elsewhere in the
configuration are untouched by this module and by the loader.

Precedence (documented, highest first): an explicit run override
(``session_config["assurance"]``, the in-process API seam a CLI flag would
set) > ``assurance.enabled`` in the configuration > ``PEERFORGE_ASSURANCE`` in
the environment (``1/true/yes/on`` enable, ``0/false/no/off`` disable,
anything else is ignored) > default ``false``.  There is no precedence rule
that can enable the gate from the environment when the configuration states
``enabled: false``.  The operator-facing override in this slice is the
environment variable: the ``peerforge research run`` module is byte-carried in
the build specification, so a new flag and its complete copy land together in
the follow-up Part.

What this is not
----------------
The artifact scan is lexical: a clean ``clean`` state is evidence that the
named trust tokens and kernel-bypass markers are absent from the scanned text
and that the configured receipts/claims line up, **not** that a theorem is
true.  No Lean/kernel replay, no Comparator, no cross-machine reproduction,
and no build acceptance happen here.  The report carries the library's
``residual_trust`` and ``not_checked`` lists so a reader cannot mistake the
gate for a proof.  The gate never edits the artifact and never mutates a mode's
verdict upward, only a run's status downward.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from . import proof_manifest

SCHEMA_VERSION = "adverge.assurance.pipeline_gate/1"
REPORT_FILENAME = "assurance_report.json"
ENV_VAR = "PEERFORGE_ASSURANCE"
DEFAULT_ARTIFACT_SUBDIR = "."

#: Keys accepted in ``assurance``; kept in sync with
#: :func:`adverge.config.validator.validate_assurance_block`.
CONFIG_KEYS = ("enabled", "strict", "artifact_subdir", "claim_file",
               "main_theorem", "require_axiom_receipt")

#: States that mean "nothing was verified"; the value of ``verdict`` is None.
NON_VERDICT_STATES = ("disabled", "no_formal_artifact")

#: A run result in one of these statuses is already a failure/refusal.  The
#: gate records ``blocked: true`` but never re-labels the status, so a refusal
#: code cannot be overwritten by the assurance gate.
FAILURE_STATUSES = frozenset({
    "failed", "error", "blocked", "refused", "aborted", "cancelled",
    "interrupted", "halted",
})

#: Cap on reasons copied into the run result.  The report keeps every reason;
#: a 175k-file artifact can produce a very large list and the run record is not
#: the right place for it.
MAX_RESULT_REASONS = 20

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_FALSY = frozenset({"0", "false", "no", "off"})

_RESIDUAL_TRUST_NO_ARTIFACT = (
    "no formal artifact was found, so no assurance check ran; "
    "this is not evidence that a claim is correct",
)
_RESIDUAL_TRUST_ERROR = (
    "the assurance gate did not complete, so no verdict exists for this run; "
    "an absent verdict is never a clean verdict",
)


# ---------------------------------------------------------------------------
# Configuration resolution
# ---------------------------------------------------------------------------

def _as_bool(value: Any, default: Optional[bool] = None) -> Optional[bool]:
    """Best-effort boolean for environment/run overrides; never raises.

    Configuration values are validated as real JSON booleans elsewhere; this
    tolerant form exists for environment variables and session overrides.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int):  # bool is an int subclass, checked above
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in _TRUTHY:
            return True
        if lowered in _FALSY:
            return False
    return default


def _validate_block(block: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate through the config validator, with a local fallback.

    The single source of truth is
    :func:`adverge.config.validator.validate_assurance_block`; the fallback
    keeps the gate usable if that module is unavailable in a stripped tree.
    """
    try:
        from adverge.config.validator import validate_assurance_block
    except Exception:  # noqa: BLE001 - validation must not be the crash point
        validate_assurance_block = None
    if validate_assurance_block is not None:
        try:
            return dict(validate_assurance_block(block))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "errors": ["assurance config validator failed: %s"
                                            % type(exc).__name__],
                    "unknown_keys": [], "normalized": {}}
    errors: List[str] = []
    normalized: Dict[str, Any] = {}
    for key, want in (("enabled", bool), ("strict", bool),
                      ("require_axiom_receipt", bool)):
        if key in block:
            if isinstance(block[key], want):
                normalized[key] = block[key]
            else:
                errors.append("assurance.%s must be a JSON boolean" % key)
    subdir = block.get("artifact_subdir", None)
    if subdir is not None:
        if not isinstance(subdir, str) or not subdir.strip():
            errors.append("assurance.artifact_subdir must be a non-empty string")
        elif os.path.isabs(subdir) or ".." in Path(subdir).parts:
            errors.append("assurance.artifact_subdir must be a relative path "
                          "inside the task directory")
        else:
            normalized["artifact_subdir"] = subdir
    claim = block.get("claim_file", None)
    if claim is not None:
        if not isinstance(claim, str) or not claim.strip():
            errors.append("assurance.claim_file must be a non-empty string or null")
        elif os.path.isabs(claim) or ".." in Path(claim).parts:
            errors.append("assurance.claim_file must be a relative path inside "
                          "the task directory")
        else:
            normalized["claim_file"] = claim
    theorem = block.get("main_theorem", None)
    if theorem is not None:
        if not isinstance(theorem, str) or not theorem.strip():
            errors.append("assurance.main_theorem must be a non-empty string or null")
        else:
            normalized["main_theorem"] = theorem
    return {"ok": not errors, "errors": errors,
            "unknown_keys": sorted(set(block) - set(CONFIG_KEYS)),
            "normalized": normalized}


def resolve_assurance_config(
    config: Any,
    *,
    session_config: Any = None,
    environ: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Resolve the gate configuration without touching the filesystem.

    Returns ``{enabled, strict, artifact_subdir, claim_file, main_theorem,
    require_axiom_receipt, source, override, error, unknown_keys,
    config_present}``.  ``source`` is ``"run_override"``, ``"config"``,
    ``"env"`` or ``"default"``; ``error`` is a sentence for an invalid block
    (the caller then records ``state: "error"`` and blocks nothing) or ``None``.
    """
    environ = os.environ if environ is None else environ
    resolved: Dict[str, Any] = {
        "enabled": False,
        "strict": True,
        "artifact_subdir": DEFAULT_ARTIFACT_SUBDIR,
        "claim_file": None,
        "main_theorem": None,
        "require_axiom_receipt": False,
        "verify_claims": False,
        "require_formal_claims": False,
        "source": "default",
        "override": None,
        "error": None,
        "unknown_keys": [],
        "config_present": False,
    }

    block: Mapping[str, Any] = {}
    if isinstance(config, Mapping):
        raw = config.get("assurance")
        if raw is not None:
            resolved["config_present"] = True
            if not isinstance(raw, Mapping):
                resolved["error"] = "assurance must be a JSON object"
                return resolved
            block = raw
    if not isinstance(block, Mapping):  # defensive; Mapping check above
        resolved["error"] = "assurance must be a JSON object"
        return resolved

    # An empty block is the default-off shape: do not import the validator (or
    # anything else) on a run that will not evaluate a gate configuration.
    if block:
        validation = _validate_block(block)
    else:
        validation = {"ok": True, "errors": [], "unknown_keys": [], "normalized": {}}
    resolved["unknown_keys"] = list(validation.get("unknown_keys") or [])
    if not validation.get("ok"):
        resolved["error"] = "; ".join(validation.get("errors") or
                                      ["invalid assurance configuration"])
        return resolved

    normalized = dict(validation.get("normalized") or {})
    resolved.update({
        "strict": bool(normalized.get("strict", True)),
        "artifact_subdir": normalized.get("artifact_subdir", DEFAULT_ARTIFACT_SUBDIR),
        "claim_file": normalized.get("claim_file"),
        "main_theorem": normalized.get("main_theorem"),
        "require_axiom_receipt": bool(normalized.get("require_axiom_receipt", False)),
    })
    claim_block = config.get("claim_assurance") if isinstance(config, Mapping) else None
    if claim_block is not None:
        if not isinstance(claim_block, Mapping):
            resolved["error"] = "claim_assurance must be a JSON object"
            return resolved
        claim_enabled = _as_bool(claim_block.get("enabled", True), True)
        resolved["verify_claims"] = bool(claim_enabled)
        resolved["require_formal_claims"] = bool(
            claim_enabled and _as_bool(claim_block.get("require_formal_claims", False), False))

    # Explicit run override wins over everything: it is the operator talking
    # about this run, not about the configuration.
    override: Optional[bool] = None
    if isinstance(session_config, Mapping) and "assurance" in session_config:
        override = _as_bool(session_config.get("assurance"), None)
    resolved["override"] = override
    if override is not None:
        resolved["enabled"] = bool(override)
        resolved["source"] = "run_override"
    elif "enabled" in normalized:
        resolved["enabled"] = bool(normalized["enabled"])
        resolved["source"] = "config"
    else:
        env_value = None
        try:
            env_value = environ.get(ENV_VAR) if environ is not None else None
        except Exception:  # noqa: BLE001 - a broken environ is not a gate error
            env_value = None
        env_bool = _as_bool(env_value, None) if env_value is not None else None
        if env_bool is not None:
            resolved["enabled"] = env_bool
            resolved["source"] = "env"
    return resolved


# ---------------------------------------------------------------------------
# Attachment helpers
# ---------------------------------------------------------------------------

def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _redact(value: Any, roots: List[str]) -> Any:
    """Return ``value`` with task-root absolute paths replaced by ``"."``.

    The written report must not carry machine paths: it is copied into evidence
    bundles and read by operators.  Every string is rewritten, recursively.
    """
    if isinstance(value, str):
        for root in roots:
            if root and root in value:
                value = value.replace(root, ".")
        return value
    if isinstance(value, list):
        return [_redact(item, roots) for item in value]
    if isinstance(value, dict):
        return {key: _redact(item, roots) for key, item in value.items()}
    return value


def _result_reasons(reasons: List[str]) -> List[str]:
    """Cap the reasons copied into the run result (full list is in the report)."""
    if len(reasons) <= MAX_RESULT_REASONS:
        return list(reasons)
    shown = list(reasons[:MAX_RESULT_REASONS])
    hidden = len(reasons) - MAX_RESULT_REASONS
    shown.append("%d more reason(s) recorded in %s" % (hidden, REPORT_FILENAME))
    return shown


def _atomic_write_json(path: Path, document: Mapping[str, Any]) -> str:
    """Write ``document`` to ``path`` atomically; return the SHA-256 of bytes."""
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    data = text.encode("utf-8")
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp",
                                         dir=str(directory))
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return hashlib.sha256(data).hexdigest()


def _downgrade(result: Dict[str, Any], attachment: Dict[str, Any],
               previous_status: Any) -> None:
    """Apply the strict failure policy to the run result, once, in one place."""
    attachment["blocked"] = True
    if previous_status in FAILURE_STATUSES:
        attachment["downgraded"] = False
        attachment["downgrade_reason"] = (
            "assurance gate blocked a proof-shaped run (state=%r, strict=true); "
            "the run was already in failure status %r, so the status was not "
            "re-labelled" % (attachment.get("state"), previous_status))
        return
    result["status"] = "failed"
    attachment["downgraded"] = True
    attachment["downgrade_reason"] = (
        "assurance gate blocked a proof-shaped run: state=%r, strict=true; "
        "status %r was downgraded to 'failed'"
        % (attachment.get("state"), previous_status))


def _attach(result: Dict[str, Any], attachment: Dict[str, Any]) -> Dict[str, Any]:
    result["assurance"] = attachment
    return result


def _finish_error(result: Dict[str, Any], attachment: Dict[str, Any]) -> Dict[str, Any]:
    """Attach an error state, applying the strict failure policy when it blocks."""
    if attachment.get("blocked"):
        _downgrade(result, attachment, result.get("status"))
    return _attach(result, attachment)


def _error_attachment(reason: str, *, strict: bool, sources_found: bool,
                      residual_trust: List[str],
                      not_blocked_reason: Optional[str] = None) -> Dict[str, Any]:
    """Build the documented error-state attachment (blocking policy included)."""
    reasons = [reason]
    blocked = bool(strict and sources_found)
    if not blocked:
        if not_blocked_reason is not None:
            reasons.append(not_blocked_reason)
        elif not sources_found:
            reasons.append("not blocked: no formal artifact sources were found, "
                           "so the run is not proof-shaped")
        else:
            reasons.append("not blocked: strict=false")
    return {
        "state": "error",
        "verdict": None,
        "blocked": blocked,
        "report_path": None,
        "reasons": reasons,
        "residual_trust": list(residual_trust),
        "strict": bool(strict),
    }


def _oserror_text(exc: OSError) -> str:
    """A path-free description of an OSError (filename is deliberately dropped)."""
    return (getattr(exc, "strerror", None)
            or errno.errorcode.get(getattr(exc, "errno", None))
            or type(exc).__name__)


def _inside_task(task_abs: str, candidate: Path) -> Optional[str]:
    """Return an error sentence when ``candidate`` escapes the task directory."""
    try:
        real = str(candidate.resolve())
        common = os.path.commonpath([task_abs, real])
    except (OSError, ValueError) as exc:
        return ("cannot resolve the configured path inside the task directory: %s"
                % type(exc).__name__)
    if common != task_abs:
        return "the configured path resolves outside the task directory"
    return None


# ---------------------------------------------------------------------------
# The gate
# ---------------------------------------------------------------------------

def apply_assurance_gate(
    task_dir: "os.PathLike[str] | str",
    result: Dict[str, Any],
    config: Any,
    *,
    session_config: Any = None,
) -> Dict[str, Any]:
    """Run the assurance gate over one finished pipeline result.

    Mutates and returns ``result`` (the same object).  With the gate disabled
    the object is returned unchanged and **no key is added**, so a default
    configuration leaves every run byte-identical.  This function never raises:
    every failure is recorded as ``result["assurance"]["state"] == "error"``
    under the documented blocking policy.  ``task_dir`` is the directory the
    pipeline wrote for the task; ``config`` is the global configuration dict;
    ``session_config`` may carry an explicit ``"assurance"`` override.
    """
    if not isinstance(result, dict):
        return result

    try:
        resolved = resolve_assurance_config(config, session_config=session_config)
    except Exception as exc:  # noqa: BLE001 - resolution must never crash a run
        return _finish_error(result, _error_attachment(
            "assurance configuration could not be resolved: %s" % type(exc).__name__,
            strict=True, sources_found=False,
            residual_trust=list(_RESIDUAL_TRUST_ERROR),
            not_blocked_reason="not blocked: the gate never ran, so no artifact "
                               "was assessed"))

    if resolved.get("error"):
        reason = "assurance configuration is invalid: %s" % resolved["error"]
        return _finish_error(result, _error_attachment(
            reason, strict=bool(resolved.get("strict", True)), sources_found=False,
            residual_trust=list(_RESIDUAL_TRUST_ERROR),
            not_blocked_reason="not blocked: the gate never ran, so no artifact "
                               "was assessed"))

    if not resolved.get("enabled") and not (
            resolved.get("verify_claims") or resolved.get("require_formal_claims")):
        # Default off: no key at all (byte-identical runs).  Only an explicit
        # run override that turned the gate off leaves a receipt, because the
        # operator asked for something and silence would hide that.
        if resolved.get("override") is not None:
            return _attach(result, {
                "state": "disabled",
                "verdict": None,
                "blocked": False,
                "report_path": None,
                "reasons": ["assurance gate explicitly disabled for this run "
                            "(run override, e.g. session_config[\"assurance\"]=False)"],
                "residual_trust": [],
            })
        return result

    task_path = Path(os.fspath(task_dir))
    try:
        task_abs = str(task_path.resolve())
    except OSError as exc:  # pragma: no cover - resolve rarely fails
        return _finish_error(result, _error_attachment(
            "assurance gate cannot resolve the task directory: %s" % type(exc).__name__,
            strict=bool(resolved["strict"]), sources_found=False,
            residual_trust=list(_RESIDUAL_TRUST_ERROR),
            not_blocked_reason="not blocked: the gate never ran, so no artifact "
                               "was assessed"))

    claim_report: Optional[Dict[str, Any]] = None
    if resolved.get("verify_claims") or resolved.get("require_formal_claims"):
        try:
            from . import claim_obligations as _claim_obligations

            claim_report = _claim_obligations.verify_claim_obligations(task_path)
        except Exception as exc:  # noqa: BLE001 - the gate never crashes a run
            claim_report = {
                "schema": "adverge.assurance.claim_obligations/1",
                "task_id": task_path.name,
                "status": "error",
                "ok": False,
                "claims": [],
                "counts": {"total": 0},
                "reasons": ["claim_obligations:%s:%s" % (type(exc).__name__, exc)],
                "residual_trust": [],
            }
        claim_status = str(claim_report.get("status") or "error")
        claim_block = claim_status not in ("clean", "no_claims") and bool(
            resolved.get("require_formal_claims")
            or (resolved.get("verify_claims") and resolved.get("strict", True)))
        if claim_block:
            reasons = (["claim_obligations:%s" % claim_status]
                       + [str(item) for item in claim_report.get("reasons") or []])
            attachment = {
                "state": "failed",
                "verdict": None,
                "blocked": bool(resolved.get("strict", True)),
                "report_path": None,
                "reasons": _result_reasons(reasons),
                "residual_trust": list(claim_report.get("residual_trust") or []),
                "strict": bool(resolved.get("strict", True)),
                "claim_obligations": claim_report,
            }
            if attachment["blocked"]:
                _downgrade(result, attachment, result.get("status"))
            return _attach(result, attachment)

    artifact_subdir = str(resolved["artifact_subdir"])
    artifact_dir = task_path / artifact_subdir
    escape = _inside_task(task_abs, artifact_dir)
    if escape is not None:
        return _finish_error(result, _error_attachment(
            "assurance.artifact_subdir is refused: %s" % escape,
            strict=bool(resolved["strict"]), sources_found=False,
            residual_trust=list(_RESIDUAL_TRUST_ERROR),
            not_blocked_reason="not blocked: the gate never ran, so no artifact "
                               "was assessed"))

    try:
        manifest = proof_manifest.scan(os.fspath(artifact_dir))
    except Exception as exc:  # noqa: BLE001 - a broken scan is a recorded error
        return _finish_error(result, _error_attachment(
            "assurance source scan failed: %s" % type(exc).__name__,
            strict=bool(resolved["strict"]), sources_found=False,
            residual_trust=list(_RESIDUAL_TRUST_ERROR),
            not_blocked_reason="not blocked: the source scan itself failed, so "
                               "the artifact was not shown to be proof-shaped"))
    sources_found = bool(manifest.get("files"))

    if not sources_found:
        # Honest empty state: never "clean", never blocked, status untouched.
        attachment = {
            "state": "no_formal_artifact",
            "verdict": None,
            "blocked": False,
            "report_path": None,
            "reasons": [
                "no readable formal source files under assurance.artifact_subdir=%r; "
                "nothing was assessed (an absent artifact is never a clean verdict)"
                % artifact_subdir,
            ],
            "residual_trust": list(_RESIDUAL_TRUST_NO_ARTIFACT),
            "strict": bool(resolved["strict"]),
            "artifact_subdir": artifact_subdir,
        }
        if claim_report is not None:
            attachment["claim_obligations"] = claim_report
        return _attach(result, attachment)

    # A claim file is only read once a formal artifact exists: a missing claim
    # on a proof-shaped run under strict is a real failure to check, not a
    # silent "verify with no statement".
    claim: Optional[str] = None
    claim_file = resolved.get("claim_file")
    if claim_file:
        claim_path = task_path / str(claim_file)
        claim_escape = _inside_task(task_abs, claim_path)
        if claim_escape is not None:
            return _finish_error(result, _error_attachment(
                "assurance.claim_file is refused: %s" % claim_escape,
                strict=bool(resolved["strict"]), sources_found=True,
                residual_trust=list(_RESIDUAL_TRUST_ERROR)))
        try:
            claim = claim_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            detail = _oserror_text(exc) if isinstance(exc, OSError) else type(exc).__name__
            return _finish_error(result, _error_attachment(
                "cannot read assurance.claim_file %r: %s" % (str(claim_file), detail),
                strict=bool(resolved["strict"]), sources_found=True,
                residual_trust=list(_RESIDUAL_TRUST_ERROR)))

    try:
        from . import assess as _assess  # lazy: monkeypatchable, no package cycle
        report = _assess(
            os.fspath(artifact_dir),
            claim=claim,
            main_theorem=resolved.get("main_theorem"),
            require_axiom_receipt=bool(resolved.get("require_axiom_receipt", False)),
        )
    except Exception as exc:  # noqa: BLE001 - the gate never crashes a run
        return _finish_error(result, _error_attachment(
            "assurance assessment failed: %s" % type(exc).__name__,
            strict=bool(resolved["strict"]), sources_found=sources_found,
            residual_trust=list(_RESIDUAL_TRUST_ERROR)))

    if not isinstance(report, Mapping):
        return _finish_error(result, _error_attachment(
            "assurance assessment returned %s, not a report mapping"
            % type(report).__name__,
            strict=bool(resolved["strict"]), sources_found=sources_found,
            residual_trust=list(_RESIDUAL_TRUST_ERROR)))

    raw_verdict = report.get("verdict")
    state_by_verdict = {
        "clean": "clean",
        "assumptions_present": "findings",
        "failed": "failed",
    }
    state = state_by_verdict.get(raw_verdict)
    reasons = [str(item) for item in (report.get("reasons") or [])]
    residual = [str(item) for item in (report.get("residual_trust") or [])]
    if state is None:
        return _finish_error(result, _error_attachment(
            "assurance assessment returned an unknown verdict %r" % (raw_verdict,),
            strict=bool(resolved["strict"]), sources_found=sources_found,
            residual_trust=list(_RESIDUAL_TRUST_ERROR)))

    # ── Generator axiom-receipt contract (additive; only when required) ──
    # ``assess()``'s receipt check is lexical about the *command*; the contract
    # additionally requires the parsed output, a disallowed-axiom check and the
    # statement hook.  It runs only when the operator required a receipt, so
    # every other run keeps its exact previous report and attachment shape.
    generator_contract_report: Optional[Dict[str, Any]] = None
    if bool(resolved.get("require_axiom_receipt", False)):
        try:
            from . import generator_contract

            generator_contract_report = generator_contract.require_receipt(
                resolved.get("main_theorem"), artifact_dir,
                expected_statement=claim)
        except Exception as exc:  # noqa: BLE001 - the gate never crashes a run
            return _finish_error(result, _error_attachment(
                "generator receipt contract check failed: %s"
                % type(exc).__name__,
                strict=bool(resolved["strict"]), sources_found=sources_found,
                residual_trust=list(_RESIDUAL_TRUST_ERROR)))
        if not generator_contract_report.get("ok"):
            # A missing/foreign receipt or a disallowed axiom is a hard failure:
            # the state can only move toward "failed", never back to clean.
            state = "failed"
            for item in generator_contract_report.get("reasons") or []:
                text = str(item)
                if text not in reasons:
                    reasons.append(text)

    blocked = bool(resolved["strict"] and state in ("findings", "failed"))
    if isinstance(report, dict):
        # The artifact root is recorded relative to the task directory: the
        # report is evidence, not a map of this machine's filesystem.
        report["artifact_dir"] = artifact_subdir
    report_document = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _now_utc(),
        "state": state,
        "verdict": raw_verdict,
        "blocked": blocked,
        "strict": bool(resolved["strict"]),
        "artifact_subdir": artifact_subdir,
        "artifact_sha256": report.get("artifact_sha256"),
        "sources_found": True,
        "config": {
            "claim_file": claim_file,
            "main_theorem": resolved.get("main_theorem"),
            "require_axiom_receipt": bool(resolved.get("require_axiom_receipt", False)),
            "verify_claims": bool(resolved.get("verify_claims", False)),
            "require_formal_claims": bool(resolved.get("require_formal_claims", False)),
        },
        "reasons": reasons,
        "residual_trust": residual,
        "assess": report,
    }
    if generator_contract_report is not None:
        report_document["generator_contract"] = generator_contract_report
    if claim_report is not None:
        report_document["claim_obligations"] = claim_report
    report_document = _redact(report_document, [task_abs])
    try:
        report_sha256 = _atomic_write_json(task_path / REPORT_FILENAME, report_document)
    except OSError as exc:
        return _finish_error(result, _error_attachment(
            "cannot write %s: %s" % (REPORT_FILENAME, _oserror_text(exc)),
            strict=bool(resolved["strict"]), sources_found=True,
            residual_trust=list(_RESIDUAL_TRUST_ERROR)))

    attachment: Dict[str, Any] = {
        "state": state,
        "verdict": raw_verdict,
        "blocked": blocked,
        "report_path": str(task_path / REPORT_FILENAME),
        "reasons": _result_reasons(reasons),
        "residual_trust": residual,
        "strict": bool(resolved["strict"]),
        "artifact_subdir": artifact_subdir,
        "report_sha256": report_sha256,
    }
    if generator_contract_report is not None:
        # Compact evidence in the run record; the full report (including the
        # verbatim receipt lines and statement diff) is in the written report.
        attachment["generator_contract"] = {
            "ok": bool(generator_contract_report.get("ok")),
            "main_theorem": generator_contract_report.get("main_theorem"),
            "proof_shaped": bool(generator_contract_report.get("proof_shaped")),
            "receipts": [
                {"theorem": receipt.get("theorem"),
                 "axioms": list(receipt.get("axioms") or []),
                 "path": receipt.get("path"),
                 "line": receipt.get("line")}
                for receipt in generator_contract_report.get("receipts") or []
            ],
            "missing": list(generator_contract_report.get("missing") or []),
            "blockers": list(generator_contract_report.get("blockers") or []),
            "statement": generator_contract_report.get("statement"),
        }
    if claim_report is not None:
        attachment["claim_obligations"] = claim_report
    if blocked:
        _downgrade(result, attachment, result.get("status"))
    return _attach(result, attachment)
