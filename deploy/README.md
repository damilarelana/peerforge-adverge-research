# deploy/ — a documented deployment recipe (UX-audit GAP-UI-09)

This directory is a **recipe**, not a runtime dependency: nothing under
`adverge/`, `gui/` or `peerforge/` imports it, no test boots it, and it adds no
service, port or process to the shipped build. It exists because the audit asked
for a documented container/systemd deployment path and the repository only carried
package-manager units.

Two targets are described, and they are alternatives:

| file | target | what it is |
|---|---|---|
| [`Dockerfile`](Dockerfile) | container | one-stage `python:3.12-slim` image that serves the existing console |
| [`peerforge-adverge-research.service`](peerforge-adverge-research.service) | systemd | a unit example for a hand-installed tree (the packaged units in `packaging/` remain the packaged path) |

Nothing here replaces `packaging/deb/peerforge-adverge-research.service` or
`packaging/systemd/peerforge-adverge-research-headless.service`; those stay the
packaged units. Read the notes below before copying either example.

## What the shipped surface already is

* **One process.** `python3 -m gui.backend.main` (or `peerforge serve`) starts the
  stdlib HTTP router. Default bind `127.0.0.1:8593`.
* **No web framework, no build step.** The console is static files served by that
  router; the image needs no `npm`, no bundler and no second server.
* **Loopback by default.** A non-loopback bind is refused unless
  `--allow-remote-bind` / `ADVERGE_ALLOW_REMOTE_BIND=1` is set. That flag is
  for a trusted reverse proxy in front of the port, and the console has no
  network authentication of its own — do not expose the port directly.
* **State is a directory.** The default is the tree the process starts in: the
  `tasks/` root is discovered by walking up from the working directory, and the
  curated shelf is `references/` relative to it. A deployment must give the
  process one writable working directory (or set `ADVERGE_STATE_DIR` where a
  component honours it) and must not run it read-only.

## Trust plane (the gate the service must not be able to edit)

The files that decide what *trusted* means are sealed in
`adverge/integrity/control_plane.json`, and the manifest is compared with
`HEAD`. Hardening is not the same thing as that check: the manifest catches an
edit to a trust file, and `ProtectSystem=strict` is what makes the edit
impossible for the service in the first place.

Both the packaged unit and the systemd example now run

```sh
/usr/lib/peerforge/scripts/verify_trust_plane.py --require-read-only
```

as `ExecStartPre`. The probe measures every declared trust file and exits 1 if
any is writable to the service, so a mis-mounted deployment **fails to start**
instead of running a writable gate. The same command is the evidence an operator
pastes into the deployment record:

```sh
python3 scripts/verify_trust_plane.py --require-read-only
# READ_ONLY: every declared trust file is read-only to this process
```

On a development checkout the tree is writable and the probe reports `WRITABLE`
with exit 0 (or exit 1 under `--require-read-only`). That is the honest dev
state; the requirement belongs to the unit, not to the source tree.

## Container

Build from the repository root (the image copies the tree; `COPY . .` includes
the design records, so build from a clean checkout):

```sh
docker build -f deploy/Dockerfile -t peerforge-adverge-research:9.10 .
```

Run it with one writable state volume:

```sh
mkdir -p /srv/peerforge/{tasks,references}
docker run --rm -d --name peerforge-adverge-research \
  -p 127.0.0.1:8593:8593 \
  -v /srv/peerforge:/state \
  -e ADVERGE_CONFIG=/state/config.json \
  peerforge-adverge-research:9.10
```

The image runs as an unprivileged user, writes only under `/state`, and its
`HEALTHCHECK` calls the shipped route (below). It installs no Python package:
the product is standard-library only, and the optional `PyYAML` dependency is
used only if an operator places an `agents.yaml` in the working directory.

## systemd

Copy [`peerforge-adverge-research.service`](peerforge-adverge-research.service)
to `/etc/systemd/system/`, adjust `WorkingDirectory` and `ExecStart`, create the
`peerforge` user with `/var/lib/peerforge` as its state directory, then:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now peerforge-adverge-research.service
systemctl status peerforge-adverge-research.service
```

The example follows the packaged units' hardening (`ProtectSystem=strict`,
`ProtectHome=read-only`, `StateDirectory=peerforge`, `NoNewPrivileges=true`).
`StateDirectory` is what makes `ProtectSystem=strict` safe: it provisions the one
writable path, and the unit sets the working directory to it so `tasks/` and
`references/` land there. Copy `adverge/config.json` to the configured
`ADVERGE_CONFIG` path first: an empty configuration is read as empty (the
retrieval registry needs its `retrieval.profiles` block), so a deployment that
never copies it will refuse retrieval rather than fall back to the shipped
defaults.

## Environment

| variable | default | meaning |
|---|---|---|
| `ADVERGE_CONFIG` | `<tree>/adverge/config.json` | the one writable configuration file; point it at the state directory in a deployment |
| `ADVERGE_STATE_DIR` | `workspace/provider_state` for the provider seam; see the component docs | state for the components that honour it (Magero, provider records) |
| `ADVERGE_ALLOW_REMOTE_BIND` | unset (loopback only) | `1` permits a non-loopback bind; only behind a trusted proxy |
| `PEERFORGE_ASSURANCE` | unset | `1`/`0` enables/disables the formal-artifact assurance gate for a tree; the configuration block wins (`docs/assurance.md`) |
| `SEMANTIC_SCHOLAR_API_KEY` | unset | optional; raises the rate limit of the optional Semantic Scholar adapter and the citation-graph read |
| `UNPAYWALL_EMAIL` / `PEERFORGE_UNPAYWALL_EMAIL` | unset | required for the DOI resolver's open-access half |

Secrets belong in the unit's `EnvironmentFile=` (mode `0600`) or the platform's
secret store, never in this recipe and never in the image. The product reads key
variables by name at call time and never writes their values to state.

## Healthcheck

The shipped read route is `GET /api/v3/deployment/status`; a healthy process
answers `200` with a body whose `payload.healthy` is `true`:

```sh
curl -fsS http://127.0.0.1:8593/api/v3/deployment/status
# {"status": 200, "payload": {"service": "deployment", "target": "headless", "healthy": true}}
```

The container's `HEALTHCHECK` asserts exactly that. `HEAD` answers the same
status without a body, so a reverse proxy's probe can use either. A per-run
health read for the research loop itself is `GET /api/v3/research/status`.

## What this recipe does not claim

* It does not add authentication, TLS, a database or a message queue. Those are
  the hosting platform's or the reverse proxy's job; the console is documented
  as a single-user, loopback surface.
* It does not benchmark the image, pin a digest or publish a registry artifact.
  The tag above is an example.
* It does not change any product code. If a future wave ships a hosted target,
  this directory is where its manifest belongs.
