# SpecDeck — default-enabled local evidence runtime and warm service

Status: default-enabled; provisioned automatically; not bundled in the package.
The package carries **only** a pinned provisioning
script and two systemd units, not the ~700 MB Node/Python/chemistry runtime.
On install the provision unit downloads, verifies and configures the pinned
upstream runtime, and the main unit starts a warm loopback service consumed by
the research workflow and the console. A host without network still installs
the package successfully; the default-enabled runtime remains unavailable and the
provision unit is retried on a later boot or explicit start.

## 1. How SpecDeck works locally (reference path)

SpecDeck (`oxpig/SpecDeck`, BSD-3-Clause) is an upstream analytical-chemistry
workspace plus a stdio MCP server. The pinned source is:

```text
repository: https://github.com/oxpig/SpecDeck
commit:     76a63f3b79c0f32a08b5cafc51bd7a3965582c32
plugin:     plugins/specdeck/  (v0.1.0)
archive:    https://codeload.github.com/oxpig/SpecDeck/tar.gz/76a63f3b79c0f32a08b5cafc51bd7a3965582c32
archive sha256: 682e2a09b3e19a108da6304a1b685a707abc01fe2ef0d9371c01573086e9a6be
```

An operator can reproduce the local configuration without any plugin manager:

1. **Download the plugin.** Fetch the pinned source archive above and extract
   only `plugins/specdeck/` to a read-only `plugin/` directory. Verify
   `plugin.json` says `name: specdeck` and version `0.1.0`.
2. **Prepare Node.** The plugin's `runtime/node-releases.txt` pins official
   Node archives and SHA-256 digests (currently Node 22.23.4 for linux-x64,
   linux-arm64, darwin-x64 and darwin-arm64). Download the matching
   `nodejs.org/dist/v22.23.4/node-v22.23.4-<platform>.tar.gz`, verify the
   digest, extract `bin/node` and `LICENSE` to
   `<root>/node/node-v22.23.4-<platform>/`, and write the absolute Node binary
   path to `<root>/node/selected-node`.
3. **Prepare the scientific runtime.** Set `SPECDECK_NODE_HOME=<root>/node`
   and `SPECDECK_SCIENCE_HOME=<root>/science`, then run the plugin's own
   `scripts/science.mjs runtime setup` with the selected Node. It downloads the
   pinned `uv` archive declared in `runtime/bootstrap.json` (SHA-256 checked),
   creates Python 3.12.15 with `runtime/pyproject.toml` and `runtime/uv.lock`,
   installs NumPy, SciPy, RDKit, NMRGlue, NMR-ESPy, Matplotlib, Pillow, msgpack
   and Typst, and runs `runtime/check.py`. `runtime doctor` must report
   `"status": "ready", "checks": "scientific"`. The `downloads/` build cache is
   disposable and removed after verification.
4. **Configure and use it.** The generic harness command is:

   ```bash
   SPECDECK_SYSTEM_ROOT=/opt/specdeck \
   SPECDECK_NODE_HOME=/opt/specdeck/node \
   SPECDECK_SCIENCE_HOME=/opt/specdeck/science \
   SPECDECK_HOST=generic \
   /usr/bin/specdeck-mcp
   ```

   A harness adds this stdio server entry:

   ```json
   {
     "mcpServers": {
       "specdeck": {
         "type": "stdio",
         "command": "/usr/bin/specdeck-mcp",
         "args": []
       }
     }
   }
   ```

   The server exposes tools such as `prepare_spectra`, `list_reports`,
   `inspect_report`, `inspect_dataset`, `inspect_molecule` and
   `open_report`. Reports, viewer sessions and private MCP snapshots go to
   `${XDG_DATA_HOME:-~/.local/share}/SpecDeck2/` for user-run tools; override
   with `SPECDECK_LIBRARY_HOME`, `SPECDECK_STATE_HOME` or `SPECDECK_MCP_HOME`.
   No third-party, Antigravity or Gemini key is required; the MCP server makes
   no model call.

The product ships a tool that performs exactly these steps with checks and a
sealed manifest:

```bash
python3 scripts/specdeck_provision.py --plan
sudo python3 scripts/specdeck_provision.py --install
sudo python3 scripts/specdeck_provision.py --check --deep
```

`--source <archive>` and `--node-archive <archive>` support air-gapped copies;
`--replace` rewrites an existing destination. The archive digest, Node digest
(from the verified plugin) and scientific runtime are all checked before the
final manifest is written. The installer never writes a user's report library.

## 2. What the `.deb` installs and how it auto-configures

The package is intentionally small: it carries no Node, no Python science
environment and no SpecDeck source. It installs:

```text
/usr/bin/specdeck                         dispatcher CLI (also `specdeck-mcp` symlink)
/usr/bin/specdeck-mcp                     generic stdio MCP command
/usr/lib/peerforge/scripts/specdeck_provision.py
/usr/lib/peerforge/scripts/specdeck_service.py
/usr/lib/peerforge/adverge/specdeck.py    discovery/client seam
/usr/lib/peerforge/config/specdeck_runtime.json  pinned commit/archive/paths
/usr/lib/systemd/system/peerforge-specdeck-provision.service
/usr/lib/systemd/system/peerforge-specdeck.service
```

The automatic lifecycle is:

1. `postinst` enables both units and issues a **non-blocking** start of the
   main unit. It does not wait for the download and never fails the install.
2. `peerforge-specdeck-provision.service` is a default-enabled root oneshot
   that runs on install and on every later boot. It runs
   `specdeck_provision.py --install`, which verifies the sealed manifest, keeps
   a matching pin, and auto-replaces the tree when the package pin changes. It
   downloads the pinned plugin and Node archives, delegates the scientific
   environment to upstream `runtime setup`, seals `/opt/specdeck/manifest.json`, writes
   `/opt/specdeck/bin/specdeck-mcp`, links the shared skills under
   `/usr/local/share/agents/skills` and makes `/opt/specdeck` root-owned and
   read-only. Its `ExecStartPost` starts the main service once provisioning
   succeeds, so a first install reaches a warm ready service even if the main
   unit's condition was checked before the download completed.
3. `peerforge-specdeck.service` runs as the existing `peerforge` system user,
   waits for the provision unit, and starts the warm loopback broker on
   `127.0.0.1:8797`. It has `StateDirectory=peerforge-specdeck` (`/var/lib/peerforge-specdeck`)
   and `RuntimeDirectory=peerforge-specdeck` (`/run/peerforge-specdeck`).
4. A matching sealed manifest makes the provision run an offline verification;
   a changed pin triggers a verified replacement. An offline first attempt is
   retried on a later boot. An operator can retry immediately with:

   ```bash
   sudo systemctl start peerforge-specdeck-provision.service
   sudo systemctl status peerforge-specdeck.service
   ```

5. `prerm` stops and disables both units on removal; `/opt/specdeck` and the
   user/system data directories are intentionally not deleted by an upgrade or
   plain remove.

The installed payload is read-only. `postinst` never runs `apt`, `pip` or
`npm`; the provision service itself performs only the checked, pinned
downloads described above. The apt `Depends` list includes the small native
libraries needed by the scientific runtime (`ca-certificates`, `libxrender1`,
`libxext6`, `libgomp1`) and `systemd` for the units; all other runtime
libraries are inside SpecDeck's locked environment.

### Data locations

| data | location | notes |
|---|---|---|
| pinned plugin, Node, science runtime | `/opt/specdeck` | root-owned, read-only after provisioning; `SPECDECK_SYSTEM_ROOT` |
| service report library | `/var/lib/peerforge-specdeck/library` | `peerforge` service state; writable under systemd sandbox |
| service viewer/MCP state | `/var/lib/peerforge-specdeck/reports`, `.../mcp-runtimes` | service-only; never in the package |
| active reports (warm service) | `/var/lib/peerforge-specdeck/library` and `/var/lib/peerforge-specdeck/reports` | all `/usr/bin/specdeck-mcp` clients and the console use this store while the service is up |
| user-run fallback reports | `${XDG_DATA_HOME:-~/.local/share}/SpecDeck2/` | direct stdio fallback only when the warm service is unavailable |
| service token | `/run/peerforge-specdeck/token` | mode 0644, loopback capability only; not a provider key |
| shared skills | `/usr/local/share/agents/skills` | symlinks into `/opt/specdeck/plugin/skills` |

The service never reads the source repository and accepts no file path from
the browser. Only the explicitly connected workflow/harness selects paths for
an analysis.

## 3. Local service contract

The warm broker owns one initialized `specdeck-mcp` child per service process,
so repeated calls avoid the Node/Python cold start. It binds loopback only:

```text
GET  /health   -> {"schema":"adverge-specdeck-service/1","ready":bool,
                   "mcp_ready":bool,"tools":int,"version":...,"commit":...,
                   "root":...,"state":...,"library_root":...,"reports_root":...,
                   "last_error":...}
GET  /tools    -> {"ok":true,"tools":[{"name":..., "description":...}, ...]}
POST /call     -> {"tool":"list_reports","arguments":{},"timeout":60}
                  -> {"ok":true,"tool":"...","result":<MCP result>}
POST /refresh  -> restart the MCP child and return health
```

`GET /health` is read-only and needs no token. `GET /tools`, `POST /call` and
`POST /refresh` require `X-SpecDeck-Token` from the token file. Tool arguments
and results are never written to service logs. No model is called by the
service; a selected tool runs only on an explicit request.

The product client is `adverge/specdeck.py`:

- `status()` combines install/runtime facts with `service_status()`;
- `service_status()`, `service_tools()` and `service_call()` talk to the warm
  service;
- `mcp_tools()` / `mcp_call()` prefer the warm service and fall back to one-
  shot stdio when the service is unavailable, `PEERFORGE_SPEC_DECK_SERVICE=0`,
  or an explicit `PEERFORGE_SPEC_DECK_MCP` is set;
- `peerforge specdeck status|tools|call|mcp-config|skills` exposes the same
  surface; `status` reports the active service-owned library/report roots while
  the warm service is ready and the local `SpecDeck2` fallback otherwise.
- `/usr/bin/specdeck-mcp` forwards stdio MCP calls through the warm service
  (`adverge/specdeck_mcp.py`) when it is available, so harnesses, the console
  and CLI share one store; it falls back to the upstream one-shot stdio child
  only when the service is unavailable or explicitly disabled.

The console route is `GET /api/v3/specdeck/status` and the Connections page
has the **Experimental evidence (SpecDeck, default-enabled)** card. Both are read-only and show
the availability/readiness, service URL and copyable MCP snippet; the
unavailable state names the missing runtime and the provision-service command
instead of showing a dead action. Chemistry analysis is never run by a page
load or by the status route.

## 4. Paper findings and design limits

| source | finding | adopted here / boundary |
|---|---|---|
| NMR agent paper (2612.28288) | The evaluated agentic pipeline reaches 95% Top-1 on its 20-compound benchmark; the authors' within-backbone ablation reports a large gain from the local NMR verifier (35% Agents Team without verifier → 95% with verifier). | Verification must be a real local oracle, not another model opinion. Deterministic negation/contract checks, citation/quote resolution and formal-artifact checks remain required before acceptance; adversarial critics cannot turn an unverified claim into PASS. |
| NMR agent paper | The agent layer is described as model-agnostic; the chemistry gates, forward simulation and scoring run locally, while the evaluated run used Gemini 4 Argon/Antigravity guides and a Gemini-built workbench. | Do not hard-code a vendor harness or model for verification. Route through the configured provider/harness seam; SpecDeck is reached through generic stdio MCP and the warm loopback service; no third-party runtime dependency is added. |
| SpecDeck paper (2612.13505) | Findings are recorded as observations anchored to measurements; claims link to the signals/atoms that support them, with exact/collective/ambiguous assignment and revision history. | Keep evidence binding explicit and auditable. Citation audit resolves quotes/coordinates from the indexed source; dataset curation records verbatim cell/page provenance. Experimental signals/molecules stay in SpecDeck's evidence model rather than being flattened into prose. |
| NMRExtractor (Chem. Sci. 2025) | A local extraction workflow produced 225,809 NMRBank entries from 5.7M publications, retaining conditions, shifts, confidence and references. | Curation must keep conditions, confidence and reference provenance; no silent invention of missing values. |
| NMRGym (arXiv 2601.15763) | 269,999 experimental pairs; strict QC and scaffold-based splits prevent analogue leakage. | Evaluation splits must be leakage-resistant and metrics must name their data/provenance; validators keep explicit outcome states (`UNVERIFIED`, `NO_FULLTEXT`, `INCONCLUSIVE`). |
| Uni-Mol (ICLR 2023) | 3D molecular representation pretraining is a model/embedding problem, not an evidence-viewer service. | Not integrated. It would be a separate optional model adapter only if a concrete chemistry workflow required it. |

The papers' numbers are reported by the authors and were not re-run here; this
document records their architectural guidance, not a local benchmark. No
chemistry dataset, model weights, spectra or experiment data are shipped in
this repository or the `.deb`.

## 5. Verification

```bash
# provisioner and service
sudo python3 scripts/specdeck_provision.py --check --deep
systemctl status peerforge-specdeck-provision.service peerforge-specdeck.service
curl -s http://127.0.0.1:8797/health | python3 -m json.tool
curl -s -H "X-SpecDeck-Token: $(cat /run/peerforge-specdeck/token)" \
  http://127.0.0.1:8797/tools | python3 -m json.tool

# product seam and tests
python3 -m peerforge.cli specdeck status
python3 -m peerforge.cli specdeck tools
python3 -m pytest -q tests/test_specdeck_service.py \
  tests/test_specdeck_provision.py tests/test_specdeck_warm_service.py
python3 scripts/control_plane_manifest.py --check
```

The unit tests use temporary fake archives, a fake Node/science entry and a
fake MCP child, so they need no network, model or root. The optional live check
uses the pinned system install when present.
