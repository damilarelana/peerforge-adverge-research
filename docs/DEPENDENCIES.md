# Dependencies and installation contract

This file is the source of truth for what the deb installs, what it expects on the
host, and what is optional. It is deliberately explicit: a missing optional tool
must produce `unavailable`, never a fabricated result.

## Installed by the deb

The package declares:

```
Depends: python3 (>= 3.10), systemd, libwebkit2gtk-4.1-0, libgtk-3-0,
         libjavascriptcoregtk-4.1-0, python3-pil, python3-numpy,
         python3-yaml, ffmpeg, ca-certificates, libxrender1, libxext6,
         libgomp1
Recommends: chromium-browser | chromium
```

`python3-pil`, `python3-numpy`, `python3-yaml` and `ffmpeg` are required for
the final-output image/GIF/MP4 artifacts, YAML configuration and the paper
compiler's deterministic synthetic `scene3d`/`panorama` renders (NumPy for
those two; Pillow for all three `render` generators). `ffprobe` ships with
`ffmpeg`. GTK/WebKit are required for the native window. `systemd` is a hard
dependency because the package ships and enables system units.
`ca-certificates`, `libxrender1`, `libxext6` and `libgomp1` are the small native
libraries the default-enabled pinned SpecDeck scientific runtime needs when provisioned.
The application code, frontend, specs and tests are packaged; no runtime
dependency payload is downloaded during `dpkg`/`apt` install itself. The
default-enabled SpecDeck provision service downloads/verifies its pinned runtime
asynchronously after install (see below).

## Adversarial review gate

The `.deb` installs `/usr/bin/research-adversarial` (`pf-research-adversarial`)
and exposes `research adversarial`, and ships `docs/adversarial_contract.md`.
Critic lanes use the existing provider configuration and stored keys outside the
install tree; no external harness command, `/usr/local` install or manual skill
setup is required. Task review receipts and provider state stay in the existing
user state locations; installed application files remain read-only. Optional
external critic overrides (`--critic lane=COMMAND`) and the portable skill
(`--install-skill`) are not dependencies.

## Required on the host (already expected)

- Ubuntu/Debian Linux with `systemd` (declared in `Depends`; a user-run
  checkout still works without enabling the unit).
- Python 3.10+ at `/usr/bin/python3`; `apt` resolves the declared `Depends`
  (`python3-pil`, `python3-numpy`, `python3-yaml`, `ffmpeg` and GTK/WebKit) in
  the same install transaction.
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

## Toolchains (auto-provisioned by default; manual fallback documented)

`peerforge-research-tools-provision.service` is default-enabled and installs the
pinned runtimes into root-owned read-only `/opt/peerforge-tools` on install or
a later boot, then writes `/usr/local/bin/` wrappers. An offline/failed
download never blocks `dpkg`; the affected capability reports `unavailable`
and retries on the next boot or `sudo systemctl start peerforge-research-tools-provision.service`.

| tool | pinned version / upstream | used for | if unavailable |
|---|---|---|---|
| **Playwright + Chromium** | 1.65.2 / Chromium 159.0.8154.6 (revision 1255); https://pypi.org/project/playwright/1.65.2/ | isolated animated-SVG frame capture/render (G4) | animation renderer returns `unavailable`; SVG itself is still viewable/savable, deterministic pipeline GIF/MP4 still work |
| **Manim Community (`manim`)** | 0.22.1; https://pypi.org/project/manim/0.22.1/ | mathematical explainer MP4 | artifact `unavailable`; deterministic animation path remains |
| **ManimGL (`manimgl`)** | optional, not auto-provisioned | 3Blue1Brown-style scenes | same |
| **Lean 4 / Z3 / cvc5** | Lean 4.36.0 (`lean-4.36.0-linux.tar.zst`, SHA-256 `2b7ab1ed…`); Z3 4.15.4.0; cvc5 1.1.2 (`cvc5-Linux-static.zip`, SHA-256 `cf291aef…`) | local conjecture proof/refutation checks | proof adapter returns `unavailable`; status contract still works |
| **openpyxl** | not required (custom OOXML writer) | no effect |
| **LibreOffice** | not required | no effect |
| **SpecDeck (default-enabled auto-provisioned service)** | experimental spectra/molecule evidence workspace and stdio MCP/warm loopback service; reports stay in user data | `peerforge-specdeck-provision.service` downloads the pinned plugin/Node/science runtime when network is available; `peerforge-specdeck.service` keeps a warm MCP child. Offline/failed provisioning is reported as unavailable by `GET /api/v3/specdeck/status`, the Connections card and `peerforge specdeck`; the console, research runs and literature provenance work unchanged. See `docs/SPEC_DECK_SERVICE.md`. |
| **AutoSim (default-enabled auto-provisioned service)** | local program-discovery cohort and KB viewer | `peerforge-autosim-provision.service` downloads pinned Node, npm packages and the Python data plane, then seals `/opt/peerforge-autosim`; `peerforge-autosim.service` is enabled by default. `docs/AUTOSIM_SERVICE.md`. |
| **Rocq4All (default-enabled auto-provisioned service)** | fail-closed proof kernel for exported Lean/Rocq artifacts | `peerforge-rocq4all-provision.service` builds the pinned opam/Rocq4All checker into `/opt/rocq4all`; `peerforge-rocq4all.service` is enabled by default. `docs/ROCQ4ALL_SERVICE.md`. |

The `.deb` does not bundle the large Playwright/Chromium, Manim, Lean, Z3 or
cvc5 payloads; its root provisioner downloads pinned releases and verifies
checksums into `/opt/peerforge-tools`. The core console/API/artifact workflow
does not require them synchronously: the app detects them and reports
`unavailable` while provisioning is absent or offline. The exact upstream links
and manual fallback commands are in `docs/installation.md#manual-fallback-optional`.

SpecDeck, AutoSim and Rocq4All are default-enabled services that auto-provision
rather than bundle their large runtimes. The `.deb` ships the provisioners and
systemd units; `postinst` enables them and starts provisioning asynchronously,
so `dpkg`/`apt` never blocks on a download and an offline install still
succeeds. The pinned runtimes live under root-owned read-only `/opt/specdeck`,
`/opt/peerforge-autosim` and `/opt/rocq4all`; service state lives under
`/var/lib/peerforge-*` and user reports stay under the user's data root. A
failed/offline download leaves the runtime's manifest absent and retries on a
later boot or `systemctl start <name>-provision.service`. Direct commands
remain available for any harness. See the three service docs.

### Provisioning-vs-bundling review (2026-12-26)

The package uses the Ollama pattern for optional large runtimes: ship a pinned
provisioner and a service lifecycle, not the runtime payload. Review of the
other optional tools found:

| tool | current model | decision / why |
|---|---|---|
| SpecDeck | default-enabled pinned auto-provision + warm loopback service | adopted: checksummed archive/Node, upstream locked science runtime, service state outside the app tree |
| AutoSim | default-enabled auto-provision + warm broker | adopted: pinned Node/npm/Python download, checksum verification, sealed manifest; Pi credential remains operator/provider configuration |
| vLLM (job/study/supervisor) | default-enabled auto-provision + user unit with GPU/port guard | adopted: private venv/model cache on first start; job-search unit wins shared port 8000, study/supervisor units skip when a higher-priority unit exists |
| Rocq4All | default-enabled auto-provision + warm checker service | adopted: pinned opam/source build with local compatibility patch, sealed checker manifest |
| Ollama | vendor-managed shared service, detected by the app | keep external: vendor service owns its models, permissions and updates |
| Playwright/Chromium, Manim, Lean/Z3/cvc5 | default-enabled pinned auto-provision into `/opt/peerforge-tools` + systemd oneshot; manual fallback documented | adopted: versions/URLs/SHA-256 pinned, root-owned read-only runtime, no bundled payload; absence remains a named `unavailable` state and retries |
| Glance | non-commercial weights; never auto-downloaded | keep uninstalled: licence and >8 GB requirement; no automatic acquisition |

No other optional dependency was changed in this pass. The common rule is:
auto-provision only when the pin, checksum and non-interactive setup are
reproducible and the runtime fits a small package; otherwise keep an explicit
operator provisioner and fail closed with a named reason.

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
