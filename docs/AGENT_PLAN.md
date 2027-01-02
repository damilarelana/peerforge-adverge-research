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
- `roles`: role-mode slots; a role outside the selected set refuses. For
  `swarm_tasktree` the slots are dynamic: one `lead` plus
  `helper-1..helper-(N-1)` for `N` selected harnesses. Every selected harness
  fills exactly one slot; choosing a harness already used in another slot swaps
  the two slots in the editor. Duplicate harnesses, unknown role names,
  out-of-range helper slots, an agent outside the selected set, or a Task Tree
  team smaller than `lead + 1 helper` are refused at save time. The resolver
  fills missing slots deterministically and reports stale/duplicate saved roles
  as warnings.
- `sequence`: ordered chain for sequential; fewer than two refuses with `E_SEQ_EMPTY`.
- `source` and `warnings`: where the plan came from and what blocks it.

Read: `GET /api/v3/agent-plan`. The response also carries `routes` (each
harness's provider id, route model, bound/schedulable state and last error —
never a key value) and `routes_error` when the route table could not be read,
so the Task Tree role slots can show the provider/model that will serve each
harness. Save one mode plan atomically: `POST /api/v3/agent-plan`. A read makes
no model call and reads no credential. A per-run override is session-only;
only Save as mode default writes the mode config.

`GET /api/v3/providers/routes` and its save/unbind replies include a `task_tree`
snapshot (`roles`, `selected`, `source`, `by_harness`) and each route row carries
`task_tree_roles`; the Providers & routing table shows the Task Tree role column
and links to Settings → Agents, so binding a provider/model shows its task-tree
impact. Changing a role in Settings → Agents does not rewrite a harness route;
changing a route takes effect on the next Task Tree run.

## Surface

**Settings → Agents**. Resolver: `adverge/membership/agent_plan.py`. The editor must show roster/status, pool,
min/max, preferred, fallback order, sequence, exact preview, warnings, Save and
Reset. For `swarm_tasktree`, the centre pane edits Task Tree team size (minimum
agents = lead + helpers) and the Lead/helper role slots with each role's harness
route preview; preferred/fallback controls are hidden because the mode does not
read them. The composer shows a compact read-only summary (for Task Tree it
names the role→harness assignment) and links to the one editor; it must not
duplicate the editor.

## Known boundary in this repo (research)

- The Last run card reads the newest run record and shows planned vs actual; it is read-only and refreshes on page load.
- Relay/sidekick/reviewer slots are visible; some engines still resolve role agents through their own role path.
- The native window is the fallback web console; it has no native plan editor or save.
- A one-run override is available in the research composer and API.
- Task Tree role→provider/model routing reads `harness_mappings.json` first,
  then the matrix cell's configured provider record. A harness without either
  route is refused before the board is created; fix it in Providers & routing
  rather than relying on the global synthesis route.
- Task Tree direct completions use the routed provider record/model; they do
  not spawn the harness CLI, so harness-specific CLI flags/environment are not
  part of the Task Tree execution path (use a CLI-harness mode for that).

## Completion evidence (2026-12-02)

- Full suite: 3020 passed, 3 skipped.
- Debian: `build/peerforge-adverge_9.10.43_amd64.deb`.
- Web plan page manually exercised in live Chromium against the running console: exact preview, warnings, Save/Reset and disabled/role handling; no saved plan was altered.

The remaining boundaries are product refinements, not missing last-run evidence.
