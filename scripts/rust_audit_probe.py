#!/usr/bin/env python3
"""Run the Rust auditor against the smoke fixture and print JSON."""
import json
from adverge.security.rust_auditor import audit

print(json.dumps(audit("tests/fixtures/rust_smoke"), indent=2, sort_keys=True))
