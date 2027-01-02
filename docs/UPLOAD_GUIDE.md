# Upload guide — what goes where

The research console keeps the operator's sources and results **outside the
installed program**, in the user data directory:

- installed: `~/.local/share/peerforge/adverge-research/data/` (mode 0700)
- source checkout: `references/` and the run `tasks/` directory

Nothing you add is packaged into the application or shared.

## What to add and where

| content | where | formats | how |
|---|---|---|---|
| Reading list / source shelf (papers, notes, evidence) | `data/references/` | pdf, md, txt, html, epub, images | Settings → Sources, or copy files into the shelf directory |
| Research runs | `data/tasks/<task-id>/` | created by the app | run a task; do not copy runs by hand |
| Exports | `data/exports/` | md/pdf/json | built by the app |

Drafts and reports are operator material and are never part of the package.

## Where GUI additions and uploads are saved

Shipped defaults (code, configuration, documentation and public samples) are read-only. Sources and uploads you add through the GUI are written to your private user data layer: the shelf resolved by `$ADVERGE_LIBRARY` or `references.dir`, and state under `$ADVERGE_STATE_DIR` or `~/.local/state/peerforge/adverge-research/` (installed service: `/var/lib/peerforge/`). The app shows the exact saved path after every save; an invalid or unwritable destination is an explicit error with no silent fallback. Runtime logs, tasks, ledgers and provider state stay in your private user state root. An optional user workspace can be chosen in Settings -> Data workspace or with `--workspace PATH` for one run; curated writes then go to that explicit absolute writable folder while state remains in the user state root. Nothing you add is uploaded to GitHub or included in the application package.
