# Cross-app local-model policy and GPU lease — measured 2026-11-23

## Policy

`config/local_model_policy.json` and `scripts/local_model_policy.py` are
byte-identical in all five repositories.

```
policy sha256  d456776ff13090fd8f71ad7497104f0a5466e9f82ac246d62e2317eec052d07a
active         ollama · minicpm5-2b:q4 @ 4096
fallback       minicpm5-2b:q4, lfm2.5-thinking:1.2b
strata         manual, exclusive, 8192, fallback false
```

`tests/test_local_model_policy.py` (research) asserts the bytes, the values, the
loader, the job overlay (Token Harbour first, MiniCPM5 model) and study's 4K
provider rows.

## Lease

`scripts/gpu_lease.py` is byte-identical in all five trees and uses `flock`:

* `heavy` = `LOCK_EX` (Strata, port 47831);
* `local` = `LOCK_SH` (Ollama 11434, vLLM 8000, llama.cpp 8080);
* cloud URLs take no lease.

`tests/test_gpu_lease.py` proves cross-process exclusion with fork: a heavy
holder blocks a local caller, two local callers share, and a cloud URL creates
no file.

## Wiring

| app | call site |
|---|---|
| research | `adverge/inference/chat.py` |
| coding | `adverge/phases/agent_spawner.py` |
| job-search | `src/llm_manager.py` (Ollama, vLLM, warm-up) |
| supervisor-prep | `scripts/llm_provider.py` (Ollama, vLLM, warm-up) |
| study-prep | `scripts/llm_provider.py` (Ollama generate/chat, vLLM warm-up and completions) |

## Residual

A CLI harness the coding process spawns (opencode, pi) opens its own socket and
is not forced to take the lease. The lease is advisory for that child process.

## PART 392 correction (2026-11-23)

The residual above is closed for a harness that declares `gpu_lease: local` or
`gpu_lease: heavy`: the child is spawned through
`scripts/gpu_lease.py run --mode <mode> -- <argv>`, which acquires the lock
before the child starts and holds it for the child's lifetime. An undeclared
harness is still outside the lock; that limit is named in PART 392 §392.7 L1.

Two classification defects were also repaired. `classify_url` no longer leases
a remote host merely because its port is 8000/8080/11434, and no longer treats a
dotted hostname containing `strata` as the local Strata service:

```
http://example.com:8000/v1        -> None   (was local)
https://api.together.xyz:8080/v1  -> None   (was local)
http://10.0.0.5:11434             -> None   (was local)
https://strata.example.com/v1     -> None   (was heavy)
http://strata:47831/v1            -> heavy
```

A LAN GPU is named in `PEERFORGE_GPU_LEASE_LOCAL_HOSTS`; a remote Strata host is
named in `PEERFORGE_GPU_LEASE_HEAVY_HOSTS`. `tests/test_gpu_lease.py` is now the
same file in all five repositories and covers both repairs, the allowlists, the
wrapper shape and exit 124. `docs/qa/HARNESS_LEASE_2026-11-23.md` is the measured
record.

## PART 393 additions

* A row with a local `api_base`/`base_url`/`host`/`url` is leased without the
  explicit `gpu_lease`; an explicit value still wins.
* The non-`fcntl` fallback is a reader/writer lock: local callers share, a heavy
  caller excludes them. `PEERFORGE_GPU_LEASE_BACKEND=directory` forces it.
* `PEERFORGE_GPU_LEASE` is ignored unless `PEERFORGE_GPU_LEASE_ALLOW_ENV` is
  truthy; `status()` reports `env_override_ignored`.
* `gpu_lease.py discover --url … --write` probes endpoints and writes
  `~/.config/peerforge/gpu-hosts.json`, which `classify_url` reads.
* The policy, free-pool snapshot, loader, lease and lease test are one
  deterministic archive (`scripts/shared_artefact.py`); each build fetches it
  when `PEERFORGE_SHARED_ARCHIVE` is set and verifies the pin.


## PART 394 additions

* A dead pid in a reader/writer file is reaped immediately; the age rule is the
  fallback for a file with no pid. A live pid is never reaped.
* `lease_mode_for` also scans the harness `command`, `exec` and `env` values for
  an endpoint, so a row that hides `http://127.0.0.1:11434` in its command is
  leased.
* `gpu_lease.py discover --cidr 192.168.1.0/24 --ports 11434` performs a bounded
  scan (at most `--max-hosts`, four known ports), and `--from-records` reads
  provider base URLs. `--write` is still the only thing that changes the
  allowlist.
* The shared artefact is signed: Ed25519, public key
  `config/shared_signing.pub`, private key outside the repository; a registry
  maps version → archive/sha/signature; `fetch --require-signature` refuses a
  missing or mismatched signature.
