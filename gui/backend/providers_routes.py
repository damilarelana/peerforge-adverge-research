#!/usr/bin/env python3
"""Provider and routing status for the stdlib GUI router (PART 324 §324.2).

The question this answers, in one payload: **can a run start, and if not, what
is missing?** Until now the GUI could not answer it. The Settings page had a
"Providers and routing" pipeline naming a surface that did not exist, the status
strip printed `providers: unknown` and nothing ever wrote it, and the matrix
editor rendered an empty provider list because `routing_overrides.providers`
is absent from the configuration file.

Four facts, per roster harness:

  * is it on the approved roster (`ROSTER`, ten harnesses, INV-601);
  * does the matrix carry a cell for it, with which LLM, and is it enabled;
  * does `agents.yaml` declare an agent for it, with which command;
  * is the environment variable that carries its key **present in this process**.

Three rules shape the payload:

  1. **No secret is ever returned.** `api_key_env` is a variable *name*; the
     value is read once to answer present/absent and discarded. A route that
     returned a key would put it in a browser, a cache and a screenshot.
  2. **Absent is not zero and it is not failure.** No `agents.yaml` is an empty
     registry, not an error (§316.0.2's honesty rule); a harness with no cell is
     `unassigned`; a key variable that is unset is `key_present: false`, which is
     a fact about this process, not a verdict about the operator's machine.
  3. **`schedulable` is computed from the same resolution the scheduler uses**
     (`MatrixState.effective`), so the count on the page and the count at
     dispatch cannot disagree.
"""

from __future__ import annotations

import os
from typing import Any

from adverge.agents.registry import load_registry
from adverge.config import write as config_write
from adverge.matrix.cells import ROSTER, MatrixState
from adverge.routing import local_discovery, provider_client, provider_store


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def _config() -> dict:
    from adverge.config.loader import load_global_config

    return load_global_config() or {}


def _key_present(variable: str) -> bool | None:
    """True/False for a declared variable, None when none is declared.

    None is not False: a harness that needs no key has no key fact at all, and
    reporting it as missing would show a permanent warning for a working setup.
    A key saved in Providers & routing is a real key even when its env field is
    empty; use the same resolver the retrieval adapters use so the dashboard
    cannot call it missing while Search/Fetch can use it.
    """
    if not variable:
        return None
    try:
        from adverge.security import secrets_store
        if secrets_store.retrieval_secret(variable):
            return True
    except Exception:  # noqa: BLE001 - presence never crashes the page
        pass
    return bool(os.environ.get(variable))


def provider_status(config: dict | None = None) -> dict[str, Any]:
    """Build the status document. Pure apart from reading the environment."""
    cfg = config if isinstance(config, dict) else _config()
    registry = load_registry(cfg)
    state = MatrixState.from_config(cfg)
    workflow = "default"
    inventory = state.inventory(workflow, {})
    effective = {row.harness for row in state.effective(workflow, {}) if row.eligible}
    overrides = (cfg.get("routing_overrides") or {})
    providers = [record for record in (overrides.get("providers") or [])
                 if isinstance(record, dict) and record.get("id")]
    # `Resolution.to_dict()` describes eligibility, not the switch: it carries
    # `eligible` and `reason` but no `enabled`, so reading `enabled` from it made
    # every row print "off" even when the cell was on. PART 327 reads the switch
    # from the state that owns it, which is also what the bind action writes.
    enabled_by_harness = {cell.harness: bool(cell.enabled) for cell in state.cells()}

    rows: list[dict[str, Any]] = []
    for resolved in inventory:
        harness = resolved.harness
        cell = resolved.to_dict() if hasattr(resolved, "to_dict") else {}
        spec = registry.get(harness)
        spec_row = spec.to_dict() if spec is not None else {}
        api_key_env = str(spec_row.get("api_key_env") or "")
        command_env = str(spec_row.get("command_env") or "")
        agent_available = bool(spec_row.get("available", False))
        rows.append({
            "harness": harness,
            "on_roster": harness in ROSTER,
            "in_matrix": bool(cell.get("member", True)),
            "llm": cell.get("llm") or "",
            "enabled": enabled_by_harness.get(harness, False),
            "eligible": harness in effective,
            "schedulable": bool(harness in effective and agent_available),
            "reason": cell.get("reason") or "",
            "agent_declared": spec is not None,
            "agent_available": agent_available,
            "api_key_env": api_key_env,
            "key_present": _key_present(api_key_env),
            # PART 327: name where the fact comes from, so the cell can say it
            # rather than leaving "missing" to be read as a verdict about the
            # operator's machine.
            "key_source": "server_process" if api_key_env else None,
            "command_env": command_env,
            "command_present": bool(os.environ.get(command_env)) if command_env else None,
            "timeout_s": spec_row.get("timeout_s"),
            "unavailable_reason": spec_row.get("unavailable_reason") or "",
        })

    declared = [row for row in rows if row["key_present"] is not None]
    present = [row for row in declared if row["key_present"]]
    # PART 327: a record without a cell is a record the matrix cannot dispatch.
    # Computing the binding from the same inventory as the table means "unbound"
    # cannot disagree with the LLM column beside it.
    cells_by_llm: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row["llm"]:
            cells_by_llm.setdefault(str(row["llm"]), []).append(row)
    ledger_path = config_write.default_ledger_path()
    receipt_count = len(config_write.read_receipts())
    provider_rows: list[dict[str, Any]] = []
    # PART 363: the records area edits a saved model list, and that list lives on
    # the seam — so the seam's records are rows here too. A record named by both
    # sources resolves to the seam, exactly as `_provider_record` and the runner's
    # resolver do; a configuration record with no seam twin keeps its row.
    try:
        # `stored` is what the operator saved; `seam` also carries the packaged
        # policy rows, which are read-only defaults and must not be reported as
        # records this page can rewrite.
        stored = {str(row.get("id")): row for row in provider_store.records()}
        seam = {str(row.get("id")): row for row in provider_store.effective_records()}
    except provider_store.RecordError:
        stored, seam = {}, {}
    named = {str(record.get("id")) for record in providers}
    sources = list(providers)
    sources += [seam[ident] for ident in sorted(seam) if ident not in named]
    for record in sources:
        ident = str(record.get("id"))
        owned = stored.get(ident)
        row_source = dict(owned or record)
        bound = cells_by_llm.get(ident, [])
        env = row_source.get("api_key_env") or ""
        key = provider_store.key_state(
            {"id": ident, "api_key_env": env,
             "key_required": bool(env)},
            root=provider_store.state_dir())
        view = provider_store.view_record(row_source, root=provider_store.state_dir())
        provider_rows.append({
            "id": ident,
            "provider": row_source.get("provider"),
            "model": row_source.get("model"),
            "base_url": row_source.get("base_url") or "",
            "api_key_env": env,
            "key_present": key["state"] == "present",
            "key_state": key["state"],
            "key_source": key["source"],
            "cells": [str(cell["harness"]) for cell in bound],
            "cells_enabled": [str(cell["harness"]) for cell in bound if cell["enabled"]],
            "bound": bool(bound),
            # PART 363: one list and two subsets, per record, as the store sees
            # them. `record_source` says where the selection can be written: the
            # seam owns model lists, so a configuration-only row says so instead
            # of offering a control that would refuse.
            "models": [str(item.get("id") if isinstance(item, dict) else item)
                       for item in view["models"]],
            "curated": view["curated"],
            "free": view["free"],
            "free_candidates": view["free_candidates"],
            "default_in_list": view["default_in_list"],
            "model_state": view["model_state"],
            # A policy row is a packaged default, not a saved record: the console
            # says so instead of offering a write that has no record to update.
            "record_source": ("store" if owned
                              else "policy" if str(row_source.get("source")) == "policy"
                              else "config"),
        })
    return {
        "workflow": workflow,
        "mode": state.mode(),
        "revision": state.revision,
        "roster": list(ROSTER),
        "harnesses": rows,
        "providers": provider_rows,
        "ledger": {"path": str(ledger_path), "receipts": receipt_count},
        "totals": {
            "roster": len(ROSTER),
            "in_matrix": sum(1 for row in rows if row["in_matrix"]),
            "enabled": sum(1 for row in rows if row["enabled"]),
            "agents_declared": sum(1 for row in rows if row["agent_declared"]),
            "keys_declared": len(declared),
            "keys_present": len(present),
            "keys_missing": len(declared) - len(present),
            "schedulable": sum(1 for row in rows if row["schedulable"]),
            "providers_configured": len(provider_rows),
            "providers_unbound": sum(1 for record in provider_rows if not record["bound"]),
        },
        "agents_file": registry.source or "",
        "routing_overrides_present": bool(providers),
    }


def h_providers_status(_body):
    return _ok(provider_status())


# --- PART 325 §325.2: the write path ---------------------------------------
# The read route answered "can a run start?" and could not answer "what do I do
# about it". These three routes are the treatment: add or replace a record,
# remove one, and take back the most recent write. They change one key of one
# file, they leave a receipt, and they refuse rather than guess.

STATUS_FOR_CODE = {
    "invalid_record": 400,
    "already_in_store": 409,
    "config_unreadable": 409,
    "config_conflict": 409,
    "not_found": 404,
    "nothing_to_revert": 404,
    "config_write_failed": 500,
}


def _refusal(exc) -> tuple[int, dict]:
    code = STATUS_FOR_CODE.get(exc.code, 400)
    return code, {"status": code, "error": exc.code,
                  "fields": exc.fields or {"record": exc.detail or exc.code}}


def _apply(operation, body) -> tuple[int, dict]:
    """Run one write and answer with the record, the receipt and a fresh status.

    The status is recomputed after the write and returned in the same reply, so
    the page repaints from one round trip and cannot show a table that disagrees
    with the file it just changed.
    """
    from adverge.config.loader import clear_config_cache, load_global_config

    try:
        result = operation(body)
    except config_write.ConfigError as exc:
        return _refusal(exc)
    path = result.get("config_path") or None
    clear_config_cache()
    fresh = load_global_config(path)
    payload = dict(result)
    payload["providers"] = provider_status(fresh)
    return _ok(payload)


def h_providers_record_add(body):
    return _apply(config_write.record_add, body)


def h_providers_record_remove(body):
    return _apply(config_write.record_remove, body)


def h_providers_record_revert(body):
    return _apply(config_write.record_revert, body)


def _config_record(record_id: str):
    from adverge.config.loader import load_global_config
    cfg = load_global_config() or {}
    for row in ((cfg.get("routing_overrides") or {}).get("providers") or []):
        if isinstance(row, dict) and str(row.get("id")) == record_id:
            return row
    return None


def h_providers_record_key(body) -> tuple[int, dict]:
    record_id = str((body or {}).get("id") or (body or {}).get("record") or "")
    record = _config_record(record_id)
    if record is None:
        return 404, {"status": 404, "error": "not_found",
                     "fields": {"id": "no such provider record"}}
    try:
        if (body or {}).get("clear") is True:
            provider_store.clear_credential(record_id)
            message = "stored key cleared"
        else:
            value = str((body or {}).get("api_key") or "")
            provider_store.set_credential(record_id, provider_store.normalize_key(value),
                                          env=str(record.get("api_key_env") or ""))
            message = "key stored write-only"
    except provider_store.RecordError as exc:
        return 400, {"status": 400, "error": exc.code,
                     "fields": {exc.field: str(exc)}}
    return _ok({"ok": True, "message": message, "providers": provider_status()})


def h_providers_discover(body) -> tuple[int, dict]:
    body = body or {}
    record_id = str(body.get("id") or body.get("record") or "")
    # PART 363: store first, configuration second — the same precedence the
    # resolver applies. The console's model editor fetches for the record whose
    # list it is about to write, and that list lives on the seam.
    record = _provider_record(record_id) if record_id else None
    if record is None:
        # An unsaved record still has to be testable. Requiring a save before the
        # first fetch is what made the add form ask for a model it could not
        # offer: the endpoint is already known once a base URL is typed, so ask
        # it now and let the form fill its own model field.
        base = str(body.get("base_url") or "").strip()
        if not base:
            return 400, {"status": 400, "error": "invalid_record",
                         "fields": {"base_url":
                                    "fetch needs a saved record, or a base URL to ask"}}
        inline_key = str(body.get("api_key") or "")
        env_name = str(body.get("api_key_env") or "")
        key = inline_key or (os.environ.get(env_name, "") if env_name else "")
        try:
            result = provider_client.discover_models(base, "openai-chat", key)
        except provider_client.DiscoveryError as exc:
            return 502, {"status": 502, "error": exc.code,
                         "fields": {"endpoint": str(exc)}}
        return _ok({"ok": True, **result, "record": None})
    base = str(record.get("base_url") or "")
    key = provider_store.credential_value(record_id) or os.environ.get(
        str(record.get("api_key_env") or ""), "")
    try:
        result = provider_client.discover_models(base, "openai-chat", key)
    except provider_store.RecordError as exc:
        return 400, {"status": 400, "error": exc.code,
                     "fields": {exc.field: str(exc)}}
    except provider_client.DiscoveryError as exc:
        return 502, {"status": 502, "error": exc.code,
                     "fields": {"endpoint": str(exc)}}
    # The editor marks curated/free against the record that owns the list, so the
    # reply carries that record's current selection beside the fetched rows.
    stored = provider_store.record(record_id)
    return _ok({"ok": True, **result,
                "record": provider_store.view_record(stored) if stored else None})


# --- local engine discovery --------------------------------------------------
# The write path above answers "what does this saved record publish?" This read
# answers a different question the operator asks before adding anything: "is a
# local engine running on this machine, and what does it serve?" It shares the
# POST route's path (the router keys by method *and* path, so both verbs are
# served and a client that only knows the path is told which verbs exist).
#
# The payload carries base URLs and model ids only: no key, no header and no
# probe body is returned. The probe itself is bounded (short timeout, 256 KiB
# per response, at most 100 model ids) and `local_discovery` opens no socket at
# import. The loopback boundary is the router's, like every other provider
# route: the server binds loopback and `do_GET` refuses a foreign Origin.
def _local_selection_module():
    """The shared engine/model selection (one file, every sibling app)."""
    import sys
    from pathlib import Path

    scripts = Path(__file__).resolve().parents[2] / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import local_engine_selection

    return local_engine_selection


def h_providers_discover_local(_body) -> tuple[int, dict]:
    """Probe the local engines and return one bounded report plus the active choice."""
    report = local_discovery.discover()
    try:
        report = {**report, "selection": _local_selection_module().read_selection()}
    except Exception:  # noqa: BLE001 — the probe report is still useful without it
        pass
    return _ok(report)


def h_providers_discover_use(body) -> tuple[int, dict]:
    """Save which local engine/model the workflows should use (shared file)."""
    body = body or {}
    engine = str(body.get("engine") or "").strip().lower()
    model = str(body.get("model") or "").strip()
    base_url = str(body.get("base_url") or "").strip()
    if not engine or not model:
        return 400, {"status": 400, "error": "engine and model are required"}
    try:
        payload = _local_selection_module().write_selection(
            engine, model, base_url, context_window=body.get("context_window"))
    except ValueError as exc:
        return 400, {"status": 400, "error": str(exc)}
    return _ok(payload)


# --- harness routes: which provider answers which harness -------------------
# A route is a dispatch fact: the runner reads it before it spawns a cell, so a
# binding saved here changes the endpoint of the next run without touching
# `agents.yaml`. The rows carry the same vocabulary the coding build uses
# (harness, provider_id, model_id, enabled, state), and the store is the seam.

def _declared_harnesses() -> list:
    """Harness ids an `agents.yaml` declares — the ones with a command to spawn."""
    try:
        from adverge.agents.registry import load_registry

        return list(load_registry().harnesses())
    except Exception:  # noqa: BLE001 - a missing agents file declares nothing
        return []


def _harness_ids() -> list:
    """The approved roster first, then anything an `agents.yaml` adds.

    The six real harnesses (opencode · pi · omp · hermes · dsh · prime-agent) are
    listed whether or not an agents file exists, because the roster is what this
    build can route — an empty panel on a machine with six installed harnesses
    read as "there is nothing to bind". A harness the file declares but the
    roster does not carry stays in the list, so a local addition is not hidden.
    """
    roster: list = []
    try:
        from adverge.matrix.cells import ROSTER

        roster = list(ROSTER)
    except Exception:  # noqa: BLE001 - the declared list still stands
        roster = []
    out = list(roster)
    for harness in _declared_harnesses():
        if harness not in out:
            out.append(harness)
    return out


def _provider_record(record_id: str):
    """A record from either source: the seam first, then the config block."""
    try:
        record = provider_store.record(record_id)
    except Exception:  # noqa: BLE001
        record = None
    configured = _config_record(record_id)
    if record or configured:
        return record or configured
    try:
        # A packaged policy row (local_model_policy.json) is a usable provider
        # record even before it is saved into the seam; the route picker and
        # route-row preview must resolve it, not report "no such record".
        return provider_store.effective_record(record_id)
    except Exception:  # noqa: BLE001
        return None


def _task_tree_role_snapshot(config: dict, rows: dict) -> dict:
    """Resolve the current Task Tree role map for the routing display.

    The Agents editor owns the role assignment; this read-only snapshot lets
    the Providers & routing table show which harnesses serve `lead`/`helper-N`
    so an operator binding a provider or model can see the task-tree impact.
    """
    try:
        from adverge.membership.agent_plan import (
            TASK_TREE_MODE,
            resolve_plan,
            tasktree_role_names,
        )

        eligible = [harness for harness, row in rows.items()
                    if row.get("schedulable")]
        plan = resolve_plan(TASK_TREE_MODE, config, roster=list(ROSTER),
                            eligible=eligible or list(ROSTER))
        roles = dict(plan.get("roles") or {})
        by_harness: dict[str, list[str]] = {}
        for role, harness in roles.items():
            by_harness.setdefault(str(harness), []).append(str(role))
        return {
            "roles": roles,
            "role_order": tasktree_role_names(plan.get("selected") or []),
            "selected": list(plan.get("selected") or []),
            "by_harness": {name: sorted(roles) for name, roles in sorted(by_harness.items())},
            "source": str(plan.get("source") or ""),
            "ok": True,
            "error": "",
        }
    except Exception as exc:  # noqa: BLE001 - display metadata, never a gate
        return {"roles": {}, "by_harness": {}, "selected": [], "role_order": [],
                "source": "", "ok": False,
                "error": "%s: %s" % (type(exc).__name__, exc)}


def route_rows(config: dict | None = None) -> dict:
    cfg = config if isinstance(config, dict) else _config()
    mappings = provider_store.load_mappings(config=cfg)
    harnesses = _harness_ids()
    declared = set(_declared_harnesses())
    rows = {}
    for harness in harnesses:
        route = mappings.get(harness) or {}
        provider_id = str(route.get("provider_id") or "")
        record = _provider_record(provider_id) if provider_id else None
        problems = []
        if harness not in declared:
            # Two separate facts: the route is stored and the runner would honour
            # it, but no command exists for this harness yet — `agents.yaml` is
            # what turns a roster id into something the engine can spawn.
            problems.append("no agent command in agents.yaml")
        if provider_id and record is None:
            problems.append("provider %s does not exist" % provider_id)
        if provider_id and route.get("enabled", True) is False:
            problems.append("disabled by the operator")
        model = str(route.get("model_id") or (record or {}).get("model") or "")
        if provider_id and record is not None and not model:
            problems.append("no model is selected")
        listed = [str(row.get("id")) for row in (record or {}).get("models") or []]
        # PART 363: a route naming a model the saved list no longer carries is
        # blocked with that reason, not dispatched into a 404 at the endpoint.
        if provider_id and listed and model and model not in listed:
            problems.append("model %s is not in the saved list" % model)
        rows[harness] = {
            "id": harness,
            "provider_id": provider_id,
            "provider": str((record or {}).get("provider")
                            or (record or {}).get("display_name") or provider_id),
            "route_model": model,
            "base_url": str((record or {}).get("base_url") or ""),
            "models": listed,
            "model_in_list": (model in listed) if (listed and model) else None,
            "enabled": route.get("enabled", True) is not False,
            "bound": bool(provider_id),
            "declared": harness in declared,
            "schedulable": bool(provider_id) and not problems,
            "last_error": "; ".join(problems) or None,
        }
    task_tree = _task_tree_role_snapshot(cfg, rows)
    for harness, row in rows.items():
        row["task_tree_roles"] = list(task_tree.get("by_harness", {}).get(harness, []))
    return rows


def routes_payload(config: dict | None = None) -> dict:
    """The one shape every routes reply carries.

    GET and the two writes all answer this, so the panel repaints from the
    reply instead of issuing a second read — and a write can never leave the
    model picker empty because the reply forgot the provider list.
    """
    cfg = config if isinstance(config, dict) else _config()
    rows = route_rows(config=cfg)
    return {"ok": True, "routes": rows, "harnesses": _harness_ids(),
            "task_tree": _task_tree_role_snapshot(cfg, rows),
            "providers": [{"id": record["id"],
                           "label": record.get("display_name") or record["id"],
                           "model": record.get("model") or "",
                           "models": [str(row.get("id"))
                                      for row in record.get("models") or []],
                           # PART 363: the panel's provider list carries the two
                           # subsets and the free candidates, so a model menu is
                           # built from one reply and never from a second store.
                           "curated": record.get("curated") or [],
                           "free": record.get("free") or [],
                           "free_candidates": record.get("free_candidates") or [],
                           "model_state": record.get("model_state") or ""}
                          # Effective records: saved seam rows plus the
                          # packaged policy rows they do not shadow. Reading
                          # only the seam left the route picker empty while the
                          # records table named seven providers.
                          for record in provider_store.view_effective_records()],
            "observed": True}


def h_provider_routes(_body) -> tuple[int, dict]:
    return _ok(routes_payload())


def h_provider_route_save(body) -> tuple[int, dict]:
    body = body or {}
    harness = str(body.get("harness") or "").strip().lower()
    if not harness:
        return 400, {"status": 400, "error": "harness_required",
                     "fields": {"harness": "a harness id is required"}}
    if _harness_ids() and harness not in _harness_ids():
        return 400, {"status": 400, "error": "unknown_harness",
                     "fields": {"harness": "known: %s" % ", ".join(_harness_ids())}}
    provider_id = str(body.get("provider_id") or "").strip().lower()
    mappings = provider_store.load_mappings()
    if not provider_id:
        mappings.pop(harness, None)
        provider_store.save_mappings(mappings)
        return _ok({**routes_payload(), "harness": harness, "provider_id": ""})
    record = _provider_record(provider_id)
    if record is None:
        return 404, {"status": 404, "error": "not_found",
                     "fields": {"provider_id": "no such provider record"}}
    listed = [str(row.get("id")) for row in record.get("models") or []]
    model = str(body.get("model_id") or "").strip() or str(record.get("model") or "")
    if not model and listed:
        model = listed[0]
    if listed and model not in listed:
        return 400, {"status": 400, "error": "model_not_listed",
                     "fields": {"model_id": "%s is not in the saved list" % model}}
    mappings[harness] = {"provider_id": provider_id, "model_id": model,
                         "enabled": body.get("enabled") is not False}
    provider_store.save_mappings(mappings)
    return _ok({**routes_payload(), "harness": harness, "provider_id": provider_id,
                "model_id": model})


def h_provider_route_remove(body) -> tuple[int, dict]:
    harness = str((body or {}).get("harness") or "").strip().lower()
    if not harness:
        return 400, {"status": 400, "error": "harness_required",
                     "fields": {"harness": "a harness id is required"}}
    mappings = provider_store.load_mappings()
    if harness not in mappings:
        return 404, {"status": 404, "error": "not_found",
                     "fields": {"harness": "no route for %s" % harness}}
    mappings.pop(harness, None)
    provider_store.save_mappings(mappings)
    return _ok({**routes_payload(), "harness": harness})


def _store_refusal(record_id: str):
    """A refusal tuple when a model write may not touch this record, else None.

    Model lists and their subsets belong to the provider store. A record that
    exists only in `routing_overrides.providers[]` is not refused because it is
    invalid — it is refused because writing a copy into the store would leave
    two records with one id, and the resolver would then answer from the copy.

    The refusal carries the one act that resolves it (`action`): a promote, which
    copies the record into the store deliberately, keeping its base URL, key
    variable and models. The console offers it as a button; the operator does not
    leave the page, and the copy is an act they chose rather than a side effect
    of saving a model list.
    """
    if not record_id:
        return 400, {"status": 400, "error": "invalid_record",
                     "fields": {"id": "a provider id is required"}}
    if provider_store.record(record_id) is not None:
        return None
    if _config_record(record_id) is not None:
        return 409, {"status": 409, "error": "record_not_in_store",
                     "fields": {"id": "%s is a configuration record with no "
                                      "provider-store twin; a model list is "
                                      "written to the store, so copy the record "
                                      "there first" % record_id},
                     "action": {"kind": "promote", "id": record_id,
                                "label": "Copy %s into the provider store" % record_id}}
    return 404, {"status": 404, "error": "not_found",
                 "fields": {"id": "no such provider record"}}


def h_provider_record_promote(body) -> tuple[int, dict]:
    """Copy a configuration record into the provider store, fields intact.

    The copy itself lives in `provider_store.promote_record` because the terminal
    command `peerforge provider promote` performs the same act: two surfaces that
    each carried their own field list would drift, and the record they write is
    the one the resolver answers from.
    """
    body = body or {}
    record_id = str(body.get("id") or body.get("record") or "").strip().lower()
    if not record_id:
        return 400, {"status": 400, "error": "invalid_record",
                     "fields": {"id": "a provider id is required"}}
    try:
        saved = provider_store.promote_record(record_id, source=_config_record(record_id))
    except provider_store.RecordError as exc:
        code = STATUS_FOR_CODE.get(exc.code, 400)
        return code, {"status": code, "error": exc.code,
                      "fields": {exc.field: str(exc)}}
    return _ok({**routes_payload(), "id": record_id, "record": saved,
                "promoted": True})


def h_provider_record_models(body) -> tuple[int, dict]:
    """Store a fetched model list on a record — the console's Save, in one call."""
    body = body or {}
    record_id = str(body.get("id") or body.get("record") or "").strip().lower()
    refusal = _store_refusal(record_id)
    if refusal is not None:
        return refusal
    rows = body.get("models")
    if not isinstance(rows, list) or not rows:
        return 400, {"status": 400, "error": "invalid_record",
                     "fields": {"models": "a non-empty model list is required"}}
    models = [{"id": str(row.get("id")), "name": str(row.get("name") or row.get("id"))}
              for row in rows if isinstance(row, dict) and row.get("id")]
    try:
        # One path for every fetch: the list replaces the saved one in place,
        # deduped, and the subsets are pruned to it (§363.1).
        result = provider_store.replace_models(
            record_id, models, default=str(body.get("default") or ""))
    except provider_store.RecordError as exc:
        return 400, {"status": 400, "error": exc.code,
                     "fields": {exc.field: str(exc)}}
    payload = {**routes_payload(), "record": result["record"],
               "model_count": result["model_count"], "default": result["default"],
               "pruned": result["pruned"],
               "default_changed": result["default_changed"],
               "previous_default": result["previous_default"]}
    return _ok(payload)


def h_provider_record_selection(body) -> tuple[int, dict]:
    """Choose a record's curated/free subset, and optionally its default model.

    The records area's two selects and its Curated / Free / Unmark actions all
    post here, so one rule decides what a selection may contain (§363.1) and the
    reply carries the full routes payload the panel repaints from.
    """
    body = body or {}
    record_id = str(body.get("id") or body.get("record") or "").strip().lower()
    refusal = _store_refusal(record_id)
    if refusal is not None:
        return refusal
    try:
        chosen = provider_store.select_subsets(
            record_id, curated=body.get("curated"), free=body.get("free"),
            model=body.get("default"))
    except provider_store.RecordError as exc:
        code = STATUS_FOR_CODE.get(exc.code, 400)
        return code, {"status": code, "error": exc.code,
                      "fields": {exc.field: str(exc)}}
    return _ok({**routes_payload(), "id": record_id, "record": chosen})


ROUTES_EXTENSION = {
    "providers/status": {"method": "GET", "path": "/api/v3/providers/status",
                         "handler": h_providers_status},
    "providers/records": {"method": "POST", "path": "/api/v3/providers/records",
                          "handler": h_providers_record_add},
    "providers/records/remove": {"method": "POST",
                                 "path": "/api/v3/providers/records/remove",
                                 "handler": h_providers_record_remove},
    "providers/records/revert": {"method": "POST",
                                 "path": "/api/v3/providers/records/revert",
                                 "handler": h_providers_record_revert},
    # PART 370: the one act that resolves `record_not_in_store`. Copying a
    # configuration record into the store is deliberate, so it is its own call
    # and never a side effect of saving a model list.
    "providers/records/promote": {"method": "POST",
                                  "path": "/api/v3/providers/records/promote",
                                  "handler": h_provider_record_promote},
    "providers/records/key": {"method": "POST",
                              "path": "/api/v3/providers/records/key",
                              "handler": h_providers_record_key},
    "providers/discover": {"method": "POST",
                           "path": "/api/v3/providers/discover",
                           "handler": h_providers_discover},
    # The read form of the same path: which local engines answered, and what
    # they serve. Additive beside the POST, never a replacement for it.
    "providers/discover/local": {"method": "GET",
                                 "path": "/api/v3/providers/discover",
                                 "handler": h_providers_discover_local},
    "providers/discover/use": {"method": "POST",
                               "path": "/api/v3/providers/discover/use",
                               "handler": h_providers_discover_use},
    "providers/records/models": {"method": "POST",
                                 "path": "/api/v3/providers/records/models",
                                 "handler": h_provider_record_models},
    # PART 363 §363.3: one write for the two subsets and the default, so the
    # records area's selects and the model editor's four actions share a rule.
    "providers/records/selection": {"method": "POST",
                                    "path": "/api/v3/providers/records/selection",
                                    "handler": h_provider_record_selection},
    "providers/routes": {"method": "GET", "path": "/api/v3/providers/routes",
                         "handler": h_provider_routes},
    "providers/routes/save": {"method": "POST",
                              "path": "/api/v3/providers/routes/save",
                              "handler": h_provider_route_save},
    "providers/routes/remove": {"method": "POST",
                                "path": "/api/v3/providers/routes/remove",
                                "handler": h_provider_route_remove},
}
