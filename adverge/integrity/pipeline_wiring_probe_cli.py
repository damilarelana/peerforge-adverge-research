#!/usr/bin/env python3
# adverge/integrity/pipeline_wiring_probe_cli.py — PART 280 Gap 4 CLI shim
import json
import sys
from pathlib import Path
from adverge.integrity.pipeline_wiring_probe import probe_directory

def main(argv):
    root = Path(argv[1]) if len(argv) > 1 else Path("src")
    config_path = Path("adverge/config.json")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    except Exception:
        config = {}
    result = probe_directory(root, config)
    print(json.dumps({
        "passed": result.passed,
        "findings": [
            {"rule_id": f.rule_id, "file": f.file, "lineno": f.lineno, "detail": f.detail}
            for f in result.findings
        ],
    }, indent=2))
    return 0 if result.passed else 1

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
