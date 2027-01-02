"""The console's seam to the AutoSim broker (contract ``adverge-autosim-client/1``).

AutoSim is not vendored, installed or downloaded by this repository. A broker
(``adverge.autosim_service``) owns the runtime, the token and the viewer; this
module only answers two questions for the console and then carries the four
calls it needs:

1. *Is there a broker this process can reach?* — a token file it can read and a
   loopback socket that answers ``GET /health``;
2. *Is that broker ready?* — its ``autosim`` binary answers ``--version``.

The two are separate facts. A broker that answers but whose runtime is missing is
``available`` and **not** ``ready``; the page says why instead of disabling
silently.

Nothing here returns the token, starts a search on import, or calls a model.
The token is read from a file (or ``PEERFORGE_AUTOSIM_TOKEN``) and stays inside
this process; :func:`availability` names the *path* it read, never the value.

Resolution order, first readable wins:

* broker URL — ``PEERFORGE_AUTOSIM_URL``, else ``http://127.0.0.1:8795``;
* token — ``PEERFORGE_AUTOSIM_TOKEN``, else the first readable of
  ``PEERFORGE_AUTOSIM_TOKEN_FILE``, ``/var/lib/peerforge-autosim/token``
  (system broker, the installed service) and
  ``$XDG_STATE_HOME/peerforge-autosim/token``
  (``~/.local/state/peerforge-autosim/token``; user broker).

The system path is first on purpose: the installed service runs as
``peerforge`` and cannot traverse the desktop user's home (0750), so a console
that finds only the user file is a console whose page must gate the action.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

SCHEMA = "adverge-autosim-client/1"
DEFAULT_URL = "http://127.0.0.1:8795"
SYSTEM_STATE = Path("/var/lib/peerforge-autosim")
LOCAL_STATE = Path(".local") / "state" / "peerforge-autosim"
DOC = "docs/AUTOSIM_SERVICE.md"
HEALTH_TIMEOUT = 2.0
APP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_ITERATIONS = 20


def _environ(environ: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    return os.environ if environ is None else environ


def broker_url(environ: Optional[Mapping[str, str]] = None) -> str:
    """The loopback broker base URL; never a remote host by default."""
    value = str(_environ(environ).get("PEERFORGE_AUTOSIM_URL", "") or "").strip()
    return (value or DEFAULT_URL).rstrip("/")


def token_candidates(environ: Optional[Mapping[str, str]] = None,
                     home: Optional[Path] = None) -> List[Tuple[str, Path]]:
    """Every place a broker token may live, in resolution order.

    The list is static: it names the paths whether or not they exist, so a
    refusal can print the whole set instead of only the one it tried.
    """
    env = _environ(environ)
    home_dir = Path(home).expanduser() if home is not None else Path.home()
    rows: List[Tuple[str, Path]] = []
    explicit = str(env.get("PEERFORGE_AUTOSIM_TOKEN_FILE", "") or "").strip()
    if explicit:
        rows.append(("PEERFORGE_AUTOSIM_TOKEN_FILE", Path(explicit).expanduser()))
    rows.append(("system broker", SYSTEM_STATE / "token"))
    base = str(env.get("XDG_STATE_HOME", "") or "").strip()
    state = Path(base).expanduser() if base else home_dir / ".local" / "state"
    rows.append(("user broker", state / "peerforge-autosim" / "token"))
    return rows


def resolve(environ: Optional[Mapping[str, str]] = None,
            home: Optional[Path] = None) -> Dict[str, Any]:
    """Resolve the URL and the token without contacting the broker."""
    env = _environ(environ)
    result: Dict[str, Any] = {
        "schema": SCHEMA,
        "url": broker_url(env),
        "token": None,
        "token_source": None,
        "token_candidates": [str(path) for _kind, path in
                             token_candidates(env, home)],
        "missing": [],
    }
    inline = str(env.get("PEERFORGE_AUTOSIM_TOKEN", "") or "").strip()
    if inline:
        result["token"] = inline
        result["token_source"] = "environment"
        return result
    for kind, path in token_candidates(env, home):
        try:
            if path.is_file() and os.access(str(path), os.R_OK):
                result["token"] = path.read_text(encoding="utf-8").strip()
                result["token_source"] = kind
                break
        except OSError:
            continue
    if not result["token"]:
        result["missing"].append("broker token")
    return result


def client(environ: Optional[Mapping[str, str]] = None,
           home: Optional[Path] = None, timeout: float = HEALTH_TIMEOUT):
    """A broker client, or ``None`` when no token is readable.

    Returns ``(client, resolved)`` so a caller can name the path it used
    without reading the value.
    """
    from adverge.autosim_service import Client

    resolved = resolve(environ, home)
    if not resolved["token"]:
        return None, resolved
    return Client(resolved["url"], resolved["token"], timeout=timeout), resolved


def availability(environ: Optional[Mapping[str, str]] = None,
                 home: Optional[Path] = None,
                 probe: bool = True) -> Dict[str, Any]:
    """The one read behind the Program discovery card.

    ``available`` means *this process may act* (token + a broker that answers).
    ``ready`` means the broker's AutoSim runtime answers as well. The payload
    never carries the token; ``token_source`` is a path, not a value.
    """
    from adverge.autosim_service import Client

    resolved = resolve(environ, home)
    base: Dict[str, Any] = {
        "schema": SCHEMA,
        "available": False,
        "ready": False,
        "broker": resolved["url"],
        "token_source": resolved["token_source"],
        "token_candidates": resolved["token_candidates"],
        "missing": list(resolved["missing"]),
        "reason": "",
        "operator_path": DOC,
        "autosim": None,
        "agent": None,
        "viewer": {"url": None, "run_dir": None},
        "runs": [],
    }
    if not resolved["token"]:
        base["reason"] = ("No broker token is readable. The system broker keeps "
                          "it in %s; start the broker or point "
                          "PEERFORGE_AUTOSIM_TOKEN_FILE at one." % (SYSTEM_STATE / "token"))
        return base
    if not probe:
        base["available"] = True
        return base
    probe_client = Client(resolved["url"], resolved["token"], timeout=HEALTH_TIMEOUT)
    try:
        status, health = probe_client.health()
    except Exception as exc:  # noqa: BLE001 - a page read must not raise
        base["missing"].append("broker at " + resolved["url"])
        base["reason"] = "The broker at %s did not answer (%s)." % (
            resolved["url"], exc.__class__.__name__)
        return base
    if status != 200 or not isinstance(health, dict):
        base["missing"].append("broker at " + resolved["url"])
        base["reason"] = "The broker at %s answered HTTP %s." % (resolved["url"], status)
        return base
    base["available"] = True
    base["ready"] = bool(health.get("ready"))
    base["autosim"] = health.get("autosim")
    base["backend"] = health.get("backend")
    base["external_available"] = health.get("external_available")
    base["agent"] = health.get("agent")
    viewer = health.get("viewer") or {}
    if isinstance(viewer, dict):
        base["viewer"] = {"url": viewer.get("url"), "run_dir": viewer.get("run_dir")}
    if not base["ready"]:
        base["missing"].append("autosim binary")
        base["reason"] = ("The broker answers but its AutoSim runtime does not. "
                          "Provision the runtime with scripts/autosim_provision.py --check.")
    try:
        runs_code, runs_body = probe_client.runs()
        rows = runs_body.get("runs") if runs_code == 200 and isinstance(runs_body, dict) else []
        base["runs"] = rows if isinstance(rows, list) else []
    except Exception:  # noqa: BLE001 - the run list is a convenience, not the gate
        base["runs"] = []
    return base


# ------------------------------------------------------------------- apps
def apps_roots(environ: Optional[Mapping[str, str]] = None,
               state_dir: Optional[Path] = None) -> List[Path]:
    """The directories whose immediate children are AutoSim application dirs.

    ``PEERFORGE_AUTOSIM_APPS`` is a ``:``-separated list. The default is
    ``<adverge state>/autosim/apps`` so the console never reads the checkout and
    never guesses an operator's application repository.
    """
    env = _environ(environ)
    explicit = str(env.get("PEERFORGE_AUTOSIM_APPS", "") or "").strip()
    if explicit:
        return [Path(item).expanduser() for item in explicit.split(os.pathsep) if item]
    if state_dir is not None:
        return [Path(state_dir).expanduser() / "autosim" / "apps"]
    try:
        from adverge.paths import state_root
    except Exception:  # noqa: BLE001 - the default is the only fallback
        return [Path.home() / ".local" / "state" / "peerforge" / "adverge-research"
                / "autosim" / "apps"]
    return [state_root() / "autosim" / "apps"]


def _app_dir(repo: Path) -> Path:
    """The directory AutoSim's ``--app`` takes.

    AutoSim's documented layout is an application **repository** whose
    ``autosim/`` subdirectory defines the datasets (`autosim example copy`
    produces exactly that). A repository that is itself the application
    directory is accepted too; the value is checked by the broker, never
    guessed from the contents.
    """
    candidate = repo / "autosim"
    return candidate if candidate.is_dir() else repo


def apps(roots: Optional[Iterable[Path]] = None,
         environ: Optional[Mapping[str, str]] = None) -> List[Dict[str, str]]:
    """The application directories an operator has placed under the roots.

    Each immediate child is an application *repository*; the value passed to
    AutoSim is ``<repo>/autosim`` when that exists, else the child itself. A
    child is offered only when it is a real directory and its name matches
    :data:`APP_NAME_RE`. Nothing is read from inside it.
    """
    rows: List[Dict[str, str]] = []
    for root in (list(roots) if roots is not None else apps_roots(environ)):
        try:
            children = sorted(Path(root).iterdir())
        except OSError:
            continue
        for child in children:
            name = child.name
            if not APP_NAME_RE.match(name) or not child.is_dir():
                continue
            if any(row["name"] == name for row in rows):
                continue
            rows.append({"name": name, "root": str(Path(root)),
                         "repo": str(child), "path": str(_app_dir(child))})
    rows.sort(key=lambda row: row["name"])
    return rows


def resolve_app(name: str, roots: Optional[Iterable[Path]] = None,
                environ: Optional[Mapping[str, str]] = None) -> Path:
    """Resolve an application *name* to a directory under the configured roots.

    The browser never sends a path. A separator, ``..`` or a name outside
    :data:`APP_NAME_RE` is refused before any filesystem call, and the resolved
    path is re-checked against its root, so a symlinked escape is refused too.
    """
    clean = str(name or "").strip()
    if not APP_NAME_RE.match(clean):
        raise ValueError("app must be a single directory name, not a path")
    for row in apps(roots, environ):
        if row["name"] != clean:
            continue
        root = Path(row["root"]).resolve()
        candidate = Path(row["path"]).resolve()
        if candidate == root or root not in candidate.parents:
            raise ValueError("app resolves outside its configured root")
        return candidate
    raise ValueError("no configured application directory is named %r" % clean)


# ------------------------------------------------------------------- calls
def start(environ: Optional[Mapping[str, str]], app: Path,
          dataset: str, iterations: int, home: Optional[Path] = None,
          agent: str = ""
          ) -> Tuple[int, Dict[str, Any]]:
    """Start one discovery run; the caller resolves the app name first."""
    broker, _resolved = client(environ, home)
    if broker is None:
        return 503, {"error": "no broker token is readable"}
    label = str(dataset or "").strip()
    if not label:
        return 400, {"error": "dataset is required"}
    try:
        count = int(iterations)
    except (TypeError, ValueError):
        return 400, {"error": "iterations must be an integer"}
    if count < 1 or count > MAX_ITERATIONS:
        return 400, {"error": "iterations must be between 1 and %d" % MAX_ITERATIONS}
    try:
        return broker.run(app, label, iterations=count,
                          agent=str(agent or "").strip() or None)
    except Exception as exc:  # noqa: BLE001
        return 502, {"error": "the broker did not answer: %s" % exc}


def viewer(environ: Optional[Mapping[str, str]], run_id: str,
           action: str = "start", home: Optional[Path] = None
           ) -> Tuple[int, Dict[str, Any]]:
    """Start (or stop) the warmed viewer for one run."""
    broker, _resolved = client(environ, home)
    if broker is None:
        return 503, {"error": "no broker token is readable"}
    if action not in ("start", "stop"):
        return 400, {"error": "action must be start or stop"}
    try:
        if action == "stop":
            return broker.stop_viewer()
        code, rows = broker.runs()
        if code != 200:
            return code, rows
        row = next((item for item in (rows or {}).get("runs", [])
                    if item.get("id") == run_id), None)
        if row is None:
            return 404, {"error": "unknown run"}
        kb = Path(str(row.get("kb") or ""))
        if not kb.exists():
            return 409, {"error": "the run has no KB yet"}
        return broker.viewer(kb)
    except Exception as exc:  # noqa: BLE001
        return 502, {"error": "the broker did not answer: %s" % exc}


def handoff(environ: Optional[Mapping[str, str]], run_id: str,
            tasks_root: Path | str, home: Optional[Path] = None
            ) -> Tuple[int, Dict[str, Any]]:
    """Write one completed run as an ordinary task the Library can open.

    Reuses :mod:`adverge.autosim_task`, so the report, the task id and the
    viewer link are the same ones the CLI handoff writes. It refuses a run that
    is not complete and never replaces an existing task.
    """
    from adverge.autosim_task import build_report, write_task

    broker, _resolved = client(environ, home)
    if broker is None:
        return 503, {"error": "no broker token is readable"}
    try:
        code, body = broker.status(run_id)
    except Exception as exc:  # noqa: BLE001
        return 502, {"error": "the broker did not answer: %s" % exc}
    if code != 200 or not isinstance(body, dict):
        return 404, {"error": "unknown run"}
    if body.get("status") != "completed":
        return 409, {"error": "only a completed run can be handed off",
                     "status": body.get("status")}
    kb = Path(str(body.get("kb") or ""))
    if not kb.exists():
        return 409, {"error": "the run has no KB"}
    viewer_url = ""
    try:
        viewed_status, viewed = broker.viewer(kb)
        if viewed_status == 200 and isinstance(viewed, dict):
            viewer_url = str(viewed.get("url") or "")
    except Exception:  # noqa: BLE001 - a missing viewer must not lose the run
        viewer_url = ""
    summary = ""
    for name in ("summary.md", "summary.txt"):
        path = kb.parent / name
        if path.is_file():
            try:
                summary = path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                summary = ""
            break
    report = build_report(dataset=str(body.get("dataset") or ""),
                          status=str(body.get("status") or "completed"),
                          kb=kb, viewer_url=viewer_url, summary=summary,
                          log_tail=str(body.get("log_tail") or ""))
    task_id = "autosim-" + str(run_id)
    try:
        task = write_task(tasks_root, task_id, report,
                          dataset=str(body.get("dataset") or ""), kb=kb,
                          viewer_url=viewer_url, status="completed",
                          summary=summary)
    except FileExistsError:
        return 409, {"error": "a task already exists for this run", "task_id": task_id}
    return 201, {"task_id": task_id, "task_dir": str(task),
                 "viewer_url": viewer_url or None}

# --------------------------------------------------------------- agent pin
PIN_SCHEMA = "peerforge-autosim-agent-pin/1"
PIN_MODES = ("inherit", "model", "disabled")
def _default_agent() -> str:
    from adverge.autosim_service import default_agent

    return default_agent()


def _split_agent(agent: str) -> Tuple[str, str]:
    """``pi:provider/model`` -> (provider, model); empty pair when unparsable."""
    text = str(agent or "")
    if ":" in text:
        text = text.split(":", 1)[1]
    if "/" not in text:
        return "", ""
    provider, model = text.split("/", 1)
    return provider.strip(), model.strip()


def _pin_file() -> Path:
    """The operator's pin file: the same state root the rest of the app uses."""
    override = str(os.environ.get("ADVERGE_STATE_DIR", "") or "").strip()
    if override:
        return Path(override).expanduser() / "autosim" / "agent.json"
    try:
        from adverge.paths import state_root

        return Path(state_root()) / "autosim" / "agent.json"
    except Exception:  # noqa: BLE001 - a sibling app may have no paths module
        return (Path.home() / ".local" / "state" / "peerforge-adverge"
                / "autosim" / "agent.json")


def agent_pin(pin_path: Optional[Path] = None) -> Dict[str, Any]:
    """The saved pin, or the inherit default when nothing was saved.

    The default is ``inherit`` on purpose: a fresh install follows the workflow
    rather than silently pinning a model nobody chose.
    """
    path = Path(pin_path) if pin_path is not None else _pin_file()
    base: Dict[str, Any] = {"schema": PIN_SCHEMA, "mode": "inherit",
                            "provider": "", "model": "",
                            "allow_unverified": False, "saved_at": None,
                            "path": str(path)}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return base
    if not isinstance(data, dict):
        return base
    mode = str(data.get("mode") or "inherit")
    base.update({
        "mode": mode if mode in PIN_MODES else "inherit",
        "provider": str(data.get("provider") or ""),
        "model": str(data.get("model") or ""),
        "allow_unverified": bool(data.get("allow_unverified")),
        "saved_at": data.get("saved_at"),
    })
    return base


def save_agent_pin(payload: Mapping[str, Any], *,
                   pin_path: Optional[Path] = None) -> Dict[str, Any]:
    """Validate and persist one pin. Raises ``ValueError`` on a bad shape."""
    mode = str(payload.get("mode") or "inherit").strip().lower()
    if mode not in PIN_MODES:
        raise ValueError("mode must be one of: %s" % ", ".join(PIN_MODES))
    provider = str(payload.get("provider") or "").strip()
    model = str(payload.get("model") or "").strip()
    if mode == "model":
        if not provider or not model:
            raise ValueError("an explicit pin needs both provider and model")
        for value in (provider, model):
            if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", value):
                raise ValueError("provider and model allow letters, digits, . _ : -")
    else:
        provider = model = ""
    path = Path(pin_path) if pin_path is not None else _pin_file()
    data = {"schema": PIN_SCHEMA, "mode": mode, "provider": provider,
            "model": model,
            "allow_unverified": bool(payload.get("allow_unverified")),
            "saved_at": _now_stamp()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return dict(data, path=str(path))


def _now_stamp() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resolve_agent(pin: Mapping[str, Any], *,
                  workflow_provider: str = "",
                  workflow_model: str = "") -> Dict[str, Any]:
    """The agent string one AutoSim run will use, resolved now.

    ``inherit`` follows the workflow's ``pi`` cell: its provider plus the
    default model for that provider. ``model`` is the operator's explicit pin.
    ``disabled`` refuses the run. The caller freezes the returned ``agent`` into
    the run record, so a later config change cannot rewrite history.
    """
    mode = str(pin.get("mode") or "inherit")
    if mode == "disabled":
        return {"ok": False, "agent": "", "source": "disabled", "provider": "",
                "model": "", "reason": "AutoSim runs are disabled by the saved pin"}
    default_provider, default_model = _split_agent(_default_agent())
    if mode == "model":
        provider = str(pin.get("provider") or "")
        model = str(pin.get("model") or "")
        if not provider or not model:
            return {"ok": False, "agent": "", "source": "pin", "provider": provider,
                    "model": model, "reason": "the saved pin has no provider/model"}
        agent = "pi:%s/%s" % (provider, model)
        return {"ok": True, "agent": agent, "source": "pin", "provider": provider,
                "model": model, "reason": ""}
    route: Dict[str, Any] = {}
    try:
        from adverge.retrieval import routing

        route = routing.resolve_harness_binding("pi")
    except Exception:  # noqa: BLE001 - an unreadable seam falls back to config
        route = {}
    bound_provider = str(route.get("provider_id") or "") if route.get("record") is not None else ""
    bound_model = str(route.get("model") or "") if route.get("record") is not None else ""
    provider = (str(workflow_provider or "").strip()
                or bound_provider or default_provider)
    model = (str(workflow_model or "").strip()
             or (bound_model if provider == bound_provider else "")
             or default_model)
    if not provider or not model:
        return {"ok": False, "agent": "", "source": "inherit", "provider": provider,
                "model": model,
                "reason": "the workflow does not declare a model for pi"}
    agent = "pi:%s/%s" % (provider, model)
    return {"ok": True, "agent": agent, "source": "inherit", "provider": provider,
            "model": model, "reason": ""}


def agent_options(records: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Picker rows from the *existing* provider records (no second catalogue).

    Each row carries the facts the page needs to be honest: the cost tier only
    when the record marks the model free, the context window only when the
    provider reported one, and whether a probe has ever confirmed the model.
    """
    rows: List[Dict[str, Any]] = []
    for record in records or []:
        if not isinstance(record, dict) or not record.get("id"):
            continue
        provider = str(record["id"])
        free = {str(item) for item in record.get("free") or []}
        for item in record.get("models") or []:
            if isinstance(item, dict):
                model = str(item.get("id") or "")
                context = item.get("context_window")
                probe = item.get("probe")
            else:
                model = str(item); context = None; probe = None
            if not model:
                continue
            rows.append({
                "provider": provider, "model": model,
                "agent": "pi:%s/%s" % (provider, model),
                "tier": "free" if model in free else "unknown",
                "context_window": context,
                "verified": bool(isinstance(probe, dict) and probe.get("ok")),
            })
    return rows
