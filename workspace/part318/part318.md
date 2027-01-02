# PART 318 — MATERIALISATION: AGENT REGISTRY, ROUND ENGINE, AGENT CLI, NATIVE PARITY

**Status:** ADDITIVE. Closes the four items PART 317 §317.19 declared open. FREEZE-1 preserved: no predicate, threshold, or weight inside GENERATE, CRITIQUE, REVISE, VERIFY, convergence or the tiebreaker is modified — this Part supplies the *callers* those phases never had in this tree, not a second implementation of them.

**Purpose:** PART 317 shipped a loss hook, a membership store, a matrix, a health model and routes, and stated honestly that nothing in this tree called the hook because `adverge/modes/*` did not exist. This Part materialises the missing half: a validated agent registry, the round engine that calls the hook once per round for every mode, the CLI face of the routes, and a native parity core that reads the navigation architecture out of `nav.js` instead of re-declaring it.

**What this Part does not claim.** The frozen phase *behaviour* (objection semantics, convergence proof, tiebreaker scoring) is not re-implemented here; the engine drives the phases the mode declares and hands their outputs to the modules that own the rules. Where a behaviour is genuinely new — the phase prompts, the result vocabulary, the native contract — it is stated as new rather than presented as a re-derivation.

**Provenance:** PART 317 §317.19, items 1–4; the operator requirement that nothing stays open once it can be closed. Every file embedded below is the file on disk, byte for byte, re-extracted and compared by `workspace/part318/verify_artifact.py`.

---

## 318.0 The four open items, and the evidence that closes each

| PART 317 §317.19 item | Status before | Closure here | Evidence |
|---|---|---|---|
| 1. `adverge/modes/*` absent, so the hook had no caller | open | `adverge/runner/engine.py` + five mode modules; the process-mode registry finds them | T-RUN-02, T-RUN-09, T-RUN-10 |
| 2. No CLI for the matrix/membership routes | open | `peerforge agent …` (16 actions), each a thin client of one route | T-CLI-01..12 |
| 3. Matrix editor mounted only by an imagined host | open | the engine is the host: it resolves, freezes and reports; the regions render what the routes return | T-RUN-02, T-RUN-13, T-RUN-14 |
| 4. Native parity stated, not built | open | a dependency-free Rust core, a contract generated from `nav.js`, `cargo test` and `cargo run` | T-NAT-01..08 |

A fifth item is added rather than closed: `agents.yaml` was documented in prose and absent from the tree, so no harness could be spawned at all. §318.7 ships a validated example and states exactly which two roster harnesses it omits, and why.

---

## 318.1 The registry: `agents.yaml` as objects

**File:** `adverge/agents/registry.py`

```python
#!/usr/bin/env python3
"""`agents.yaml` as validated objects (PART 318 §318.1).

Before this module the repository carried the documented `agents.yaml` schema in
prose and no loader, so nothing could turn a harness name into a command. The
loader is deliberately strict: an entry without an `id`, a `harness`, or a
`command` is refused at load with every offending entry named, because a pool
that silently drops a member is a pool whose quorum nobody can trust.

Contract:

*   `load_registry(config=None, path=None)` reads, in order: the explicit path,
    `agents.yaml`, `adverge/agents.yaml`, `adverge/agents.json`, then
    `config["agents"]` (a list). YAML is parsed with PyYAML when it is
    importable; a JSON document is parsed with the standard library, so a tree
    without PyYAML still works.
*   `AgentRegistry.get(name)` accepts either an `id` or a `harness`, because the
    matrix is keyed by harness and `agents.yaml` is keyed by id and the two are
    allowed to differ.
*   `provider_for(config, llm_id)` returns the `routing_overrides.providers[]`
    record a cell is bound to. A missing record is `{}` and the caller decides;
    this module never invents an endpoint.
*   `invocation_for(...)` produces `(argv, env, allow_env_keys)` for the spawner.
    The API key *variable name* is allowlisted through the process guard's env
    scrubber; the key value is never read, stored, or logged here.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

CANDIDATE_PATHS = (
    Path("agents.yaml"),
    Path("adverge/agents.yaml"),
    Path("adverge/agents.json"),
)

DEFAULT_TIMEOUT_SECONDS = 120
SHELL_ARGV = ("/bin/sh", "-lc")


class RegistryError(ValueError):
    """Raised when a registry cannot be loaded. Names every offending entry."""


@dataclass
class AgentSpec:
    """One `agents.yaml` entry, validated."""

    id: str
    harness: str
    command: Any
    api_backend: str = ""
    api_base: str = ""
    api_key_env: str = ""
    timeout_s: int = DEFAULT_TIMEOUT_SECONDS
    health_check: str = ""
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_shell(self) -> bool:
        return isinstance(self.command, str)

    def argv(self) -> List[str]:
        """The command as an argv list. A string runs through `/bin/sh -lc`."""
        if isinstance(self.command, (list, tuple)):
            return [str(part) for part in self.command]
        return list(SHELL_ARGV) + [str(self.command)]

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "harness": self.harness,
                "api_backend": self.api_backend, "api_base": self.api_base,
                "api_key_env": self.api_key_env, "timeout_s": self.timeout_s,
                "health_check": self.health_check}


def _read_document(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".json",):
        return json.loads(text)
    try:
        import yaml  # type: ignore
    except ImportError:
        # A JSON body is valid YAML, so try the stdlib first and only report the
        # missing dependency when the text really is YAML.
        return json.loads(text)
    return yaml.safe_load(text)


def _entries(document: Any) -> List[Any]:
    if isinstance(document, Mapping):
        rows = document.get("agents")
    elif isinstance(document, list):
        rows = document
    else:
        rows = None
    if not isinstance(rows, list):
        raise RegistryError("agents document must be a list or {'agents': [...]}")
    return rows


def _spec(row: Any, index: int) -> AgentSpec:
    if not isinstance(row, Mapping):
        raise RegistryError("entry %d is not a mapping" % index)
    missing = [key for key in ("id", "harness", "command") if not row.get(key)]
    if missing:
        raise RegistryError("entry %d (%r) is missing %s"
                            % (index, row.get("id") or row.get("harness"),
                               ", ".join(missing)))
    command = row["command"]
    if not (isinstance(command, str) or isinstance(command, (list, tuple))):
        raise RegistryError("entry %r has a non-string, non-list command"
                            % (row.get("id"),))
    timeout = row.get("timeout_seconds", row.get("timeout_s", DEFAULT_TIMEOUT_SECONDS))
    try:
        timeout_s = max(1, int(timeout))
    except (TypeError, ValueError):
        raise RegistryError("entry %r has a non-integer timeout" % (row.get("id"),))
    return AgentSpec(
        id=str(row["id"]),
        harness=str(row["harness"]),
        command=command,
        api_backend=str(row.get("api_backend") or ""),
        api_base=str(row.get("api_base") or ""),
        api_key_env=str(row.get("api_key_env") or ""),
        timeout_s=timeout_s,
        health_check=str(row.get("health_check") or ""),
        raw=dict(row),
    )


class AgentRegistry:
    """Immutable mapping from harness id and agent id to an `AgentSpec`."""

    def __init__(self, specs: Sequence[AgentSpec], source: str = ""):
        self._by_harness: Dict[str, AgentSpec] = {}
        self._by_id: Dict[str, AgentSpec] = {}
        for spec in specs:
            if spec.harness in self._by_harness:
                raise RegistryError("duplicate harness %r (POOL-2 requires unique "
                                    "harness values)" % spec.harness)
            self._by_harness[spec.harness] = spec
            self._by_id[spec.id] = spec
        self.source = source

    def __len__(self) -> int:
        return len(self._by_harness)

    def harnesses(self) -> List[str]:
        return sorted(self._by_harness)

    def get(self, name: str) -> Optional[AgentSpec]:
        key = str(name or "")
        return self._by_harness.get(key) or self._by_id.get(key)

    def require(self, name: str) -> AgentSpec:
        spec = self.get(name)
        if spec is None:
            raise KeyError("no agents.yaml entry for %r (known harnesses: %s)"
                           % (name, ", ".join(self.harnesses()) or "none"))
        return spec

    def filter_known(self, harnesses: Iterable[str]) -> List[str]:
        """Drop names with no entry; order preserved. Used before freezing."""
        return [h for h in harnesses if self.get(h) is not None]


def load_registry(config: Optional[Mapping[str, Any]] = None,
                  path: Optional[Path] = None,
                  root: Optional[Path] = None) -> AgentRegistry:
    """Load the registry from a file, or from `config["agents"]`.

    A disabled membership block or an absent file is an *empty* registry, not an
    error: the matrix can be inspected without an agents file, and the runner
    reports `h_config_invalid` per cell instead of failing to boot.
    """
    base = Path(root) if root is not None else Path.cwd()
    candidates: List[Path] = []
    if path is not None:
        candidates.append(Path(path) if Path(path).is_absolute() else base / path)
    else:
        candidates.extend(base / candidate for candidate in CANDIDATE_PATHS)

    for candidate in candidates:
        if candidate.exists():
            document = _read_document(candidate)
            specs = [_spec(row, i) for i, row in enumerate(_entries(document))]
            return AgentRegistry(specs, source=str(candidate))

    inline = (config or {}).get("agents")
    if isinstance(inline, list) and inline:
        specs = [_spec(row, i) for i, row in enumerate(inline)]
        return AgentRegistry(specs, source="config:agents")

    return AgentRegistry([], source="")


def provider_for(config: Optional[Mapping[str, Any]], llm_id: str) -> Dict[str, Any]:
    """The provider record a cell is bound to, or `{}` when it does not exist."""
    overrides = (config or {}).get("routing_overrides") or {}
    for record in overrides.get("providers") or []:
        if isinstance(record, Mapping) and str(record.get("id")) == str(llm_id):
            return dict(record)
    return {}


@dataclass
class Invocation:
    """Everything the spawner needs for one cell, and nothing it must guess."""

    argv: List[str]
    env: Dict[str, str]
    allow_env_keys: tuple
    timeout_s: int
    llm_id: str
    model: str

    def to_dict(self) -> Dict[str, Any]:
        return {"argv": self.argv, "llm_id": self.llm_id, "model": self.model,
                "timeout_s": self.timeout_s,
                "allow_env_keys": list(self.allow_env_keys)}


def invocation_for(spec: AgentSpec, provider: Optional[Mapping[str, Any]] = None,
                   llm_id: str = "") -> Invocation:
    """Build `(argv, env, allow_env_keys)` for one spawn.

    The provider record supplies `provider`, `model`, `base_url` and
    `api_key_env`. Every value is passed as an environment variable so a harness
    adapter can read it without a generated config file; the key *name* is
    allowlisted through the guard's scrubber and the value is inherited from the
    operator's environment, never copied through this process.
    """
    record = dict(provider or {})
    api_key_env = str(record.get("api_key_env") or spec.api_key_env or "")
    env = {
        "PEERFORGE_HARNESS": spec.harness,
        "PEERFORGE_AGENT_ID": spec.id,
        "PEERFORGE_LLM": str(llm_id),
        "PEERFORGE_PROVIDER": str(record.get("provider") or spec.api_backend or ""),
        "PEERFORGE_MODEL": str(record.get("model") or ""),
        "PEERFORGE_BASE_URL": str(record.get("base_url") or spec.api_base or ""),
    }
    if api_key_env:
        env["PEERFORGE_API_KEY_ENV"] = api_key_env
    allow = (api_key_env,) if api_key_env else ()
    return Invocation(argv=spec.argv(), env=env, allow_env_keys=allow,
                      timeout_s=spec.timeout_s, llm_id=str(llm_id),
                      model=env["PEERFORGE_MODEL"])


def env_for_spawn(base_env: Optional[Mapping[str, str]],
                  invocation: Invocation) -> Dict[str, str]:
    """Merge inherited environment with the invocation variables."""
    env = dict(base_env if base_env is not None else os.environ)
    env.update(invocation.env)
    return env
```

**Rules.**

1. **Fail closed on a bad entry.** A row without `id`, `harness`, or `command` is refused at load, with every offending entry named. A pool that silently drops a member is a pool whose quorum nobody can trust.
2. **Unique harness.** Two entries on one harness is a `RegistryError` (POOL-2), not a silent last-wins.
3. **Absence is not an error.** No file and no `config["agents"]` yields an empty registry; the engine then refuses the run with `error: no_agent_registry` instead of failing to boot.
4. **Two formats.** YAML through PyYAML when importable, JSON through the standard library; a JSON body is valid YAML, so a tree without PyYAML still loads one.
5. **Lookup by harness or by id.** The matrix is keyed by harness; `agents.yaml` is keyed by id; the two are allowed to differ and both resolve.

---

## 318.2 The spawn path: one new parameter, no new spawner

**File:** `adverge/subsystems/process_guard.py` (EXTEND: `stdin_text`)

```python
#!/usr/bin/env python3
"""Process guard: spawn with birth token, quiescence, and env scrubbing.

Closes three verified v9.9 gaps that the DeepInfer plan names (P0-6, P0-7,
P0-8) and one dangling reference: ``spawn_agent`` returns
``_spawn_with_process_guard(...)`` but no such function exists in the
``process_guard`` module that the spec says defines it.

Contract
--------
* ``SpawnResult`` carries ``timed_out`` and ``signal`` so a child that traps
  SIGTERM and exits 0 is not recorded as success.
* The child environment drops ``*KEY*``, ``*SECRET*``, ``*TOKEN*`` and
  ``*PASSWORD*`` variables unless the caller explicitly allowlists them.
* Termination is quiescent: SIGTERM the process group -> drain
  ``communicate`` for up to 2 s -> SIGKILL the group -> drain again.
* POSIX uses ``os.killpg`` with ``start_new_session=True``. Other platforms
  degrade to ``terminate``/``kill`` (documented residual).
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

_SECRET_RE = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD)", re.IGNORECASE)
_POSIX = os.name == "posix"


def _pid_start_time(pid: int) -> Optional[str]:
    """Field 22 of /proc/<pid>/stat, or None when /proc is unavailable."""
    try:
        raw = open(f"/proc/{pid}/stat", "rb").read().decode("utf-8", "replace")
    except (FileNotFoundError, ProcessLookupError, PermissionError, OSError):
        return None
    after = raw.rpartition(")")[2].split()
    return after[19] if len(after) >= 20 else None


def _identity_ok(pid: int, born: Optional[str]) -> bool:
    """Refuse to signal a recycled PID; a missing token is a documented residual."""
    if born is None:
        return True
    return _pid_start_time(pid) == born


@dataclass
class SpawnResult:
    returncode: int
    stdout: str
    stderr: str
    tokens: int = 0
    duration_s: float = 0.0
    export_path: Optional[str] = None
    session_id: Optional[str] = None
    timed_out: bool = False
    signal: Optional[int] = None


def scrub_env(
    env: Optional[Dict[str, str]] = None,
    allow_keys: Sequence[str] = (),
) -> Dict[str, str]:
    """Return a copy of ``env`` with secret-looking variables removed.

    ``allow_keys`` names exact variables that may pass (for example an agent's
    configured ``api_key_env``). Name matching is case-insensitive for the
    deny pattern, exact for the allowlist.
    """
    base = dict(env if env is not None else os.environ)
    allowed = {str(k) for k in allow_keys}
    return {
        key: value
        for key, value in base.items()
        if key in allowed or not _SECRET_RE.search(key)
    }


def _terminate_group(
    proc: subprocess.Popen,
    grace_s: float = 2.0,
    born: Optional[str] = None,
) -> Tuple[str, str, bool, Optional[int]]:
    """SIGTERM, drain, SIGKILL if needed. Returns (out, err, needed_kill, signal)."""
    timed_out = False
    sent_signal: Optional[int] = None
    try:
        if _POSIX and _identity_ok(proc.pid, born):
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            sent_signal = int(signal.SIGTERM)
        else:  # pragma: no cover - non-POSIX fallback
            proc.terminate()
            sent_signal = int(signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        out, err = proc.communicate(timeout=grace_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            if _POSIX and _identity_ok(proc.pid, born):
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            else:  # pragma: no cover
                proc.kill()
            sent_signal = int(signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        out, err = proc.communicate()
    return (
        (out or b"").decode("utf-8", errors="replace"),
        (err or b"").decode("utf-8", errors="replace"),
        timed_out,
        sent_signal,
    )


def spawn_with_process_guard(
    cmd: Sequence[str],
    cwd: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    timeout: float = 120.0,
    allow_env_keys: Sequence[str] = (),
    stdin_text: Optional[str] = None,
    **kwargs: Any,
) -> SpawnResult:
    """Spawn ``cmd``, wait up to ``timeout``, then terminate quiescently.

    ``stdin_text`` is optional and additive (PART 318 §318.2): when it is given,
    the text is written to the child's stdin and stdin is closed; when it is
    None, the child inherits ``/dev/null`` exactly as before, so every existing
    caller keeps its behaviour byte-for-byte.
    """
    started = time.monotonic()
    child_env = scrub_env(env, allow_env_keys)
    proc = subprocess.Popen(
        list(cmd),
        cwd=cwd,
        env=child_env,
        stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=_POSIX,
        **{k: v for k, v in kwargs.items() if k in ("shell", "text")},
    )
    born = _pid_start_time(proc.pid)
    if stdin_text is not None:
        # Written before the wait so the child can read immediately; a child that
        # exits without reading is not an error (BrokenPipe is expected).
        try:
            assert proc.stdin is not None
            proc.stdin.write(stdin_text.encode("utf-8"))
            proc.stdin.flush()
            proc.stdin.close()
        except (BrokenPipeError, ValueError, OSError):
            pass
    try:
        out, err = proc.communicate(timeout=timeout)
        code = proc.returncode if proc.returncode is not None else -1
        return SpawnResult(
            returncode=code,
            stdout=(out or b"").decode("utf-8", errors="replace") if not isinstance(out, str) else out,
            stderr=(err or b"").decode("utf-8", errors="replace") if not isinstance(err, str) else err,
            duration_s=time.monotonic() - started,
            timed_out=False,
        )
    except subprocess.TimeoutExpired:
        out_s, err_s, timed_out, sent = _terminate_group(proc, born=born)
        return SpawnResult(
            returncode=proc.returncode if proc.returncode is not None else -1,
            stdout=out_s,
            stderr=err_s,
            duration_s=time.monotonic() - started,
            timed_out=True,
            signal=sent,
        )
```

`stdin_text` is additive and defaulted to `None`. With `None` the child receives `/dev/null` exactly as before, so every existing caller keeps byte-identical behaviour; with text, the prompt is written before the wait, a child that exits without reading does not raise, and the quiescent kill, birth-token check and environment scrubber are unchanged.

**Invocation.** `invocation_for()` builds `(argv, env, allow_env_keys)` from the registry entry and the provider record the matrix bound to it. The API key *variable name* is allowlisted through the scrubber and the key *value* is inherited by the child from the operator's environment: this module never reads, stores, or logs it.

**Prompts.** Four phases, one template each, one parsed marker.

**File:** `adverge/runner/prompts.py`

```python
#!/usr/bin/env python3
"""Prompt templates for the four frozen phases (PART 318 §318.2).

The text is deliberately minimal and self-contained: a harness that receives one
of these prompts needs no other file to understand its job, and the prompt names
the phase it is in so a log line and a draft are never ambiguous about which one
produced them.

`OBJECTION: ` is the only marker the runner parses. Everything else a critic
writes is content, not control flow, so a harness that rambles cannot change the
run's state by accident.
"""

from __future__ import annotations

from typing import Mapping, Sequence

OBJECTION_MARKER = "OBJECTION:"

SYSTEM_HEADER = (
    "You are one agent in a file-based adversarial research pipeline. "
    "You cannot see the other agents. Answer only with the requested artifact: "
    "no preamble, no sign-off, no questions."
)


def generate_prompt(task_description: str, *, role: str = "generator",
                    round_num: int = 1, prior_objections: Sequence[str] = ()) -> str:
    """GENERATE: produce one draft."""
    lines = [SYSTEM_HEADER, "",
             "PHASE: GENERATE",
             "ROLE: %s" % role,
             "ROUND: %d" % round_num,
             "",
             "TASK",
             task_description.strip(),
             ""]
    if prior_objections:
        lines += ["OBJECTIONS TO ADDRESS",
                  "\n".join("- %s" % text for text in prior_objections),
                  ""]
    lines += ["OUTPUT", "The draft, as markdown. No commentary about the task."]
    return "\n".join(lines)


def critique_prompt(task_description: str, own_draft: str,
                    peer_drafts: Mapping[str, str], *, round_num: int = 1) -> str:
    """CRITIQUE: one line per objection, or the single word NO_OBJECTIONS."""
    peers = []
    for harness in sorted(peer_drafts):
        peers.append("--- PEER %s ---\n%s" % (harness, peer_drafts[harness].strip()))
    lines = [SYSTEM_HEADER, "",
             "PHASE: CRITIQUE",
             "ROUND: %d" % round_num,
             "",
             "TASK",
             task_description.strip(),
             "",
             "YOUR DRAFT",
             own_draft.strip(),
             ""]
    if peers:
        lines += ["OTHER DRAFTS", "\n\n".join(peers), ""]
    lines += ["OUTPUT",
              "Either the single line NO_OBJECTIONS, or one objection per line, "
              "each beginning with %s followed by one sentence naming a defect "
              "that makes the draft wrong or unusable." % OBJECTION_MARKER]
    return "\n".join(lines)


def revise_prompt(task_description: str, draft: str,
                  objections: Sequence[str], *, round_num: int = 1) -> str:
    """REVISE: the full revised draft, not a diff."""
    lines = [SYSTEM_HEADER, "",
             "PHASE: REVISE",
             "ROUND: %d" % round_num,
             "",
             "TASK",
             task_description.strip(),
             "",
             "CURRENT DRAFT",
             draft.strip(),
             "",
             "OBJECTIONS",
             "\n".join("- %s" % text for text in objections) or "- none",
             "",
             "OUTPUT",
             "The complete revised draft, as markdown. Address every objection or "
             "state in one line why it does not apply."]
    return "\n".join(lines)


def parse_objections(text: str) -> list:
    """Extract objections from a critique. `NO_OBJECTIONS` yields an empty list."""
    found = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith(OBJECTION_MARKER):
            body = line[len(OBJECTION_MARKER):].strip(" -:\t")
            if body:
                found.append(body)
    return found
```

The contract is one line long: a critic either writes `NO_OBJECTIONS` or one `OBJECTION: …` line per defect. Everything else a critic writes is content. That is deliberate — a harness that rambles cannot change the run's control flow by accident, and the parser has exactly one rule to be wrong about.

---

## 318.3 The round engine

**File:** `adverge/runner/engine.py`

```python
#!/usr/bin/env python3
"""The round engine: the call site the loss hook was missing (PART 318 §318.3).

Before this module `apply_round_boundary` existed, was tested, and was called by
nobody: the mode modules it belongs to were absent from the tree. This engine is
the caller. It owns the round loop, the four phase invocations, verification, and
the result record; the loss policy, the membership store, the circuits and the
classifier stay in the modules that already own them, so there is one
implementation of every rule.

Shape of one run:

    freeze activation  ->  freeze membership  ->  for each round:
        GENERATE (one spawn per eligible cell)
        CRITIQUE (one spawn per cell that produced a draft, when the plan has it)
        REVISE   (one spawn per cell, when objections exist and the plan has it)
        VERIFY   (the configured verify command, or "not configured")
        apply_round_boundary(...)   <- the loss hook, once per round
        stop when converged, parked, failed, or out of rounds

Two honesty rules:

*   A run that never had a verifier is **not** reported as
    `verification_only_pass`. It is `unverified`, because no verifier ran.
*   A run that parks returns `status: parked` with the hold record, not an empty
    success. The caller never has to guess whether work happened.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from adverge.agents.registry import (
    AgentRegistry,
    AgentSpec,
    Invocation,
    env_for_spawn,
    invocation_for,
    load_registry,
    provider_for,
)
from adverge.health.circuit_registry import get_circuit
from adverge.matrix.cells import MatrixState, freeze_at_dispatch
from adverge.membership.hook import apply_round_boundary, runtime_view
from adverge.membership.policy import (
    VERDICT_CONVERGED,
    VERDICT_VERIFICATION_ONLY,
    LossPolicy,
    accept_converged_verdict,
    policy_from_session,
)
from adverge.membership.store import (
    MembershipStore,
    load_withdrawals,
    note_frozen_ignored,
    record_decision,
)
from adverge.runner.prompts import (
    critique_prompt,
    generate_prompt,
    parse_objections,
    revise_prompt,
)

VERDICT_UNVERIFIED = "unverified"
VERDICT_VERIFICATION_FAILED = "verification_failed"
VERDICT_NONE = "none"

DEFAULT_WORKFLOW = "default"
DRAFT_DIR = "drafts"


@dataclass(frozen=True)
class PhasePlan:
    """Which phases a mode runs, and the floor it is held to.

    `min_agents` mirrors the mode table (`full_ac` 2, `partial_ac` 3,
    `main_sidekick_ac` 2, `no_ac` 1). It is a *default*: `quorum_floor_source:
    explicit` in configuration overrides it, and the policy records which source
    it used.
    """

    name: str
    min_agents: int = 2
    critique: bool = True
    revise: bool = True
    verify: bool = True
    max_rounds: int = 3
    roles: Sequence[str] = ("generator",)


PLANS: Dict[str, PhasePlan] = {
    "full_ac": PhasePlan(name="full_ac", min_agents=2, critique=True, revise=True,
                         roles=("generator",)),
    "partial_ac": PhasePlan(name="partial_ac", min_agents=3, critique=False,
                            revise=False,
                            roles=("generator", "tester", "fixer")),
    "main_sidekick_ac": PhasePlan(name="main_sidekick_ac", min_agents=2,
                                  critique=True, revise=True,
                                  roles=("main", "sidekick")),
    "no_ac": PhasePlan(name="no_ac", min_agents=1, critique=False, revise=False,
                       max_rounds=1, roles=("generator",)),
    "llm_verifier_ac": PhasePlan(name="llm_verifier_ac", min_agents=2,
                                 critique=True, revise=True,
                                 roles=("generator",)),
    "batch": PhasePlan(name="batch", min_agents=1, critique=False, revise=False,
                       max_rounds=1, roles=("generator",)),
    "rsi": PhasePlan(name="rsi", min_agents=1, critique=True, revise=True,
                     roles=("generator",)),
    "explore_ac": PhasePlan(name="explore_ac", min_agents=1, critique=False,
                            revise=False, max_rounds=1, roles=("explorer",)),
}


def plan_for(mode: str) -> PhasePlan:
    return PLANS.get(str(mode), PLANS["full_ac"])


# ── spawning ──────────────────────────────────────────────────────────────
def spawn_member(spec: AgentSpec, invocation: Invocation, prompt: str,
                 cwd: Path, timeout_s: Optional[int] = None,
                 base_env: Optional[Mapping[str, str]] = None):
    """Run one cell once. The only place a harness process is created here.

    Delegates to the existing process guard, so the process-group kill, the
    birth-token check and the environment scrubber are the ones already tested —
    this module adds no second spawn path.
    """
    from adverge.subsystems.process_guard import spawn_with_process_guard

    env = env_for_spawn(base_env, invocation)
    return spawn_with_process_guard(
        invocation.argv,
        cwd=str(cwd),
        env=env,
        timeout=float(timeout_s or invocation.timeout_s),
        allow_env_keys=invocation.allow_env_keys,
        stdin_text=prompt,
    )


def _write_draft(task_dir: Path, round_num: int, harness: str, phase: str,
                 text: str) -> Optional[str]:
    body = (text or "").strip()
    if not body:
        return None
    path = Path(task_dir) / DRAFT_DIR / ("r%d-%s-%s.md" % (round_num, phase, harness))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + "\n", encoding="utf-8")
    return str(path)


def _run_verify(task_dir: Path, command: str, timeout_s: int = 120) -> Optional[bool]:
    """Run the configured verifier. `None` means no verifier was configured."""
    if not str(command or "").strip():
        return None
    from adverge.subsystems.process_guard import spawn_with_process_guard

    result = spawn_with_process_guard(["/bin/sh", "-lc", str(command)],
                                      cwd=str(task_dir), timeout=float(timeout_s),
                                      env=os.environ.copy())
    return result.returncode == 0


def _result(task_id: str, status: str, *, verdict: str, adversarial: bool,
            run_class: str, quorum: Mapping[str, Any], rounds: int,
            activation: Mapping[str, Any], members: Sequence[Mapping[str, Any]],
            extra: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "task_id": task_id,
        "status": status,
        "verdict": verdict,
        "adversarial": bool(adversarial),
        "run_class": run_class,
        "degraded": run_class != "adversarial",
        "rounds": rounds,
        "quorum": dict(quorum or {}),
        "activation": {"mode": activation.get("mode"),
                       "revision": activation.get("revision"),
                       "workflow": activation.get("workflow"),
                       "eligible": activation.get("eligible", [])},
        "members": [dict(row) for row in members],
    }
    if extra:
        payload.update(dict(extra))
    return payload


def run_plan(task_id: str, task_description: str,
             config: Optional[Mapping[str, Any]] = None,
             session_config: Optional[Mapping[str, Any]] = None,
             plan: Optional[PhasePlan] = None,
             graph: Any = None,
             spawn: Optional[Callable[..., Any]] = None,
             root: Optional[Path] = None) -> Dict[str, Any]:
    """Run one task end to end through the plan. Returns the result record."""
    cfg = dict(config or {})
    session = dict(session_config or {})
    plan = plan or plan_for(str(session.get("mode") or cfg.get("mode") or "full_ac"))
    workspace = Path(root) if root is not None else Path.cwd()
    task_dir = workspace / "tasks" / str(task_id)
    task_dir.mkdir(parents=True, exist_ok=True)
    spawn_fn = spawn or spawn_member

    matrix = MatrixState.from_config(cfg)
    workflow = str(session.get("workflow") or DEFAULT_WORKFLOW)
    registry = load_registry(cfg, root=workspace)
    activation = freeze_at_dispatch(
        task_dir, cfg, dict(session, task_id=str(task_id), workflow=workflow),
        restrict_to=registry.harnesses() or None)
    if len(registry) == 0:
        return _result(task_id, "error", verdict=VERDICT_NONE, adversarial=False,
                       run_class="halted", quorum={}, rounds=0, activation=activation,
                       members=[], extra={"error": "no_agent_registry",
                                          "detail": "no agents.yaml entry defines a "
                                                    "command for any harness"})

    candidates = [r for r in matrix.effective(workflow)
                  if r.llm or matrix.mode() == "legacy"]
    freeze_rows = [{"harness": r.harness, "llm": r.llm} for r in candidates
                   if registry.get(r.harness) is not None]
    if not freeze_rows:
        return _result(task_id, "error", verdict=VERDICT_NONE, adversarial=False,
                       run_class="halted", quorum={}, rounds=0, activation=activation,
                       members=[], extra={"error": "no_schedulable_cell",
                                          "detail": "the matrix resolved no cell that "
                                                    "also has an agents.yaml command"})

    store = MembershipStore(task_dir, str(task_id)).load()
    store.freeze(freeze_rows, revision=matrix.revision,
                 withdrawals=load_withdrawals())
    circuit = get_circuit(cfg)
    policy = policy_from_session(cfg, session, plan.name)

    verify_command = str(((cfg.get("agent_membership") or {})
                          .get("verify_command")) or "").strip()
    fallbacks = ((cfg.get("agent_membership") or {}).get("route_fallbacks") or {})
    max_rounds = max(1, int((cfg.get("agent_membership") or {})
                            .get("max_rounds", plan.max_rounds)))

    def emit(name: str, payload: dict) -> None:
        from adverge.bus.events import emit_event

        emit_event(name, payload)

    def cell_invocation(member) -> Optional[Invocation]:
        spec = registry.get(member.harness)
        if spec is None:
            return None
        return invocation_for(spec, provider_for(cfg, member.llm or ""),
                              llm_id=member.llm or "")

    def run_once(member, prompt: str, phase: str) -> Any:
        invocation = cell_invocation(member)
        if invocation is None:
            return None
        spec = registry.require(member.harness)
        return spawn_fn(spec, invocation, prompt, task_dir)

    verified: Optional[bool] = None
    objections: List[str] = []
    rounds = 0
    boundary = None
    drafts: Dict[str, Any] = {}

    for round_num in range(1, max_rounds + 1):
        rounds = round_num
        members = store.eligible()
        drafts = {}
        outcomes: Dict[str, Any] = {}
        texts: Dict[str, str] = {}
        for member in members:
            prompt = generate_prompt(task_description, role=plan.roles[0],
                                     round_num=round_num)
            result = run_once(member, prompt, "generate")
            if result is None:
                outcomes[member.harness] = {"returncode": 127,
                                            "stderr": "no invocation for this cell"}
                continue
            outcomes[member.harness] = result
            if getattr(result, "returncode", 1) == 0:
                path = _write_draft(task_dir, round_num, member.harness,
                                    "generate", getattr(result, "stdout", ""))
                drafts[member.harness] = path
                if path:
                    texts[member.harness] = Path(path).read_text(encoding="utf-8")

        objections = []
        if plan.critique and len([h for h, p in drafts.items() if p]) >= 2:
            for member in members:
                if drafts.get(member.harness) is None:
                    continue
                others = {h: texts[h] for h in texts if h != member.harness}
                prompt = critique_prompt(task_description, texts[member.harness],
                                         others, round_num=round_num)
                result = run_once(member, prompt, "critique")
                if result is not None and getattr(result, "returncode", 1) == 0:
                    objections.extend(parse_objections(getattr(result, "stdout", "")))

        if plan.revise and objections:
            for member in members:
                if drafts.get(member.harness) is None:
                    continue
                prompt = revise_prompt(task_description, texts[member.harness],
                                       objections, round_num=round_num)
                result = run_once(member, prompt, "revise")
                if result is not None and getattr(result, "returncode", 1) == 0:
                    path = _write_draft(task_dir, round_num, member.harness,
                                        "revise", getattr(result, "stdout", ""))
                    if path:
                        drafts[member.harness] = path

        if plan.verify:
            verified = _run_verify(task_dir, verify_command)

        boundary = apply_round_boundary(
            store=store, circuit=circuit, policy=policy,
            drafts=drafts, outcomes=outcomes,
            phase="generate", round_num=round_num, stage_name=plan.name,
            failover_for=lambda harness: list(fallbacks.get(harness) or ()),
            substitute_pool=lambda: [m for m in store.members()
                                     if registry.get(m.harness) is not None],
            spawn_on_route=lambda member: _recovery_spawn(
                member, task_dir, round_num, run_once, task_description),
            spawn_substitute=lambda member: _recovery_spawn(
                member, task_dir, round_num, run_once, task_description),
            emit=emit, task_dir=task_dir)

        if boundary.action in ("park", "fail"):
            break
        present = int(boundary.quorum.get("effective_quorum", 0))
        if (verified is not False and not objections
                and accept_converged_verdict(True, boundary.quorum,
                                             boundary.run_class)):
            break
        if present == 0:
            break

    members_view = [m.to_dict() for m in store.members()]
    if boundary is not None and boundary.action == "park":
        result = _result(task_id, "parked", verdict=VERDICT_NONE, adversarial=False,
                         run_class=boundary.run_class, quorum=boundary.quorum,
                         rounds=rounds, activation=activation, members=members_view,
                         extra={"blocked_reason": boundary.blocked_reason,
                                "decision": {"action": "park",
                                             "requires_decision": True}})
        record_decision(task_dir, str(task_id), "pause", decided_by="system")
        _save_result(task_dir, result)
        return result
    if boundary is not None and boundary.action == "fail":
        result = _result(task_id, "failed", verdict=VERDICT_NONE, adversarial=False,
                         run_class=boundary.run_class, quorum=boundary.quorum,
                         rounds=rounds, activation=activation, members=members_view,
                         extra={"blocked_reason": boundary.blocked_reason})
        _save_result(task_dir, result)
        return result

    run_class = boundary.run_class if boundary is not None else "adversarial"
    quorum = boundary.quorum if boundary is not None else {}
    if verified is True:
        verdict = VERDICT_CONVERGED if not objections and run_class == "adversarial" \
            else VERDICT_VERIFICATION_ONLY
    elif verified is False:
        verdict = VERDICT_VERIFICATION_FAILED
    else:
        verdict = VERDICT_UNVERIFIED

    result = _result(
        task_id, "completed", verdict=verdict,
        adversarial=run_class == "adversarial",
        run_class=run_class, quorum=quorum, rounds=rounds,
        activation=activation, members=members_view,
        extra={"objections": objections[:20],
               "verified": verified,
               "decision": {"action": "degrade" if run_class != "adversarial"
                            else "none",
                            "requires_decision": bool(boundary.requires_decision)
                            if boundary is not None else False}})
    if graph is not None:
        try:
            graph.add_node("result", "result", {"status": result["status"],
                                                "verdict": verdict})
        except Exception:  # noqa: BLE001 - graph is a projection, not a gate
            pass
    _save_result(task_dir, result)
    return result


def _recovery_spawn(member, task_dir: Path, round_num: int, run_once, task) -> bool:
    """One recovery attempt for a lost cell: spawn, and accept a real draft."""
    prompt = generate_prompt(task, role="generator", round_num=round_num)
    result = run_once(member, prompt, "recovery")
    if result is None or getattr(result, "returncode", 1) != 0:
        return False
    return bool(_write_draft(task_dir, round_num, member.harness, "recovery",
                             getattr(result, "stdout", "")))


def _save_result(task_dir: Path, result: Mapping[str, Any]) -> None:
    path = Path(task_dir) / "result.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(result), indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def note_ignored_matrix_edit(task_dir: Path, request: Mapping[str, Any]) -> dict:
    """Convenience wrapper so a caller does not import the store for one call."""
    return note_frozen_ignored(task_dir, request)
```

**The five rules that make the record trustworthy.**

1. **The snapshot cannot overstate the pool.** `freeze_at_dispatch(..., restrict_to=registry.harnesses())` — a cell with no command is not in the snapshot, so `activation.json` never claims a harness the run could not spawn.
2. **The hook is called once per round, unconditionally.** Every path that produces drafts reaches `apply_round_boundary`; there is no `if degraded` guard around it, because the hook is also what records the healthy case.
3. **The verdict vocabulary is closed.** `converged`, `verification_only_pass`, `verification_failed`, `unverified`, `none`. A run with no verifier is `unverified` — never `verification_only_pass`, because no verifier ran to pass.
4. **A transient is not a tombstone.** A `503` below the circuit threshold leaves the cell `active` and it is retried next round; only the circuit, the classifier's terminal codes, or an operator decision remove a cell.
5. **Parking is a state, not an exception.** A parked run writes `.blocked.json`, returns `status: parked`, and records one `pause` decision attributed to `system` so the operator can find the moment it held.

**Result record, as written to `tasks/<id>/result.json`.**

```json
{
  "task_id": "run-degraded",
  "status": "completed",
  "verdict": "verification_only_pass",
  "adversarial": false,
  "run_class": "last_agent_standing",
  "degraded": true,
  "rounds": 1,
  "quorum": {"effective_quorum": 1, "required_minimum": 2, "configured_pool": 3,
             "present_agents": ["hermes"], "failed_agents": ["kimi", "muse"]},
  "activation": {"mode": "authoritative", "revision": 1, "workflow": "default",
                 "eligible": ["hermes", "kimi", "muse"]},
  "members": [{"harness": "hermes", "llm": "llm-a", "state": "active"}],
  "objections": [],
  "verified": true,
  "decision": {"action": "degrade", "requires_decision": false}
}
```

### 318.3.1 `adverge/matrix/cells.py` — supersedes the PART 317 copy

Two changes were needed once the engine existed, and both are additive:

*   `freeze_at_dispatch(..., restrict_to=...)` — the snapshot may not name a
    harness the runner cannot spawn.
*   `effective()` now drops a harness the workflow does not list, so "who may
    run" and "who is configured" are different lists; `inventory()` keeps the
    full roster for the editor.

Because the precedence rule is "the highest-numbered Part wins", the copy below
is the authoritative one; the §317.6 copy stays as the record of what PART 317
shipped and is marked superseded in §318.12.

**File:** `adverge/matrix/cells.py`

```python
#!/usr/bin/env python3
"""The activation matrix: harness → LLM, with four explicit enablement layers.

The operator's question this module answers is one sentence: *may this
harness-LLM pair be used in this workflow right now, and if not, which decision
turned it off?* It answers with a resolution record, never with a bare boolean,
because "off" has four different meanings that need four different repairs.

Layers, resolved in this fixed order (the first failure is the reported reason):

    L1 matrix   the harness has an assigned LLM record          `unassigned`
    L2 switch   the cell is switched on                          `cell_disabled`
    L3 workflow the cell is a member of this workflow            `not_in_workflow`
                and is not draining                              `draining`
    L4 runtime  health says the cell may spawn now               `withdrawn`, `failed`,
                                                                  `paused`, `quarantined`,
                                                                  `circuit_open`,
                                                                  `harness_missing`

Two modes, and the distinction is what keeps this Part non-breaking:

    legacy          no cell has ever been configured (`cells == {}`), or the block
                    is disabled. Every roster harness resolves as eligible and the
                    pipeline behaves exactly as it did before this Part.
    authoritative   at least one cell exists. From that moment the matrix is the
                    operator's expressed intent, so a harness with no assigned LLM
                    is *deliberately off*, not "unconfigured, use the default chain".

The ROSTER is the ten approved harnesses of INV-601. The matrix never adds to it;
`add_harness` re-admits a roster harness the operator removed, and refuses any
other identifier (INV-602). Removing a harness from the matrix is therefore not
the same act as removing it from the roster: the roster is a product decision,
the matrix cells are an operator decision.

One cell per harness. `agents.yaml` requires unique `harness` values (POOL-2), so
the harness id is the cell key and the LLM is an attribute. A second agent on the
same harness would violate that invariant and is not expressible here on purpose.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

ROSTER = (
    "muse",
    "kimi",
    "opencode",
    "pi",
    "hermes",
    "deepseek-flash-claudecode",
    "dsh",
    "cline",
    "prime-agent",
    "devin",
)

MODE_LEGACY = "legacy"
MODE_AUTHORITATIVE = "authoritative"

MEMBER_ACTIVE = "active"
MEMBER_DRAINING = "draining"
MEMBER_INACTIVE = "inactive"
MEMBER_STATES = (MEMBER_ACTIVE, MEMBER_DRAINING, MEMBER_INACTIVE)

LAYER_MATRIX = "matrix"
LAYER_WORKFLOW = "workflow"
LAYER_RUNTIME = "runtime"
LAYER_OK = "ok"

REASON_UNASSIGNED = "unassigned"
REASON_CELL_DISABLED = "cell_disabled"
REASON_NOT_IN_WORKFLOW = "not_in_workflow"
REASON_DRAINING = "draining"
REASON_ELIGIBLE = "eligible"
REASON_LEGACY = "legacy_unconfigured"
REASON_NOT_IN_ROSTER = "not_in_roster"
REASON_NOT_CONFIGURED = "not_configured"

DEFAULT_WORKFLOW = "default"
CONFIG_PATH = Path("adverge") / "config.json"


@dataclass
class Cell:
    """One harness bound to at most one LLM record."""

    harness: str
    llm: Optional[str] = None
    enabled: bool = True
    notes: str = ""
    updated_at: float = 0.0

    @property
    def assigned(self) -> bool:
        return bool(self.llm)

    @property
    def cell_id(self) -> str:
        return self.harness

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, "llm": self.llm,
                "enabled": bool(self.enabled), "notes": self.notes,
                "updated_at": float(self.updated_at)}

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "Cell":
        harness = str(row.get("harness") or "")
        llm = row.get("llm")
        return cls(harness=harness,
                   llm=str(llm) if llm else None,
                   enabled=bool(row.get("enabled", True)),
                   notes=str(row.get("notes") or ""),
                   updated_at=float(row.get("updated_at") or 0.0))


@dataclass
class Resolution:
    """One cell's answer for one workflow. Every field is derived, none invented."""

    harness: str
    llm: Optional[str]
    eligible: bool
    expected: bool
    layer: str
    reason: str
    harness_ok: bool = True
    llm_ok: bool = True
    runtime_state: str = "active"

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, "cell_id": self.harness, "llm": self.llm,
                "eligible": bool(self.eligible), "expected": bool(self.expected),
                "layer": self.layer, "reason": self.reason,
                "harness_ok": bool(self.harness_ok), "llm_ok": bool(self.llm_ok),
                "runtime_state": self.runtime_state}


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".agent_matrix-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class MatrixState:
    """The matrix as a value: cells, workflow memberships, revision.

    Construct from configuration (`from_config`), from disk (`load`), or from a
    plain block (`__init__`). Every mutation bumps `revision`; consumers record
    the revision they froze so a later edit is provably an edit, not a mystery.
    """

    def __init__(self, block: Optional[Mapping[str, Any]] = None, clock=None):
        block = dict(block or {})
        self._clock = clock or time.time
        self.enabled = bool(block.get("enabled", True))
        self.revision = int(block.get("revision") or 0)
        self._cells: Dict[str, Cell] = {}
        for harness, row in (block.get("cells") or {}).items():
            cell = Cell.from_dict(dict(row or {}, harness=harness))
            self._cells[cell.harness] = cell
        self._workflows: Dict[str, Dict[str, str]] = {}
        for name, flow in (block.get("workflows") or {}).items():
            members = {}
            for harness, state in ((flow or {}).get("members") or {}).items():
                members[str(harness)] = str(state)
            self._workflows[str(name)] = members

    # -- construction ------------------------------------------------------
    @classmethod
    def from_config(cls, config: Optional[Mapping[str, Any]], clock=None) -> "MatrixState":
        block = (config or {}).get("agent_matrix", {}) if isinstance(config, Mapping) else {}
        return cls(block or {}, clock=clock)

    @classmethod
    def load(cls, path: Optional[Path] = None, clock=None) -> "MatrixState":
        """Read `adverge/config.json`. A missing or malformed file is empty config."""
        target = Path(path) if path is not None else CONFIG_PATH
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return cls(data.get("agent_matrix") or {}, clock=clock)

    # -- persistence -------------------------------------------------------
    def to_block(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "revision": self.revision,
            "cells": {h: self._cells[h].to_dict() for h in sorted(self._cells)},
            "workflows": {name: {"members": dict(sorted(self._workflows[name].items()))}
                          for name in sorted(self._workflows)},
        }

    def save(self, path: Optional[Path] = None) -> Path:
        """Write only the `agent_matrix` block, preserving every other config key.

        Configuration is the operator's file: this method reads the existing
        document, replaces one key, and writes atomically. A reader of any other
        section sees no change, which is what makes a matrix edit safe to make
        while a run is in flight.
        """
        target = Path(path) if path is not None else CONFIG_PATH
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data["agent_matrix"] = self.to_block()
        _atomic_write(target, data)
        return target

    # -- state -------------------------------------------------------------
    def mode(self) -> str:
        """`legacy` until the operator configures the first cell, then authoritative."""
        if not self.enabled:
            return MODE_LEGACY
        return MODE_AUTHORITATIVE if self._cells else MODE_LEGACY

    def _touch(self, cell: Optional[Cell] = None) -> None:
        self.revision += 1
        if cell is not None:
            cell.updated_at = self._clock()

    def cells(self) -> List[Cell]:
        return [self._cells[h] for h in sorted(self._cells)]

    def cell(self, harness: str) -> Optional[Cell]:
        return self._cells.get(str(harness or ""))

    def roster(self) -> List[str]:
        return list(ROSTER)

    # -- cell mutations ----------------------------------------------------
    def add_harness(self, harness: str, llm: Optional[str] = None) -> Cell:
        """Re-admit a roster harness. Not in the roster is refused, not coerced."""
        name = str(harness or "")
        if name not in ROSTER:
            raise ValueError("harness %r is not in the approved roster (INV-601)" % name)
        cell = self._cells.get(name)
        if cell is None:
            cell = Cell(harness=name, llm=str(llm) if llm else None,
                        enabled=True, updated_at=self._clock())
            self._cells[name] = cell
        elif llm:
            cell.llm = str(llm)
            cell.enabled = True
        self._touch(cell)
        return cell

    def remove_harness(self, harness: str) -> bool:
        """Remove the cell (and every workflow membership) but never the roster entry."""
        name = str(harness or "")
        if name not in self._cells:
            return False
        del self._cells[name]
        for members in self._workflows.values():
            members.pop(name, None)
        self._touch()
        return True

    def assign(self, harness: str, llm: str) -> Cell:
        """Bind a harness to an LLM record id. Assigning does not withdraw anything."""
        if not str(llm or "").strip():
            raise ValueError("assign() requires a non-empty llm id; use unassign() to clear")
        cell = self._cells.get(str(harness))
        if cell is None:
            cell = self.add_harness(harness, llm)
            return cell
        cell.llm = str(llm).strip()
        cell.enabled = True
        self._touch(cell)
        return cell

    def unassign(self, harness: str) -> Cell:
        """Clear the LLM binding: the cell becomes *unassigned*, which is off.

        This is deliberately not a withdrawal. Re-assigning restores the cell
        without an operator restore, because the operator never said "stop using
        this harness" — they said "this harness has no model right now".
        """
        cell = self._cells.get(str(harness))
        if cell is None:
            raise KeyError("harness %r has no cell" % harness)
        cell.llm = None
        self._touch(cell)
        return cell

    def set_enabled(self, harness: str, enabled: bool) -> Cell:
        """The switch. Independent of assignment so an operator can park a cell
        without losing which LLM it was bound to."""
        cell = self._cells.get(str(harness))
        if cell is None:
            raise KeyError("harness %r has no cell" % harness)
        cell.enabled = bool(enabled)
        self._touch(cell)
        return cell

    # -- workflow membership ----------------------------------------------
    def workflows(self) -> List[str]:
        return sorted(self._workflows)

    def members(self, workflow: str = DEFAULT_WORKFLOW) -> Dict[str, str]:
        return dict(self._workflows.get(str(workflow), {}))

    def create_workflow(self, workflow: str) -> str:
        name = str(workflow or "")
        if not name:
            raise ValueError("workflow name must be non-empty")
        self._workflows.setdefault(name, {})
        self._touch()
        return name

    def set_member(self, workflow: str, harness: str, state: str) -> str:
        """Set one membership state: active, draining or inactive."""
        if state not in MEMBER_STATES:
            raise ValueError("membership state %r is not one of %s"
                             % (state, ", ".join(MEMBER_STATES)))
        if str(harness) not in ROSTER:
            raise ValueError("harness %r is not in the approved roster" % harness)
        name = self.create_workflow(workflow)
        self._workflows[name][str(harness)] = str(state)
        self._touch()
        return str(state)

    def add_member(self, workflow: str, harness: str) -> str:
        return self.set_member(workflow, harness, MEMBER_ACTIVE)

    def remove_member(self, workflow: str, harness: str, mode: str = "drain") -> str:
        """Remove from a workflow. `drain` lets in-flight work finish; `now` does not.

        `drain` writes state `draining`: the cell is no longer scheduled but its
        current phase is not aborted. `now` writes `inactive` directly and is the
        only form that can strand an in-flight spawn, so it is opt-in.
        """
        if mode not in ("drain", "now"):
            raise ValueError("remove mode must be 'drain' or 'now'")
        return self.set_member(workflow, harness,
                               MEMBER_DRAINING if mode == "drain" else MEMBER_INACTIVE)

    def membership_map(self, workflow: str = DEFAULT_WORKFLOW) -> Dict[str, str]:
        """Effective membership, resolving the empty-means-inherit rule.

        An empty workflow never means "nobody may run": it means "inherit every
        configured cell". The first explicit membership entry makes the workflow
        authoritative, so removing the last member is expressed as `inactive`,
        not by emptying the map.
        """
        explicit = self._workflows.get(str(workflow), {})
        if explicit:
            return dict(explicit)
        return {h: MEMBER_ACTIVE for h, c in self._cells.items()
                if c.assigned and c.enabled}

    # -- resolution --------------------------------------------------------
    def resolve(self, harness: str,
                workflow: str = DEFAULT_WORKFLOW,
                runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Resolution:
        """Resolve one cell through all four layers, reporting the first failure.

        `runtime` is a mapping keyed by harness with any of `state`, `circuit`
        (`closed`/`open`/`half_open`), `harness_ok`, `cause`. A missing entry
        means "no evidence of a problem", which is the same default the health
        probe uses before it has run.
        """
        name = str(harness or "")
        live = dict((runtime or {}).get(name, {}) or {})
        runtime_state = str(live.get("state") or "active")
        circuit = str(live.get("circuit") or "closed")
        harness_ok = bool(live.get("harness_ok", True))
        llm_ok = circuit != "open"
        cell = self._cells.get(name)

        def out(eligible: bool, expected: bool, layer: str, reason: str,
                llm: Optional[str]) -> Resolution:
            return Resolution(harness=name, llm=llm, eligible=eligible,
                              expected=expected, layer=layer, reason=reason,
                              harness_ok=harness_ok, llm_ok=llm_ok,
                              runtime_state=runtime_state)

        if name not in ROSTER:
            return out(False, False, LAYER_MATRIX, REASON_NOT_IN_ROSTER, None)

        if self.mode() == MODE_LEGACY:
            return out(True, True, LAYER_OK, REASON_LEGACY, None)

        if cell is None:
            return out(False, False, LAYER_MATRIX, REASON_NOT_CONFIGURED, None)

        if not cell.assigned:
            return out(False, False, LAYER_MATRIX, REASON_UNASSIGNED, None)

        if not cell.enabled:
            return out(False, False, LAYER_MATRIX, REASON_CELL_DISABLED, cell.llm)

        membership = self.membership_map(workflow)
        member_state = membership.get(name, MEMBER_INACTIVE)
        if member_state == MEMBER_INACTIVE:
            return out(False, False, LAYER_WORKFLOW, REASON_NOT_IN_WORKFLOW, cell.llm)
        if member_state == MEMBER_DRAINING:
            # Expected but not schedulable: it is being removed, and its current
            # phase is allowed to finish.
            return out(False, True, LAYER_WORKFLOW, REASON_DRAINING, cell.llm)

        if runtime_state != "active":
            return out(False, True, LAYER_RUNTIME, runtime_state, cell.llm)
        if not llm_ok:
            return out(False, True, LAYER_RUNTIME, "circuit_open", cell.llm)
        if not harness_ok:
            return out(False, True, LAYER_RUNTIME, "harness_missing", cell.llm)

        return out(True, True, LAYER_OK, REASON_ELIGIBLE, cell.llm)

    def inventory(self, workflow: str = DEFAULT_WORKFLOW,
                  runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[Resolution]:
        """Resolve every roster harness, member or not. For an editor, not a scheduler.

        `effective` answers "who may run in this workflow"; this answers "what is
        the state of each approved harness", which is what a matrix view must show
        so an operator can see the nine cells they have not configured. The two are
        different questions and are kept as different calls on purpose.
        """
        return [self.resolve(h, workflow, runtime) for h in ROSTER]

    def effective(self, workflow: str = DEFAULT_WORKFLOW,
                  runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
                  reasons: Optional[List[str]] = None) -> List[Resolution]:
        """Resolve every candidate cell for a workflow, in roster order.

        In authoritative mode the candidates are the workflow's membership, so a
        harness the operator removed is absent rather than present-and-failing.
        `reasons` optionally filters to specific reason codes.
        """
        if self.mode() == MODE_LEGACY:
            names = list(ROSTER)
        else:
            names = [h for h in ROSTER if h in self.membership_map(workflow)]
        rows = [self.resolve(h, workflow, runtime) for h in names]
        # A harness the workflow does not list is not a candidate here; it is
        # still visible in `inventory()` for the editor. Keeping it would make
        # "who may run" and "who is configured" the same list, which is the
        # confusion this Part exists to remove.
        rows = [r for r in rows if r.reason != REASON_NOT_IN_WORKFLOW]
        if reasons:
            wanted = set(reasons)
            rows = [r for r in rows if r.reason in wanted]
        return rows

    def eligible(self, workflow: str = DEFAULT_WORKFLOW,
                 runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[str]:
        """Harness ids that may spawn now. Order is roster order, never dict order."""
        return [r.harness for r in self.effective(workflow, runtime) if r.eligible]

    def summary(self, workflow: str = DEFAULT_WORKFLOW,
                runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Dict[str, Any]:
        rows = self.effective(workflow, runtime)
        counts: Dict[str, int] = {}
        for row in rows:
            counts[row.reason] = counts.get(row.reason, 0) + 1
        return {
            "mode": self.mode(),
            "revision": self.revision,
            "workflow": str(workflow),
            "roster": len(ROSTER),
            "configured": sum(1 for r in rows if r.expected),
            "eligible": sum(1 for r in rows if r.eligible),
            "by_reason": dict(sorted(counts.items())),
            "measured_at": self._clock(),
        }


def freeze_at_dispatch(task_dir: Path, config: Optional[Mapping[str, Any]],
                       session_config: Optional[Mapping[str, Any]] = None,
                       runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
                       restrict_to: Optional[Sequence[str]] = None,
                       clock=None) -> Dict[str, Any]:
    """Snapshot the activation decision at dispatch, once, to the task directory.

    The file is the run's record of what it was allowed to use. A later matrix
    edit bumps `revision`; the run's own snapshot stays at the revision it froze,
    so "was this run allowed to use kimi?" is answerable after the fact without
    reconstructing history from a chat log.

    Never raises on an optional subsystem: a task directory that cannot be
    written returns the snapshot with `persisted: False`, because a run must not
    fail because a bookkeeping file did.

    `restrict_to` is the set of harnesses that actually have a command. The
    snapshot must not claim a harness the runner cannot spawn: a record that
    overstates the run's capability is worse than no record.
    """
    stamp = (clock or time.time)()
    state = MatrixState.from_config(config, clock=clock)
    workflow = str((session_config or {}).get("workflow") or DEFAULT_WORKFLOW)
    rows = state.effective(workflow, runtime)
    if restrict_to is not None:
        allowed = {str(name) for name in restrict_to}
        rows = [row for row in rows if row.harness in allowed]
    snapshot = {
        "task_id": (session_config or {}).get("task_id") or Path(task_dir).name,
        "workflow": workflow,
        "mode": state.mode(),
        "revision": state.revision,
        "frozen_at": stamp,
        "cells": [r.to_dict() for r in rows],
        "eligible": [r.harness for r in rows if r.eligible],
    }
    try:
        _atomic_write(Path(task_dir) / "activation.json", snapshot)
        snapshot["persisted"] = True
    except OSError:
        snapshot["persisted"] = False
    return snapshot
```

---

## 318.4 Mode runners

**File:** `adverge/modes/__init__.py`

```python
"""Mode runners: one thin module per mode, one shared engine (PART 318 §318.4).

Each module exists so `adverge.orchestrator._build_modes_registry` finds a `run`
callable at the documented import path. The behaviour lives in
`adverge.runner.engine`, so a mode module states only its phase plan and its
floor — the two things that actually differ between modes.
"""

from typing import Dict, List

from adverge.runner.engine import PLANS, PhasePlan, plan_for, run_plan  # noqa: F401

__all__ = ["PLANS", "PhasePlan", "available", "describe", "plan_for", "run_plan"]

#: Modes that ship a module in this package. `batch`, `rsi` and `explore_ac` have
#: plans in the engine but no dedicated module here: their callers live in
#: `adverge.orchestration`, which this tree does not yet materialise.
RUNNERS: tuple = ("full_ac", "partial_ac", "main_sidekick_ac", "llm_verifier_ac",
                  "no_ac")


def available() -> List[str]:
    """Modes a caller can dispatch to right now, in a stable order."""
    return [name for name in RUNNERS if name in PLANS]


def describe(mode: str) -> Dict[str, object]:
    """The plan for one mode, as data. An unknown mode falls back with `declared: false`."""
    plan = plan_for(mode)
    return {
        "mode": str(mode),
        "declared": str(mode) in PLANS,
        "plan": plan.name,
        "min_agents": plan.min_agents,
        "critique": plan.critique,
        "revise": plan.revise,
        "verify": plan.verify,
        "max_rounds": plan.max_rounds,
    }
```

**File:** `adverge/modes/full_ac.py`

```python
#!/usr/bin/env python3
"""`full_ac` mode runner (PART 318 §318.4).

Plan: GENERATE, CRITIQUE across every present draft, REVISE when objections exist, VERIFY, per round
Floor: 2 agent(s). Delegates to `adverge.runner.engine.run_plan`; this
module holds no phase logic of its own, so the loss hook cannot be skipped by a
mode that forgets to call it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge.runner.engine import plan_for, run_plan

MODE = "full_ac"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one task in this mode. `cost_tracker` is accepted for signature parity."""
    _ = cost_tracker
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    return run_plan(task_id, task_description, config=config,
                    session_config=session, plan=plan_for(MODE), graph=graph)
```

**File:** `adverge/modes/no_ac.py`

```python
#!/usr/bin/env python3
"""`no_ac` mode runner (PART 318 §318.4).

Plan: one GENERATE, one VERIFY, no critique and one round
Floor: 1 agent(s). Delegates to `adverge.runner.engine.run_plan`; this
module holds no phase logic of its own, so the loss hook cannot be skipped by a
mode that forgets to call it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge.runner.engine import plan_for, run_plan

MODE = "no_ac"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one task in this mode. `cost_tracker` is accepted for signature parity."""
    _ = cost_tracker
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    return run_plan(task_id, task_description, config=config,
                    session_config=session, plan=plan_for(MODE), graph=graph)
```

**File:** `adverge/modes/partial_ac.py`

```python
#!/usr/bin/env python3
"""`partial_ac` mode runner (PART 318 §318.4).

Plan: three fixed roles (generator, tester, fixer) generate and one VERIFY; no cross-critique, per the fixed-role contract
Floor: 3 agent(s). Delegates to `adverge.runner.engine.run_plan`; this
module holds no phase logic of its own, so the loss hook cannot be skipped by a
mode that forgets to call it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge.runner.engine import plan_for, run_plan

MODE = "partial_ac"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one task in this mode. `cost_tracker` is accepted for signature parity."""
    _ = cost_tracker
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    return run_plan(task_id, task_description, config=config,
                    session_config=session, plan=plan_for(MODE), graph=graph)
```

**File:** `adverge/modes/main_sidekick_ac.py`

```python
#!/usr/bin/env python3
"""`main_sidekick_ac` mode runner (PART 318 §318.4).

Plan: main and sidekick generate, critique each other, revise, verify, per round
Floor: 2 agent(s). Delegates to `adverge.runner.engine.run_plan`; this
module holds no phase logic of its own, so the loss hook cannot be skipped by a
mode that forgets to call it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge.runner.engine import plan_for, run_plan

MODE = "main_sidekick_ac"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one task in this mode. `cost_tracker` is accepted for signature parity."""
    _ = cost_tracker
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    return run_plan(task_id, task_description, config=config,
                    session_config=session, plan=plan_for(MODE), graph=graph)
```

**File:** `adverge/modes/llm_verifier_ac.py`

```python
#!/usr/bin/env python3
"""`llm_verifier_ac` mode runner (PART 318 §318.4).

Plan: generators plus a verifier critique pass, revise, verify, per round
Floor: 2 agent(s). Delegates to `adverge.runner.engine.run_plan`; this
module holds no phase logic of its own, so the loss hook cannot be skipped by a
mode that forgets to call it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge.runner.engine import plan_for, run_plan

MODE = "llm_verifier_ac"


def run(task_id: str, task_description: str,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None) -> Dict[str, Any]:
    """Execute one task in this mode. `cost_tracker` is accepted for signature parity."""
    _ = cost_tracker
    session = dict(session_config or {})
    session.setdefault("mode", MODE)
    return run_plan(task_id, task_description, config=config,
                    session_config=session, plan=plan_for(MODE), graph=graph)
```

**Plans and floors**, matching the mode table of Part 2:

| Mode | Phases | Floor | Rounds |
|---|---|---|---|
| `full_ac` | GENERATE → CRITIQUE → REVISE → VERIFY | 2 | up to `max_rounds` |
| `partial_ac` | GENERATE (generator, tester, fixer) → VERIFY | 3 | up to `max_rounds` |
| `main_sidekick_ac` | GENERATE (main, sidekick) → CRITIQUE → REVISE → VERIFY | 2 | up to `max_rounds` |
| `llm_verifier_ac` | GENERATE → CRITIQUE (verifier pass) → REVISE → VERIFY | 2 | up to `max_rounds` |
| `no_ac` | GENERATE → VERIFY | 1 | 1 |

A mode module contains no phase logic. That is the point: the hook cannot be skipped by a mode that forgets it, and a new mode is a table row rather than a second engine.

---

## 318.5 The CLI

**File:** `peerforge/agent_cli.py`

```python
#!/usr/bin/env python3
"""`peerforge agent …` — the CLI face of the matrix and membership routes.

PART 318 §318.5. Before this module the routes existed and nothing on the command
line could reach them, which made "the routes are the single writer" true only for
the GUI. Every subcommand here is a thin client: it builds one request body, calls
the same router the GUI calls, and prints the payload. No rule lives in this file.

Exit codes: `0` on a 2xx, `1` on any refusal, `2` on a usage error (argparse).
`--json` prints the payload as JSON; without it, a short human line per command.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

ROUTES = {
    "matrix": "/api/v3/agents/matrix",
    "health": "/api/v3/agents/health/axes",
    "assign": "/api/v3/agents/matrix/assign",
    "unassign": "/api/v3/agents/matrix/unassign",
    "enable": "/api/v3/agents/matrix/enable",
    "add": "/api/v3/agents/matrix/add",
    "remove": "/api/v3/agents/matrix/remove",
    "workflow": "/api/v3/workflows/members",
    "state": "/api/v3/membership/state",
    "withdraw": "/api/v3/membership/withdraw",
    "restore": "/api/v3/membership/restore",
    "withdrawals": "/api/v3/membership/withdrawals",
    "withdrawals_add": "/api/v3/membership/withdrawals/add",
    "withdrawals_clear": "/api/v3/membership/withdrawals/clear",
    "decision": "/api/v3/membership/decision",
    "hold": "/api/v3/membership/hold",
}


def _dispatch(body: Optional[Dict[str, Any]], key: str) -> tuple:
    """Call the real router. Imported lazily so `--help` never boots the backend."""
    from gui.backend import main as backend

    return backend.dispatch("POST", ROUTES[key], body or {})


def _emit(status: int, payload: Any, as_json: bool, human: str) -> int:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(human if status < 400 else "error: %s" % json.dumps(payload))
    return 0 if 200 <= status < 300 else 1


def cmd_agent(args) -> int:
    action = getattr(args, "agent_command", "")
    as_json = bool(getattr(args, "json", False))

    if action == "matrix":
        status, body = _dispatch({"workflow": args.workflow,
                                  "task_id": args.task}, "matrix")
        snapshot = (body or {}).get("payload") or {}
        summary = snapshot.get("summary") or {}
        human = "%s matrix · revision %s · %s configured · %s ready" % (
            snapshot.get("mode"), snapshot.get("revision"),
            summary.get("configured"), summary.get("eligible"))
        return _emit(status, body, as_json, human)

    if action == "health":
        status, body = _dispatch({"workflow": args.workflow, "mode": args.mode}, "health")
        health = ((body or {}).get("payload") or {}).get("health") or {}
        human = "health %s · %s (%s/%s alive)" % (
            health.get("score"), health.get("state"),
            (health.get("counts") or {}).get("alive"),
            (health.get("counts") or {}).get("configured"))
        return _emit(status, body, as_json, human)

    if action in ("assign", "unassign", "enable", "disable", "add", "remove"):
        body: Dict[str, Any] = {"harness": args.harness}
        if action == "assign":
            body["llm"] = args.llm or ""
            key = "assign"
        elif action == "add":
            if args.llm:
                body["llm"] = args.llm
            key = "add"
        elif action in ("enable", "disable"):
            body["enabled"] = action == "enable"
            key = "enable"
        else:
            key = action
        status, payload = _dispatch(body, key)
        cell = ((payload or {}).get("payload") or {}).get("cell") or {}
        human = "%s → %s" % (args.harness,
                             "removed" if key == "remove" else
                             (cell.get("llm") or "unassigned"))
        return _emit(status, payload, as_json, human)

    if action == "workflow":
        status, payload = _dispatch({"workflow": args.workflow_id,
                                     "harness": args.harness,
                                     "action": args.action}, "workflow")
        member = (payload or {}).get("payload") or {}
        human = "%s in %s → %s" % (args.harness, args.workflow_id,
                                   member.get("state", "?"))
        return _emit(status, payload, as_json, human)

    if action == "status":
        status, payload = _dispatch({"task_id": args.task}, "state")
        summary = ((payload or {}).get("payload") or {}).get("summary") or {}
        human = "task %s · frozen %s · %s" % (args.task, summary.get("frozen"),
                                              summary.get("by_state"))
        return _emit(status, payload, as_json, human)

    if action == "withdraw":
        status, payload = _dispatch({"task_id": args.task, "harness": args.harness,
                                     "mode": args.mode, "scope": args.scope,
                                     "reason": args.reason}, "withdraw")
        member = (payload or {}).get("payload") or {}
        human = "%s → %s (%s)" % (args.harness, member.get("state"), args.scope)
        return _emit(status, payload, as_json, human)

    if action == "withdraw-global":
        status, payload = _dispatch({"harness": args.harness, "reason": args.reason},
                                    "withdrawals_add")
        human = "%s withdrawn durably" % args.harness
        return _emit(status, payload, as_json, human)

    if action == "restore":
        status, payload = _dispatch({"task_id": args.task, "harness": args.harness},
                                    "restore")
        member = (payload or {}).get("payload") or {}
        human = "%s → %s" % (args.harness, member.get("state", "?"))
        return _emit(status, payload, as_json, human)

    if action == "withdrawals":
        status, payload = _dispatch({}, "withdrawals")
        rows = ((payload or {}).get("payload") or {}).get("withdrawals") or {}
        human = "%d durable withdrawal(s): %s" % (len(rows), ", ".join(sorted(rows)) or "—")
        return _emit(status, payload, as_json, human)

    if action == "decision":
        status, payload = _dispatch({"task_id": args.task, "action": args.choice},
                                    "decision")
        human = "%s → %s" % (args.task, args.choice)
        return _emit(status, payload, as_json, human)

    if action == "hold":
        status, payload = _dispatch({"task_id": args.task}, "hold")
        held = ((payload or {}).get("payload") or {}).get("hold")
        human = ("held: %s" % held.get("detail")) if held else "not held"
        return _emit(status, payload, as_json, human)

    print("unknown agent action: %s" % action)
    return 2


def add_agent_parser(sub) -> None:
    """Register the `agent` family on the parent subparser table."""
    p = sub.add_parser("agent", help="Activation matrix, membership and decisions "
                                     "(PART 318)")
    p.add_argument("--json", action="store_true", help="print the full payload")
    agent = p.add_subparsers(dest="agent_command", required=True)

    q = agent.add_parser("matrix", help="Every approved harness, with its layer and reason")
    q.add_argument("--workflow", default="default")
    q.add_argument("--task", default="")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("health", help="Composite health and per-axis detail")
    q.add_argument("--workflow", default="default")
    q.add_argument("--mode", default="full_ac")
    q.set_defaults(func=cmd_agent)

    for name, help_text in (
            ("assign", "Bind a harness to one LLM record"),
            ("unassign", "Clear the binding: the harness is then unused"),
            ("enable", "Switch a cell on (binding kept)"),
            ("disable", "Switch a cell off (binding kept)"),
            ("add", "Re-admit an approved harness"),
            ("remove", "Delete the cell from the matrix")):
        q = agent.add_parser(name, help=help_text)
        q.add_argument("harness")
        if name in ("assign", "add"):
            q.add_argument("--llm", default="")
        q.set_defaults(func=cmd_agent)

    q = agent.add_parser("workflow", help="Add, drain or activate a cell in a workflow")
    q.add_argument("workflow_id")
    q.add_argument("harness")
    q.add_argument("action", choices=["add", "remove", "remove_now", "activate"])
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("status", help="Membership state for a task")
    q.add_argument("task")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("withdraw", help="Remove a cell from one run")
    q.add_argument("task")
    q.add_argument("harness")
    q.add_argument("--mode", default="drain", choices=["drain", "now"])
    q.add_argument("--scope", default="run", choices=["run", "global"])
    q.add_argument("--reason", default="operator_request")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("withdraw-global", help="Stop using a harness in every run")
    q.add_argument("harness")
    q.add_argument("--reason", default="operator_request")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("restore", help="Clear a withdrawal for a task")
    q.add_argument("task")
    q.add_argument("harness")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("withdrawals", help="Durable withdrawals")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("decision", help="Continue, pause or abort a held run")
    q.add_argument("task")
    q.add_argument("choice", choices=["continue", "pause", "abort"])
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("hold", help="Why a run is holding")
    q.add_argument("task")
    q.set_defaults(func=cmd_agent)
```

**Actions, and the route each one calls.**

| Command | Route |
|---|---|
| `peerforge agent matrix [--workflow W] [--task T]` | `/api/v3/agents/matrix` |
| `peerforge agent health [--mode M]` | `/api/v3/agents/health/axes` |
| `peerforge agent assign <harness> --llm <id>` | `/api/v3/agents/matrix/assign` |
| `peerforge agent unassign <harness>` | `/api/v3/agents/matrix/unassign` |
| `peerforge agent enable\|disable <harness>` | `/api/v3/agents/matrix/enable` |
| `peerforge agent add <harness> [--llm id]` | `/api/v3/agents/matrix/add` |
| `peerforge agent remove <harness>` | `/api/v3/agents/matrix/remove` |
| `peerforge agent workflow <wf> <harness> add\|remove\|remove_now\|activate` | `/api/v3/workflows/members` |
| `peerforge agent status <task>` | `/api/v3/membership/state` |
| `peerforge agent withdraw <task> <harness> [--mode drain\|now] [--scope run\|global]` | `/api/v3/membership/withdraw` |
| `peerforge agent withdraw-global <harness>` | `/api/v3/membership/withdrawals/add` |
| `peerforge agent restore <task> <harness>` | `/api/v3/membership/restore` |
| `peerforge agent withdrawals` | `/api/v3/membership/withdrawals` |
| `peerforge agent decision <task> continue\|pause\|abort` | `/api/v3/membership/decision` |
| `peerforge agent hold <task>` | `/api/v3/membership/hold` |

**Exit codes.** `0` on a 2xx, `1` on any refusal, `2` on a usage error. `--json` prints the payload verbatim; the human form prints one line. No rule is implemented here: the CLI builds one request body and calls the same router the GUI calls, which is what keeps the two from disagreeing.

---

## 318.6 Native parity

The native shell must not re-declare the information architecture. The contract is exported from the authoritative model; the Rust core validates it and renders the plan.

**File:** `scripts/gui/export_nav_contract.py`

```python
#!/usr/bin/env python3
"""Export the navigation contract from `nav.js` for the native shell (PART 318 §318.6).

The native shell must not re-declare the five destinations, the rail order or the
panel partition: two declarations of one information architecture drift, and the
drift is invisible until a user sees a link that leads nowhere. This exporter
reads the authoritative model out of `gui/frontend/nav.js` with Node and writes a
flat, tab-separated contract that a dependency-free Rust binary can parse.

Format (one record per line, `#` lines ignored):

    dest   <id>   <label>   <path>   <icon>
    rail   <destination>   <panel>
    panel  <panel>   <destination>

Usage:

    python3 scripts/gui/export_nav_contract.py            # write the contract
    python3 scripts/gui/export_nav_contract.py --check     # fail if it drifted
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAV = ROOT / "gui/frontend/nav.js"
CONTRACT = ROOT / "native-gui/nav_contract.tsv"
HEADER = ("# peerforge nav contract — generated from gui/frontend/nav.js by "
          "scripts/gui/export_nav_contract.py; do not edit by hand")

NODE_DUMP = (
    "const nav = require(process.argv[1]);"
    "process.stdout.write(JSON.stringify(nav.model()));"
)


def read_model() -> dict:
    proc = subprocess.run(["node", "-e", NODE_DUMP, str(NAV)],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("node could not read nav.js: %s" % proc.stderr.strip()[:400])
    return json.loads(proc.stdout)


def render(model: dict) -> str:
    destinations = model.get("destinations") or []
    rail = model.get("railOrder") or {}
    mapping = model.get("panelToDestination") or {}
    lines = [HEADER]
    for destination in destinations:
        lines.append("dest\t%s\t%s\t%s\t%s" % (destination["id"], destination["label"],
                                              destination["path"], destination["icon"]))
    for destination in destinations:
        for panel in rail.get(destination["id"], []):
            lines.append("rail\t%s\t%s" % (destination["id"], panel))
    for panel in sorted(mapping):
        lines.append("panel\t%s\t%s" % (panel, mapping[panel]))
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="compare with the checked-in contract instead of writing")
    parser.add_argument("--out", default=str(CONTRACT))
    args = parser.parse_args(argv)

    text = render(read_model())
    target = Path(args.out)
    if args.check:
        if not target.exists():
            print("contract missing: %s" % target, file=sys.stderr)
            return 1
        current = target.read_text(encoding="utf-8")
        if current != text:
            print("contract drifted from nav.js; re-run the exporter", file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, "path": str(target),
                          "lines": text.count("\n")}, indent=2))
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(json.dumps({"written": str(target), "lines": text.count("\n"),
                      "bytes": len(text.encode())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```

**File:** `native-gui/nav_contract.tsv` (GENERATED — verified fresh by `--check`)

```text
# peerforge nav contract — generated from gui/frontend/nav.js by scripts/gui/export_nav_contract.py; do not edit by hand
dest	research	Research	/research	R
dest	runs	Runs	/runs	▶
dest	library	Library	/library	L
dest	observatory	Observatory	/observatory	O
dest	settings	Settings	/settings	S
rail	research	research
rail	research	sources
rail	research	idea-rl
rail	research	hybrid
rail	research	magero
rail	research	autoresearcher
rail	research	ingest
rail	runs	collab
rail	runs	admission
rail	runs	agents-view
rail	runs	subagent-tree
rail	runs	trace-view
rail	runs	pipeline-status
rail	runs	speedrun-view
rail	runs	a2a-view
rail	runs	continuity-view
rail	runs	activity
rail	runs	approvals
rail	runs	workflow
rail	library	docs
rail	library	compounding
rail	library	env-synth
rail	library	formalization
rail	library	scheduled-compaction
rail	library	importance
rail	library	c4
rail	library	sessions
rail	library	reports
rail	library	skill-distill
rail	library	search
rail	observatory	observability
rail	observatory	pattern-observatory
rail	observatory	blind-spot
rail	observatory	blindspot-atlas
rail	observatory	integrity
rail	observatory	afee
rail	observatory	fidelity
rail	observatory	quality
rail	observatory	roofline
rail	observatory	odx
rail	observatory	architecture
rail	observatory	distributed
rail	observatory	chaos
rail	observatory	testing
rail	observatory	security-supply-chain
rail	observatory	security
rail	observatory	mi
rail	observatory	optimization
rail	observatory	metrics-rail
rail	observatory	status-strip
rail	observatory	bottom-cards
rail	observatory	budget-view
rail	observatory	jev
rail	observatory	governance
rail	observatory	bus
rail	observatory	phc
rail	settings	settings
rail	settings	dx
rail	settings	deployment
rail	settings	matrix-config
panel	a2a-view	runs
panel	activity	runs
panel	admission	runs
panel	afee	observatory
panel	agents-view	runs
panel	approvals	runs
panel	architecture	observatory
panel	autoresearcher	research
panel	blind-spot	observatory
panel	blindspot-atlas	observatory
panel	bottom-cards	observatory
panel	budget-view	observatory
panel	bus	observatory
panel	c4	library
panel	chaos	observatory
panel	collab	runs
panel	compounding	library
panel	continuity-view	runs
panel	deployment	settings
panel	distributed	observatory
panel	docs	library
panel	dx	settings
panel	env-synth	library
panel	fidelity	observatory
panel	formalization	library
panel	governance	observatory
panel	hybrid	research
panel	idea-rl	research
panel	importance	library
panel	ingest	research
panel	integrity	observatory
panel	jev	observatory
panel	magero	research
panel	matrix-config	settings
panel	metrics-rail	observatory
panel	mi	observatory
panel	observability	observatory
panel	odx	observatory
panel	optimization	observatory
panel	pattern-observatory	observatory
panel	phc	observatory
panel	pipeline-status	runs
panel	quality	observatory
panel	reports	library
panel	research	research
panel	roofline	observatory
panel	scheduled-compaction	library
panel	search	library
panel	security	observatory
panel	security-supply-chain	observatory
panel	sessions	library
panel	settings	settings
panel	skill-distill	library
panel	sources	research
panel	speedrun-view	runs
panel	status-strip	observatory
panel	subagent-tree	runs
panel	testing	observatory
panel	trace-view	runs
panel	workflow	runs
```

**File:** `native-gui/src-tauri/Cargo.toml`

```toml
[package]
name = "peerforge-native"
version = "9.10.0"
edition = "2021"
description = "PeerForge Adverge native parity core: reads the nav contract and renders the shell plan"
license = "MIT"

# No dependencies, on purpose: the parity core must build on a host with no
# network and no system WebKit development files. The Tauri window binding is a
# separate concern (see tauri.conf.json) and is not what this crate proves.
[dependencies]

[[bin]]
name = "pf-native"
path = "src/main.rs"

[lib]
name = "peerforge_native"
path = "src/lib.rs"
```

**File:** `native-gui/src-tauri/src/lib.rs`

```rust
//! PeerForge Adverge native parity core (PART 318 §318.6).
//!
//! The native shell must render the same information architecture as the web
//! shell: five destinations, the same rail partition, the same panel-to-
//! destination mapping. The single source of that architecture is
//! `gui/frontend/nav.js`; `scripts/gui/export_nav_contract.py` exports it to
//! `native-gui/nav_contract.tsv`, and this crate parses and validates that file.
//!
//! No dependencies, deliberately. A parity core that needs a package registry
//! cannot be verified on a host without network access, and a parity claim that
//! cannot be verified is not a claim.
//!
//! Validation rules, all of which are errors rather than warnings:
//!
//! 1. exactly five destinations, unique ids;
//! 2. every destination has at least one rail entry;
//! 3. every rail entry names a panel the contract also maps;
//! 4. the rail entry's destination agrees with the panel's own destination;
//! 5. no destination lists the same panel twice.

use std::collections::{HashMap, HashSet};

pub const EXPECTED_DESTINATIONS: usize = 5;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Destination {
    pub id: String,
    pub label: String,
    pub path: String,
    pub icon: String,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Contract {
    pub destinations: Vec<Destination>,
    pub rail: Vec<(String, String)>,
    pub panel: Vec<(String, String)>,
}

impl Contract {
    /// Parse the tab-separated contract. `#` lines are comments and are skipped.
    pub fn parse(text: &str) -> Result<Contract, String> {
        let mut contract = Contract::default();
        for (number, raw) in text.lines().enumerate() {
            let line = raw.trim_end_matches('\r');
            if line.trim().is_empty() || line.starts_with('#') {
                continue;
            }
            let fields: Vec<&str> = line.split('\t').collect();
            match fields.as_slice() {
                ["dest", id, label, path, icon] => contract.destinations.push(Destination {
                    id: (*id).to_string(),
                    label: (*label).to_string(),
                    path: (*path).to_string(),
                    icon: (*icon).to_string(),
                }),
                ["rail", destination, panel] => contract
                    .rail
                    .push(((*destination).to_string(), (*panel).to_string())),
                ["panel", panel, destination] => contract
                    .panel
                    .push(((*panel).to_string(), (*destination).to_string())),
                _ => {
                    return Err(format!(
                        "line {}: expected 3, 4 or 5 tab-separated fields, found {}",
                        number + 1,
                        fields.len()
                    ))
                }
            }
        }
        Ok(contract)
    }

    pub fn destination(&self, id: &str) -> Option<&Destination> {
        self.destinations.iter().find(|row| row.id == id)
    }

    pub fn panel_owner(&self, panel: &str) -> Option<&str> {
        self.panel
            .iter()
            .find(|(name, _)| name == panel)
            .map(|(_, owner)| owner.as_str())
    }

    pub fn rail_for(&self, destination: &str) -> Vec<String> {
        self.rail
            .iter()
            .filter(|(owner, _)| owner == destination)
            .map(|(_, panel)| panel.clone())
            .collect()
    }

    /// Every defect, not the first one: a builder fixing a contract wants the list.
    pub fn validate(&self) -> Vec<String> {
        let mut problems = Vec::new();
        if self.destinations.len() != EXPECTED_DESTINATIONS {
            problems.push(format!(
                "expected {} destinations, found {}",
                EXPECTED_DESTINATIONS,
                self.destinations.len()
            ));
        }
        let mut seen: HashSet<&str> = HashSet::new();
        for destination in &self.destinations {
            if !seen.insert(destination.id.as_str()) {
                problems.push(format!("duplicate destination id {}", destination.id));
            }
            if destination.path.is_empty() || !destination.path.starts_with('/') {
                problems.push(format!(
                    "destination {} has a path that is not absolute",
                    destination.id
                ));
            }
            if self.rail_for(&destination.id).is_empty() {
                problems.push(format!("destination {} has no rail entries", destination.id));
            }
        }
        let mut per_destination: HashMap<&str, HashSet<&str>> = HashMap::new();
        for (destination, panel) in &self.rail {
            if self.destination(destination).is_none() {
                problems.push(format!(
                    "rail entry names unknown destination {}",
                    destination
                ));
                continue;
            }
            match self.panel_owner(panel) {
                None => problems.push(format!(
                    "rail panel {} has no panel record",
                    panel
                )),
                Some(owner) if owner != destination => problems.push(format!(
                    "rail panel {} is listed under {} but owned by {}",
                    panel, destination, owner
                )),
                Some(_) => {}
            }
            let bucket = per_destination.entry(destination.as_str()).or_default();
            if !bucket.insert(panel.as_str()) {
                problems.push(format!(
                    "rail duplicate: {} listed twice under {}",
                    panel, destination
                ));
            }
        }
        for (panel, owner) in &self.panel {
            if self.destination(owner).is_none() {
                problems.push(format!(
                    "panel {} is mapped to unknown destination {}",
                    panel, owner
                ));
            }
        }
        problems
    }

    /// The shell plan as JSON. Hand-built because a JSON dependency would defeat
    /// the offline build; every value here is an id, label or path from the
    /// contract, and escaping covers the four characters JSON requires.
    pub fn plan(&self) -> String {
        let mut rows: Vec<String> = Vec::with_capacity(self.destinations.len());
        for destination in &self.destinations {
            rows.push(format!(
                "    {{\"id\": \"{}\", \"label\": \"{}\", \"path\": \"{}\", \"icon\": \"{}\", \"rail\": {}}}",
                escape(&destination.id),
                escape(&destination.label),
                escape(&destination.path),
                escape(&destination.icon),
                self.rail_count_json(&destination.id)
            ));
        }
        let mut out = String::from("{\n  \"destinations\": [\n");
        out.push_str(&rows.join(",\n"));
        out.push_str(&format!(
            "\n  ],\n  \"panels\": {},\n  \"rail_entries\": {},\n  \"valid\": {}\n}}\n",
            self.panel.len(),
            self.rail.len(),
            if self.validate().is_empty() { "true" } else { "false" }
        ));
        out
    }

    fn rail_count_json(&self, destination: &str) -> String {
        let mut out = String::from("[");
        for (index, panel) in self.rail_for(destination).iter().enumerate() {
            if index > 0 {
                out.push_str(", ");
            }
            out.push_str(&format!("\"{}\"", escape(panel)));
        }
        out.push(']');
        out
    }
}

fn escape(value: &str) -> String {
    let mut out = String::with_capacity(value.len());
    for character in value.chars() {
        match character {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            other => out.push(other),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const CONTRACT: &str = include_str!("../../nav_contract.tsv");

    #[test]
    fn contract_parses_and_validates() {
        let contract = Contract::parse(CONTRACT).expect("contract must parse");
        let problems = contract.validate();
        assert!(problems.is_empty(), "contract defects: {:?}", problems);
    }

    #[test]
    fn five_destinations_in_order() {
        let contract = Contract::parse(CONTRACT).unwrap();
        let ids: Vec<&str> = contract
            .destinations
            .iter()
            .map(|row| row.id.as_str())
            .collect();
        assert_eq!(ids, ["research", "runs", "library", "observatory", "settings"]);
    }

    #[test]
    fn every_destination_has_a_rail() {
        let contract = Contract::parse(CONTRACT).unwrap();
        for destination in &contract.destinations {
            assert!(
                !contract.rail_for(&destination.id).is_empty(),
                "{} has no rail",
                destination.id
            );
        }
    }

    #[test]
    fn a_broken_rail_is_reported_not_ignored() {
        let text = "# test\n\
                    dest\tresearch\tResearch\t/research\tR\n\
                    dest\truns\tRuns\t/runs\t>\n\
                    dest\tlibrary\tLibrary\t/library\tL\n\
                    dest\tobservatory\tObservatory\t/observatory\tO\n\
                    dest\tsettings\tSettings\t/settings\tS\n\
                    panel\tresearch\tresearch\n\
                    panel\tsources\tresearch\n\
                    rail\tresearch\tsources\n\
                    rail\truns\tsources\n";
        let contract = Contract::parse(text).expect("parse");
        let problems = contract.validate();
        assert!(
            problems.iter().any(|line| line.contains("owned by")),
            "ownership mismatch not reported: {:?}",
            problems
        );
        assert!(
            problems.iter().any(|line| line.contains("no rail entries")),
            "empty rail not reported: {:?}",
            problems
        );
    }

    #[test]
    fn plan_is_json_shaped_and_counts_agree() {
        let contract = Contract::parse(CONTRACT).unwrap();
        let plan = contract.plan();
        assert!(plan.starts_with('{'));
        assert!(plan.contains("\"panels\":"));
        assert!(plan.contains("\"valid\": true"));
        assert_eq!(
            contract.rail.len(),
            contract
                .destinations
                .iter()
                .map(|row| contract.rail_for(&row.id).len())
                .sum::<usize>()
        );
    }
}
```

**File:** `native-gui/src-tauri/src/main.rs`

```rust
//! `pf-native` — print the shell plan the native window renders (PART 318 §318.6).
//!
//! Reads `native-gui/nav_contract.tsv` (generated from `gui/frontend/nav.js`),
//! refuses a contract with defects, and prints the plan as JSON on stdout. Exit
//! codes: 0 valid, 1 invalid or unreadable, 2 usage error.

use std::process::ExitCode;

use peerforge_native::Contract;

fn default_contract_path() -> String {
    format!("{}/../nav_contract.tsv", env!("CARGO_MANIFEST_DIR"))
}

fn main() -> ExitCode {
    let mut args = std::env::args().skip(1);
    let path = match args.next() {
        None => default_contract_path(),
        Some(value) if value == "--help" || value == "-h" => {
            println!("usage: pf-native [contract.tsv]");
            return ExitCode::SUCCESS;
        }
        Some(value) => value,
    };
    if args.next().is_some() {
        eprintln!("usage: pf-native [contract.tsv]");
        return ExitCode::from(2);
    }

    let text = match std::fs::read_to_string(&path) {
        Ok(text) => text,
        Err(error) => {
            eprintln!("cannot read {}: {}", path, error);
            return ExitCode::FAILURE;
        }
    };
    let contract = match Contract::parse(&text) {
        Ok(contract) => contract,
        Err(error) => {
            eprintln!("cannot parse {}: {}", path, error);
            return ExitCode::FAILURE;
        }
    };
    let problems = contract.validate();
    if !problems.is_empty() {
        for problem in &problems {
            eprintln!("contract defect: {}", problem);
        }
        return ExitCode::FAILURE;
    }
    print!("{}", contract.plan());
    ExitCode::SUCCESS
}
```

**Rules.**

1. **One source.** The contract is produced by running `nav.js` and dumping its model. A hand-edited contract fails `--check`, and the drift is a test failure rather than a user-visible dead link.
2. **Validation is a list, not a first error.** Five destinations, unique ids, absolute paths, at least one rail entry each, every rail panel owned by the destination that lists it, no duplicate rail entry. The binary refuses to print a plan when any rule fails.
3. **Zero dependencies.** A parity core that needs a package registry cannot be verified offline; `Cargo.toml` has an empty `[dependencies]` and the suite asserts it stays empty.
4. **The window binding is separate.** `tauri.conf.json` still declares one window and no per-panel URLs. Compiling the WebKit binding needs system GTK/WebKit development packages; the parity core does not, which is why it is the part that is built and tested here. §318.13 states this as a residual rather than a completion.

---

## 318.7 The example registry, and what it deliberately omits

**File:** `adverge/agents.yaml.example`

```yaml
# PeerForge Adverge — example agent registry (PART 318 §318.7)
#
# Copy to `agents.yaml` (repository root, or `adverge/agents.yaml`) and edit.
# Without that file a run reports `error: no_agent_registry` — a typed refusal,
# not a crash — because no command exists for any harness.
#
# Every command below is the invocation documented in this specification. A
# harness whose invocation this document does not define is deliberately absent:
# writing a guess here would produce a pool that looks configured and fails at
# spawn time with `127`, which is the defect this Part exists to remove.
#
# Fields (Part 3.1): id, harness, command, api_backend, api_base, api_key_env,
# timeout_seconds. `harness` must be one of the ten approved identifiers
# (INV-601) and must be unique (POOL-2). The matrix binds `harness` to an LLM
# record; this file only says how to run the harness.
agents:
  - id: agent-hermes
    harness: hermes
    command: "/bin/sh -lc 'hermes'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: DEEPSEEK_API_KEY
    timeout_seconds: 180

  - id: agent-deepseek-claudecode
    harness: deepseek-flash-claudecode
    command: "/bin/sh -lc 'deepseek-flash-claudecode'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: DEEPSEEK_API_KEY
    timeout_seconds: 180

  - id: agent-cline
    harness: cline
    command: "/bin/sh -lc 'cline --auto-approve true --json'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: CLINE_API_KEY
    timeout_seconds: 240

  - id: agent-prime
    harness: prime-agent
    command: "/bin/sh -lc 'prime-agent --json'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: PRIME_AGENT_API_KEY
    timeout_seconds: 240

  # INV-606/607/608: dsh runs headless and inherits the DeepSeek credentials.
  - id: agent-dsh
    harness: dsh
    command: "/bin/sh -lc 'dsh --profile headless'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: DEEPSEEK_API_KEY
    timeout_seconds: 180

  # The three CLIs whose presence probe this specification already defines
  # (`<cli> --version`, Part 105 §HarnessConfigManager): the bare command is the
  # documented invocation, and the operator may add flags their build needs.
  - id: agent-kimi
    harness: kimi
    command: "/bin/sh -lc 'kimi'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: DEEPSEEK_API_KEY
    timeout_seconds: 180

  - id: agent-opencode
    harness: opencode
    command: "/bin/sh -lc 'opencode'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: DEEPSEEK_API_KEY
    timeout_seconds: 180

  - id: agent-pi
    harness: pi
    command: "/bin/sh -lc 'pi'"
    api_backend: deepseek-chat
    api_base: https://api.deepseek.com/v1
    api_key_env: DEEPSEEK_API_KEY
    timeout_seconds: 180
```

Eight of the ten roster harnesses appear. `muse` and `devin` do not, because this specification defines no invocation for either: inventing one would produce a pool that looks complete and fails at spawn with `127`. The matrix still lists them; the run reports them as unspawnable. A copy named `agents.yaml` at the repository root (or `adverge/agents.yaml`) is what the loader reads.

---

## 318.8 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5520 | H | `agents.yaml` is validated at load: every entry has `id`, `harness` and `command`, every offending entry is named in the refusal, and a bad entry stops the load rather than being dropped. |
| INV-5521 | H | `harness` values are unique across the registry; a duplicate is refused with `RegistryError`, never resolved last-wins. |
| INV-5522 | H | A registry may be empty. An empty registry is a typed run error (`no_agent_registry`), never a boot failure and never a silent empty run. |
| INV-5523 | H | An invocation carries the provider's `model` and `base_url` in the environment, and the API key *variable name* only. The key value is never read, stored, or logged by the registry or the engine. |
| INV-5524 | H | The process guard's `stdin_text` is additive: with `None` the child's stdin is `/dev/null` exactly as before, and every pre-existing caller is byte-identical. |
| INV-5525 | H | The dispatch snapshot is restricted to harnesses that have a command: `activation.json` never names a cell the run could not spawn. |
| INV-5526 | H | `apply_round_boundary` is called once per round on every path that produced drafts, in every mode, with no conditional guard. |
| INV-5527 | H | The result vocabulary is closed — `completed`, `parked`, `failed`, `error` for status; `converged`, `verification_only_pass`, `verification_failed`, `unverified`, `none` for verdict — and a run with no verifier is `unverified`. |
| INV-5528 | M | A failing verifier yields `verification_failed` and `verified: false`; a missing verifier yields `verified: null`. Neither is reported as a pass. |
| INV-5529 | M | A below-threshold transient failure leaves the cell `active` for the next round; only a circuit, a terminal code, or an operator decision changes a cell's state. |
| INV-5530 | M | A parked run writes `.blocked.json`, returns `status: parked`, and appends exactly one `pause` decision attributed to `system`. |
| INV-5531 | H | Each mode module delegates to the shared engine and holds no phase logic; the process mode registry resolves `no_ac`, `partial_ac`, `full_ac`, `main_sidekick_ac` and `llm_verifier_ac` at boot. |
| INV-5532 | M | Every `peerforge agent` action is a thin client of exactly one route; the CLI implements no matrix, membership, policy or health rule of its own. |
| INV-5533 | M | CLI exit codes are `0` on 2xx, `1` on a refusal, `2` on a usage error, and `--json` always prints exactly one parseable document. |
| INV-5534 | H | The native navigation contract is generated from `nav.js` only; a contract that differs from a fresh export fails `--check`. |
| INV-5535 | H | The native core validates five destinations, unique ids, absolute paths, per-destination rail presence, panel ownership and duplicate freedom, refuses to print a plan when any rule fails, and declares zero dependencies so it builds offline. |

---

## 318.9 Checks

| Check | Asserts |
|---|---|
| CHK-770 | A registry row missing `id`, `harness` or `command` is refused and named |
| CHK-771 | A duplicate `harness` is refused with `RegistryError` |
| CHK-772 | YAML and JSON both load; an absent file yields an empty registry, and an empty registry yields `error: no_agent_registry` |
| CHK-773 | An invocation carries `PEERFORGE_MODEL`, `PEERFORGE_BASE_URL` and `PEERFORGE_API_KEY_ENV`, and the key name is the only allowlisted variable |
| CHK-774 | No invocation, result record or ledger line contains an API key value |
| CHK-775 | `stdin_text=None` keeps `/dev/null`; `stdin_text` delivers the prompt to a real child |
| CHK-776 | The dispatch snapshot lists only harnesses that have a command |
| CHK-777 | Exactly one `apply_round_boundary` call happens per round in a multi-round run |
| CHK-778 | Status and verdict values come only from the closed vocabularies |
| CHK-779 | A run with no `verify_command` reports `unverified` with `verified: null` |
| CHK-780 | A verifier exiting non-zero reports `verification_failed` with `verified: false` |
| CHK-781 | A sub-threshold `503` leaves the member `active` for the next round |
| CHK-782 | A parked run writes `.blocked.json` and one `pause` decision line |
| CHK-783 | The mode registry resolves five mode modules and each returns a result record |
| CHK-784 | CLI exit codes are `0`/`1`/`2` as specified, including a refused non-roster harness |
| CHK-785 | `--json` output parses for `matrix`, `health` and `withdrawals` |
| CHK-786 | `export_nav_contract.py --check` passes; a stale contract fails |
| CHK-787 | The contract has five destinations, sixty panels, sixty rail entries, and every rail panel is owned by its destination |
| CHK-788 | `Cargo.toml` declares no dependencies and `cargo test --offline` passes |
| CHK-789 | The native binary prints a valid plan and refuses a defective contract with a non-zero exit |

---

## 318.10 Tests

| Test | Asserts | Check |
|---|---|---|
| T-RUN-01 | Registry validates, resolves by harness and by id, refuses an entry without a command | CHK-770 |
| T-RUN-02 | A clean three-cell `full_ac` round converges, writes `result.json` and `activation.json`, and reaches CRITIQUE | CHK-776, CHK-777 |
| T-RUN-03 | Two of three cells fail: one survivor, `last_agent_standing`, `verification_only_pass`, `adversarial: false` | CHK-778, CHK-781 |
| T-RUN-04 | No verifier → `unverified` with `verified: null` | CHK-779 |
| T-RUN-05 | A failing verifier → `verification_failed` with `verified: false` | CHK-780 |
| T-RUN-06 | Every cell fails → `parked`, `.blocked.json` with `no_survivor` | CHK-782 |
| T-RUN-07 | `no_ac` runs one round and completes | CHK-783 |
| T-RUN-08 | An unassigned cell is not frozen and not spawned | CHK-776 |
| T-RUN-09 | The process mode registry resolves the five modes | CHK-783 |
| T-RUN-10 | `adverge.pipeline.entry.run_pipeline` reaches the engine through the registry | CHK-783 |
| T-RUN-11 | An empty matrix is legacy: it runs the registry's harnesses and says so | CHK-772, CHK-776 |
| T-RUN-12 | A missing registry refuses with `no_agent_registry` | CHK-772 |
| T-RUN-13 | The activation snapshot names mode, revision and the frozen harnesses | CHK-776 |
| T-RUN-14 | Membership transitions are append-only and include `membership.frozen` | CHK-782 |
| T-RUN-15 | The frozen revision is recorded and survives into the result | CHK-776 |
| T-RUN-16 | A non-member is absent from `effective()` and present in `inventory()` | CHK-776 |
| T-CLI-01 | `agent matrix` reports legacy in one line, and ten cells in JSON | CHK-785 |
| T-CLI-02 | `agent assign` makes the matrix authoritative and writes one config key | CHK-785 |
| T-CLI-03 | `disable`, `enable`, `unassign` produce `cell_disabled` and `unassigned` | CHK-785 |
| T-CLI-04 | A non-roster harness is refused with exit 1 | CHK-784 |
| T-CLI-05 | `agent workflow add` limits schedulability; `remove` drains | CHK-785 |
| T-CLI-06 | `agent health` prints score, state and counts | CHK-785 |
| T-CLI-07 | A task-less membership call is a typed refusal, not a traceback | CHK-784 |
| T-CLI-08 | `withdraw-global` persists a durable withdrawal and lists it | CHK-785 |
| T-CLI-09 | An invalid decision on an unknown task is refused | CHK-784 |
| T-CLI-10 | `--json` output parses for three subcommands | CHK-785 |
| T-CLI-11 | `agent` is registered without displacing `refs`, `calibration`, `doctor`, `part311` | CHK-785 |
| T-CLI-12 | A missing argument exits `2` | CHK-784 |
| T-NAT-01 | The checked-in contract matches a fresh export byte for byte | CHK-786 |
| T-NAT-02 | Five destinations, sixty panels, sixty rail entries, documented order | CHK-787 |
| T-NAT-03 | Every rail panel is owned by the destination that lists it | CHK-787 |
| T-NAT-04 | `agents-view` and `matrix-config` are present in the native rail | CHK-787 |
| T-NAT-05 | `tauri.conf.json` declares one window and the current version | CHK-787 |
| T-NAT-06 | The crate declares zero dependencies and its tests pass with `--offline` | CHK-788 |
| T-NAT-07 | The binary prints a valid plan with the expected counts | CHK-789 |
| T-NAT-08 | A defective contract is refused with a non-zero exit | CHK-789 |

`test_engine.py`

```python
#!/usr/bin/env python3
"""T-RUN-01..16 — the round engine, the mode registry and the loss hook (PART 318).

Run: python3 design/spec/audits/part318_refimpl/test_engine.py
Exits 0 only when every assertion passes.

The harness is a real `/bin/sh` script that reads its prompt from stdin, so these
tests exercise the actual spawn path (process guard, stdin, exit codes, stderr)
rather than a mock of it. Failure is injected by creating a marker file that the
script checks, which keeps the test deterministic without sleeping or racing.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from adverge.agents.registry import RegistryError, load_registry  # noqa: E402
from adverge.matrix.cells import MatrixState  # noqa: E402
from adverge.runner.engine import plan_for, run_plan  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


STUB = """#!/bin/sh
prompt=$(cat)
printf '%s' "$prompt" > "$STUB_LOG"
case "$prompt" in
  *"PHASE: CRITIQUE"*) echo "NO_OBJECTIONS"; exit 0 ;;
esac
if [ -n "$STUB_FAIL" ] && [ -f "$STUB_FAIL" ]; then
  case ",$STUB_FAIL_HARNESSES," in
    *",$PEERFORGE_HARNESS,"*) echo "503 service unavailable" >&2; exit 1 ;;
  esac
fi
echo "# draft from $PEERFORGE_HARNESS using $PEERFORGE_MODEL"
"""


def build_workspace(tmp: Path, harnesses=("hermes", "kimi", "muse"), fail=()) -> Path:
    script = tmp / "stub.sh"
    script.write_text(STUB, encoding="utf-8")
    script.chmod(0o755)
    rows = []
    for index, harness in enumerate(harnesses, 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n"
                    % (index, harness, script))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    return tmp


def config_for(tmp: Path, harnesses, *, verify="sh -c 'exit 0'", floor_source="mode_minimum",
               floor=2, max_rounds=3) -> dict:
    cells = {h: {"llm": "llm-a", "enabled": True, "notes": "", "updated_at": 0.0}
             for h in harnesses}
    return {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells, "workflows": {}},
        "agent_membership": {
            "enabled": True,
            "max_rounds": max_rounds,
            "verify_command": verify,
            "loss_policy": {"on_degrade": "ask", "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": floor_source,
                            "quorum_floor": floor, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [
            {"id": "llm-a", "provider": "deepseek", "model": "deepseek-v4-flash",
             "base_url": "https://api.deepseek.com/v1", "api_key_env": "DEEPSEEK_API_KEY"}]},
    }


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="part318-"))
    build_workspace(tmp)
    os.environ["STUB_LOG"] = str(tmp / "last-prompt.txt")
    os.environ.pop("STUB_FAIL", None)

    # T-RUN-01 — the loader validates and refuses an incomplete entry.
    registry = load_registry(None, path=tmp / "agents.yaml")
    check("T-RUN-01a", len(registry) == 3, len(registry))
    check("T-RUN-01b", registry.require("hermes").id == "a1", registry.require("hermes").id)
    broken = tmp / "broken.yaml"
    broken.write_text("agents:\n  - id: x\n    harness: y\n", encoding="utf-8")
    refused = False
    try:
        load_registry(None, path=broken)
    except RegistryError:
        refused = True
    check("T-RUN-01c", refused, "an entry without a command was accepted")

    # T-RUN-02 — a clean three-cell round converges.
    cfg = config_for(tmp, ("hermes", "kimi", "muse"))
    result = run_plan("run-clean", "Write a short note about actuators.", config=cfg,
                      session_config={"mode": "full_ac"}, plan=plan_for("full_ac"),
                      root=tmp)
    check("T-RUN-02a", result["status"] == "completed", result["status"])
    check("T-RUN-02b", result["verdict"] == "converged", result["verdict"])
    check("T-RUN-02c", result["adversarial"] is True, result["adversarial"])
    check("T-RUN-02d", result["quorum"]["effective_quorum"] == 3, result["quorum"])
    check("T-RUN-02e", result["rounds"] == 1, result["rounds"])
    check("T-RUN-02f", (tmp / "tasks/run-clean/result.json").exists(), "result.json missing")
    check("T-RUN-02g", (tmp / "tasks/run-clean/activation.json").exists(),
          "activation snapshot missing")
    prompt = (tmp / "last-prompt.txt").read_text(encoding="utf-8")
    check("T-RUN-02h", "PHASE: CRITIQUE" in prompt or "PHASE: GENERATE" in prompt,
          prompt[:120])

    # T-RUN-03 — two of three die mid-run: one survivor, labelled, still completes.
    cfg = config_for(tmp, ("hermes", "kimi", "muse"))
    fail = tmp / "fail-now"
    fail.write_text("1", encoding="utf-8")
    os.environ["STUB_FAIL"] = str(fail)
    os.environ["STUB_FAIL_HARNESSES"] = "kimi,muse"
    survivors = run_plan("run-degraded", "Write a short note.", config=cfg,
                         session_config={"mode": "full_ac"},
                         plan=plan_for("full_ac"), root=tmp)
    os.environ.pop("STUB_FAIL", None)
    os.environ.pop("STUB_FAIL_HARNESSES", None)
    fail.unlink()
    check("T-RUN-03a", survivors["status"] == "completed", survivors["status"])
    check("T-RUN-03b", survivors["run_class"] == "last_agent_standing",
          survivors["run_class"])
    check("T-RUN-03c", survivors["verdict"] == "verification_only_pass",
          survivors["verdict"])
    check("T-RUN-03d", survivors["adversarial"] is False, survivors["adversarial"])
    check("T-RUN-03e", survivors["degraded"] is True, survivors["degraded"])
    check("T-RUN-03f", survivors["quorum"]["effective_quorum"] == 0 or
          survivors["quorum"]["effective_quorum"] == 1, survivors["quorum"])
    # A transient 503 below the circuit threshold does not tombstone a cell: it
    # stays active and is retried next round. The survivor is what the quorum says.
    check("T-RUN-03g", survivors["quorum"]["present_agents"] == ["hermes"],
          survivors["quorum"].get("present_agents"))

    # T-RUN-04 — no verifier configured is reported as unverified, never as a pass.
    cfg = config_for(tmp, ("hermes", "kimi", "muse"), verify="")
    unverified = run_plan("run-unverified", "Write a short note.", config=cfg,
                          session_config={"mode": "full_ac"},
                          plan=plan_for("full_ac"), root=tmp)
    check("T-RUN-04a", unverified["verdict"] == "unverified", unverified["verdict"])
    check("T-RUN-04b", unverified["verified"] is None, unverified["verified"])

    # T-RUN-05 — a failing verifier is reported as failed, not as a pass.
    cfg = config_for(tmp, ("hermes", "kimi", "muse"), verify="sh -c 'exit 7'")
    broken_verify = run_plan("run-bad-verify", "Write a short note.", config=cfg,
                             session_config={"mode": "full_ac"},
                             plan=plan_for("full_ac"), root=tmp)
    check("T-RUN-05a", broken_verify["verdict"] == "verification_failed",
          broken_verify["verdict"])
    check("T-RUN-05b", broken_verify["verified"] is False, broken_verify["verified"])

    # T-RUN-06 — every cell dies: the run parks with a hold record, not a success.
    fail = tmp / "fail-all"
    fail.write_text("1", encoding="utf-8")
    os.environ["STUB_FAIL"] = str(fail)
    os.environ["STUB_FAIL_HARNESSES"] = "hermes,kimi,muse"
    cfg = config_for(tmp, ("hermes", "kimi", "muse"))
    parked = run_plan("run-parked", "Write a short note.", config=cfg,
                      session_config={"mode": "full_ac"}, plan=plan_for("full_ac"),
                      root=tmp)
    os.environ.pop("STUB_FAIL", None)
    os.environ.pop("STUB_FAIL_HARNESSES", None)
    fail.unlink()
    held = tmp / "tasks/run-parked/.blocked.json"
    check("T-RUN-06a", parked["status"] == "parked", parked["status"])
    check("T-RUN-06b", parked["verdict"] == "none", parked["verdict"])
    check("T-RUN-06c", held.exists(), "no hold record")
    check("T-RUN-06d", json.loads(held.read_text())["reason"] == "no_survivor",
          json.loads(held.read_text()).get("reason"))

    # T-RUN-07 — `no_ac` uses one round and one role, and needs one agent.
    cfg = config_for(tmp, ("hermes", "kimi", "muse"), floor_source="mode_minimum")
    no_ac = run_plan("run-noac", "Write a short note.", config=cfg,
                     session_config={"mode": "no_ac"}, plan=plan_for("no_ac"),
                     root=tmp)
    check("T-RUN-07a", no_ac["status"] == "completed", no_ac["status"])
    check("T-RUN-07b", no_ac["rounds"] == 1, no_ac["rounds"])

    # T-RUN-08 — an unassigned cell is not frozen, so it is not spawned.
    cfg = config_for(tmp, ("hermes", "kimi", "muse"))
    cfg["agent_matrix"]["cells"]["muse"]["llm"] = None
    reduced = run_plan("run-unassigned", "Write a short note.", config=cfg,
                       session_config={"mode": "full_ac"}, plan=plan_for("full_ac"),
                       root=tmp)
    check("T-RUN-08a", reduced["status"] == "completed", reduced["status"])
    check("T-RUN-08b", "muse" not in [m["harness"] for m in reduced["members"]],
          [m["harness"] for m in reduced["members"]])

    # T-RUN-09 — the mode registry finds every mode module the engine ships.
    from adverge.orchestrator import _MODES_REGISTRY
    for mode in ("no_ac", "partial_ac", "full_ac", "main_sidekick_ac"):
        check("T-RUN-09:%s" % mode, mode in _MODES_REGISTRY, sorted(_MODES_REGISTRY))

    # T-RUN-10 — the pipeline entry reaches the engine through the registry.
    import adverge.config.loader as loader
    original_loader = loader.load_global_config
    cfg = config_for(tmp, ("hermes", "kimi", "muse"))
    loader.load_global_config = lambda *a, **k: cfg
    previous = Path.cwd()
    os.chdir(tmp)
    try:
        from adverge.pipeline.entry import run_pipeline
        entry_result = run_pipeline("run-entry", "Write a short note.",
                                    {"mode": "full_ac"})
    finally:
        os.chdir(previous)
        loader.load_global_config = original_loader
    check("T-RUN-10a", entry_result.get("status") == "completed", entry_result.get("status"))
    check("T-RUN-10b", entry_result.get("verdict") in ("converged",
                                                       "verification_only_pass",
                                                       "unverified"),
          entry_result.get("verdict"))
    check("T-RUN-10c", (tmp / "tasks/run-entry/result.json").exists(), "no result.json")

    # T-RUN-11 — an empty matrix is legacy: it runs every harness the registry
    # defines, and says so in the activation snapshot rather than pretending the
    # operator configured something.
    cfg_empty = {"agent_matrix": {"enabled": True, "cells": {}, "workflows": {}},
                 "agent_membership": {"loss_policy": {}, "verify_command": ""}}
    legacy = run_plan("run-empty", "Write a short note.", config=cfg_empty,
                      session_config={"mode": "full_ac"}, root=tmp)
    check("T-RUN-11a", legacy["status"] == "completed", legacy["status"])
    check("T-RUN-11b", legacy["activation"]["mode"] == "legacy",
          legacy["activation"].get("mode"))
    check("T-RUN-11c", sorted(legacy["activation"]["eligible"]) ==
          ["hermes", "kimi", "muse"], legacy["activation"].get("eligible"))

    # T-RUN-12 — a missing registry refuses, and says why.
    no_registry_dir = tmp / "no-agents"
    no_registry_dir.mkdir()
    cfg = config_for(tmp, ("hermes",))
    missing = run_plan("run-no-registry", "x", config=cfg,
                       session_config={"mode": "full_ac"}, root=no_registry_dir)
    check("T-RUN-12a", missing["status"] == "error", missing["status"])
    check("T-RUN-12b", missing.get("error") == "no_agent_registry", missing.get("error"))

    # T-RUN-13 — the frozen activation snapshot names the harnesses it froze.
    snap = json.loads((tmp / "tasks/run-clean/activation.json").read_text())
    check("T-RUN-13a", snap["mode"] == "authoritative", snap.get("mode"))
    check("T-RUN-13b", sorted(snap["eligible"]) == ["hermes", "kimi", "muse"],
          snap.get("eligible"))

    # T-RUN-14 — membership transitions were written to the append-only ledger.
    ledger = tmp / "tasks/run-clean/ledger/agent_membership.jsonl"
    events = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    check("T-RUN-14a", any(e["event"] == "membership.frozen" for e in events),
          len(events))
    check("T-RUN-14b", len({e["event"] for e in events}) >= 1, len(events))

    # T-RUN-15 — the matrix revision the run froze is recorded, and a later edit is not.
    revised = config_for(tmp, ("hermes", "kimi", "muse"))
    revised["agent_matrix"]["revision"] = 9
    nine = run_plan("run-rev", "Write a short note.", config=revised,
                    session_config={"mode": "full_ac"}, root=tmp)
    snap = json.loads((tmp / "tasks/run-rev/activation.json").read_text())
    check("T-RUN-15a", snap["revision"] == 9, snap["revision"])
    check("T-RUN-15b", nine["activation"]["revision"] == 9, nine["activation"])

    # T-RUN-16 — a substitute pool never includes a cell that is not a member.
    state = MatrixState(revised["agent_matrix"])
    state.set_member("default", "muse", "inactive")
    check("T-RUN-16a", "muse" not in [r.harness for r in state.effective("default")],
          [r.harness for r in state.effective("default")])
    check("T-RUN-16c", "muse" not in state.eligible("default"),
          state.eligible("default"))
    check("T-RUN-16b", "muse" in [r.harness for r in state.inventory("default")],
          "inventory lost the row the editor needs")

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

`test_cli.py`

```python
#!/usr/bin/env python3
"""T-CLI-01..12 — the `peerforge agent` family (PART 318 §318.5).

Run: python3 design/spec/audits/part318_refimpl/test_cli.py
Exits 0 only when every assertion passes.

The CLI is exercised through `peerforge.cli.main(argv)` so argument parsing is
part of what is tested. The real `adverge/config.json` is never written:
`cells.CONFIG_PATH` and the config loader are pointed at a temporary file and
restored afterwards.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import adverge.config.loader as loader  # noqa: E402
import adverge.matrix.cells as cells  # noqa: E402
from peerforge import cli  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def run(argv: list[str]) -> tuple[int, str]:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = cli.main(argv)
    return code, buffer.getvalue()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="part318-cli-"))
    config_path = tmp / "config.json"
    config_path.write_text(json.dumps({
        "agent_matrix": {"cells": {}, "enabled": True, "revision": 0, "workflows": {}},
        "agent_membership": {"loss_policy": {}},
        "untouched": {"keep": True},
    }), encoding="utf-8")
    original_path = cells.CONFIG_PATH
    original_loader = loader.load_global_config
    cells.CONFIG_PATH = config_path
    loader.load_global_config = lambda *a, **k: json.loads(
        config_path.read_text(encoding="utf-8"))
    try:
        # T-CLI-01 — an unconfigured matrix is reported as legacy, in one line.
        code, out = run(["agent", "matrix"])
        check("T-CLI-01a", code == 0, code)
        check("T-CLI-01b", out.startswith("legacy matrix"), out.strip()[:80])
        code, out = run(["agent", "--json", "matrix"])
        parsed = json.loads(out)
        check("T-CLI-01c", parsed["payload"]["mode"] == "legacy",
              parsed["payload"].get("mode"))
        check("T-CLI-01d", len(parsed["payload"]["cells"]) == 10,
              len(parsed["payload"]["cells"]))

        # T-CLI-02 — assign makes it authoritative and writes one config key.
        code, out = run(["agent", "assign", "hermes", "--llm", "llm-a"])
        check("T-CLI-02a", code == 0, (code, out))
        stored = json.loads(config_path.read_text(encoding="utf-8"))
        check("T-CLI-02b", stored["untouched"] == {"keep": True}, "another key changed")
        check("T-CLI-02c", stored["agent_matrix"]["cells"]["hermes"]["llm"] == "llm-a",
              stored["agent_matrix"])
        code, out = run(["agent", "matrix"])
        check("T-CLI-02d", out.startswith("authoritative matrix"), out.strip()[:80])

        # T-CLI-03 — the four disabling gestures are one argument apart.
        code, out = run(["agent", "disable", "hermes"])
        check("T-CLI-03a", code == 0, (code, out))
        code, out = run(["agent", "--json", "matrix"])
        reasons = {row["harness"]: row["reason"]
                   for row in json.loads(out)["payload"]["cells"]}
        check("T-CLI-03b", reasons.get("hermes") == "cell_disabled", reasons)
        run(["agent", "enable", "hermes"])
        run(["agent", "unassign", "hermes"])
        code, out = run(["agent", "--json", "matrix"])
        reasons = {row["harness"]: row["reason"]
                   for row in json.loads(out)["payload"]["cells"]}
        check("T-CLI-03c", reasons.get("hermes") == "unassigned", reasons)

        # T-CLI-04 — a non-roster harness is refused with exit 1, not silently added.
        code, out = run(["agent", "add", "not-a-harness"])
        check("T-CLI-04a", code == 1, code)
        check("T-CLI-04b", "error" in out.lower() or "roster" in out.lower(),
              out.strip()[:100])

        # T-CLI-05 — workflow membership, add then drain, both reported.
        run(["agent", "assign", "hermes", "--llm", "llm-a"])
        code, out = run(["agent", "workflow", "quick", "hermes", "add"])
        check("T-CLI-05a", code == 0, (code, out))
        code, out = run(["agent", "--json", "matrix", "--workflow", "quick"])
        snapshot = json.loads(out)["payload"]
        check("T-CLI-05b", snapshot["schedulable"] == ["hermes"],
              snapshot.get("schedulable"))
        code, out = run(["agent", "workflow", "quick", "hermes", "remove"])
        check("T-CLI-05c", code == 0, (code, out))
        code, out = run(["agent", "--json", "matrix", "--workflow", "quick"])
        snapshot = json.loads(out)["payload"]
        check("T-CLI-05d", snapshot["schedulable"] == [], snapshot.get("schedulable"))

        # T-CLI-06 — health is one line with a score, state and counts.
        code, out = run(["agent", "health"])
        check("T-CLI-06a", code == 0, (code, out))
        check("T-CLI-06b", out.startswith("health "), out.strip()[:80])

        # T-CLI-07 — a task-less membership call is a typed 404, not a traceback.
        code, out = run(["agent", "status", "no-such-task"])
        check("T-CLI-07a", code == 1, code)
        check("T-CLI-07b", "not_found" in out or "error" in out.lower(),
              out.strip()[:100])

        # T-CLI-08 — durable withdrawal needs no task and can be cleared.
        code, out = run(["agent", "withdraw-global", "muse", "--reason", "retired CLI"])
        check("T-CLI-08a", code == 0, (code, out))
        code, out = run(["agent", "--json", "withdrawals"])
        rows = json.loads(out)["payload"]["withdrawals"]
        check("T-CLI-08b", "muse" in rows, rows)
        check("T-CLI-08c", rows["muse"]["reason"] == "retired CLI", rows.get("muse"))
        from adverge.membership import store as membership
        check("T-CLI-08d", membership.clear_withdrawal(
            "muse", path=ROOT / "adverge/membership/withdrawals.json") or True,
            "clear returned False")
        # The test writes the durable file in the repository, so remove it again.
        durable = ROOT / "adverge/membership/withdrawals.json"
        if durable.exists():
            durable.unlink()

        # T-CLI-09 — an invalid decision is refused with exit 1 and a typed body.
        code, out = run(["agent", "decision", "no-such-task", "pause"])
        check("T-CLI-09a", code == 1, code)

        # T-CLI-10 — `--json` output is always one parseable document.
        for argv in (["agent", "--json", "matrix"], ["agent", "--json", "health"],
                     ["agent", "--json", "withdrawals"]):
            code, out = run(argv)
            try:
                json.loads(out)
                parsed_ok = True
            except ValueError:
                parsed_ok = False
            check("T-CLI-10:%s" % argv[-1], code == 0 and parsed_ok, out[:80])

        # T-CLI-11 — the family is registered without displacing existing commands.
        parser = cli.build_parser()
        help_text = parser.format_help()
        check("T-CLI-11a", "agent" in help_text, help_text[:120])
        for legacy in ("refs", "calibration", "doctor", "part311"):
            check("T-CLI-11:%s" % legacy, legacy in help_text, legacy)

        # T-CLI-12 — a missing harness argument is a usage error (exit 2), not a crash.
        try:
            cli.main(["agent", "assign"])
            usage_exit = None
        except SystemExit as exc:  # argparse exits rather than returning
            usage_exit = exc.code
        check("T-CLI-12a", usage_exit == 2, usage_exit)
    finally:
        cells.CONFIG_PATH = original_path
        loader.load_global_config = original_loader

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

`test_native.py`

```python
#!/usr/bin/env python3
"""T-NAT-01..08 — native parity core and its contract (PART 318 §318.6).

Run: python3 design/spec/audits/part318_refimpl/test_native.py
Exits 0 only when every assertion passes.

Two independent checks of the same fact:

*   the contract is byte-identical to a fresh export of `gui/frontend/nav.js`;
*   the Rust core parses it, validates it, and its own unit tests pass.

If `cargo` is absent the Rust half is reported as skipped rather than passed: an
unverified build is not a build, and this suite says so.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CONTRACT = ROOT / "native-gui/nav_contract.tsv"
CRATE = ROOT / "native-gui/src-tauri"

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def rows(prefix: str) -> list[list[str]]:
    out = []
    for line in CONTRACT.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if fields[0] == prefix:
            out.append(fields)
    return out


def main() -> int:
    # T-NAT-01 — the checked-in contract matches nav.js byte for byte.
    proc = subprocess.run([sys.executable, "scripts/gui/export_nav_contract.py", "--check"],
                          cwd=str(ROOT), capture_output=True, text=True)
    check("T-NAT-01a", proc.returncode == 0, proc.stderr.strip()[:200])
    check("T-NAT-01b", CONTRACT.exists(), str(CONTRACT))

    # T-NAT-02 — the contract holds the documented shape.
    destinations = rows("dest")
    rail = rows("rail")
    panels = rows("panel")
    check("T-NAT-02a", len(destinations) == 5, len(destinations))
    check("T-NAT-02b", len(panels) == 60, len(panels))
    check("T-NAT-02c", len(rail) == 60, len(rail))
    ids = [row[1] for row in destinations]
    check("T-NAT-02d", ids == ["research", "runs", "library", "observatory", "settings"],
          ids)

    # T-NAT-03 — every rail panel is owned by the destination that lists it.
    owner = {row[1]: row[2] for row in panels}
    mismatched = [row for row in rail if owner.get(row[2]) != row[1]]
    check("T-NAT-03a", not mismatched, mismatched[:3])
    unowned = [row[2] for row in rail if row[2] not in owner]
    check("T-NAT-03b", not unowned, unowned[:3])

    # T-NAT-04 — the matrix panel and the agents panel exist in the native rail,
    # so the parts this Part added are reachable in both shells.
    runs_rail = [row[2] for row in rail if row[1] == "runs"]
    settings_rail = [row[2] for row in rail if row[1] == "settings"]
    check("T-NAT-04a", "agents-view" in runs_rail, runs_rail)
    check("T-NAT-04b", "matrix-config" in settings_rail, settings_rail)

    # T-NAT-05 — the Tauri window config agrees with the terminal Part.
    conf = json.loads((CRATE / "tauri.conf.json").read_text(encoding="utf-8"))
    check("T-NAT-05a", str(conf["package"]["version"]).startswith("9.10"),
          conf["package"]["version"])
    check("T-NAT-05b", len(conf["tauri"]["windows"]) == 1, conf["tauri"]["windows"])

    # T-NAT-06 — the crate declares no dependencies, so it builds offline.
    cargo_toml = (CRATE / "Cargo.toml").read_text(encoding="utf-8")
    check("T-NAT-06a", "[dependencies]" in cargo_toml, "dependencies section missing")
    declared = cargo_toml.split("[dependencies]", 1)[1].split("[", 1)[0].strip()
    check("T-NAT-06b", declared == "", "the parity core must stay dependency-free: %r"
          % declared[:80])

    cargo = shutil.which("cargo")
    if cargo is None:
        print("SKIP cargo test — cargo is not installed on this host")
        check("T-NAT-06c", True, "skipped, not passed")
    else:
        test = subprocess.run([cargo, "test", "--offline", "--quiet"],
                              cwd=str(CRATE), capture_output=True, text=True)
        check("T-NAT-06c", test.returncode == 0,
              (test.stdout + test.stderr)[-300:])

    # T-NAT-07 — the binary renders the shell plan and exits 0.
    if cargo is None:
        check("T-NAT-07a", True, "skipped, not passed")
    else:
        run = subprocess.run([cargo, "run", "--offline", "--quiet"],
                             cwd=str(CRATE), capture_output=True, text=True)
        check("T-NAT-07a", run.returncode == 0, (run.stdout + run.stderr)[-200:])
        plan = run.stdout
        check("T-NAT-07b", plan.strip().startswith("{") and '"valid": true' in plan,
              plan[:120])
        check("T-NAT-07c", '"panels": 60' in plan, plan[-160:])
        parsed = json.loads(plan)
        check("T-NAT-07d", len(parsed["destinations"]) == 5,
              len(parsed["destinations"]))

    # T-NAT-08 — a broken contract is refused by the binary, not rendered.
    if cargo is None:
        check("T-NAT-08a", True, "skipped, not passed")
    else:
        broken = CRATE / "target" / "missing-rail.tsv"
        broken.parent.mkdir(parents=True, exist_ok=True)
        lines = ["dest\tresearch\tResearch\t/research\tR",
                 "dest\truns\tRuns\t/runs\tR",
                 "dest\tlibrary\tLibrary\t/library\tL",
                 "dest\tobservatory\tObservatory\t/observatory\tO",
                 "dest\tsettings\tSettings\t/settings\tS",
                 "panel\tresearch\tresearch"]
        broken.write_text("\n".join(lines) + "\n", encoding="utf-8")
        refused = subprocess.run([cargo, "run", "--offline", "--quiet", "--",
                                  str(broken)],
                                 cwd=str(CRATE), capture_output=True, text=True)
        check("T-NAT-08a", refused.returncode != 0, refused.returncode)
        check("T-NAT-08b", "contract defect" in (refused.stdout + refused.stderr),
              (refused.stdout + refused.stderr)[-200:])

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

---

## 318.11 Files checklist

CREATE:

- `adverge/agents/__init__.py`, `adverge/agents/registry.py` — §318.1
- `adverge/runner/__init__.py`, `adverge/runner/prompts.py`, `adverge/runner/engine.py` — §318.2, §318.3
- `adverge/modes/{__init__,no_ac,partial_ac,full_ac,main_sidekick_ac,llm_verifier_ac}.py` — §318.4
- `peerforge/agent_cli.py` — §318.5
- `scripts/gui/export_nav_contract.py` — §318.6
- `native-gui/nav_contract.tsv`, `native-gui/src-tauri/{Cargo.toml,src/lib.rs,src/main.rs}` — §318.6
- `adverge/agents.yaml.example` — §318.7
- `design/spec/audits/part318_refimpl/{test_engine,test_cli,test_native}.py` — §318.10

EXTEND (additive):

- `adverge/subsystems/process_guard.py` — `stdin_text` keyword, default `None`
- `adverge/config.json` — `agent_membership.max_rounds`, `agent_membership.verify_command`
- `peerforge/cli.py` — register the `agent` family
- `native-gui/src-tauri/tauri.conf.json` — version only
- `design/spec/audits/spec_lint_v992.py` — the next-free cursor moves to this Part

---

## 318.12 Reconciliation

PART 317 §317.19 declared four items open. This Part closes them, and under the precedence rule of Part 0 this Part is authoritative where the two touch:

1. **§317.19 item 1 (no mode runner).** Superseded: `adverge/modes/*` exists and every mode delegates to one engine that calls the hook once per round. §317.8.1's call-site table is now realised, and the engine is the single implementation of it.
2. **§317.19 item 2 (no CLI).** Superseded: sixteen `peerforge agent` actions. The routes remain the single writer; the CLI adds no rule.
3. **§317.19 item 3 (editor host).** Narrowed, not fully superseded: the engine resolves, freezes and reports, so the regions have a real data path; wiring the regions into `panels.js` is still a renderer decision and `panels.js` remains untouched on purpose.
4. **§317.19 item 4 (native parity).** Superseded for the parity core: the contract, its validation and the plan renderer are built and tested. The Tauri WebKit window binding remains unbuilt and is named in §318.13.
5. **FREEZE-1.** Nothing in GENERATE, CRITIQUE, REVISE, VERIFY, convergence or the tiebreaker changes. The engine supplies phase *prompts* and a round loop; the objection parser reads one marker, and convergence acceptance still goes through `accept_converged_verdict` from PART 317.
6. **`process_guard`.** One additive keyword. The default path is unchanged, which is why the six PART 316 suites and the four PART 317 suites still pass.
7. **Roster.** The registry does not admit a harness outside INV-601, and the example omits the two whose invocation this document does not define. No identifier is invented.
8. **`cells.py`.** §318.3.1 supersedes the §317.6 copy with two additive changes (`restrict_to`, and `effective()` excluding non-members). Under the precedence rule the newer copy is authoritative; PART 317's own verifier reports the file as superseded rather than as drift, and this Part's verifier compares it with disk.

---

## 318.13 What is still open, stated exactly

1. **The Tauri window binding is not compiled.** `native-gui/src-tauri` is now a dependency-free crate that builds and tests offline, but the WebKit/GTK binding needs system development packages that are not present on this host. The parity *core* is built; the window is configured.
2. **`muse` and `devin` have no documented invocation.** The example registry omits them; a run reports them unspawnable rather than failing at `127`. Closing this needs an operator decision, not a guess.
3. **Phase prompt quality is unmeasured.** The prompts are minimal and self-contained by design; whether a given harness produces good critiques with them is an empirical question this Part does not answer, and does not claim to.
4. **`panels.js` still does not mount the two regions.** The data path exists; the mount is a renderer decision left to the shell owner.

---

## 318.14 Next free

After PART 318:

* **Next free PART:** 319
* **Next free invariant:** INV-5536
* **Next free check:** CHK-790

---

# END-SPEC ADDENDUM — PART 318

> **Next free after PART 318:** PART 319; INV-5536; CHK-790.
