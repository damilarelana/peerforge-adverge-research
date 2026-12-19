# AC agent plan

The AC engine has one plan object per mode. It answers which exact agents run,
in what order, with what default and fallback, before dispatch.

```mermaid
flowchart LR
  Roster[Agent roster + health] --> Resolver[Plan resolver]
  Mode[mode config] --> Resolver
  Session[per-run override] --> Resolver
  Resolver --> Plan[Plan object]
  Plan --> Engine[AC engine]
  Plan --> UI[Agents surface]
  Engine --> Receipt[planned + actual attempts]
```

## Contract

- `pool`: eligible agents, roster order.
- `selected`: exact dispatch set; never silently expanded.
- `min_agents` / `max_agents`: bounds; invalid combinations refuse.
- `preferred_agent`: solo's first attempt.
- `fallback_agents`: ordered solo retry list; every attempt is recorded.
- `roles`: role-mode slots; a role outside the selected set refuses.
- `sequence`: ordered chain for sequential; fewer than two refuses with `E_SEQ_EMPTY`.
- `source` and `warnings`: where the plan came from and what blocks it.

Read: `GET /api/v3/agent-plan`. Save one mode plan atomically: `POST /api/v3/agent-plan`. A read makes
no model call and reads no credential. A per-run override is session-only;
only Save as mode default writes the mode config.

## Surface

**Settings → Agents**. Resolver: `adverge/membership/agent_plan.py`. The editor must show roster/status, pool,
min/max, preferred, fallback order, sequence, exact preview, warnings, Save and
Reset. The composer may show a compact read-only summary; it must not duplicate
the editor.

## Known boundary in this repo (research)

- The Last run card reads the newest run record and shows planned vs actual; it is read-only and refreshes on page load.
- Relay/sidekick/reviewer slots are visible; some engines still resolve role agents through their own role path.
- The native window is the fallback web console; it has no native plan editor or save.
- A one-run override is available in the research composer and API.

## Completion evidence (2026-12-02)

- Full suite: 3020 passed, 3 skipped.
- Debian: `build/peerforge-adverge_9.10.43_amd64.deb`.
- Web plan page manually exercised in live Chromium against the running console: exact preview, warnings, Save/Reset and disabled/role handling; no saved plan was altered.

The remaining boundaries are product refinements, not missing last-run evidence.
