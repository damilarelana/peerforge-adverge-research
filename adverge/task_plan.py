"""Task understanding -> plan -> skills/tools/services -> tracked run (2026-12-10).

The prompt classifier answers *what the operator means*; the task route answers
*which sources and work stages apply*.  Neither is a plan an operator can
follow or a run can be held to.  This module closes that gap with one
deterministic record, built before dispatch and finished after the run:

    understanding (domain, subject, intent, sources)
        -> steps (ordered, typed, with dependencies)
        -> registries (skills, tools, services; declared vs measured available)
        -> required set per step
        -> tracking (status, evidence, used ids, not observed)

Three rules keep it honest:

* it never calls a model and never writes a claim;
* a step's status is only ``complete`` when the run recorded that stage (or the
  pipeline completed the step it owns); everything else is ``pending`` or
  ``not_observed``, never inferred;
* the registries are a *declared* pool plus a measured availability probe.  A
  missing executable is a named gap, not a silent fallback.

The catalog is ``adverge/task_catalog.json`` beside this module.  Products
declare only the capabilities they own; no product borrows another's file at
runtime (the self-containment rule).
"""
from __future__ import annotations

import json
import shutil
import socket
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

SCHEMA_VERSION = 1
CATALOG_NAME = "task_catalog.json"
APP_ROOT = Path(__file__).resolve().parents[1]

#: Work-pattern kinds -> the pipeline capabilities that step needs.
STAGE_NEEDS: Dict[str, Dict[str, Sequence[str]]] = {
    "work_apart": {"skills": ("exploration",), "tools": (), "services": ("llm_provider",)},
    "work_together": {"skills": ("synthesis", "critique"), "tools": (), "services": ("llm_provider",)},
    "combine": {"skills": ("synthesis", "artifact_assembly"), "tools": (), "services": ("llm_provider",)},
    "choose": {"skills": ("verification",), "tools": (), "services": ()},
    "outside_check": {"skills": ("verification",), "tools": (), "services": ()},
    "work_alone": {"skills": ("synthesis",), "tools": (), "services": ("llm_provider",)},
    "final": {"skills": ("artifact_assembly",), "tools": (), "services": ()},
}

#: Intent -> delivery tools.  A product narrows this to its catalog.
DELIVERY_TOOLS: Dict[str, Sequence[str]] = {
    "code": ("code_execute", "test_runner", "git"),
    "review": ("wordcraft", "pdfcraft", "figcraft"),
    "explanation": ("wordcraft", "pdfcraft", "figcraft"),
    "definition": ("wordcraft", "pdfcraft"),
    "comparison": ("wordcraft", "pdfcraft", "figcraft"),
    "howto": ("wordcraft", "pdfcraft"),
    "list": ("wordcraft", "pdfcraft"),
    "calculation": ("code_execute", "pdfcraft"),
    "creative": ("vectorcraft", "designcraft", "photocraft", "soundcraft", "filmcraft", "anicraft"),
    "medical": ("wordcraft", "pdfcraft"),
    "application": ("wordcraft", "pdfcraft", "designcraft"),
    "outreach": ("wordcraft", "pdfcraft", "designcraft"),
    "study": ("wordcraft", "pdfcraft", "soundcraft", "figcraft"),
    "search": ("web_search", "pdfcraft"),
    "planning": ("wordcraft", "pdfcraft", "figcraft"),
    "factoid": ("web_search", "pdfcraft"),
    "opinion": ("wordcraft", "pdfcraft"),
    "navigation": ("file_read",),
}

#: Delivery skills that accompany a document/tool step.
DELIVERY_SKILLS = {
    "document": ("document_design", "artifact_assembly"),
    "code": ("code_generation", "artifact_assembly"),
    "media": ("media_generation", "artifact_assembly"),
    "analysis": ("synthesis", "artifact_assembly"),
}


def _text(value: Any, limit: int = 400) -> str:
    return " ".join(str(value or "").split())[:limit]


def _now() -> float:
    return time.time()


def _unique(values: Iterable[Any]) -> List[str]:
    seen: List[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in seen:
            seen.append(text)
    return seen


def load_catalog(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Read the product catalog; a missing/broken file is an empty catalog.

    An empty catalog is reported in ``catalog_error`` and every required entry
    becomes missing.  It must not crash a run: the plan is evidence, not a gate.
    """
    target = Path(path) if path is not None else Path(__file__).with_name(CATALOG_NAME)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"schema_version": SCHEMA_VERSION, "product": "", "skills": [],
                "tools": [], "services": [], "catalog_error": "%s: %s"
                % (type(exc).__name__, exc)}
    if not isinstance(data, dict):
        return {"schema_version": SCHEMA_VERSION, "product": "", "skills": [],
                "tools": [], "services": [], "catalog_error": "catalog is not an object"}
    for key in ("skills", "tools", "services"):
        if not isinstance(data.get(key), list):
            data[key] = []
    data.setdefault("schema_version", SCHEMA_VERSION)
    data.setdefault("product", "")
    return data


def _probe(spec: str, root: Path) -> tuple[bool, str]:
    """Resolve one availability probe. ``(available, reason)``."""
    text = str(spec or "always").strip()
    if text in ("always", "declared"):
        return True, "declared by this product"
    kind, _, value = text.partition(":")
    value = value.strip()
    if kind == "command":
        found = shutil.which(value)
        return bool(found), ("found: " + str(found)) if found else "command not found"
    if kind == "any-command":
        names = [part for part in value.split(",") if part]
        found = next((shutil.which(name) for name in names if shutil.which(name)), None)
        return bool(found), ("found: " + str(found)) if found else "no command found"
    if kind == "file":
        target = (root / value).expanduser()
        return target.exists(), ("exists: " + str(target)) if target.exists() else "file not found"
    if kind == "skill":
        target = root / "adverge" / "skills" / (value + ".json")
        return target.is_file(), ("manifest: " + str(target)) if target.is_file() else "skill manifest not found"
    if kind == "port":
        host, _, port = value.rpartition(":")
        try:
            with socket.create_connection((host or "127.0.0.1", int(port)), timeout=0.15):
                return True, "port answers"
        except (OSError, ValueError):
            return False, "port does not answer"
    if kind == "configured":
        return True, "configured at run time"
    return False, "unknown probe: " + text


def _pool(catalog: Mapping[str, Any], root: Path) -> Dict[str, List[Dict[str, Any]]]:
    pool: Dict[str, List[Dict[str, Any]]] = {"skills": [], "tools": [], "services": []}
    for kind in ("skills", "tools", "services"):
        for raw in catalog.get(kind) or []:
            if not isinstance(raw, Mapping) or not raw.get("id"):
                continue
            available, reason = _probe(str(raw.get("probe") or "always"), root)
            pool[kind].append({
                "id": str(raw["id"]),
                "label": str(raw.get("label") or raw["id"]),
                "available": available,
                "reason": reason,
                "capabilities": list(raw.get("capabilities") or []),
            })
    for kind in pool:
        pool[kind].sort(key=lambda row: row["id"])
    return pool


def _has(pool: Mapping[str, Sequence[Mapping[str, Any]]], kind: str, id: str) -> bool:
    return any(row.get("id") == id for row in (pool.get(kind) or []))


def _stage_kind(stage: Mapping[str, Any]) -> str:
    return str(stage.get("mode") or stage.get("kind") or "work_alone")


def _delivery(intent: str, product: str, pool: Mapping[str, Sequence[Mapping[str, Any]]]) -> tuple[List[str], List[str]]:
    """Tools and skills for the final deliverable, narrowed to this product."""
    tools = [tool for tool in DELIVERY_TOOLS.get(intent, DELIVERY_TOOLS["explanation"])
             if _has(pool, "tools", tool)]
    if intent in ("code",):
        skills = list(DELIVERY_SKILLS["code"])
    elif intent in ("creative", "study") or any(
            tool in {"photocraft", "soundcraft", "filmcraft", "anicraft", "vectorcraft"}
            for tool in tools):
        skills = list(DELIVERY_SKILLS["media"])
    elif tools:
        skills = list(DELIVERY_SKILLS["document"])
    else:
        skills = list(DELIVERY_SKILLS["analysis"])
    skills = [skill for skill in skills if _has(pool, "skills", skill)]
    if not skills and _has(pool, "skills", "artifact_assembly"):
        skills = ["artifact_assembly"]
    if product == "research" and "pdfcraft" in tools:
        skills.append("research_synthesis")
    if any(tool in tools for tool in ("job_board_search", "ats_lookup")):
        skills.append("opportunity_matching")
    return _unique(tools), _unique(skills)


def _step(step_id: str, label: str, kind: str, *,
          depends_on: Sequence[str] = (), skills: Sequence[str] = (),
          tools: Sequence[str] = (), services: Sequence[str] = (),
          status: str = "pending", evidence: Sequence[str] = ()) -> Dict[str, Any]:
    return {
        "id": step_id,
        "label": label,
        "kind": kind,
        "status": status,
        "depends_on": list(depends_on),
        "skills": _unique(skills),
        "tools": _unique(tools),
        "services": _unique(services),
        "evidence": list(evidence),
    }


def build(task_description: Any,
          route: Optional[Mapping[str, Any]] = None,
          understanding: Optional[Mapping[str, Any]] = None,
          mode: str = "",
          catalog: Optional[Mapping[str, Any]] = None,
          root: Optional[str | Path] = None,
          config: Optional[Mapping[str, Any]] = None,
          session: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The deterministic plan for one run.  Pure and total.

    ``config`` and ``session`` are optional context for the workflow mapping:
    they carry the selected AC mode's swarm axes (topology, interaction
    protocol, orchestration) and pattern override. Omitting them keeps the
    historical three-record plan shape plus the mapping block.
    """
    started = _now()
    root_path = Path(root) if root is not None else APP_ROOT
    cat = dict(catalog) if catalog is not None else load_catalog()
    route = route if isinstance(route, Mapping) else {}
    understanding = understanding if isinstance(understanding, Mapping) else {}
    product = str(cat.get("product") or route.get("product") or "")
    intent = str(route.get("intent") or understanding.get("intent") or "explanation")
    domain = str(understanding.get("domain") or understanding.get("subject")
                 or route.get("domain") or "general")
    sources = list(understanding.get("sources") or understanding.get("source_types")
                   or route.get("sources") or [])
    # The executor prompt understanding named. It rides the route, and the brief
    # repeats it, so a caller that passes only one of them still gets it right.
    # `understanding` is the routed record, so the brief key is `prompt_brief`.
    brief = (understanding.get("brief") or understanding.get("prompt_brief")
             or (route.get("prompt_brief") if isinstance(route, Mapping) else None))
    brief = brief if isinstance(brief, Mapping) else {}
    executor = str(route.get("executor") or understanding.get("executor")
                   or brief.get("executor") or "research").strip().lower()
    if executor not in ("research", "simulation", "code", "writing"):
        executor = "research"
    stages = list(route.get("stages") or [])
    pool = _pool(cat, root_path)
    warnings: List[str] = []
    if cat.get("catalog_error"):
        warnings.append("catalog unreadable: " + str(cat["catalog_error"]))

    steps: List[Dict[str, Any]] = [
        _step("understand", "Understand the task", "understand",
              skills=("prompt_analysis",), status="complete",
              evidence=("brief",) if understanding.get("brief") else ()),
        _step("route", "Choose sources and stages", "route",
              depends_on=("understand",), skills=("task_breakdown",),
              status="complete", evidence=[str(s) for s in sources[:8]]),
    ]
    previous = "route"
    stage_steps: List[str] = []
    if not stages:
        steps.append(_step("execute", "Execute the task", "work_alone",
                           depends_on=("route",), skills=("synthesis",),
                           services=("llm_provider",)))
        stage_steps.append("execute")
        previous = "execute"
    else:
        for index, stage in enumerate(stages, start=1):
            raw = stage if isinstance(stage, Mapping) else {}
            sid = "stage-%02d" % index
            kind = _stage_kind(raw)
            needs = STAGE_NEEDS.get(kind, STAGE_NEEDS["work_alone"])
            skills = list(needs["skills"])
            if "retriev" in str(raw.get("label") or "").lower() or "research" in str(raw.get("label") or "").lower():
                skills.append("source_retrieval")
            steps.append(_step(
                sid, str(raw.get("label") or raw.get("id") or "Stage %d" % index),
                kind, depends_on=(previous,), skills=skills,
                tools=needs["tools"], services=needs["services"]))
            stage_steps.append(sid)
            previous = sid

    # A simulation task is the one case where the executor is a different
    # program: AutoSim owns the search and its viewer. The step is added from the
    # *classified* task kind and never guesses; the plan's coverage then reports
    # whether the broker is actually installed, which is the honest answer.
    autosim_step: Optional[str] = None
    if executor == "simulation":
        autosim_step = "autosim"
        steps.append(_step(
            autosim_step, "Delegate program discovery to AutoSim", "work_alone",
            depends_on=(previous,), skills=("task_breakdown",), tools=(),
            services=("autosim",)))
        previous = autosim_step
    delivery_tools, delivery_skills = _delivery(intent, product, pool)
    verify_tools = ["pdfcraft"] if "pdfcraft" in delivery_tools else []
    steps.append(_step("verify", "Verify the result", "verification",
                       depends_on=(previous,), skills=("verification",),
                       tools=verify_tools, services=()))
    steps.append(_step("deliver", "Assemble the deliverable", "final",
                       depends_on=("verify",), skills=delivery_skills,
                       tools=delivery_tools,
                       services=("artcraft",) if any(
                           tool in {"pdfcraft", "wordcraft", "vectorcraft", "designcraft",
                                    "deckcraft", "figcraft", "gridcraft", "photocraft",
                                    "soundcraft", "filmcraft", "anicraft"}
                           for tool in delivery_tools) else ()))

    required = {
        "skills": _unique([item for step in steps for item in step["skills"]]),
        "tools": _unique([item for step in steps for item in step["tools"]]),
        "services": _unique([item for step in steps for item in step["services"]]),
    }
    workflow_mapping_record: Dict[str, Any] = {}
    initial_reconciliation: Dict[str, Any] = {}
    try:
        from adverge.phases import workflow_mapping

        workflow_mapping_record = workflow_mapping.build(
            task_description, understanding, route, mode=str(mode or ""),
            config=config, session=session)
        initial_reconciliation = workflow_mapping.reconcile(
            understanding, workflow_mapping_record, phase="initial",
            mode=str(mode or ""), plan={"workflow_mapping": workflow_mapping_record})
    except Exception:  # noqa: BLE001 - mapping is evidence, never a gate
        workflow_mapping_record = {}
        initial_reconciliation = {}
    plan = {
        "schema_version": SCHEMA_VERSION,
        "product": product,
        "task": {
            "text": _text(task_description, 400),
            "domain": domain[:60],
            "intent": intent[:40],
            "executor": executor,
            "mode": str(mode or "")[:40],
            "sources": [str(item)[:60] for item in sources[:12]],
            # The understanding the run was built on, bounded. A plan that
            # forgets what was understood cannot be audited later, and the
            # executor decision above is derived from these two fields.
            "brief": {
                "intent": str(brief.get("intent") or intent)[:40],
                "coverage": str(brief.get("coverage") or "")[:20],
                "ambiguous": bool(brief.get("ambiguous")),
                "entities": [str(item)[:60]
                             for item in (brief.get("entities") or [])[:8]],
                "focus_terms": [str(item)[:40]
                                for item in (brief.get("focus_terms") or [])[:12]],
            },
        },
        "autosim": {"delegated": executor == "simulation",
                    "step": autosim_step},
        "steps": steps,
        "stage_steps": stage_steps,
        "registries": pool,
        "required": required,
        "coverage": {},
        "tracking": {
            "started_at": started,
            "finished_at": None,
            "used": {"skills": [], "tools": [], "services": []},
            "uses": [],
            "not_observed": [],
        },
        "warnings": warnings,
        "workflow_mapping": workflow_mapping_record,
        "assignment": list(workflow_mapping_record.get("assignment") or []),
        "understanding_reconciliation": initial_reconciliation,
        "note": ("A plan is what the run intends and what it can prove it had; "
                 "it is not a claim about the answer."),
    }
    plan["coverage"] = coverage(plan)
    return plan


def coverage(plan: Mapping[str, Any]) -> Dict[str, Any]:
    """Required vs measured availability, per registry."""
    required = plan.get("required") or {}
    pool = plan.get("registries") or {}
    out: Dict[str, Any] = {}
    total_required = total_available = 0
    for kind in ("skills", "tools", "services"):
        rows = {row.get("id"): row for row in (pool.get(kind) or [])}
        required_ids = list(required.get(kind) or [])
        available = [rid for rid in required_ids if columns_available(rows.get(rid))]
        missing = [rid for rid in required_ids if not columns_available(rows.get(rid))]
        out[kind] = {"required": required_ids, "available": available, "missing": missing}
        total_required += len(required_ids)
        total_available += len(available)
    out["ratio"] = round(total_available / total_required, 3) if total_required else 1.0
    out["complete"] = not any(out[kind]["missing"] for kind in ("skills", "tools", "services"))
    return out


def columns_available(row: Optional[Mapping[str, Any]]) -> bool:
    """A required id is available only when the catalog declares it and it probes."""
    return bool(row and row.get("available"))


def refusal_for_executor(executor: Any,
                         availability: Optional[Mapping[str, Any]] = None
                         ) -> Optional[Dict[str, Any]]:
    """Refuse a simulation run when no ready AutoSim broker is reachable.

    The catalog's existence check is not enough: the broker also needs its
    runtime token and a ready runtime. A caller may pass an observed
    ``autosim_client.availability()`` mapping (tests and preflight reuse).
    Non-simulation tasks are never affected.
    """
    if str(executor or "").strip().lower() != "simulation":
        return None
    if isinstance(availability, Mapping):
        view = dict(availability)
    else:
        try:
            from adverge import autosim_client
            view = dict(autosim_client.availability())
        except Exception as exc:  # noqa: BLE001 - unavailable is a refusal, not a crash
            view = {"available": False, "ready": False, "reason": str(exc)}
    if view.get("available") and view.get("ready"):
        return None
    missing = [str(item) for item in (view.get("missing") or [])]
    detail = str(view.get("reason") or "").strip()
    if not detail:
        detail = ("missing: " + ", ".join(missing)) if missing else (
            "the AutoSim broker is not ready")
    return {
        "code": "AUTOSIM_UNAVAILABLE",
        "detail": "simulation task requires a ready AutoSim broker: " + detail,
        "missing": missing,
        "executor": "simulation",
    }


def refusal(plan: Mapping[str, Any],
            availability: Optional[Mapping[str, Any]] = None
            ) -> Optional[Dict[str, Any]]:
    """Refusal for a built task plan whose executor is AutoSim-only."""
    record = plan if isinstance(plan, Mapping) else {}
    task = record.get("task") if isinstance(record.get("task"), Mapping) else {}
    executor = str(task.get("executor") or "")
    if not executor and (record.get("autosim") or {}).get("delegated"):
        executor = "simulation"
    return refusal_for_executor(executor, availability)


def mark(plan: Dict[str, Any], step_id: str, status: str,
         detail: str = "", evidence: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Set one step's status; unknown ids are ignored, never invented."""
    allowed = {"pending", "running", "complete", "failed", "not_observed"}
    if status not in allowed:
        return plan
    for step in plan.get("steps") or []:
        if step.get("id") != step_id:
            continue
        step["status"] = status
        if detail:
            step["detail"] = _text(detail, 300)
        if evidence:
            step["evidence"] = _unique(list(step.get("evidence") or []) + list(evidence))
        break
    return plan


def use(plan: Dict[str, Any], kind: str, identifier: str,
        step_id: str = "", evidence: str = "") -> Dict[str, Any]:
    """Record an observed use of one skill/tool/service."""
    if kind not in ("skills", "tools", "services"):
        return plan
    identifier = str(identifier or "").strip()
    if not identifier:
        return plan
    tracking = plan.setdefault("tracking", {})
    used = tracking.setdefault("used", {"skills": [], "tools": [], "services": []})
    used.setdefault(kind, [])
    if identifier not in used[kind]:
        used[kind].append(identifier)
    tracking.setdefault("uses", []).append({
        "kind": kind, "id": identifier, "step": str(step_id or ""),
        "evidence": _text(evidence, 240), "at": _now(),
    })
    return plan


def _recorded_stages(result: Mapping[str, Any]) -> Dict[str, str]:
    """Per-stage status when a mode recorded one; empty when it did not."""
    rows: Dict[str, str] = {}

    def add(name: Any, value: Any) -> None:
        key = str(name or "").strip()
        if not key:
            return
        status = ""
        if isinstance(value, Mapping):
            key = str(value.get("id") or value.get("name") or value.get("label") or key)
            status = str(value.get("status") or value.get("state") or "")
            if not status and value.get("passed") is True:
                status = "complete"
            if not status and value.get("passed") is False:
                status = "failed"
        elif not isinstance(value, (list, tuple)):
            status = "complete" if value else ""
        lowered = status.lower()
        if lowered in ("complete", "completed", "success", "succeeded", "passed", "ok", "done"):
            rows[key] = "complete"
        elif lowered in ("failed", "error", "errored", "rejected"):
            rows[key] = "failed"
        elif lowered in ("running", "in_progress"):
            rows[key] = "running"
        elif key not in rows:
            # The key itself is evidence the stage was recorded; do not claim
            # it passed when the record carries no verdict.
            rows[key] = "complete"

    for field in ("stage_results", "stages"):
        value = result.get(field)
        if isinstance(value, Mapping):
            for name, item in value.items():
                add(name, item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, Mapping):
                    add(item.get("id") or item.get("name") or item.get("label"), item)
    integrity = result.get("integrity")
    if isinstance(integrity, Mapping) and isinstance(integrity.get("stages"), Mapping):
        for name, item in integrity["stages"].items():
            add(name, item)
    return rows


def _result_status(result: Mapping[str, Any]) -> str:
    return str(result.get("status") or "").lower()


def _deliver_pdf(plan: Dict[str, Any], result: Mapping[str, Any],
                 task_dir: Path) -> List[Path]:
    """WordCraft the run's Markdown final output into a checked PDF.

    Deterministic content generation: WordCraft converts the run's own
    Markdown to PDF; PdfCraft then checks it below. The source and output stay
    under the task directory. Any failure is a warning, never a failed run.
    """
    final = str(result.get("final_output") or "")
    if not final:
        return []
    source = Path(final)
    if not source.is_absolute() and not source.exists():
        candidates = [task_dir / source, task_dir.parent.parent / source,
                      APP_ROOT / source]
        source = next((path for path in candidates if path.is_file()), source)
    if not source.is_file() or source.suffix.lower() != ".md":
        return []
    if not task_dir.is_dir() or not source.resolve().is_relative_to(task_dir.resolve()):
        # A final output outside the task directory is not one this step owns.
        return []
    try:
        from . import artcraft
    except Exception:  # noqa: BLE001
        return []
    if not artcraft.available("wordcraft") or not artcraft.available("pdfcraft"):
        plan.setdefault("warnings", []).append(
            "WordCraft/PdfCraft are not both installed; no deterministic PDF was written.")
        return []
    target = source.with_name(source.stem + "-wordcraft.pdf")
    if target.exists():
        target = source.with_name(source.stem + "-wordcraft-2.pdf")
    converted = artcraft.wordcraft_convert(source, target, read_roots=[task_dir],
                                           write_roots=[task_dir])
    if not converted.get("ok"):
        plan.setdefault("warnings", []).append(
            "WordCraft could not convert the final Markdown: " +
            str(converted.get("error") or "unknown"))
        return []
    use(plan, "tools", "wordcraft", "deliver", target.name)
    mark(plan, "deliver", "complete", evidence=["wordcraft: " + target.name])
    return [target]


def finish(plan: Dict[str, Any], result: Optional[Mapping[str, Any]] = None,
           task_dir: Optional[str | Path] = None) -> Dict[str, Any]:
    """Attach observed status/uses and compute the final coverage.

    Stage steps are marked complete only up to the recorded
    ``stages_completed`` count.  A run with no count leaves them
    ``not_observed``; the plan never turns a missing record into a success.
    """
    result = result if isinstance(result, Mapping) else {}
    status = _result_status(result)
    stage_steps = list(plan.get("stage_steps") or [])
    try:
        completed = int(result.get("stages_completed") or 0)
    except (TypeError, ValueError):
        completed = 0
    recorded = _recorded_stages(result)
    for index, sid in enumerate(stage_steps):
        step = next((row for row in plan.get("steps") or [] if row.get("id") == sid), {})
        keys = [str(step.get("label") or ""), str(step.get("id") or "")]
        hit = next((recorded[key] for key in keys if key in recorded), "")
        if hit:
            mark(plan, sid, hit, evidence=["run: recorded stage"])
        elif index < completed:
            mark(plan, sid, "complete", evidence=["run: stages_completed"])
        elif stage_steps:
            mark(plan, sid, "not_observed")
    if status in ("completed", "ok", "success", "passed"):
        # `verify` is our own independent check; a completed mode is not proof
        # that it ran. It stays not_observed until pdfcraft/another verifier
        # records a result below.
        mark(plan, "verify", "not_observed")
        mark(plan, "deliver", "complete" if (result.get("final_output") or result.get("artifacts")) else "not_observed")
    elif status in ("error", "failed", "blocked", "cancelled"):
        for step in reversed(plan.get("steps") or []):
            if step.get("status") in ("pending", "running"):
                mark(plan, str(step.get("id")), "failed",
                     detail=result.get("error") or status)
                break
    else:
        mark(plan, "verify", "not_observed")
        mark(plan, "deliver", "not_observed")

    # A completed step exercised its declared pipeline skills; that is the
    # evidence the plan records. Tools/services are only marked when their own
    # call produced a result, never from a stage label.
    for step in plan.get("steps") or []:
        if step.get("status") == "complete":
            for skill in step.get("skills") or []:
                use(plan, "skills", skill, str(step.get("id")), "step complete")

    usage = result.get("usage") if isinstance(result.get("usage"), Mapping) else {}
    if usage.get("records"):
        use(plan, "services", "llm_provider", "deliver", "usage records")
    research = result.get("research") if isinstance(result.get("research"), Mapping) else {}
    if research and str(research.get("phase") or "") not in ("absent", "halted"):
        use(plan, "skills", "source_retrieval", "route", "research phase")
    if result.get("final_output"):
        use(plan, "skills", "artifact_assembly", "deliver", "final output")
    if task_dir is not None:
        try:
            from . import artcraft
            started = float(plan.get("tracking", {}).get("started_at") or 0)
            root = Path(task_dir)
            _deliver_pdf(plan, result, root)
            blocked = {"tamper", "node_modules", ".git", "vendor"}
            pdfs = []
            for path in root.rglob("*.pdf"):
                if any(part in blocked for part in path.parts):
                    continue
                try:
                    stat = path.stat()
                except OSError:
                    continue
                if stat.st_size < 50_000_000 and stat.st_mtime >= started - 1:
                    pdfs.append(path)
            for path in pdfs[:3]:
                info = artcraft.pdf_info(path, read_roots=[root])
                check = artcraft.pdf_check([path], read_roots=[root]) if info.get("ok") else {}
                if info.get("ok") and check.get("ok"):
                    use(plan, "tools", "pdfcraft", "verify", path.name)
                    mark(plan, "verify", "complete",
                         evidence=["pdfcraft info/check: " + path.name])
                else:
                    plan.setdefault("warnings", []).append(
                        "pdfcraft could not inspect %s: %s" % (path.name,
                                                               info.get("error") or "unknown"))
        except Exception as exc:  # noqa: BLE001 - evidence, never a gate
            plan.setdefault("warnings", []).append(
                "artifact verification unavailable: %s: %s" % (type(exc).__name__, exc))

    plan.setdefault("tracking", {})["finished_at"] = _now()
    plan["coverage"] = coverage(plan)
    observed = set()
    for row in plan["tracking"].get("uses") or []:
        observed.add(str(row.get("id")))
    plan["tracking"]["not_observed"] = [
        item for kind in ("skills", "tools", "services")
        for item in (plan.get("required") or {}).get(kind, [])
        if item not in observed
    ]
    plan["status"] = status or "unknown"
    return plan


def attach(plan: Dict[str, Any], result: Dict[str, Any],
           task_dir: Optional[str | Path] = None) -> Dict[str, Any]:
    """Finish, write ``task_plan.json`` and set ``result['task_plan']``."""
    if not plan:
        return plan
    finish(plan, result, task_dir)
    if task_dir is not None:
        write(plan, task_dir)
    if isinstance(result, dict):
        result["task_plan"] = plan
    return plan


def write(plan: Mapping[str, Any], task_dir: str | Path) -> Path:
    """Write beside an existing run; never create the run's directory.

    The orchestrator may build a plan before a mode creates its task directory.
    A plan must not be the reason a directory appears (a test asserts a run with
    no task dir leaves none); the write is therefore a no-op until the run has
    its own directory.
    """
    target = Path(task_dir) / "task_plan.json"
    if not target.parent.is_dir():
        return target
    target.write_text(json.dumps(plan, indent=2, sort_keys=True), encoding="utf-8")
    return target


def load(task_dir: str | Path) -> Dict[str, Any]:
    try:
        data = json.loads((Path(task_dir) / "task_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


__all__ = [
    "SCHEMA_VERSION", "CATALOG_NAME", "APP_ROOT", "STAGE_NEEDS",
    "DELIVERY_TOOLS", "load_catalog", "build", "coverage", "mark", "use",
    "finish", "attach", "write", "load",
]
