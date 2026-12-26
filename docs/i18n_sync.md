# i18n and Multi-Tab Sync (`gui/frontend/i18n.js`, `sync.js`, `sw.js`)

## Localisation

- PART 376 quoted 470 catalogue keys; the PART 373 GAP wave (UI-10, CITE-08,
  CITE-09, STEER-10, UI-05) added 15. PART 401 added eleven stage-matrix keys.
  The Library report reader added eleven (`docs.reports*`, `hub.read_*`, the
  filter/refresh words), still at exact parity between the two locales.
- `i18n.js` holds `STRINGS = {en: {…}, fr: {…}}`, 607 keys each, and the two
  tables carry the same key set — `missingKeys(locale)` reports a gap instead of
  rendering it. The 2026-12-15 progress-dock pass added nine keys
  (`progress.dock.*`) for the pipeline caption, activity states and baseline
  idle label. The 2026-12-18 final-output pass added eleven keys
  (`research.workbench.{download_md,download_html,download_tex,
  download_tex_error,download_tex_blockers,print_pdf,styles,diagnostics,interactive_deliverable,
  formal_artifacts,formal_note,figures}`) for the modal actions, disclosures
  and LaTeX download, plus two paper-grounding keys
  (`research.workbench.{paper_grounding,paper_grounding_status}`).
  The 2026-12-23 ask-composer pass added one (`research.ask.advanced`) for the
  Advanced disclosure that now holds the mode, effort and utility controls.
  The 2026-12-24 inspector pass added three keys (`inspector.title`,
  `inspector.close`, `inspector.select_hint`) for the closable inspector's
  title, close control and selection hint.
- `t(key, locale)` returns the locale's value, then English, then the key itself.
  `setLocale()` persists to `localStorage` inside a guarded `try/except`, so
  private browsing degrades to an in-memory locale and never throws.
- `applyToDom(root)` translates `data-i18n` text and `data-i18n-title` tooltips.
  Without the second one a translated control pointed at an English explanation,
  which is worse than an untranslated control: the words disagree with the thing
  they describe.
- Modules that compose text in JavaScript read a key with their own English
  literal as the fallback (`function tr(key, fallback)`) and re-render on the
  `pf:locale` event from the arguments of their last render — `hub.js` keeps
  `(host, destination, ctx, deps)`, `rail-tiers.js` keeps
  `(rail, destinationId, state)`, the status badges keep their payloads. A
  locale change never needs a page reload and never loses the rail's open groups.

### The boundary, stated in the interface and here

| Translated | Not translated |
| --- | --- |
| Header destinations and their hints, the theme and language controls | Panel labels and their hints (`nav.js` `PANELS`, ~80 + ~80) |
| Hub title, lede, step labels, and the two words that replace a call to action whose surface this build does not mount (`hub.unbuilt`, `hub.unbuilt_detail`) | The hub's advice sentences (`hub.js` `nextAction`, 16 branches) |
| Inspector title, its close control and the two hints (selection, closed) | The inspector's fact rows and group headings (`inspector.*` group labels) |
| Rail groups, Advanced, the unbuilt disclosure | The cost line (`hub.js` `costLine`) |
| Status strip labels and the words it can name (`idle`, `none`, `configured`, `keys`) | The `run` and `workspace` strip values, which nothing paints yet |
| Panel titles, panel state words, the research surface | — |
| The composer's source/depth/output/run-mode controls and their options, the plan panel's chrome, the workbench tabs and the header's plan/run-mode/source line | The plan's question prose (it is the server's plan, not console chrome) |

The language control's tooltip lists the boundary in both locales, so a French
reader learns it from the interface. Closing it needs a translator, not a key
table: the remaining strings are prose with conditions ("a harness without its
key cannot be dispatched"), several of them interpolated.

## Multi-tab sync

- `sync.js`: `BroadcastChannel` leader election (lowest id wins, heartbeat,
  dead-leader timeout). The leader owns the EventSource and rebroadcasts payloads;
  followers render from broadcasts. No `BroadcastChannel` means an explicit
  single-tab fallback, never silent divergence.
- A panel closes its `EventSource` after the first frame. Six connections per
  host are all a browser gives one origin, and leaving twelve streams open made
  the console hang after five panels (PART 341).

## Service worker

- `sw.js`: cache `peerforge-v1`, cache-first for static assets, network-first for
  `/api/*` with an offline 503 JSON fallback, old caches dropped on activate.
  Registered from `index.html`.

## Adding a locale

Add the table under `STRINGS`, add the tag to `SUPPORTED`, and run
`missingKeys('<tag>')` until it is empty — the check that keeps a half-translated
locale from shipping as a silent mixture of two languages.
