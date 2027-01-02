# Rocq4All default checker service

Rocq4All is the default kernel checker for exported Lean/Rocq proof artifacts.
It is **topology- and AC-mode-agnostic**: any swarm pattern (mesh, ring,
adversarial, debate, sequential or phased) may propose an obligation, and the
kernel only sees the exported proof bytes plus explicit flags at the commit
boundary. Specification, assumptions and statement matching remain upstream and
human-owned; availability never silently falls back to another prover.
The native checker is installed under `/opt/rocq4all/bin/rocq4all-checker` and
runs as a warm user service `peerforge-rocq4all.service` on loopback
`http://127.0.0.1:8796`. It is enabled at `default.target` and is a startup
dependency of the proof-consuming user services.

## Default and fail-closed

- Default endpoint: `http://127.0.0.1:8796` (`PEERFORGE_ROCQ4ALL_URL` may
  override for tests).
- No silent fallback to a direct binary or a different prover: if the service
  or its token is unavailable, `adverge.rocq4all_client` raises
  `Rocq4AllUnavailable` and proof verification fails closed.
- Token: system `/run/peerforge-rocq4all/token` (mode `0644`), or
  `~/.local/state/peerforge-rocq4all/token` (mode `0600`) for user-scoped
  installs; overridable with `PEERFORGE_ROCQ4ALL_TOKEN_FILE` or
  `PEERFORGE_ROCQ4ALL_TOKEN` for tests.
- State/temp: system `/var/lib/peerforge-rocq4all` (or
  `~/.local/state/peerforge-rocq4all` for user-scoped installs; override
  `PEERFORGE_ROCQ4ALL_STATE`). The broker never reads product repositories and
  accepts export bytes only, writing a temp file inside its own state.

## Endpoints

- `GET /health` or `/version`: readiness, checker path/hash, warm time, request
  and cache counts, last error, `token_required`; when a token header is sent
  it also reports `authorized`. A fresh warm probe takes tens of milliseconds;
  repeated identical exports hit the in-memory LRU cache.
- `POST /check` (`X-Rocq4All-Token` required): JSON body with `input` or
  `input_b64`, optional `dialect` (`auto|lean|rocq`), safe checker `flags`,
  `explain`, `timeout`. Returns `verdict` (`ACCEPT|REJECT|DECLINED|USAGE|
  TIMEOUT|ERROR|UNAVAILABLE`), `exit`, `accepted`, timings, capped
  stdout/stderr, and `cached`.

## AC-mode configuration agnostic and usage rules

- The kernel service, client, cache key and verdict never read AC mode,
  utility-mode, provider-routing or stage configuration. Any AC mode
  (`swarm_solo`, `swarm_relay`, `swarm_convergence`, `swarm_sidekick`,
  `swarm_verifier`, `swarm_reviewer`, `swarm_batch`, `swarm_rsi`,
  `swarm_system`, `swarm_sequential`, `swarm_phased`) may propose or route
  obligations; the checker behaves identically for the same export bytes,
  explicit flags and timeout.
- `formal_proof.generation_mode` is optional provenance metadata, not a
  prerequisite; shipped default is empty.
- Request inputs are bytes plus explicit dialect/flags (`auto|lean|rocq`,
  safe `--sprop|--prop|--bisect|--explain|--incremental|--ln|--template-first`);
  no arbitrary file paths or output paths are accepted.
- Kernel `ACCEPT` is the proof receipt; `REJECT`/`DECLINED`/unavailability
  blocks verification. Specification, assumptions, obligations and statement
  matching remain upstream; validation of intent remains human-owned.
- Repeated checks of identical export bytes/flags hit the bounded LRU cache;
  `/health` reports readiness, warm time, request and cache-hit counts.

## Claim obligations

`adverge/assurance/claim_obligations.py` can check claims that carry an exported
proof artifact (`formal_proof_export`, optional `formal_dialect` and
`formal_statement`) through this service. A claim without a proof export is
reported `unformalized`, never verified. The report is consumed by the
assurance/commit gate; natural-language equivalence between the request and the
formal statement remains a review obligation.

## Packaging and startup

The tracked unit is `packaging/systemd/peerforge-rocq4all.service`, installed
as the system unit `/usr/lib/systemd/system/peerforge-rocq4all.service` and
enabled by `postinst` for `multi-user.target`. The package also installs
`peerforge-rocq4all-provision.service`, a root oneshot that downloads the pinned
opam/Rocq packages and Rocq4All commit, applies the compatibility patch, builds
the native checker and seals `/opt/rocq4all/MANIFEST.json`; the checker service
requires that provisioner and skips until the checker exists. It runs as
`peerforge`, owns state under
`/var/lib/peerforge-rocq4all` and publishes its token at
`/run/peerforge-rocq4all/token` (mode `0644` inside a `0755` runtime directory)
so both desktop-user console services and system services (`peerforge`) can
read it. Coding, research, job-search and study system units declare `Wants=`
and `After=` for it. The service is the shared broker used by the coding proof
adapter (default prover `rocq4all` over `.ndjson` exports) and is available to
all product clients through `adverge/rocq4all_client.py`.

The client supports `wait_ready()` for startup dependencies, probes token
validity through `/health` (`authorized` field), and detects `/run`, the user
state, and system state token paths. The service's HTTP request limit covers
base64 expansion (`request_body_limit`), and both token mismatches and
unavailable service fail closed.
