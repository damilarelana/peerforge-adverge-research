"""Secrets-template renderer that never stores real secrets.

Absolute path:
    /opt/peerforge

:func:`render` resolves ``${VAR}`` / ``$VAR`` placeholders using only the
process environment. Strict mode (default) fails closed: a missing variable
raises :class:`SecretsTemplateError` naming the variable and no partial
output is written (atomic tmp-file + rename; the tmp file is removed on any
failure). Rendered output is scanned with :func:`scan_for_secrets` and the
render is refused when a real-looking secret is detected.

:func:`scan_for_secrets` is a heuristic detector for accidental secret
material (PEM private-key blocks, common token prefixes, high-entropy long
tokens). It reports findings with redacted context only; it never echoes
candidate secret values.

Render events are appended to a JSONL audit log that records template path,
output path, variable *names*, and status. Values are never logged.

Edge cases handled: missing/unreadable template file, empty template,
malformed placeholder syntax (unclosed ``${`` or empty ``${}``), missing
environment variable in strict vs non-strict mode, secret detected in the
template source or in the rendered output, and audit-log write failures
(which are reported in the result dict, never silently dropped).

Hardware envelope: single-threaded, streaming file reads, no agent
spawning (0 agents). This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re

AUDIT_LOG_DEFAULT = "/opt/peerforge"

_VAR_PATTERN = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")

_PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")

_TOKEN_PREFIX_RES = (
    re.compile(r"ghp_[A-Za-z0-9]{8,}"),
    re.compile(r"gho_[A-Za-z0-9]{8,}"),
    re.compile(r"ghu_[A-Za-z0-9]{8,}"),
    re.compile(r"ghs_[A-Za-z0-9]{8,}"),
    re.compile(r"ghr_[A-Za-z0-9]{8,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{8,}"),
    re.compile(r"xox[bpas]-[A-Za-z0-9-]{8,}"),
    re.compile(r"sk-(?:live|test)-[A-Za-z0-9]{8,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
)

_TOKEN_CANDIDATE_RE = re.compile(r"[A-Za-z0-9+/_=.\-]{32,}")

_ENTROPY_THRESHOLD = 4.0
_ENTROPY_MIN_LEN = 32


class SecretsTemplateError(Exception):
    """Raised when a template cannot be rendered safely (fail-closed)."""


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts: dict[str, int] = {}
    for char in text:
        counts[char] = counts.get(char, 0) + 1
    length = len(text)
    total = 0.0
    for count in counts.values():
        probability = count / length
        total -= probability * math.log2(probability)
    return total


def scan_for_secrets(text: str) -> dict:
    """Scan ``text`` for accidental real-secret material (heuristic).

    Returns ``{"found", "findings"}`` where each finding holds ``kind``
    and a redacted ``hint`` (line number and category only; values are
    never echoed back).
    """
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    findings: list[dict] = []
    if not text:
        return {"found": False, "findings": findings}
    lines = text.splitlines()
    for lineno, line in enumerate(lines, start=1):
        if _PRIVATE_KEY_RE.search(line):
            findings.append({"kind": "private-key-block", "hint": "line %d: PEM private-key header" % lineno})
    for lineno, line in enumerate(lines, start=1):
        for pattern in _TOKEN_PREFIX_RES:
            if pattern.search(line):
                findings.append({"kind": "token-prefix", "hint": "line %d: known token prefix" % lineno})
                break
    for lineno, line in enumerate(lines, start=1):
        for candidate in _TOKEN_CANDIDATE_RE.findall(line):
            token = candidate.strip("._-=")
            if len(token) < _ENTROPY_MIN_LEN:
                continue
            if _shannon_entropy(token) >= _ENTROPY_THRESHOLD:
                findings.append({"kind": "high-entropy-string", "hint": "line %d: high-entropy token of length %d" % (lineno, len(token))})
                break
    return {"found": bool(findings), "findings": findings}


def _check_malformed(source: str) -> str | None:
    if "${}" in source:
        return "empty placeholder '${}'"
    index = 0
    while True:
        index = source.find("${", index)
        if index == -1:
            return None
        closing = source.find("}", index + 2)
        if closing == -1:
            return "unclosed placeholder starting at offset %d" % index
        inner = source[index + 2 : closing]
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", inner):
            return "invalid placeholder '${%s}' at offset %d" % (inner, index)
        index = closing + 1


def _resolve(source: str, strict: bool) -> tuple[str, list[str]]:
    malformed = _check_malformed(source)
    if malformed is not None:
        raise SecretsTemplateError("malformed template syntax: %s" % malformed)
    names: list[str] = []

    def _replace(match: re.Match) -> str:
        name = match.group(1) if match.group(1) is not None else match.group(2)
        if name not in names:
            names.append(name)
        value = os.environ.get(name)
        if value is None:
            if strict:
                raise SecretsTemplateError("missing environment variable: %s" % name)
            return match.group(0)
        return value

    try:
        rendered = _VAR_PATTERN.sub(_replace, source)
    except SecretsTemplateError:
        raise
    return rendered, names


def _append_audit(audit_path: str, event: dict) -> str | None:
    try:
        parent = os.path.dirname(os.path.abspath(audit_path))
        os.makedirs(parent, exist_ok=True)
        with open(audit_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
    except OSError as exc:
        return str(exc)
    return None


def _remove_quiet(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def render(template_path: str, out_path: str, strict: bool = True, audit_path: str = AUDIT_LOG_DEFAULT) -> dict:
    """Render ``template_path`` to ``out_path`` from process-env values.

    Strict mode fails closed on missing variables (error names the
    variable; nothing is written). The render is refused when
    :func:`scan_for_secrets` flags the template source or the rendered
    output. Writes are atomic (tmp file + rename). Every attempt is
    audit-logged with variable names only, never values.

    Returns ``{"written", "out_path", "vars", "error", "audit_error"}`` with
    ``audit_error`` fields populated on failure paths.
    """
    if not isinstance(template_path, str) or not template_path:
        raise ValueError("template_path must be a non-empty string")
    if not isinstance(out_path, str) or not out_path:
        raise ValueError("out_path must be a non-empty string")
    if not isinstance(strict, bool):
        raise ValueError("strict must be a bool")
    if not isinstance(audit_path, str) or not audit_path:
        raise ValueError("audit_path must be a non-empty string")
    if not os.path.lexists(template_path):
        error = "template file does not exist: %s" % template_path
        audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": [], "strict": strict, "status": "failed", "reason": error})
        return {"written": False, "out_path": out_path, "vars": [], "error": error, "audit_error": audit_error}
    try:
        with open(template_path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        error = "cannot read template file: %s" % exc
        audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": [], "strict": strict, "status": "failed", "reason": error})
        return {"written": False, "out_path": out_path, "vars": [], "error": error, "audit_error": audit_error}
    source_scan = scan_for_secrets(source)
    if source_scan["found"]:
        error = "template source contains secret-like material: %s" % "; ".join(f["kind"] for f in source_scan["findings"])
        audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": [], "strict": strict, "status": "refused", "reason": error})
        return {"written": False, "out_path": out_path, "vars": [], "error": error, "audit_error": audit_error}
    try:
        rendered, names = _resolve(source, strict)
    except SecretsTemplateError as exc:
        audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": [], "strict": strict, "status": "failed", "reason": str(exc)})
        return {"written": False, "out_path": out_path, "vars": [], "error": str(exc), "audit_error": audit_error}
    output_scan = scan_for_secrets(rendered)
    if output_scan["found"]:
        error = "rendered output contains secret-like material: %s" % "; ".join(f["kind"] for f in output_scan["findings"])
        audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": sorted(names), "strict": strict, "status": "refused", "reason": error})
        return {"written": False, "out_path": out_path, "vars": sorted(names), "error": error, "audit_error": audit_error}
    tmp_path = out_path + ".tmp"
    try:
        parent = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(parent, exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(rendered)
        os.replace(tmp_path, out_path)
    except OSError as exc:
        _remove_quiet(tmp_path)
        error = "cannot write output file: %s" % exc
        audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": sorted(names), "strict": strict, "status": "failed", "reason": error})
        return {"written": False, "out_path": out_path, "vars": sorted(names), "error": error, "audit_error": audit_error}
    audit_error = _append_audit(audit_path, {"ts": _utc_now(), "template": template_path, "out": out_path, "vars": sorted(names), "strict": strict, "status": "ok"})
    return {"written": True, "out_path": out_path, "vars": sorted(names), "audit_error": audit_error}
