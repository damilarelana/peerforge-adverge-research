# adverge/retrieval/magero.py
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional

from .observatory import ResearchPatternObservatory
from .atlas import BlindSpotAtlas
from adverge.paths import state_location

STATE_ENV = "ADVERGE_STATE_DIR"
DEFAULT_STATE_PATH = Path("adverge/retrieval/magero_state.json")


def state_path(configured: Optional[str] = None) -> Path:
    """Where the Magero cycle's state lives.

    `ADVERGE_STATE_DIR` redirects it for a packaged install and for tests; the
    default is the tracked path a source checkout has always used. A collection
    or a test must not rewrite a tracked file.
    """
    if configured:
        path = Path(configured).expanduser()
        if path.is_absolute() or path.exists():
            return path
        # A configured relative path that does not exist in the caller's tree
        # belongs to the user state, not to whatever repository happened to be
        # the working directory.
        return state_location(path)
    override = os.environ.get(STATE_ENV, "").strip()
    if override:
        return Path(override) / "magero_state.json"
    return state_location(DEFAULT_STATE_PATH)


class MageroCycle:
    PHASES = ("blind", "observe", "informed")

    def __init__(self, config: Dict):
        m = config.get("retrieval", {}).get("magero", {})
        self.enabled = m.get("enabled", True)
        self.cycle_length = max(1, int(m.get("cycle_length", 10)))
        self.state_path = state_path(m.get("state_path"))
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.observatory = ResearchPatternObservatory(config)
        self.atlas = BlindSpotAtlas(config)
        # Degrade cleanly when the dependencies are off.
        self.degraded = not (self.observatory.enabled and self.atlas.enabled)

    def _load(self) -> Dict:
        if not self.state_path.exists():
            return {"sessions_since_rotate": 0, "phase": "blind",
                    "last_observe_at": 0}
        try:
            return json.loads(self.state_path.read_text())
        except Exception:
            return {"sessions_since_rotate": 0, "phase": "blind",
                    "last_observe_at": 0}

    def _save(self, state: Dict) -> None:
        self.state_path.write_text(json.dumps(state, indent=2))

    def current_phase(self) -> str:
        if not self.enabled or self.degraded:
            return "informed"
        return self._load().get("phase", "blind")

    def record_session(self, session: Dict) -> Dict:
        """Called once per completed or halted session. Returns new state."""
        if not self.enabled or self.degraded:
            return {"phase": "informed", "sessions_since_rotate": 0,
                    "observation_count": 0}
        state = self._load()

        observation_count = 0
        failed = (session.get("status") in ("halted", "failed")
                  or session.get("phase") == "halted")
        if failed:
            # Every failed session records a region, whatever the Magero phase
            # (INV-5758). The earlier draft only logged inside `observe`, so a
            # failure during blind or informed left no trace.
            self.atlas.log_failure(
                question=session.get("question", ""),
                category=session.get("category", "general"),
                failure_type=session.get("halted_reason") or "verification_failed",
                details={"phase": session.get("phase"),
                         "records": len(session.get("sub_questions", []))})
            observation_count += 1

        if state.get("phase") == "observe":
            path = self.observatory.collect(session)
            if path:
                observation_count += 1
            state["last_observe_at"] = time.time()
            if observation_count == 0:
                # A silent empty cycle is a failure, not a success.
                state["observation_failure"] = True
            else:
                state.pop("observation_failure", None)
        else:
            state.pop("observation_failure", None)

        state["sessions_since_rotate"] = state.get("sessions_since_rotate", 0) + 1
        if state["sessions_since_rotate"] >= self.cycle_length:
            i = self.PHASES.index(state.get("phase", "blind"))
            state["phase"] = self.PHASES[(i + 1) % len(self.PHASES)]
            state["sessions_since_rotate"] = 0
        self._save(state)
        return {"phase": state["phase"],
                "sessions_since_rotate": state["sessions_since_rotate"],
                "observation_count": observation_count,
                "observation_failure": bool(state.get("observation_failure"))}
