# Animation and SVG support — research

Policy: **P0 — primary: scene/SVG/renderer/project/viewer**.

## Contract

- The artifact contract is the shared `adverge/output_manifest.py`.
- **Static SVG** is the default visual artifact: inline status/figure, viewer,
  Download/Save. It must not require a runtime video stack.
- **Animated SVG** is optional and must be labelled as animation; it is source
  SVG with SMIL, not a provider video.
- A provider video/GIF is a separate path; its absence is a typed `unavailable`,
  never a substitute for the SVG.
- No new required dependency is introduced by this policy.

## What exists in this repo

- run/result status figure manifest and tests (the artifact slice);
- static SVG rendering is available; animated SVG/rendering is **not** enabled
  here unless this repo's handoff task explicitly says P0.
- Renderer dependencies (Playwright/Chromium, ffmpeg, Manim) are default-enabled and are
  documented in `docs/DEPENDENCIES.md`.

## 3D experience player and deterministic simulation

Tasks with a recorded `experience.json` can emit a self-contained Three.js
player (`adverge/experience_runtime.py`). When the project carries
`behaviour.simulation` with the required contract, `compile_scene` embeds the
bounded fixed-step frames produced by `adverge/experience_model.simulate`:
gravity (scalar or 3-vector), ground height, restitution, per-step damping,
timestep, seed and frame stride are recorded in the scene. Playback and
Presentation interpolate those frames; static objects keep their recorded
positions. This is a deterministic contract-driven playback model, not a
general rigid-body physics engine.

## Acceptance

A sibling animation change must keep: manifest validation, one focus viewer,
per-artifact Save, no source injection, and no silent provider call. Tests must
cover the artifact row and the missing-tool path.
