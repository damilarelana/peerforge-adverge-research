# Publishing this repository

The public GitHub `main` tree is rooted at the tracked contents of
`development/code`. Workspace-root material (`ci/`, `AGENTS.md`,
`agents.example.yaml`, `agents.yaml`, `design/`, `production/`, `releases/`,
`.gitignore`, `.pre-commit-hooks.yaml`, the workspace README, and local notes)
is local-only and must never be pushed. `.gitignore` is a local workspace file,
not a published file.

## Publishing a change

```bash
cd development/code
python3 scripts/check_tracked_data.py        # must print "clean"
# Commit the workspace change first, then publish the tracked code subtree:
# remote main tree == git archive HEAD:development/code (rooted at repo root)
```

The local workspace checkout is four-root (`design/`, `development/`,
`production/`, `releases/` plus metadata); it is not pushed as a whole. Build
the publish snapshot from `development/code` only, verify its root has no
workspace-only entries, and push it to the GitHub code repository. Run the
guard before publishing; `git push` does not run hooks.

## What the guard refuses

| class | example |
|---|---|
| operator directory | `development/code/local/`, `misc/`, `results/merged/`, `tasks/`, `workspace/provider_state/`, ingested source corpora |
| personal document under `development/` | a CV, statement, letter — only generated guides under `docs/` are product |
| built package | any tracked `.deb`, `.rpm`, `.AppImage` |
| third-party tree | captured sites and full-text reference PDFs (named in `.gitignore`) |
| local identity | your `user.name`, `user.email` and `$USER`, read from local git config — the repository never stores the name it protects |
| host path | `/home/<user>` or `/media/<user>/`, in text *and inside PDF bytes* |

A printed page keeps its links: Chrome turns a relative `file:` href into an
absolute `/Launch` action, so the guide generator strips those before writing the
PDF. That is why PDFs are scanned as bytes, not as text.

## What does ship

`docs/user-guide/**` (guide, reference, man page, PDF), the transparency
documents the build names (`AI_USE_AND_LIMITATIONS`, `PROVIDER_DISCLOSURE`,
`KEY_SECURITY`, `UPLOAD_GUIDE`), the audited seed/sample data the application
starts from, and the code.

## History

The public GitHub `main` history was reset on 2026-12-15 to a clean code-rooted history containing only tracked application files; earlier
workspace-only history and old tags were removed from the remote. Local
workspace history remains local-only.

## Where test data lives

The corpus is operator material and lives outside git, at the paths the code
already reads. Three things are tracked instead: the directory's `README.md`
(the contract), a tiny synthetic sample written by
`scripts/bootstrap_local_data.py` where the repo ships one, and the loader code
that reads the historical paths.

| layer | path | tracked |
|---|---|---|
| private staging | `design/data/**` (for example `design/data/seed/`) | no — `README.md` only |
| served corpus | `development/code/server/seeds/`, `development/code/data/` | no — `README.md` only |
| disposable QA copy | `production/` | no |
| built package | `releases/v*/`, `releases/work/` | no — publish as a release asset |

Place your own data at those paths: the loader prefers it and the bootstrap never
overwrites an existing file, so a developer and an end-user use the same
instructions and nothing has to be told where the data is.

Publish a build by attaching the `.deb` from `releases/v<version>/` to a GitHub
Release. Never commit it: a binary in history cannot be removed without rewriting
the history, and this repository's history is deliberately one commit.

Enforced twice: `scripts/check_tracked_data.py` refuses a staging area that holds
a corpus, `production/` or a release, and `tests/test_tracked_data.py` pins the
rule.

## Release assets (the `.deb` is never committed)

`releases/v*/` is ignored and `check_tracked_data.py` refuses a tracked package,
so a released `.deb` travels as a **GitHub Release asset**:

    ./scripts/release_assets.sh <version> [--repo owner/name] [--dry-run]

`scripts/release_assets.sh` is maintainer-only: it calls `gh`, runs from the
source checkout, and is excluded from the `.deb` payload.

It verifies every `.sha256` first, then creates `v<version>` (or uploads with
`--clobber`) and attaches the `.deb` plus its checksum. `git push` does not run
hooks, so the pre-commit gate is the only thing standing between a stray
artifact and history — that is why the guard refuses `.deb` outright.

## Where a person's data lives (installed app)

The package ships a synthetic sample so a fresh install starts. Nobody's corpus
is packaged, and nobody is told to copy files into a root-owned path:

1. `STUDY_SEEDS_FILE` / `STUDY_WIKI_DIR` (and the sibling apps' equivalents) —
   explicit override;
2. `$XDG_DATA_HOME/<product>` (default `~/.local/share/<product>`) — the
   person's own directory, writable without `sudo`;
3. the package payload, which holds only the sample.

The first path that exists wins, so dropping a corpus in the user directory is
enough: the app picks it up on the next start. The postinst writes the same
instruction to `~/.config/peerforge/key-setup-notice-<product>.txt` and shows a
desktop notification once.

## Assets beyond the package

`./scripts/release_assets.sh <version> --extra FILE` attaches one more file to
the same release - a data pack, a sample corpus, or a signed manifest. It is
repeatable, verifies a `.sha256` beside the file when one exists, and refuses a
file git tracks. This product ships no corpus, so it has no pack today; the flag
exists so a future asset does not get committed to git instead.

## Status (2026-12-14)

Published: `https://github.com/damilarelana/peerforge-adverge-research` (private,
branch `main`). The published history is a clean code-rooted history. External CI is intentionally not enabled: the checkout and
published tree have no `.github/workflows/`; definitions are parked under
`ci/workflows/` for reference only.
Release assets for 9.10.118 are uploaded at
https://github.com/damilarelana/peerforge-adverge-research/releases/tag/v9.10.118
(`peerforge-adverge_9.10.118_amd64.deb` + `.sha256`).
