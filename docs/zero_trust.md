<!-- /peerforge-adverge-research/docs/zero_trust.md -->
# Zero Trust

Identity, signing, and supply-chain verification for every artifact.

## Commands

- `peerforge install --mode all --yes` — provisions `~/.peerforge/keys` with owner-only permissions
- `peerforge status --security` — show SBOM signing state and integrity violations
- `ls -ld ~/.peerforge/keys` — confirm the directory is mode 0700

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `keys_dir` | `~/.peerforge/keys` | mode 0700, set by installer step `security` |
| `mode` | `zero-trust` | no implicit trust between components |
| `sbom_path` | `/api/v3/security/sbom/status` | artifacts list plus signed flag |
| `integrity_path` | `/api/v3/security/integrity/status` | hash and signature check results |

## Edge cases

- Unsigned artifacts are listed with `signed: false` and blocked from admission.
- A missing keys directory is recreated on next install run, never silently skipped.
- chmod failures on non-POSIX filesystems are logged as warnings with the effective mode recorded.
- Key rotation keeps the previous public key for one release so old signatures still verify.

## Deferred

- Hardware-backed key storage is deferred; keys are files with strict permissions.
- Third-party SBOM ingestion (external vendor feeds) is deferred.
