# Cross-repo manual QA — 2026-11-22

Computer-use smoke pass over the five web consoles after the theme/engine
changes. Chromium 1440x900; a headless viewport has no monitor placement, so
the two-monitor caveat applies to the native window (covered separately), not
these captures. No unrelated desktop window is part of a screenshot.

| repo | entry | result |
|---|---|---|
| research | `/`, `/runs`, `/library`, `/observatory`, `/settings` (five tabs) | routed, one h1 each, no console errors; theme/palette/locale/mode/discovery interactions in `THEME_QA_2026-11-22.md` |
| coding | `/settings#/settings/providers` | h1 Settings, LOCAL ENGINES region, 3 engines, 3 selects/Use, no console errors |
| supervisor | `/settings` | h1 Settings, body renders, no console errors |
| job-search | `/` and `/api/home` | h1 renders after the state-directory fix; no console errors |
| study-prep | 18 routes including all Maintain and Settings subpages | every route has an h1 and zero console errors after the client/CSP/ingestion-origin fix |

## Defects found and fixed by this pass

1. **Job-search installed service returned an empty `/api/home`.** The
   `provider_store.state_dir()` default pointed at
   `/opt/peerforge-job-search/.cache/provider_state`, but `/opt` is root-owned
   and the unit runs as the normal user, so every provider read raised
   `PermissionError`. It now uses the repository cache only when it is
   writable and otherwise falls back to
   `$XDG_STATE_HOME/peerforge-job-search/provider_state` (or
   `ADVERGE_STATE_DIR`). Regression test:
   `job-search/tests/test_shared_local_selection.py::test_state_dir_falls_back_when_the_installed_prefix_is_read_only`.
2. **Study-prep's packaged web client was stale.** `client/dist` dated before
   the relative-API fix, so the packaged page hard-coded
   `http://localhost:5000/api/...`, which the shipped CSP
   (`connect-src 'self'`) blocks. The client was rebuilt, the deb build now
   rebuilds it before staging, and a packaging test asserts the bundle has no
   absolute API origin.
3. **Study-prep's ingestion API refused the packaged same-origin page.** Its
   own allowlist covered Vite ports but not `:5000`, so Maintain → Sources /
   Questions / System and Settings → Observability returned 403 in the
   packaged web app. The allowlist now includes `http://localhost:5000` and
   `http://127.0.0.1:5000`; all 18 routes pass with no console errors.

The research console's Strata-derived palette, responsive checks and font
ramp are recorded in `THEME_QA_2026-11-22.md`.

## Font census (all five consoles, 1440x900)

| repo | computed size sets (px) | sizes below 8 or above 24 |
|---|---|---|
| research | 9.5, 10.5, 12.5, 15, 21 | none |
| coding | 9, 10, 11, 13, 18 | none |
| supervisor | 9, 10, 11, 13, 21 | none |
| job-search | 9, 10, 11, 13, 17, 21 | none |
| study-prep | 9, 10, 11, 12, 13, 16 | none |

Each console uses a small, declared ramp; no giant button/field text and no
sub-8px text was measured. Research's ramp is unchanged by the palette work.
