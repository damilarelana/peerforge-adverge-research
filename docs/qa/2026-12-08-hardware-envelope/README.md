# Hardware envelope — Connections evidence (2026-12-08)

Server: the staged tree (`production/code`, `stage_production.py --check`), not
the checkout. `python3 -m gui.backend.main` on `127.0.0.1:8593`; Chromium at
1440×1200.

`research-connections.png` is the `#pf-conn-hardware` element from
`/connections.html`. It shows the six measured P4 rows, the `output-token` unit,
the `$/h` basis and the provenance disclosure. The test-backed facts behind it:

- `tests/test_hardware_envelope.py` — six rows, refusal without a table, no
  zero for an unresolved row, unit and provenance.
- `tests/test_connections_routes.py::test_the_connections_read_carries_the_hardware_envelope`
  — the API payload carries the same projection and no key value.
- `python3 -m adverge.hardware_envelope --validate` — six `ok` lines, exit 0.

The panel is read-only: it does not download, load or route a model.
