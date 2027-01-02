"""Swarm communication topologies: complete, mesh, ring, star, debate.

Topology is a control-plane axis orthogonal to the AC mode id.  A mode says
*which phases* run (generate / critique / revise / verify); topology says
*who reads whom*, *how the work is scheduled*, and what replaces a central
round barrier.

* ``complete`` — every member sees every other draft; the historical
  synchronous round barrier (kept as the explicit compatibility choice).
* ``mesh``     — peer-to-peer undirected graph, full by default or bounded by
  ``mesh_degree``; parallel exchanges; critique and revision inputs are scoped
  to the member's visible neighbours.
* ``federated`` — composite of both: members are split into deterministic
  subgroups; inside each subgroup the graph is ``mesh`` (full or bounded by
  ``mesh_degree``), and every subgroup pair is ``complete`` (all members of one
  subgroup critique all members of every other subgroup).  With no
  ``mesh_degree`` this equals the full all-pairs graph; with a degree bound the
  intra-subgroup critique is bounded while every cross-subgroup challenge is
  kept.  There is no hub or coordinator: every member still challenges every
  member outside its own subgroup.
* ``parallel_paths`` — two independent solution-exploration branches in one
  pipeline: every present member is duplicated with its current state intact
  into branch ``a`` (topology ``path_a``, default ``complete``) and branch
  ``b`` (topology ``path_b``, default ``mesh``).  The two branches do not
  cross-critique during the branch.  After both branches finish, the original
  member reconciles its own draft using both branches' objections and revised
  outputs (same-member reconciliation revision; the final artifact remains one
  member's verbatim draft — no cross-agent merge engine).
* ``ring``     — directed cycle; each member critiques exactly one neighbour,
  so state moves around the ring one lap per round.
* ``star``     — hub-and-spoke; the hub reads every draft and every leaf reads
  only the hub.
* ``debate``   — blind openings, adversarial challenge of every draft with
  named cruxes, rebuttal, and a blind judge/gate.

Concurrency is decided independently: ``auto`` runs exchanges in parallel when
every provider is remote (online API) and serializes when any member declares a
local GPU lease (``gpu_lease`` in ``local``/``heavy``).  ``parallel`` and
``serialized`` override that choice.  ``local_policy="skip"`` omits local
members from cross-critique pairs entirely.

This module is deterministic and imports only the Python standard library, so
the same file ships byte-identical in every harness.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

TOPOLOGY_COMPLETE = "complete"
TOPOLOGY_MESH = "mesh"
TOPOLOGY_FEDERATED = "federated"
TOPOLOGY_PARALLEL_PATHS = "parallel_paths"
TOPOLOGY_RING = "ring"
TOPOLOGY_STAR = "star"
TOPOLOGY_DEBATE = "debate"

#: How the two exploratory branches reunite: same-member reconciliation
#: revision (the original member reconciles its own draft using both branches;
#: never a cross-agent synthesis/merge engine).
PARALLEL_PATHS_MERGE = "same_member_reconciliation_revision"

TOPOLOGIES: Tuple[str, ...] = (
    TOPOLOGY_COMPLETE,
    TOPOLOGY_MESH,
    TOPOLOGY_FEDERATED,
    TOPOLOGY_PARALLEL_PATHS,
    TOPOLOGY_RING,
    TOPOLOGY_STAR,
    TOPOLOGY_DEBATE,
)

#: Accepted synonyms on read; the canonical spelling is what is persisted.
_ALIASES: Dict[str, str] = {
    "all_pairs": TOPOLOGY_COMPLETE,
    "full": TOPOLOGY_COMPLETE,
    "complete_graph": TOPOLOGY_COMPLETE,
    "fully_connected": TOPOLOGY_COMPLETE,
    "peer": TOPOLOGY_MESH,
    "p2p": TOPOLOGY_MESH,
    "hybrid": TOPOLOGY_FEDERATED,
    "tiered": TOPOLOGY_FEDERATED,
    "federation": TOPOLOGY_FEDERATED,
    "federated_mesh": TOPOLOGY_FEDERATED,
    "complete_mesh": TOPOLOGY_FEDERATED,
    "mesh_complete": TOPOLOGY_FEDERATED,
    "dual": TOPOLOGY_PARALLEL_PATHS,
    "dual_path": TOPOLOGY_PARALLEL_PATHS,
    "split": TOPOLOGY_PARALLEL_PATHS,
    "parallel_path": TOPOLOGY_PARALLEL_PATHS,
    "parallel_solution_paths": TOPOLOGY_PARALLEL_PATHS,
    "cycle": TOPOLOGY_RING,
    "circular": TOPOLOGY_RING,
    "hub": TOPOLOGY_STAR,
    "spoke": TOPOLOGY_STAR,
    "hub_and_spoke": TOPOLOGY_STAR,
    "adversarial": TOPOLOGY_DEBATE,
    "adversarial_debate": TOPOLOGY_DEBATE,
}

VALID_CONCURRENCY: Tuple[str, ...] = ("auto", "parallel", "serialized")
VALID_RING_DIRECTION: Tuple[str, ...] = ("forward", "reverse")
VALID_LOCAL_POLICY: Tuple[str, ...] = ("serialize", "skip")

DEFAULT_PARALLEL_CAP = 8

#: Phases a topology schedule may name.
TOPOLOGY_PHASES: Tuple[str, ...] = ("generate", "critique", "revise", "verify", "judge")


class TopologyError(ValueError):
    """An invalid topology declaration; refused, never silently coerced."""


def _clean_name(value: Any) -> str:
    text = str(value or "").strip().lower()
    for ch in " \t-./":
        text = text.replace(ch, "_")
    while "__" in text:
        text = text.replace("__", "_")
    text = text.strip("_")
    text = _ALIASES.get(text, text)
    if text not in TOPOLOGIES:
        raise TopologyError(
            "unknown topology %r; supported: %s" % (value, ", ".join(TOPOLOGIES)))
    return text


def _int_or_none(value: Any, label: str) -> Optional[int]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise TopologyError("%s must be a positive integer" % label)
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise TopologyError("%s must be a positive integer" % label) from exc
    if number < 1:
        raise TopologyError("%s must be at least 1" % label)
    return number


def _bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off", ""):
        return False
    raise TopologyError("expected a boolean, got %r" % (value,))


def _parse_schedule(value: Any) -> Tuple[Tuple[str, str], ...]:
    rows: List[Tuple[str, str]] = []
    if value in (None, "", False):
        return ()
    if isinstance(value, Mapping):
        for phase, topology in value.items():
            key = str(phase).strip().lower()
            if key not in TOPOLOGY_PHASES:
                raise TopologyError(
                    "unknown schedule phase %r; supported: %s"
                    % (phase, ", ".join(TOPOLOGY_PHASES)))
            rows.append((key, _clean_name(topology)))
        return tuple(rows)
    if isinstance(value, (list, tuple)):
        for row in value:
            if not isinstance(row, Mapping):
                raise TopologyError("schedule entries must be mappings")
            phase = str(row.get("phase") or "").strip().lower()
            topology = row.get("topology") or row.get("name")
            if phase not in TOPOLOGY_PHASES:
                raise TopologyError(
                    "unknown schedule phase %r; supported: %s"
                    % (row.get("phase"), ", ".join(TOPOLOGY_PHASES)))
            rows.append((phase, _clean_name(topology)))
        return tuple(rows)
    raise TopologyError("schedule must be a phase->topology mapping or a list")


def _parse_subgroups(value: Any) -> Optional[Tuple[Tuple[str, ...], ...]]:
    if value in (None, "", False):
        return None
    if not isinstance(value, (list, tuple)):
        raise TopologyError("subgroups must be a list of member-id lists")
    rows: List[Tuple[str, ...]] = []
    for row in value:
        if not isinstance(row, (list, tuple)):
            raise TopologyError("each subgroup must be a list of member ids")
        members = tuple(str(member).strip() for member in row if str(member).strip())
        if not members:
            raise TopologyError("subgroups must not be empty")
        rows.append(members)
    if not rows:
        raise TopologyError("subgroups must not be empty")
    return tuple(rows)


@dataclass(frozen=True)
class TopologyConfig:
    """One validated topology declaration."""

    name: str = TOPOLOGY_COMPLETE
    mesh_degree: Optional[int] = None
    ring_direction: str = "forward"
    hub: Optional[str] = None
    concurrency: str = "auto"
    parallel_cap: int = DEFAULT_PARALLEL_CAP
    streaming: bool = True
    blind_first: bool = True
    cross_critique: bool = True
    local_policy: str = "serialize"
    schedule: Tuple[Tuple[str, str], ...] = ()
    subgroup_count: Optional[int] = None
    subgroup_size: Optional[int] = None
    subgroups: Optional[Tuple[Tuple[str, ...], ...]] = None
    path_a: str = TOPOLOGY_COMPLETE
    path_b: str = TOPOLOGY_MESH

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _clean_name(self.name))
        if self.mesh_degree is not None:
            object.__setattr__(self, "mesh_degree",
                               _int_or_none(self.mesh_degree, "mesh_degree"))
        if self.ring_direction not in VALID_RING_DIRECTION:
            raise TopologyError(
                "ring_direction must be one of %s" % ", ".join(VALID_RING_DIRECTION))
        if self.hub is not None and not isinstance(self.hub, str):
            raise TopologyError("hub must be a member id string or null")
        if self.concurrency not in VALID_CONCURRENCY:
            raise TopologyError(
                "concurrency must be one of %s" % ", ".join(VALID_CONCURRENCY))
        object.__setattr__(self, "parallel_cap",
                           _int_or_none(self.parallel_cap, "parallel_cap"))
        if self.local_policy not in VALID_LOCAL_POLICY:
            raise TopologyError(
                "local_policy must be one of %s" % ", ".join(VALID_LOCAL_POLICY))
        if not isinstance(self.schedule, tuple):
            object.__setattr__(self, "schedule", _parse_schedule(self.schedule))
        if self.subgroup_count is not None:
            object.__setattr__(
                self, "subgroup_count",
                _int_or_none(self.subgroup_count, "subgroup_count"))
        if self.subgroup_size is not None:
            object.__setattr__(
                self, "subgroup_size",
                _int_or_none(self.subgroup_size, "subgroup_size"))
        object.__setattr__(self, "subgroups", _parse_subgroups(self.subgroups))
        object.__setattr__(self, "path_a", _clean_name(self.path_a))
        object.__setattr__(self, "path_b", _clean_name(self.path_b))
        if self.name == TOPOLOGY_PARALLEL_PATHS:
            if (self.path_a == TOPOLOGY_PARALLEL_PATHS
                    or self.path_b == TOPOLOGY_PARALLEL_PATHS):
                raise TopologyError(
                    "parallel_paths cannot nest another parallel_paths path")
            if (self.subgroups is not None
                    and TOPOLOGY_FEDERATED not in (self.path_a, self.path_b)):
                raise TopologyError(
                    "parallel_paths duplicates every member into both "
                    "branches; subgroups are only meaningful when a branch "
                    "uses the federated topology")

    def for_phase(self, phase: str) -> "TopologyConfig":
        """The same configuration with a phase-scheduled topology override."""
        key = str(phase or "").strip().lower()
        for scheduled_phase, name in self.schedule:
            if scheduled_phase == key:
                return dataclasses.replace(self, name=_clean_name(name))
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "mesh_degree": self.mesh_degree,
            "ring_direction": self.ring_direction,
            "hub": self.hub,
            "concurrency": self.concurrency,
            "parallel_cap": self.parallel_cap,
            "streaming": bool(self.streaming),
            "blind_first": bool(self.blind_first),
            "cross_critique": bool(self.cross_critique),
            "local_policy": self.local_policy,
            "schedule": [{"phase": phase, "topology": name}
                         for phase, name in self.schedule],
            "subgroup_count": self.subgroup_count,
            "subgroup_size": self.subgroup_size,
            "subgroups": [list(row) for row in self.subgroups]
            if self.subgroups else None,
            "path_a": self.path_a,
            "path_b": self.path_b,
        }


def parse_topology(value: Any = None, *, default: str = TOPOLOGY_COMPLETE) -> TopologyConfig:
    """Validate a topology value (string, mapping, config or ``None``)."""
    if value is None:
        value = default
    if isinstance(value, TopologyConfig):
        return value
    if isinstance(value, str):
        return TopologyConfig(name=_clean_name(value))
    if isinstance(value, Mapping):
        block = dict(value)
        name = block.pop("name", None)
        if name is None:
            name = block.pop("topology", None)
        if name is None:
            name = default
        mesh_degree = block.pop("mesh_degree", None)
        if mesh_degree is None:
            mesh_degree = block.pop("degree", None)
        schedule = block.pop("schedule", ())
        subgroup_count = block.pop("subgroup_count", None)
        if subgroup_count is None:
            subgroup_count = block.pop("group_count", None)
        subgroup_size = block.pop("subgroup_size", None)
        if subgroup_size is None:
            subgroup_size = block.pop("group_size", None)
        subgroups = block.pop("subgroups", None)
        if subgroups is None:
            subgroups = block.pop("groups", None)
        path_a = block.pop("path_a", None)
        if path_a is None:
            path_a = block.pop("path1", None)
        path_b = block.pop("path_b", None)
        if path_b is None:
            path_b = block.pop("path2", None)
        return TopologyConfig(
            name=_clean_name(name),
            mesh_degree=mesh_degree,
            ring_direction=str(block.pop("ring_direction", "forward") or "forward"),
            hub=block.pop("hub", None),
            concurrency=str(block.pop("concurrency", "auto") or "auto"),
            parallel_cap=block.pop("parallel_cap", DEFAULT_PARALLEL_CAP),
            streaming=_bool(block.pop("streaming", None), True),
            blind_first=_bool(block.pop("blind_first", None), True),
            cross_critique=_bool(block.pop("cross_critique", None), True),
            local_policy=str(block.pop("local_policy", "serialize") or "serialize"),
            schedule=_parse_schedule(schedule),
            subgroup_count=subgroup_count,
            subgroup_size=subgroup_size,
            subgroups=subgroups,
            path_a=str(path_a) if path_a is not None else TOPOLOGY_COMPLETE,
            path_b=str(path_b) if path_b is not None else TOPOLOGY_MESH,
        )
    raise TopologyError("topology must be a string, mapping or TopologyConfig")


def from_config(session_config: Optional[Mapping[str, Any]] = None,
                config: Optional[Mapping[str, Any]] = None,
                mode: str = "",
                *, default: str = TOPOLOGY_COMPLETE) -> TopologyConfig:
    """Resolve topology with precedence: session > mode block > global > default."""
    candidates: List[Any] = []
    if isinstance(session_config, Mapping):
        for key in ("topology", "swarm_topology"):
            if session_config.get(key) is not None:
                candidates.append(session_config[key])
    if isinstance(config, Mapping):
        modes = config.get("modes")
        if isinstance(modes, Mapping) and mode:
            block = modes.get(mode)
            if isinstance(block, Mapping):
                for key in ("topology", "swarm_topology"):
                    if block.get(key) is not None:
                        candidates.append(block[key])
        for key in ("swarm_topology", "topology"):
            if config.get(key) is not None:
                candidates.append(config[key])
    if candidates:
        return parse_topology(candidates[0], default=default)
    return parse_topology(default)


def _member_list(members: Iterable[Any]) -> List[str]:
    out: List[str] = []
    seen = set()
    for member in members:
        name = str(member)
        if not name or name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def _mesh_edges(ids: Sequence[str], degree: Optional[int]) -> List[Tuple[int, int]]:
    n = len(ids)
    if n < 2:
        return []
    target = n - 1 if degree is None else max(1, min(int(degree), n - 1))
    if target >= n - 1:
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    # Symmetric offsets give the same neighbour count on every node.
    offsets = set(range(1, target // 2 + 1))
    if target % 2 == 1 and n % 2 == 0 and (n // 2) not in offsets:
        offsets.add(n // 2)
    if not offsets:
        offsets = {1}
    edges = set()
    for i in range(n):
        for offset in offsets:
            j = (i + offset) % n
            if i == j:
                continue
            edges.add((i, j) if i < j else (j, i))
    return sorted(edges)


def _balanced_groups(ids: Sequence[str], count: int) -> List[List[str]]:
    n = len(ids)
    count = max(1, min(int(count), max(1, n)))
    base, extra = divmod(n, count)
    groups: List[List[str]] = []
    cursor = 0
    for index in range(count):
        size = base + (1 if index < extra else 0)
        groups.append(list(ids[cursor:cursor + size]))
        cursor += size
    return [group for group in groups if group]


def federated_groups(members: Iterable[Any],
                     topology: TopologyConfig) -> List[List[str]]:
    """Deterministic subgroup partition for the ``federated`` topology.

    Precedence: explicit ``subgroups`` (missing members are appended as a
    final group) > ``subgroup_size`` > ``subgroup_count`` > balanced groups of
    about ``ceil(sqrt(n))``.  Groups are contiguous in member order.
    """
    ids = _member_list(members)
    if not ids:
        return []
    if topology.subgroups:
        known = set(ids)
        configured: List[List[str]] = []
        seen = set()
        for row in topology.subgroups:
            group = [member for member in row
                     if member in known and member not in seen]
            if group:
                configured.append(group)
                seen.update(group)
        leftovers = [member for member in ids if member not in seen]
        if leftovers:
            configured.append(leftovers)
        return configured
    if topology.subgroup_size is not None:
        size = max(1, int(topology.subgroup_size))
        return [ids[i:i + size] for i in range(0, len(ids), size)]
    if topology.subgroup_count is not None:
        return _balanced_groups(ids, int(topology.subgroup_count))
    return _balanced_groups(ids, int(math.ceil(math.sqrt(len(ids)))))


def parallel_path_groups(members: Iterable[Any],
                         topology: TopologyConfig) -> Tuple[List[str], List[str]]:
    """Member lists for the two ``parallel_paths`` branches.

    Every branch starts from the *whole* present roster with each member's
    current state intact: the two branches are independent executions over
    duplicated members, not a partition of the roster.  The returned lists
    are therefore both the full member list.  The name is kept for callers
    that only need the branch rosters; branch configurations come from
    ``parallel_path_configs``.
    """
    ids = _member_list(members)
    return list(ids), list(ids)


def parallel_path_configs(topology: TopologyConfig) -> Tuple[TopologyConfig, TopologyConfig]:
    """Concrete ``(path_a_config, path_b_config)`` for the two branches.

    The branches are independent full-roster passes under ``path_a`` and
    ``path_b``; no branch sees the other branch's critique or revision until
    same-member reconciliation.
    """
    if topology.name != TOPOLOGY_PARALLEL_PATHS:
        raise TopologyError(
            "parallel_path_configs requires a parallel_paths topology, got %r"
            % (topology.name,))
    if (topology.path_a == TOPOLOGY_PARALLEL_PATHS
            or topology.path_b == TOPOLOGY_PARALLEL_PATHS):
        raise TopologyError(
            "parallel_paths cannot nest another parallel_paths path")
    return (
        dataclasses.replace(topology, name=topology.path_a),
        dataclasses.replace(topology, name=topology.path_b),
    )


def critique_pairs(members: Iterable[Any],
                   topology: TopologyConfig) -> List[Tuple[str, str]]:
    """Deterministic ``(critic, target)`` pairs for one challenge pass."""
    ids = _member_list(members)
    n = len(ids)
    if n < 2:
        return []
    name = topology.name
    if name in (TOPOLOGY_COMPLETE, TOPOLOGY_DEBATE):
        return [(ids[i], ids[j])
                for i in range(n) for j in range(n) if i != j]
    if name == TOPOLOGY_MESH:
        pairs: List[Tuple[str, str]] = []
        for i, j in _mesh_edges(ids, topology.mesh_degree):
            pairs.append((ids[i], ids[j]))
            pairs.append((ids[j], ids[i]))
        pairs.sort(key=lambda row: (ids.index(row[0]), ids.index(row[1])))
        return pairs
    if name == TOPOLOGY_PARALLEL_PATHS:
        # The union of both branches' graphs, for topology inspection only.
        # Engines execute the branches separately over duplicated members
        # (see ``parallel_path_configs``) and reconcile per member.
        pair_set = set()
        for sub_config in parallel_path_configs(topology):
            pair_set.update(critique_pairs(ids, sub_config))
        return sorted(pair_set,
                      key=lambda row: (ids.index(row[0]), ids.index(row[1])))
    if name == TOPOLOGY_FEDERATED:
        groups = federated_groups(ids, topology)
        group_of = {member: index for index, group in enumerate(groups)
                    for member in group}
        edge_set = set()
        for group in groups:
            for i, j in _mesh_edges(group, topology.mesh_degree):
                edge_set.add((group[i], group[j]))
                edge_set.add((group[j], group[i]))
        for critic in ids:
            for target in ids:
                if critic != target and group_of.get(critic) != group_of.get(target):
                    edge_set.add((critic, target))
        return sorted(edge_set,
                      key=lambda row: (ids.index(row[0]), ids.index(row[1])))
    if name == TOPOLOGY_RING:
        step = 1 if topology.ring_direction == "forward" else -1
        return [(ids[i], ids[(i + step) % n]) for i in range(n)]
    if name == TOPOLOGY_STAR:
        hub = topology.hub if topology.hub in ids else ids[0]
        pairs = []
        for leaf in ids:
            if leaf == hub:
                continue
            pairs.append((hub, leaf))
            pairs.append((leaf, hub))
        pairs.sort(key=lambda row: (ids.index(row[0]), ids.index(row[1])))
        return pairs
    raise TopologyError("unknown topology %r" % (name,))


def visible_peers(members: Iterable[Any], critic: str,
                  topology: TopologyConfig) -> List[str]:
    """The drafts ``critic`` reads in the challenge pass, in pair order."""
    peers: List[str] = []
    for c, target in critique_pairs(members, topology):
        if c == str(critic) and target not in peers:
            peers.append(target)
    return peers


def critics_for(members: Iterable[Any], target: str,
                topology: TopologyConfig) -> List[str]:
    """The critics that read ``target``'s draft, in pair order."""
    critics: List[str] = []
    for critic, t in critique_pairs(members, topology):
        if t == str(target) and critic not in critics:
            critics.append(critic)
    return critics


def filter_pairs_for_local(pairs: Sequence[Tuple[str, str]],
                           local_members: Iterable[Any],
                           local_policy: str = "serialize") -> List[Tuple[str, str]]:
    """Drop local members from cross-critique pairs when the policy says skip."""
    if local_policy != "skip":
        return list(pairs)
    local = {str(name) for name in local_members}
    return [(critic, target) for critic, target in pairs
            if critic not in local and target not in local]


def resolve_concurrency(topology: TopologyConfig, member_count: int,
                        local_members: Iterable[Any] = ()) -> Tuple[str, int]:
    """Return ``(mode, workers)``: ``parallel``/``serialized`` plus a cap.

    ``auto`` parallelizes when every member is remote (online API) and
    serializes when any member declares a local GPU lease: the hardware limit
    is the only reason to lose wall-clock parallelism.
    """
    mode = topology.concurrency
    if mode == "auto":
        mode = "serialized" if list(local_members) else "parallel"
    if mode == "serialized":
        return "serialized", 1
    workers = max(1, min(int(topology.parallel_cap), max(2, int(member_count or 1))))
    return "parallel", workers


def topology_graph(members: Iterable[Any],
                   topology: TopologyConfig) -> Dict[str, Any]:
    """A measured graph view: nodes, directed challenge edges, density, reach."""
    ids = _member_list(members)
    pairs = critique_pairs(ids, topology)
    n = len(ids)
    out_degree = {name: 0 for name in ids}
    in_degree = {name: 0 for name in ids}
    adjacency: Dict[str, set] = {name: set() for name in ids}
    for critic, target in pairs:
        out_degree[critic] = out_degree.get(critic, 0) + 1
        in_degree[target] = in_degree.get(target, 0) + 1
        adjacency.setdefault(critic, set()).add(target)
        adjacency.setdefault(target, set()).add(critic)
    connected = True
    if n > 1:
        seen: set = set()
        queue = [ids[0]]
        while queue:
            current = queue.pop()
            if current in seen:
                continue
            seen.add(current)
            queue.extend(sorted(adjacency.get(current, set()) - seen))
        connected = len(seen) == n
    possible = n * (n - 1)
    graph: Dict[str, Any] = {
        "topology": topology.name,
        "nodes": ids,
        "pairs": [{"critic": critic, "target": target} for critic, target in pairs],
        "edge_count": len(pairs),
        "density": round(len(pairs) / possible, 4) if possible else 0.0,
        "out_degree": out_degree,
        "in_degree": in_degree,
        "connected": connected,
    }
    if topology.name == TOPOLOGY_FEDERATED:
        graph["subgroups"] = [list(group) for group in federated_groups(ids, topology)]
    if topology.name == TOPOLOGY_PARALLEL_PATHS:
        path_a, path_b = parallel_path_configs(topology)
        graph["merge"] = PARALLEL_PATHS_MERGE
        graph["duplicated_members"] = True
        graph["paths"] = [
            {"name": "a", "topology": topology.path_a, "members": list(ids),
             "edge_count": len(critique_pairs(ids, path_a))},
            {"name": "b", "topology": topology.path_b, "members": list(ids),
             "edge_count": len(critique_pairs(ids, path_b))},
        ]
    return graph


def phase_prompt_suffix(topology: TopologyConfig, phase: str,
                        round_num: int = 1) -> str:
    """Optional protocol text appended to a phase prompt (debate only)."""
    if topology.name != TOPOLOGY_DEBATE:
        return ""
    phase_name = str(phase or "").strip().lower()
    if phase_name == "critique":
        return (
            "\n\nDEBATE PROTOCOL (round %d): challenge the draft adversarially. "
            "For each objection name the crux: the single claim that decides "
            "whether the objection stands. Steelman the opposite view before "
            "rejecting it, and state what evidence would resolve the crux."
            % int(round_num))
    if phase_name == "revise":
        return (
            "\n\nDEBATE PROTOCOL: write a rebuttal that answers every crux "
            "stated against your draft. Keep disagreements that remain "
            "unresolved explicit; do not average them away.")
    if phase_name == "judge":
        return (
            "\n\nDEBATE PROTOCOL: you are a blind judge. Candidate texts are "
            "anonymized. Judge only the arguments and evidence, name the "
            "strongest claim and the remaining crux; do not reward style.")
    return ""


__all__ = [
    "DEFAULT_PARALLEL_CAP",
    "TOPOLOGIES",
    "TOPOLOGY_COMPLETE",
    "TOPOLOGY_DEBATE",
    "TOPOLOGY_FEDERATED",
    "TOPOLOGY_MESH",
    "TOPOLOGY_PARALLEL_PATHS",
    "TOPOLOGY_PHASES",
    "TOPOLOGY_RING",
    "TOPOLOGY_STAR",
    "PARALLEL_PATHS_MERGE",
    "TopologyConfig",
    "TopologyError",
    "VALID_CONCURRENCY",
    "VALID_LOCAL_POLICY",
    "VALID_RING_DIRECTION",
    "critics_for",
    "critique_pairs",
    "federated_groups",
    "filter_pairs_for_local",
    "from_config",
    "parallel_path_configs",
    "parallel_path_groups",
    "parse_topology",
    "phase_prompt_suffix",
    "resolve_concurrency",
    "topology_graph",
    "visible_peers",
]
