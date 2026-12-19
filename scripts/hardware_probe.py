#!/usr/bin/env python3
"""Report the host envelope facts the runtime actually has."""
import json
import os
import shutil
import subprocess


def _gpu():
    if not shutil.which("nvidia-smi"):
        return {"available": False, "reason": "nvidia-smi not found"}
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10,
        )
        if out.returncode != 0:
            return {"available": False, "reason": out.stderr.strip()[:200] or f"nvidia-smi exit {out.returncode}"}
        devices = [line.strip() for line in out.stdout.splitlines() if line.strip()]
        if not devices:
            return {"available": False, "reason": "nvidia-smi reported no GPU devices"}
        return {"available": True, "devices": devices}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": str(exc)[:200]}


def probe():
    mem_kb = 0
    try:
        mem_kb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 1024
    except (ValueError, OSError):
        pass
    return {
        "cpu_count": os.cpu_count(),
        "memory_gb": round(mem_kb / 1024 / 1024, 1) if mem_kb else None,
        "gpu": _gpu(),
        "envelope": {"cpu_cores": 7, "memory_gb": 64, "gpu": "RTX 2070 8GB"},
    }


def main():
    print(json.dumps(probe(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
