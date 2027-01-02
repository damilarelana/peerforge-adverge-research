# Budget Unification (`adverge/config/budgets.py`)

Absolute path: `adverge/config/budgets.py`. One ledger replaces the scattered
per-module constants by reference (other modules were not edited).

- `BudgetLedger` holds per-subsystem token/agent/VRAM/time allocations for
  all twelve PARTs plus global caps: agents <= 4, VRAM <= 8 GB.
- `consume(subsystem, tokens, agents)` rejects overdraw fail-closed and names
  the exhausted budget; no silent borrowing across subsystems.
- `to_dict` / `from_dict` validate on load; corrupt entries are explicit
  errors, never coerced silently.
- Defaults preserve the hardware envelope (7-core / 64 GB / 8 GB RTX 2070).
- Honest boundary: budgets are admission controls, not performance claims.
  Measured burn is reported by `adverge/observability/slo.py`, not here.
