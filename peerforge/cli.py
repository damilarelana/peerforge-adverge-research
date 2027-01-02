#!/usr/bin/env python3
# peerforge/cli.py — v9.6 operational CLI (PART 294 §294.3).
# stdlib only (argparse). Every subcommand calls a real leaf module and prints
# deterministic output. Exit 0 on success, 2 on usage error, 1 on failure.

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def cmd_calibration(args: argparse.Namespace) -> int:
    from adverge.calibration.reporter import compute_report, format_report_text
    report = compute_report()
    if args.summary:
        print("Benchmark: %d stale, %d noise (%d informative)"
              % (report["stale_count"], report["noise_count"], report["informative_count"]))
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    if args.text:
        print(format_report_text(report))
    return 0


def cmd_lessons(args: argparse.Namespace) -> int:
    _ = args
    ledger = Path("adverge/ledger/lessons.jsonl")
    size = 0
    if ledger.exists():
        size = sum(1 for line in ledger.open(encoding="utf-8") if line.strip())
    print(json.dumps({"ledger": str(ledger), "entries": size}, indent=2))
    return 0


def cmd_grader(args: argparse.Namespace) -> int:
    import tempfile
    from adverge.verification.grader_validator import validate_grader
    solution = Path(args.solution).read_text(encoding="utf-8")
    grader = Path(args.grader).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="grader-cli-") as tmp:
        verdict = validate_grader(solution, grader, Path(tmp))
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return 0 if verdict.get("status") == "VALIDATED" else 1


def cmd_skills(args: argparse.Namespace) -> int:
    from adverge.core.skill_registry import list_skills
    from adverge.core.skill_harvester import propose_skill_harvest
    if args.action == "list":
        print(json.dumps({"skills": list_skills(Path(args.dir))}, indent=2))
        return 0
    content = Path(args.file).read_text(encoding="utf-8")
    verdict = propose_skill_harvest(args.name, content, args.validations, Path(args.dir))
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return 0 if verdict.get("status") == "PROMOTED" else 1


def cmd_branches(args: argparse.Namespace) -> int:
    import adverge.core.session_branch as sb
    if getattr(sb, "BRANCH_LEDGER", None) is not None and args.ledger:
        sb.BRANCH_LEDGER = Path(args.ledger)
    if args.action == "list":
        print(json.dumps({"branches": sb.list_session_branches(args.session)}, indent=2))
        return 0
    print(json.dumps(sb.switch_to(args.branch_id, Path(args.view)), indent=2))
    return 0


def cmd_matrix(args: argparse.Namespace) -> int:
    """Matrix questions that are not about one harness: today, the per-mode floor."""
    from adverge.matrix import floor as floor_mod

    if args.action != "floor":
        print("unknown action: %s" % args.action)
        return 2
    from adverge.matrix.cells import MatrixState

    try:
        # Load the configured matrix, not an empty one: the question is whether *this*
        # install's membership can satisfy the mode, not whether a blank config could.
        result = floor_mod.check(None, args.mode, args.workflow,
                                 state=MatrixState.load())
    except KeyError as exc:
        print(str(exc).strip("'"))
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    elif result["ok"]:
        print("ok   %s on '%s': %d eligible, floor %d"
              % (result["mode"], result["workflow"], result["eligible"], result["floor"]))
    else:
        print("FAIL %s on '%s': %s" % (result["mode"], result["workflow"], result["reason"]))
    return 0 if result["ok"] else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    from adverge import doctor as _doctor
    if hasattr(_doctor, "register_part29x_checks"):
        _doctor.register_part29x_checks()
    from adverge.invariants.registry import get_checks
    checks = get_checks()
    v96 = [(i, d, f) for i, d, f in checks if i.startswith("INV-50") or i.startswith("INV-51")]
    failures = 0
    for inv_id, _desc, probe in sorted(v96):
        try:
            ok = bool(probe())
        except Exception as exc:  # noqa: BLE001 - probe isolation
            ok, exc = False, exc
        print("%s %s" % ("ok " if ok else "FAIL", inv_id))
        if not ok:
            failures += 1
    print("v96 probes: %d run, %d failed" % (len(v96), failures))

    # Per-mode floors. The matrix answers "may this harness run" and the runner enforces a
    # quorum at dispatch, but nothing checked the question in between — so an operator
    # could withdraw harnesses until a mode wanted more critics than its workflow had, and
    # find out after the work started. Reported here, before a run, with both numbers.
    from adverge.matrix.cells import MatrixState
    from adverge.matrix.floor import check as floor_check
    from adverge.runner.engine import PLANS

    state = MatrixState.load()
    floor_failures = 0
    for mode in sorted(PLANS):
        try:
            result = floor_check(None, mode, state=state)
        except Exception as exc:  # noqa: BLE001 - one mode must not hide the rest
            print("FAIL floor %s: %s" % (mode, exc))
            floor_failures += 1
            continue
        if result["ok"]:
            print("ok   floor %s: %d eligible, floor %d"
                  % (mode, result["eligible"], result["floor"]))
        else:
            print("FAIL floor %s: %s" % (mode, result["reason"]))
            floor_failures += 1
    if floor_failures:
        print("mode floors: %d unsatisfiable" % floor_failures)
        failures += floor_failures

    stale = console_freshness()
    if stale is not None:
        # A console left running from an earlier build is not a failure of the
        # tree, so it does not fail the command — but it has to be said, because
        # a page served by it looks like a regression in the tree (measured: the
        # packaged service on :8593 served a build without the vitals band while
        # this checkout had it).
        print(stale)
    return 1 if failures else 0


def console_freshness(port: int = None, timeout: float = 2.0) -> str:
    """One line about a console already listening, or None when none answers.

    Compares the running console's own identity answer with this tree's commit and
    with the presence of the vitals module in its static root. Three outcomes, all
    said out loud: same build, different build, or a console old enough that it
    predates `/api/v3/identity`.
    """
    import json as _json
    import subprocess as _sub
    import urllib.error as _err
    import urllib.request as _req
    from pathlib import Path as _Path

    target = int(port or 8593)
    base = "http://127.0.0.1:%d/api/v3/identity" % target
    try:
        with _req.urlopen(base, timeout=timeout) as reply:
            body = _json.loads(reply.read().decode("utf-8"))
    except _err.HTTPError as exc:
        if exc.code == 404:
            return ("warning: a console is listening on :%d but has no identity route — "
                    "it predates this build; restart it to see the current interface"
                    % target)
        return "warning: console on :%d answered %d for its identity" % (target, exc.code)
    except (OSError, ValueError):
        return None
    identity = body.get("payload", body) if isinstance(body, dict) else {}
    build = identity.get("build") or {}
    root = _Path(__file__).resolve().parents[1]
    try:
        head = _sub.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                        capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        head = ""
    serving = build.get("commit") or "unknown"
    frontend = _Path(build.get("frontend") or "/")
    if not (frontend / "vitals.js").is_file():
        return ("warning: the console on :%d serves %s, which has no vitals.js — "
                "that page is an older interface; restart the console to serve this tree"
                % (target, frontend))
    if head and serving not in ("unknown", head):
        return ("warning: the console on :%d serves commit %s; this tree is %s — "
                "restart the console to serve this tree" % (target, serving, head))
    return "console on :%d serves this build (%s, pid %s)" % (
        target, serving, identity.get("pid"))


def cmd_part311(args: argparse.Namespace) -> int:
    """Report the PART 311 runtime module/envelope status."""
    import json as _json
    from adverge.integration.part311_runtime import module_status
    print(_json.dumps(module_status(), indent=2, sort_keys=True))
    return 0


def _declared_harnesses() -> list:
    """Harness ids an `agents.yaml` actually declares, i.e. the ones with a command."""
    try:
        from adverge.agents.registry import load_registry

        return list(load_registry().harnesses())
    except Exception:  # noqa: BLE001 - a missing agents file declares nothing
        return []


def _harness_ids() -> list:
    """Every harness a route can name: the approved roster, then anything extra.

    The roster is the six harnesses this build ships (opencode · pi · omp ·
    hermes · dsh · prime-agent), so the terminal lists the real harnesses on the
    machine even before an `agents.yaml` exists — an empty list here read as
    "this build has no harnesses", which is not what an operator with six
    installed harnesses should see. A harness the roster does not carry stays
    listable when an agents file declares it, so a local addition is not hidden.
    """
    roster: list = []
    try:
        from adverge.matrix.cells import ROSTER

        roster = list(ROSTER)
    except Exception:  # noqa: BLE001 - keep the declared list if the roster moves
        roster = []
    out = list(roster)
    for harness in _declared_harnesses():
        if harness not in out:
            out.append(harness)
    return out


def cmd_promote_provider(args: argparse.Namespace) -> int:
    """Copy a configuration record into the provider store (PART 361 §361.4).

    The console offers this as the action attached to a refusal: a model list is
    written to the store, and a record that exists only in
    `routing_overrides.providers[]` has no store record to write. The page could
    do it and the terminal could not, which made the same workspace answer "not
    possible" to one shell and "press this" to the other.
    """
    from adverge.routing import provider_store

    record_id = (getattr(args, "id", "") or "").strip().lower()
    try:
        saved = provider_store.promote_record(record_id)
    except provider_store.RecordError as exc:
        print("refused: %s" % exc)
        return 1 if exc.code == "not_found" else 2
    print("copied %s into the provider store" % record_id)
    print("  base_url: %s" % (saved.get("base_url") or "-"))
    models = saved.get("models") or []
    print("  models:   %d saved%s" % (
        len(models), (" — default " + str(saved.get("model"))) if saved.get("model") else ""))
    print("  key:      %s" % ("set" if saved.get("key_state") == "set" else "not set"))
    return 0


def cmd_provider_discover_local(args: argparse.Namespace) -> int:
    """Scan the local engines: `provider discover` with no record id.

    This is the terminal face of `GET /api/v3/providers/discover`; the probing
    lives in `adverge/routing/local_discovery.py` so the command and the console
    cannot report different engines. The command is a read: it starts no engine
    and writes no file. `--json` is the machine-readable form, because the human
    table is for the operator and a script should not parse it.
    """
    from adverge.routing import local_discovery

    result = local_discovery.discover()
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    engines = list(result.get("engines") or [])
    print("Local engines (scanned %s)" % (result.get("scanned_at") or "-"))
    if not engines:
        print("  no engine rows")
        return 0
    for row in engines:
        telemetry = row.get("telemetry") or {}
        if telemetry.get("available"):
            measured = ", ".join(
                "%s=%s" % (key, telemetry.get(key) if telemetry.get(key) is not None
                           else "unavailable")
                for key in ("speed", "vram", "ram", "active_requests"))
            telemetry_text = "telemetry: %s" % measured
        else:
            telemetry_text = "telemetry: unavailable"
        print("  %-16s %-28s %-11s %3d model(s) · %s" % (
            str(row.get("engine") or "-"),
            str(row.get("base_url") or "-"),
            "available" if row.get("available") else "unavailable",
            int(row.get("model_count") or 0),
            telemetry_text))
        if not row.get("available") and row.get("reason"):
            print("    %s" % row["reason"])
    return 0


def cmd_provider(args: argparse.Namespace) -> int:
    """Provider records from the terminal (PART 361 §361.4).

    The console's Providers page writes these records through
    `gui/backend/providers_routes.py`; this command writes the same store, so an
    endpoint, a default model or a key set here is what the page shows, and a
    record deleted here disappears from the page. The key is read from stdin or
    a no-echo prompt and is never printed back: the store only reports whether a
    key is present.
    """
    import os

    from adverge.routing import provider_client, provider_store

    action = args.provider_command
    record_id = (getattr(args, "id", "") or "").strip().lower()

    if action == "discover" and not record_id:
        # No id: scan the local engines. This is the one `discover` form that
        # writes nothing, so it is handled before the "a provider id is
        # required" gate below. `--save`/`--default-model` are record writes and
        # cannot mean anything without the record they would write to.
        if getattr(args, "save", False) or \
                (getattr(args, "default_model", "") or "").strip():
            print("error: --save and --default-model need a record id: "
                  "provider discover <id>", file=sys.stderr)
            return 2
        return cmd_provider_discover_local(args)
    if action == "discover" and getattr(args, "json", False):
        print("error: --json is for the local scan (provider discover without a "
              "record id); drop it to fetch one record", file=sys.stderr)
        return 2

    if action == "list":
        rows = provider_store.view_records()
        if not rows:
            print("No provider records yet. Add one: peerforge provider add <id>")
            return 0
        print("%-14s %-50s %-22s %-8s key" % ("id", "base_url", "model",
                                              "protocol"))
        for row in rows:
            print("%-14s %-50s %-22s %-8s %s" % (
                row.get("id"), row.get("base_url") or "-", row.get("model") or "-",
                row.get("api_protocol") or "-", row.get("key_state") or "-"))
        return 0

    if action == "routes":
        harnesses = _harness_ids()
        mappings = provider_store.load_mappings()
        if not harnesses:
            print("No harnesses are declared (agents.yaml / config.json).")
            return 0
        print("%-16s %-20s %-34s %s" % ("harness", "provider", "model", "state"))
        declared = set(_declared_harnesses())
        for harness in harnesses:
            route = mappings.get(harness) or {}
            bound = str(route.get("provider_id") or "")
            # The state column repeats the console's vocabulary: a route that
            # cannot dispatch says why, rather than printing "bound" over a
            # record that was deleted or a model that was never chosen. A harness
            # the roster carries but `agents.yaml` does not declare has no command
            # to spawn, and the word for that is in the row, not in a manual.
            state = "bound" if bound else "config"
            if bound and route.get("enabled", True) is False:
                state = "disabled"
            elif bound and provider_store.record(bound) is None:
                state = "blocked: record %s does not exist" % bound
            elif bound and not str(route.get("model_id") or ""):
                state = "blocked: no model is selected"
            elif bound:
                # PART 363: the saved list can be refetched under a route that
                # still names a withdrawn id. That is a blocked route with a
                # reason, not a dispatch the endpoint will answer 404 for.
                target = provider_store.record(bound) or {}
                listed = [str(row.get("id")) for row in target.get("models") or []]
                model = str(route.get("model_id") or target.get("model") or "")
                if listed and model and model not in listed:
                    state = "blocked: model %s is not in the saved list" % model
            if harness not in declared:
                state += " · no agent command (agents.yaml)"
            print("%-16s %-20s %-34s %s" % (
                harness, bound or "-", str(route.get("model_id") or "-"), state))
        return 0

    if action in ("bind", "unbind"):
        harness = (getattr(args, "harness", "") or "").strip().lower()
        known = _harness_ids()
        if harness not in known:
            print("error: unknown harness %r" % harness, file=sys.stderr)
            print("known: %s" % ", ".join(known), file=sys.stderr)
            return 2
        mappings = provider_store.load_mappings()
        if action == "unbind":
            mappings.pop(harness, None)
            provider_store.save_mappings(mappings)
            print("%s: unbound (uses its configured agent)" % harness)
            return 0
        target = (getattr(args, "provider_id", "") or "").strip().lower()
        if not target:
            print("error: usage: peerforge provider bind <harness> <record-id> [--model M]",
                  file=sys.stderr)
            return 2
        record = provider_store.record(target)
        if record is None:
            print("error: no provider record %r" % target, file=sys.stderr)
            return 2
        listed = [str(row.get("id")) for row in record.get("models") or []]
        model = (getattr(args, "model", "") or "").strip() or str(record.get("model") or "")
        if not model and listed:
            model = listed[0]
        if listed and model not in listed:
            print("error: %s is not in %s's saved list (%s)"
                  % (model, target, ", ".join(listed[:6])), file=sys.stderr)
            return 2
        mappings[harness] = {"provider_id": target, "model_id": model, "enabled": True}
        provider_store.save_mappings(mappings)
        print("%s: bound to %s%s" % (harness, target, (" · " + model) if model else ""))
        return 0

    if action == "select":
        # PART 363 §363.4: the two subsets, from the terminal. With no flags this
        # is a read: it prints the saved list's selection and the default's
        # state, and writes nothing. `--curated ""` clears a subset, which is why
        # "absent" and "empty" are different values here.
        target = provider_store.record(record_id)
        if target is None:
            print("error: no provider record %r" % record_id, file=sys.stderr)
            return 2
        curated = getattr(args, "curated", None)
        free = getattr(args, "free", None)
        default = getattr(args, "default", None)
        if curated is None and free is None and default is None:
            view = provider_store.view_record(target)
            print("%s · %d saved model(s) · default %s (%s)" % (
                record_id, view["model_count"], view["model"] or "-",
                view["model_state"]))
            print("  curated: %s" % (", ".join(view["curated"]) or "-"))
            print("  free:    %s" % (", ".join(view["free"]) or "-"))
            print("  free candidates: %s" % (", ".join(view["free_candidates"]) or "-"))
            return 0
        try:
            view = provider_store.select_subsets(
                record_id, curated=curated, free=free, model=default)
        except provider_store.RecordError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        print("%s: curated %d · free %d%s" % (
            record_id, len(view["curated"]), len(view["free"]),
            (" · default " + view["model"]) if default is not None else ""))
        return 0

    if not record_id:
        print("error: a provider id is required", file=sys.stderr)
        return 2

    try:
        existing = provider_store.record(record_id)

        if action == "add":
            if existing is not None:
                print("error: provider %r already exists (use: provider edit %s)"
                      % (record_id, record_id), file=sys.stderr)
                return 2
            payload = {"id": record_id, "provider": record_id, "source": "cli"}
            for field, value in (("display_name", getattr(args, "display_name", "")),
                                 ("base_url", getattr(args, "base_url", ""))):
                if value:
                    payload[field] = value
            models = list(getattr(args, "model", []) or [])
            if models:
                payload["models"] = [{"id": value, "name": value} for value in models]
                payload["model"] = models[0]
            saved = provider_store.save_record(payload)
            if getattr(args, "api_key_stdin", False):
                value = sys.stdin.readline().rstrip("\r\n")
                if value:
                    provider_store.set_credential(record_id, value)
            print("%s: added (%s)" % (saved["id"], saved.get("base_url") or "no base URL"))
            return 0

        if existing is None:
            print("error: no provider record %r (add it first: provider add %s)"
                  % (record_id, record_id), file=sys.stderr)
            return 2

        if action == "edit":
            payload = {"id": record_id}
            changed = []
            for field, value in (("base_url", getattr(args, "base_url", None)),
                                 ("display_name", getattr(args, "display_name", None))):
                if value:
                    payload[field] = value
                    changed.append(field)
            model = getattr(args, "model", None)
            if model:
                payload["model"] = model
                changed.append("model")
            if not changed:
                print("error: nothing to change; pass --base-url, --model or "
                      "--display-name", file=sys.stderr)
                return 2
            saved = provider_store.save_record(payload, existing=existing)
            print("%s: %s updated (%s)" % (record_id, ", ".join(changed),
                                           saved.get("base_url") or "no base URL"))
            return 0

        if action == "key":
            if getattr(args, "clear", False):
                provider_store.clear_credential(record_id)
                print("%s: stored key cleared" % record_id)
                return 0
            if sys.stdin.isatty():
                import getpass
                value = getpass.getpass("%s API key (hidden): " % record_id)
            else:
                try:
                    value = sys.stdin.readline().rstrip("\r\n")
                except (OSError, ValueError):
                    value = ""
            if not value:
                print("error: no key supplied on stdin", file=sys.stderr)
                return 2
            env_name = str(existing.get("api_key_env") or "")
            provider_store.set_credential(record_id, value, env=env_name)
            print("%s: key stored write-only" % record_id)
            return 0

        if action == "delete":
            removed = provider_store.delete_record(
                record_id, force=getattr(args, "force", False))
            unbound = removed.get("unbound") or []
            print("%s: removed" % record_id)
            if unbound:
                print("  unbound harnesses: %s" % ", ".join(unbound))
            return 0

        if action == "discover":
            base = str(existing.get("base_url") or "")
            protocol = str(existing.get("api_protocol") or "openai-chat")
            key = provider_store.credential_value(record_id) or ""
            if not key:
                env_name = str(existing.get("api_key_env") or "")
                key = (os.environ.get(env_name) or "") if env_name else ""
            try:
                result = provider_client.discover_models(base, protocol, key)
            except provider_client.DiscoveryError as exc:
                print("%s: %s: %s" % (record_id, exc.code, exc), file=sys.stderr)
                return 1
            print("%s: %d model(s) from %s" % (record_id, result["count"], result["url"]))
            for row in result["models"][:40]:
                print("  - %s" % row["id"])
            if getattr(args, "save", False):
                # The fetched list is the record's model menu: `bind --model` and
                # the console's picker both read it, so saving is the step that
                # turns a read into a routable record. It replaces the list in
                # place — one list per record, never a union of two fetches.
                stored = []
                for row in result["models"]:
                    if not row.get("id"):
                        continue
                    entry = {"id": row["id"], "name": row.get("name") or row["id"]}
                    if row.get("context_window"):
                        entry["context_window"] = row["context_window"]
                    stored.append(entry)
                saved = provider_store.replace_models(
                    record_id, stored,
                    default=(getattr(args, "default_model", "") or "").strip())
                print("%s: saved %d model(s)%s" % (
                    record_id, saved["model_count"],
                    (" · default " + saved["default"]) if saved["default"] else ""))
                for name, dropped in sorted(saved["pruned"].items()):
                    print("  %s pruned: %s" % (name, ", ".join(dropped)))
                if saved["default_changed"]:
                    print("  default moved from %s to %s (the fetched list does not "
                          "publish the old one)" % (saved["previous_default"],
                                                    saved["default"]))
            return 0

    except provider_store.RecordError as exc:
        field = (" (%s)" % exc.field) if getattr(exc, "field", "") else ""
        print("error: %s%s" % (exc, field), file=sys.stderr)
        return 2

    print("error: unknown action %r" % action, file=sys.stderr)
    return 2


_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


def _wait_for_console(url: str, seconds: float) -> int:
    """Poll the console's own status route until it answers or the deadline passes.

    One interpreter, one socket at a time: the desktop launcher used to spawn a
    fresh `python3` per poll (0.040 s each, up to fifty), so its failure path
    spent 2.15 s of interpreter starts before it could report anything. The
    deadline is wall-clock and is not extended by a slow response — each request
    is bounded by the remaining budget — and this never starts a server.
    """
    import time
    import urllib.error
    import urllib.request

    deadline = time.monotonic() + max(0.0, float(seconds))
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return 1
        try:
            with urllib.request.urlopen(url, timeout=min(2.0, remaining)) as response:
                if response.status == 200:
                    return 0
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))


def cmd_serve(args: argparse.Namespace) -> int:
    """Serve the console and the API on one origin, and block (PART 336 §336.3).

    The shipped unit and the desktop launcher have always named this command
    (`peerforge serve --headless`) while the CLI had no `serve` at all, so the
    unit could not start and `GET /` was a 404 even when the server did. Both
    halves live in gui/backend/main.py; this is the name they call it by.

    `--headless` is accepted and means nothing else: the server was never
    headed, and the unit passes the flag. Rejecting it would keep the unit
    broken over a word.

    The bind is loopback by default. `--host` with anything else is refused
    unless `--allow-remote-bind` (or ADVERGE_ALLOW_REMOTE_BIND=1) is given,
    because this console authenticates with one local key and has no user
    accounts: publishing it to the network publishes every write route.
    """
    wait = getattr(args, "wait", None)
    if wait is not None:
        # Loopback only: a caller-named host would turn this flag into an SSRF
        # probe. The refusal happens before a socket is opened.
        if args.host not in _LOOPBACK_HOSTS:
            print("peerforge serve --wait: wait_requires_loopback", file=sys.stderr)
            return 2
        return _wait_for_console(
            "http://%s:%d/api/v3/deployment/status" % (args.host, args.port), wait)
    from gui.backend.main import bind_refusal, remote_bind_allowed, serve as _serve

    # A non-loopback bind publishes an unauthenticated console: refuse it unless
    # the caller said, explicitly and in words, that they accept that risk.
    allow_remote_bind = bool(getattr(args, "allow_remote_bind", False))
    if not remote_bind_allowed(args.host, allow_remote_bind):
        print(bind_refusal(args.host), file=sys.stderr)
        return 2

    try:
        _serve(host=args.host, port=args.port,
               allow_remote_bind=allow_remote_bind)
    except KeyboardInterrupt:
        return 0
    except OSError as exc:
        print("peerforge serve: cannot bind %s:%d: %s" % (args.host, args.port, exc),
              file=sys.stderr)
        return 1
    return 0



def cmd_refs(args) -> int:
    """Delegate to adverge.references.cli so there is one implementation.

    `refs --help` is passed straight through rather than re-declared here: a
    second copy of the subcommand table is how the CLI and the API drift.
    """
    from adverge.references import cli as refs_cli

    argv = list(getattr(args, "refs_args", []) or [])
    if not argv:
        argv = ["--help"]
    shelf_dir = getattr(args, "dir", None)
    if shelf_dir:
        argv = ["--dir", shelf_dir] + argv
    return int(refs_cli.main(argv))


def cmd_tui(args) -> int:
    """Delegate to the additive stdlib terminal client (``adverge_tui``)."""
    from adverge_tui.__main__ import main as tui_main
    argv = []
    for flag, attr in (("--service", "tui_service"), ("--attach-run", "tui_attach_run"),
                       ("--width", "tui_width"), ("--height", "tui_height"),
                       ("--interval", "tui_interval"), ("--fixture", "tui_fixture"),
                       ("--destination", "tui_destination")):
        value = getattr(args, attr, None)
        if value is not None:
            argv.extend([flag, str(value)])
    for flag, attr in (("--once", "tui_once"), ("--mock", "tui_mock"),
                       ("--no-color", "tui_no_color"),
                       ("--fullscreen", "tui_fullscreen"),
                       ("--attention", "tui_attention")):
        if getattr(args, attr, False):
            argv.append(flag)
    if getattr(args, "tui_session_dir", None) is not None:
        argv.extend(["--session-dir", str(args.tui_session_dir)])
    if getattr(args, "tui_strategy_task_dir", None):
        argv.extend(["--strategy-task-dir", str(args.tui_strategy_task_dir)])
    if getattr(args, "tui_strategy_task_id", None):
        argv.extend(["--strategy-task-id", str(args.tui_strategy_task_id)])
    rest = list(getattr(args, "tui_args", []) or [])
    if rest and rest[0] == "--":
        rest = rest[1:]
    argv.extend(rest)
    return int(tui_main(argv))


def cmd_literature(args) -> int:
    """Delegate citation auditing and dataset curation to adverge.literature."""
    from adverge.literature import cli as literature_cli

    argv = list(getattr(args, "literature_args", []) or [])
    if not argv:
        argv = ["--help"]
    return int(literature_cli.main(argv))


def cmd_specdeck(args) -> int:
    """Delegate optional system-wide SpecDeck discovery to adverge.specdeck."""
    from adverge.specdeck import main as specdeck_main

    argv = list(getattr(args, "specdeck_args", []) or [])
    if argv and argv[0] == "--":
        argv = argv[1:]
    return int(specdeck_main(argv))


def cmd_research(args) -> int:
    """Delegate to adverge.retrieval.cli so there is one parser per verb (PART 339).

    The shell owns the server, not the loop: `gui` is served here rather than
    from inside the retrieval package, which is why `adverge/retrieval/cli.py`
    resolves the shell lazily and only for that one verb (INV-5739).
    """
    from adverge.retrieval import cli as research_cli

    argv = list(getattr(args, "research_args", []) or [])
    if not argv:
        argv = ["--help"]
    if argv and argv[0] == "gui":
        class _Args:
            host = getattr(args, "host", None) or "127.0.0.1"
            port = int(getattr(args, "port", 0) or 8593)
            allow_remote_bind = bool(getattr(args, "allow_remote_bind", False))
        return int(cmd_serve(_Args()))
    # A top-level `peerforge --workspace … research …` is a one-shot override
    # for this process; hand it to the delegated parser rather than losing it
    # when the research entry point resets its own override.
    if getattr(args, "workspace", None) and "--workspace" not in argv:
        from adverge.workspace import cli_workspace
        active = cli_workspace()
        if active is not None:
            argv = ["--workspace", str(active)] + argv
    return int(research_cli.main(argv))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="peerforge", description="PeerForge Adverge v9.6 CLI")
    parser.add_argument("--workspace", default=None,
                        help="one-shot design workspace path (not persisted); validates "
                             "absolute, existing, writable directory with "
                             ".peerforge-workspace.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("calibration", help="Benchmark calibration report (PART 290)")
    p.add_argument("--summary", action="store_true")
    p.add_argument("--text", action="store_true")
    p.set_defaults(func=cmd_calibration)

    p = sub.add_parser("lessons", help="Lesson ledger stats (PART 289)")
    p.add_argument("action", nargs="?", default="stats", choices=["stats"])
    p.set_defaults(func=cmd_lessons)

    p = sub.add_parser("grader", help="Validate a grader.py against a solution (PART 292)")
    p.add_argument("action", nargs="?", default="validate", choices=["validate"])
    p.add_argument("solution")
    p.add_argument("grader")
    p.set_defaults(func=cmd_grader)

    p = sub.add_parser("skills", help="List or harvest skills (PART 291/292)")
    p.add_argument("action", choices=["list", "harvest"])
    p.add_argument("--dir", default="adverge/skills")
    p.add_argument("--name", default="")
    p.add_argument("--file", default="")
    p.add_argument("--validations", type=int, default=0)
    p.set_defaults(func=cmd_skills)

    p = sub.add_parser("branches", help="List or switch session branches (PART 293)")
    p.add_argument("action", choices=["list", "switch"])
    p.add_argument("--session", default="")
    p.add_argument("--branch-id", default="")
    p.add_argument("--view", default="session_view.json")
    p.add_argument("--ledger", default="")
    p.set_defaults(func=cmd_branches)

    p = sub.add_parser("matrix", help="Matrix questions that are not about one harness")
    p.add_argument("action", choices=["floor"], help="floor: can a workflow satisfy a mode")
    p.add_argument("--mode", default="swarm_relay", help="mode whose floor to check")
    p.add_argument("--workflow", default="default", help="workflow (matrix membership)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_matrix)

    p = sub.add_parser("doctor", help="Run v9.6 doctor probes (PART 295)")
    p.add_argument("--include-v96", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("part311", help="PART 311 runtime/envelope status (v9.9.2)")
    p.add_argument("action", nargs="?", default="status", choices=["status"])
    p.set_defaults(func=cmd_part311)

    # PART 336 §336.3: the command the shipped unit always named. Defaults match
    # the window's URL and the console's documented port, so `peerforge serve`
    # with no arguments is the thing the desktop entry expects to find.
    p = sub.add_parser("serve", help="Serve the console and API (PART 336)")
    p.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=8593, help="TCP port (default 8593)")
    p.add_argument("--headless", action="store_true",
                   help="accepted for the shipped unit; the server is never headed")
    p.add_argument("--allow-remote-bind", action="store_true",
                   help="allow a non-loopback --host; accepts the exposure risk")
    p.add_argument("--wait", type=float, default=None, metavar="SECONDS",
                   help="poll a running console until it answers, then exit 0/1")
    p.add_argument("--workspace", default=argparse.SUPPRESS,
                   help="one-shot design workspace path for this process only")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("tui", help="Terminal dashboard over the local /api/v3 service")
    p.add_argument("--service", dest="tui_service", default=None,
                   help="loopback service URL (default http://127.0.0.1:8593)")
    p.add_argument("--attach-run", dest="tui_attach_run", default=None,
                   metavar="TASK_ID", help="attach to a specific run/task id")
    p.add_argument("--once", dest="tui_once", action="store_true",
                   help="render one plain-text snapshot and exit (no ANSI, no threads)")
    p.add_argument("--width", dest="tui_width", type=int, default=None,
                   help="snapshot width in cells (minimum supported 80)")
    p.add_argument("--height", dest="tui_height", type=int, default=None,
                   help="snapshot height in lines (minimum supported 24)")
    p.add_argument("--interval", dest="tui_interval", type=float, default=None,
                   help="polling interval floor in seconds")
    p.add_argument("--mock", dest="tui_mock", action="store_true",
                   help="deterministic fixture replay (reads only; writes refuse)")
    p.add_argument("--fixture", dest="tui_fixture", default=None,
                   help="named deterministic fixture (convergence, sequential, "
                        "sequential_refusal, phased, unported, unknown_mode, disconnected)")
    p.add_argument("--no-color", dest="tui_no_color", action="store_true",
                   help="disable color (status words/brackets remain)")
    p.add_argument("--fullscreen", dest="tui_fullscreen", action="store_true",
                   help="focus-only full-width layout")
    p.add_argument("--attention", dest="tui_attention", action="store_true",
                   help="opt-in terminal bell/OSC attention cues")
    p.add_argument("--session-dir", dest="tui_session_dir", default=None,
                   help="override the TUI session journal directory")
    p.add_argument("--destination", dest="tui_destination", default=None,
                   help="starting destination: research, runs, library, observatory, "
                        "settings, guide (or 1-6)")
    p.add_argument("--strategy-task-dir", dest="tui_strategy_task_dir", default=None,
                   help="show the read-only Strategy/Publication Co-Lead panel")
    p.add_argument("--strategy-task-id", dest="tui_strategy_task_id", default=None,
                   help="show the Strategy/Publication Co-Lead panel for a task id")
    p.add_argument("tui_args", nargs=argparse.REMAINDER,
                   help="extra options passed through to adverge_tui")
    p.set_defaults(func=cmd_tui)

    p = sub.add_parser("refs", help="Curated sources: files, images and links (PART 316)")
    # Declared here as well as on the delegated parser: an option the parent does
    # not know about is rejected before REMAINDER ever sees it.
    p.add_argument("--dir", default=None, help="shelf root; defaults to the config block")
    p.add_argument("refs_args", nargs=argparse.REMAINDER,
                   help="add | link | list | show | retry | rm | use | import | distill | stats | sanitize, then its arguments")
    p.set_defaults(func=cmd_refs)

    # PART 339 §339.23: one delegated group, the same REMAINDER shape the `refs`
    # group uses, so the parser and `docs/research_loop.md` cannot drift (CHK-1218).
    p = sub.add_parser(
        "research",
        help="Deep research: run, status, stop, list, gui, doctor, version (PART 339)")
    p.add_argument("--host", default=None, help="for `gui`: bind address")
    p.add_argument("--port", type=int, default=None, help="for `gui`: TCP port")
    p.add_argument("--allow-remote-bind", action="store_true",
                   help="for `gui`: allow a non-loopback --host; accepts the exposure risk")
    p.add_argument("--workspace", default=argparse.SUPPRESS,
                   help="one-shot design workspace path for this run only")
    p.add_argument("research_args", nargs=argparse.REMAINDER,
                   help="run | status | stop | list | gui | doctor | version, then its arguments")
    p.set_defaults(func=cmd_research)

    p = sub.add_parser(
        "literature",
        help="Citation auditing and schema-first dataset curation with provenance")
    p.add_argument("literature_args", nargs=argparse.REMAINDER,
                   help="check | curate | validate | list | show | status, then its arguments")
    p.set_defaults(func=cmd_literature)

    p = sub.add_parser(
        "specdeck",
        help="Optional system SpecDeck MCP service: status, tools, config")
    p.add_argument("specdeck_args", nargs=argparse.REMAINDER,
                   help="status | info | tools | call | mcp-command | mcp-config | skills, then its arguments")
    p.set_defaults(func=cmd_specdeck)
    # PART 361 §361.4: the provider records, from the terminal. The console's
    # Providers page writes the same store through gui/backend/providers_routes.py.
    provider = sub.add_parser("provider",
                             help="List, add, edit, test or delete provider records")
    provider_sub = provider.add_subparsers(dest="provider_command", required=True)
    provider_list = provider_sub.add_parser("list", help="Show the provider records")
    provider_list.set_defaults(func=cmd_provider)
    provider_add = provider_sub.add_parser(
        "add", help="Add a provider record; the catalog fills the endpoint")
    provider_add.add_argument("id")
    provider_add.add_argument("--base-url", default="", help="override the catalog endpoint")
    provider_add.add_argument("--model", action="append", default=[],
                              help="a model id; repeat for several (the first becomes the default)")
    provider_add.add_argument("--display-name", default="")
    provider_add.add_argument("--api-key-stdin", action="store_true",
                              help="read the key from stdin instead of prompting")
    provider_add.set_defaults(func=cmd_provider)
    provider_edit = provider_sub.add_parser(
        "edit", help="Change a record's endpoint, default model or display name")
    provider_edit.add_argument("id")
    provider_edit.add_argument("--base-url", default=None)
    provider_edit.add_argument("--model", default=None)
    provider_edit.add_argument("--display-name", default=None)
    provider_edit.set_defaults(func=cmd_provider)
    provider_key = provider_sub.add_parser(
        "key", help="Store a key (stdin, write-only) or clear the stored one")
    provider_key.add_argument("id")
    provider_key.add_argument("--clear", action="store_true")
    provider_key.set_defaults(func=cmd_provider)
    provider_delete = provider_sub.add_parser("delete", help="Delete a record")
    provider_delete.add_argument("id")
    provider_delete.add_argument("--force", action="store_true",
                                 help="unbind harnesses that route through it")
    provider_delete.set_defaults(func=cmd_provider)
    provider_discover = provider_sub.add_parser(
        "discover",
        help="Scan local engines (no id), or fetch one record's model list (id)")
    provider_discover.add_argument(
        "id", nargs="?", default="",
        help="provider record to fetch models for; omit to scan the local engines")
    provider_discover.add_argument("--save", action="store_true",
                                   help="store the fetched list on the record")
    provider_discover.add_argument("--default-model", default="",
                                   help="with --save: the record's default model")
    provider_discover.add_argument(
        "--json", action="store_true",
        help="with no id: print the local-engine report as JSON")
    provider_discover.set_defaults(func=cmd_provider)

    provider_promote = provider_sub.add_parser(
        "promote",
        help="Copy a configuration record into the provider store")
    provider_promote.add_argument("id")
    provider_promote.set_defaults(func=cmd_promote_provider)

    provider_routes = provider_sub.add_parser(
        "routes", help="Show each harness and the provider/model it runs")
    provider_routes.set_defaults(func=cmd_provider)

    # PART 363 §363.4: the two subsets, chosen from the terminal. No flags is a
    # read, so the same verb reports what it would change.
    provider_select = provider_sub.add_parser(
        "select",
        help="Show or set a record's curated/free models and default (no flag: read)")
    provider_select.add_argument("id")
    provider_select.add_argument("--curated", default=None,
                                 help="comma-separated ids from the saved list; \"\" clears")
    provider_select.add_argument("--free", default=None,
                                 help="comma-separated ids from the saved list; \"\" clears")
    provider_select.add_argument("--default", default=None,
                                 help="a model from the saved list; becomes the record's default")
    provider_select.set_defaults(func=cmd_provider)

    provider_bind = provider_sub.add_parser(
        "bind", help="Route one harness to a provider record and model")
    provider_bind.add_argument("harness")
    provider_bind.add_argument("provider_id", nargs="?", default="")
    provider_bind.add_argument("--model", default="")
    provider_bind.set_defaults(func=cmd_provider)

    provider_unbind = provider_sub.add_parser(
        "unbind", help="Return one harness to its configured agent")
    provider_unbind.add_argument("harness")
    provider_unbind.set_defaults(func=cmd_provider)

    # PART 473 / G7: the animation checkpoints. A read surface so the checkpoint
    # contract is reachable without a console, and one implementation (the module)
    # is what both the command and a future UI call.
    animation = sub.add_parser(
        "animation", help="Animation artifacts: check a scene and its rendered outputs")
    animation_sub = animation.add_subparsers(dest="animation_command", required=True)
    animation_check = animation_sub.add_parser(
        "check",
        help="Run the ordered checkpoints (intent, scene, prompt, execution, motion, visual)")
    animation_check.add_argument("--scene", required=True,
                                 help="scene JSON file (the animation scene contract)")
    animation_check.add_argument("--source", default="",
                                 help="the animated SVG source (path) to inspect")
    animation_check.add_argument("--rendered", default="",
                                 help="a rendered artifact (SVG/PNG/GIF/MP4) to inspect")
    animation_check.add_argument("--mime", default="",
                                 help="the rendered artifact's MIME type, e.g. video/mp4")
    animation_check.add_argument("--require", default="",
                                 help="comma-separated checkpoints that must be available "
                                      "(default: intent,scene,prompt)")
    animation_check.add_argument("--json", action="store_true",
                                 help="print the report as JSON")
    animation_check.set_defaults(func=cmd_animation)

    p = sub.add_parser("strategy", help="Strategy/Publication Co-Lead status for a task")
    from adverge.pipeline.strategy_status import add_arguments as add_strategy_arguments
    add_strategy_arguments(p)
    p.set_defaults(func=cmd_strategy)

    # PART 318 §318.5: the matrix, membership and decision family. Delegated so
    # there is one request builder per route, not a second copy of the rules.
    from peerforge.agent_cli import add_agent_parser

    add_agent_parser(sub)
    return parser


def cmd_animation(args) -> int:
    """Run the ordered animation checkpoints and name the cheapest repair (G7).

    A read: it parses the scene and the artifacts, runs the shipped validators and
    prints the verdict. It calls no model, starts no renderer and writes no file.
    """
    from adverge import animation_checkpoints

    scene_path = Path(getattr(args, "scene", "") or "")
    try:
        scene = json.loads(scene_path.read_text(encoding="utf-8"))
    except OSError as exc:
        print("cannot read scene: %s" % exc)
        return 2
    except ValueError as exc:
        print("scene is not JSON: %s" % exc)
        return 2
    source = getattr(args, "source", "") or None
    rendered = getattr(args, "rendered", "") or None
    require = [name.strip() for name in str(getattr(args, "require", "") or "").split(",")
               if name.strip()] or None
    report = animation_checkpoints.review(
        scene, source=source, rendered=rendered, mime=getattr(args, "mime", "") or "",
        require=require)
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["ok"] else 1
    for name in report["order"]:
        row = report["checkpoints"][name]
        print("%-10s %-12s %s" % (name, row["status"],
                                  "; ".join(row["findings"]) or "-"))
    if report["ok"]:
        print("ok: every required checkpoint passed")
        return 0
    repair = report["repair"]
    print("not ok: repair %s at checkpoint %s"
          % (repair["stage"] or "unknown", repair["checkpoint"] or "unknown"))
    return 1


def cmd_strategy(args) -> int:
    """Read-only Strategy/Publication Co-Lead status for a task."""
    from adverge.pipeline.strategy_status import from_namespace
    return from_namespace(args)


def main(argv=None) -> int:
    # Keys live outside the checkout; load them once before dispatch (incl. serve).
    from adverge.security import secrets_store
    secrets_store.load_env_file()
    args = build_parser().parse_args(argv)
    from adverge.workspace import (
        WorkspaceError, clear_cli_workspace, resolve_workspace, set_cli_workspace,
    )
    clear_cli_workspace()
    try:
        requested = getattr(args, "workspace", None)
        if requested is not None:
            set_cli_workspace(requested)
        resolve_workspace()
    except WorkspaceError as exc:
        print("workspace error: %s" % exc, file=sys.stderr)
        return 2
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
