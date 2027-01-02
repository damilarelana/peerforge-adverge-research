#!/usr/bin/env python3
"""Descriptive swarm graph with a type-correct cluster representation.

The historical `SwarmGraph.clusters` was typed `List[List[str]]` but consumed
as `c["members"]` in `convergence_report.py` and `renderClusterHub`. This
version makes clusters a list of dicts (`id`, `members`, `size`) so the three
consumers agree. It does not prescribe agent exploration.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class SwarmNode:
    node_id: str
    agent_id: str
    task_description: str
    entities: List[str] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)
    data: Dict[str, Any] = field(default_factory=dict)
    filled_at: float = field(default_factory=time.time)
    degree: int = 0
    cluster_id: Optional[str] = None
    verification_result: Optional[Dict[str, Any]] = None


@dataclass
class SwarmEdge:
    source_node: str
    target_node: str
    label: str
    weight: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


@dataclass
class SwarmGraph:
    task_id: str
    nodes: Dict[str, SwarmNode] = field(default_factory=dict)
    edges: List[SwarmEdge] = field(default_factory=list)
    clusters: List[Dict[str, Any]] = field(default_factory=list)
    hubs: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    phase: str = "launch"


MAX_NODES = 512
MAX_EDGES = 100_000


class SwarmLimit(RuntimeError):
    """A graph that exceeds the envelope is refused, never silently truncated."""


class SwarmGraphBuilder:
    """Builds the graph incrementally; finalize computes clusters and hubs."""

    def __init__(self, task_id: str, config: Optional[Dict[str, Any]] = None):
        self.task_id = task_id
        self.config = config or {}
        self.enabled = self.config.get("swarm_graph", {}).get("enabled", True)
        self.graph = SwarmGraph(task_id=task_id)
        self._overlap_cache: Dict[str, set] = {}
        self._edge_index: Dict[tuple, int] = {}       # sorted pair -> edges index
        self._edge_entities: Dict[tuple, set] = {}    # sorted pair -> shared entities
        self._lock = threading.RLock()

    def add_node(
        self,
        agent_id: str,
        task_description: str,
        entities: List[str],
        sources: Optional[List[Dict[str, Any]]] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> str:
        if not self.enabled:
            return ""
        node_id = "node_" + hashlib.sha256(
            f"{agent_id}:{task_description}".encode("utf-8")
        ).hexdigest()[:12]
        with self._lock:
            node = self.graph.nodes.get(node_id)
            if node is None:
                if len(self.graph.nodes) >= MAX_NODES:
                    raise SwarmLimit("swarm graph would exceed %d nodes" % MAX_NODES)
                node = SwarmNode(
                    node_id=node_id,
                    agent_id=agent_id,
                    task_description=task_description,
                    entities=list(dict.fromkeys(entities)),
                    sources=list(sources or []),
                    data=dict(data or {}),
                )
                self.graph.nodes[node_id] = node
            else:
                node.entities = list(dict.fromkeys(node.entities + list(entities)))
                node.sources.extend(sources or [])
                node.data.update(data or {})
                node.filled_at = time.time()
            self.graph.phase = "fanout"
            self._detect_overlaps(node_id, entities)
        return node_id

    def _detect_overlaps(self, node_id: str, entities: List[str]) -> None:
        self.graph.phase = "overlap"
        for entity in entities:
            bucket = self._overlap_cache.setdefault(entity, set())
            bucket.add(node_id)
            members = sorted(bucket)
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    self._add_edge(members[i], members[j], f"shared_entity:{entity}")

    def _add_edge(self, from_id: str, to_id: str, label: str, weight: float = 1.0) -> None:
        if not self.enabled:
            return
        with self._lock:
            # The pair is unordered: the graph is consumed as an undirected
            # adjacency, so edge direction is canonical and weight is a function
            # of the shared-entity set, never of the order nodes arrived in.
            key = (from_id, to_id) if from_id <= to_id else (to_id, from_id)
            entities = self._edge_entities.get(key)
            if entities is None:
                if len(self.graph.edges) >= MAX_EDGES:
                    raise SwarmLimit("swarm graph would exceed %d edges" % MAX_EDGES)
                entities = set()
                self._edge_entities[key] = entities
                self._edge_index[key] = len(self.graph.edges)
                self.graph.edges.append(SwarmEdge(
                    source_node=key[0], target_node=key[1], label=label,
                    weight=weight, metadata={"labels": []}))
            if label in entities:
                return
            entities.add(label)
            edge = self.graph.edges[self._edge_index[key]]
            if label != edge.label:
                edge.metadata.setdefault("labels", []).append(label)
            edge.weight = weight + 0.5 * len(entities)
            self.graph.phase = "edges"

    def add_verification(self, node_id: str, verification: Dict[str, Any]) -> None:
        with self._lock:
            node = self.graph.nodes.get(node_id)
            if node is not None:
                node.verification_result = verification

    def finalize(self) -> SwarmGraph:
        with self._lock:
            if not self.enabled or len(self.graph.nodes) < 2:
                self.graph.phase = "convergence"
                return self.graph

            adjacency: Dict[str, set] = {nid: set() for nid in self.graph.nodes}
            for edge in self.graph.edges:
                if edge.source_node in adjacency and edge.target_node in adjacency:
                    adjacency[edge.source_node].add(edge.target_node)
                    adjacency[edge.target_node].add(edge.source_node)

            visited: set = set()
            clusters: List[Dict[str, Any]] = []
            for start in sorted(self.graph.nodes):
                if start in visited:
                    continue
                queue = deque([start])
                members: List[str] = []
                while queue:
                    current = queue.popleft()
                    if current in visited:
                        continue
                    visited.add(current)
                    members.append(current)
                    queue.extend(sorted(adjacency[current] - visited))
                if len(members) >= 2:
                    cluster_id = f"cluster_{len(clusters) + 1}"
                    clusters.append(
                        {"id": cluster_id, "members": sorted(members), "size": len(members)}
                    )
            for edge in self.graph.edges:
                edge.metadata["labels"] = sorted(set(edge.metadata.get("labels", [])))
            self.graph.edges.sort(key=lambda e: (e.source_node, e.target_node))
            self.graph.clusters = clusters

            degrees = {nid: len(neighbors) for nid, neighbors in adjacency.items()}
            for nid, degree in degrees.items():
                self.graph.nodes[nid].degree = degree
            avg = sum(degrees.values()) / max(1, len(degrees))
            threshold = 2 * avg
            self.graph.hubs = sorted(
                nid for nid, degree in degrees.items() if degree > 0 and degree >= threshold
            )
            for cluster in clusters:
                for nid in cluster["members"]:
                    self.graph.nodes[nid].cluster_id = cluster["id"]
            self.graph.phase = "convergence"
            self.graph.updated_at = time.time()
            return self.graph

    def get_graph_json(self) -> Dict[str, Any]:
        return {
            "nodes": [
                {
                    "id": node.node_id,
                    "agent_id": node.agent_id,
                    "entities": node.entities,
                    "sources": node.sources,
                    "verification": node.verification_result,
                    "filled_at": node.filled_at,
                    "degree": node.degree,
                    "cluster_id": node.cluster_id,
                }
                for node in self.graph.nodes.values()
            ],
            "edges": [
                {
                    "source": edge.source_node,
                    "target": edge.target_node,
                    "label": edge.label,
                    "weight": edge.weight,
                    "metadata": edge.metadata,
                    "created_at": edge.created_at,
                }
                for edge in self.graph.edges
            ],
            "clusters": self.graph.clusters,
            "hubs": self.graph.hubs,
            "phase": self.graph.phase,
            "task_id": self.task_id,
            "stats": {
                "node_count": len(self.graph.nodes),
                "edge_count": len(self.graph.edges),
                "cluster_count": len(self.graph.clusters),
                "hub_count": len(self.graph.hubs),
            },
            "created_at": self.graph.created_at,
            "updated_at": self.graph.updated_at,
        }

    def get_node_by_agent(self, agent_id: str) -> Optional[str]:
        """Return the node id for an agent, or None."""
        for node in self.graph.nodes.values():
            if node.agent_id == agent_id:
                return node.node_id
        return None

    def get_edges_for_node(self, node_id: str) -> List[SwarmEdge]:
        """All edges incident to a node."""
        return [
            edge for edge in self.graph.edges
            if edge.source_node == node_id or edge.target_node == node_id
        ]

    def save(self, path: Path) -> None:
        """Atomically persist the graph JSON (API/GUI snapshot)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.get_graph_json(), indent=2, sort_keys=True)
        fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    @classmethod
    def load(cls, path: Path, config: Optional[Dict[str, Any]] = None) -> "SwarmGraphBuilder":
        """Rehydrate a builder from a saved snapshot."""
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        builder = cls(payload.get("task_id", "unknown"), config or {})
        builder.graph.nodes = {
            row["id"]: SwarmNode(
                node_id=row["id"],
                agent_id=row.get("agent_id", ""),
                task_description=row.get("task_description", ""),
                entities=list(row.get("entities", [])),
                sources=list(row.get("sources", [])),
                data=dict(row.get("data", {})),
                filled_at=float(row.get("filled_at", time.time())),
                degree=int(row.get("degree", 0)),
                cluster_id=row.get("cluster_id"),
                verification_result=row.get("verification"),
            )
            for row in payload.get("nodes", [])
        }
        builder.graph.edges = [
            SwarmEdge(
                source_node=row["source"],
                target_node=row["target"],
                label=row.get("label", ""),
                weight=float(row.get("weight", 1.0)),
                metadata=dict(row.get("metadata", {})),
                created_at=float(row.get("created_at", time.time())),
            )
            for row in payload.get("edges", [])
        ]
        builder._edge_index.clear()
        builder._edge_entities.clear()
        for index, edge in enumerate(builder.graph.edges):
            key = tuple(sorted((edge.source_node, edge.target_node)))
            edge.source_node, edge.target_node = key
            builder._edge_index[key] = index
            entities = set(edge.metadata.get("labels", []))
            if edge.label:
                entities.add(edge.label)
            builder._edge_entities[key] = entities
        builder.graph.clusters = list(payload.get("clusters", []))
        builder.graph.hubs = list(payload.get("hubs", []))
        builder.graph.phase = payload.get("phase", "convergence")
        builder.graph.created_at = float(payload.get("created_at", time.time()))
        builder.graph.updated_at = float(payload.get("updated_at", time.time()))
        return builder
