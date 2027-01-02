# Key security

Provider keys are **never** in a package, a repository, a checkout or a log.

## Where keys live

| item | path | mode |
|---|---|---|
| Shared key store (all products) | `~/.config/peerforge/secrets.env` | `0600` |
| Per-product non-secret settings | `~/.config/peerforge/env/research.env` | `0600` |
| System-unit copy (packages) | `/etc/peerforge/secrets.env` | package-managed, created empty |
| First-run install hint (non-secret) | `~/.config/peerforge/key-setup-notice.txt` | `0600` |

The loader reads the shared store first, then the product file; a variable already
exported in the shell wins. A store path inside a checkout is refused.

## Where to put the keys

1. **In the app**: open Settings → Providers and add the provider key there.
2. **In the file**: edit `~/.config/peerforge/secrets.env` — one `NAME=value` per
   line, mode `0600`.

Slots the products route to: `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`,
`AMD_API_KEY`, `NVIDIA_API_KEY`, `CLINE_API_KEY`, `TOKEN_HABOUR_API_KEY`
(plus product-specific X credentials in the product env file).

## Audit and rotation

```sh
python3 scripts/audit_keys.py           # store posture + slot names
python3 scripts/audit_keys.py --probe   # one tiny call per provider (advisory)
```

A probe failure is advisory: a rate-limited or retired route is reported but does
not fail the audit or an install. The exit code covers store safety and slot
coverage only.

## Install-time behaviour

The package post-install script prints the two routes above, tries a desktop
notification for the user who ran the install, and writes the hint file. It never
reads, copies or writes a key; it only checks whether the store exists.

## Rotation checklist

1. Put the new key in the store (or in the app's Providers page).
2. Run `python3 scripts/audit_keys.py --probe`; advisory failures name the route,
   never the key.
3. Keep file modes `0600`; never commit env files; never paste keys into chats,
   issues or specs.
