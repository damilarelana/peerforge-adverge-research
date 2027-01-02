/* PeerForge Adverge — settings partition (PART 323 §323.8).
 *
 * The repository's effective configuration is 89 leaf keys. Rendered as one
 * page of 89 controls that is the "clustered like Salesforce" surface the
 * review named: every row is visible, so nothing is salient, and the four keys
 * a person actually sets are somewhere in the middle of the scroll.
 *
 * This module is the partition, stated as data so it can be checked rather than
 * argued about:
 *
 *   section   one of five. A section is a page: it has a heading, one sentence
 *             saying what it governs, its everyday rows, and exactly one
 *             Advanced disclosure holding the rest.
 *   group     a prefix of config keys (e.g. `references.`, `grader_gate.`)
 *             with a tier, a human title and one sentence of consequence.
 *   override  a single key whose label, hint or tier differs from its group.
 *   live      a section whose rows sit under a table read from a route
 *             (`providers` → /api/v3/providers/status), because the facts that
 *             matter there are per-harness and change without a config edit.
 *
 * Rules the gate in `scripts/gui/audit_settings_map.py` enforces:
 *
 *   1. Every leaf key in `adverge/config.json` resolves to exactly one group,
 *      by longest matching prefix. An unclassified key fails the gate, which is
 *      how the next setting added to the file cannot be forgotten.
 *   2. At most six everyday (`primary`) rows per section. A seventh everyday
 *      row is not a bigger page, it is a page with no everyday rows.
 *   3. Every group has a title of at most 40 characters and a hint that names
 *      the consequence of changing it.
 *   4. Tier is a property of the key, not of the page: a key demoted in an
 *      override must not still be listed as primary elsewhere.
 *
 * What this module is not: it does not read or write configuration. It knows
 * nothing about the running process. `settings-page.js` renders it against a
 * payload, and this build is read-only by design (§323.8.3).
 */
(function (global) {
  "use strict";

  var SECTIONS = [
    {
      id: "providers",
      title: "Providers & routing",
      lede: "Which harnesses may run, their harness route (provider record + model, including each harness's Task Tree role), and whether the key each one needs is present.",
      live: "providers",
      groups: [
        /* PART 471: the matrix cells are data, not everyday rows. Each harness
         * contributes five leaves (`enabled`, `harness`, `llm`, `notes`,
         * `updated_at`); rendered as primary they put 31 rows in the first
         * settings section and buried the one decision a person makes here.
         * The cells are authored in the Provider matrix editor; in Settings
         * they belong under Advanced, and the everyday row is whether the
         * matrix decides dispatch. The partition gate (`scripts/gui/
         * audit_settings_map.py`, run by `tests/test_part471_partition.py`)
         * fails when a section exceeds six primary rows. */
        { prefix: "agent_matrix.cells.", tier: "advanced", title: "Matrix cells",
          hint: "One enabled/harness/llm/notes row per harness. Edited in the Provider matrix, not here; a run records the revision it dispatched under." },
        { prefix: "agent_matrix.", tier: "advanced", title: "Agent matrix",
          hint: "Whether the matrix decides dispatch, and which revision of it is loaded. An unconfigured matrix falls back to the roster." },
        { prefix: "agent_membership.llm_circuit.", tier: "advanced", title: "Provider circuit breaker",
          hint: "How many provider failures open the circuit, how long it stays open, and how many probes close it." }
      ],
      overrides: {
        "agent_matrix.enabled": { label: "Matrix decides dispatch", tier: "primary",
          hint: "On: only harnesses the matrix enables may run. Off: the roster is the dispatch list, and every cell is unconfigured." },
        "agent_matrix.revision": { label: "Matrix revision", tier: "advanced",
          hint: "Increments on every matrix edit; a run records the revision it dispatched under." }
      }
    },
    {
      id: "sources",
      title: "Sources & ingestion",
      lede: "What a run may read, how much of it, and where curated sources live on disk.",
      groups: [
        { prefix: "references.", tier: "primary", title: "Curated sources",
          hint: "The shelf a run is given: its directory, its capacity, and how much of it reaches the prompt." },
        { prefix: "frontier.", tier: "advanced", title: "Benchmark frontier",
          hint: "Where frontier benchmark tasks are kept and how often they refresh; change only when running your own benchmark set." },
        // PART 340 §340.7 — the research capability, classified like every other key.
        { prefix: "retrieval.", tier: "advanced", title: "Deep research",
          hint: "Whether the research loop runs, which sources it may read, its budget, and the compounding layers it records." },
  { prefix: "paper_guidance.", tier: "advanced", title: "Paper-guided exploration",
    hint: "PESTO-inspired paper-graph decision tasks and rubric-scored candidate steps; candidates are unverified proposals, never evidence claims." },
  { prefix: "context_field.", tier: "advanced", title: "Long-context field",
    hint: "SGF-inspired fixed prompt field, exact orbital memory and query-based recall stacked on the existing context plan and window fitter." }
      ],
      overrides: {
        "references.dir": { label: "Shelf directory", tier: "primary",
          hint: "Where curated files, images and link snapshots are stored; relative to the project root." },
        "references.max_items": { label: "Maximum items", tier: "primary",
          hint: "Refuses the next add once the shelf reaches this many items. A refusal names the limit; nothing is dropped." },
        "references.context_reference_chars": { label: "Context budget (characters)", tier: "primary",
          hint: "How many characters of shelf text reach the generator; the remainder is reported as omitted, never silently cut." },
        "references.allow_private_links": { label: "Allow private-address links", tier: "primary",
          hint: "Lets a link point at localhost or a private range. Off means a shelf cannot be aimed at your own machine." },
        "references.min_chars": { label: "Minimum useful text", tier: "advanced",
          hint: "A fetched page shorter than this is recorded as empty rather than as content." },
        "references.max_bytes": { label: "Shelf capacity (bytes)", tier: "advanced",
          hint: "Total bytes the shelf may hold; a refusal names the limit." },
        "references.max_item_bytes": { label: "Per-item limit (bytes)", tier: "advanced",
          hint: "Largest single file the shelf accepts; the upload box refuses anything bigger before sending." },
        "frontier.enabled": { tier: "primary", label: "Refresh benchmark frontier" }
      }
    },
    {
      id: "verification",
      title: "Verification & integrity",
      lede: "What has to pass before a result is called verified, and which structural checks run.",
      groups: [
        { prefix: "grader_gate.", tier: "primary", title: "Grader gate",
          hint: "Runs the grader before a result is accepted; the timeout and truncation are what it costs." },
        { prefix: "benchmark_calibration.", tier: "advanced", title: "Calibration bands",
          hint: "How much measured change counts as signal rather than noise; changing these changes which results are called real." },
        { prefix: "heterogeneous_reviewer.", tier: "advanced", title: "Heterogeneous reviewer",
          hint: "Sends selected stages to a different model family; off by default because it doubles review cost." },
        { prefix: "architecture_gate.", tier: "advanced", title: "Architecture gate",
          hint: "Blocks a change that violates the declared layer map; the manifest names the rules." },
        { prefix: "architecture.", tier: "advanced", title: "Layer enforcement",
          hint: "Startup checks on import cycles and layer breaches. Enforcing on startup makes a broken tree fail early." },
        { prefix: "epistemic.", tier: "advanced", title: "Epistemic grounding",
          hint: "Filters defensive and ungrounded lines out of the report; advisory records stay recorded either way." },
        { prefix: "protocol_conformance.", tier: "advanced", title: "Protocol conformance",
          hint: "Checks that each run traversed the declared phases instead of skipping a gate." },
        { prefix: "verification.", tier: "advanced", title: "Verification probes",
          hint: "Extra probes around the verification step; each probe is time spent per run." },
        { prefix: "task_kind.", tier: "advanced", title: "Task-kind preflight",
          hint: "The deterministic domain gate and its keyword sets. Advisory unless preflight is 'refuse'; a refused prompt is blocked before any model call." }
      ],
      overrides: {
        "grader_gate.enabled": { label: "Run the grader", tier: "primary" },
        "grader_gate.timeout_s": { label: "Grader timeout (seconds)", tier: "primary" },
        "benchmark_calibration.enabled": { label: "Measure calibration", tier: "primary",
          hint: "Records whether a measured gain is inside the noise band before it is called an improvement." },
        "benchmark_calibration.noise_threshold": { label: "Noise threshold", tier: "primary",
          hint: "A change smaller than this fraction is reported as noise." }
      }
    },
    {
      id: "agents",
      title: "Agents",
      lede: "Which agents each AC mode runs: pool, order, solo fallback, and Task Tree lead/helper role slots with each harness's provider/model route.",
      live: "agents",
      groups: [
        { prefix: "modes.", tier: "advanced", title: "Mode agent plans",
          hint: "One plan per mode: pool, minimum, preferred agent, fallback, role slots. Task Tree maps each selected harness to lead/helper roles and reads the route from Providers & routing." }
      ],
      overrides: {}
    },
    {
      id: "workflow",
      title: "How a run behaves",
      lede: "Rounds, agents, loss handling, learning capture and the harnesses that execute each step.",
      groups: [
        { prefix: "agent_membership.", tier: "advanced", title: "Agents and rounds",
          hint: "How many rounds a run takes, when an agent is replaced, and what counts as losing the last agent." },
        { prefix: "agent_membership.loss_policy.", tier: "advanced", title: "Loss policy",
          hint: "What happens when an agent disappears mid-phase: who continues, and when a human is asked." },
        { prefix: "agent_membership.telemetry.", tier: "advanced", title: "Membership telemetry",
          hint: "How often agent state is emitted and when it is called stale." },
        { prefix: "research_targeting.", tier: "advanced", title: "Research targeting",
          hint: "How many topics one run pursues, and whether it re-targets as evidence arrives." },
        { prefix: "learning_capture.", tier: "advanced", title: "Learning capture",
          hint: "Whether lessons are written after a run and how many are injected into the next one." },
        { prefix: "session_branch.", tier: "advanced", title: "Session branching",
          hint: "Forking a session for exploration; the default keeps exploration out of the main line." },
        { prefix: "cross_round_hygiene.", tier: "advanced", title: "Cross-round hygiene",
          hint: "Clears stale context between rounds; enforcing it costs a re-read per round." },
        { prefix: "coverage_injection.", tier: "advanced", title: "Coverage injection",
          hint: "Injects missing-coverage notes into the next generation step." },
        { prefix: "context_offload.", tier: "advanced", title: "Context offload",
          hint: "Moves long context to disk above a threshold; the directory is where it lands." },
        { prefix: "config_receipts.", tier: "advanced", title: "Config receipts",
          hint: "Records who changed which configuration value; a run without a receipt cannot be reproduced." },
        { prefix: "skill_harvest.", tier: "advanced", title: "Skill harvesting",
          hint: "Promotes a verified procedure into a reusable skill after enough validations." },
        { prefix: "skill_loading.", tier: "advanced", title: "Skill loading",
          hint: "Where skills are read from at run start." },
        { prefix: "harness_opt.", tier: "advanced", title: "Harness limits",
          hint: "Timeouts, truncation and state caps for the execution harnesses; raise them only for a task that genuinely needs it." }
      ],
      overrides: {
        "agent_membership.max_rounds": { label: "Rounds per run", tier: "primary",
          hint: "Upper bound on generate/critique/revise cycles. More rounds means slower and more thorough." },
        "agent_membership.verify_command": { label: "Verify command", tier: "primary",
          hint: "The command a run must pass before its result counts as verified; empty means none is configured." },
        "research_targeting.enabled": { tier: "primary", label: "Re-target as evidence arrives" },
        "research_targeting.max_topics": { label: "Topics per run", tier: "primary" },
        "learning_capture.enabled": { tier: "primary", label: "Write lessons after a run" },
        "learning_capture.max_injected": { label: "Lessons injected", tier: "primary" },
        "learning_capture.min_confidence": { label: "Minimum lesson confidence", tier: "advanced",
          hint: "A lesson below this confidence is stored but not injected." },
        "agent_membership.enabled": { tier: "advanced", label: "Agent membership" }
      }
    },
    {
      id: "interface",
      title: "Interface",
      lede: "How dense the workspace is, which groups start open, and which optional surfaces are on.",
      groups: [
        { prefix: "ui.", tier: "primary", title: "Density and disclosure",
          hint: "Rail tier cap, list render cap, open groups and the tooltip gate; the tooltip gate cannot be switched off." },
        { prefix: "v96_union.", tier: "advanced", title: "Optional surfaces",
          hint: "Badges, the status bar, the branch explorer and the event streams they subscribe to." }
      ],
      overrides: {
        "ui.tooltip_gate": { label: "Tooltip gate", tier: "advanced",
          hint: "Fails the build when a control ships without a tooltip. Off is not supported." },
        "ui.list_render_cap": { label: "Rows rendered per list", tier: "primary" },
        "ui.rail_tier_cap": { label: "Always-visible rail links", tier: "advanced" }
      }
    }
  ];

  function titleFromKey(key) {
    var tail = String(key).split(".").pop() || key;
    return tail.replace(/_/g, " ").replace(/(^|\s)([a-z])/g, function (match, space, letter) {
      return space + letter.toUpperCase();
    });
  }

  /* Longest matching prefix wins, so `agent_membership.loss_policy.` beats
   * `agent_membership.` regardless of declaration order. */
  function groupFor(key) {
    var best = null;
    SECTIONS.forEach(function (section) {
      section.groups.forEach(function (group) {
        if (String(key).indexOf(group.prefix) !== 0) { return; }
        if (!best || group.prefix.length > best.group.prefix.length) {
          best = { section: section, group: group };
        }
      });
    });
    return best;
  }

  function entryFor(key) {
    var found = groupFor(key);
    if (!found) { return null; }
    var override = (found.section.overrides || {})[key] || {};
    return {
      key: key,
      section: found.section.id,
      group: found.group.prefix,
      tier: override.tier || found.group.tier,
      label: override.label || titleFromKey(key),
      hint: override.hint || found.group.hint
    };
  }

  /* Rows for one section, split into what is visible and what is behind the
   * Advanced disclosure. `values` is the payload's config object; a key the
   * payload does not carry renders as unknown rather than as an empty value. */
  function rowsFor(sectionId, keys) {
    var section = sectionById(sectionId);
    if (!section) { return { primary: [], advanced: [] }; }
    var primary = [];
    var advanced = [];
    (keys || []).forEach(function (key) {
      var entry = entryFor(key);
      if (!entry) { return; }
      if (entry.section !== sectionId) { return; }
      (entry.tier === "primary" ? primary : advanced).push(entry);
    });
    primary.sort(function (a, b) { return a.label < b.label ? -1 : 1; });
    advanced.sort(function (a, b) { return a.key < b.key ? -1 : 1; });
    return { primary: primary, advanced: advanced };
  }

  function sectionById(id) {
    for (var i = 0; i < SECTIONS.length; i += 1) {
      if (SECTIONS[i].id === id) { return SECTIONS[i]; }
    }
    return null;
  }

  function validate(keys) {
    var problems = [];
    var seen = Object.create(null);
    (keys || []).forEach(function (key) {
      var entry = entryFor(key);
      if (!entry) { problems.push("unclassified: " + key); return; }
      if (seen[key]) { problems.push("classified twice: " + key); }
      seen[key] = entry.section;
    });
    SECTIONS.forEach(function (section) {
      var primary = 0;
      Object.keys(seen).forEach(function (key) {
        if (seen[key] === section.id && entryFor(key).tier === "primary") { primary += 1; }
      });
      if (primary > 6) {
        problems.push("section " + section.id + " has " + primary + " primary rows (max 6)");
      }
      if (!section.groups.length) { problems.push("section " + section.id + " has no groups"); }
      section.groups.forEach(function (group) {
        if (!group.title || group.title.length > 40) {
          problems.push("group " + group.prefix + " needs a title of at most 40 characters");
        }
        if (!group.hint || group.hint.length < 20) {
          problems.push("group " + group.prefix + " needs a hint that names the consequence");
        }
      });
    });
    return { ok: problems.length === 0, problems: problems };
  }

  function summary(keys) {
    var counts = {};
    SECTIONS.forEach(function (section) {
      var rows = rowsFor(section.id, keys);
      counts[section.id] = { primary: rows.primary.length, advanced: rows.advanced.length };
    });
    return counts;
  }

  var api = {
    SECTIONS: SECTIONS,
    entryFor: entryFor,
    groupFor: groupFor,
    rowsFor: rowsFor,
    sectionById: sectionById,
    summary: summary,
    titleFromKey: titleFromKey,
    validate: validate
  };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  /* Assigned in both environments on purpose: the page looks this up on the
   * global at render time, and a test that requires the module must not have to
   * remember to publish it." */
  global.AdvergeSettingsMap = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
