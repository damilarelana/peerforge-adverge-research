<!-- /peerforge-adverge-research/docs/ide_integration.md -->
# IDE Integration

Language-server and editor defaults for working in this repository.

## Commands

- `peerforge install --mode all --yes` — writes DX defaults via installer step `dx`
- `peerforge docs --serve` — preview documentation while editing

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `editor` | `any-lsp` | any editor with a language-server client works |
| `format_on_save` | `true` | run the formatter before each save |
| `dx_path` | `/api/v3/dx/status` | reports language-server readiness |
| `panel` | DX panel in `gui/frontend/index.html` | shows readiness state |

## Edge cases

- If no language server is installed, the DX panel reports `lsp: unavailable` instead of failing.
- Formatter absence falls back to unformatted saves with a one-time warning.
- Mixed line endings are normalized to LF on format; the change is shown in the diff.

## Deferred

- In-editor research-loop triggers are deferred; the loop runs from the CLI.
- Remote container definitions are deferred; local development is the supported path.
