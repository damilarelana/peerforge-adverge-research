# Service and toolchain audit (2026-11-30)

Scope: long-running services installed by the five repos, the shared Ollama
engine, and the research-only tools that previously lived under generic paths.
The goal is that a service can read/execute every tool it declares, and that a
path names its owning application.

## Long-running services

| unit | app | user | port | start state |
|---|---|---|---|---|
| `peerforge-adverge-research.service` | research | `peerforge` | 8593 | enabled + active |
| `peerforge-adverge-coding.service` | coding | `peerforge` | 8765 | enabled + active |
| `peerforge-adverge-job-search.service` | job | operator | 9182 | enabled + active |
| `peerforge-specdeck.service` | research (default-enabled SpecDeck runtime) | `peerforge` | 8797 | enabled + active when runtime is provisioned; skipped until manifest |
| `peerforge-specdeck-provision.service` | research (root download/verify oneshot) | `root` | — | enabled; runs only when `/opt/specdeck/manifest.json` is absent |
| `peerforge-autosim.service` | research/coding (default-enabled AutoSim broker) | `peerforge` | 8795 | enabled; requires `peerforge-autosim-provision.service`, conditioned on manifest |
| `peerforge-autosim-provision.service` | research (root download/seal oneshot) | `root` | — | enabled; pinned Node/npm/Python auto-provision |
| `peerforge-rocq4all.service` | shared default proof checker | `peerforge` | 8796 | enabled; requires provision unit, conditioned on checker |
| `peerforge-rocq4all-provision.service` | research (root opam/source build oneshot) | `root` | — | enabled; pinned opam/source build + patch |
| `ollama.service` | shared local inference | `ollama` | 11434 | enabled + active |

Supervisor and study ship no long-lived system service in this installation
(their native/web surfaces are launched by the user). They are therefore not
listed as services and have no service-user toolchain dependency.

## Research toolchain paths

Canonical, app-specific paths (root-owned, writable only by root):

| tool | canonical path | service access |
|---|---|---|
| Lean 4.36 | `/opt/peerforge-research-lean/bin/lean` | read/execute |
| Lake | `/opt/peerforge-research-lean/bin/lake` | read/execute |
| Manim Community | `/opt/peerforge-research-manim/bin/manim` | read/execute |
| Playwright Chromium | `/opt/peerforge-research-playwright/chromium-*` | read/execute |

Compatibility links remain for the user shell only:
`/usr/local/bin/lean`, `/usr/local/bin/lake`, `/usr/local/bin/manim`, and the old
`/opt/peerforge/...` symlinks. The research unit uses the **app-specific** paths:

```ini
# /etc/systemd/system/peerforge-adverge-research.service.d/research-tools.conf
[Service]
Environment=PATH=/opt/peerforge-research-lean/bin:/opt/peerforge-research-manim/bin:/usr/local/bin:/usr/bin:/bin
Environment=PLAYWRIGHT_BROWSERS_PATH=/opt/peerforge-research-playwright
```

`Environment=PATH` is part of the unit, not the user's shell; this is what fixed
the "Lean works in my terminal but not in the service" class of failure.

## Writable locations

- research: `/var/lib/peerforge` (StateDirectory, peerforge-owned),
  `/var/log/peerforge`; `/usr/lib/peerforge` read-only via `ProtectSystem=strict`.
- research default auto-provisioned services: AutoSim `/opt/peerforge-autosim` + `/var/lib/peerforge-autosim`; Rocq4All `/opt/rocq4all` + `/var/lib/peerforge-rocq4all`; postinst enables and starts provision units asynchronously; failure/offline keeps manifest absent and retries on next boot.
- research SpecDeck service: `/var/lib/peerforge-specdeck` (StateDirectory,
  `peerforge`-owned; reports and MCP snapshots), `/run/peerforge-specdeck/token`
  (loopback capability, 0644); `/opt/specdeck` is root-owned read-only and
  populated only by `peerforge-specdeck-provision.service`.
- coding: `/opt/peerforge-adverge-coding/{tasks,ledger,adverge/knowledge,adverge/memory}`,
  peerforge-owned, explicitly `ReadWritePaths`.
- job: app tree root-owned/readable; `logs/`, `tasks/`, `ledger/` are operator-owned
  and writable by the unit user.
- ollama: `/usr/share/ollama/.ollama/models` owned by `ollama`; the service
  uses its own user and model store.

## DeepSeek endpoint

`retrieval.breadth.deepseek_search.endpoint = https://api.deepseek.com/v1/tools/search`;
the key is supplied by the root-only `EnvironmentFile` and the live adapter was
verified as `peerforge` (10 `ok` records).

## Secrets

`/etc/default/peerforge-deepseek` is root-only (0600), read by systemd
`EnvironmentFile` for research/coding/job. No key is in any repo or log.

## Audit commands

```bash
systemctl list-unit-files | grep -E 'peerforge|ollama'
systemctl show peerforge-adverge-research -p User -p Environment -p ExecStart
pkexec runuser -u peerforge -- env PATH=/opt/peerforge-research-lean/bin:/usr/local/bin:/usr/bin:/bin lean --version
pkexec runuser -u peerforge -- env PLAYWRIGHT_BROWSERS_PATH=/opt/peerforge-research-playwright \
  PYTHONPATH=/usr/lib/peerforge /usr/bin/python3 -c 'from adverge import animation_render; print(animation_render.available())'
ss -ltnp | grep -E ':(8593|8765|9182|11434)'
```

## Known audit notes

- The job unit runs as the service account and has no `ProtectSystem`/`ReadWritePaths`
  hardening. Its app tree is root-owned and readable; logs/tasks/ledger are
  operator-owned. Hardening it is a separate change because the wiki server's write
  set has not been fully enumerated; it was not changed in this audit.
- The Ollama vendor unit inherits a large user-shell PATH containing
  `/home/user/...`; the binary and model store are `/usr/local/bin/ollama` and
  `/usr/share/ollama`, so it runs correctly, but that PATH should be reduced if
  the unit is ever repackaged.


## Sibling parity

| repo | long-running service | app path | service toolchain |
|---|---|---|---|
| research | `peerforge-adverge-research` | `/usr/lib/peerforge` | research-specific Lean/Manim/Playwright paths |
| coding | `peerforge-adverge-coding` | `/opt/peerforge-adverge-coding` | none (no Lean/Manim/Playwright) |
| job | `peerforge-adverge-job-search` | `/opt/peerforge-job-search` | none |
| supervisor | none | `/opt/supervisor-prep` | none |
| study | none | `/opt/study-prep` | none |

All app paths are application-specific. Shared Ollama is reachable by the
`peerforge` and operator accounts. No sibling service inherits the user's home PATH.
