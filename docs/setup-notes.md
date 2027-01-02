# Setup notes

**PeerForge Adverge (research).** Read this once and keep the file: the desktop notification is a ping, not a record.

## Where your data goes

- **Library shelf** - `$ADVERGE_LIBRARY`, else `references.dir` from config, else `~/.local/state/peerforge/adverge-research/references` (the state root's references/)
- **Run state** - `$ADVERGE_STATE_DIR`, else `$XDG_STATE_HOME/peerforge/adverge-research`, default `~/.local/state/peerforge/adverge-research` (tasks, ledgers, provider state and caches)
- **Optional user workspace** - Settings -> Data workspace (or `--workspace PATH` for one run) selects an absolute writable folder for curated writes; runtime state stays in the user state root
- **Provider records** - written by Settings -> Providers; secrets never enter git or the package

## Default-enabled SpecDeck experimental evidence

SpecDeck is a default-enabled local service, not bundled in the package. After
installation the package's `peerforge-specdeck-provision.service` downloads and
verifies the pinned SpecDeck plugin, Node and scientific Python runtime into
read-only `/opt/specdeck`; `peerforge-specdeck.service` then keeps a warm MCP
child available to the workflow on loopback `127.0.0.1:8797`. The units are
enabled automatically and a failed/offline download is retried on the next boot
or with `sudo systemctl start peerforge-specdeck-provision.service`. The
Connections card and `GET /api/v3/specdeck/status` show readiness; they never
read spectra or call a model. System-service reports live under
`/var/lib/peerforge-specdeck`; user-run reports/sessions remain in
`${XDG_DATA_HOME:-~/.local/share}/SpecDeck2/`. Any MCP-capable harness can
still use the direct `/usr/bin/specdeck-mcp` command. The SpecDeck server makes
no model call, but a harness using it may send selected experimental data to its
configured provider, so follow institutional policy. See
`docs/SPEC_DECK_SERVICE.md`.

## Keys

Provider keys: `~/.config/peerforge/secrets.env`, mode `0600`, outside every checkout; the installed service reads `/etc/peerforge/secrets.env` when it runs as its own user. A key already exported in the environment wins.

## Nothing you add is uploaded

These products run on this machine. Nothing under your home directory is committed, packaged or sent anywhere. `git status` in a checkout shows only tracked files; your data is ignored by path.

## Where this text lives

- the Guide page (Guide -> Setup notes) - selectable, printable, `Save as`
- `docs/setup-notes.md` in the source tree
- `/usr/share/doc/peerforge-adverge/setup-notes.txt` and `README.Debian`
