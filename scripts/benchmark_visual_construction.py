#!/usr/bin/env python3
"""Construction-labelled visual/motion benchmark (G2/G3, Q9/Q19).

The register's remaining visual gap was a *human-labelled* set. That needs an
operator who does not exist in this project, so the label is taken from the
construction instead: the renderer emits geometry we can measure exactly, and the
vision corpus is generated with its answers known by construction. Nothing here
claims aesthetic or identity judgement — a human question stays a human question
— and the report says so.

What is measured:

  structural   scene contract, groups, labels, motion elements, loop, no external
  geometry     wheel count/radius/baseline, crank inside the wheelbase on the
               baseline, leg endpoint on the pedal, gear durations coherent
  motion       rendered frames: loop seam (first vs last) and subject-palette
               stability, plus the MP4's own decode/duration/frame metadata
  vision       N balanced yes/no frames where the answer is true by construction
               (a red circle among same-colour distractors), scored by the shared
               bake-off into accuracy / Brier / ECE

`ok` is the deterministic half only. The vision block is reported as a
measurement with its own `ok`, and the model remains advisory: a wrong answer is
information about a fallback backend, never authority over an artifact.

    python3 scripts/benchmark_visual_construction.py [--cases 40] [--json]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from PIL import Image, ImageDraw

from adverge import animation, animation_benchmark, animation_render
from adverge.decision import bakeoff
from adverge.decision.backends import OllamaTypedBackend
from adverge.retrieval import media_qa

SCENE = {
    "title": "Penguin riding a bicycle",
    "description": "A penguin pedals a bicycle along a snowy path.",
    "duration_seconds": 2, "loop": True, "frame_rate": 12,
    "aspect_ratio": "16:9", "resolution": "640x420",
    "subjects": [{"id": "penguin", "actions": ["pedal"]},
                 {"id": "bicycle", "actions": ["wheels_rotate"]}],
    "motion_requirements": ["legs_coordinate_with_crank_rotation",
                            "wheels_rotate_with_forward_motion"],
    "output": {"formats": ["svg", "mp4", "gif"]},
}

PALETTE = {
    "red": (220, 40, 40),
    "blue": (40, 80, 220),
    "green": (40, 170, 80),
    "purple": (140, 60, 190),
}


def _vision_frame(path: Path, *, target: bool, seed: int) -> None:
    """One frame whose answer is true by construction.

    The target is a red **circle**. The negative class deliberately contains red
    *squares* and *triangles* among same-colour distractors, so colour alone is
    not the answer: the question "is a red circle visibly present?" needs the
    shape. This is a construction label, not a human opinion.
    """
    rng = random.Random(seed)
    image = Image.new("RGB", (320, 320), (250, 250, 252))
    draw = ImageDraw.Draw(image)
    for _ in range(rng.randint(2, 4)):
        colour = PALETTE[rng.choice([name for name in PALETTE if name != "red"])]
        size = rng.randint(24, 60)
        x = rng.randint(0, 320 - size)
        y = rng.randint(0, 320 - size)
        if rng.random() < 0.5:
            draw.rectangle((x, y, x + size, y + size), fill=colour)
        else:
            draw.polygon([(x + size // 2, y), (x, y + size),
                          (x + size, y + size)], fill=colour)
    shape = "circle" if target else rng.choice(("square", "triangle"))
    size = rng.randint(40, 90)
    x = rng.randint(0, 320 - size)
    y = rng.randint(0, 320 - size)
    box = (x, y, x + size, y + size)
    if shape == "circle":
        draw.ellipse(box, fill=PALETTE["red"], outline=(90, 0, 0), width=3)
    elif shape == "square":
        draw.rectangle(box, fill=PALETTE["red"], outline=(90, 0, 0), width=3)
    else:
        draw.polygon([(x + size // 2, y), (x, y + size),
                      (x + size, y + size)], fill=PALETTE["red"])
    image.save(path)


def run(cases: int = 40, root: Path | None = None) -> dict:
    folder = Path(root or tempfile.mkdtemp(prefix="pf-visual-construction-"))
    folder.mkdir(parents=True, exist_ok=True)
    static = animation.render_svg(SCENE, animated=False)
    animated = animation.render_svg(SCENE, animated=True)

    structural = {
        "static": animation_benchmark.structural_check(SCENE, animated=False, svg=static),
        "animated": animation_benchmark.structural_check(SCENE, animated=True, svg=animated),
    }
    geometry = animation_benchmark.geometry_check(animated, animated=True)
    geometry_static = animation_benchmark.geometry_check(static, animated=False)

    rendered = animation_render.render(
        animated, folder / "render", frames=int(SCENE["duration_seconds"] * 12) + 1,
        fps=12, make_mp4=True)
    motion: dict = {"status": rendered.get("status")}
    if rendered.get("ok"):
        from PIL import Image

        frames = [Image.open(path) for path in rendered.get("frames") or []]
        motion = {"status": "rendered", **animation_benchmark.frame_motion(frames)}
        motion["video"] = media_qa.inspect_file(rendered.get("mp4") or "", mime="video/mp4")
        motion["gif"] = media_qa.inspect_file(rendered.get("gif") or "", mime="image/gif")
        motion["metadata"] = rendered.get("metadata")
    else:
        motion["reason"] = rendered.get("reason")

    # Vision calibration on a construction-labelled set (Q9/Q19). The backend is
    # optional: an absent engine is `unavailable`, never a zero score.
    cases = max(4, int(cases))
    half = cases // 2
    labelled = []
    for index in range(half):
        yes = folder / ("yes-%03d.png" % index)
        no = folder / ("no-%03d.png" % index)
        _vision_frame(yes, target=True, seed=1000 + index)
        _vision_frame(no, target=False, seed=2000 + index)
        labelled.append({"image": str(yes), "expected": "yes"})
        labelled.append({"image": str(no), "expected": "no"})
    backend = OllamaTypedBackend()
    status = backend.available()
    if status.get("ok"):
        vision = bakeoff.run(backend, labelled, subject="a red circle",
                             min_confidence=0.0)
        vision.update({"labels": "construction (target = red circle; negatives include red squares/triangles)",
                       "advisory": True, "authorized_action": False,
                       "caveat": "construction-labelled, in-distribution; not a human aesthetic judgement"})
    else:
        vision = {"ok": False, "unavailable": True,
                  "reason": status.get("reason") or "backend_unavailable",
                  "cases": len(labelled), "advisory": True}

    deterministic_ok = bool(
        structural["static"].get("ok") and structural["animated"].get("ok")
        and geometry.get("ok") and geometry_static.get("ok")
        and (motion.get("ok") if motion.get("status") == "rendered" else False))
    return {
        "ok": deterministic_ok,
        "task": "G2/G3 + Q9/Q19 (construction-labelled)",
        "labels": "construction; no human annotation",
        "structural": structural,
        "geometry": geometry,
        "geometry_static": geometry_static,
        "motion": motion,
        "vision": vision,
        "caveat": ("deterministic checks are the gate; the vision block measures an "
                   "advisory fallback and never authorizes an artifact. Identity and "
                   "aesthetic judgement are not claimed."),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=40,
                        help="vision frames (balanced yes/no); default 40")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = run(args.cases)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
    else:
        s = report["structural"]
        g = report["geometry"]
        m = report["motion"]
        v = report["vision"]
        print("structural static : %s %s" % (s["static"].get("ok"), s["static"].get("errors")))
        print("structural animated: %s %s" % (s["animated"].get("ok"), s["animated"].get("errors")))
        print("geometry          : %s wheels=%d pedal_distance=%s errors=%s"
              % (g.get("ok"), len(g.get("wheels") or []), g.get("pedal_distance"),
                 g.get("errors")))
        if m.get("status") == "rendered":
            print("motion            : %s seam=%s identity=%s"
                  % (m.get("ok"), m.get("loop_seam"), m.get("identity")))
        else:
            print("motion            : %s (%s)" % (m.get("status"), m.get("reason")))
        if v.get("ok"):
            print("vision            : accuracy=%s brier=%s ece=%s n=%s (advisory)"
                  % (v.get("accuracy"), (v.get("thresholds") or [{}])[0].get("brier"),
                     (v.get("thresholds") or [{}])[0].get("ece"), v.get("scored")))
        else:
            print("vision            : unavailable (%s)" % v.get("reason"))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
