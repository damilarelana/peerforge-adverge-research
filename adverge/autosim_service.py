"""Warm AutoSim broker (contract ``adverge-autosim-service/1``).

AutoSim itself is a one-shot CLI plus a per-run viewer server. This module is
the long-lived part that keeps the runtime and viewer warm while it waits for
an explicit request. It never starts a search on its own and it never invokes a
model at startup.

Boundary:

* the HTTP server binds loopback only;
* mutating requests require the per-state token;
* the agent is explicit from ``AUTOSIM_AGENT``/``--agent`` or the operator's
  ``pi`` harness binding; it is never an auto-detected harness;
* a run is only started by ``POST /runs``;
* the viewer is started by ``POST /viewer`` and stopped by ``DELETE /viewer``.

This module has no AutoSim import. A test or deployment points it at a fake
``autosim`` executable; the real runtime can be a pinned package.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

SCHEMA = "adverge-autosim-service/1"
DEFAULT_AGENT = ""
AGENT_RE = re.compile(r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+/[A-Za-z0-9_.:-]+$")


def _agent_spec(value: Any) -> str:
    """Validate one ``harness:provider/model`` spec; empty means "use the pin".

    AutoSim shells out with this string, so anything outside the shape is
    refused rather than passed through.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) > 200 or not AGENT_RE.match(text):
        raise ValueError("agent must look like harness:provider/model")
    return text


def default_agent(config: Optional[Mapping[str, Any]] = None) -> str:
    """Resolve the default AutoSim agent from env or the operator pi binding."""
    env = str(os.environ.get("AUTOSIM_AGENT", "") or "").strip()
    if env:
        try:
            return _agent_spec(env)
        except ValueError:
            return ""
    try:
        from adverge.retrieval import routing

        route = routing.resolve_harness_binding("pi", config=config)
    except Exception:  # noqa: BLE001 - no binding means no default agent
        return ""
    if route.get("record") is None:
        return ""
    provider_id = str(route.get("provider_id") or "").strip()
    model = str(route.get("model") or "").strip()
    if not provider_id or not model:
        return ""
    agent = "pi:%s/%s" % (provider_id, model)
    try:
        return _agent_spec(agent)
    except ValueError:
        return ""
DEFAULT_PORT = 8795
VIEWER_RE = re.compile(r"AutoSim viewer:\s*(http://127\.0\.0\.1:\d+/?|http://localhost:\d+/? )")
RUNS_FILE = "runs.json"
MAX_RUNS = 50


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _version(binary: str) -> Optional[str]:
    try:
        proc = subprocess.run([binary, "--version"], capture_output=True, text=True,
                              timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (proc.stdout or proc.stderr or "").strip().splitlines()
    return text[-1].strip() if proc.returncode == 0 and text else None


class Broker:
    """The long-lived state: one viewer, a bounded set of run records."""

    def __init__(self, binary: str = "autosim", *,
                 agent: str = "",
                 state_dir: Path | str | None = None,
                 token: Optional[str] = None,
                 port: int = 0,
                 backend: Optional[str] = None):
        self.binary = str(binary)
        self.agent = str(agent or default_agent())
        self.backend = str(
            backend if backend is not None else os.environ.get("AUTOSIM_BACKEND", "auto")
        ).strip().lower() or "auto"
        if self.backend not in ("auto", "external", "local"):
            raise ValueError("autosim backend must be auto, external or local")
        self.state = Path(state_dir or (Path.home() / ".local" / "state" /
                                        "peerforge-autosim"))
        self.state.mkdir(parents=True, exist_ok=True)
        self.token = token or secrets.token_urlsafe(32)
        self.token_path = self.state / "token"
        self.token_path.write_text(self.token + "\n", encoding="utf-8")
        os.chmod(self.token_path, 0o600)
        self.port = int(port)
        self._lock = threading.RLock()
        self._viewer: Optional[subprocess.Popen] = None
        self._viewer_url: Optional[str] = None
        self._viewer_run: Optional[str] = None
        self._runs: Dict[str, Dict[str, Any]] = {}
        self._run_procs: Dict[str, subprocess.Popen] = {}
        self._load_runs()

    # ----------------------------------------------------------- run records
    def _load_runs(self) -> None:
        """Reload the bounded run list so a broker restart does not erase it."""
        path = self.state / RUNS_FILE
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(rows, list):
            return
        for row in rows[-MAX_RUNS:]:
            if isinstance(row, dict) and row.get("id"):
                self._runs[str(row["id"])] = dict(row)

    def _save_runs(self) -> None:
        rows = sorted(self._runs.values(), key=lambda row: str(row.get("started_at", "")))
        payload = json.dumps(rows[-MAX_RUNS:], indent=2, sort_keys=True) + "\n"
        target = self.state / RUNS_FILE
        temp = target.with_suffix(".tmp")
        try:
            temp.write_text(payload, encoding="utf-8")
            os.chmod(temp, 0o600)
            os.replace(temp, target)
        except OSError:
            pass

    def list_runs(self) -> List[Dict[str, Any]]:
        """The newest runs first; never the token and never a full log."""
        with self._lock:
            rows = [dict(row) for row in self._runs.values()]
        rows.sort(key=lambda row: str(row.get("started_at", "")), reverse=True)
        return rows[:MAX_RUNS]

    # ------------------------------------------------------------- health
    def _external_version(self) -> Optional[str]:
        if self.backend == "local":
            return None
        return _version(self.binary)

    def _uses_local(self, external_version: Optional[str] = None) -> bool:
        if self.backend == "local":
            return True
        if self.backend == "external":
            return False
        if external_version is None:
            external_version = self._external_version()
        return not bool(external_version)

    def health(self) -> Dict[str, Any]:
        external_version = self._external_version() if self.backend != "local" else None
        local = self._uses_local(external_version)
        backend = "local" if local else ("external" if external_version else "none")
        autosim = ("local-deterministic/1" if local
                   else (external_version if backend == "external" else None))
        return {
            "schema": SCHEMA,
            "ready": bool(autosim),
            "autosim": autosim,
            "backend": backend,
            "external_available": bool(external_version),
            "binary": shutil.which(self.binary) or self.binary,
            "agent": self.agent,
            "viewer": {"url": self._viewer_url, "run_dir": self._viewer_run},
            "runs": len(self._runs),
            "state": str(self.state),
            "checked_at": _now(),
        }

    # -------------------------------------------------------------- viewer
    def start_viewer(self, run_dir: Path | str) -> Dict[str, Any]:
        run = Path(run_dir).expanduser()
        if not (run.is_dir() or (run.is_file() and run.name.endswith(".sqlite"))):
            raise ValueError("run_dir must be a run directory or kb.sqlite")
        with self._lock:
            local_row = self._row_for_path(run)
            if local_row and ("local" in str(local_row.get("engine") or "")
                              or local_row.get("backend") == "local-deterministic"):
                url = "http://127.0.0.1:%d/local-viewer/%s" % (self.port, local_row["id"])
                self._viewer_url = url
                self._viewer_run = str(run)
                return {"ok": True, "url": url, "run_dir": str(run),
                        "backend": "local-deterministic", "already_running": False}
            if self._viewer is not None and self._viewer.poll() is None \
                    and self._viewer_run == str(run):
                return {"ok": True, "url": self._viewer_url, "run_dir": str(run),
                        "already_running": True}
            self.stop_viewer_locked()
            # AutoSim rejects --port 0; its own 8780-8799 allocator picks a
            # free loopback port and prints the URL we need.
            cmd = [self.binary, "viz", "ui", str(run), "--headless"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True,
                                    start_new_session=True)
            url = None
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                ready, _, _ = select.select([proc.stdout], [], [], 0.5)
                if not ready:
                    if proc.poll() is not None:
                        break
                    continue
                line = proc.stdout.readline()
                match = VIEWER_RE.search(line or "")
                if match:
                    url = match.group(1)
                    break
            if url is None:
                self._terminate(proc)
                raise RuntimeError("AutoSim viewer did not print a loopback URL")
            self._viewer = proc
            self._viewer_url = url
            self._viewer_run = str(run)
            return {"ok": True, "url": url, "run_dir": str(run),
                    "already_running": False}

    def _row_for_path(self, path: Path) -> Optional[Dict[str, Any]]:
        target = Path(path)
        for row in self._runs.values():
            kb = Path(str(row.get("kb") or ""))
            if target == kb or target.resolve() == kb.parent.resolve():
                return row
        return None

    def local_viewer_html(self, run_id: str) -> Optional[str]:
        row = self._runs.get(str(run_id))
        if not row:
            return None
        kb = Path(str(row.get("kb") or ""))
        for candidate in (kb.parent / "local_viewer.html", kb / "local_viewer.html"):
            try:
                if candidate.is_file():
                    return candidate.read_text(encoding="utf-8")
            except OSError:
                continue
        return None

    def stop_viewer_locked(self) -> None:
        if self._viewer is not None:
            self._terminate(self._viewer)
        self._viewer = None
        self._viewer_url = None
        self._viewer_run = None

    def stop_viewer(self) -> Dict[str, Any]:
        with self._lock:
            self.stop_viewer_locked()
        return {"ok": True}

    @staticmethod
    def _terminate(proc: subprocess.Popen) -> None:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
            except OSError:
                pass

    # ---------------------------------------------------------------- runs
    def start_run(self, *, app: Path | str, dataset: str,
                  iterations: int = 2, kb: Path | str | None = None,
                  agent: str | None = None) -> Dict[str, Any]:
        app_dir = Path(app).expanduser()
        if not app_dir.is_dir():
            raise ValueError("app is not a directory")
        if not str(dataset).strip():
            raise ValueError("dataset is required")
        try:
            count = max(1, min(20, int(iterations)))
        except (TypeError, ValueError):
            raise ValueError("iterations must be an integer")
        with self._lock:
            run_id = "run-%s" % secrets.token_hex(4)
            log = self.state / (run_id + ".log")
            # AutoSim writes the run bundle (run.json, metrics.json, summary.md,
            # attempts/, rollouts/) *beside* the KB and refuses a directory that
            # already holds one. Each run therefore gets its own directory; the
            # state root keeps only the token, the run index and the logs.
            run_dir = self.state / "runs" / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            kb_path = Path(kb).expanduser() if kb else run_dir / "kb.sqlite"
            external_version = self._external_version()
            if self._uses_local(external_version):
                row = {"id": run_id, "status": "running",
                       "agent": _agent_spec(agent) or self.agent,
                       "app": str(app_dir), "dataset": str(dataset),
                       "iterations": count, "kb": str(kb_path),
                       "log": str(log), "started_at": _now(),
                       "engine": "local-deterministic", "backend": "local-deterministic",
                       "pid": None}
                self._runs[run_id] = row
                threading.Thread(
                    target=self._run_local,
                    args=(run_id, app_dir, str(dataset), count, kb_path, run_dir, log),
                    daemon=True).start()
                threading.Thread(target=self._warm_viewer, args=(run_id, kb_path),
                                 daemon=True).start()
                self._save_runs()
                return dict(row)
            if not external_version:
                raise RuntimeError("AutoSim runtime is not available (backend=external)")
            cmd = [self.binary, "run", "--app", str(app_dir),
                   "--datasets", str(dataset), "--agent", _agent_spec(agent) or self.agent,
                   "--iterations", str(count), "--kb", str(kb_path)]
            with log.open("ab") as stream:
                proc = subprocess.Popen(cmd, cwd=str(app_dir), stdout=stream,
                                        stderr=subprocess.STDOUT,
                                        start_new_session=True)
            self._run_procs[run_id] = proc
            self._runs[run_id] = {"id": run_id, "status": "running",
                                  "agent": _agent_spec(agent) or self.agent,
                                  "app": str(app_dir), "dataset": str(dataset),
                                  "iterations": count, "kb": str(kb_path),
                                  "log": str(log), "started_at": _now(),
                                  "pid": proc.pid}
            threading.Thread(target=self._watch, args=(run_id, proc),
                             daemon=True).start()
            # AutoSim's viewer follows a live run, but it refuses an empty
            # path. As soon as the KB exists, warm the viewer so the first
            # click does not pay the server start.
            threading.Thread(target=self._warm_viewer, args=(run_id, kb_path),
                             daemon=True).start()
            self._save_runs()
            return dict(self._runs[run_id])

    def _warm_viewer(self, run_id: str, kb_path: Path) -> None:
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if kb_path.exists():
                try:
                    self.start_viewer(kb_path)
                except (OSError, RuntimeError, ValueError):
                    pass
                return
            time.sleep(0.5)

    def _run_local(self, run_id: str, app_dir: Path, dataset: str,
                   count: int, kb_path: Path, run_dir: Path, log: Path) -> None:
        from adverge.autosim_local import run_local

        status = "failed"
        code = 1
        result: Dict[str, Any] = {}
        try:
            result = run_local(app_dir=app_dir, dataset=dataset,
                               iterations=count, kb_path=kb_path,
                               run_dir=run_dir, run_id=run_id, log_path=log)
            if result.get("ok"):
                status, code = "completed", 0
        except Exception as exc:  # noqa: BLE001 - record the failure in the run
            try:
                log.open("a", encoding="utf-8").write("local run failed: %s\n" % exc)
            except OSError:
                pass
        with self._lock:
            row = self._runs.get(run_id)
            if row:
                row["status"] = status
                row["exit_code"] = code
                row["finished_at"] = _now()
                row["engine"] = "local-deterministic"
                if result.get("metrics"):
                    row["metrics"] = result.get("metrics")
                self._save_runs()
                if self._viewer_run and row.get("kb"):
                    shown = Path(str(self._viewer_run))
                    if shown.parent == Path(str(row["kb"])).parent:
                        self.stop_viewer_locked()

    def _watch(self, run_id: str, proc: subprocess.Popen) -> None:
        code = proc.wait()
        with self._lock:
            row = self._runs.get(run_id)
            if row:
                row["status"] = "completed" if code == 0 else "failed"
                row["exit_code"] = code
                row["finished_at"] = _now()
                self._save_runs()
                # The viewer is warmed as soon as the KB exists so the first
                # click does not pay the server start. Its headless server
                # snapshots the run at start-up, so a viewer that is still on
                # this run would keep showing "running" after the run stopped.
                # Stop it; the next "Open viewer" starts a fresh one on the
                # final bundle.
                if self._viewer_run and row.get("kb"):
                    shown = Path(str(self._viewer_run))
                    if shown.parent == Path(str(row["kb"])).parent:
                        self.stop_viewer_locked()

    def run_status(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._runs.get(run_id)
            if row is None:
                return None
            out = dict(row)
            try:
                out["log_tail"] = "\n".join(
                    Path(out["log"]).read_text(encoding="utf-8", errors="replace")
                    .splitlines()[-40:])
            except OSError:
                out["log_tail"] = ""
            return out


class Handler(BaseHTTPRequestHandler):
    server_version = "PeerForgeAutoSim/1"
    broker: Broker

    def log_message(self, fmt: str, *args: Any) -> None:  # silence default noise
        return

    def _send(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html: str) -> None:
        body = str(html).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        return self.headers.get("X-AutoSim-Token", "") == self.broker.token

    def _body(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, OSError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/local-viewer/"):
            run_id = self.path.split("/", 2)[2].split("?", 1)[0]
            html = self.broker.local_viewer_html(run_id)
            if html is None:
                return self._send(404, {"error": "unknown local viewer"})
            return self._send_html(200, html)
        if self.path == "/health":
            return self._send(200, self.broker.health())
        if self.path == "/runs":
            return self._send(200, {"runs": self.broker.list_runs()})
        if self.path == "/viewer":
            return self._send(200, {"url": self.broker._viewer_url,
                                    "run_dir": self.broker._viewer_run})
        if self.path.startswith("/runs/"):
            row = self.broker.run_status(self.path.split("/", 2)[2])
            return self._send(200 if row else 404, row or {"error": "unknown run"})
        return self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            return self._send(401, {"error": "missing or invalid X-AutoSim-Token"})
        body = self._body()
        try:
            if self.path == "/viewer":
                return self._send(200, self.broker.start_viewer(body.get("run_dir", "")))
            if self.path == "/runs":
                return self._send(201, self.broker.start_run(
                    app=body.get("app", ""), dataset=body.get("dataset", ""),
                    iterations=body.get("iterations", 2), kb=body.get("kb"),
                    agent=body.get("agent")))
        except (ValueError, RuntimeError, OSError) as error:
            return self._send(400, {"error": str(error)})
        return self._send(404, {"error": "not found"})

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._authorized():
            return self._send(401, {"error": "missing or invalid X-AutoSim-Token"})
        if self.path == "/viewer":
            return self._send(200, self.broker.stop_viewer())
        return self._send(404, {"error": "not found"})


class Client:
    """A tiny loopback client used by the app bridge and by tests."""

    def __init__(self, base_url: str, token: str, timeout: float = 20.0):
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout = max(0.2, float(timeout))

    def _request(self, method: str, path: str, body: Optional[Mapping[str, Any]] = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers={"X-AutoSim-Token": self.token,
                                                  "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    def health(self):
        return self._request("GET", "/health")

    def runs(self):
        return self._request("GET", "/runs")

    def viewer(self, run_dir: Path | str):
        return self._request("POST", "/viewer", {"run_dir": str(run_dir)})

    def stop_viewer(self):
        return self._request("DELETE", "/viewer")

    def run(self, app: Path | str, dataset: str, *, iterations: int = 2, kb=None,
            agent=None):
        body = {"app": str(app), "dataset": dataset,
                "iterations": iterations, "kb": kb}
        if agent:
            body["agent"] = str(agent)
        return self._request("POST", "/runs", body)

    def status(self, run_id: str):
        return self._request("GET", "/runs/" + run_id)


def make_server(broker: Broker, port: int = 0) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"broker": broker})
    server = ThreadingHTTPServer(("127.0.0.1", int(port)), handler)
    broker.port = server.server_address[1]
    return server


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Warm AutoSim loopback broker")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--binary", default=os.environ.get("AUTOSIM_BIN", "autosim"))
    parser.add_argument("--agent", default=os.environ.get("AUTOSIM_AGENT", ""))
    parser.add_argument("--state", default=os.environ.get("AUTOSIM_STATE"))
    parser.add_argument("--backend", default=os.environ.get("AUTOSIM_BACKEND", "auto"),
                        choices=("auto", "external", "local"))
    args = parser.parse_args(argv)
    broker = Broker(args.binary, agent=args.agent, state_dir=args.state,
                    port=args.port, backend=args.backend)
    server = make_server(broker, args.port)
    print("peerforge-autosim: http://127.0.0.1:%d (token %s)" %
          (broker.port, broker.token_path), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        broker.stop_viewer()
        server.server_close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
