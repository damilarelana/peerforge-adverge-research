#!/usr/bin/env python3
# adverge/bus/events.py — v9.2 PART 281, PART 374
# Event bus extraction. Canonical location for emit_event and publish.
# Invariants: INV-4855 (canonical location), INV-4856 (leaf: imports only stdlib + L0)

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# ── PART 374: the swarm_sequential events ──
# The chain emits three event types through `emit_event`, and the console strip
# consumes them instead of polling files. The schema is registered here, beside
# the bus, so a consumer has one place to check a field name and a producer has
# one place to learn that a payload must stay JSON-safe. Values not named here
# are dropped before delivery: an event is a small status fact, not a channel
# for a record (records live on disk under the task directory).
SEQUENTIAL_EVENTS: Dict[str, Dict[str, tuple]] = {
    "seq_step_started": {
        "required": ("task_id", "step", "agent"),
        "optional": ("status", "mode"),
    },
    "seq_step_decided": {
        "required": ("task_id", "step", "agent", "decision"),
        "optional": ("status", "lift", "commit", "error_code"),
    },
    "seq_done": {
        "required": ("task_id", "status"),
        "optional": ("stop_reason", "winner", "promoted", "spawned_harnesses",
                     "skipped_harnesses", "steps", "pool_size", "sequence"),
    },
}


_JSON_SCALARS = (str, int, float, bool, type(None))


def _json_safe(value: Any) -> bool:
    """True when `value` can be delivered as-is (json.dumps succeeds)."""
    if isinstance(value, _JSON_SCALARS):
        return True
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return False
    return True


def sequential_event_payload(event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Shape one registered sequential event payload.

    Keeps only the documented keys, drops values that cannot be serialised, and
    raises `ValueError` when a required key is missing. The bus calls this for
    the registered event types (see `emit_event`), and a producer can call it
    directly to fail loudly in its own test before emitting.
    """
    schema = SEQUENTIAL_EVENTS.get(event_type)
    if schema is None:
        raise ValueError("not a registered sequential event: %r" % (event_type,))
    if not isinstance(payload, dict):
        raise ValueError("%s payload is not an object" % event_type)
    out: Dict[str, Any] = {}
    for key in schema["required"] + schema["optional"]:
        if key in payload and _json_safe(payload[key]):
            out[key] = payload[key]
    missing = [key for key in schema["required"] if key not in out]
    if missing:
        raise ValueError("%s payload is missing %s" % (event_type, ", ".join(missing)))
    return out


_SUBSCRIBERS: List[Callable[[str, Dict[str, Any]], None]] = []
_FALLBACK_LOG: Optional[Path] = None


def register_subscriber(fn: Callable[[str, Dict[str, Any]], None]) -> None:
    """Register a subscriber callable. Called once per process by the GUI backend."""
    if fn not in _SUBSCRIBERS:
        _SUBSCRIBERS.append(fn)


def unregister_subscriber(fn: Callable[[str, Dict[str, Any]], None]) -> bool:
    """Remove a subscriber. Returns True when one was removed.

    PART 334 §334.2: the console opens one subscription per connected tab. A
    registry with no removal would keep every closed tab alive for the life of
    the server.
    """
    try:
        _SUBSCRIBERS.remove(fn)
        return True
    except ValueError:
        return False


def set_fallback_log(path: Path) -> None:
    """Optional disk fallback for events when no subscriber exists yet."""
    global _FALLBACK_LOG
    _FALLBACK_LOG = path


def emit_event(event_type: str, payload: Dict[str, Any]) -> None:
    """
    Emit an event. Same signature and semantics as the previous
    `adverge.orchestrator.emit_event`. Never raises.

    If no subscribers are registered, the event is appended to the fallback
    log if configured. If neither is available, the event is silently
    dropped (fail-open).

    PART 374: an event registered in `SEQUENTIAL_EVENTS` is shaped to its
    JSON-safe schema first. An invalid payload (a missing required key, an
    unserialisable value) still cannot raise here — the bus is fail-open — but
    what a subscriber receives is always serialisable, so a consumer can relay
    the event over SSE without re-validating it.
    """
    if event_type in SEQUENTIAL_EVENTS:
        try:
            payload = sequential_event_payload(event_type, payload)
        except (TypeError, ValueError):
            payload = {key: value for key, value in dict(payload or {}).items()
                       if _json_safe(value)} if isinstance(payload, dict) else {}
    envelope = {
        "event": event_type,
        "payload": payload,
        "timestamp": time.time(),
    }
    for sub in list(_SUBSCRIBERS):
        try:
            sub(event_type, payload)
        except Exception:
            continue
    if not _SUBSCRIBERS and _FALLBACK_LOG is not None:
        try:
            _FALLBACK_LOG.parent.mkdir(parents=True, exist_ok=True)
            with _FALLBACK_LOG.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(envelope, sort_keys=True) + "\n")
        except Exception:
            pass


def publish(event_type: str, payload: Dict[str, Any]) -> None:
    """Alias for emit_event. Same semantics as the previous `gui.sse_bus.publish`."""
    emit_event(event_type, payload)
