#!/usr/bin/env python3
"""Scope-based authorization gate (PART 156, INV-2403/2404/2411).

Requirements implemented
------------------------
* INV-2403: a security task without ``scope.md`` is blocked.
* INV-2404: ``scope.md`` must contain TARGET, RESTRICTIONS and EVIDENCE.
* INV-2411: a blocked task gets a clear error (``AuthorizationError``).
* A real file with TARGET/EVIDENCE lines can grant ``lab``; the old
  whole-file comparison could never do that.
* The scope token is read from the SCOPE line, so "collaboration" is not
  mistaken for "lab".
* Grant writes atomically (temp file + fsync + os.replace) under a lock.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

_KNOWN_SCOPES = (
    "lab", "lab_partial", "authorized_target", "swarm", "compaction",
    "pattern", "blindspot", "rust", "jit", "ctf", "own_infrastructure",
)
_REQUIRED_FIELDS = ("TARGET:", "RESTRICTIONS:", "EVIDENCE:")


class AuthorizationError(RuntimeError):
    """Raised by ``require()`` when a security task is not authorized."""


@dataclass
class AuthorizationScope:
    authorized: bool
    scope: str
    target: str
    restrictions: List[str] = field(default_factory=list)
    evidence: str = ""
    granted_at: Optional[float] = None
    granted_by: Optional[str] = None
    missing_fields: List[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "authorized": self.authorized,
            "scope": self.scope,
            "target": self.target,
            "restrictions": list(self.restrictions),
            "evidence": self.evidence,
            "granted_at": self.granted_at,
            "granted_by": self.granted_by,
            "missing_fields": list(self.missing_fields),
            "reason": self.reason,
        }


class AuthorizationGate:
    """Reads ``<task_dir>/security/scope.md`` and returns a typed scope."""

    def __init__(self, task_dir: Path):
        self.task_dir = Path(task_dir)
        self.scope_path = self.task_dir / "security" / "scope.md"
        self.audit_path = self.task_dir / "security" / "scope_audit.jsonl"
        self._lock = threading.RLock()

    def check(self, route: Optional[str] = None) -> AuthorizationScope:
        with self._lock:
            if not self.scope_path.exists():
                return self._default_scope("scope.md not found")
            return self._parse_scope()

    def require(self, route: Optional[str] = None) -> AuthorizationScope:
        """Return the scope or raise a clear AuthorizationError (INV-2411)."""
        scope = self.check(route)
        if not scope.authorized:
            raise AuthorizationError(
                f"security task blocked: {scope.reason}; "
                f"missing={scope.missing_fields or 'none'}; target={scope.target!r}"
            )
        return scope

    def _parse_scope(self) -> AuthorizationScope:
        content = self.scope_path.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        upper_lines = [line.strip().upper() for line in lines]
        authorized_marker = any(line == "AUTHORIZED" for line in upper_lines) or (
            "auth.status=granted" in content.lower()
        )
        missing = [
            name.rstrip(":")
            for name, prefix in zip(("TARGET", "RESTRICTIONS", "EVIDENCE"), _REQUIRED_FIELDS)
            if not any(line.startswith(prefix) for line in upper_lines)
        ]
        target = self._extract_target(lines)
        restrictions = self._extract_restrictions(lines)
        evidence = self._extract_evidence(lines)
        granted_by = self._extract_granted_by(lines)
        authorized = authorized_marker and not missing
        reason = ""
        if not authorized_marker:
            reason = "scope.md is not marked AUTHORIZED / auth.status=granted"
        elif missing:
            reason = "scope.md missing required field(s): " + ", ".join(missing)
        return AuthorizationScope(
            authorized=authorized,
            scope=self._extract_scope(lines),
            target=target,
            restrictions=restrictions,
            evidence=evidence,
            granted_at=time.time(),
            granted_by=granted_by,
            missing_fields=missing,
            reason=reason,
        )

    def _extract_scope(self, lines: List[str]) -> str:
        for line in lines:
            stripped = line.strip()
            if stripped.upper().startswith("SCOPE:"):
                value = stripped.split(":", 1)[1].strip().lower()
                return value if value in _KNOWN_SCOPES else "authorized_target"
        for line in lines:
            value = line.strip().lower()
            if value in _KNOWN_SCOPES:
                return value
        return "authorized_target"

    def _extract_target(self, lines: List[str]) -> str:
        for line in lines:
            if line.strip().upper().startswith("TARGET:"):
                return line.split(":", 1)[1].strip()
        return "unknown"

    def _extract_restrictions(self, lines: List[str]) -> List[str]:
        restrictions: List[str] = []
        in_block = False
        for line in lines:
            if line.strip().upper().startswith("RESTRICTIONS:"):
                in_block = True
                continue
            if in_block:
                stripped = line.strip()
                if not stripped:
                    break
                if stripped.startswith("-"):
                    restrictions.append(stripped[1:].strip())
        return restrictions

    def _extract_evidence(self, lines: List[str]) -> str:
        for line in lines:
            if line.strip().upper().startswith("EVIDENCE:"):
                return line.split(":", 1)[1].strip()
        return "No evidence provided"

    def _extract_granted_by(self, lines: List[str]) -> Optional[str]:
        for line in lines:
            if line.strip().upper().startswith("GRANTED_BY:"):
                return line.split(":", 1)[1].strip()
        return None

    def _default_scope(self, reason: str) -> AuthorizationScope:
        return AuthorizationScope(
            authorized=False,
            scope="unknown",
            target="unknown",
            restrictions=["No security-sensitive operations allowed without scope.md"],
            evidence="No authorization evidence found",
            missing_fields=list(("TARGET", "RESTRICTIONS", "EVIDENCE")),
            reason=reason,
        )

    def grant(
        self,
        target: str,
        scope: str,
        restrictions: List[str],
        evidence: str,
        granted_by: str = "user",
    ) -> bool:
        if not str(target).strip() or "\n" in str(target):
            raise ValueError("target must be a non-empty single line")
        if not str(evidence).strip() or "\n" in str(evidence):
            raise ValueError("evidence must be a non-empty single line")
        if scope not in _KNOWN_SCOPES:
            raise ValueError(f"unknown scope {scope!r}")
        body = (
            "# Security Scope\n"
            "AUTHORIZED\n"
            "auth.status=granted\n"
            f"TARGET: {target}\n"
            f"SCOPE: {scope}\n"
            "RESTRICTIONS:\n"
            + "".join(f"- {r}\n" for r in restrictions)
            + f"EVIDENCE: {evidence}\n"
            f"GRANTED_BY: {granted_by}\n"
            f"granted_at: {time.time()}\n"
        )
        with self._lock:
            self.scope_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(
                prefix=self.scope_path.name + ".", suffix=".tmp",
                dir=str(self.scope_path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(body)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, self.scope_path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            self._audit(
                {"event": "grant", "target": target, "scope": scope,
                 "granted_by": granted_by, "at": time.time()}
            )
        return True

    def revoke(self, revoked_by: str = "user") -> bool:
        with self._lock:
            removed = self.scope_path.exists()
            if removed:
                self.scope_path.unlink()
            self._audit(
                {"event": "revoke", "revoked_by": revoked_by,
                 "at": time.time(), "removed": removed}
            )
            return removed

    def _audit(self, record: Dict[str, Any]) -> None:
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        import json
        with self.audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
