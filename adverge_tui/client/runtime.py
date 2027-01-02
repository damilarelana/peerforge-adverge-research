"""Runtime polling, rate bounds and the shared service facade.

Cadences follow the TUI plan: runtime/run-contract/research-status poll at 2 s
while a run is active and 10 s idle; read-heavy destination surfaces poll at
5 s active / 30 s idle; metadata stays at 30-60 s. A token-bucket limiter keeps
bursts under 15 requests/second active and 5/second idle. ``--once`` never
starts a background thread.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from adverge_tui import policy, primitives
from adverge_tui.client import http as http_mod
from adverge_tui.client import sse as sse_mod
from adverge_tui.state import model

#: Destination extras beyond the core runtime/contract/status reads.
READ_PLAN: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "research": (),
    "runs": (),
    "library": (
        ("POST", "/api/v3/research/reports", "library_reports"),
        ("POST", "/api/v3/research/assets", "library_assets"),
        ("POST", "/api/v3/research/cards", "library_cards"),
        ("POST", "/api/v3/research/report", "report"),
        ("GET", "/api/v3/references/list", "references_list"),
    ),
    "observatory": (
        ("GET", "/api/v3/observability/status", "observability"),
        ("GET", "/api/v3/part311/status", "part311_status"),
        ("GET", "/api/v3/part311/budget", "part311_budget"),
        ("GET", "/api/v3/integrity/status", "integrity"),
        ("GET", "/api/v3/architecture/status", "architecture"),
        ("GET", "/api/v3/calibration/report", "calibration"),
        ("GET", "/api/v3/lessons/stats", "lessons"),
        ("GET", "/api/v3/vitals", "vitals"),
        ("GET", "/api/v3/trace/timeline", "trace_timeline"),
    ),
    "settings": (
        ("GET", "/api/v3/settings/workspace", "settings_workspace"),
        ("GET", "/api/v3/providers/status", "providers_status"),
        ("GET", "/api/v3/providers/routes", "providers_routes"),
        ("GET", "/api/v3/connections", "connections"),
        ("GET", "/api/v3/agents/status", "agents_status"),
        ("GET", "/api/v3/providers/discover", "providers_discover"),
    ),
    "guide": (),
}

CORE_READS: Tuple[Tuple[str, str, str], ...] = (
    ("GET", "/api/v3/run-contract", "contract"),
    ("GET", "/api/v3/research/modes", "modes"),
    ("GET", "/api/v3/research/status", "research"),
    ("GET", "/api/v3/research/queue", "research_queue"),
    ("GET", "/api/v3/runtime/status", "runtime"),
    ("GET", "/api/v3/runs/status", "runs"),
    ("GET", "/api/v3/settings/config", "settings_config"),
    ("GET", "/api/v3/part311/budget", "part311_budget"),
)

#: Service-facade path -> fixture payload key for deterministic replay.
FIXTURE_PATH_KEYS: Dict[Tuple[str, str], str] = {
    (method, path): key for method, path, key in CORE_READS
}
FIXTURE_PATH_KEYS.update({
    ("POST", "/api/v3/research/plan"): "plan_preview",
    ("POST", "/api/v3/research/status"): "research",
    ("POST", "/api/v3/research/report"): "report",
    ("POST", "/api/v3/research/tree"): "evidence_tree",
    ("POST", "/api/v3/research/logs"): "logs",
    ("POST", "/api/v3/research/final-output"): "final_output",
})
for _method, _path, _key in READ_PLAN.get("library", ()):
    FIXTURE_PATH_KEYS[(_method, _path)] = _key
for _destination in ("observatory", "settings"):
    for _method, _path, _key in READ_PLAN.get(_destination, ()):
        FIXTURE_PATH_KEYS[(_method, _path)] = _key


class PollCadence:
    """Interval table from the design plan (seconds)."""

    def __init__(self, active_runtime: float = 2.0, idle_runtime: float = 10.0,
                 active_read: float = 5.0, idle_read: float = 30.0,
                 metadata: float = 30.0) -> None:
        self.active_runtime = float(active_runtime)
        self.idle_runtime = float(idle_runtime)
        self.active_read = float(active_read)
        self.idle_read = float(idle_read)
        self.metadata = float(metadata)

    def runtime_interval(self, active: bool) -> float:
        return self.active_runtime if active else self.idle_runtime

    def read_interval(self, active: bool) -> float:
        return self.active_read if active else self.idle_read

    def metadata_interval(self) -> float:
        return self.metadata


class RateLimiter:
    """Minimum spacing between requests, enforcing an upper requests/second."""

    def __init__(self, max_per_second: float = 15.0,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.max_per_second = max(0.1, float(max_per_second))
        self._clock = clock
        self._sleep = sleep
        self._last: Optional[float] = None
        self._lock = threading.Lock()
        self.total = 0

    def acquire(self, max_per_second: Optional[float] = None) -> float:
        """Wait if needed; return the delay actually applied."""
        limit = max(0.1, float(max_per_second or self.max_per_second))
        spacing = 1.0 / limit
        with self._lock:
            now = self._clock()
            wait = (max(0.0, spacing - (now - self._last))
                    if self._last is not None else 0.0)
            if wait > 0:
                self._sleep(wait)
                now = self._clock()
            self._last = now
            self.total += 1
        return wait


class ServiceFacade:
    """Payload loader over either a live HTTP client or a fixed fixture."""

    def __init__(self, client: Optional[http_mod.HttpClient] = None,
                 fixture: Optional[Mapping[str, Any]] = None,
                 fixture_name: str = "convergence",
                 service: Optional[str] = None,
                 limiter: Optional[RateLimiter] = None) -> None:
        self.client = client
        self.fixture_name = fixture_name
        self.fixture = dict(fixture) if fixture is not None else None
        self.service = (service or (client.service if client is not None
                                    else policy.DEFAULT_SERVICE))
        self.limiter = limiter or RateLimiter(12.5)
        self.writes_allowed = fixture is None

    @property
    def is_fixture(self) -> bool:
        return self.fixture is not None

    def get(self, path: str, method: str = "GET",
            body: Optional[Mapping[str, Any]] = None,
            timeout: Optional[float] = None) -> http_mod.ApiResult:
        route = policy.route_for(method, path)
        method = route.method
        if self.fixture is not None:
            if self.fixture.get("disconnected"):
                return http_mod.ApiResult(
                    status=0, ok=False, error="unreachable", disconnected=True,
                    reason=self.service)
            key = FIXTURE_PATH_KEYS.get((method, path))
            if key is not None and key in self.fixture:
                return http_mod.ApiResult(status=200, ok=True,
                                          data=self.fixture[key])
            return http_mod.ApiResult(status=404, ok=False, error="fixture_missing",
                                      fields=[path],
                                      message="no fixture payload for this read")
        if self.client is None:
            return http_mod.ApiResult(status=0, ok=False, error="unreachable",
                                      disconnected=True, reason="no client")
        self.limiter.acquire()
        return self.client.request(method, path, body, timeout=timeout)

    def post(self, path: str, body: Optional[Mapping[str, Any]] = None,
             timeout: Optional[float] = None) -> http_mod.ApiResult:
        route = policy.route_for("POST", path)
        if route.kind != "write":
            # Workbench reads use POST bodies; they do not mutate state.
            return self.get(path, method="POST", body=body, timeout=timeout)
        if self.fixture is not None:
            return http_mod.ApiResult(
                status=409, ok=False, error="mock_read_only",
                message=("fixture/mock mode is read-only; start the TUI against a "
                         "live loopback service to perform writes"))
        if self.client is None:
            return http_mod.ApiResult(status=0, ok=False, error="unreachable",
                                      disconnected=True, reason="no client")
        self.limiter.acquire()
        return self.client.post(path, body, timeout=timeout)

    def write(self, path: str, body: Optional[Mapping[str, Any]] = None,
              timeout: Optional[float] = None) -> http_mod.ApiResult:
        return self.post(path, body, timeout=timeout)

    def _disconnected_payloads(self, reason: str = "unreachable") -> Dict[str, Any]:
        keys = ["contract", "modes", "research", "runtime", "runs",
                "settings_config", "part311_budget", "research"]
        errors = {"/api/v3/research/status": reason,
                  "/api/v3/runs/status": reason,
                  "/api/v3/runtime/status": reason,
                  "/api/v3/run-contract": reason,
                  "/api/v3/references/list": reason,
                  "research": reason, "runs": reason, "runtime": reason,
                  "references": reason}
        return {"service": self.service, "disconnected": True, "errors": errors}

    def read_payloads(self, destination: str = "research",
                      include_extra: bool = True,
                      task_id: Optional[str] = None) -> Dict[str, Any]:
        """Read the payload set for one destination; failures stay named."""
        if self.fixture is not None:
            payload = dict(self.fixture)
            payload["service"] = self.service
            return payload
        if self.client is None:
            return self._disconnected_payloads()
        payloads: Dict[str, Any] = {"service": self.service}
        errors: Dict[str, str] = {}
        first = True
        for method, path, key in CORE_READS:
            body = None
            call_method = method
            if method == "POST":
                body = {"task_id": task_id} if task_id else {}
            if task_id and path == "/api/v3/research/status":
                # GET answers the latest session; POST with task_id answers the
                # attached run, so --attach-run works against a live service.
                call_method = "POST"
                body = {"task_id": task_id}
            result = self.get(path, method=call_method, body=body)
            if result.disconnected:
                if first:
                    return self._disconnected_payloads(result.error or "unreachable")
                errors[path] = model.status_error_view(result.as_dict())
                continue
            first = False
            payloads[key] = result.data
            if not result.ok:
                errors[path] = model.status_error_view(result.as_dict())
        if include_extra:
            for method, path, key in READ_PLAN.get(destination, ()):
                body = None
                if method == "POST":
                    body = {"task_id": task_id} if task_id else {}
                result = self.get(path, method=method, body=body)
                if result.disconnected:
                    errors[path] = model.status_error_view(result.as_dict())
                    continue
                payloads[key] = result.data
                if not result.ok:
                    errors[path] = model.status_error_view(result.as_dict())
        payloads["errors"] = errors
        return payloads

    def read_overlay(self, path: str, body: Optional[Mapping[str, Any]] = None,
                     key: Optional[str] = None) -> Tuple[Optional[Any], Optional[str]]:
        """Read one workbench payload (POST read route or GET) for an overlay."""
        try:
            route = policy.route_for("POST", path)
            method = "POST"
        except policy.PolicyError:
            route = policy.route_for("GET", path)
            method = "GET"
        result = self.get(path, method=method, body=body or {})
        if result.disconnected:
            return None, model.status_error_view(result.as_dict())
        if not result.ok:
            return None, model.status_error_view(result.as_dict())
        data = result.data
        if key and isinstance(data, dict) and key in data:
            return data[key], None
        return data, None


class LiveMonitor:
    """Bounded background poller + optional SSE reader for interactive mode."""

    def __init__(self, facade: ServiceFacade,
                 destination_getter: Callable[[], str],
                 on_update: Callable[[Dict[str, Any]], None],
                 interval_override: Optional[float] = None,
                 pause: Optional[threading.Event] = None,
                 cadence: Optional[PollCadence] = None,
                 attach_run: Optional[str] = None,
                 use_sse: bool = True) -> None:
        self.facade = facade
        self._destination_getter = destination_getter
        self.on_update = on_update
        self.interval_override = interval_override
        self.pause = pause or threading.Event()
        self.cadence = cadence or PollCadence()
        self.attach_run = attach_run
        self.use_sse = use_sse and not facade.is_fixture
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._backfill = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._sse: Optional[sse_mod.SSEClient] = None
        self.ring = sse_mod.EventRing()
        self.sse_state: Dict[str, Any] = {"connected": False, "stale": False,
                                          "dropped_frames": 0, "reconnects": 0}
        self.last_payloads: Dict[str, Any] = {}
        self._lock = threading.Lock()
        self._last_extra = 0.0
        self._last_destination: Optional[str] = None
        self._last_active = False
        self.error_count = 0

    def request_refresh(self) -> None:
        self._wake.set()

    def _attach_sse(self) -> None:
        if not self.use_sse or self.facade.client is None:
            return
        self._sse = sse_mod.SSEClient(
            self.facade.client, ring=self.ring,
            on_frame=self._on_frame,
            on_reconnect=self._on_reconnect,
            on_state=lambda _state: self._wake.set(),
        )
        self._sse.start()

    def _on_frame(self, _frame: Any) -> None:
        """Publish ring activity without an extra HTTP poll per frame."""
        with self._lock:
            if not self.last_payloads:
                return
            payloads = dict(self.last_payloads)
        payloads["activity_items"] = [
            model.activity_item(frame) for frame in self.ring.frames(limit=500)
        ]
        payloads["ring_hidden"] = self.ring.hidden
        payloads["ring_hidden_marker"] = self.ring.hidden_marker()
        with self._lock:
            self.last_payloads = payloads
        try:
            self.on_update(payloads)
        except Exception:
            pass

    def _on_reconnect(self) -> None:
        # No SSE replay: force a contract/runtime/research read to fill the gap.
        self._backfill.set()
        self._wake.set()

    def _read_every(self, active: bool) -> float:
        if self.error_count > 0:
            interval = primitives.adaptive_interval(
                active, active_s=self.cadence.active_read,
                idle_s=self.cadence.idle_read,
                error_count=self.error_count, max_s=60.0)
        else:
            interval = self.cadence.read_interval(active)
        if self.interval_override is not None:
            interval = min(interval, float(self.interval_override))
        return max(0.25, interval)

    def _include_extra(self, destination: str, now: float) -> bool:
        """Read-heavy surfaces refresh at 5s active / 30s idle, not 2s/10s."""
        return bool(
            self._backfill.is_set()
            or self._last_destination != destination
            or (now - self._last_extra) >= self._read_every(self._last_active)
        )

    def _poll_once(self, include_extra: bool) -> Dict[str, Any]:
        destination = self._destination_getter()
        payloads = self.facade.read_payloads(destination, include_extra=include_extra,
                                             task_id=self.attach_run)
        if payloads.get("disconnected") or payloads.get("errors"):
            self.error_count = min(6, self.error_count + 1)
        else:
            self.error_count = 0
        payloads["sse_state"] = self.sse_snapshot()
        payloads["ring_hidden_marker"] = self.ring.hidden_marker()
        payloads["ring_hidden"] = self.ring.hidden
        payloads["activity_items"] = [
            model.activity_item(frame) for frame in self.ring.frames(limit=500)
        ]
        payloads["paused"] = bool(self.pause.is_set())
        with self._lock:
            self.last_payloads = payloads
        try:
            self.on_update(payloads)
        except Exception:
            pass
        return payloads

    def sse_snapshot(self) -> Dict[str, Any]:
        if self._sse is not None:
            state = self._sse.snapshot_state()
            self.sse_state = state
            return state
        return dict(self.sse_state)

    def _loop(self) -> None:
        try:
            while not self._stop.is_set():
                if self.pause.is_set():
                    self._wake.wait(0.5)
                    self._wake.clear()
                    continue
                destination = self._destination_getter()
                now = time.monotonic()
                include_extra = self._include_extra(destination, now)
                try:
                    payloads = self._poll_once(include_extra=include_extra)
                except Exception:
                    self.error_count = min(6, self.error_count + 1)
                    self._wake.wait(self._runtime_wait(False))
                    self._wake.clear()
                    continue
                self._last_destination = destination
                if include_extra:
                    self._last_extra = time.monotonic()
                if self._backfill.is_set():
                    self._backfill.clear()
                run_view = model.build_run_view(payloads, self.attach_run)
                active = bool(run_view.get("active"))
                self._last_active = active
                self._wake.wait(self._runtime_wait(active))
                self._wake.clear()
        except Exception:
            pass

    def _runtime_wait(self, active: bool) -> float:
        """Poll wait with adaptive backoff after read errors."""
        if self.error_count > 0:
            wait = primitives.adaptive_interval(
                active, active_s=self.cadence.active_runtime,
                idle_s=self.cadence.idle_runtime,
                error_count=self.error_count, max_s=60.0)
        else:
            wait = self.cadence.runtime_interval(active)
        if self.interval_override is not None:
            wait = min(wait, float(self.interval_override))
        return max(0.25, wait)

    def start(self) -> "LiveMonitor":
        if self._thread is not None and self._thread.is_alive():
            return self
        self._attach_sse()
        self._thread = threading.Thread(target=self._loop, name="adverge-tui-poll",
                                        daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._sse is not None:
            self._sse.stop(timeout=timeout)
            self._sse = None
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        self._thread = None

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.last_payloads)
