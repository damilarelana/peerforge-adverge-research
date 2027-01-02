<!-- /peerforge-adverge-research/docs/installation.md -->
# Installation

## System requirements

The `.deb` targets **Debian/Ubuntu amd64 with systemd**. A clean end-user machine
does not need access to a developer checkout, virtualenv, `/home` data or
pre-existing service state. `apt` resolves the declared OS dependencies in one
transaction; no manual `pip`/`npm` setup is required.

The package installs default-enabled systemd provisioners. If a pinned runtime
is absent, they download and verify it asynchronously into root-owned read-only
`/opt/` paths and create `/usr/local/bin/` wrappers. Provisioning is idempotent,
serialized and offline-safe: a failed download never fails `dpkg`; the affected
feature reports `unavailable` and retries on the next boot or with:

```sh
sudo systemctl start peerforge-research-tools-provision.service
python3 /usr/lib/peerforge/scripts/toolchain_provision.py --check \
  --tools playwright,manim,lean,z3,cvc5
```

| Tool | Pinned version | Upstream link / pin | Auto-provision destination |
| --- | --- | --- | --- |
| Playwright + Chromium | Playwright 1.65.2; Chromium 159.0.8154.6 (revision 1255) | https://pypi.org/project/playwright/1.65.2/ ; https://cdn.playwright.dev/builds/cft/159.0.8154.6/linux64/chrome-linux64.zip | `/opt/peerforge-tools/playwright`, `/opt/peerforge-tools/playwright-browsers` |
| Manim Community | 0.22.1 | https://pypi.org/project/manim/0.22.1/ | `/opt/peerforge-tools/manim` |
| Lean 4 + Lake | 4.36.0 | https://github.com/leanprover/lean4/releases/tag/v4.36.0 (`lean-4.36.0-linux.tar.zst`, SHA-256 `2b7ab1ed…`) | `/opt/peerforge-tools/lean` |
| Z3 | 4.15.4.0 | https://github.com/Z3Prover/z3/releases/tag/z3-4.15.4 (`z3_solver-4.15.4.0-…whl`, SHA-256 `7e103a6f…`) | `/opt/peerforge-tools/z3/bin/z3` |
| cvc5 | 1.1.2 | https://github.com/cvc5/cvc5/releases/tag/cvc5-1.1.2 (`cvc5-Linux-static.zip`, SHA-256 `cf291aef…`) | `/opt/peerforge-tools/cvc5/bin/cvc5` |

### Manual fallback (not required)

If you prefer to install a tool yourself, populate the same pinned path before
starting the provisioner; the provisioner verifies the version and skips the
download. These commands assume a root install (the normal `.deb` path):

```sh
# Playwright 1.65.2 + Chromium 1255
sudo /usr/bin/python3 -m venv /opt/peerforge-tools/playwright
sudo /opt/peerforge-tools/playwright/bin/pip install \
  playwright==1.65.2 greenlet==3.5.6 pyee==14.0.0 typing-extensions==4.16.0
sudo env PLAYWRIGHT_BROWSERS_PATH=/opt/peerforge-tools/playwright-browsers \
  /opt/peerforge-tools/playwright/bin/playwright install chromium
sudo sh -c 'echo /opt/peerforge-tools/playwright/lib/python3.12/site-packages \
  > /usr/local/lib/python3.12/dist-packages/peerforge_playwright.pth'
sudo ln -sf /opt/peerforge-tools/playwright/bin/playwright /usr/local/bin/playwright

# Manim 0.22.1
sudo /usr/bin/python3 -m venv /opt/peerforge-tools/manim
sudo /opt/peerforge-tools/manim/bin/pip install manim==0.22.1
sudo ln -sf /opt/peerforge-tools/manim/bin/manim /usr/local/bin/manim

# Lean 4.36.0 + Lake
curl -L -o /tmp/lean.tar.zst \
  https://github.com/leanprover/lean4/releases/download/v4.36.0/lean-4.36.0-linux.tar.zst
echo '2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb  /tmp/lean.tar.zst' | sha256sum -c -
sudo mkdir -p /opt/peerforge-tools/lean
sudo tar --zstd -xf /tmp/lean.tar.zst -C /opt/peerforge-tools/lean --strip-components=1
sudo ln -sf /opt/peerforge-tools/lean/bin/lean /usr/local/bin/lean
sudo ln -sf /opt/peerforge-tools/lean/bin/lake /usr/local/bin/lake

# Z3 4.15.4.0
curl -L -o /tmp/z3.whl \
  https://github.com/Z3Prover/z3/releases/download/z3-4.15.4/z3_solver-4.15.4.0-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
echo '7e103a6f203f505b8b8b8e5c931cc407c95b61556512d4921c1ddc0b3f41b08e  /tmp/z3.whl' | sha256sum -c -
sudo mkdir -p /opt/peerforge-tools/z3/bin
sudo unzip -p /tmp/z3.whl 'z3_solver-*.data/data/bin/z3' > /opt/peerforge-tools/z3/bin/z3
sudo chmod 755 /opt/peerforge-tools/z3/bin/z3
sudo ln -sf /opt/peerforge-tools/z3/bin/z3 /usr/local/bin/z3

# cvc5 1.1.2
curl -L -o /tmp/cvc5.zip \
  https://github.com/cvc5/cvc5/releases/download/cvc5-1.1.2/cvc5-Linux-static.zip
echo 'cf291aef67da8eaa8d425a51f67f3f72f36db8b1040655dc799b64e3d69e6086  /tmp/cvc5.zip' | sha256sum -c -
sudo mkdir -p /opt/peerforge-tools/cvc5/bin
sudo unzip -p /tmp/cvc5.zip '*/bin/cvc5' > /opt/peerforge-tools/cvc5/bin/cvc5
sudo chmod 755 /opt/peerforge-tools/cvc5/bin/cvc5
sudo ln -sf /opt/peerforge-tools/cvc5/bin/cvc5 /usr/local/bin/cvc5
```

Manim text/LaTeX scenes additionally need a LaTeX installation (for example
`texlive-latex-base`); that remains an optional system package. The end user
must supply their own provider API keys/Ollama endpoint; no credential is
bundled. Playwright/Chromium, Manim, Lean/Z3/cvc5 and the SpecDeck/AutoSim/
Rocq4All services work without any developer-machine access. Offline hosts
stay in a named `unavailable` state until provisioning succeeds. Clean-VM
installation is the reference deployment validation target.

### Data locations

| What | Where |
| --- | --- |
| installed application | `/usr/lib/peerforge` (read-only) |
| service state | `/var/lib/peerforge` |
| user run state | `$XDG_STATE_HOME/peerforge/adverge-research` (default `~/.local/state/peerforge/adverge-research`) |
| auto-provisioned tool runtimes | `/opt/peerforge-tools`, `/opt/specdeck`, `/opt/peerforge-autosim`, `/opt/rocq4all` (root-owned, read-only) |
| provider secrets | `~/.config/peerforge/secrets.env` (0600) or `/etc/peerforge/secrets.env` |

## Packaged install (Debian)

Ordered, idempotent, resumable installation via `adverge/cli/install.py`.

## Packaged install (Debian)

Build with `scripts/build_deb.sh`, then install the result with the repository
installer:

```sh
./install.sh
```

`install.sh` builds the package if needed, copies it to a world-readable
temporary directory, installs it with apt (or dpkg), enables and restarts the
namespaced unit, and prints the unit's status.

If you install by hand, copy the `.deb` somewhere `_apt` can read before using
apt:

```sh
cp build/peerforge-adverge_<version>_amd64.deb /tmp/
sudo apt install /tmp/peerforge-adverge_<version>_amd64.deb
sudo systemctl restart peerforge-adverge-research.service
```

### `N: Download is performed unsandboxed as root ... Permission denied`

This line is a warning, not an install failure. Apt's local-file helper runs as
the unprivileged `_apt` user. If the `.deb` sits under a directory that user
cannot traverse — a home directory under `/media` with a `700` subdirectory is
the common case — apt falls back to copying as root and continues. The package
is installed normally.

`./install.sh` avoids the warning by copying the package to `/var/tmp` (or
`/tmp`) first. Do not loosen permissions on `/media`, your home directory, or
`Data` just to silence it.

The systemd unit is namespaced to this engine. If an older install used
`peerforge-adverge.service`, the upgrade stops and disables that unit and starts
`peerforge-adverge-research.service`; both names are never enabled together.

The install tree under `/usr/lib/peerforge` is read-only under
`ProtectSystem=strict`. Writes therefore go to the service state directory:

| What | Where |
| --- | --- |
| configuration the UI can edit | `/var/lib/peerforge/config.json` (seeded from the packaged default; upgraded in place on later launches) |
| provider write receipts | `/var/lib/peerforge/config_writes.jsonl` |
| curated sources, tasks, workspace | `/var/lib/peerforge/` |

`ADVERGE_CONFIG`, `ADVERGE_CONFIG_LEDGER` and `ADVERGE_STATE_DIR` override
these paths; the `/usr/bin/peerforge` wrapper sets them for every invocation.
A source checkout keeps using `adverge/config.json` and is not redirected.
On upgrade, the wrapper runs `adverge.config.bootstrap` to fill missing keys
from the installed default and repair legacy automatic retrieval defaults
(including old disabled/null DeepSeek breadth blocks even when
`query_understanding` already exists) while preserving operator edits; the
first change keeps `config.json.bak`.
`postinst` restarts an already-active `peerforge-adverge-research.service` so
the new code and config take effect immediately. The wrapper also sets
`ADVERGE_TASKS_DIR="$STATE/tasks"` so a CLI run that cannot reach the console
still writes to a persistent state root rather than the current directory, and
sets `PEERFORGE_CONSOLE_URL=http://127.0.0.1:8593` so an installed CLI run is
submitted to the active console; the UI and CLI then share one task store.

## Commands

- `python3 adverge/cli/install.py --mode all --yes` — full install, non-interactive
- `python3 adverge/cli/install.py --mode minimal --yes` — spec-tools, observability, docs, testing, packaging only
- `python3 adverge/cli/install.py --mode headless --yes` — everything except the GUI bundle
- `python3 adverge/cli/install.py --mode all` — interactive confirmation before starting
- `python3 adverge/cli/install.py --mode all --yes --force` — re-run even completed steps

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `state_file` | `~/.peerforge/install_state.json` | resume flags live here |
| `log_file` | `~/.peerforge/install.log` | every run appends; failures include tracebacks |
| `step_order` | spec-tools, observability, research, collab, security, distributed, dx, chaos, docs, testing, gui, packaging | fixed order, never reordered |
| `max_envelope_agents` | `4` | coordination cap recorded by collab and distributed steps |

## Edge cases

- Re-runs skip completed steps by reading the state file; use `--force` to override.
- A corrupt state file is renamed to a timestamped backup and installation starts fresh with a warning.
- Any step failure stops the run with exit status 1 and names the step plus the log file.
- Interrupts save completed steps first, so resume never repeats finished work.
- Headless mode refuses the GUI step; the mode filter excludes it before the run starts.

## Deferred

- Uninstall support is deferred; remove `~/.peerforge` manually to reset.
- Remote multi-host orchestration is deferred; the installer targets one machine.
