"""Spec/constitution contracts and deterministic checks for adversarial review.

The adversarial reviewer is probabilistic, so negation-heavy constraints
(``MUST NOT`` / ``NEVER`` / ``DO NOT``) need a deterministic backing gate.
This module turns explicit clauses into machine-checkable rules, parses a
unified diff, and reports violations with the same structured fields every
critic lane emits. It is stdlib-only and harness-neutral.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

CONTRACT_SCHEMA = "adverge.adversarial_contract/1"
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3}
SEVERITIES = tuple(SEVERITY_RANK)

_NEGATION_RE = re.compile(
    r"\b(?:MUST\s+NOT|MUST\s+NEVER|SHALL\s+NOT|NEVER|DO\s+NOT|FORBIDDEN|FORBIDDEN\s+TO)\b",
    re.I,
)
_TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__)/|(?:^|/)test_[^/]+\.py$|"
    r"\.(?:test|spec)\.[jt]sx?$|(?:^|/)spec_[^/]+\.rb$"
)


def _digest(text: Any) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _constraint_id(clause: str, pattern: str, index: int = 0) -> str:
    return "neg-%s" % _digest("%s|%s|%d" % (clause, pattern, index))[:12]


def _parse_regex(pattern: str, *, literal: bool = False) -> Optional[re.Pattern]:
    try:
        return re.compile(pattern if not literal else re.escape(pattern))
    except re.error:
        return None


def _as_clause_rows(value: Any, kind: str = "must_not") -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if value is None:
        return rows
    items = [value] if isinstance(value, (str, Mapping)) else list(value)
    for item in items:
        if isinstance(item, str):
            rows.append({"clause": item.strip(), "pattern": "", "kind": kind})
        elif isinstance(item, Mapping):
            clause = str(item.get("clause") or item.get("text") or "").strip()
            pattern = str(item.get("pattern") or item.get("regex") or "").strip()
            token = str(item.get("token") or "").strip()
            if not pattern and token:
                pattern = re.escape(token)
            rows.append({"clause": clause, "pattern": pattern, "kind": kind,
                         "id": str(item.get("id") or "").strip(),
                         "severity": str(item.get("severity") or "high").strip().lower()})
    return rows


def _markdown_negations(spec_text: str, source: str = "spec"):
    constraints: List[Dict[str, Any]] = []
    gaps: List[str] = []
    for line in str(spec_text or "").splitlines():
        stripped = line.strip()
        if not stripped or not _NEGATION_RE.search(stripped):
            continue
        tokens = [token.strip() for token in re.findall(r"`([^`]+)`", stripped) if token.strip()]
        for token in tokens:
            if not token or "\n" in token or len(token) > 200:
                continue
            constraints.append({
                "id": _constraint_id(stripped, token),
                "kind": "must_not",
                "clause": stripped,
                "pattern": re.escape(token),
                "token": token,
                "source": source,
                "severity": "high",
            })
        if not tokens:
            gaps.append("negation clause lacks a backticked literal token: %s" % stripped[:180])
    return constraints, gaps


def load_contract(*, spec_text: str = "", contract: Any = None,
                  constitution_texts: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """Normalize explicit JSON rules plus Markdown negations into one contract."""
    contract = contract if isinstance(contract, Mapping) else {}
    constitution_texts = dict(constitution_texts or {})
    clauses: List[Dict[str, Any]] = []
    gaps: List[str] = []
    constraints: List[Dict[str, Any]] = []

    explicit_fields = ("must_not", "never", "do_not", "forbidden")
    for field in explicit_fields:
        for row in _as_clause_rows(contract.get(field), kind=field):
            clauses.append(row)
            if row["pattern"]:
                constraints.append({
                    "id": row.get("id") or _constraint_id(row["clause"], row["pattern"]),
                    "kind": field,
                    "clause": row["clause"],
                    "pattern": row["pattern"],
                    "source": field,
                    "severity": row.get("severity") or "high",
                })
            elif row["clause"]:
                constraints.append({
                    "id": row.get("id") or _constraint_id(row["clause"], "", 1),
                    "kind": field,
                    "clause": row["clause"],
                    "pattern": "",
                    "source": field,
                    "severity": row.get("severity") or "high",
                })
                gaps.append("explicit negation lacks a pattern/token: %s" % row["clause"][:180])

    for source, text in (("spec", spec_text), *sorted(constitution_texts.items())):
        found, missing = _markdown_negations(text, source)
        constraints.extend(found)
        gaps.extend(missing)

    forbidden_paths: List[Dict[str, str]] = []
    for item in (contract.get("forbidden_paths") or []):
        if isinstance(item, str):
            forbidden_paths.append({"pattern": item, "source": "contract"})
        elif isinstance(item, Mapping):
            pattern = str(item.get("pattern") or item.get("glob") or "").strip()
            if pattern:
                forbidden_paths.append({"pattern": pattern,
                                        "source": str(item.get("source") or "contract")})
    if spec_text:
        # A line naming a path/directory as forbidden is also a path guard.
        for line in spec_text.splitlines():
            if re.search(r"\b(?:forbidden|must not touch|do not touch|never touch)\b", line, re.I):
                for token in re.findall(r"`([^`]+)`", line):
                    if "/" in token or token.endswith("*"):
                        forbidden_paths.append({"pattern": token, "source": "spec"})

    required_tests = contract.get("required_tests")
    if isinstance(required_tests, str):
        required_tests = [required_tests]
    required_tests = [str(item).strip() for item in (required_tests or []) if str(item).strip()]
    require_tests = bool(contract.get("require_tests") or required_tests)
    max_added_lines = contract.get("max_added_lines")
    try:
        max_added_lines = int(max_added_lines) if max_added_lines is not None else None
    except (TypeError, ValueError):
        max_added_lines = None
    required_terms = [str(item).strip() for item in (contract.get("required_terms") or [])
                      if str(item).strip()]
    has_contract = bool(str(spec_text or "").strip() or constitution_texts or contract)
    if not has_contract:
        gaps.append("no specification, contract or constitution source loaded")
    return {
        "schema": CONTRACT_SCHEMA,
        "title": str(contract.get("title") or ""),
        "sources": (["spec"] if str(spec_text or "").strip() else [])
                   + list(constitution_texts.keys()),
        "clauses": clauses,
        "negated_constraints": constraints,
        "forbidden_paths": forbidden_paths,
        "required_tests": required_tests,
        "require_tests": require_tests,
        "max_added_lines": max_added_lines,
        "required_terms": required_terms,
        "gaps": sorted(set(gaps)),
        "has_contract": has_contract,
    }


def parse_diff(diff_text: str) -> Dict[str, Any]:
    """Parse a unified diff into changed files and added lines with locations."""
    current_file = ""
    new_line = 0
    files: List[str] = []
    added: List[Dict[str, Any]] = []
    for raw in str(diff_text or "").splitlines():
        if raw.startswith("diff --git "):
            current_file = ""
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target.startswith("b/"):
                target = target[2:]
            if target and target != "/dev/null":
                current_file = target
                if target not in files:
                    files.append(target)
            continue
        if raw.startswith("@@ "):
            match = re.search(r"\+(\d+)(?:,\d+)?", raw)
            if match:
                new_line = int(match.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            text = raw[1:]
            if current_file:
                added.append({"file": current_file, "line": new_line, "text": text})
            new_line += 1
            continue
        if raw.startswith("-") and not raw.startswith("---"):
            continue
        if raw.startswith(" "):
            new_line += 1
    return {"files": files, "added_lines": added, "added_count": len(added)}


def _violation(*, severity: str, category: str, title: str, clause: str = "",
               file: str = "", line: int = 0, impact: str = "", remediation: str = "",
               test_requirement: str = "", evidence: str = "",
               source: str = "deterministic") -> Dict[str, Any]:
    severity = severity if severity in SEVERITIES else "high"
    material = "%s|%s|%s|%s|%s" % (category, title, clause, file, line)
    return {
        "id": "det-%s" % hashlib.sha256(material.encode("utf-8")).hexdigest()[:12],
        "severity": severity,
        "category": category,
        "title": title,
        "file": file,
        "line": int(line or 0),
        "contract": clause,
        "impact": impact,
        "remediation": remediation,
        "test_requirement": test_requirement,
        "evidence": evidence[:400],
        "lane": "deterministic",
        "deterministic": True,
        "sources": [source],
    }


def check_diff(diff_text: str, contract: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Apply the contract's deterministic, negation-backed checks to a diff."""
    parsed = parse_diff(diff_text)
    violations: List[Dict[str, Any]] = []
    added = parsed["added_lines"]
    joined = "\n".join(row["text"] for row in added)

    compiled_constraints: List[Tuple[Mapping[str, Any], re.Pattern]] = []
    for constraint in contract.get("negated_constraints") or []:
        pattern = str(constraint.get("pattern") or "")
        regex = _parse_regex(pattern) if pattern else None
        if regex is None:
            continue
        compiled_constraints.append((constraint, regex))
        for row in added:
            if regex.search(row["text"]):
                violations.append(_violation(
                    severity=str(constraint.get("severity") or "high"),
                    category="spec_negation",
                    title="Negated contract clause matched in added line",
                    clause=str(constraint.get("clause") or ""),
                    file=row["file"], line=row["line"],
                    impact="The implementation introduces a pattern the spec/constitution forbids; negations are routinely missed by model-only review.",
                    remediation="Remove the forbidden pattern or amend the contract explicitly before acceptance.",
                    test_requirement="Add or keep a regression test that fails when the forbidden pattern is introduced.",
                    evidence=row["text"][:300],
                    source=str(constraint.get("source") or "contract"),
                ))
                break  # one deterministic hit per clause is enough

    for row in contract.get("forbidden_paths") or []:
        pattern = str(row.get("pattern") or "")
        regex = _parse_regex(pattern) if pattern else None
        if regex is None:
            continue
        for path in parsed["files"]:
            if regex.search(path):
                violations.append(_violation(
                    severity="high", category="forbidden_path",
                    title="Forbidden path changed",
                    clause="forbidden path: %s" % pattern,
                    file=path,
                    impact="The diff touches a file or directory the contract excludes.",
                    remediation="Revert the out-of-scope change or document an explicit contract exception.",
                    test_requirement="Keep the path guard in the repository's deterministic checks.",
                    evidence=path, source=str(row.get("source") or "contract"),
                ))

    require_tests = bool(contract.get("require_tests"))
    required_tests = list(contract.get("required_tests") or [])
    test_files = [path for path in parsed["files"] if _TEST_PATH_RE.search(path)]
    if require_tests and not test_files:
        violations.append(_violation(
            severity="high", category="test_requirement",
            title="Code change has no accompanying test change",
            clause="required tests",
            impact="A behavior change without a regression test leaves the contract unprotected.",
            remediation="Add or update a test that exercises the changed behavior.",
            test_requirement="At least one test file must appear in the diff.",
            source="contract",
        ))
    for required in required_tests:
        regex = _parse_regex(required)
        if regex is None:
            regex = re.compile(re.escape(required))
        if not any(regex.search(path) for path in parsed["files"]):
            violations.append(_violation(
                severity="medium", category="test_requirement",
                title="Required test path was not changed",
                clause="required test: %s" % required,
                impact="The contract names a test file/pattern that the diff does not include.",
                remediation="Add or update the required test file.",
                test_requirement=required, source="contract",
            ))

    max_added = contract.get("max_added_lines")
    if isinstance(max_added, int) and max_added >= 0 and parsed["added_count"] > max_added:
        violations.append(_violation(
            severity="medium", category="size_limit",
            title="Diff exceeds the contract's added-line limit",
            clause="max_added_lines=%d" % max_added,
            impact="Large unreviewable diffs hide semantic and security defects.",
            remediation="Split the change into smaller contract-scoped review units.",
            test_requirement="Each split change still passes the repository's quality gate.",
            evidence="added=%d limit=%d" % (parsed["added_count"], max_added),
            source="contract",
        ))

    for term in contract.get("required_terms") or []:
        if term not in joined:
            violations.append(_violation(
                severity="medium", category="required_term",
                title="Required implementation token is absent",
                clause="required term: %s" % term,
                impact="The diff does not contain a contract-required declaration or marker.",
                remediation="Implement the required term or amend the contract explicitly.",
                test_requirement="Add a test asserting the required behavior.",
                source="contract",
            ))
    return violations


def normalize_identity(value: Any) -> Dict[str, str]:
    if isinstance(value, Mapping):
        return {
            "harness": str(value.get("harness") or "").strip(),
            "model": str(value.get("model") or "").strip(),
            "session": str(value.get("session") or value.get("session_id") or "").strip(),
        }
    if isinstance(value, str):
        return {"harness": "", "model": "", "session": value.strip()}
    return {"harness": "", "model": "", "session": ""}


def identity_violations(builder: Any, critics: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Require a fresh critic session distinct from the builder and each other."""
    violations: List[Dict[str, Any]] = []
    notes: List[str] = []
    builder_id = normalize_identity(builder)
    if not builder_id["session"]:
        violations.append(_violation(
            severity="high", category="provenance",
            title="Builder provenance identity is missing",
            clause="fresh-context role separation",
            impact="Without a builder session id the gate cannot prove the critics did not reuse the builder context.",
            remediation="Pass the builder's harness/model/session provenance identity to the review gate.",
            test_requirement="Reject review requests that omit builder session provenance.",
        ))
    seen_sessions: Dict[str, str] = {}
    for lane, raw_identity in sorted((critics or {}).items()):
        ident = normalize_identity(raw_identity)
        if not ident["session"]:
            violations.append(_violation(
                severity="high", category="provenance",
                title="Critic lane %s has no fresh-session identity" % lane,
                clause="fresh-context critic lanes",
                impact="The lane cannot be audited as an independent review session.",
                remediation="Give every critic lane its own harness/model/session identity.",
                test_requirement="Reject critic lanes without session provenance.",
            ))
            continue
        if builder_id["session"] and ident["session"] == builder_id["session"]:
            violations.append(_violation(
                severity="high", category="provenance",
                title="Critic lane %s reuses the builder session" % lane,
                clause="fresh-context role separation",
                impact="Same-session self-validation produces echo-chamber confirmation instead of independent critique.",
                remediation="Start a fresh critic session and pass its distinct session identifier.",
                test_requirement="A critic sharing the builder session must fail closed.",
            ))
        if ident["session"] in seen_sessions:
            violations.append(_violation(
                severity="high", category="provenance",
                title="Critic lanes %s and %s share a session" % (seen_sessions[ident["session"]], lane),
                clause="strict critic provenance separation",
                impact="Parallel lanes that share a session are not independent viewpoints.",
                remediation="Run each critic lane in its own isolated session.",
                test_requirement="Duplicate critic session ids must fail closed.",
            ))
        seen_sessions[ident["session"]] = lane
        if builder_id["model"] and ident["model"] and builder_id["model"] == ident["model"]:
            notes.append("lane %s uses the same model as the builder in a fresh session" % lane)
    return violations, notes


def contract_summary(contract: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "title": contract.get("title", ""),
        "sources": list(contract.get("sources") or []),
        "negated_constraints": len(contract.get("negated_constraints") or []),
        "forbidden_paths": len(contract.get("forbidden_paths") or []),
        "require_tests": bool(contract.get("require_tests")),
        "has_contract": bool(contract.get("has_contract")),
        "gaps": list(contract.get("gaps") or []),
    }


def load_json_contract(path: Any) -> Dict[str, Any]:
    from pathlib import Path
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("adversarial contract JSON must be an object")
    return data
