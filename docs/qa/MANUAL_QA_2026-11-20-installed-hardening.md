# Manual QA — installed builds after the security-hardening wave (2026-11-20)

Executed against the **installed** packages, not the checkout: the service that
answered each request is the one under `/usr/lib/peerforge`, `/opt/…` or the
user unit. No simulated backend.

## Installed identity

| Package | Installed version | Served commit | Build tree |
|---|---|---|---|
| peerforge-adverge (research) | 9.10.17 | `245d891` | clean, `dirty:false` in `BUILD_INFO.json` |
| peerforge-adverge-coding | 9.10.20 | `8aa60fa` | clean |
| supervisor-prep | 0.1.13 | `02ffedb` | clean |
| peerforge-job-search | 0.2.14 | — (job package carries no BUILD_INFO) | |
| study-prep | 1.5.20 | — | |

`dpkg` reports all five installed; the three HTTP services were restarted and
answer on their documented loopback ports (8593, 8765, 9184).

## Checks and observed results

| # | Check | Result |
|---|---|---|
| 1 | Research page + API render in Chromium | 200, title `Research — PeerForge Adverge`, no console error, no horizontal overflow |
| 2 | Coding page renders | 200, title `Overview · home — PeerForge Adverge`, no console error, no overflow |
| 3 | Supervisor home renders | 200, title `supervisor-prep — Home`, no console error, no overflow |
| 4 | Research security headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, CSP `default-src 'self' … frame-ancestors 'none'` |
| 5 | Coding security headers | nosniff, `X-Frame-Options: DENY`, referrer policy, CSP incl. `frame-ancestors 'none'`, `Cache-Control: no-store`, `Set-Cookie: pf_console_session=…; HttpOnly; SameSite=strict` |
| 6 | Coding page contains no API key | `GET /` returned zero occurrences of the key marker; bearer auth still required for the API (unauth `POST /api/v3/run` → 401) |
| 7 | Supervisor page headers | nosniff, `X-Frame-Options: DENY`, referrer policy, CSP `frame-ancestors 'none'` on `/home`, `/mission-control`, `/settings` |
| 8 | Non-loopback bind is refused | `peerforge serve --host 0.0.0.0` exits with the named risk and the `--allow-remote-bind` opt-in; defaults stay loopback |
| 9 | Study wiki traversal probe | `GET /concept/../../../README` → **404** (was 200/161 KB); encoded and double-encoded variants → 404; normal page → 200 with headers |
| 10 | Secret hygiene | five `.env`/credential files are `0600`, credential dirs are not group/world writable; the scanner (`scripts/check_secrets.py`, md5 `156f5f15…` in all five) is clean over every tree; the deb builds run it before packaging |
| 11 | Rotation record | `supervisor-prep/docs/SECURITY_KEY_ROTATION.md` names the keys to rotate, the two backup refs that retain the deleted `.env` commits, the rotation steps and the decision that the refs are not deleted before rotation |
| 12 | Suites on the shipped trees | research 1230 passed / 1 skipped; coding 1187 / 1 skipped; supervisor 6043 + 38 xfailed; job-search 2728 / 8 skipped; study 624 |

## Still open after this record (operator or next-wave decisions)

1. **Rotate the supervisor `DEEPSEEK`/`OPENROUTER` keys** — they remain live in
   `.env`/the provider store and in the backup refs until the operator performs
   §3 of the rotation document. Code cannot rotate a provider key.
2. **Hard spend ceilings are still unarmed by default** (research budget
   `max_cost_usd: null`, coding's budget file is display-only). Arming a number
   is a policy decision; the honest `unarmed` state is reported.
3. **Remaining P3 backlog from the environment-exposure triage**: no rate
   limiting on the loopback consoles, supervisor/job dependency pins and SCA are
   not enforced, the Strata sub-library's own web UI headers were not re-audited,
   and one research 500-adjacent fact reader still echoes exception text in its
   200 `unreadable` payload (PART 349/350 fact shapes).
4. **No v9.9 runner ports** (supervisor/job/study) — specification-only by the
   v1.5 plan (§9.3); their Parts say `ported: false`.
5. **History hygiene**: the supervisor backup refs and `*.git.broken-*` tree are
   deliberately retained; removing/rewriting them is the operator's call after
   rotation and a backup.
