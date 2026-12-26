#!/usr/bin/env python3
"""G8: labelled rendered-frame benchmark with the local Ollama vision model.

Builds an explicitly synthetic 20-frame set (red circle = yes, blue square = no),
asks the fixed artifact question through the real Ollama backend, and reports
accuracy/coverage/Brier/ECE with the sample hash and caveat. It refuses to invent
a result when Ollama or the model is unavailable.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from PIL import Image, ImageDraw

from adverge.decision import bakeoff
from adverge.decision.backends import OllamaTypedBackend

SUBJECT = "a red circle"
N_PER_CLASS = 10


def load_cases(path: str) -> tuple[str, list[dict]]:
    """Load an explicit-label manifest: ``{subject, cases:[{image,expected}]}``.

    The manifest is operator data. This harness never guesses a label, and it
    refuses a case whose image is missing or whose label is not yes/no.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("cannot read labels manifest: %s" % exc) from exc
    if not isinstance(data, dict):
        raise ValueError("labels manifest must be an object")
    subject = str(data.get("subject") or "").strip()
    if not subject:
        raise ValueError("labels manifest needs a subject")
    cases = []
    for index, row in enumerate(data.get("cases") or []):
        if not isinstance(row, dict):
            raise ValueError("case %d is not an object" % index)
        image = Path(str(row.get("image") or ""))
        expected = str(row.get("expected") or "").lower()
        if not image.is_file():
            raise ValueError("case %d image does not exist: %s" % (index, image))
        if expected not in ("yes", "no"):
            raise ValueError("case %d needs expected yes/no" % index)
        cases.append({"image": str(image), "expected": expected})
    if not cases:
        raise ValueError("labels manifest has no cases")
    return subject, cases


def _frame(path: Path, red_circle: bool) -> None:
    image = Image.new("RGB", (256, 256), "white")
    draw = ImageDraw.Draw(image)
    if red_circle:
        draw.ellipse((64, 64, 192, 192), fill=(220, 20, 20))
    else:
        draw.rectangle((64, 64, 192, 192), fill=(20, 60, 220))
    image.save(path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", default="",
                        help="explicit-label manifest {subject,cases:[{image,expected}]}")
    parser.add_argument("--subject", default="", help="override the manifest subject")
    args = parser.parse_args(argv)
    backend = OllamaTypedBackend()
    status = backend.available()
    if not status.get("ok"):
        print(json.dumps({"ok": False, "reason": status.get("reason"),
                          "repo": "research", "task": "G8"}, sort_keys=True))
        return 2
    with tempfile.TemporaryDirectory(prefix="g8-frames-") as tmp:
        if args.labels:
            subject, cases = load_cases(args.labels)
            subject = args.subject or subject
            label_source = "explicit labels manifest from the operator"
            n_per_class = None
        else:
            root = Path(tmp)
            subject = args.subject or SUBJECT
            cases = []
            for index in range(N_PER_CLASS):
                yes = root / ("yes-%02d.png" % index)
                no = root / ("no-%02d.png" % index)
                _frame(yes, True)
                _frame(no, False)
                cases.append({"image": str(yes), "expected": "yes"})
                cases.append({"image": str(no), "expected": "no"})
            label_source = "explicit synthetic rendered frames"
            n_per_class = N_PER_CLASS
        report = bakeoff.run(backend, cases, subject=subject,
                             min_confidence=0.0)
        report.update({"ok": bool(report.get("ok")), "task": "G8" if not args.labels else "G2/G3",
                       "repo": "research", "subject": subject,
                       "labels": label_source,
                       "n_per_class": n_per_class})
        print(json.dumps(report, sort_keys=True))
        return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
