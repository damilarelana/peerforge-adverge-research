#!/usr/bin/env python3
"""Report whether a live AgentX endpoint is configured (no request is made)."""
import json
import os

url = os.environ.get("AGENTX_API_URL", "")
print(json.dumps({
    "configured": bool(url),
    "url_present": bool(url),
    "live_request": False,
    "reason": "AGENTX_API_URL is not set" if not url else "endpoint configured; live run is an operator step",
}, indent=2, sort_keys=True))
