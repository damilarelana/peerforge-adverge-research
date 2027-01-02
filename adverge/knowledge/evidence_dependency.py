#!/usr/bin/env python3
"""Evidence-dependency tracking (EDT-1).

Evidence is not a flat pile. A measurement derived from a stale upstream table
must not be cited as fresh. This graph records ``artifact -> depends_on`` edges
and invalidates the transitive dependents when an upstream node changes.

It is intentionally in-memory and tiny: the append-only ledger remains the
single source of truth, and this graph is a derived index. Cycle creation is
refused at insertion time (fail closed), because a cycle makes invalidation
order undefined.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Set


class DependencyGraph:
    """Directed acyclic graph of artifact dependencies."""

    def __init__(self) -> None:
        self._deps: Dict[str, Set[str]] = {}
        self._invalid: Set[str] = set()

    def add(self, node: str, depends_on: Iterable[str] = ()) -> None:
        """Add/merge a node and its dependencies. Raises on a cycle."""
        if not isinstance(node, str) or not node:
            raise ValueError("node must be a non-empty string")
        deps = {d for d in depends_on if isinstance(d, str) and d}
        if node in deps:
            raise ValueError(f"self-dependency for {node!r}")
        self._deps.setdefault(node, set()).update(deps)
        for dep in deps:
            self._deps.setdefault(dep, set())
        if self._has_cycle():
            self._deps[node].difference_update(deps)
            raise ValueError(f"dependency cycle would be created by {node!r}")

    def dependencies(self, node: str) -> Set[str]:
        return set(self._deps.get(node, set()))

    def dependents(self, node: str) -> Set[str]:
        out = {other for other, deps in self._deps.items() if node in deps}
        return out

    def invalidate(self, node: str) -> Set[str]:
        """Mark ``node`` and every transitive dependent invalid; return them."""
        if node not in self._deps:
            self._deps.setdefault(node, set())
        affected: Set[str] = set()
        stack: List[str] = [node]
        while stack:
            cur = stack.pop()
            if cur in affected:
                continue
            affected.add(cur)
            stack.extend(self._reverse(cur))
        self._invalid.update(affected)
        return affected

    def mark_valid(self, node: str) -> None:
        self._invalid.discard(node)

    def is_valid(self, node: str) -> bool:
        return node not in self._invalid

    def invalid_nodes(self) -> Set[str]:
        return set(self._invalid)

    # -- internals -------------------------------------------------------
    def _reverse(self, node: str) -> Set[str]:
        return {other for other, deps in self._deps.items() if node in deps}

    def _has_cycle(self) -> bool:
        WHITE, GRAY, BLACK = 0, 1, 2
        color: Dict[str, int] = {node: WHITE for node in self._deps}

        def visit(node: str) -> bool:
            color[node] = GRAY
            for dep in self._deps.get(node, set()):
                if color.get(dep, WHITE) == GRAY:
                    return True
                if color.get(dep, WHITE) == WHITE and visit(dep):
                    return True
            color[node] = BLACK
            return False

        return any(color[node] == WHITE and visit(node) for node in list(self._deps))
