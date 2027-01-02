# AutoSim integration — resume plan (2026-12-09)

**Status:** complete in research — broker, console seam, provisioner, packaging,
installed runtime, 9.10.87 package, and one real discovery run (V1, val RMSE
1.43e-8) with the viewer and Library hand-off verified. Coding still mirrors the
seam.

## Current measured state

- Installed apps: research **9.10.86**, coding **9.10.69**, supervisor
  **0.1.59**, job-search **0.2.60**, study **1.5.70**.
- Running: research `:8593`, coding `:8765`, job-search `:9182`.
  Supervisor user unit and study web mode are **not running** in the verified
  session; their native windows were opened separately.
- User-level AutoSim: CLI **0.1.1** at `~/.local/bin/autosim`; setup complete
  at `~/.cache/autosim/python` (265 MB); `autosim doctor` **ready**; Pi **1.8.0**
  / DeepSeek Flash; **no AutoSim systemd unit**.
- Source broker: `adverge/autosim_service.py` and
  `scripts/autosim_service.py` in research and coding; task handoff in
  `adverge/autosim_task.py` + `scripts/autosim_task.py`. Research now also has
  `adverge/autosim_client.py`, `gui/backend/autosim_routes.py`, the Program
  discovery card, `scripts/autosim_provision.py`, the pins file and the
  optional unit; 70+ tests across five files.
- System runtime: **not provisioned** (no `/opt/peerforge-autosim`, no
  `/var/lib/peerforge-autosim`); `scripts/autosim_provision.py --check` fails
  and names every piece. The deb ships the unit disabled.
- Final-output link: research auto-links safe `http(s)` URLs; coding canvas
  renders Markdown links. The report link opens AutoSim's viewer in a new
  window; it is not framed.
- Spec: **296,399 lines**, live/archive identical. Test counts: research
  **3497/4**, coding **2240/20**, supervisor **6805/7/28**, job-search
  **3565/10**, study **1417/1** + 109 Vitest + 120 Jest.

## The blocking fork

The installed web services run as the **`peerforge` system user**. Local
AutoSim, its Python environment, Pi config and broker token live under
**`/home/user`**. A GUI button hosted by the installed web service cannot read
the token or the AutoSim runtime. Choose one:

### A. System broker under `peerforge` — recommended for installed apps

- one shared `peerforge-autosim-runtime` package, pinned AutoSim/Pi/Node/Python,
  bubblewrap dependency;
- `peerforge-autosim.service` as `peerforge`;
- token/state `/var/lib/peerforge-autosim`; keys from `/etc/peerforge/secrets.env`;
- app backends call loopback; GUI trigger works for web and native;
- build-time download, no runtime npm/update;
- requires root + package build + install.

### B. User broker under the operator account — only for user-run/native surfaces

- broker/service under `~/.local/state/peerforge-autosim` as the desktop user;
- GUI trigger only in a user-run console or native sidecar;
- system web service cannot call it;
- no root, but does not meet the installed web-app requirement.

Do not add a GUI button that calls a broker the installed service cannot reach.

## Decision (2026-12-09, this session)

**A — the system broker under `peerforge`.** The installed web console is the
product surface and `peerforge` cannot traverse `/home/user` (0750), so B would
ship a button that the installed service can never use.

A is implemented as **provisioning, not vendoring**:

- the console ships the broker (`scripts/autosim_service.py`), the optional unit
  and `scripts/autosim_provision.py --check/--plan/--install/--verify`;
- the provisioner copies *pinned local artifacts* (Node, `@sakana-ai/autosim`,
  Pi, the AutoSim data-plane venv) into `/opt/peerforge-autosim`, records their
  versions and sha256 in `MANIFEST.json`, and refuses a download. This keeps the
  package small and keeps the repository's “ships no installer, fetches
  nothing” rule;
- state and token live in `/var/lib/peerforge-autosim` (0600 `peerforge`);
- the unit is shipped **disabled** and carries
  `ConditionPathExists=/opt/peerforge-autosim/MANIFEST.json`, so it cannot run
  half-provisioned;
- the Pi credential for `peerforge` is an operator act (Pi's `auth.json` under
  `/var/lib/peerforge/.pi`); the provisioner names it as missing rather than
  copying the desktop user's secret.

The root-gated acts (install the package, run `--install` as root, enable the
unit, complete Pi's login for `peerforge`) are recorded in `OPEN_GAPS.md` with
their evidence. Everything up to them is testable without root, and the console
gates the card on the broker being both reachable **and** ready — so a host
without the runtime shows the reason and an operator path, never a dead button.

## Ordered remaining work

1. ~~Choose A or B.~~ **Done: A** (above).
2. **A only: done.** Runtime at `/opt/peerforge-autosim` (READY), broker active,
   key in `/etc/peerforge/secrets.env`, unit enabled; `doctor --agent` is live.
3. **Program Discovery trigger** in research/coding: a form/action taking
   `app`, `dataset`, `iterations`; POST to the broker; show queued/running
   status; never auto-run. **Research: done this session**; coding mirrors it.
   Research also writes a completed run to the Library
   (`POST /api/v3/autosim/handoff`) and opens the viewer in a separate window.
4. **Final-output handoff:** use `scripts/autosim_task.py` as the task writer;
   ensure the report preview and the clickable “Open full AutoSim viewer”
   second layer work in both modals. Research’s link renderer is already in
   place.
5. **Viewer lifecycle:** the broker warms the viewer as soon as the run KB
   exists and keeps it until `DELETE /viewer` or replacement; the console starts
   it per run and can stop it. It cannot be pre-started before a run because
   AutoSim refuses an empty directory.
6. **Post-install QA:** web and native, services/ports, task appearance,
   viewer link, and one explicit Pi/DeepSeek run (budget approval required).
7. **Housekeeping:** update this plan, per-repo OPEN_GAPS, HANDOFF, generated
   guides if a UI surface changes, and commit each repo.

## Safety invariants

- Pi only: `pi:deepseek/deepseek-flash`; no auto-detected harness and no
  second-agent fallback.
- No AutoSim import or candidate execution inside our processes; AutoSim owns
  its evaluator/sandbox.
- No auto-update; pinned version and checksum.
- No search/model call at service startup; explicit request only.
- Token/state private; loopback only; viewer in a separate window, never an
  iframe under the current CSP/`frame-ancestors` policy.
- Bubblewrap is required for the candidate sandbox; refuse rather than fall
  back.

## Files to read first

- `docs/AUTOSIM_SERVICE.md`
- `design/specs/archive/program_artifact_adoption_v1.md`
- `docs/handoffs/HANDOFF.md`
- `docs/OPEN_GAPS.md`
- `adverge/autosim_service.py`, `adverge/autosim_task.py`
- `scripts/autosim_service.py`, `scripts/autosim_task.py`

## Verification

```bash
cd development/code
python3 -m pytest -q tests/test_autosim_service.py tests/test_autosim_task.py
python3 -m pytest -q
python3 scripts/control_plane_manifest.py --check
python3 scripts/harness_purge_audit.py
```

For the installed baseline:

```bash
dpkg-query -W -f='${Package} ${Version}\n' \
  peerforge-adverge peerforge-adverge-coding supervisor-prep \
  peerforge-job-search study-prep
ss -ltnp | grep -E ':(8593|8765|9182|9184|5000|8795)\b'
```
