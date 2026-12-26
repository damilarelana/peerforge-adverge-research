#!/usr/bin/env python3
"""One local-engine/model selection shared by all PeerForge apps (PART 386).

Reading is a bounded loopback probe (Ollama, llama.cpp, vLLM, Strata,
Magnitude). Writing
is one small JSON file (default ``~/.config/peerforge/local-engines.json``), so
the native app, the web consoles, the CLI and every sibling repo resolve the
same engine/model instead of each shipping its own half-dead endpoint list.

Strata is not a plain OpenAI-compatible server: its ``/v1/models`` lists only a
loaded instance, while ``/api/models`` and ``/api/native`` describe installed
models and their context maximum. The probe therefore reports the engine as
listening even when no model is loaded, and records ``context_window`` for every
model it can identify. A model with no known window has no entry, never 0.

Commands:
  list [--json]              probe and print engines + models
  current [--json]           print the saved selection
  use ENGINE MODEL [--base-url URL]
  gui                        a small Tk picker (radio engine, model dropdown)
"""
from __future__ import annotations

import json
import http.client
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

STATE_ENV = "PEERFORGE_LOCAL_ENGINES"
DEFAULT_STATE = Path("~/.config/peerforge/local-engines.json")

ENGINES: Tuple[Dict[str, str], ...] = (
    {"engine": "ollama", "label": "Ollama", "base_url": "http://127.0.0.1:11434",
     "env": "OLLAMA_BASE_URL", "kind": "ollama"},
    {"engine": "llamacpp", "label": "llama.cpp", "base_url": "http://127.0.0.1:8081",
     "env": "LLAMACPP_BASE_URL", "kind": "openai"},
    {"engine": "vllm", "label": "vLLM", "base_url": "http://127.0.0.1:8000",
     "env": "VLLM_BASE_URL", "kind": "openai"},
    {"engine": "magnitude", "label": "Magnitude", "base_url": "http://127.0.0.1:10100/inference",
     "env": "MAGNITUDE_BASE_URL", "kind": "openai"},
    {"engine": "strata", "label": "Strata", "base_url": "http://127.0.0.1:8080",
     "env": "STRATA_BASE_URL", "kind": "strata"},
)
MAX_BYTES = 256 * 1024
MAX_MODELS = 100
TIMEOUT = 0.75
# Local models are treated as context-poor regardless of their advertised
# maximum: a 32K/128K claim is a capability, not a safe working budget on an
# 8 GB card. A model that publishes no window is assumed to be 4K so a 1M cloud
# draft is never handed to it at full length.
LOCAL_CONTEXT_CEILING = 8192
LOCAL_CONTEXT_UNKNOWN = 4096

# The shared policy is optional at import time: the selector still works in a
# tree that has not copied it. When present it is authoritative for a model it
# names, which is how MiniCPM5 is kept at 4K even though the engine publishes a
# much larger capability.
try:
    import local_model_policy as _policy
except Exception:  # noqa: BLE001 - a missing policy is not an import failure
    _policy = None


def _policy_window(engine: str, model: str) -> Optional[int]:
    if _policy is None:
        return None
    try:
        payload = _policy.load()
        if engine == "strata":
            return int(payload["strata"]["context_window"])
        entry = (payload.get("providers") or {}).get(engine) or {}
        models = entry.get("models") or []
        if model in models:
            return int(entry.get("context_window") or 0) or None
    except Exception:  # noqa: BLE001 - a malformed policy falls back to probe
        return None
    return None


def state_path() -> Path:
    override = os.environ.get(STATE_ENV, "").strip()
    return Path(override).expanduser() if override else DEFAULT_STATE.expanduser()


def _get_json(url: str, timeout: float = TIMEOUT) -> Tuple[Optional[Any], Optional[str]]:
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None, "HTTP %s" % response.status
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                return None, "response too large"
            return json.loads(raw.decode("utf-8", "replace")), None
    except urllib.error.HTTPError as exc:
        return None, "HTTP %s" % exc.code
    except (urllib.error.URLError, http.client.HTTPException) as exc:
        return None, "connection failed: %s" % (getattr(exc, "reason", exc),)
    except Exception as exc:  # noqa: BLE001 — a probe never raises
        return None, str(exc)


def _context(row: Any) -> Optional[int]:
    """A model's context maximum from the field names the engines publish."""
    if not isinstance(row, dict):
        return None
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    for key, value in (
            ("context_window", row.get("context_window")),
            ("context_length", row.get("context_length")),
            ("contextMax", row.get("contextMax")),
            ("max_context_length", row.get("max_context_length")),
            ("max_model_len", row.get("max_model_len")),
            ("max_input_tokens", row.get("max_input_tokens")),
            ("n_ctx", row.get("n_ctx")),
            ("n_ctx", meta.get("n_ctx"))):
        if value in (None, ""):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            return number
    return None


def _model_rows(payload: Any) -> List[Dict[str, Any]]:
    """Model rows from the OpenAI, Ollama, and Strata library shapes."""
    raw: Any = None
    if isinstance(payload, dict):
        raw = payload.get("data")
        if not isinstance(raw, list):
            raw = payload.get("models")
        if not isinstance(raw, list):
            raw = payload.get("variants")
    if isinstance(raw, list):
        rows: List[Dict[str, Any]] = []
        for item in raw:
            if isinstance(item, str):
                rows.append({"id": item})
            elif isinstance(item, dict):
                ident = item.get("id") or item.get("name") or item.get("model")
                if not ident:
                    continue
                row = {"id": str(ident)}
                context = _context(item)
                if context:
                    row["context_window"] = context
                rows.append(row)
        return rows
    if isinstance(payload, list):
        return [_model_rows({"data": payload})][0]
    return []


def _models_from(payload: Any) -> List[str]:
    return [row["id"] for row in _model_rows(payload)]


def _strata_rows(library: Any, runtime: Any) -> List[Dict[str, Any]]:
    """Installed/loaded Strata models and their context windows.

    ``/api/models`` lists the whole catalog; only ``state`` in
    ``installed``/``loaded`` (or an explicit ``installed`` flag) is runnable.
    ``/v1/models`` is authoritative for a loaded instance and carries the
    runtime window in ``context_length``/``meta.n_ctx``.
    """
    rows: List[Dict[str, Any]] = []

    def add(ident: Any, context: Any = None, label: Any = None) -> None:
        text = str(ident or "").strip()
        if not text:
            return
        row = {"id": text}
        number = _context({"context_window": context}) if context is not None else None
        if number:
            row["context_window"] = number
        if label:
            row["name"] = str(label)[:200]
        rows.append(row)

    loaded = library.get("loaded") if isinstance(library, dict) else None
    current = library.get("current") if isinstance(library, dict) else None
    for value in (loaded, current):
        if isinstance(value, dict):
            add(value.get("id") or value.get("model") or value.get("apiModelId"),
                value.get("context_window") or value.get("context")
                or value.get("contextMax") or value.get("max_context"),
                value.get("label") or value.get("name"))
        elif isinstance(value, str):
            add(value)
    for row in (library.get("variants") if isinstance(library, dict) else None) or []:
        if not isinstance(row, dict) or row.get("state") != "loaded":
            continue
        add(row.get("id") or row.get("model"), row.get("context_length")
            or row.get("context"),
            row.get("label") or row.get("name"))
    for row in (runtime.get("data") if isinstance(runtime, dict) else None) or []:
        if isinstance(row, dict):
            add(row.get("id") or row.get("apiModelId"),
                row.get("context_length") or row.get("context_window"),
                row.get("name") or row.get("label"))
        elif isinstance(row, str):
            add(row)
    merged: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        merged[row["id"]] = row
    return list(merged.values())


def probe_engine(spec: Dict[str, str], timeout: float = TIMEOUT,
                 base_url: Optional[str] = None) -> Dict[str, Any]:
    base = (str(base_url or "").strip() or os.environ.get(spec["env"], "").strip()
            or spec["base_url"]).rstrip("/")
    rows: List[Dict[str, Any]] = []
    reason: Optional[str] = None
    listening = False
    loaded_contexts: Dict[str, int] = {}
    if spec["kind"] == "ollama":
        payload, error = _get_json(base + "/api/tags", timeout)
        if payload is not None:
            rows = _model_rows(payload)
            listening = True
        else:
            payload, error = _get_json(base + "/v1/models", timeout)
            rows = _model_rows(payload) if payload is not None else []
            listening = payload is not None
        # /api/ps is the only Ollama read that names the *loaded* context.
        # /api/tags and /v1/models publish no window at all.
        ps, _ps_error = _get_json(base + "/api/ps", timeout)
        if isinstance(ps, dict):
            for item in ps.get("models") or []:
                if not isinstance(item, dict):
                    continue
                ident = str(item.get("name") or item.get("model") or "").strip()
                context = _context(item)
                if ident and context:
                    loaded_contexts[ident] = context
        reason = error if not rows else None
    elif spec["kind"] == "strata":
        # `/v1/models` lists only a loaded instance; `/api/models` lists the
        # library and its state. `/api/serving` separates "listening, no model"
        # from "not running", so the row is honest in both cases.
        serving, serving_error = _get_json(base + "/api/serving", timeout)
        if isinstance(serving, dict) and serving.get("running") is True:
            listening = True
        library, library_error = _get_json(base + "/api/models", timeout)
        runtime, runtime_error = _get_json(base + "/v1/models", timeout)
        if library is not None or runtime is not None:
            listening = True
        rows = _strata_rows(library, runtime)
        if not rows:
            if listening:
                reason = "API listening; no model installed or loaded"
            else:
                reason = serving_error or library_error or runtime_error or "unreachable"
    else:
        payload, error = _get_json(base + "/v1/models", timeout)
        if payload is not None:
            rows = _model_rows(payload)
            listening = True
        reason = error if not rows else None
    seen: List[str] = []
    contexts: Dict[str, int] = dict(loaded_contexts)
    for row in rows:
        model = row["id"]
        if model in seen:
            continue
        seen.append(model)
        if row.get("context_window"):
            contexts[model] = int(row["context_window"])
    assumed: List[str] = []
    local = spec["engine"] in ("ollama", "llamacpp", "vllm", "strata", "magnitude")
    for model in seen:
        if model in contexts:
            contexts[model] = min(int(contexts[model]), LOCAL_CONTEXT_CEILING)
        elif local:
            contexts[model] = LOCAL_CONTEXT_UNKNOWN
            assumed.append(model)
    return {
        "engine": spec["engine"],
        "label": spec["label"],
        "base_url": base,
        "available": bool(seen),
        "listening": listening,
        "models": seen[:MAX_MODELS],
        "model_count": len(seen[:MAX_MODELS]),
        "model_contexts": dict(list(contexts.items())[:MAX_MODELS]),
        "context_assumed": assumed[:MAX_MODELS],
        "reason": reason,
    }


def discover(timeout: float = TIMEOUT) -> List[Dict[str, Any]]:
    return [probe_engine(spec, timeout=timeout) for spec in ENGINES]


def read_selection() -> Dict[str, Any]:
    path = state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"active": None, "models": {}}
    active = data.get("active") if isinstance(data, dict) else None
    models = data.get("models") if isinstance(data, dict) else {}
    return {"active": active if isinstance(active, dict) else None,
            "models": models if isinstance(models, dict) else {}}


def write_selection(engine: str, model: str, base_url: str = "",
                    context_window: Optional[int] = None) -> Dict[str, Any]:
    engine = str(engine).strip().lower()
    aliases = {"llama.cpp": "llamacpp", "llama-cpp": "llamacpp",
               "llama_cpp": "llamacpp", "v-llm": "vllm", "ollama:": "ollama",
               "strata:": "strata"}
    engine = aliases.get(engine, engine)
    model = str(model).strip()
    if not engine or not model:
        raise ValueError("engine and model are required")
    known = {spec["engine"]: spec for spec in ENGINES}
    if engine not in known:
        raise ValueError("unknown engine %r (choose %s)" %
                         (engine, ", ".join(sorted(known))))
    base = base_url.strip() or known[engine]["base_url"]
    # Record the window when the engine published one. This is what lets a
    # consumer size a prompt per model instead of assuming one global limit.
    policy_window = _policy_window(engine, model)
    if context_window is None and policy_window is not None:
        context_window = policy_window
    if context_window is None:
        probe = probe_engine(known[engine], base_url=base)
        context_window = (probe.get("model_contexts") or {}).get(model)
    try:
        window = int(context_window) if context_window is not None else None
    except (TypeError, ValueError):
        window = None
    if window is not None and window <= 0:
        window = None
    if window is not None:
        ceiling = policy_window if policy_window is not None else LOCAL_CONTEXT_CEILING
        window = min(window, ceiling)
    current = read_selection()
    models = dict(current.get("models") or {})
    models[engine] = model
    active = {"engine": engine, "model": model, "base_url": base}
    if window is not None:
        active["context_window"] = window
    payload = {
        "active": active,
        "models": models,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return payload


def active_model(engine: str) -> Optional[str]:
    """The saved model for one engine, if the active selection names it."""
    current = read_selection()
    active = current.get("active") or {}
    if str(active.get("engine") or "") != engine:
        return None
    model = str(active.get("model") or "").strip()
    return model or None


# ── CLI ────────────────────────────────────────────────────────────────────

def _print_engines(rows: List[Dict[str, Any]]) -> None:
    for row in rows:
        state = "available" if row["available"] else "unavailable"
        models = ", ".join(row["models"]) if row["models"] else "—"
        print("%-9s %-32s %-11s %s" % (row["label"], row["base_url"], state, models))
        if not row["available"] and row.get("reason"):
            print("          %s" % row["reason"])


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args.pop(0) if args else "list"
    as_json = "--json" in args
    args = [arg for arg in args if arg != "--json"]
    if command == "list":
        rows = discover()
        if as_json:
            print(json.dumps({"engines": rows}, indent=2))
        else:
            _print_engines(rows)
        return 0
    if command == "current":
        current = read_selection()
        if as_json:
            print(json.dumps(current, indent=2))
        else:
            active = current.get("active") or {}
            print("workflow uses: %s · %s" % (active.get("engine") or "not selected",
                                              active.get("model") or "—"))
        return 0
    if command == "use":
        if len(args) < 2:
            print("usage: local_engine_selection.py use ENGINE MODEL [--base-url URL]",
                  file=sys.stderr)
            return 2
        base = ""
        if "--base-url" in args:
            index = args.index("--base-url")
            base = args[index + 1] if index + 1 < len(args) else ""
        payload = write_selection(args[0], args[1], base)
        if as_json:
            print(json.dumps(payload, indent=2))
        else:
            print("workflow uses: %s · %s" % (payload["active"]["engine"],
                                              payload["active"]["model"]))
        return 0
    if command == "gui":
        return run_gui()
    print("usage: local_engine_selection.py [list|current|use|gui]", file=sys.stderr)
    return 2


def run_gui() -> int:  # pragma: no cover — exercised by hand on the desktop
    import tkinter as tk
    from tkinter import ttk, messagebox

    root = tk.Tk()
    root.title("PeerForge — local model engine")
    root.configure(bg="#121417")
    root.geometry("760x430")
    tk.Label(root, text="Local model engine for every PeerForge app",
             bg="#121417", fg="#e8e8e8", font=("Helvetica", 13, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
    tk.Label(root, text="Pick the engine and model the workflows should use. "
                        "The choice is shared by all five apps.",
             bg="#121417", fg="#9aa4b2", font=("Helvetica", 10)).pack(anchor="w", padx=14)
    body = tk.Frame(root, bg="#121417")
    body.pack(fill="both", expand=True, padx=14, pady=8)
    rows: List[Dict[str, Any]] = []

    def paint() -> None:
        for child in body.winfo_children():
            child.destroy()
        current = read_selection().get("active") or {}
        active = (current.get("engine"), current.get("model"))
        for row in rows:
            line = tk.Frame(body, bg="#181c21")
            line.pack(fill="x", pady=3)
            tk.Label(line, text=row["label"], bg="#181c21", fg="#e8e8e8",
                     width=10, anchor="w", font=("Helvetica", 10, "bold")).pack(side="left", padx=6)
            if row["available"]:
                var = tk.StringVar(value=next((m for m in row["models"]
                                               if (row["engine"], m) == active),
                                              row["models"][0] if row["models"] else ""))
                box = ttk.Combobox(line, textvariable=var, values=row["models"],
                                   width=34, state="readonly")
                box.pack(side="left", padx=6)
                tk.Button(line, text="Use", command=lambda r=row, v=var: choose(r, v.get()),
                          bg="#2d6cdf", fg="white", relief="flat",
                          font=("Helvetica", 9, "bold"), padx=10).pack(side="left", padx=4)
            else:
                tk.Label(line, text="unavailable — " + (row.get("reason") or ""),
                         bg="#181c21", fg="#e06c75", font=("Helvetica", 9)).pack(side="left", padx=6)
        active_text = "workflow uses: %s · %s" % (active[0] or "not selected", active[1] or "—")
        tk.Label(root, text=active_text, bg="#121417", fg="#98c379",
                 font=("Helvetica", 10, "bold")).pack(anchor="w", padx=14, pady=4)

    def refresh() -> None:
        rows[:] = discover()
        paint()

    def choose(row: Dict[str, Any], model: str) -> None:
        if not model:
            return
        write_selection(row["engine"], model, row["base_url"])
        paint()
        messagebox.showinfo("PeerForge", "Workflow now uses %s · %s" % (row["label"], model))

    buttons = tk.Frame(root, bg="#121417")
    buttons.pack(fill="x", padx=14, pady=(0, 10))
    tk.Button(buttons, text="Refresh", command=refresh, bg="#232830", fg="#e8e8e8",
              relief="flat", font=("Helvetica", 9)).pack(side="left")
    tk.Button(buttons, text="Close", command=root.destroy, bg="#232830", fg="#e8e8e8",
              relief="flat", font=("Helvetica", 9)).pack(side="right")
    refresh()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
