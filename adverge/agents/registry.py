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
import re
from dataclasses import dataclass, field
from pathlib import Path

from adverge.paths import readonly_asset
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

CANDIDATE_PATHS = (
    Path("agents.yaml"),
    readonly_asset("adverge", "agents.yaml"),
    readonly_asset("adverge", "agents.json"),
)

DEFAULT_TIMEOUT_SECONDS = 120
SHELL_ARGV = ("/bin/sh", "-lc")
#: A harness id and an agent id are used as a filename component (draft files),
#: a prompt label and a ledger key. A slash, a newline or a `..` in either is a
#: path traversal or a prompt-structure injection, so the loader refuses it
#: rather than sanitising it silently. The roster's names (`prime-agent`,
#: `opencode`, …) all match.
SAFE_ENTRY_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
#: The phases a `phase_models` map may name (GAP-STEER-04), and the two phases
#: `reasoning_model` applies to when the map does not name them (GAP-STEER-06).
PHASES = ("generate", "critique", "revise", "verify")
REASONING_PHASES = ("critique", "verify")
MAX_MODEL_ID = 160
#: GAP-STEER-09: optional operator persona and instructions. Bounded here so a
#: configuration file cannot carry an unbounded prompt fragment. They are user
#: data: read, validated and injected into the prompt, never serialised into an
#: entry's `to_dict` (the ledger-facing shape) and never written to a draft.
MAX_PERSONA_CHARS = 400
MAX_INSTRUCTIONS_CHARS = 4000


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
    # PART 392: a CLI harness that reaches a local model declares the GPU lease
    # it must take. "" is the documented default: a cloud harness queues behind
    # nothing. Values are the closed set `local` and `heavy`.
    gpu_lease: str = ""
    # GAP-STEER-06: the model the reasoning phases (CRITIQUE/VERIFY) use when it
    # differs from `api_backend`. "" is the documented fallback: the spawn is
    # exactly what it was before this field existed.
    reasoning_model: str = ""
    # GAP-STEER-04: an optional phase -> model map. A phase it does not name
    # falls back to `reasoning_model` (critique/verify only), then to the cell's
    # normal route. Absent = today's per-agent behaviour, unchanged.
    phase_models: Dict[str, str] = field(default_factory=dict)
    # GAP-STEER-09: optional operator steering for this agent. "" is the
    # documented absent value: the prompt is exactly what it was before the
    # fields existed. They are deliberately absent from `to_dict()`.
    persona: str = ""
    instructions: str = ""
    timeout_s: int = DEFAULT_TIMEOUT_SECONDS
    health_check: str = ""
    command_env: str = ""
    unavailable_reason: str = ""
    usage: Dict[str, Any] = field(default_factory=dict)
    cost_per_call_usd: Optional[float] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_shell(self) -> bool:
        return isinstance(self.command, str)

    @property
    def available(self) -> bool:
        """False when the entry declares no command this process can run."""
        return bool(self.command) and not self.unavailable_reason

    def argv(self) -> List[str]:
        """The command as an argv list. A string runs through `/bin/sh -lc`.

        An unavailable entry has no argv; callers check `available` first, and the
        engine turns the absence into `h_no_command` rather than an empty spawn.
        """
        if not self.command:
            return []
        if isinstance(self.command, (list, tuple)):
            return [str(part) for part in self.command]
        return list(SHELL_ARGV) + [str(self.command)]

    def to_dict(self) -> Dict[str, Any]:
        # GAP-STEER-09: `persona` and `instructions` are operator data injected
        # into a prompt; they are deliberately not part of the ledger-facing
        # serialisation, which reports what an entry *is* (id, harness, route,
        # bounds), not the words an operator asked it to adopt.
        return {"id": self.id, "harness": self.harness,
                "api_backend": self.api_backend, "api_base": self.api_base,
                "api_key_env": self.api_key_env,
                "gpu_lease": self.gpu_lease,
                "reasoning_model": self.reasoning_model,
                "phase_models": dict(self.phase_models),
                "timeout_s": self.timeout_s,
                "health_check": self.health_check, "command_env": self.command_env,
                "available": self.available,
                "unavailable_reason": self.unavailable_reason,
                "usage": dict(self.usage),
                "cost_per_call_usd": self.cost_per_call_usd}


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


def _model_id(value: Any, label: str) -> str:
    """One model id, validated. Empty means "not declared", never an error."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise RegistryError("%s must be a model id string" % label)
    text = str(value).strip()
    if len(text) > MAX_MODEL_ID:
        raise RegistryError("%s is longer than %d characters" % (label, MAX_MODEL_ID))
    return text


def _optional_text(value: Any, label: str, limit: int) -> str:
    """One optional operator text (persona/instructions), validated and bounded.

    Empty and absent are the same thing: the prompt is unchanged. A non-string
    is a named load error; a string longer than the field's limit is truncated
    here so a configuration mistake cannot build an unbounded prompt.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise RegistryError("%s must be a string" % label)
    return value.strip()[:limit]


def _phase_models(value: Any, agent_id: str) -> Dict[str, str]:
    """Validate a `phase_models` map: known phases, non-empty model strings.

    An unknown key is refused at load rather than ignored: a typo in a phase
    name would otherwise be a setting nothing reads, which is exactly the
    silent-miss class this registry refuses for `usage` blocks too.
    """
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise RegistryError("entry %r phase_models must be a mapping" % (agent_id,))
    out: Dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = str(raw_key)
        if key not in PHASES:
            raise RegistryError(
                "entry %r phase_models names unknown phase %r (known: %s)"
                % (agent_id, key, ", ".join(PHASES)))
        model = _model_id(raw_value, "entry %r phase_models.%s" % (agent_id, key))
        if not model:
            raise RegistryError(
                "entry %r phase_models.%s is empty; omit the phase instead"
                % (agent_id, key))
        out[key] = model
    return out


def _spec(row: Any, index: int) -> AgentSpec:
    if not isinstance(row, Mapping):
        raise RegistryError("entry %d is not a mapping" % index)
    missing = [key for key in ("id", "harness") if not row.get(key)]
    if missing:
        raise RegistryError("entry %d (%r) is missing %s"
                            % (index, row.get("id") or row.get("harness"),
                               ", ".join(missing)))
    for key in ("id", "harness"):
        value = str(row.get(key) or "")
        if not SAFE_ENTRY_NAME.fullmatch(value):
            raise RegistryError(
                "entry %d %s %r is not a safe identifier (letters, digits, '.', "
                "'_' and '-' only; it is used as a filename component)"
                % (index, key, value))
    command = row.get("command")
    command_env = str(row.get("command_env") or "")
    unavailable = ""
    if not command:
        # A harness whose CLI invocation this specification does not define may
        # still be declared, provided it says how an operator supplies the
        # command. Guessing a binary name would fail later with 127 and no reason.
        if not command_env:
            raise RegistryError(
                "entry %d (%r) has neither command nor command_env; declare one or "
                "leave the harness out" % (index, row.get("id")))
        command = os.environ.get(command_env, "").strip()
        if not command:
            unavailable = "command_env_unset:%s" % command_env
    if command and not isinstance(command, (str, list, tuple)):
        raise RegistryError("entry %r has a non-string, non-list command"
                            % (row.get("id"),))
    timeout = row.get("timeout_seconds", row.get("timeout_s", DEFAULT_TIMEOUT_SECONDS))
    try:
        timeout_s = max(1, int(timeout))
    except (TypeError, ValueError):
        raise RegistryError("entry %r has a non-integer timeout" % (row.get("id"),))
    # PART 331 §331.2: how to read token counts from this command's output. The
    # block is optional; when present it must be complete and must not contain a
    # key this build does not read, because a typo there is a silent
    # "unaccounted forever".
    # PART 335 §335.2: what one call costs when the command reports no tokens.
    # A declared number, never an estimate this build invents.
    cost_per_call: Optional[float] = None
    raw_cost = row.get("cost_per_call_usd")
    if raw_cost is not None:
        if isinstance(raw_cost, bool) or not isinstance(raw_cost, (int, float)):
            raise RegistryError("entry %r cost_per_call_usd must be a number of US dollars"
                                % (row.get("id"),))
        amount = float(raw_cost)
        if amount != amount or amount in (float("inf"), float("-inf")) or amount <= 0:
            raise RegistryError("entry %r cost_per_call_usd must be a positive finite number"
                                % (row.get("id"),))
        cost_per_call = amount
    gpu_lease = str(row.get("gpu_lease") or "").strip().lower()
    if gpu_lease and gpu_lease not in ("local", "heavy"):
        raise RegistryError(
            "entry %r gpu_lease must be 'local' or 'heavy' (got %r)"
            % (row.get("id"), row.get("gpu_lease")))
    usage: Dict[str, Any] = {}
    if row.get("usage") is not None:
        from adverge.budget.extract import validate_spec as _validate_usage
        try:
            usage = _validate_usage(row.get("usage"))
        except ValueError as exc:
            raise RegistryError("entry %r usage block: %s" % (row.get("id"), exc))
    # PART 413: an entry that names an excluded vendor is loaded but never
    # *available*. Raising here would make `/api/v3/agents/status` a 500 for a
    # tree whose `agents.yaml` still carries a retired harness, and the operator
    # would lose the page that shows which entry to fix. The entry reports the
    # refusal as its reason; the engine refuses the run before it freezes a pool.
    from adverge.integrity import harness_trust

    trust_hits = harness_trust.prohibited_record(dict(row))
    if trust_hits:
        unavailable = "prohibited_vendor:%s" % trust_hits[0]["field"]
    return AgentSpec(
        id=str(row["id"]),
        harness=str(row["harness"]),
        command=command,
        api_backend=str(row.get("api_backend") or ""),
        api_base=str(row.get("api_base") or ""),
        api_key_env=str(row.get("api_key_env") or ""),
        gpu_lease=gpu_lease,
        reasoning_model=_model_id(row.get("reasoning_model"),
                                  "entry %r reasoning_model" % (row.get("id"),)),
        phase_models=_phase_models(row.get("phase_models"), row.get("id")),
        persona=_optional_text(row.get("persona"),
                               "entry %r persona" % (row.get("id"),),
                               MAX_PERSONA_CHARS),
        instructions=_optional_text(row.get("instructions"),
                                    "entry %r instructions" % (row.get("id"),),
                                    MAX_INSTRUCTIONS_CHARS),
        timeout_s=timeout_s,
        health_check=str(row.get("health_check") or ""),
        command_env=command_env,
        unavailable_reason=unavailable,
        usage=usage,
        cost_per_call_usd=cost_per_call,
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

    def specs(self) -> List[AgentSpec]:
        """Every entry, in declaration order.

        The registry was built to answer `get(name)` for a cell and had no way to
        list itself, so a page that wanted to show what is declared had to reach
        into a private map. This is the public form of that map.
        """
        return list(self._by_id.values())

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


def _default_registry_base() -> Path:
    """Where `load_registry()` looks when no explicit root is supplied.

    Mirrors `adverge.config.agents_file._base`: a packaged install writes
    `agents.yaml` beside its redirectable configuration (`ADVERGE_CONFIG`), a
    source checkout keeps it at the repository root, and a staged payload uses
    its own app root. Using ``Path.cwd()`` pointed the agent-plan and routing
    routes at whatever directory the server launched from, so they reported
    "no agent command in agents.yaml" while the Agents surface listed seven
    available entries from the real file.
    """
    override = os.environ.get("ADVERGE_CONFIG", "").strip()
    if override:
        candidate = Path(override).expanduser()
        if not candidate.is_absolute():
            candidate = Path(__file__).resolve().parents[2] / candidate
        return candidate.parent
    from adverge.paths import checkout_root

    return checkout_root()


def load_registry(config: Optional[Mapping[str, Any]] = None,
                  path: Optional[Path] = None,
                  root: Optional[Path] = None) -> AgentRegistry:
    """Load the registry from a file, or from `config["agents"]`.

    A disabled membership block or an absent file is an *empty* registry, not an
    error: the matrix can be inspected without an agents file, and the runner
    reports `h_config_invalid` per cell instead of failing to boot.
    """
    base = Path(root) if root is not None else _default_registry_base()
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


def provider_for_llm(config: Optional[Mapping[str, Any]], llm_id: str) -> Dict[str, Any]:
    """The record a named llm runs with, with no harness mapping in the way.

    A failover has just rewritten the member's llm; resolving through the harness
    mapping would answer with the provider that failed. The state-dir record is
    the authority for an explicit llm id, and the console's `routing_overrides`
    is the fallback when no record exists.
    """
    wanted = str(llm_id or "").strip()
    if not wanted:
        return {}
    try:
        from adverge.routing import provider_store

        # A saved record is the authority, then the console's own config, and a
        # packaged policy default last: an operator's explicit entry must never
        # be outranked by a default that ships with the build.
        found = provider_store.record(wanted)
        if isinstance(found, Mapping) and found:
            return dict(found)
        configured = provider_for(config, wanted)
        if configured:
            return configured
        fallback = provider_store.effective_record(wanted)
        if isinstance(fallback, Mapping) and fallback:
            return dict(fallback)
        return {}
    except Exception:  # noqa: BLE001 - an unreadable store falls through to config
        return provider_for(config, wanted)


def provider_for_harness(config: Optional[Mapping[str, Any]], harness: str,
                        llm_id: str = "", *,
                        honour_mapping: bool = True) -> Dict[str, Any]:
    """The record a harness actually runs with.

    A route outranks the config entry: the operator bound this harness to a
    provider record and a model, and a binding that does not reach the spawn is
    only a note. Two record sources exist in this build — the provider seam
    (state-dir records) and `routing_overrides.providers[]` (the console) — so a
    binding may name either. A route file that cannot be read falls back to the
    config entry rather than failing the run.
    """
    if not honour_mapping:
        # The caller has already decided the route (a failover target). A mapping
        # that names a different provider is the thing being overridden.
        return provider_for_llm(config, llm_id)
    record = provider_for(config, llm_id)
    try:
        from adverge.routing import provider_store

        route = provider_store.load_mappings().get(str(harness or "")) or {}
        if route.get("enabled", True) and route.get("provider_id"):
            bound = (provider_store.record(str(route["provider_id"]))
                     or provider_for(config, str(route["provider_id"]))
                     or provider_store.effective_record(str(route["provider_id"]))
                     or None)
            if bound:
                record = dict(bound)
                if route.get("model_id"):
                    record["model"] = str(route["model_id"])
    except Exception:  # noqa: BLE001 - a route read never fails a run open
        record = provider_for(config, llm_id)
    return record


@dataclass
class Invocation:
    """Everything the spawner needs for one cell, and nothing it must guess."""

    argv: List[str]
    env: Dict[str, str]
    allow_env_keys: tuple
    timeout_s: int
    llm_id: str
    model: str
    #: PART 392: the GPU lease this harness must take, or "" for none.
    gpu_lease: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"argv": self.argv, "llm_id": self.llm_id, "model": self.model,
                "timeout_s": self.timeout_s,
                "allow_env_keys": list(self.allow_env_keys),
                "gpu_lease": self.gpu_lease}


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
    lease = str(getattr(spec, "gpu_lease", "") or "")
    if not lease:
        # PART 393: a row that names a local endpoint is leased even when the
        # declaration is absent. The base URL is the signal; a cloud base
        # classifies to None and the spawn is untouched.
        try:
            from scripts import gpu_lease as _lease

            lease = _lease.lease_mode_for({}, env.get("PEERFORGE_BASE_URL") or "")
        except Exception:  # noqa: BLE001 - no lease module, no derived lease
            lease = ""
    return Invocation(argv=spec.argv(), env=env, allow_env_keys=allow,
                      timeout_s=spec.timeout_s, llm_id=str(llm_id),
                      model=env["PEERFORGE_MODEL"], gpu_lease=lease)


def env_for_spawn(base_env: Optional[Mapping[str, str]],
                  invocation: Invocation) -> Dict[str, str]:
    """Merge inherited environment with the invocation variables."""
    env = dict(base_env if base_env is not None else os.environ)
    env.update(invocation.env)
    return env
