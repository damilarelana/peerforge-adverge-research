#!/usr/bin/env python3
"""H15: deterministic build/render benchmark for the experience runtime."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from adverge import experience_runtime  # noqa: E402


def project(index: int, objects: int) -> dict:
    return {"title": "bench-%d" % index, "claims": ["interactive_model"],
            "scene": {"objects": [
                {"id": "o%d" % item, "shape": ("box", "sphere", "torus")[item % 3],
                 "position": [item * 0.1, 0, 0],
                 "color": ("#8aa0b4", "#58a6ff", "#3fb950")[item % 3]}
                for item in range(objects)]}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=20)
    parser.add_argument("--objects", type=int, default=24)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args(argv)
    build = []
    render = []
    with tempfile.TemporaryDirectory(prefix="h15-") as tmp:
        for index in range(max(1, args.cases)):
            start = time.perf_counter()
            document = experience_runtime.player_html(project(index, args.objects))
            build.append((time.perf_counter() - start) * 1000.0)
            assert "THREE" in document
            if args.render and index == 0:
                start = time.perf_counter()
                result = experience_runtime.render_frame(
                    project(index, args.objects), Path(tmp) / "frame.png")
                render.append((time.perf_counter() - start) * 1000.0)
                if not result.get("ok"):
                    render = []
    def summary(rows):
        if not rows:
            return None
        ordered = sorted(rows)
        return {"n": len(rows), "p50_ms": round(statistics.median(ordered), 2),
                "p95_ms": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 2)}
    print(json.dumps({"ok": True, "task": "H15", "objects": args.objects,
                      "build": summary(build), "first_frame": summary(render)},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
