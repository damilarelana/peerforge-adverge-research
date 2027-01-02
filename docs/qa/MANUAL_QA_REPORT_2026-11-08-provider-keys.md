# Manual QA — provider credentials and discovery (peerforge-adverge-research, 2026-11-08)

## What changed

- Roster is the six active harnesses (Part 359); retired ids are refused.
- Added `adverge/routing/provider_store.py`, `provider_client.py`,
  `provider_catalog.py`: 0600 write-only credentials under
  `workspace/provider_state/`, bounded `/models` discovery.
- `gui/backend/providers_routes.py` reports `key_state`/`key_source` and adds
  `POST /api/v3/providers/records/key` and `/api/v3/providers/discover`.
- `gui/frontend/settings-page.js` adds an API-key password field, Save key,
  Fetch available models, and candidate model buttons; existing record form,
  matrix, undo receipt, and overlay are unchanged.
- POC refimpls in `design/spec/audits/part324_refimpl` and `part325_refimpl`
  now use the six-harness fixtures and expect the key field.
- Spec Part 359 is appended; archive copy and complete-copy fences are synced.

## Checks

```
$ python3 design/spec/audits/part324_refimpl/test_providers.py
16 passed, 0 failed
$ python3 design/spec/audits/part325_refimpl/test_providers_write.py
42 passed, 0 failed
$ node design/spec/audits/part324_refimpl/test_providers_ui.js
11 passed, 0 failed
$ node design/spec/audits/part325_refimpl/test_providers_write_ui.js
22 passed, 0 failed
$ python3 -m pytest tests/spec/test_spec_integrity.py tests/test_part337_navigation.py -q
35 passed
$ python3 scripts/spec/audit_complete_copies.py --quiet
0 DRIFTED
```

The provider form opens even when the initial status read fails; it shows the
error and a Retry action while leaving Add provider usable.

## Named limits

- Discovery tests use a fake endpoint; no paid provider call was made.
- The record writer still refuses `api_key` in `config.json`; keys live only in
  the credential file.
