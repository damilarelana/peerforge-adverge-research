# Harness lease and URL class — measured 2026-11-23 (PART 392)

Scope: `scripts/gpu_lease.py` in all five repositories, the research registry
and swarm spawn, and the coding CLI harness. Every result below was observed on
this machine.

## The defect

`classify_url` leased by port and by substring, not by host:

```
http://example.com:8000/v1        -> local   (wrong: remote)
https://api.together.xyz:8080/v1  -> local   (wrong: remote)
http://10.0.0.5:11434             -> local   (wrong: LAN)
https://strata.example.com/v1     -> heavy   (wrong: remote)
```

Consequence: an unrelated cloud call could block every local model in every
application, and a Strata call could be excluded by a request that never touched
the GPU.

## The corrected class

```
http://example.com:8000/v1        -> None
https://api.together.xyz:8080/v1  -> None
http://10.0.0.5:11434             -> None
https://strata.example.com/v1     -> None
http://127.0.0.1:47831/v1         -> heavy
http://strata:47831/v1            -> heavy
http://localhost:11434            -> local
http://localhost:9000/v1          -> None
```

Two environment allowlists name a GPU that is not on this machine:
`PEERFORGE_GPU_LEASE_LOCAL_HOSTS` and `PEERFORGE_GPU_LEASE_HEAVY_HOSTS`
(comma-separated). An explicit entry is authoritative for every port.

## The enforced harness lease

A harness that declares `gpu_lease: local|heavy` is wrapped:

```
python3 scripts/gpu_lease.py run --mode <mode> --timeout <s> -- <harness argv...>
```

The wrapper acquires the lock before the child starts and holds it for the
child's whole lifetime. A refusal is exit `124` and the child never runs.

Measured with a heavy holder in a fork and a marker-writing child:

```
heavy held, local wrapper timeout 0.3s  -> exit 124, marker absent
heavy released, local wrapper timeout 5s -> exit 0,   marker present
```

The research path is `AgentSpec.gpu_lease` → `Invocation.gpu_lease` →
`spawn_member` → `gpu_lease.wrap_argv`. An unknown value is refused when the
registry loads.

## Shipped tests

* `tests/test_gpu_lease.py` is byte-identical in all five repositories
  (SHA-256 `30e539a8…`) and covers the classes, the allowlists, cross-process
  exclusion and sharing, the wrapper shape, the opt-in and exit 124.
* `tests/test_part392_harness_lease.py` covers the registry parse/refusal,
  the invocation copy, `spawn_member` wrapping and the opt-in.
* `tests/test_part392_spec.py` reads the specification bytes and the five-tree
  identity.

## Still not proven

* The lease is enforced only when a harness declares it. A harness that reaches
  a local endpoint without the declaration is still outside the lock.
* On a platform without `fcntl` the directory fallback is exclusive in both
  modes.
* A LAN GPU is named by hand; there is no discovery.

## Repro

```bash
cd peerforge-adverge-research
python -m pytest -q tests/test_gpu_lease.py tests/test_part392_harness_lease.py tests/test_part392_spec.py
python scripts/gpu_lease.py status
python scripts/gpu_lease.py run --mode local -- true; echo "exit=$?"
```
