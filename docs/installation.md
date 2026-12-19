<!-- /peerforge-adverge-research/docs/installation.md -->
# Installation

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
| configuration the UI can edit | `/var/lib/peerforge/config.json` (seeded from the packaged default on install) |
| provider write receipts | `/var/lib/peerforge/config_writes.jsonl` |
| curated sources, tasks, workspace | `/var/lib/peerforge/` |

`ADVERGE_CONFIG`, `ADVERGE_CONFIG_LEDGER` and `ADVERGE_STATE_DIR` override
these paths; the `/usr/bin/peerforge` wrapper sets them for every invocation.
A source checkout keeps using `adverge/config.json` and is not redirected.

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
