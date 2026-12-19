#!/usr/bin/env bash
# Deterministic target-host evidence run. Usage:
#   scripts/target_host_probe.sh                 # fails closed without a GPU
#   scripts/target_host_probe.sh --allow-no-gpu  # local dry run, GPU marked BLOCKED
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
ALLOW_NO_GPU=0
if [ "${1:-}" = "--allow-no-gpu" ]; then ALLOW_NO_GPU=1; fi
mkdir -p artifacts

python3 scripts/hardware_probe.py > artifacts/hardware.json
python3 scripts/gpu_smoke.py > artifacts/gpu_smoke.json
python3 scripts/rust_audit_probe.py > artifacts/rust_audit.json
GPU_OK=$(python3 -c "import json; print(str(json.load(open('artifacts/hardware.json'))['gpu'].get('available')).lower())")
GPU_SMOKE=$(python3 -c "import json; print(str(json.load(open('artifacts/gpu_smoke.json'))['available']).lower())")
if [ "$GPU_OK" != "true" ] && [ "$ALLOW_NO_GPU" -ne 1 ]; then
  echo "TARGET_HOST_BLOCKED: no usable CUDA device" | tee artifacts/summary.txt
  exit 2
fi
if [ "$GPU_OK" = "true" ] && [ "$GPU_SMOKE" != "true" ]; then
  echo "TARGET_HOST_BLOCKED: CUDA present but smoke failed" | tee artifacts/summary.txt
  exit 3
fi
RUST_STATUS=$(python3 -c "import json; print(json.load(open('artifacts/rust_audit.json'))['status'])")
if [ "$RUST_STATUS" = "error" ] || [ "$RUST_STATUS" = "vuln-found" ]; then
  echo "TARGET_HOST_BLOCKED: rust audit $RUST_STATUS" | tee artifacts/summary.txt
  exit 4
fi

python3 -m pytest tests -q --disable-warnings | tee artifacts/pytest.txt
python3 design/spec/audits/conformance_v99.py design/spec/adverge_research_creation_plan_v9.9-spec.md | tee artifacts/conformance.txt
python3 design/spec/audits/spec_lint_v992.py design/spec/adverge_research_creation_plan_v9.9-spec.md | tee artifacts/lint.txt
python3 design/spec/audits/apply_corrigenda_v992.py --check --reclassify-flat > artifacts/corrigenda.json
python3 -m unittest design/spec/audits/part311_refimpl/test_refimpl.py > artifacts/refimpl.txt 2>&1
python3 scripts/agentx_live_probe.py > artifacts/agentx.json 2>&1 || true
echo "TARGET_HOST_PROBE_OK" | tee artifacts/summary.txt
