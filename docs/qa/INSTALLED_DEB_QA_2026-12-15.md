# Installed package UI/UX QA — peerforge-adverge (2026-12-15)

Installed package: `peerforge-adverge` **9.10.113** (`BUILD_INFO` commit
`94be9ec`, `dirty:false`), systemd `peerforge-adverge-research.service` active
on `127.0.0.1:8593`.

## Browser verification (installed service)

- Installed `/research` loaded in Chromium: **Research pipeline 8/8** dock
  visible at the rail lower-left with `role="status"` and a `role="progressbar"`
  (now `8`, max `8`); body font `"Inter Variable", Inter, system-ui…`,
  body size `14px`.
- Theme button cycled light → dark: dark body background `rgb(11, 20, 33)`;
  Ask primary button `.pf-btn-primary` was `rgb(14, 165, 233)`, `6px` radius,
  `32px` height.
- `/api/v3/research/status` returned `200` with `phase:"completed"`; 59 loaded
  resources, **0 external origins**.
- Guide link `/docs/user-guide/` returned `200`; after the 9.10.113 rebuild the
  guide contains **Theme, typography and the progress dock**, and the French
  edition contains **Thème, typographie et barre de progression**.
- Initial QA on 9.10.112 found the installed user guide lacked the new
  theme/dock/AutoSim-refusal section; fixed in 9.10.113 (213 features).

## Tests

- `tests/test_progress_dock.py` 25 passed (incl. guide-content assertion);
  `tests/test_part389_spec.py` and `tests/test_user_guide_contract.py` green.
- Full suite after final edits: **3,742 passed, 5 skipped**.

Screenshot: `docs/qa/images/2026-12-15/installed-research-dark.png`.
