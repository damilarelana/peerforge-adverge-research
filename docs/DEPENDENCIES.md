# Dependencies and installation contract

This file is the source of truth for what the deb installs, what it expects on the
host, and what is optional. It is deliberately explicit: a missing optional tool
must produce `unavailable`, never a fabricated result.

## Installed by the deb

The package declares:

```
Depends: python3 (>= 3.10), libwebkit2gtk-4.1-0, libgtk-3-0,
         libjavascriptcoregtk-4.1-0, python3-pil, python3-numpy, ffmpeg
Recommends: python3-yaml, chromium-browser | chromium
```

`python3-pil`, `python3-numpy` and `ffmpeg` are required for the final-output
image/GIF/MP4 artifacts and the paper compiler's deterministic synthetic
`scene3d`/`panorama` renders (NumPy for those two; Pillow for all three
`render` generators). `ffprobe` ships with `ffmpeg`. GTK/WebKit are required
for the native window. The application code, frontend, specs and tests are
packaged; nothing is downloaded from the network at install time.

## Required on the host (already expected)

- Ubuntu/Debian Linux with systemd (or a user-run checkout).
- Python 3.10+ at `/usr/bin/python3`.
-- `python3-pil` (Pillow), `python3-numpy` and `ffmpeg`/`ffprobe`.
- Outbound network for the research sources (arXiv/OpenAlex/PubMed/etc.) when a
  live research run is requested. Offline use still starts and serves the
  console; adapters report their own `unavailable` verdicts.
- A user-writable home/downloads directory for saved artifacts.

Check:

```bash
/usr/bin/python3 -c "import PIL, numpy; print(PIL.__version__, numpy.__version__)"
command -v ffmpeg ffprobe
python3 --version
```

## Optional tools (detected, never auto-installed)

| tool | used for | if missing |
|---|---|---|
| **Playwright + Chromium** | isolated animated-SVG frame capture/render (G4) | animation renderer returns `unavailable`; SVG itself is still viewable/savable, deterministic pipeline GIF/MP4 still work |
| **Manim Community (`manim`)** | mathematical explainer MP4 | artifact `unavailable`; deterministic animation path remains |
| **ManimGL (`manimgl`)** | 3Blue1Brown-style scenes | same |
| **Lean 4 / Z3 / cvc5** | local conjecture proof/refutation checks | proof adapter returns `unavailable`; status contract still works |
| **openpyxl** | not required (custom OOXML writer) | no effect |
| **LibreOffice** | not required | no effect |

The deb does **not** bundle or auto-install Playwright browsers, Manim, Lean,
Z3 or cvc5. They are large or need external toolchains. Install them only for
the features you need:

```bash
# optional animation renderer (user-level; may need a venv on PEP-668 hosts)
python3 -m pip install --user playwright
python3 -m playwright install chromium

# optional Manim Community (separate venv recommended)
python3 -m venv ~/.local/share/manim-community/venv
~/.local/share/manim-community/venv/bin/pip install manim

# optional proof tools (distribution packages where available)
# lean4: https://lean-lang.org/  z3/cvc5: distribution or upstream installers
```

### Verified on the current host (2026-11-30)

`python3 scripts/check_optional_tools.py` reports the developer runtime. The
installed service was additionally provisioned system-wide:

| tool | user runtime | installed service (`peerforge`) |
|---|---|---|
| Playwright Python | present | **present** at `/usr/local/lib/python3.12/dist-packages` |
| Playwright Chromium | `~/.cache/ms-playwright` | **present** at `/opt/peerforge-research-playwright` (1255) |
| Manim Community | `/home/user/.local/bin/manim` | `/usr/local/bin/manim` |
| ManimGL | user wrapper | not on service PATH |
| Z3 | user PATH | `/usr/bin/z3` 4.8.12 |
| cvc5 | user PATH | `/usr/bin/cvc5` 1.1.2 |
| Lean 4 | `/home/user/.elan/bin/lean` | **installed** `/usr/local/bin/lean` 4.36 |
| ffmpeg/ffprobe | present | present |

The service has a drop-in:

```
/etc/systemd/system/peerforge-adverge-research.service.d/playwright.conf
Environment=PLAYWRIGHT_BROWSERS_PATH=/opt/peerforge-research-playwright
```

This system-wide Playwright/Chromium installation is an **operator/deployment
step**, not part of the deb payload. With it, the installed service's animation
renderer returns `available` and was verified to render 3 frames + GIF + MP4 as
the `peerforge` user. Without it, the renderer reports `unavailable` while SVG
viewing/saving and the deterministic pipeline animations still work.

Lean 4 is now installed system-wide at `/opt/peerforge-research-lean` and is visible to
the service. Proof checking no longer reports `unavailable` for Lean.

## What the tests use

The test suite uses the standard library plus Pillow/NumPy/ffmpeg for artifact
and paper-figure tests.
Animation renderer tests skip/return `unavailable` when Playwright/Chromium is
absent. No test downloads a model or a provider video.

## Optional local typed-decision model — Glance (evaluated, not installed)

Glance 2.0 is an optional **perceptual** decision model, not a general router.
Use only for rendered-image QA (presence/labels/motion) where a deterministic
check cannot decide; never for routing, security, AC, matching, proof or code
correctness.

- Weights: `Vision-Decision/Glance-4B-preview`, **CC BY-NC 4.0** (non-commercial);
  base `Qwen/Qwen3.5-4B` Apache-2.0. Not bundled, not downloaded by this app.
- Size: base ~9 GB + Glance adapter/heads ~537 MB.
- This host's RTX 2070 has **8 GB**, below the documented bf16 path; CPU fallback is
  ~5.7 s/image, ~1.4 s/text. `Glance.tiny()` is a random test model and is not a
  fallback. `flash-linear-attention` is a CUDA kernel for speed/activations, not a
  weight-memory fix; it does not make the ~9 GB base fit an 8 GB card.
- Installation is an explicit operator action:

```bash
# only after confirming non-commercial use and adequate GPU memory
pip install "glance @ git+https://github.com/Vision-Decision/Glance"
python3 -c 'from glance import Glance; Glance.from_pretrained("Vision-Decision/Glance-4B-preview")'
```

No request is made by the research service to a Glance model; absent install or
weights means the optional visual-QA path is simply unavailable.
