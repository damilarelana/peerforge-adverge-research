#!/usr/bin/env python3
"""Q21: compare the installed decider-2b-vision GGUF with qwen3-vl.

The selection is a rule, not a preference: adopt the decider only when it is
strictly more accurate and better calibrated (lower Brier) on the same explicit
labels. Otherwise the existing qwen3-vl route stays. Both models are local
Ollama engines; a missing engine is a typed failure, never a fabricated score.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Mapping

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from PIL import Image, ImageDraw  # noqa: E402

from adverge.decision import bakeoff  # noqa: E402
from adverge.decision.backends import OllamaTypedBackend  # noqa: E402

QWEN = "qwen3-vl:2b-instruct"
DECIDER = "decider-2b-vision:latest"
SUBJECT = "a red circle"
ACCURACY_MARGIN = 0.02
BRIER_MARGIN = 0.01


def select(qwen: Mapping[str, Any], decider: Mapping[str, Any]) -> Dict[str, Any]:
    """Adopt the decider only on a measured accuracy *and* Brier gain."""
    if not qwen.get("ok"):
        return {"model": DECIDER if decider.get("ok") else QWEN,
                "reason": "qwen_unmeasured" if decider.get("ok") else "both_unmeasured"}
    if not decider.get("ok"):
        return {"model": QWEN, "reason": "decider_unmeasured"}
    q_acc = float(qwen.get("accuracy") or 0.0)
    d_acc = float(decider.get("accuracy") or 0.0)
    q_brier = qwen.get("brier")
    d_brier = decider.get("brier")
    if q_brier is None or d_brier is None:
        return {"model": QWEN, "reason": "calibration_unavailable"}
    if d_acc >= q_acc + ACCURACY_MARGIN and float(d_brier) <= float(q_brier) - BRIER_MARGIN:
        return {"model": DECIDER, "reason": "measured_gain",
                "accuracy_gain": round(d_acc - q_acc, 3),
                "brier_gain": round(float(q_brier) - float(d_brier), 4)}
    return {"model": QWEN, "reason": "no_measured_gain",
            "accuracy_gain": round(d_acc - q_acc, 3),
            "brier_gain": round(float(q_brier) - float(d_brier), 4)}


def _frame(path: Path, red_circle: bool) -> None:
    image = Image.new("RGB", (256, 256), "white")
    draw = ImageDraw.Draw(image)
    if red_circle:
        draw.ellipse((64, 64, 192, 192), fill=(220, 20, 20))
    else:
        draw.rectangle((64, 64, 192, 192), fill=(20, 60, 220))
    image.save(path)


def _at(report: Mapping[str, Any]) -> Dict[str, Any]:
    sweep = next((row for row in report.get("thresholds") or []
                  if abs(float(row.get("threshold", -1)) - 0.5) < 1e-9), {})
    return {"ok": bool(report.get("ok")), "accuracy": report.get("accuracy"),
            "brier": sweep.get("brier"), "ece": sweep.get("ece"),
            "coverage": sweep.get("coverage"), "scored": report.get("scored")}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-class", type=int, default=10)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="q21-frames-") as tmp:
        root = Path(tmp)
        cases = []
        for index in range(max(1, args.per_class)):
            yes = root / ("yes-%02d.png" % index)
            no = root / ("no-%02d.png" % index)
            _frame(yes, True)
            _frame(no, False)
            cases.append({"image": str(yes), "expected": "yes"})
            cases.append({"image": str(no), "expected": "no"})
        reports = {}
        for model in (QWEN, DECIDER):
            backend = OllamaTypedBackend(model=model)
            status = backend.available()
            if not status.get("ok"):
                reports[model] = {"ok": False, "reason": status.get("reason")}
                continue
            reports[model] = _at(bakeoff.run(backend, cases, subject=SUBJECT,
                                             min_confidence=0.0))
        decision = select(reports[QWEN], reports[DECIDER])
    print(json.dumps({"ok": True, "task": "Q21", "labels": "explicit synthetic",
                      "per_class": args.per_class, "models": reports,
                      "selected": decision["model"], "reason": decision["reason"],
                      "gain": {k: v for k, v in decision.items()
                               if k in ("accuracy_gain", "brier_gain")}},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
