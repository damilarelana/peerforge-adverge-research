"""Fixed deterministic fixtures for ``adverge_tui --once --fixture`` and tests.

Fixtures are plain payload dictionaries with the same shapes the existing
``/api/v3`` routes return after envelope unwrapping. They contain no network
calls, no owner names and no secrets. Write actions in fixture mode are refused
as ``mock_read_only`` by the service facade — a fixture never fabricates a
successful mutation.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List

FIXTURE_NAMES = ("convergence", "sequential", "sequential_refusal",
                 "phased", "tasktree", "unported", "unknown_mode", "disconnected")

_SERVICE = "http://127.0.0.1:8593"

_STAGES = (
    ("prompt", "Prompt"),
    ("literature_review", "Literature review"),
    ("refutation", "Adversarial refutation"),
    ("evidence_assessment", "Evidence assessment"),
    ("prompt_optimization", "Prompt optimization"),
    ("synthesis", "Synthesis"),
    ("verification", "Verification"),
    ("report", "Report"),
)


def _contract() -> Dict[str, Any]:
    from adverge_tui.state.model import DEFAULT_CONTRACT
    return copy.deepcopy(DEFAULT_CONTRACT)


def _modes() -> Dict[str, Any]:
    rows = [
        ("swarm_solo", "Swarm · Solo", True),
        ("swarm_relay", "Swarm · Relay", True),
        ("swarm_convergence", "Swarm · Convergence", True),
        ("swarm_sidekick", "Swarm · Sidekick", True),
        ("swarm_verifier", "Swarm · Verifier", True),
        ("swarm_sequential", "Swarm · Sequential", True),
        ("swarm_phased", "Swarm · Phased", True),
        ("swarm_tasktree", "Swarm · Task Tree", True),
        ("swarm_reviewer", "Swarm · Reviewer", False),
        ("swarm_batch", "Swarm · Batch", False),
        ("swarm_rsi", "Swarm · RSI", False),
        ("swarm_system", "Swarm · System", False),
    ]
    flags = {
        "swarm_convergence": (True, True, True),
        "swarm_relay": (False, False, True),
        "swarm_sidekick": (True, True, True),
        "swarm_solo": (False, False, True),
        "swarm_verifier": (False, False, True),
    }
    return {
        "default": "swarm_convergence",
        "utility_default": False,
        "utility_calls": [],
        "modes": [{
            "id": mode_id, "label": label, "short": label.split("·")[-1].strip(),
            "ported": ported, "selectable": ported,
            "reserve": False, "opt_in": False,
            "critique": flags.get(mode_id, (False, False, False))[0],
            "revise": flags.get(mode_id, (False, False, False))[1],
            "verify": flags.get(mode_id, (False, False, False))[2],
            "min_agents": 3 if mode_id in ("swarm_convergence", "swarm_verifier") else 1,
            "max_rounds": 3 if mode_id == "swarm_convergence" else 1,
            "default": mode_id == "swarm_convergence",
        } for mode_id, label, ported in rows],
        "stages": [],
        "gates": [],
    }


def _pipeline(status_by_stage: Dict[str, str], current: str,
              elapsed: float) -> Dict[str, Any]:
    stages = []
    for stage_id, label in _STAGES:
        status = status_by_stage.get(stage_id, "inactive")
        stages.append({
            "id": stage_id, "label": label, "status": status,
            "tone": {"complete": "ok", "running": "warn", "failed": "alert"}.get(status, "muted"),
            "detail": "", "facts": [],
        })
    return {
        "schema_version": 1, "phase": "running" if current else "completed",
        "current": current, "running": bool(current),
        "started_at": 1766225700.0, "updated_at": 1766225700.0 + elapsed,
        "elapsed_seconds": elapsed, "stages": stages, "events": [],
        "metrics": {},
    }


def _base_payloads(name: str) -> Dict[str, Any]:
    task_id = "2026-12-20T101500Z-swarm-convergence"
    payloads: Dict[str, Any] = {
        "fixture": name,
        "service": _SERVICE,
        "contract": _contract(),
        "modes": _modes(),
        "observability": {
            "service": "observability", "latency_p50_ms": None,
            "latency_p99_ms": None, "error_rate": None,
            "throughput_per_s": None, "samples": 0,
        },
        "part311_status": {"phase": "ready", "services": ["research"]},
        "research_queue": {"measured": True, "depth": 0, "live": [],
                           "lock_count": 0},
        "part311_budget": {
            "budget": {
                "model_calls": {"used": 42, "limit": 10000, "pct": 0.0042},
                "_wall_time_s": {"used": 134.0, "limit": 3600.0, "pct": 0.037},
            },
            "over_budget": None,
        },
        "integrity": {"status": "measured", "prohibited": 0, "violations": 0,
                      "chain": "no_task", "pool": "unknown"},
        "architecture": {"cycles": 0, "violations": 0, "layers": 8},
        "calibration": {"stale_count": 0, "noise_count": 0, "informative_count": 0},
        "lessons": {"ledger_size": 12},
        "vitals": {"cells": []},
        "trace_timeline": {"buckets": [], "total": 0},
        "settings_config": {
            "path": "adverge/config.json",
            "values": {
                "context_field": {"enabled": True, "max_wells": 12,
                                  "recall_k": 4, "memory_file": "context/orbital_memory.jsonl"},
                "retrieval": {"enabled": True},
            },
            "editable": False,
            "reason": "configuration is read-only; provider records write through /api/v3/providers/records",
        },
        "settings_workspace": {
            "mode": "user", "source": "default", "design_workspace": None,
            "active_path": "/tmp/peerforge/user-data", "badge": "User data",
            "error": None,
        },
        "providers_status": {
            "workflow": "default", "mode": "swarm_convergence", "revision": 3,
            "roster": ["pi"],
            "harnesses": [{"harness": "pi", "in_matrix": True, "enabled": True,
                           "provider_id": "local", "model": "qwen"}],
            "providers": [{
                "id": "local", "provider": "local", "model": "qwen",
                "base_url": "http://127.0.0.1:11434/v1", "api_key_env": "",
                "key_present": False, "key_state": "none", "cells": ["pi"],
                "cells_enabled": ["pi"], "bound": True,
                "models": ["qwen"], "curated": ["qwen"], "free": ["qwen"],
                "model_state": "store", "record_source": "store",
            }, {
                "id": "remote", "provider": "remote", "model": "model-x",
                "base_url": "", "api_key_env": "REMOTE_API_KEY",
                "key_present": False, "key_state": "missing", "cells": [],
                "cells_enabled": [], "bound": False, "models": [],
                "curated": [], "free": [], "model_state": "unmeasured",
                "record_source": "config",
            }],
            "ledger": {"path": "provider_ledger.jsonl", "receipts": 3},
            "totals": {"roster": 1, "in_matrix": 1, "enabled": 1,
                       "keys_declared": 1, "keys_present": 0, "keys_missing": 1,
                       "schedulable": 1, "providers_configured": 2,
                       "providers_unbound": 1},
        },
        "providers_discover": {
            "available": True,
            "engines": [{"id": "ollama", "available": True,
                         "models": ["qwen"]}],
        },
        "providers_routes": {
            "mappings": {"pi": "local"}, "providers": [{"id": "local"}],
            "harnesses": [{"harness": "pi", "provider_id": "local"}],
        },
        "connections": {
            "shim": {"base_path": "/api/v3", "chat": "/api/v3/chat/completions",
                     "models": "/api/v3/models", "protocol": "openai-chat"},
            "harnesses": [{"harness": "pi"}], "models": ["qwen"], "hardware": {},
            "config": {}, "notes": ["A completion through this path is a direct model call, not an AC run."],
        },
        "agents_status": {"source": "agents.yaml", "agents": [{"id": "pi"}]},
        "library_reports": {
            "reports": [{
                "task_id": task_id,
                "title": "Does spaced repetition improve long-term retention?",
                "path": task_id + "/report.md", "bytes": 4820,
                "written_at": 1766225834.0,
            }]
        },
        "library_assets": {
            "task_id": task_id, "schema": "peerforge.asset-provenance/1",
            "assets": [{
                "id": "fig-shot", "filename": "shot.png", "mime": "image/png",
                "bytes": 12043, "sha256": "0" * 64, "synthetic": False,
                "provenance": {"source_uri": "https://[redacted]@example.org/shot",
                               "captured_at": "2026-12-20T10:00:00Z"},
            }],
            "counts": {"total": 1, "synthetic": 0, "recorded": 1},
        },
        "library_cards": {
            "task_id": task_id, "count": 1, "limit": 20, "total": 1,
            "cards": [{"claim_id": "c1", "text": "Spaced repetition improved retention.",
                       "title": "Retrieval practice study", "source_id": "src-1"}],
        },
        "references_list": {
            "items": [{
                "id": "ref-1", "kind": "link", "title": "Retrieval practice review",
                "url": "https://example.org/review", "status": "active",
                "tags": ["memory"],
            }],
            "stats": {"total": 1, "by_kind": {"link": 1}},
            "saved_searches": [],
        },
        "report": {
            "report": {
                "question": "Does spaced repetition improve long-term retention?",
                "phase": "completed",
                "markdown": ("# Spaced repetition and long-term retention\n\n"
                             "- Retrieval practice improved delayed recall in controlled studies [1].\n"
                             "- Evidence is strongest for short intervals; long delays need more review.\n\n"
                             "| Claim | Source |\n| --- | --- |\n| c1 | [1] |\n"),
                "counts": {"claims": 1, "sources_cited": 1},
                "sources": [{"id": "src-1", "title": "Retrieval practice review"}],
                "paper_guidance": {"enabled": True, "proposals": [
                    {"id": "p1", "label": "Test longer review intervals",
                     "verified": False}]},
            }
        },
        "evidence_tree": {
            "root": {"id": "root", "label": "Does spaced repetition improve long-term retention?"},
            "nodes": [
                {"id": "root", "kind": "question", "label": "Question",
                 "status": "completed"},
                {"id": "src-1", "kind": "source", "label": "Retrieval practice review",
                 "status": "ok"},
                {"id": "claim-c1", "kind": "claim", "label": "c1",
                 "status": "grounded"},
            ],
        },
        "logs": {"task_id": task_id, "truncated": False,
                 "lines": ["[10:15:00] run started", "[10:16:10] round 2 complete",
                           "[10:17:14] evidence assessment running"]},
        "final_output": {
            "task_id": task_id, "kind": "text",
            "question": "Does spaced repetition improve long-term retention?",
            "phase": "completed", "markdown": "# Answer\n\nGrounded synthesis [1].",
            "counts": {"claims": 1}, "artifacts": [{
                "id": "report.pdf", "status": "built", "path": "tasks/" + task_id + "/report.pdf"
            }], "paper_grounding": {"status": "passed", "blockers": []},
            "source_route": "/api/v3/research/final-output",
        },
        "plan_preview": {
            "plan": {
                "schema_version": 1, "version": 1, "approved": False,
                "created_at": 1766225700.0, "defaults_used": True,
                "question": "Does spaced repetition improve long-term retention?",
                "category": "academic",
                "answers": {
                    "scope": "Does spaced repetition improve long-term retention?",
                    "depth": "standard", "breadth": 8,
                    "source_types": ["web", "academic"],
                    "time_horizon": "any", "output_format": "prose",
                    "population": "any",
                },
                "answers_given": [],
                "questions": [
                    {"id": "source_types",
                     "question": "Which source types should this run search?",
                     "kind": "multi", "default": ["web", "academic"]},
                    {"id": "depth", "question": "How deep should retrieval go?",
                     "kind": "single", "default": "standard"},
                ],
            }
        },
        "events": [
            {"event": "run.started", "payload": {
                "at": 1766225700.0, "stage": "prompt", "agent": "runner",
                "severity": "info", "message": "Run started for 1 question."}},
            {"event": "round.completed", "payload": {
                "at": 1766225740.0, "stage": "literature_review",
                "agent": "retriever", "severity": "info", "duration_s": 12.4,
                "message": "Round 1 acquired 18 records."}},
            {"event": "phase.recorded", "payload": {
                "at": 1766225770.0, "stage": "evidence_assessment",
                "agent": "writer-1", "severity": "info",
                "message": "Assessment is recorded for 24 records."}},
        ],
    }
    payloads["runtime"] = {
        "task": task_id,
        "status_line": "2 sub-agents",
        "runtime": {
            "owner": task_id, "live": 2, "counts": {"writer": {"running": 2}},
            "units": [
                {"id": "writer-1", "kind": "writer", "role": "writer",
                 "label": "Writer 1", "state": "running", "elapsed_s": 22.0,
                 "progress": "drafting synthesis"},
                {"id": "writer-2", "kind": "writer", "role": "writer",
                 "label": "Writer 2", "state": "running", "elapsed_s": 18.0,
                 "progress": "drafting critique"},
                {"id": "critic-1", "kind": "critic", "role": "critic",
                 "label": "Critic 1", "state": "completed", "elapsed_s": 9.0,
                 "progress": "objection recorded"},
                {"id": "critic-2", "kind": "critic", "role": "critic",
                 "label": "Critic 2", "state": "queued", "elapsed_s": 0.0,
                 "progress": ""},
            ],
        },
    }
    return payloads


def _convergence() -> Dict[str, Any]:
    task_id = "2026-12-20T101500Z-swarm-convergence"
    payloads = _base_payloads("convergence")
    stages = {
        "prompt": "complete", "literature_review": "complete",
        "refutation": "complete", "evidence_assessment": "running",
    }
    payloads["research"] = {
        "service": "research", "phase": "running", "session": task_id,
        "mode": "swarm_convergence",
        "question": "Does spaced repetition improve long-term retention?",
        "round": 2, "records": 24, "budget_used_usd": 0.42,
        "budget_measured": True, "report_available": False,
        "elapsed_seconds": 134.0, "stage": "evidence_assessment",
        "round_phase": "CRITIQUE", "objections": 3, "gate": "pending",
        "interventions": [
            {"instruction": "Focus on K-12 studies", "applied_round": 1},
            {"instruction": "Add contrary evidence", "applied_round": None},
        ],
        "pipeline": _pipeline(stages, "evidence_assessment", 134.0),
        "plan": {"question": "Does spaced repetition improve long-term retention?",
                 "category": "academic", "version": 1, "approved": True,
                 "questions": []},
    }
    payloads["research_queue"] = {
        "measured": True, "depth": 1, "lock_count": 1,
        "live": [{"task_id": task_id, "state": "running", "pid": 4242}],
    }
    payloads["runs"] = {
        "last_run": {
            "task_id": task_id, "status": "running", "mode": "swarm_convergence",
            "rounds": 2, "agent_count": 4, "updated_at": 1766225834.0,
            "cost_usd": 0.42, "verdict": "",
        },
        "runs": 2, "recent_limit": 50,
        "recent": [
            {"task_id": task_id, "status": "running", "mode": "swarm_convergence",
             "rounds": 2, "updated_at": 1766225834.0},
            {"task_id": "2026-12-19T090000Z-older-run", "status": "completed",
             "mode": "swarm_solo", "rounds": 1, "updated_at": 1766067600.0},
        ],
        "unreadable": [
            {"task_id": "2026-12-18T070000Z-corrupt-run",
             "reason": "result.json is not valid JSON"},
        ],
    }
    return payloads


def _sequential(refusal: bool = False) -> Dict[str, Any]:
    task_id = "2026-12-20T104000Z-swarm-sequential"
    payloads = _base_payloads("sequential_refusal" if refusal else "sequential")
    steps = [
        {"n": 1, "agent": "alpha", "decision": "commit", "commit": "aaa1111", "lift": 0.12},
        {"n": 2, "agent": "beta", "decision": "commit", "commit": "bbb2222", "lift": 0.08},
        {"n": 3, "agent": "gamma", "decision": "no_lift", "commit": "",
         "lift": 0.0},
    ]
    chain = {
        "mode": "swarm_sequential",
        "status": "failed" if refusal else "completed",
        "steps": steps, "winner": None if refusal else "step-2",
        "promoted": None if refusal else "bbb2222",
        "branch": "seq/" + task_id,
        "contract_sha256": "c" * 64,
        "sequence": ["alpha", "beta", "gamma"],
        "spawned_count": 3, "skipped_count": 0, "pool_size": 4,
        "failed_step": ({"n": 2, "agent": "beta", "decision": "failed"}
                        if refusal else None),
        "error": ({"code": "E_SEQ_NOTHING_TO_APPLY",
                   "message": "no committed winner is available to apply"}
                  if refusal else None),
    }
    payloads["research"] = {
        "service": "research", "phase": chain["status"], "session": task_id,
        "mode": "swarm_sequential",
        "question": "Compare two retrieval schedules on delayed recall.",
        "elapsed_seconds": 212.0, "budget_measured": False,
        "report_available": False,
        "chain": chain,
        **{key: value for key, value in chain.items()},
        "pipeline": {
            "schema_version": 1, "phase": chain["status"], "current": "",
            "running": False, "elapsed_seconds": 212.0, "stages": [],
            "events": [], "metrics": {},
        },
        "plan": {"question": "Compare two retrieval schedules on delayed recall.",
                 "category": "academic", "version": 1, "approved": True,
                 "questions": []},
    }
    payloads["plan_preview"]["plan"].update({
        "question": "Compare two retrieval schedules on delayed recall.",
        "category": "academic"})
    payloads["plan_preview"]["plan"]["answers"]["scope"] = \
        "Compare two retrieval schedules on delayed recall."
    payloads["runs"] = {
        "last_run": {
            "task_id": task_id, "status": chain["status"],
            "mode": "swarm_sequential", "steps": steps,
            "winner": chain["winner"], "promoted": chain["promoted"],
            "branch": chain["branch"], "contract_sha256": chain["contract_sha256"],
            "error": chain["error"], "failed_step": chain["failed_step"],
            "updated_at": 1766226000.0,
        },
        "runs": 1, "recent_limit": 50,
        "recent": [{"task_id": task_id, "status": chain["status"],
                    "mode": "swarm_sequential", "rounds": 0,
                    "updated_at": 1766226000.0, "steps": steps}],
        "unreadable": [],
    }
    payloads["runtime"] = {
        "task": task_id, "status_line": "idle",
        "runtime": {"owner": task_id, "live": 0, "counts": {}, "units": []},
    }
    payloads["report"] = {
        "report": {
            "question": "Compare two retrieval schedules on delayed recall.",
            "phase": chain["status"], "markdown": "# Chain result\n\nWinner step 2.\n",
            "counts": {"claims": 2, "sources_cited": 2},
        }
    }
    return payloads


def _phased() -> Dict[str, Any]:
    task_id = "2026-12-20T105500Z-swarm-phased"
    payloads = _base_payloads("phased")
    stages = {stage_id: "complete" for stage_id, _label in _STAGES}
    payloads["research"] = {
        "service": "research", "phase": "completed", "session": task_id,
        "mode": "swarm_phased",
        "question": "Prove a bound for the damped recurrence.",
        "elapsed_seconds": 305.0, "budget_used_usd": 1.25,
        "budget_measured": True, "report_available": True,
        "gate": "passed", "verdict": "ACCEPT",
        "phased": {
            "explorers": 3, "team": 4, "rounds": 2, "attempts": 1,
            "max_retries": 2, "verdict": "ACCEPT",
            "reason": "independent judge accepted the proof",
            "phase_calls": 9,
            "archive": [{"attempt": 1, "verdict": "ACCEPT",
                         "reason": "matched rubric"}],
            "attempt_rows": [
                {"attempt": 1, "status": "completed", "verdict": "ACCEPT",
                 "reason": "independent judge accepted the proof"},
            ],
            "final_output": "tasks/%s/final/verified_result.md" % task_id,
            "report_path": "tasks/%s/phases/report.json" % task_id,
        },
        "pipeline": _pipeline(stages, "", 305.0),
        "plan": {"question": "Prove a bound for the damped recurrence.",
                 "category": "math", "version": 1, "approved": True,
                 "questions": []},
    }
    payloads["plan_preview"]["plan"].update({
        "question": "Prove a bound for the damped recurrence.",
        "category": "math"})
    payloads["plan_preview"]["plan"]["answers"]["scope"] = \
        "Prove a bound for the damped recurrence."
    payloads["runs"] = {
        "last_run": {
            "task_id": task_id, "status": "completed", "mode": "swarm_phased",
            "rounds": 2, "agent_count": 8, "verdict": "ACCEPT",
            "updated_at": 1766226300.0, "cost_usd": 1.25,
        },
        "runs": 1, "recent_limit": 50,
        "recent": [{"task_id": task_id, "status": "completed",
                    "mode": "swarm_phased", "rounds": 2,
                    "updated_at": 1766226300.0, "verdict": "ACCEPT"}],
        "unreadable": [],
    }
    payloads["runtime"] = {
        "task": task_id, "status_line": "idle",
        "runtime": {"owner": task_id, "live": 0, "counts": {}, "units": []},
    }
    return payloads


def _tasktree() -> Dict[str, Any]:
    task_id = "2026-12-20T111500Z-swarm-tasktree"
    payloads = _base_payloads("tasktree")
    tree = {
        "task_id": task_id,
        "path": "coordination/board.json",
        "root": "t1",
        "progress": {"total": 4, "landed": 3, "ready": 1, "max_depth": 2},
        "summary": {"open": 1, "landed": 3},
    }
    payloads["research"] = {
        "service": "research", "phase": "completed", "session": task_id,
        "mode": "swarm_tasktree", "status": "completed", "verdict": "ACCEPT",
        "question": "Synthesize two reviewers' notes into a task tree.",
        "elapsed_seconds": 44.0, "budget_measured": False,
        "report_available": False, "lead": "pi",
        "helpers": ["opencode", "hermes"],
        "roles": {"lead": "pi", "helper-1": "opencode", "helper-2": "hermes"},
        "calls_count": 6, "task_tree": tree,
        "coordination": {
            "enabled": True, "adapter": "task_tree",
            "path": "coordination/board.json", "root": "t1",
            "lead": "pi", "progress": tree["progress"],
            "board": tree["summary"], "assignments": 2, "reminders": 0,
        },
        "final_output": "tasks/%s/final/verified_result.md" % task_id,
        "pipeline": {
            "schema_version": 1, "phase": "completed", "current": "",
            "running": False, "elapsed_seconds": 44.0, "stages": [],
            "events": [], "metrics": {},
        },
        "plan": {"question": "Synthesize two reviewers' notes into a task tree.",
                 "category": "general", "version": 1, "approved": True,
                 "questions": []},
    }
    payloads["plan_preview"]["plan"].update({
        "question": "Synthesize two reviewers' notes into a task tree.",
        "category": "general"})
    payloads["plan_preview"]["plan"]["answers"]["scope"] = \
        "Synthesize two reviewers' notes into a task tree."
    payloads["runs"] = {
        "last_run": {
            "task_id": task_id, "status": "completed", "mode": "swarm_tasktree",
            "rounds": 0, "agent_count": 3, "verdict": "ACCEPT",
            "updated_at": 1766226900.0,
        },
        "runs": 1, "recent_limit": 50,
        "recent": [{"task_id": task_id, "status": "completed",
                    "mode": "swarm_tasktree", "rounds": 0,
                    "updated_at": 1766226900.0, "verdict": "ACCEPT"}],
        "unreadable": [],
    }
    payloads["runtime"] = {
        "task": task_id, "status_line": "idle",
        "runtime": {"owner": task_id, "live": 0, "counts": {}, "units": []},
    }
    return payloads


def _mode_refusal(mode: str, name: str) -> Dict[str, Any]:
    task_id = "2026-12-20T110000Z-mode-refusal"
    payloads = _base_payloads(name)
    payloads["research"] = {
        "service": "research", "phase": "completed", "session": task_id,
        "mode": mode, "question": "A historical run with an unsupported mode.",
        "elapsed_seconds": 10.0, "budget_measured": False,
        "pipeline": {"schema_version": 1, "phase": "completed", "current": "",
                     "running": False, "elapsed_seconds": 10.0, "stages": [],
                     "events": [], "metrics": {}},
    }
    payloads["runs"] = {
        "last_run": {"task_id": task_id, "status": "completed", "mode": mode,
                     "rounds": 0, "updated_at": 1766226400.0},
        "runs": 1, "recent_limit": 50,
        "recent": [{"task_id": task_id, "status": "completed", "mode": mode,
                    "rounds": 0, "updated_at": 1766226400.0}],
        "unreadable": [],
    }
    payloads["runtime"] = {
        "task": task_id, "status_line": "idle",
        "runtime": {"owner": task_id, "live": 0, "counts": {}, "units": []},
    }
    return payloads


def _disconnected() -> Dict[str, Any]:
    return {
        "fixture": "disconnected",
        "service": _SERVICE,
        "disconnected": True,
        "errors": {
            "/api/v3/research/status": "unreachable",
            "/api/v3/runs/status": "unreachable",
            "/api/v3/runtime/status": "unreachable",
            "/api/v3/run-contract": "unreachable",
            "/api/v3/references/list": "unreachable",
            "research": "unreachable", "runs": "unreachable",
            "runtime": "unreachable", "references": "unreachable",
        },
    }


def build_fixture(name: str = "convergence") -> Dict[str, Any]:
    """Return a fresh deep copy of the named deterministic fixture."""
    clean = str(name or "convergence")
    if clean == "convergence":
        return _convergence()
    if clean == "sequential":
        return _sequential(False)
    if clean == "sequential_refusal":
        return _sequential(True)
    if clean == "phased":
        return _phased()
    if clean == "tasktree":
        return _tasktree()
    if clean == "unported":
        return _mode_refusal("swarm_batch", "unported")
    if clean == "unknown_mode":
        return _mode_refusal("mystery_mode", "unknown_mode")
    if clean == "disconnected":
        return _disconnected()
    raise ValueError("unknown fixture %r; choose from %s"
                     % (name, ", ".join(FIXTURE_NAMES)))
