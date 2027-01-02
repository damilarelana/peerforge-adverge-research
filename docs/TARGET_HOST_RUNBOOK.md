# Target-Host Runbook (RTX 2070 / 7-core / 64 GB)

## Prerequisites

1. Physical RTX 2070 (TU106) with a working NVIDIA driver: `nvidia-smi` exits 0.
2. Python 3.12 with the repository dependencies.
3. `cargo install cargo-audit --locked` (Rust security audit).
4. `AGENTX_API_URL` and (optionally) `AGENTX_API_KEY` in the environment for the live benchmark.

## Commands

```bash
nvidia-smi
python3 scripts/hardware_probe.py
scripts/target_host_probe.sh
```

The script fails closed if no CUDA device is usable. Use `--allow-no-gpu` only for a
CPU-only dry run; it records the GPU as BLOCKED rather than passing it.

## Evidence

`artifacts/hardware.json`, `pytest.txt`, `conformance.txt`, `lint.txt`,
`corrigenda.json`, `refimpl.txt`, `agentx.json`, `summary.txt`.

Expected: `301 passed, 0 skipped`, `27/27`, `11/11`, `6 applied + 480 reclassified`,
hardware JSON shows `"available": true` on the target host.

## Live AgentX

```bash
export AGENTX_API_URL="https://.../metrics"
export AGENTX_API_KEY="..."
python3 scripts/agentx_live_probe.py
```

Exit 0 = valid four-metric payload; 2 = not configured; 1 = request or validation error.
