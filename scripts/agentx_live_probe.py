#!/usr/bin/env python3
"""Run a live AgentX measurement when an endpoint is configured.

Exit codes: 0 = valid metrics, 2 = not configured, 1 = request/validation error.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, Optional


def probe(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    config = config if config is not None else {}
    url = config.get("api_url") or os.environ.get("AGENTX_API_URL", "")
    if not url:
        return {"available": False, "configured": False,
                "reason": "AGENTX_API_URL is not set"}
    from adverge.inference.benchmarks import AgentXBenchmark
    result = AgentXBenchmark({"agentic": {"agentx": {
        "api_url": url,
        "timeout_s": float(config.get("timeout_s", 10.0)),
        "retries": int(config.get("retries", 1)),
        "backoff_s": float(config.get("backoff_s", 0.5)),
    }}}).run()
    result["configured"] = True
    return result


def main() -> int:
    result = probe()
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result.get("configured"):
        return 2
    return 0 if result.get("available") else 1


if __name__ == "__main__":
    raise SystemExit(main())
