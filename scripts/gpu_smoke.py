#!/usr/bin/env python3
"""Real CUDA smoke test: allocation, matmul, synchronize, finite check."""
import json
import time


def main():
    result = {"available": False, "device": None, "error": None}
    try:
        import torch
        if not torch.cuda.is_available():
            result["error"] = "torch.cuda.is_available() is False"
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        device = torch.cuda.get_device_name(0)
        props = torch.cuda.get_device_properties(0)
        a = torch.randn(1024, 1024, device="cuda")
        b = torch.randn(1024, 1024, device="cuda")
        torch.cuda.synchronize()
        start = time.perf_counter()
        c = a @ b
        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        result.update({
            "available": True,
            "device": device,
            "memory_mb": round(props.total_memory / 1024 / 1024, 1),
            "sm": f"{props.major}.{props.minor}",
            "matmul_ms": round(elapsed * 1000, 2),
            "finite": bool(torch.isfinite(c).all().item()),
        })
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
