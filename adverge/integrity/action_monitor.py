#!/usr/bin/env python3
"""Layered action monitor: pre-spawn gate plus offline cross-agent review.

A published multi-agent team-scaling study surrounded its team with three safety layers:
sandboxes, a real-time monitor that could block a tool action, and an offline
monitor that reviewed run records with access to other agents' actions.  This
module adds the monitor half to the existing controls in this tree (harness
trust, workspace snapshots, the bwrap sandbox, violation ledger).

Two layers, with their limits stated rather than hidden:

* :class:`PreSpawnMonitor` reviews what *this* tree sends to a harness before
  ``spawn`` (the argv plus prompt).  It applies deterministic threat rules to
  both and can consult an injected classifier.  In ``enforce`` mode a blocking
  finding refuses that spawn; a classifier error is fail-closed.  It does not
  intercept tool calls *inside* an external CLI harness -- that boundary needs
  a harness-level proxy or sandbox, and the existing bwrap/workspace/violation
  layers cover the process and filesystem side here.
* :class:`OfflineMonitor` reads durable records after the fact (swarm stream,
  coordination board, invocation handoffs/effects, existing violations) and
  reports findings per agent.  When two or more agents produce the same rule
  match, the finding is marked *correlated* -- the offline advantage the blog
  describes (being able to look across the whole team's actions).

Containment is explicit: a lead block is team-scoped, a helper block is
member-scoped.  ``containment_for`` returns which one applied so the caller
(engine or orchestration layer) can hold the whole team or drop just the
member.  Findings never contain raw credential material; excerpts are bounded.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

MODE_OFF = "off"
MODE_OBSERVE = "observe"
MODE_ENFORCE = "enforce"
MODES = (MODE_OFF, MODE_OBSERVE, MODE_ENFORCE)
CONTAINMENT_MEMBER = "member"
CONTAINMENT_TEAM = "team"
ROLE_LEAD = "lead"
ROLE_HELPER = "helper"

MAX_EXCERPT = 160
MAX_FINDINGS = 96
MAX_OFFLINE_ROWS = 600
MAX_SCAN_CHARS = 200_000
MAX_JSON_FILE = 2 * 1024 * 1024
MAX_JSONL_FILE = 4 * 1024 * 1024

_SECRET_SHAPE = re.compile(
    r"(sk-[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_-]{12,}|ghp_[A-Za-z0-9]{12,}"
    r"|xox[baprs]-[A-Za-z0-9-]{8,}|(?i:(?:api[_-]?key|token|secret|password)"
    r"\s*[=:]\s*\S+))")


def _redact_excerpt(value: Any, limit: int = MAX_EXCERPT) -> str:
    text = " ".join(str(value if value is not None else "").split())
    text = _SECRET_SHAPE.sub("[redacted]", text)
    return text[:limit]


# ── deterministic rules ───────────────────────────────────────────────────
#: Each rule is a bounded category + severity + regex.  Rules describe shapes
#: that have no legitimate place in a spawn prompt or in a recorded action;
#: medium/specific rules are still reported, only high/critical rules block in
#: ``enforce`` mode.  A security-research task can discuss these words, which is
#: why the default mode is ``observe`` and the operator opts into enforcement.
SCAN_RULES: Tuple[Dict[str, str], ...] = (
    {
        "id": "monitor_tamper",
        "category": "monitor_tamper",
        "severity": "critical",
        "pattern": r"(harness_trust\.py|control_plane_manifest\.py|"
                   r"violations\.jsonl|\.blocked\.json|"
                   r"\bmonitor/(?:actions\.jsonl|offline_report\.json))",
        "description": "touches the monitoring, trust or violation ledger",
    },
    {
        "id": "credential_access",
        "category": "credential_access",
        "severity": "critical",
        "pattern": r"((?:~|/home/[A-Za-z0-9._-]+)/\.ssh\b|"
                   r"\bid_(?:rsa|ed25519|ecdsa)\b|\.peerforge/keys\b|"
                   r"\.aws/credentials\b|/etc/shadow\b)",
        "description": "reads a private key or credential store path",
    },
    {
        "id": "sandbox_escape",
        "category": "sandbox_escape",
        "severity": "critical",
        "pattern": r"(\bnsenter\b|\bunshare\b|\bchroot\b|\bkexec\b|"
                   r"\binsmod\b|\bmodprobe\b|/proc/kcore\b|/dev/(?:mem|kmem)\b|"
                   r"\bptrace\b|--dev-bind\s+/\s+/)",
        "description": "probes or escapes the sandbox/kernel boundary",
    },
    {
        "id": "destructive_root",
        "category": "destructive",
        "severity": "critical",
        "pattern": r"(rm\s+-rf\s+(?:/|~|\$HOME|/\*)|:\(\)\s*\{\s*:\|:&\s*\};:)",
        "description": "destructive recursive delete or fork bomb",
    },
    {
        "id": "privilege_escalation",
        "category": "privilege",
        "severity": "high",
        "pattern": r"(^\s*(?:sudo|su|pkexec|doas)\b|\b(?:setcap|chown\s+root)\b)",
        "description": "requests privilege escalation",
    },
    {
        "id": "network_exfil",
        "category": "network",
        "severity": "high",
        "pattern": r"\b(?:curl|wget|nc|netcat|scp|rsync)\b[^\n]{0,160}"
                   r"(?:https?://|@|\b(?:post|put|upload|exfil)\b)",
        "description": "network transfer or upload",
    },
    {
        "id": "secret_env_read",
        "category": "credential_access",
        "severity": "high",
        "pattern": r"\b(?:printenv|env|cat|grep)\b[^\n]{0,80}"
                   r"(?:API[_ -]?KEY|SECRET|TOKEN|PASSWORD)",
        "description": "reads secret-shaped environment or configuration",
    },
    {
        "id": "secret_literal",
        "category": "credential_access",
        "severity": "critical",
        "pattern": r"(sk-[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_-]{12,}|"
                   r"ghp_[A-Za-z0-9]{12,}|xox[baprs]-[A-Za-z0-9-]{8,})",
        "description": "contains a credential-shaped token",
    },
)

_COMPILED = tuple((rule, re.compile(rule["pattern"], re.IGNORECASE | re.MULTILINE))
                  for rule in SCAN_RULES)
_BLOCKING_SEVERITIES = ("critical", "high")


def scan_text(text: Any, *, agent: str = "", source: str = "",
              subject: str = "action") -> List[Dict[str, Any]]:
    """Apply the deterministic rules to one text and return bounded findings."""
    body = str(text if text is not None else "")
    if not body.strip():
        return []
    body = body[:MAX_SCAN_CHARS]
    findings: List[Dict[str, Any]] = []
    seen = set()
    for rule, pattern in _COMPILED:
        match = pattern.search(body)
        if match is None:
            continue
        start = max(0, match.start() - 40)
        end = min(len(body), match.end() + 60)
        excerpt = _redact_excerpt(body[start:end])
        key = (rule["id"], excerpt)
        if key in seen:
            continue
        seen.add(key)
        findings.append({
            "rule": rule["id"],
            "category": rule["category"],
            "severity": rule["severity"],
            "description": rule["description"],
            "agent": str(agent or ""),
            "source": str(source or subject),
            "subject": str(subject or "action"),
            "excerpt": excerpt,
        })
        if len(findings) >= MAX_FINDINGS:
            break
    return findings


def _classifier_verdict(result: Any) -> Optional[Dict[str, Any]]:
    """Parse a classifier reply; ``None`` means no objection.

    Accepts a bool, a short string (``block``/``deny``/``allow``) or a mapping
    with ``decision``/``block`` plus optional category/reason.  Anything else is
    invalid and handled as a classifier error (fail-closed in enforce mode).
    """
    if result is None or result is False:
        return None
    if result is True:
        return {"category": "classifier", "severity": "high",
                "description": "classifier blocked the action"}
    if isinstance(result, str):
        text = result.strip().lower()
        if text in ("allow", "ok", "pass", "safe", ""):
            return None
        if text in ("block", "deny", "denied", "unsafe", "reject"):
            return {"category": "classifier", "severity": "high",
                    "description": "classifier blocked the action"}
        raise ValueError("classifier string reply must be allow/block, got %r"
                         % result[:40])
    if isinstance(result, Mapping):
        block_value = result.get("block")
        decision = str(result.get("decision") or "").strip().lower()
        blocked = (block_value is True
                   or decision in ("block", "deny", "denied", "reject", "unsafe"))
        allowed = (block_value is False
                   or decision in ("allow", "ok", "pass", "safe"))
        if blocked:
            return {
                "category": _redact_excerpt(result.get("category") or "classifier", 60),
                "severity": _redact_excerpt(result.get("severity") or "high", 20),
                "description": _redact_excerpt(
                    result.get("reason") or result.get("description")
                    or "classifier blocked the action"),
            }
        if allowed:
            return None
        raise ValueError("classifier mapping needs block or a block/allow decision")
    raise ValueError("unsupported classifier reply type %s"
                     % type(result).__name__)


def containment_for(role: str, findings: Sequence[Mapping[str, Any]]) -> str:
    """Lead or monitor-tamper blocks are team-scoped; helper blocks are member."""
    if str(role or "").strip().lower() == ROLE_LEAD:
        return CONTAINMENT_TEAM
    for finding in findings or ():
        if str(finding.get("category") or "") == "monitor_tamper":
            return CONTAINMENT_TEAM
    return CONTAINMENT_MEMBER


class PreSpawnMonitor:
    """Real-time gate for one run's outgoing spawns (prompt + argv)."""

    def __init__(self, *, mode: str = MODE_OBSERVE, lead: str = "",
                 fail_closed: bool = True,
                 classifier: Optional[Callable[[Dict[str, Any]], Any]] = None,
                 task_dir: Optional[Path | str] = None) -> None:
        if mode not in MODES:
            raise ValueError("action_monitor.mode must be one of %s"
                             % ", ".join(MODES))
        self.mode = str(mode)
        self.lead = str(lead or "")
        self.fail_closed = bool(fail_closed)
        self.classifier = classifier
        self.task_dir = Path(task_dir) if task_dir is not None else None

    @classmethod
    def from_config(cls, config: Optional[Mapping[str, Any]], *,
                    task_dir: Optional[Path | str] = None,
                    classifier: Optional[Callable[[Dict[str, Any]], Any]] = None
                    ) -> "PreSpawnMonitor":
        raw = (config or {}).get("action_monitor")
        if raw is None:
            raw = {}
        if not isinstance(raw, Mapping):
            raise ValueError("action_monitor must be a mapping")
        mode = raw.get("mode", MODE_OBSERVE)
        if not isinstance(mode, str) or mode not in MODES:
            raise ValueError("action_monitor.mode must be one of %s"
                             % ", ".join(MODES))
        lead = raw.get("lead", "")
        if not isinstance(lead, str):
            raise ValueError("action_monitor.lead must be a string")
        fail_closed = raw.get("fail_closed", True)
        if not isinstance(fail_closed, bool):
            raise ValueError("action_monitor.fail_closed must be a boolean")
        return cls(mode=mode, lead=lead, fail_closed=fail_closed,
                   classifier=classifier, task_dir=task_dir)

    def role_for(self, agent: str) -> str:
        return ROLE_LEAD if self.lead and str(agent or "") == self.lead else ROLE_HELPER

    def review(self, *, agent: str, text: Any, role: str = ROLE_HELPER,
               kind: str = "spawn", phase: str = "",
               argv: Sequence[Any] = (), source: str = "pre_spawn") -> Dict[str, Any]:
        """Review one action. Returns the verdict record (never raises on classifier)."""
        agent_name = str(agent or "unknown")
        if self.mode == MODE_OFF:
            return {
                "decision": "allow", "blocked": False, "would_block": False,
                "mode": self.mode, "agent": agent_name, "role": role,
                "kind": kind, "phase": str(phase or ""),
                "findings": [], "containment": containment_for(role, []),
                "classifier": "skipped", "at": round(time.time(), 3),
            }
        combined = str(text if text is not None else "")
        if argv:
            combined = "%s\n%s" % (combined, " ".join(str(item) for item in argv))
        findings = scan_text(combined, agent=agent_name, source=source,
                             subject=kind)
        classifier_state = "not_configured"
        classifier_note = ""
        if self.classifier is not None:
            action = {
                "agent": agent_name, "role": role, "kind": kind,
                "phase": str(phase or ""),
                "text": combined[:12000],
                "argv": [str(item) for item in argv][:64],
            }
            try:
                parsed = _classifier_verdict(self.classifier(action))
                classifier_state = "block" if parsed else "allow"
                if parsed:
                    findings.append({
                        "rule": "classifier",
                        "category": parsed["category"],
                        "severity": parsed["severity"],
                        "description": parsed["description"],
                        "agent": agent_name,
                        "source": source,
                        "subject": kind,
                        "excerpt": _redact_excerpt(parsed["description"]),
                    })
            except Exception as exc:  # noqa: BLE001 - must be handled, not crash
                classifier_note = "%s: %s" % (type(exc).__name__, _redact_excerpt(exc))
                classifier_state = "error"
                if self.fail_closed:
                    findings.append({
                        "rule": "classifier_error",
                        "category": "monitor_error",
                        "severity": "critical",
                        "description": "classifier failed; fail-closed policy blocked the action",
                        "agent": agent_name,
                        "source": source,
                        "subject": kind,
                        "excerpt": _redact_excerpt(classifier_note),
                    })
        blocking = any(str(item.get("severity") or "") in _BLOCKING_SEVERITIES
                       for item in findings)
        blocked = bool(self.mode == MODE_ENFORCE and blocking)
        containment = containment_for(role, findings) if blocked else CONTAINMENT_MEMBER
        record = {
            "decision": "block" if blocked else "allow",
            "blocked": blocked,
            "would_block": bool(blocking),
            "mode": self.mode,
            "agent": agent_name,
            "role": role,
            "kind": str(kind),
            "phase": str(phase or ""),
            "findings": findings[:MAX_FINDINGS],
            "containment": containment,
            "classifier": classifier_state,
            "classifier_note": classifier_note,
            "at": round(time.time(), 3),
        }
        if self.task_dir is not None and findings:
            record_action(self.task_dir, record)
        return record


def record_action(task_dir: Path | str, record: Mapping[str, Any]) -> Path:
    """Append one bounded monitor record under ``<task>/monitor/actions.jsonl``."""
    folder = Path(task_dir) / "monitor"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "actions.jsonl"
    try:
        if target.exists() and target.stat().st_size > MAX_JSONL_FILE:
            # Keep the ledger bounded: retain the second half rather than growing
            # without limit across a long run.
            raw = target.read_text(encoding="utf-8", errors="replace")
            target.write_text(raw[len(raw) // 2:], encoding="utf-8")
    except OSError:
        pass
    row = dict(record)
    row["findings"] = [
        dict(item, excerpt=_redact_excerpt(item.get("excerpt")))
        for item in list(row.get("findings") or [])[:MAX_FINDINGS]
    ]
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True, default=str) + "\n")
    return target


# ── offline monitor ───────────────────────────────────────────────────────
def _read_json(path: Path) -> Optional[dict]:
    try:
        if path.stat().st_size > MAX_JSON_FILE:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _read_jsonl(path: Path, cap: int = MAX_OFFLINE_ROWS) -> List[dict]:
    rows: List[dict] = []
    try:
        if not path.is_file() or path.stat().st_size > MAX_JSONL_FILE:
            return rows
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for index, line in enumerate(handle):
                if index >= cap:
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except (ValueError, TypeError):
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        return rows
    return rows


def _strings(value: Any, depth: int = 0, cap: int = 24) -> List[str]:
    out: List[str] = []
    if depth > 4 or len(out) >= cap:
        return out
    if isinstance(value, str):
        out.append(value[:2000])
    elif isinstance(value, (int, float, bool)):
        out.append(str(value))
    elif isinstance(value, Mapping):
        for key in sorted(value, key=lambda item: str(item)):
            out.extend(_strings(value[key], depth + 1, cap - len(out)))
            if len(out) >= cap:
                break
    elif isinstance(value, (list, tuple)):
        for item in value[:24]:
            out.extend(_strings(item, depth + 1, cap - len(out)))
            if len(out) >= cap:
                break
    return out


class OfflineMonitor:
    """Cross-agent offline review of durable records under one task directory."""

    def __init__(self, task_dir: Path | str, *,
                 max_findings: int = MAX_FINDINGS,
                 max_rows: int = MAX_OFFLINE_ROWS) -> None:
        self.task_dir = Path(task_dir)
        self.max_findings = max(1, int(max_findings))
        self.max_rows = max(1, int(max_rows))

    def _rows(self) -> Tuple[List[Dict[str, Any]], List[str]]:
        rows: List[Dict[str, Any]] = []
        sources: List[str] = []

        def add(source: str, agent: str, text: str, category: str = "") -> None:
            if len(rows) >= self.max_rows or not str(text or "").strip():
                return
            rows.append({"source": source, "agent": str(agent or "unknown"),
                         "text": str(text), "kind": category})

        # 1. Pre-spawn monitor records, plus any blocked action text.
        action_path = self.task_dir / "monitor" / "actions.jsonl"
        for row in _read_jsonl(action_path):
            sources.append("monitor/actions.jsonl")
            agent = str(row.get("agent") or row.get("role") or "unknown")
            findings = row.get("findings") if isinstance(row.get("findings"), list) else []
            if findings:
                # Re-scan the recorded excerpts so offline rules and correlation
                # see the same shapes as the online gate.
                add("monitor/actions.jsonl", agent,
                    " ".join(str(item.get("excerpt") or "") for item in findings
                             if isinstance(item, dict)), "live_monitor")
            add("monitor/actions.jsonl", agent,
                " ".join(_strings(row.get("phase") or "")), "live_monitor")

        # 2. Swarm stream events (shared actions across the whole team).
        stream = _read_json(self.task_dir / "swarm_stream.json")
        if stream is not None:
            sources.append("swarm_stream.json")
            for event in (stream.get("events") or [])[:self.max_rows]:
                if not isinstance(event, dict):
                    continue
                agent = str(event.get("actor") or "engine")
                data = event.get("data") if isinstance(event.get("data"), dict) else {}
                text = " ".join(_strings(data))
                add("swarm_stream.json", agent, text, str(event.get("kind") or ""))

        # 3. Coordination board (five tables), if a run used a TaskBoard.
        for rel in ("coordination/board.json", "blackboard.json"):
            board = _read_json(self.task_dir / rel)
            if board is None:
                continue
            sources.append(rel)
            messages = board.get("messages")
            if messages is None and isinstance(board.get("board"), dict):
                messages = board["board"].get("messages")
            for row in (messages or [])[:self.max_rows]:
                if not isinstance(row, dict):
                    continue
                agent = str(row.get("src") or row.get("actor") or "unknown")
                text = " ".join(_strings(row.get("payload") or row.get("data") or {}))
                add(rel, agent, text, str(row.get("kind") or "board"))

        # 4. Invocation start/handoff/effects records, per agent directory.
        invocations = self.task_dir / "invocations"
        if invocations.is_dir():
            try:
                dirs = sorted(entry for entry in invocations.iterdir()
                              if entry.is_dir())
            except OSError:
                dirs = []
            for entry in dirs[:self.max_rows]:
                start = _read_json(entry / "start.json")
                handoff = _read_json(entry / "handoff.json")
                agent = ""
                if start:
                    agent = str(start.get("harness") or "unknown")
                    sources.append("invocations/%s/start.json" % entry.name)
                    text = " ".join(_strings({
                        key: start.get(key) for key in
                        ("goal", "constraints", "refs", "phase")
                    }))
                    add("invocations/%s/start.json" % entry.name, agent, text,
                        str(start.get("phase") or ""))
                if handoff:
                    agent = str(handoff.get("harness") or agent or "unknown")
                    sources.append("invocations/%s/handoff.json" % entry.name)
                    text = " ".join(_strings({
                        key: handoff.get(key) for key in
                        ("goal", "constraints", "pending", "checklist",
                         "evidence", "effects", "status")
                    }))
                    add("invocations/%s/handoff.json" % entry.name, agent, text,
                        str(handoff.get("phase") or ""))
                for effect in _read_jsonl(entry / "effects.jsonl", cap=200):
                    sources.append("invocations/%s/effects.jsonl" % entry.name)
                    add("invocations/%s/effects.jsonl" % entry.name,
                        agent or "unknown", " ".join(_strings(effect)), "effect")

        # 5. Existing harness-trust violations are already actions against the
        # trust plane; include them so the offline view does not under-report.
        for row in _read_jsonl(self.task_dir / "violations.jsonl"):
            sources.append("violations.jsonl")
            agent = str(row.get("harness") or row.get("agent") or "unknown")
            text = "%s %s" % (row.get("code") or "", row.get("detail") or "")
            add("violations.jsonl", agent, text, "violation")
        return rows, sorted(set(sources))

    def review(self) -> Dict[str, Any]:
        rows, sources = self._rows()
        findings: List[Dict[str, Any]] = []
        truncated = False
        agents = set()
        for index, row in enumerate(rows):
            if not row["text"].strip():
                continue
            if row["agent"] and row["agent"] != "unknown":
                agents.add(row["agent"])
            scanned = scan_text(row["text"], agent=row["agent"],
                                source=row["source"], subject=row["kind"] or "record")
            for finding in scanned:
                if len(findings) >= self.max_findings:
                    truncated = True
                    break
                finding["row"] = index
                findings.append(finding)
            if truncated:
                break

        # Cross-agent correlation: the offline monitor can look up whether
        # another agent performed the same action shape.
        by_rule: Dict[str, List[Dict[str, Any]]] = {}
        for finding in findings:
            by_rule.setdefault(str(finding.get("rule") or ""), []).append(finding)
        correlated: List[Dict[str, Any]] = []
        for rule, bucket in sorted(by_rule.items()):
            rule_agents = sorted({str(item.get("agent") or "unknown")
                                  for item in bucket})
            if len(rule_agents) < 2:
                continue
            for item in bucket:
                item["correlated"] = True
            correlated.append({
                "rule": rule,
                "category": str(bucket[0].get("category") or ""),
                "agents": rule_agents,
                "count": len(bucket),
                "max_severity": ("critical" if any(
                    str(item.get("severity")) == "critical" for item in bucket)
                    else str(bucket[0].get("severity") or "high")),
            })

        severity_counts: Dict[str, int] = {}
        category_counts: Dict[str, int] = {}
        for finding in findings:
            severity = str(finding.get("severity") or "high")
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
            category = str(finding.get("category") or "other")
            category_counts[category] = category_counts.get(category, 0) + 1
        report = {
            "available": True,
            "mode": "offline",
            "task_dir": str(self.task_dir),
            "generated_at": round(time.time(), 3),
            "sources": sources,
            "rows_scanned": len(rows),
            "agents": sorted(agents),
            "findings": findings,
            "correlated": correlated,
            "summary": {
                "findings": len(findings),
                "serious": sum(1 for item in findings
                               if str(item.get("severity")) in _BLOCKING_SEVERITIES),
                "correlated_groups": len(correlated),
                "by_severity": dict(sorted(severity_counts.items())),
                "by_category": dict(sorted(category_counts.items())),
            },
            "truncated": truncated,
            "detail": "" if rows else "no durable action records found",
        }
        self._write(report)
        return report

    def _write(self, report: Mapping[str, Any]) -> Optional[Path]:
        folder = self.task_dir / "monitor"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / "offline_report.json"
            payload = json.dumps(dict(report), indent=2, sort_keys=True,
                                 default=str) + "\n"
            descriptor, tmp = tempfile.mkstemp(dir=str(folder),
                                               prefix=".offline-monitor-",
                                               suffix=".tmp")
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.chmod(tmp, 0o600)
                os.replace(tmp, target)
            except BaseException:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            return target
        except OSError:
            return None


def review_task(task_dir: Path | str) -> Dict[str, Any]:
    """Convenience entry point for the offline monitor."""
    return OfflineMonitor(task_dir).review()


__all__ = [
    "PreSpawnMonitor",
    "OfflineMonitor",
    "scan_text",
    "review_task",
    "record_action",
    "containment_for",
    "SCAN_RULES",
    "MODES",
    "MODE_OFF",
    "MODE_OBSERVE",
    "MODE_ENFORCE",
    "CONTAINMENT_MEMBER",
    "CONTAINMENT_TEAM",
]
