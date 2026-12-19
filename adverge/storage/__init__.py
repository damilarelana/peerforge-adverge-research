"""Local crash-consistent storage primitives.

The research console is a single-host application, but its state still needs
the same guarantees a storage engine gives large systems: data is written
before metadata is committed, readers see an immutable generation while a
newer one is produced, large payloads are content-addressed, and listings do
not depend on directory scans.  These modules are deliberately small and
stdlib-only so every surface (CLI, GUI service, tests) shares one contract.

They are NOT a distributed filesystem: no network, RDMA or cluster metadata.
"""
from __future__ import annotations

__all__ = ["atomic", "cas", "cache", "generations", "index", "leases", "paths", "snapshots"]
