/* /peerforge-adverge-research/gui/frontend/research-workbench.js
 * PART 373 — the research workbench: tree, report, evidence.
 *
 * The shell's three panes are rail / main / inspector. This module is the
 * *inside* of the Research destination, and it keeps the same grammar at one
 * scale down:
 *
 *   left    the run's own tree (question -> round -> source), never an agent
 *           graph the retrieval loop does not have
 *   centre  the report, with a claim pill on every extracted sentence
 *   right   the evidence drawer for the selected node or claim
 *
 * It owns no stream and no state file. `research-panel.js` receives the status
 * frame and dispatches `pf:research-state`; this module fetches the two
 * artifacts (tree, report) when the task or the report stamp changes. A fetch
 * that fails leaves the last honest frame on screen and says so in the strip.
 *
 * The report is rendered from structured JSON, not from markdown. The markdown
 * is the export; the screen is built from the same claim_source_map the export
 * prints, so a pill and a citation cannot disagree.
 */
(function (global) {
  "use strict";

  var API = "/api/v3/research";
  var REFERENCES_API = "/api/v3/references";
  var state = null;
  var taskId = "";
  var stamp = "";
  var tree = null;
  var report = null;
  /* GAP-UI-05: the prefab cards for this run's cited sources, fetched beside
   * the report. They are a bounded projection (title/authors/source/
   * verification/URL); the drawer prints the card, not the raw record. */
  var cards = [];
  /* GAP-CITE-08: the last DOI->open-access answer, keyed by the DOI it was
   * asked about so a stale answer cannot be shown under a different source. */
  var oa = null;
  var selected = "root";
  var evidence = null;
  var tab = "findings";
  var pending = false;
  var finalOpen = false;
  var finalPending = false;
  var finalOverlay = null;
  var finalDialog = null;
  var stylePane = null;
  var finalFrame = null;
  var finalMessageHandler = null;
  var finalKeyHandler = null;
  var finalReturnFocus = null;
  var finalOpenedStamp = "";
  var FINAL_TERMINAL = { completed: 1, halted: 1, failed: 1, error: 1 };
  var lastError = "";
  var finalNotice = "";
  var TAB_KEYS = [
    ["findings", "Findings", "research.workbench.findings"],
    ["activity", "Activity", "research.workbench.activity"],
    ["gaps", "Gaps", "research.workbench.gaps"]
  ];

  function t(key, fallback, vars) {
    var api = global.PeerForgeI18n;
    var text = (api && api.t) ? api.t(key) : null;
    if (!text || text === key) { text = fallback || key; }
    return String(text).replace(/\{(\w+)\}/g, function (_m, name) {
      return vars && vars[name] !== undefined ? vars[name] : "";
    });
  }

  /* One place builds the header's second line. Rendering it twice (shell and
   * update) is how the two spells drifted apart, and a bare "live" token is
   * not a label a French reader can use. */
  function metaText() {
    return [
      state && state.plan_version
        ? t("research.workbench.plan_version", "plan v{v}",
            { v: state.plan_version })
        : "",
      state && state.run_mode
        ? t("research.run_mode." + state.run_mode, state.run_mode)
        : "",
      state && state.source_types
        ? sourceTypeLabel(state.source_types.length)
        : ""
    ].filter(Boolean).join(" \u00b7 ");
  }

  function el(tag, cls, text) {
    var node = global.document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function clear(node) {
    while (node && node.firstChild) { node.removeChild(node.firstChild); }
  }

  function postJSON(path, body) {
    return global.fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (res) {
      return res.json().then(function (payload) {
        return { ok: res.ok, status: res.status, body: payload };
      });
    });
  }

  function payloadOf(body) {
    return (body && body.payload) || body || {};
  }

  function mountRoot() {
    var node = global.document.querySelector("[data-role='workbench']");
    if (!node || node.getAttribute("data-mounted") === "1") { return node; }
    node.setAttribute("data-mounted", "1");
    node.appendChild(el("p", "pf-workbench-empty",
      t("research.workbench.empty", "No run loaded.")));
    return node;
  }

  function shell(root) {
    clear(root);
    root.classList.add("pf-workbench");
    var head = el("div", "pf-workbench-head");
    var title = el("div", "pf-workbench-title");
    var question = el("span", "pf-workbench-question", headingText());
    question.title = headingText();
    title.appendChild(question);
    title.appendChild(el("span", "pf-workbench-meta", metaText()));
    head.appendChild(title);
    var tabs = el("div", "pf-workbench-tabs");
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", t("research.workbench.tabs", "Research views"));
    TAB_KEYS.forEach(function (row) {
      var button = el("button", "pf-workbench-tab" + (tab === row[0] ? " is-active" : ""),
        t(row[2], row[1]));
      button.type = "button";
      /* The label is re-read on every render; `data-tab` is the stable identity
       * a locale change must not lose (the visible word is not an identity). */
      button.id = "pf-workbench-tab-" + row[0];
      button.setAttribute("role", "tab");
      button.setAttribute("data-tab", row[0]);
      button.setAttribute("aria-controls", "pf-workbench-reading");
      button.setAttribute("aria-selected", tab === row[0] ? "true" : "false");
      button.setAttribute("tabindex", tab === row[0] ? "0" : "-1");
      button.addEventListener("click", function () { tab = row[0]; render(); });
      tabs.appendChild(button);
    });
    tabs.addEventListener("keydown", function (event) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      var buttons = Array.prototype.slice.call(tabs.querySelectorAll("[role='tab']"));
      var index = buttons.indexOf(event.target);
      if (index < 0 || !buttons.length) return;
      var next = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {
        next = (index + 1) % buttons.length;
      } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
        next = (index - 1 + buttons.length) % buttons.length;
      } else if (event.key === "Home") {
        next = 0;
      } else if (event.key === "End") {
        next = buttons.length - 1;
      }
      if (next < 0) return;
      event.preventDefault();
      tab = buttons[next].getAttribute("data-tab");
      render();
      var target = root.querySelector(".pf-workbench-tab[data-tab='" + tab + "']");
      if (target && target.focus) { target.focus(); }
    });
    head.appendChild(tabs);
    var finalButton = el("button", "pf-final-open",
      t("research.workbench.final_output", "Final output"));
    finalButton.type = "button";
    finalButton.setAttribute("data-role", "final-open");
    finalButton.setAttribute("aria-haspopup", "dialog");
    finalButton.addEventListener("click", function () { openFinal(false); });
    head.appendChild(finalButton);
    root.appendChild(head);
    var body = el("div", "pf-workbench-body");
    body.appendChild(el("div", "pf-workbench-tree", ""));
    var reading = el("div", "pf-workbench-reading", "");
    reading.id = "pf-workbench-reading";
    reading.setAttribute("role", "tabpanel");
    reading.setAttribute("aria-labelledby", "pf-workbench-tab-" + tab);
    body.appendChild(reading);
    body.appendChild(el("div", "pf-workbench-evidence", ""));
    root.appendChild(body);
    var strip = el("p", "pf-workbench-strip");
    strip.setAttribute("role", "status");
    root.appendChild(strip);
    return root;
  }

  function renderTree(host) {
    clear(host);
    host.appendChild(el("h3", "pf-workbench-pane-title", t("research.workbench.tree", "Investigation")));
    if (!tree || !tree.nodes || !tree.nodes.length) {
      host.appendChild(el("p", "pf-empty", t("research.workbench.no_tree",
        "No tree yet. Start a run from the composer.")));
      return;
    }
    var list = el("ul", "pf-tree");
    list.setAttribute("role", "tree");
    list.setAttribute("aria-label", t("research.workbench.tree", "Investigation"));
    /* The hint is a real key, not a hover-only decoration: a roving tabindex
     * makes one row reachable by Tab, so the arrow keys are how a keyboard
     * user reaches the rest, and the tree has to say so. */
    list.title = t("research.workbench.tree_hint",
      "Use Up and Down to move between rows; Enter opens the evidence.");
    var byParent = {};
    tree.nodes.forEach(function (node) {
      (byParent[node.parent || ""] = byParent[node.parent || ""] || []).push(node);
    });
    function appendNode(node, depth) {
      var item = el("li", "pf-tree-node pf-tree-" + node.kind +
        (node.id === selected ? " is-selected" : ""));
      item.setAttribute("role", "treeitem");
      item.setAttribute("tabindex", node.id === selected ? "0" : "-1");
      item.setAttribute("aria-level", String(depth + 1));
      item.style.paddingLeft = (depth * 12) + "px";
      item.setAttribute("data-node", node.id);
      item.title = node.label + " — " + node.id;
      var glyph = el("span", "pf-tree-glyph", glyphFor(node.status));
      item.appendChild(glyph);
      item.appendChild(el("span", "pf-tree-label", node.label));
      item.addEventListener("click", function () { select(node.id); });
      item.addEventListener("keydown", function (event) {
        var key = event.key;
        if (key === "Enter" || key === " ") {
          event.preventDefault(); select(node.id);
          return;
        }
        /* A roving tabindex leaves one row reachable by Tab, so the arrows are
         * the only way to the others. Without them the tree was a list a
         * keyboard user could enter and not move inside. */
        if (key === "ArrowDown" || key === "ArrowUp" || key === "Home" || key === "End") {
          event.preventDefault();
          var rows = Array.prototype.slice.call(list.querySelectorAll(".pf-tree-node"));
          var at = rows.indexOf(item);
          var next = at;
          if (key === "ArrowDown") { next = Math.min(rows.length - 1, at + 1); }
          else if (key === "ArrowUp") { next = Math.max(0, at - 1); }
          else if (key === "Home") { next = 0; }
          else { next = rows.length - 1; }
          var target = rows[next] && rows[next].getAttribute("data-node");
          if (target && target !== node.id) { select(target); focusNode(target); }
        }
      });
      list.appendChild(item);
      walk(node.id, depth + 1);
    }
    function walk(parent, depth) {
      (byParent[parent] || []).forEach(function (node) {
        appendNode(node, depth);
      });
    }
    // The root is a real node (the question) and the selected default. Seeding
    // only its children left it unrendered: no row matched `selected`, so every
    // row had tabindex -1 and the tree could not be reached by keyboard.
    var rootNode = tree.nodes.filter(function (node) { return node.id === "root"; })[0];
    if (rootNode) { appendNode(rootNode, 0); } else { walk("root", 0); }
    host.appendChild(list);
  }

  function sourceTypeLabel(count) {
    return String(count) + " " + (count === 1 ? t("research.workbench.source_type", "source type")
                                              : t("research.workbench.source_types", "source types"));
  }

  function stampOf(frame) {
    return String((frame && frame.session) || "") + "|" +
      String((frame && frame.report_generated_at) || "");
  }

  function focusNode(nodeId) {
    var root = global.document.querySelector("[data-role='workbench']");
    var row = root && root.querySelector("[data-node='" + nodeId + "']");
    if (row && row.focus) {
      try { row.focus({ preventScroll: true }); } catch (err) { row.focus(); }
    }
  }

  /* The heading names the question, not the task id. The session id is a
   * storage address ("pf-qa-373", a uuid): it is provenance for the meta line,
   * never the first thing a reader sees above their own question. Until the
   * report has been read there is no question to show, so the id is the honest
   * placeholder for that first frame. */
  function headingText() {
    if (report && report.question) { return String(report.question); }
    if (state && state.session) { return String(state.session); }
    return t("research.workbench.run", "Research run");
  }

  function glyphFor(status) {
    var map = { completed: "✓", ok: "✓", running: "…", searching: "…",
                halted: "■", failed: "×", error: "×", unknown: "·" };
    return map[String(status || "unknown")] || "·";
  }

  function claimPill(claim) {
    var button = el("button", "pf-claim-pill pf-claim-" + claim.verification_status,
      "[" + claim.source_number + "]");
    button.type = "button";
    button.setAttribute("aria-label", "Show source [" + claim.source_number + "] for this claim");
    button.setAttribute("title", (claim.source_title || claim.source_id ||
      t("research.workbench.fact.source", "source")) +
      " — " + claim.verification_status +
      (claim.scope === "abstract"
        ? " (" + t("research.workbench.abstract_only", "abstract only") + ")" : ""));
    button.addEventListener("click", function () {
      selected = "claim:" + claim.claim_id;
      tab = "findings";
      fetchEvidence();
      render();
    });
    return button;
  }

  function renderFindings(host) {
    var claims = (report && report.claim_source_map) || [];
    if (!report) {
      host.appendChild(el("p", "pf-empty", t("research.workbench.no_report",
        "No report yet. The loop writes one when the run reaches a terminal phase.")));
      return;
    }
    host.appendChild(el("h2", "pf-workbench-report-title", report.question || ""));
    host.appendChild(el("p", "pf-workbench-method", report.method_note || ""));
    var counts = report.counts || {};
    host.appendChild(el("p", "pf-workbench-counts",
      t("research.workbench.counts",
        "{claims} claims · {grounded} grounded · {contradicted} contradicted · {sources} cited sources",
        { claims: counts.claims || 0, grounded: counts.grounded || 0,
          contradicted: counts.contradicted || 0, sources: counts.sources_cited || 0 })));
    if (!claims.length) {
      host.appendChild(el("p", "pf-empty", t("research.workbench.no_claims",
        "No extractable claim was produced. Open Gaps for why.")));
      return;
    }
    var list = el("ol", "pf-findings");
    claims.forEach(function (claim) {
      var row = el("li", "pf-finding pf-finding-" + claim.verification_status);
      row.appendChild(el("span", "pf-finding-text", claim.text));
      row.appendChild(claimPill(claim));
      if (claim.scope === "abstract") {
        row.appendChild(el("span", "pf-finding-note", t("research.workbench.abstract", "abstract only")));
      }
      if (claim.verification_status !== "grounded") {
        row.appendChild(el("span", "pf-finding-note pf-finding-warn",
          claim.verification_status));
      }
      list.appendChild(row);
    });
    host.appendChild(list);
    if (report.output_format === "table" || report.output_format === "both") {
      var table = el("table", "pf-claim-table");
      var head = el("tr");
      [["research.workbench.th.claim", "Claim"],
       ["research.workbench.th.source", "Source"],
       ["research.workbench.th.evidence", "Evidence"],
       ["research.workbench.th.retracted", "Retracted"],
       ["research.workbench.th.verification", "Verification"]].forEach(function (col) {
        head.appendChild(el("th", "", t(col[0], col[1])));
      });
      table.appendChild(head);
      var byNumber = {};
      (report.sources || []).forEach(function (src) { byNumber[src.number] = src; });
      claims.forEach(function (claim) {
        var row = el("tr");
        row.appendChild(el("td", "", claim.text));
        var src = byNumber[claim.source_number] || {};
        row.appendChild(el("td", "", "[" + claim.source_number + "] " + (src.title || "")));
        row.appendChild(el("td", "", src.evidence_level_name || "unknown"));
        row.appendChild(el("td", "", src.retracted === true ? "yes" : "no"));
        row.appendChild(el("td", "", claim.verification_status));
        table.appendChild(row);
      });
      host.appendChild(table);
    }
  }

  function renderActivity(host) {
    host.appendChild(el("h2", "pf-workbench-report-title", t("research.workbench.activity", "Activity")));
    var rows = [];
    (state && state.interventions || []).forEach(function (row) {
      if (row.kind === "run_mode") {
        rows.push(t("research.workbench.run_mode_changed", "run mode {from} → {to}",
          { from: row.from, to: row.to }));
      } else {
        rows.push(t("research.workbench.steer", "steer") + ": " +
          (row.instruction || "").slice(0, 160) +
          (row.applied_round
            ? " (" + t("research.workbench.round", "round {n}", { n: row.applied_round }) + ")"
            : ""));
      }
    });
    (report && report.conflicts || []).forEach(function (row) {
      rows.push(row.kind + ": " + row.reason);
    });
    if (!rows.length) {
      host.appendChild(el("p", "pf-empty", t("research.workbench.no_activity",
        "No intervention or conflict was recorded for this run.")));
      return;
    }
    var list = el("ul", "pf-activity");
    rows.forEach(function (text) { list.appendChild(el("li", "", text)); });
    host.appendChild(list);
  }

  function renderGaps(host) {
    host.appendChild(el("h2", "pf-workbench-report-title", t("research.workbench.gaps", "Gaps")));
    var gaps = (report && report.gaps) || [];
    if (!gaps.length) {
      host.appendChild(el("p", "pf-empty", t("research.workbench.no_gaps",
        "No gap is identified from the artifacts this run wrote.")));
      return;
    }
    var list = el("ul", "pf-gaps");
    gaps.forEach(function (gap) {
      var row = el("li", "pf-gap");
      row.appendChild(el("strong", "", gap.id));
      row.appendChild(el("span", "", " — " + gap.text));
      list.appendChild(row);
    });
    host.appendChild(list);
  }

  function renderReading(host) {
    clear(host);
    if (tab === "activity") { renderActivity(host); return; }
    if (tab === "gaps") { renderGaps(host); return; }
    renderFindings(host);
  }

  /* ── GAP-CITE-08 / GAP-CITE-09 / GAP-UI-05: the evidence drawer's extra
   * facts ────────────────────────────────────────────────────────────────────
   * Three additive reads, each from an answer the server already produced or a
   * route that only reads one artifact:
   *
   *   citations   the provider's reported count, "—" when it reported none;
   *   open access a DOI resolved through `/references/doi` (Crossref metadata
   *               + Unpaywall), linked only when the service returned a URL;
   *   card        the bounded prefab projection (title/authors/source/
   *               verification/URL) for the selected claim or record.
   */

  function doiOf(value) {
    var text = String(value || "").trim();
    if (text.toLowerCase().indexOf("doi:") === 0) {
      return text.slice(4).trim();
    }
    var match = text.match(/doi\.org\/(10\.[^\s?#]+)/i);
    return match ? match[1] : "";
  }

  function citationText(value) {
    return (value === null || value === undefined) ? "\u2014" : String(value);
  }

  function sourceForClaim(claim) {
    if (!report || !claim) { return null; }
    var rows = report.sources || [];
    for (var i = 0; i < rows.length; i += 1) {
      if (Number(rows[i].number) === Number(claim.source_number)) { return rows[i]; }
    }
    return null;
  }

  function cardFor(claim, record) {
    if (!cards || !cards.length) { return null; }
    var number = claim ? Number(claim.source_number) : NaN;
    var sourceId = record ? String(record.id || "") : "";
    for (var i = 0; i < cards.length; i += 1) {
      if (!isNaN(number) && Number(cards[i].number) === number) { return cards[i]; }
      if (sourceId && String(cards[i].source_id || "") === sourceId) { return cards[i]; }
    }
    return null;
  }

  /* The card is a projection: exactly the fields the route sent, nothing read
   * from the raw record. A card with no authors prints no authors line, never
   * "undefined" or an invented name. */
  function renderPaperCard(host, card) {
    if (!card) { return; }
    var box = el("div", "pf-paper-card");
    box.setAttribute("data-role", "paper-card");
    box.appendChild(el("p", "pf-paper-card-title",
      card.title || card.source_id || ""));
    if (card.authors && card.authors.length) {
      box.appendChild(el("p", "pf-paper-card-authors",
        t("research.workbench.card.authors", "Authors") + ": " +
        card.authors.join("; ")));
    }
    var meta = [];
    if (card.source) {
      meta.push(t("research.workbench.fact.source", "source") + ": " + card.source);
    }
    if (card.verification) {
      meta.push(t("research.workbench.card.verification", "verification") +
        ": " + card.verification);
    }
    if (card.citation_count !== null && card.citation_count !== undefined) {
      meta.push(t("research.workbench.fact.citations", "citations") + ": " +
        card.citation_count);
    }
    if (meta.length) {
      box.appendChild(el("p", "pf-paper-card-meta", meta.join(" \u00b7 ")));
    }
    if (card.url) {
      var link = el("a", "pf-paper-card-link",
        t("research.workbench.open_source", "Open source"));
      link.href = card.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      box.appendChild(link);
    }
    host.appendChild(box);
  }

  var OA_REASONS = {
    unpaywall_email_unset: "research.workbench.oa.reason.email",
    unknown_doi: "research.workbench.oa.reason.unknown_doi",
    network_error: "research.workbench.oa.reason.network",
    unpaywall_not_indexed: "research.workbench.oa.reason.not_indexed",
    http_error: "research.workbench.oa.reason.other"
  };

  function resolveOpenAccess(doi) {
    if (!doi || (oa && oa.doi === doi && oa.pending)) { return; }
    oa = { doi: doi, pending: true, result: null };
    render();
    postJSON(REFERENCES_API + "/doi", { doi: doi }).then(function (res) {
      oa = { doi: doi, pending: false, result: payloadOf(res.body) };
      render();
    }).catch(function (err) {
      oa = { doi: doi, pending: false,
             result: { status: "unavailable", reason: "network",
                       detail: (err && err.message) || "network" } };
      render();
    });
  }

  function renderOpenAccess(host, doi) {
    if (!doi) { return; }
    var box = el("div", "pf-evidence-oa");
    var button = el("button", "pf-evidence-oa-find",
      t("research.workbench.oa.find", "Find open access"));
    button.type = "button";
    button.setAttribute("data-i18n", "research.workbench.oa.find");
    if (oa && oa.doi === doi && oa.pending) { button.disabled = true; }
    button.addEventListener("click", function () { resolveOpenAccess(doi); });
    box.appendChild(button);
    if (oa && oa.doi === doi) {
      if (oa.pending) {
        box.appendChild(el("p", "pf-evidence-oa-note",
          t("research.workbench.oa.pending", "Resolving open access…")));
      } else {
        var result = oa.result || {};
        if (result.status === "found" && result.oa_url) {
          var link = el("a", "pf-evidence-oa-link",
            t("research.workbench.oa.open", "Open-access copy"));
          link.href = result.oa_url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.title = result.oa_host || result.license || "";
          box.appendChild(link);
          if (result.oa_host || result.license) {
            box.appendChild(el("p", "pf-evidence-oa-note",
              [result.oa_host, result.license].filter(Boolean).join(" \u00b7 ")));
          }
        } else if (result.status === "no_oa") {
          box.appendChild(el("p", "pf-evidence-oa-note",
            t("research.workbench.oa.no_oa",
              "No legal open-access copy was found.")));
        } else {
          var reason = String(result.reason || "");
          var reasonKey = OA_REASONS[reason] || "research.workbench.oa.reason.other";
          box.appendChild(el("p", "pf-evidence-oa-note",
            t("research.workbench.oa.unavailable",
              "Open access could not be resolved: {reason}",
              { reason: t(reasonKey, reason || "unknown") })));
        }
      }
    }
    host.appendChild(box);
  }

  function renderEvidence(host) {
    clear(host);
    host.appendChild(el("h3", "pf-workbench-pane-title", t("research.workbench.evidence", "Evidence")));
    if (!evidence) {
      host.appendChild(el("p", "pf-empty", t("research.workbench.select",
        "Select a claim or a node to inspect its evidence.")));
      return;
    }
    var claim = evidence.claim;
    if (claim) {
      host.appendChild(el("p", "pf-evidence-verdict", claim.verification_status));
      host.appendChild(el("p", "pf-evidence-text", claim.text));
      renderPaperCard(host, cardFor(claim, null));
      var facts = el("dl", "pf-evidence-facts");
      var sourceRow = sourceForClaim(claim);
      [[t("research.workbench.fact.source", "source"), claim.source_title],
       [t("research.workbench.fact.source_id", "source id"), claim.source_id],
       [t("research.workbench.fact.section", "section"), claim.section],
       [t("research.workbench.fact.span", "span"), (claim.text_span || []).join("..")],
       [t("research.workbench.fact.context", "context"), claim.citation_context],
       [t("research.workbench.fact.citations", "citations"),
        citationText(sourceRow ? sourceRow.citation_count : null)]].forEach(function (row) {
        facts.appendChild(el("dt", "", row[0]));
        facts.appendChild(el("dd", "", row[1] === null || row[1] === undefined ? "—" : String(row[1])));
      });
      host.appendChild(facts);
      if (claim.source_url) {
        var link = el("a", "pf-evidence-link", t("research.workbench.open_source", "Open source"));
        link.href = claim.source_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        host.appendChild(link);
      }
      renderOpenAccess(host, doiOf(claim.source_id) || doiOf(claim.source_url));
    }
    var record = evidence.record;
    if (record) {
      host.appendChild(el("p", "pf-evidence-verdict",
        t("research.workbench.record", "record {verdict}",
          { verdict: record.verdict || "unknown" })));
      host.appendChild(el("p", "pf-evidence-text", record.title || record.id || ""));
      if (record.url) {
        var recordLink = el("a", "pf-evidence-link", record.url);
        recordLink.href = record.url;
        recordLink.target = "_blank";
        recordLink.rel = "noopener noreferrer";
        host.appendChild(recordLink);
      }
      renderPaperCard(host, cardFor(null, record));
      var identifiers = record.identifiers || {};
      renderOpenAccess(host, doiOf(record.id) || doiOf(identifiers.doi) ||
        doiOf(record.url));
    }

    var artifacts = evidence.artifacts || {};
    var names = Object.keys(artifacts);
    if (names.length) {
      host.appendChild(el("h4", "pf-evidence-sub", t("research.workbench.artifacts", "Artifacts")));
      var files = el("ul", "pf-evidence-files");
      names.forEach(function (name) {
        var row = el("li", "");
        var fileName = el("span", "pf-evidence-file-name", name);
        /* The column is 125px wide and a run name can be longer; the ellipsis is
         * deliberate, the full name must stay reachable (census: no clipped leaf
         * without a title). */
        fileName.title = name;
        row.appendChild(fileName);
        row.appendChild(el("span", "pf-evidence-file-size",
                           artifacts[name].bytes + " B"));
        files.appendChild(row);
      });
      host.appendChild(files);
    }
    var missing = evidence.missing || [];
    if (missing.length) {
      host.appendChild(el("p", "pf-evidence-missing",
        t("research.workbench.missing", "Not produced") + ": " + missing.join(", ")));
    }
  }

  /* ── final output ──────────────────────────────────────────────────────────
   * The report's synthesis is the run's answer; the Findings tab is the
   * verbatim claim list beneath it. A terminal run opens the answer once, in a
   * modal, because the centre pane has no room for an animation and because
   * the answer is the one artifact a reader should not have to hunt for. The
   * modal reads one route: an HTML deliverable when the pipeline wrote one
   * (animated content is a self-contained document), otherwise the synthesis
   * sections. Both shapes share the same close/focus/resize behaviour.
   *
   * It opens only on a transition from a live phase to a terminal phase, not on
   * a page load that happens to find an old completed run. The header button is
   * the explicit re-open path.
   */

  function synthesisOf(rep) {
    return (rep && rep.synthesis && typeof rep.synthesis === "object")
      ? rep.synthesis : null;
  }

  function synthesisReady(rep) {
    var synth = synthesisOf(rep);
    return !!(synth && synth.status === "ok" && (synth.sections || []).length);
  }

  function finalKey() {
    return taskId + "|" + String((report && report.generated_at) || stamp);
  }

  function updateFinalButton(root) {
    var button = root && root.querySelector("[data-role='final-open']");
    if (!button) { return; }
    button.disabled = !report;
    button.title = report
      ? t("research.workbench.final_output_hint",
          "Open the run's final answer in a resizable view")
      : t("research.workbench.final_output_wait",
          "The final output appears when the run reaches a terminal phase");
  }

  function maybeAutoOpenFinal(previousPhase) {
    if (!report || !taskId || finalOpen) { return; }
    var current = String((state && state.phase) || report.phase || "");
    if (!FINAL_TERMINAL[current]) { return; }
    var before = String(previousPhase || "");
    if (!before || FINAL_TERMINAL[before]) { return; }
    var key = finalKey();
    if (finalOpenedStamp === key) { return; }
    openFinal(true, key);
  }

  function openFinal(auto, key) {
    if (finalOpen) { focusFinal(); return; }
    if (finalPending || !taskId) { return; }
    finalNotice = "";
    finalPending = true;
    var trigger = global.document.activeElement;
    var keyFor = key || finalKey();
    postJSON(API + "/final-output", { task_id: taskId }).then(function (res) {
      finalPending = false;
      var payload = payloadOf(res.body);
      if (!res.ok) {
        throw new Error(payload.error || (auto ? "final output unavailable" : "no final output"));
      }
      var htmlDeliverable = payload.kind === "html";
      var isHtml = htmlDeliverable;
      var synth = payload.synthesis || {};
      if (!(synth.sections || []).length && synthesisOf(report)) {
        synth = synthesisOf(report);
      }
      var markdown = String(payload.markdown || "");
      var hasText = (synth.sections || []).length > 0 || Boolean(markdown);
      /* The reader's first job is the answer. A pipeline may also emit a
       * self-contained HTML deliverable (an animation, an interactive page);
       * it used to replace the answer — including whatever the generating
       * agent captured from the console — so the answer led with logs and
       * screenshots. The text answer now leads and the deliverable is one
       * explicit click away. An HTML-only run still renders as HTML. */
      if (htmlDeliverable && hasText) {
        payload.htmlDeliverable = String(payload.name || "interactive HTML");
        isHtml = false;
      }
      if (!isHtml && !hasText) {
        finalOpenedStamp = keyFor;
        finalNotice = t("research.workbench.no_final",
          "The run has no final synthesised output; open Findings for the evidence.");
        render();
        return;
      }
      showFinal(payload, synth, isHtml, trigger, markdown);
      finalOpenedStamp = keyFor;
    }).catch(function (err) {
      finalPending = false;
      if (synthesisReady(report)) {
        showFinal({ kind: "text", question: report.question || "",
                    phase: report.phase || "" }, synthesisOf(report), false, trigger,
                  String(report.markdown || ""));
        finalOpenedStamp = keyFor;
        return;
      }
      finalNotice = (err && err.message) || t("research.workbench.no_final",
        "The run has no final synthesised output; open Findings for the evidence.");
      render();
    });
  }

  function formatBytes(value) {
    var n = Number(value);
    if (!isFinite(n) || n < 0) { return ""; }
    if (n < 1024) { return n + " B"; }
    return Math.round(n / 1024) + " KB";
  }

  function claimIndex() {
    var by = {};
    ((report && report.claim_source_map) || []).forEach(function (claim) {
      if (claim && claim.claim_id) { by[claim.claim_id] = claim; }
    });
    return by;
  }

  /* A paragraph is not only prose: a report can infuse an image, a video or an
   * animation between its sentences, and a claim chip can sit beside them. One
   * tokeniser handles all three so the text order is preserved and a media item
   * opens the coupled viewer without closing the final output. */
  var FINAL_TOKEN = /(\[(c\d+)\])|(!\[([^\]]*)\]\(([^)\s]+)\))|(\[(video|animation|image)\]\(([^)\s]+)\))/g;

  function inlineFinalMedia(host, kind, src, alt) {
    var url = String(src || "").trim();
    if (!/^(https?:|data:|blob:|\/|\.\/)/i.test(url)) { return; }
    var item = { kind: kind, src: url, title: alt || kind, caption: "" };
    var node;
    if (kind === "video" || /\.(webm|mp4)(\?|$)/i.test(url)) {
      node = global.document.createElement("video");
      node.className = "pf-final-inline-media";
      node.controls = true;
      node.muted = true;
      node.playsInline = true;
      node.preload = "metadata";
      node.src = url;
      node.setAttribute("aria-label", alt || "Video");
    } else {
      node = global.document.createElement("img");
      node.className = "pf-final-inline-media";
      node.loading = "lazy";
      node.alt = alt || "";
      node.src = url;
    }
    var button = el("button", "pf-final-inline-wrap");
    button.type = "button";
    button.title = "Open in the artifact viewer";
    button.setAttribute("aria-label", "Open " + (alt || kind) + " in the artifact viewer");
    button.addEventListener("click", function () {
      openMediaViewer([item], 0, button);
    });
    button.appendChild(node);
    host.appendChild(button);
  }

  /* A final-output paragraph can carry a normal http(s) link. This is the
   * hand-off to an external viewer (AutoSim, a source, a download); only
   * http/https reaches an anchor, and the target is a separate window. */
  var FINAL_URL = /https?:\/\/[^\s<>"']+/g;
  function appendFinalLinks(host, text) {
    var value = String(text || "");
    var cursor = 0;
    var match;
    FINAL_URL.lastIndex = 0;
    while ((match = FINAL_URL.exec(value))) {
      if (match.index > cursor) {
        host.appendChild(global.document.createTextNode(value.slice(cursor, match.index)));
      }
      var url = match[0].replace(/[.,;:!?)]+$/, "");
      var anchor = el("a", "pf-final-link", url);
      anchor.href = url;
      anchor.rel = "noopener noreferrer";
      anchor.target = "_blank";
      host.appendChild(anchor);
      cursor = match.index + url.length;
      FINAL_URL.lastIndex = cursor;
    }
    if (cursor < value.length) {
      host.appendChild(global.document.createTextNode(value.slice(cursor)));
    }
  }

  function renderFinalParagraph(host, para, by) {
    var node = el("p", "pf-final-paragraph");
    var text = String((para && para.text) || "");
    var last = 0;
    var match;
    var appended = {};
    function cite(claimId) {
      appended[claimId] = true;
      var claim = (by && by[claimId]) || null;
      var number = claim ? claim.source_number : claimId;
      var button = el("button", "pf-final-cite", "[" + number + "]");
      button.type = "button";
      button.setAttribute("aria-label", "Show source [" + number + "] for this claim");
      button.title = claim ? String(claim.text || "").slice(0, 240) : claimId;
      button.addEventListener("click", function () {
        closeFinal();
        selected = "claim:" + claimId;
        tab = "findings";
        fetchEvidence();
        render();
      });
      node.appendChild(button);
    }
    FINAL_TOKEN.lastIndex = 0;
    while ((match = FINAL_TOKEN.exec(text))) {
      if (match.index > last) {
        appendFinalLinks(node, text.slice(last, match.index));
      }
      if (match[2]) {
        cite(match[2]);
      } else if (match[4] !== undefined) {
        inlineFinalMedia(node, "image", match[5], match[4]);
      } else {
        inlineFinalMedia(node, match[7], match[8], match[7]);
      }
      last = FINAL_TOKEN.lastIndex;
    }
    if (last < text.length) {
      appendFinalLinks(node, text.slice(last));
    }
    ((para && para.citations) || []).forEach(function (claimId) {
      if (!appended[claimId] && text.indexOf("[" + claimId + "]") === -1) { cite(claimId); }
    });
    host.appendChild(node);
  }

  /* Structured content: a section may carry `blocks` instead of paragraphs —
   * text, a table, a code block, a figure, an image, a video or an animation in
   * one reading order. The paragraph path stays the default, so a report that
   * predates the block contract renders exactly as it did. */
  function renderFinalBlock(host, block, by) {
    var type = String((block && block.type) || "paragraph").toLowerCase();
    if (type === "card") {
      var card = el("section", "pf-final-card");
      if (block.title) { card.appendChild(el("h3", "pf-final-card-title", block.title)); }
      (block.blocks || []).forEach(function (child) { renderFinalBlock(card, child, by); });
      host.appendChild(card);
      return;
    }
    if (type === "math") {
      var latex = String(block.latex || block.text || "");
      var math = el("div", "pf-final-math");
      var rendered = false;
      if (global.temml && typeof global.temml.renderToString === "function") {
        try {
          math.innerHTML = global.temml.renderToString(latex,
            { displayMode: true, throwOnError: false, trust: false });
          rendered = true;
        } catch (ignored) { rendered = false; }
      }
      if (!rendered) {
        math.appendChild(el("pre", "pf-final-code", latex));
        math.setAttribute("data-math", "source-only");
      }
      host.appendChild(math);
      if (rendered) {
        var mathSource = el("details", "pf-final-source");
        mathSource.appendChild(el("summary", "pf-final-source-summary", "LaTeX source"));
        var mathPre = el("pre", "pf-final-code", latex);
        mathPre.setAttribute("data-lang", "latex");
        mathPre.setAttribute("data-lang-label", "LaTeX");
        mathSource.appendChild(mathPre);
        host.appendChild(mathSource);
      }
      return;
    }
    if (type === "heading") {
      host.appendChild(el("h3", "pf-final-heading", block.text || ""));
    } else if (type === "paragraph") {
      renderFinalParagraphWithFences(host, block, by);
    } else if (type === "markdown" || type === "text") {
      String(block.text || "").split(/\n{2,}/).forEach(function (chunk) {
        if (chunk.trim()) {
          renderFinalParagraphWithFences(host, { text: chunk.trim() }, by);
        }
      });
    } else if (type === "image" || type === "video" || type === "animation") {
      renderFinalMediaBlock(host, block, type);
    } else if (type === "figure" || type === "svg") {
      if (!block.svg) { return; }
      var figure = el("figure", "pf-diagram");
      figure.setAttribute("data-diagram", String(block.id || ""));
      var art = el("div", "pf-diagram-art");
      art.innerHTML = String(block.svg);
      figure.appendChild(art);
      var caption = el("figcaption", "pf-diagram-caption");
      caption.appendChild(el("b", "", block.title || "Figure"));
      if (block.caption) { caption.appendChild(el("span", "pf-diagram-sub", block.caption)); }
      figure.appendChild(caption);
      host.appendChild(figure);
    } else if (type === "table") {
      var wrap = el("div", "pf-final-tablewrap");
      var table = el("table", "pf-final-table");
      if ((block.head || []).length) {
        var thead = global.document.createElement("thead");
        var headRow = global.document.createElement("tr");
        (block.head || []).forEach(function (cell) {
          headRow.appendChild(el("th", "", cell));
        });
        thead.appendChild(headRow);
        table.appendChild(thead);
      }
      var body = global.document.createElement("tbody");
      (block.rows || []).forEach(function (row) {
        var tr = global.document.createElement("tr");
        (row || []).forEach(function (cell) { tr.appendChild(el("td", "", cell)); });
        body.appendChild(tr);
      });
      table.appendChild(body);
      wrap.appendChild(table);
      host.appendChild(wrap);
    } else if (type === "code") {
      var code = el("pre", "pf-final-code", String(block.text || ""));
      var label = "";
      if (block.lang) {
        code.setAttribute("data-lang", String(block.lang));
        label = global.PFDocStyle && PFDocStyle.languageLabel
          ? PFDocStyle.languageLabel(block.lang) : "";
        if (label) { code.setAttribute("data-lang-label", label); }
      }
      if (block.gloss) {
        var gloss = el("p", "pf-final-gloss");
        gloss.appendChild(el("b", "", "English reading"));
        gloss.appendChild(el("span", "", String(block.gloss)));
        host.appendChild(gloss);
        var source = el("details", "pf-final-source");
        source.appendChild(el("summary", "pf-final-source-summary",
          (label || "Source") + " source"));
        source.appendChild(code);
        host.appendChild(source);
      } else {
        host.appendChild(code);
      }
    } else if (type === "callout" || type === "note") {
      host.appendChild(el("p", "pf-final-callout is-" + String(block.tone || "info"),
        String(block.text || "")));
    } else if (type === "chart") {
      renderFinalChart(host, block, by);
    } else if (type === "mermaid") {
      renderFinalMermaid(host, block);
    } else if (type === "stats") {
      renderFinalStats(host, block);
    } else if (type === "timeline") {
      renderFinalTimeline(host, block, by);
    } else if (type === "list") {
      var list = el(block.ordered ? "ol" : "ul", "pf-final-list");
      (block.items || []).forEach(function (item) { list.appendChild(el("li", "", item)); });
      host.appendChild(list);
    }
  }

  /* Rich content from the final answer: the specification's formatting,
   * diagram and chart patterns. The structure mirrors the document engine in
   * pf-doc-style.js; a block that does not parse keeps its source. */
  var RICH_FENCE = /```(?:mermaid|mmd|chart|lieflat|stats|stat-cards|timeline)[ \t]*\n[\s\S]*?```/;

  function docStyle() {
    return global.PFDocStyle && typeof global.PFDocStyle.normalizeChart === "function"
      ? global.PFDocStyle : null;
  }

  function finalChartOf(block) {
    var style = docStyle();
    if (!style) { return null; }
    var spec = block.spec || block.chart;
    if (!spec && block.text) {
      try { spec = JSON.parse(String(block.text)); } catch (ignored) { spec = null; }
    }
    return spec ? style.normalizeChart(spec) : null;
  }

  function renderFinalChart(host, block, by) {
    var style = docStyle();
    var chart = finalChartOf(block);
    if (!style || !chart) {
      host.appendChild(el("pre", "pf-final-code", String(block.text || "")));
      return;
    }
    var figure = el("figure", "pf-final-chart");
    if (style.CHART_TYPES.indexOf(chart.type) === -1) {
      figure.appendChild(finalChartTable(chart, by));
      figure.appendChild(el("figcaption", "pf-final-chart-note",
        "Chart type “" + chart.type + "” is not rendered inline; its data is shown as a table."));
      host.appendChild(figure);
      return;
    }
    var art = el("div", "pf-final-chart-art");
    art.innerHTML = style.chartSvg(chart);
    figure.appendChild(art);
    if (chart.title) {
      figure.appendChild(el("figcaption", "pf-final-chart-caption", chart.title));
    }
    host.appendChild(figure);
  }

  function finalChartTable(chart, by) {
    var head, rows;
    if (chart.type === "heatmap") {
      head = [""].concat(chart.cols || []);
      rows = (chart.matrix || []).map(function (row, index) {
        return [(chart.rowLabels || [])[index] || ""].concat(row);
      });
    } else if (chart.type === "scatter") {
      head = ["Series", "x", "y"];
      rows = [];
      (chart.series || []).forEach(function (series) {
        (series.points || []).forEach(function (point) {
          rows.push([series.name || "", point[0], point[1]]);
        });
      });
    } else {
      head = [""].concat((chart.series || []).map(function (series, index) {
        return series.name || "series " + (index + 1);
      }));
      rows = (chart.labels || []).map(function (label, index) {
        return [label].concat((chart.series || []).map(function (series) {
          return series.values[index];
        }));
      });
    }
    var wrap = el("div", "pf-final-tablewrap");
    var table = el("table", "pf-final-table");
    var thead = global.document.createElement("thead");
    var headRow = global.document.createElement("tr");
    head.forEach(function (cell) { headRow.appendChild(el("th", "", cell)); });
    thead.appendChild(headRow);
    table.appendChild(thead);
    var body = global.document.createElement("tbody");
    rows.forEach(function (row) {
      var tr = global.document.createElement("tr");
      row.forEach(function (cell) { tr.appendChild(el("td", "", cell)); });
      body.appendChild(tr);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    return wrap;
  }

  var mermaidState = { loading: false, ready: false, queue: [] };

  function mermaidFlush() {
    if (!mermaidState.ready || !global.mermaid || !mermaidState.queue.length) { return; }
    var nodes = mermaidState.queue.splice(0, mermaidState.queue.length);
    try {
      global.mermaid.run({ nodes: nodes }).catch(function (err) {
        nodes.forEach(function (node) {
          if (node.getAttribute("data-mermaid-state") === "done") { return; }
          node.setAttribute("data-mermaid-state", "error");
          node.textContent = node.getAttribute("data-mermaid-source") || "";
          node.title = "Diagram could not be rendered: " + String(err && err.message || err);
        });
      });
    } catch (err) {
      nodes.forEach(function (node) { node.setAttribute("data-mermaid-state", "error"); });
    }
  }

  function ensureMermaid(node) {
    mermaidState.queue.push(node);
    if (mermaidState.ready) { mermaidFlush(); return; }
    if (mermaidState.loading) { return; }
    mermaidState.loading = true;
    var script = global.document.createElement("script");
    script.src = "vendor/mermaid.min.js";
    script.async = true;
    script.onload = function () {
      mermaidState.loading = false;
      mermaidState.ready = true;
      try {
        var light = global.document.documentElement.dataset.theme === "light";
        // The report diagrams follow the slide system: neutral paper/ink,
        // hairline edges and one blue accent, using the same CSS tokens as the
        // surrounding console so light/dark stay in step.
        var css = global.getComputedStyle(global.document.documentElement);
        var token = function (name) { return (css.getPropertyValue(name) || "").trim(); };
        global.mermaid.initialize({
          startOnLoad: false,
          securityLevel: "strict",
          theme: light ? "default" : "dark",
          themeVariables: {
            background: token("--pf-bg"),
            primaryColor: token("--pf-surface"),
            primaryTextColor: token("--pf-text"),
            primaryBorderColor: token("--pf-accent"),
            secondaryColor: token("--pf-surface-2"),
            tertiaryColor: token("--pf-bg"),
            lineColor: token("--pf-border-strong"),
            textColor: token("--pf-text"),
            mainBkg: token("--pf-surface"),
            nodeBorder: token("--pf-accent"),
            clusterBkg: token("--pf-bg"),
            clusterBorder: token("--pf-border"),
            edgeLabelBackground: token("--pf-surface"),
            fontFamily: token("--pf-font-sans") || "Inter, system-ui, sans-serif"
          },
          flowchart: { curve: "linear", padding: 16, nodeSpacing: 36, rankSpacing: 48 }
        });
      } catch (ignored) { /* defaults still render */ }
      mermaidFlush();
    };
    script.onerror = function () {
      mermaidState.loading = false;
      mermaidState.queue.splice(0, mermaidState.queue.length).forEach(function (target) {
        target.setAttribute("data-mermaid-state", "error");
      });
    };
    global.document.head.appendChild(script);
  }

  function renderFinalMermaid(host, block) {
    var text = String(block.text || block.source || "").trim();
    if (!text) { return; }
    var figure = el("figure", "pf-final-mermaid");
    var pre = el("pre", "mermaid");
    pre.textContent = text;
    pre.setAttribute("data-mermaid-source", text);
    figure.appendChild(pre);
    host.appendChild(figure);
    ensureMermaid(pre);
  }

  function renderFinalStats(host, block) {
    var style = docStyle();
    var items = style && style.normalizeStats
      ? style.normalizeStats(block.items || block.text || []) : [];
    if (!items.length) {
      host.appendChild(el("pre", "pf-final-code", String(block.text || "")));
      return;
    }
    var grid = el("div", "pf-final-stats");
    items.forEach(function (item) {
      var card = el("div", "pf-final-stat");
      card.appendChild(el("span", "pf-final-stat-value", item.value));
      card.appendChild(el("span", "pf-final-stat-label", item.label));
      if (item.note) { card.appendChild(el("span", "pf-final-stat-note", item.note)); }
      grid.appendChild(card);
    });
    host.appendChild(grid);
  }

  function renderFinalTimeline(host, block, by) {
    var style = docStyle();
    var steps = style && style.normalizeTimeline
      ? style.normalizeTimeline(block.items || block.text || []) : [];
    if (!steps.length) {
      host.appendChild(el("pre", "pf-final-code", String(block.text || "")));
      return;
    }
    var listNode = el("ol", "pf-final-timeline");
    steps.forEach(function (step) {
      var item = el("li");
      if (step.when) { item.appendChild(el("span", "pf-final-timeline-when", step.when)); }
      item.appendChild(el("strong", "", step.title));
      if (step.text) { item.appendChild(el("p", "", step.text)); }
      listNode.appendChild(item);
    });
    host.appendChild(listNode);
  }

  /* A paragraph from the model may carry a fenced rich block. Split it so the
   * fence renders as its block and the prose keeps its citation marks. */
  function renderFinalParagraphWithFences(host, block, by) {
    var text = String(block.text || "");
    if (!RICH_FENCE.test(text) || !global.PFDocStyle) {
      renderFinalParagraph(host, block, by);
      return;
    }
    global.PFDocStyle.markdownBlocks(text).forEach(function (child) {
      if (String(child.type || "").toLowerCase() === "paragraph") {
        renderFinalParagraph(host, child, by);
      } else {
        renderFinalBlock(host, child, by);
      }
    });
  }

  function renderFinalMediaBlock(host, block, kind) {
    var src = String(block.src || block.url || "").trim();
    if (!src) { return; }
    var item = { kind: kind, src: src, title: block.title || block.alt || kind,
                 caption: block.caption || "", alt: block.alt || "" };
    var figure = el("figure", "pf-final-media-figure");
    var button = el("button", "pf-final-inline-wrap");
    button.type = "button";
    button.title = "Open in the artifact viewer";
    button.setAttribute("aria-label", "Open " + item.title + " in the artifact viewer");
    var media;
    if (kind === "video" || /\.(webm|mp4)(\?|$)/i.test(src)) {
      media = global.document.createElement("video");
      media.className = "pf-final-inline-media";
      media.controls = true;
      media.muted = kind === "animation";
      media.loop = kind === "animation";
      media.playsInline = true;
      media.preload = "metadata";
      media.src = src;
      media.setAttribute("aria-label", item.alt || item.title);
    } else {
      media = global.document.createElement("img");
      media.className = "pf-final-inline-media";
      media.loading = "lazy";
      media.alt = item.alt || item.title;
      media.src = src;
    }
    button.appendChild(media);
    button.addEventListener("click", function () { openMediaViewer([item], 0, button); });
    figure.appendChild(button);
    var caption = el("figcaption", "pf-diagram-caption");
    caption.appendChild(el("b", "", item.title));
    if (item.caption) { caption.appendChild(el("span", "pf-diagram-sub", item.caption)); }
    figure.appendChild(caption);
    host.appendChild(figure);
  }

  /* The direct-model floor: the answer a naked model call would give, shown
   * first and labelled ungrounded when the run's own claims do not share the
   * question's vocabulary. The grounded report follows under its own heading;
   * the two are never merged, so a reader can tell which one has sources. */
  function renderDirectAnswer(host, direct) {
    var banner = el("p", "pf-final-callout is-warn",
      t("research.workbench.direct_banner",
        "Direct model answer — not grounded in this run's sources. The run's " +
        "retrieved claims did not cover the question, so this is the same " +
        "answer a direct model call would give."));
    host.appendChild(banner);
    String(direct.text || "").split(/\n{2,}/).forEach(function (chunk) {
      if (chunk.trim()) { renderFinalParagraph(host, { text: chunk.trim() }, {}); }
    });
    var meta = el("p", "pf-final-floor-meta",
      "Model: " + String(direct.model || "not reported") +
      (direct.provider_id ? " · " + String(direct.provider_id) : ""));
    host.appendChild(meta);
    host.appendChild(el("h3", "pf-final-heading",
      t("research.workbench.grounded_report", "Grounded report (from this run's sources)")));
  }

  function renderBlockCitations(host, row, by) {
    var ids = (row && row.citations) || [];
    if (!ids.length || !by) { return; }
    var line = el("div", "pf-final-block-cites");
    ids.forEach(function (claimId) {
      var claim = by[claimId] || null;
      var button = el("button", "pf-final-cite",
        "[" + (claim ? claim.source_number : claimId) + "]");
      button.type = "button";
      button.setAttribute("aria-label", "Show source [" + (claim ? claim.source_number : claimId) + "] for this claim");
      button.title = claim ? String(claim.text || "").slice(0, 240) : claimId;
      button.addEventListener("click", function () {
        closeFinal();
        selected = "claim:" + claimId;
        tab = "findings";
        fetchEvidence();
        render();
      });
      line.appendChild(button);
    });
    host.appendChild(line);
  }

  function renderFinalText(host, synth) {
    var article = el("div", "pf-final-article");
    var by = claimIndex();
    (synth.sections || []).forEach(function (section) {
      var block = el("section", "pf-final-section");
      if (section.heading) {
        block.appendChild(el("h3", "pf-final-heading", section.heading));
      }
      (section.paragraphs || []).forEach(function (para) {
        renderFinalParagraphWithFences(block, para, by);
      });
      if ((section.blocks || []).length) {
        section.blocks.forEach(function (row) {
          renderFinalBlock(block, row, by);
          renderBlockCitations(block, row, by);
        });
      }
      article.appendChild(block);
    });
    var uncertainties = synth.uncertainties || [];
    if (uncertainties.length) {
      article.appendChild(el("h3", "pf-final-heading",
        t("research.workbench.uncertainties", "Uncertainties")));
      var list = el("ul", "pf-final-uncertainties");
      uncertainties.forEach(function (row) {
        list.appendChild(el("li", "", typeof row === "string" ? row : JSON.stringify(row)));
      });
      article.appendChild(list);
    }
    host.appendChild(article);
  }

  function finalMarkdown(payload, synth) {
    var lines = [];
    lines.push("# " + String((payload && payload.question) || headingText() || "Final output"));
    lines.push("");
    ((synth && synth.sections) || []).forEach(function (section) {
      if (section.heading) { lines.push("## " + section.heading); lines.push(""); }
      (section.paragraphs || []).forEach(function (para) {
        lines.push(String((para && para.text) || ""));
        lines.push("");
      });
      (section.blocks || []).forEach(function (row) {
        var kind = String((row && row.type) || "").toLowerCase();
        if (kind === "mermaid") {
          lines.push("```mermaid");
          lines.push(String(row.text || ""));
          lines.push("```");
        } else if (kind === "chart") {
          lines.push("```chart");
          lines.push(JSON.stringify(row.spec || {}));
          lines.push("```");
        } else if (kind === "stats" || kind === "timeline") {
          lines.push("```" + kind);
          lines.push(JSON.stringify(row.items || []));
          lines.push("```");
        } else {
          return;
        }
        ((row && row.source_numbers) || []).forEach(function (number) {
          lines.push("[" + String(number) + "]");
        });
        lines.push("");
      });
    });
    var uncertainties = (synth && synth.uncertainties) || [];
    if (uncertainties.length) {
      lines.push("## Uncertainties");
      lines.push("");
      uncertainties.forEach(function (row) {
        lines.push("- " + (typeof row === "string" ? row : JSON.stringify(row)));
      });
      lines.push("");
    }
    ((payload && payload.diagrams) || []).forEach(function (row) {
      if (!row || !row.svg) { return; }
      lines.push("### Figure: " + String(row.title || "Diagram"));
      lines.push("");
      lines.push(String(row.svg));
      lines.push("");
    });
    return lines.join("\n");
  }

  /* The final-output dialog's save location belongs to one opening of the
   * modal: the first save asks the operating system for a folder, every save
   * in that dialog writes there, and closing the dialog forgets it so the next
   * opening asks again. The native window runs as the desktop user and writes
   * the chosen folder itself; the console service cannot reach user home
   * directories, which is why the server-side save fell back to /dev/shm. */
  var finalSaveTarget = null;
  var finalSaveAsNext = false;
  var saveMenuNode = null;
  var saveMenuCleanup = null;

  function downloadBlob(name, blobOrBytes, mime) {
    if (!global.document || !global.Blob || !global.URL) { return false; }
    var blob = blobOrBytes instanceof global.Blob
      ? blobOrBytes
      : new global.Blob([blobOrBytes], { type: mime || "application/octet-stream" });
    var url = global.URL.createObjectURL(blob);
    var link = global.document.createElement("a");
    link.href = url;
    link.download = name;
    global.document.body.appendChild(link);
    link.click();
    link.remove();
    global.setTimeout(function () { global.URL.revokeObjectURL(url); }, 1000);
    return true;
  }

  function downloadText(name, text, mime) {
    return downloadBlob(name,
      new global.Blob([text], { type: (mime || "text/markdown") + ";charset=utf-8" }),
      mime);
  }

  function finalFilename(extension) {
    var stem = String(taskId || "final-output").replace(/[^A-Za-z0-9._-]+/g, "-");
    return stem + "." + extension;
  }

  function printFinal(dialog) {
    global.document.body.classList.add("pf-final-print");
    var cleanup = function () {
      global.document.body.classList.remove("pf-final-print");
      global.removeEventListener("afterprint", cleanup);
    };
    global.addEventListener("afterprint", cleanup);
    global.setTimeout(function () {
      try { global.print(); } catch (ignored) { cleanup(); }
    }, 0);
  }

  function nativeShell() {
    return Boolean(global.__TAURI_INTERNALS__ || global.__TAURI__);
  }

  function invokeNative(command, args) {
    var internals = global.__TAURI_INTERNALS__;
    if (internals && typeof internals.invoke === "function") {
      return global.Promise.resolve(internals.invoke(command, args || {}));
    }
    var tauri = global.__TAURI__;
    if (tauri && tauri.core && typeof tauri.core.invoke === "function") {
      return global.Promise.resolve(tauri.core.invoke(command, args || {}));
    }
    return global.Promise.reject(new Error("Native window channel unavailable"));
  }

  function chooseSaveLocation() {
    if (nativeShell()) {
      return invokeNative("pf_choose_save_dir", { start: null }).then(function (chosen) {
        if (!chosen) { return null; }
        return { kind: "native", path: String(chosen), label: String(chosen) };
      });
    }
    if (typeof global.showDirectoryPicker === "function") {
      /* Chromium exposes the system folder picker on the loopback origin. The
       * handle lives only for this dialog session; closing drops it. */
      return global.showDirectoryPicker({ id: "peerforge-final-output", mode: "readwrite" })
        .then(function (handle) {
          return { kind: "fsdir", handle: handle,
                   label: String(handle.name || "Selected folder") };
        })
        .catch(function (error) {
          if (error && (error.name === "AbortError" || error.name === "NotAllowedError")) {
            return null;
          }
          throw error;
        });
    }
    return global.Promise.resolve({ kind: "browser", label: "" });
  }

  function consumeSaveAs() {
    var value = finalSaveAsNext;
    finalSaveAsNext = false;
    return value;
  }

  function saveTargetLabel(target) {
    if (!target) { return ""; }
    if (target.kind === "browser") {
      return t("research.workbench.save_location_browser",
        "your browser's download location");
    }
    return target.label || target.path || "";
  }

  function updateFinalSaveLocation(dialog) {
    var owner = dialog || finalDialog;
    if (!owner || !owner.querySelector) { return; }
    var row = owner.querySelector("[data-role='final-save-location']");
    if (!row) { return; }
    var text = row.querySelector("[data-role='final-save-location-text']");
    var change = row.querySelector("[data-role='final-save-change']");
    if (text) {
      text.textContent = finalSaveTarget
        ? t("research.workbench.save_location_value", "Saving to {location}",
            { location: saveTargetLabel(finalSaveTarget) })
        : t("research.workbench.save_location_none",
            "No save location chosen yet — the first save asks where to save");
    }
    if (change) {
      change.hidden = Boolean(finalSaveTarget && finalSaveTarget.kind === "browser");
      change.textContent = finalSaveTarget
        ? t("research.workbench.save_location_change", "Change location…")
        : t("research.workbench.save_location_choose", "Choose location…");
    }
  }

  /* Resolve the dialog session's destination. The picker is opened before any
   * network work so a browser still sees the click as the user gesture. */
  function ensureSaveTarget(saveAs, dialog) {
    if (!saveAs && finalSaveTarget) {
      return global.Promise.resolve(finalSaveTarget);
    }
    return chooseSaveLocation().then(function (target) {
      if (!target) { return null; }
      finalSaveTarget = target;
      updateFinalSaveLocation(dialog);
      return target;
    });
  }

  function toBlob(data, mime) {
    if (global.Blob && data instanceof global.Blob) { return data; }
    return new global.Blob([data], { type: mime || "application/octet-stream" });
  }

  function toBytes(value) {
    if (global.Blob && value instanceof global.Blob) {
      return value.arrayBuffer().then(function (buffer) {
        return new global.Uint8Array(buffer);
      });
    }
    if (value instanceof global.Uint8Array) {
      return global.Promise.resolve(value);
    }
    if (global.ArrayBuffer && value instanceof global.ArrayBuffer) {
      return global.Promise.resolve(new global.Uint8Array(value));
    }
    var text = String(value === undefined || value === null ? "" : value);
    if (typeof global.TextEncoder === "function") {
      return global.Promise.resolve(new global.TextEncoder().encode(text));
    }
    var utf8 = unescape(encodeURIComponent(text));
    var out = new global.Uint8Array(utf8.length);
    for (var index = 0; index < utf8.length; index += 1) {
      out[index] = utf8.charCodeAt(index);
    }
    return global.Promise.resolve(out);
  }

  function base64Of(bytes) {
    var binary = "";
    var chunk = 0x4000;
    for (var index = 0; index < bytes.length; index += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(index, index + chunk));
    }
    return global.btoa(binary);
  }

  function extensionForMime(mime, fallback) {
    var type = String(mime || "").split(";")[0].trim().toLowerCase();
    var known = {
      "text/markdown": "md", "text/x-markdown": "md",
      "text/html": "html", "application/x-tex": "tex", "text/x-tex": "tex",
      "application/json": "json", "application/pdf": "pdf",
      "image/svg+xml": "svg", "image/png": "png", "image/jpeg": "jpg",
      "image/gif": "gif", "image/webp": "webp", "video/mp4": "mp4",
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
      "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx"
    };
    if (known[type]) { return known[type]; }
    var suffix = type.indexOf("/") >= 0 ? type.split("/")[1] : "";
    if (suffix) {
      suffix = suffix.replace(/[^a-z0-9].*$/, "");
      if (suffix) { return suffix; }
    }
    return fallback || "bin";
  }

  function writeToSaveTarget(target, name, data, mime) {
    if (target.kind === "native") {
      return toBytes(data).then(function (bytes) {
        return invokeNative("pf_save_file", {
          dir: target.path,
          name: name,
          dataB64: base64Of(bytes)
        });
      }).then(function (saved) {
        return String(saved || (String(target.path).replace(/\/+$/, "") + "/" + name));
      });
    }
    if (target.kind === "fsdir") {
      var blob = toBlob(data, mime);
      return target.handle.getFileHandle(name, { create: true }).then(function (fileHandle) {
        return fileHandle.createWritable().then(function (writable) {
          return writable.write(blob).then(function () {
            return writable.close();
          });
        });
      }).then(function () {
        return target.label + "/" + name;
      });
    }
    var ok = downloadBlob(name, toBlob(data, mime), mime);
    if (!ok) {
      return global.Promise.reject(new Error("This host cannot download a file"));
    }
    return global.Promise.resolve(name);
  }

  function savedMessage(path) {
    return t("research.workbench.saved_to", "Saved to {path}", { path: path });
  }

  function errorMessage(error, fallback) {
    if (error === undefined || error === null) { return fallback; }
    if (typeof error === "string") { return error || fallback; }
    return error.message || fallback;
  }

  /* Right-click / ContextMenu / Shift+F10 on a save button opens the menu in
   * whichever modal layer owns the button (the dialog or the media viewer). */
  function wireSaveContextMenu(container) {
    if (!container || !container.addEventListener) { return; }
    function owner(event) {
      var target = event.target;
      return target && target.closest
        ? target.closest("[data-save-action='true']") : null;
    }
    container.addEventListener("contextmenu", function (event) {
      var button = owner(event);
      if (!button) { return; }
      event.preventDefault();
      openSaveMenu(button);
    });
    container.addEventListener("keydown", function (event) {
      if (event.key !== "ContextMenu" &&
          !(event.shiftKey && event.key === "F10")) { return; }
      var button = owner(event);
      if (!button) { return; }
      event.preventDefault();
      openSaveMenu(button);
    });
  }

  function closeSaveMenu() {
    if (saveMenuCleanup) { saveMenuCleanup(); saveMenuCleanup = null; }
    if (saveMenuNode && saveMenuNode.parentNode) {
      saveMenuNode.parentNode.removeChild(saveMenuNode);
    }
    saveMenuNode = null;
  }

  /* Right-click (or the Context Menu / Shift+F10 key) on any save button in
   * the dialog offers "Save" (the session folder) and "Save as…" (pick again). */
  function openSaveMenu(anchor) {
    closeSaveMenu();
    if (!anchor || !global.document) { return; }
    var menu = el("div", "pf-save-menu");
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", t("research.workbench.save_menu", "Save options"));
    var current = finalSaveTarget && finalSaveTarget.kind !== "browser"
      ? t("research.workbench.save_menu_current", "Save to {location}",
          { location: saveTargetLabel(finalSaveTarget) })
      : t("research.workbench.save_menu_first", "Save…");
    var saveNow = el("button", "pf-save-menu-item", current);
    saveNow.type = "button";
    saveNow.setAttribute("role", "menuitem");
    saveNow.addEventListener("click", function () {
      closeSaveMenu();
      finalSaveAsNext = false;
      anchor.click();
    });
    var saveAs = el("button", "pf-save-menu-item",
      t("research.workbench.save_menu_as", "Save as…"));
    saveAs.type = "button";
    saveAs.setAttribute("role", "menuitem");
    saveAs.addEventListener("click", function () {
      closeSaveMenu();
      finalSaveAsNext = true;
      anchor.click();
    });
    menu.appendChild(saveNow);
    menu.appendChild(saveAs);
    global.document.body.appendChild(menu);
    if (anchor.getBoundingClientRect) {
      var rect = anchor.getBoundingClientRect();
      var width = 260;
      var left = Math.max(8, Math.min(rect.left,
        (global.innerWidth || 1024) - width - 8));
      var top = rect.bottom + 4;
      if (global.innerHeight && top + 90 > global.innerHeight) {
        top = Math.max(8, rect.top - 88);
      }
      menu.style.position = "fixed";
      menu.style.left = left + "px";
      menu.style.top = top + "px";
    }
    saveMenuNode = menu;
    var onDocumentDown = function (event) {
      if (!saveMenuNode) { return; }
      if (saveMenuNode === event.target ||
          (saveMenuNode.contains && saveMenuNode.contains(event.target))) {
        return;
      }
      closeSaveMenu();
    };
    var onMenuKey = function (event) {
      if (!saveMenuNode) { return; }
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeSaveMenu();
        if (anchor.focus) { anchor.focus(); }
      }
    };
    global.document.addEventListener("mousedown", onDocumentDown, true);
    global.document.addEventListener("keydown", onMenuKey, true);
    saveMenuCleanup = function () {
      global.document.removeEventListener("mousedown", onDocumentDown, true);
      global.document.removeEventListener("keydown", onMenuKey, true);
    };
    saveNow.focus();
  }

  function saveFinalOutput(format, payload, synth, markdown, dialog) {
    var saveAs = consumeSaveAs();
    function statusNode() {
      var row = dialog && dialog.querySelector("[data-role='final-save-status']");
      if (!row) {
        row = el("p", "pf-final-save-status", "");
        row.setAttribute("data-role", "final-save-status");
        (dialog && dialog.querySelector(".pf-final-body") || dialog || document.body)
          .appendChild(row);
      }
      return row;
    }
    function reportSaved(message, failed) {
      var row = statusNode();
      if (!row) { return; }
      row.hidden = false;
      row.textContent = message;
      row.classList.toggle("is-error", Boolean(failed));
    }
    function cancelled() {
      reportSaved(t("research.workbench.save_cancelled", "Save cancelled"), false);
    }
    function failed(error) {
      reportSaved(errorMessage(error,
        t("research.workbench.save_failed", "Could not save the file")), true);
    }
    return ensureSaveTarget(saveAs, dialog).then(function (target) {
      if (!target) { cancelled(); return null; }
      if (format === "md") {
        return writeToSaveTarget(target, finalFilename("md"),
          markdown || finalMarkdown(payload, synth), "text/markdown")
          .then(function (saved) { reportSaved(savedMessage(saved), false); });
      }
      if (format === "tex") {
        return postJSON(API + "/final-output-tex", { task_id: taskId })
          .then(function (res) {
            var body = payloadOf(res.body);
            if (!res.ok) { throw new Error(body.error || "download failed"); }
            return writeToSaveTarget(target, finalFilename("tex"),
              String(body.tex || ""), "application/x-tex").then(function (saved) {
              if (body.paper_ready === false) {
                var blockers = (body.blockers || []).join(", ");
                reportSaved(t("research.workbench.download_tex_blockers",
                  "Downloaded .tex with manuscript blockers: ") +
                  (blockers || "unknown") + " \u00b7 " + saved, true);
              } else {
                reportSaved(savedMessage(saved), false);
              }
            });
          });
      }
      return global.fetch(API + "/final-output-html?task_id=" + encodeURIComponent(taskId),
        { credentials: "same-origin" }).then(function (response) {
        if (!response.ok) { throw new Error("download failed"); }
        return response.text();
      }).then(function (html) {
        return writeToSaveTarget(target, finalFilename("html"), html, "text/html")
          .then(function (saved) { reportSaved(savedMessage(saved), false); });
      });
    }).catch(failed);
  }

  function svgToPngBlob(diagram) {
    return new global.Promise(function (resolve, reject) {
      var svg = String((diagram && diagram.svg) || "");
      if (!svg) { reject(new Error("PNG export unavailable")); return; }
      var blob = new global.Blob([svg], { type: "image/svg+xml;charset=utf-8" });
      var url = global.URL.createObjectURL(blob);
      var image = new global.Image();
      image.onload = function () {
        var canvas = global.document.createElement("canvas");
        canvas.width = image.naturalWidth || Number(diagram.width) || 960;
        canvas.height = image.naturalHeight || Number(diagram.height) || 250;
        var context = canvas.getContext("2d");
        context.drawImage(image, 0, 0);
        global.URL.revokeObjectURL(url);
        canvas.toBlob(function (png) {
          if (!png) { reject(new Error("PNG export unavailable")); return; }
          resolve(png);
        }, "image/png");
      };
      image.onerror = function () {
        global.URL.revokeObjectURL(url);
        reject(new Error("PNG export unavailable"));
      };
      image.src = url;
    });
  }

  function saveDiagram(diagram, dialog, asPng) {
    var saveAs = consumeSaveAs();
    var figure = dialog && dialog.querySelector("[data-diagram='" + diagram.id + "']");
    var status = figure && figure.querySelector("[data-role='diagram-status']");
    function say(message, failed) {
      if (!status) { return; }
      status.textContent = message;
      status.classList.toggle("is-error", Boolean(failed));
    }
    return ensureSaveTarget(saveAs, dialog).then(function (target) {
      if (!target) {
        say(t("research.workbench.save_cancelled", "Save cancelled"), false);
        return null;
      }
      var stem = String(diagram.id || "diagram")
        .replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "diagram";
      if (!asPng) {
        return writeToSaveTarget(target, stem + ".svg", String(diagram.svg || ""),
          "image/svg+xml").then(function (saved) {
          say(savedMessage(saved), false);
        });
      }
      return svgToPngBlob(diagram).then(function (png) {
        return writeToSaveTarget(target, stem + ".png", png, "image/png")
          .then(function (saved) { say(savedMessage(saved), false); });
      });
    }).catch(function (error) {
      say(errorMessage(error,
        t("research.workbench.save_failed", "Could not save the file")), true);
    });
  }

  function artifactFilename(row, mime) {
    if (row && row.filename) { return String(row.filename); }
    var base = String((row && (row.id || row.title)) || "artifact")
      .replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "artifact";
    return base + "." + extensionForMime(mime || (row && row.mime));
  }

  function saveArtifactRow(row, target) {
    var name = artifactFilename(row, row && row.mime);
    var url = (row && row.download) ? String(row.download)
      : API + "/final-output-artifact?task_id=" + encodeURIComponent(taskId) +
        "&artifact=" + encodeURIComponent(row.id);
    return global.fetch(url, { credentials: "same-origin" }).then(function (response) {
      if (!response.ok) { throw new Error("build failed"); }
      var header = response.headers && response.headers.get
        ? response.headers.get("content-disposition") : "";
      if (header) {
        var match = /filename="([^"]+)"/.exec(header);
        if (match && match[1]) { name = match[1]; }
      }
      return response.blob();
    }).then(function (blob) {
      return writeToSaveTarget(target, name, blob, blob.type || (row && row.mime));
    });
  }

  function saveMediaRow(row, target) {
    if (row && row.src && !row.id) {
      return global.fetch(row.src, { credentials: "same-origin" }).then(function (response) {
        if (!response.ok) { throw new Error("HTTP " + response.status); }
        return response.blob();
      }).then(function (blob) {
        var base = String(row.title || "media")
          .replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "media";
        var type = String(blob.type || "").split(";")[0];
        var name = base + "." + extensionForMime(type,
          String(type.split("/")[1] || "bin"));
        return writeToSaveTarget(target, name, blob, blob.type);
      });
    }
    return saveArtifactRow(row, target);
  }

  var mediaViewer = null;

  function advisoryPanel(host, row) {
    var existing = host.querySelector(".pf-advisory");
    if (existing) { existing.remove(); }
    var panel = el("div", "pf-advisory");
    panel.appendChild(el("p", "pf-advisory-badge",
      "Advisory only — nothing is accepted, rejected, deleted or rewritten."));
    host.appendChild(panel);
    return panel;
  }

  function recordAdvisory(panel, row, decision) {
    postJSON(API + "/final-output-review-decision",
             { task_id: taskId, artifact_id: row.id, decision: decision })
      .then(function (res) {
        var body = payloadOf(res.body);
        if (!res.ok) { throw new Error(body.error || "record failed"); }
        var line = el("p", "pf-advisory-row",
          "Recorded: " + decision + " (no artifact was changed).");
        panel.appendChild(line);
      })
      .catch(function (err) {
        panel.appendChild(el("p", "pf-advisory-row",
          "Decision not recorded: " + ((err && err.message) || "request failed")));
      });
  }

  function runAdvisoryReview(host, row, trigger) {
    var panel = advisoryPanel(host, row);
    var busy = el("p", "pf-advisory-row", "Reviewing the rendered artifact…");
    panel.appendChild(busy);
    trigger.disabled = true;
    trigger.textContent = "Reviewing…";
    postJSON(API + "/final-output-review",
             { task_id: taskId, artifact_id: row.id })
      .then(function (res) {
        var body = payloadOf(res.body);
        busy.remove();
        if (!res.ok) { throw new Error(body.error || "review failed"); }
        if (body.unavailable) {
          panel.appendChild(el("p", "pf-advisory-row",
            "Advisory review unavailable: " + String(body.reason || "unavailable")));
          return;
        }
        var review = body.review || {};
        var results = review.results || [];
        if (!results.length) {
          panel.appendChild(el("p", "pf-advisory-row",
            "The model returned no typed decision; nothing is inferred."));
        }
        results.forEach(function (result) {
          var confidence = result.confidence === null || result.confidence === undefined
            ? "no calibrated confidence" : Math.round(Number(result.confidence) * 100) + "%";
          panel.appendChild(el("p", "pf-advisory-row",
            String(result.question || "question") + " — " +
            String(result.answer || result.status || "abstain") + " (" + confidence + ")"));
        });
        var actions = el("div", "pf-media-actions");
        var acknowledge = el("button", "pf-final-action", "Acknowledge");
        acknowledge.type = "button";
        acknowledge.addEventListener("click", function () {
          recordAdvisory(panel, row, "acknowledge");
        });
        var dismiss = el("button", "pf-final-action", "Dismiss");
        dismiss.type = "button";
        dismiss.addEventListener("click", function () {
          recordAdvisory(panel, row, "dismiss");
        });
        actions.appendChild(acknowledge);
        actions.appendChild(dismiss);
        panel.appendChild(actions);
      })
      .catch(function (err) {
        busy.remove();
        panel.appendChild(el("p", "pf-advisory-row",
          "Advisory review failed: " + ((err && err.message) || "request failed")));
      })
      .then(function () {
        trigger.disabled = false;
        trigger.textContent = "Review (advisory)";
      });
  }

  function closeMediaViewer() {
    if (!mediaViewer) { return; }
    var node = mediaViewer.node;
    var returnTo = mediaViewer.returnTo;
    mediaViewer = null;
    node.remove();
    if (returnTo && returnTo.focus) { returnTo.focus(); }
  }

  function renderMediaItem(host, row, index, rows) {
    host.textContent = "";
    var art = el("div", "pf-media-art");
    /* An inline media item carries its own URL; a planned artifact is streamed
     * from the artifact route. The viewer is the same for both, so a reader who
     * clicks a still inside the answer gets the same controls as the gallery. */
    var src = String(row.src || "").trim() ||
      (API + "/final-output-artifact?task_id=" + encodeURIComponent(taskId) +
       "&artifact=" + encodeURIComponent(row.id));
    var reduceMotion = global.matchMedia &&
      global.matchMedia("(prefers-reduced-motion: reduce)").matches;
    art.setAttribute("aria-busy", "true");
    var loading = el("p", "pf-media-loading", "Loading preview…");
    art.appendChild(loading);
    function clearLoading() {
      art.setAttribute("aria-busy", "false");
      if (loading && loading.parentNode) { loading.remove(); }
    }
    function showMediaError() {
      art.textContent = "";
      art.setAttribute("aria-busy", "false");
      art.appendChild(el("p", "pf-media-error",
        "Preview unavailable. Use Save file to download this artifact."));
    }
    if (row.kind === "video") {
      var video = global.document.createElement("video");
      video.controls = true;
      video.autoplay = !reduceMotion;
      video.muted = true;
      video.playsInline = true;
      video.preload = "metadata";
      video.setAttribute("aria-label", String(row.title || "Video artifact"));
      video.addEventListener("loadeddata", clearLoading);
      video.addEventListener("canplay", clearLoading);
      video.addEventListener("error", showMediaError);
      video.src = src;
      art.appendChild(video);
    } else if (row.kind === "figure" || row.kind === "interactive") {
      var frame = global.document.createElement("iframe");
      frame.className = "pf-media-html";
      frame.title = String(row.title || (row.kind === "interactive"
        ? "Interactive viewer" : "Figure bundle"));
      frame.setAttribute("sandbox", row.kind === "interactive" ? "allow-scripts" : "");
      frame.addEventListener("load", clearLoading);
      frame.src = src;
      art.appendChild(frame);
    } else if (String(row.mime || "").indexOf("svg") >= 0 && row.svg) {
      var svgPreview = global.document.createElement("img");
      svgPreview.alt = String(row.caption || row.title || "SVG artifact");
      svgPreview.src = "data:image/svg+xml;base64," +
        global.btoa(unescape(encodeURIComponent(String(row.svg))));
      var source = el("pre", "pf-media-source", String(row.svg));
      source.hidden = true;
      svgPreview.addEventListener("load", clearLoading);
      svgPreview.addEventListener("error", showMediaError);
      art.appendChild(svgPreview);
      art.appendChild(source);
      var mode = el("div", "pf-media-actions");
      var previewButton = el("button", "pf-final-action", "Preview");
      previewButton.type = "button";
      previewButton.addEventListener("click", function () {
        svgPreview.hidden = false; source.hidden = true;
      });
      var sourceButton = el("button", "pf-final-action", "Source");
      sourceButton.type = "button";
      sourceButton.addEventListener("click", function () {
        svgPreview.hidden = true; source.hidden = false;
      });
      mode.appendChild(previewButton);
      mode.appendChild(sourceButton);
      art.appendChild(mode);
    } else {
      var image = global.document.createElement("img");
      image.alt = String(row.caption || row.title || "Animated artifact");
      image.addEventListener("load", clearLoading);
      image.addEventListener("error", showMediaError);
      image.src = src;
      art.appendChild(image);
    }
    host.appendChild(art);
    var caption = el("p", "pf-media-caption",
      String(row.title || row.id) + " — " + String(row.reason || row.caption || ""));
    host.appendChild(caption);
    var actions = el("div", "pf-media-actions");
    var prev = el("button", "pf-final-action", "Previous");
    prev.type = "button";
    prev.disabled = index <= 0;
    prev.addEventListener("click", function () {
      renderMediaItem(host, rows[index - 1], index - 1, rows);
    });
    actions.appendChild(prev);
    var next = el("button", "pf-final-action", "Next");
    next.type = "button";
    next.disabled = index >= rows.length - 1;
    next.addEventListener("click", function () {
      renderMediaItem(host, rows[index + 1], index + 1, rows);
    });
    actions.appendChild(next);
    var save = el("button", "pf-final-action", "Save file");
    save.type = "button";
    save.setAttribute("data-save-action", "true");
    save.addEventListener("click", function () {
      var saveAs = consumeSaveAs();
      ensureSaveTarget(saveAs, finalDialog).then(function (target) {
        if (!target) {
          caption.textContent = t("research.workbench.save_cancelled", "Save cancelled");
          return null;
        }
        return saveMediaRow(row, target).then(function (saved) {
          caption.textContent = savedMessage(saved);
        });
      }).catch(function (err) {
        caption.textContent = errorMessage(err,
          "This host will not let the page read the file.");
      });
    });
    actions.appendChild(save);
    if (String(row.mime || "").indexOf("image/") === 0) {
      var reviewButton = el("button", "pf-final-action", "Review (advisory)");
      reviewButton.type = "button";
      reviewButton.addEventListener("click", function () {
        runAdvisoryReview(host, row, reviewButton);
      });
      actions.appendChild(reviewButton);
    }
    actions.appendChild(el("span", "pf-media-count",
      String(index + 1) + " / " + String(rows.length)));
    host.appendChild(actions);
  }

  function openMediaViewer(rows, start, trigger) {
    closeMediaViewer();
    if (!rows || !rows.length) { return; }
    var overlay = el("div", "pf-media-overlay");
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-label", "Artifact viewer");
    var panel = el("div", "pf-media-panel");
    var header = el("div", "pf-media-header");
    header.appendChild(el("h3", "pf-final-heading", "Artifact viewer"));
    var close = el("button", "pf-final-action", "Close");
    close.type = "button";
    close.addEventListener("click", closeMediaViewer);
    header.appendChild(close);
    panel.appendChild(header);
    var body = el("div", "pf-media-body");
    panel.appendChild(body);
    overlay.appendChild(panel);
    global.document.body.appendChild(overlay);
    mediaViewer = { node: overlay, returnTo: trigger || null };
    wireSaveContextMenu(overlay);
    overlay.addEventListener("keydown", function (event) {
      if (event.key === "Escape") { event.preventDefault(); closeMediaViewer(); return; }
      if (event.key !== "Tab") { return; }
      var focusable = panel.querySelectorAll("button, [href], video, iframe");
      if (!focusable.length) { return; }
      var first = focusable[0];
      var last = focusable[focusable.length - 1];
      if (event.shiftKey && global.document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && global.document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
    close.focus();
    renderMediaItem(body, rows[start] || rows[0], start || 0, rows);
  }

  function renderArtifacts(host, payload, dialog) {
    var rows = (payload && payload.artifacts) || [];
    if (!rows.length) { return; }
    var section = el("section", "pf-final-artifacts");
    var heading = el("h3", "pf-final-heading", "Suitable artifacts");
    section.appendChild(heading);
    section.appendChild(el("p", "pf-final-hint",
      "These are generated only when this answer's data supports them; nothing is invented."));
    rows.forEach(function (row) {
      var line = el("div", "pf-artifact-row");
      var copy = el("div", "pf-artifact-copy");
      copy.appendChild(el("b", "", String(row.title || row.id)));
      copy.appendChild(el("span", "pf-artifact-reason", String(row.reason || "")));
      line.appendChild(copy);
      var status = el("span", "pf-artifact-status", "");
      var mediaRows = rows.filter(function (item) {
        return item.kind === "video" || item.kind === "animation" ||
          item.kind === "figure" || item.kind === "interactive";
      });
      if (mediaRows.indexOf(row) >= 0) {
        var open = el("button", "pf-final-action", "Open");
        open.type = "button";
        open.addEventListener("click", function () {
          openMediaViewer(mediaRows, mediaRows.indexOf(row), open);
        });
        line.appendChild(open);
      }
      var button = el("button", "pf-final-action", "Build & save");
      button.type = "button";
      button.setAttribute("data-save-action", "true");
      button.addEventListener("click", function () {
        var saveAs = consumeSaveAs();
        function show(text, failed) {
          status.textContent = text;
          status.classList.remove("is-ok");
          status.classList.toggle("is-error", Boolean(failed));
          if (!failed) { status.classList.add("is-ok"); }
        }
        ensureSaveTarget(saveAs, dialog).then(function (target) {
          if (!target) {
            show(t("research.workbench.save_cancelled", "Save cancelled"), false);
            return null;
          }
          button.disabled = true;
          show("Building…", false);
          return saveArtifactRow(row, target).then(function (saved) {
            show(savedMessage(saved), false);
          }).catch(function (err) {
            show(errorMessage(err, "Build failed"), true);
          }).then(function () { button.disabled = false; });
        }).catch(function (err) {
          show(errorMessage(err, "Could not choose a folder"), true);
          button.disabled = false;
        });
      });
      line.appendChild(button);
      line.appendChild(status);
      section.appendChild(line);
    });
    host.appendChild(section);
  }

  function renderDiagrams(host, payload, dialog) {
    var rows = (payload && payload.diagrams) || [];
    if (!rows.length) { return; }
    var section = el("section", "pf-final-diagrams");
    section.appendChild(el("h3", "pf-final-heading",
      t("research.workbench.figures", "Figures")));
    rows.forEach(function (row) {
      if (!row || !row.svg) { return; }
      var figure = el("figure", "pf-diagram");
      figure.setAttribute("data-diagram", String(row.id || ""));
      var art = el("div", "pf-diagram-art");
      art.innerHTML = String(row.svg);
      figure.appendChild(art);
      var caption = el("figcaption", "pf-diagram-caption");
      caption.appendChild(el("b", "", String(row.title || "Diagram")));
      caption.appendChild(el("span", "pf-diagram-sub", String(row.subtitle || "")));
      figure.appendChild(caption);
      var actions = el("div", "pf-diagram-actions");
      var save = el("button", "pf-final-action", "Save SVG");
      save.type = "button";
      save.setAttribute("data-save-action", "true");
      save.addEventListener("click", function () { saveDiagram(row, dialog, false); });
      actions.appendChild(save);
      var png = el("button", "pf-final-action", "Save PNG");
      png.type = "button";
      png.setAttribute("data-save-action", "true");
      png.addEventListener("click", function () { saveDiagram(row, dialog, true); });
      actions.appendChild(png);
      var status = el("span", "pf-diagram-status", "");
      status.setAttribute("data-role", "diagram-status");
      actions.appendChild(status);
      figure.appendChild(actions);
      section.appendChild(figure);
    });
    host.appendChild(section);
  }

  function renderPaperGrounding(host, gate) {
    if (!gate || !gate.ran) { return; }
    var section = el("section", "pf-paper-grounding");
    section.appendChild(el("h3", "pf-final-heading",
      t("research.workbench.paper_grounding", "Paper grounding")));
    var measures = gate.measures || {};
    var bits = Object.keys(measures).map(function (key) {
      var value = measures[key];
      return key + "=" + (value === null || value === undefined
        ? "not computed" : String(value));
    });
    section.appendChild(el("p", "pf-final-note",
      t("research.workbench.paper_grounding_status",
        "Gate {status} · measures {measures}",
        { status: String(gate.status || "failed"),
          measures: bits.join(" · ") || "none" })));
    (gate.reasons || []).forEach(function (reason) {
      section.appendChild(el("p", "pf-final-note", String(reason)));
    });
    host.appendChild(section);
  }

  function renderSourceRoute(host, payload) {
    var route = payload && payload.source_route;
    if (!route || !Object.keys(route).length) { return; }
    var details = el("details", "pf-route");
    var summary = el("summary", "pf-route-summary",
      "Source route — " + String(route.domain || "unknown") + " · " +
      String(route.coverage || "focused") +
      (route.ambiguous ? " · ambiguous" : ""));
    details.appendChild(summary);
    var lines = [];
    if (route.senses && route.senses.length) {
      lines.push("Interpretations: " + route.senses.map(function (row) {
        return row.label || row.domain || "";
      }).join("; "));
    }
    if (route.entities && route.entities.length) {
      lines.push("Entities: " + route.entities.join(", "));
    }
    if (route.domain_signals) {
      var signals = route.domain_signals;
      lines.push("Understanding: keyword=" + String(signals.keyword || "—") +
        " · model=" + String(signals.model || "—") +
        (signals.agreed ? " · agreed" : " · model refined") +
        " · medical floor=" + String(Boolean(signals.medical_floor)));
    }
    if (route.source_types && route.source_types.length) {
      lines.push("Source types: " + route.source_types.join(", "));
    }
    if (route.adapters && route.adapters.length) {
      lines.push("Adapters: " + route.adapters.join(", "));
    }
    var plan = route.tool_plan;
    if (plan && plan.tools) {
      var available = plan.tools.filter(function (row) { return row.available; })
        .map(function (row) { return row.id; });
      var unavailable = plan.tools.filter(function (row) { return !row.available; })
        .map(function (row) { return row.id + " (" + (row.reason || "unavailable") + ")"; });
      if (available.length) { lines.push("Available tools: " + available.join(", ")); }
      if (unavailable.length) { lines.push("Unavailable: " + unavailable.join(", ")); }
    }
    var controller = route.controller_plan;
    if (controller && controller.probes) {
      lines.push("First probes: " + controller.probes.map(function (row) {
        return row.tool;
      }).join(" → "));
    }
    if (controller && controller.budget) {
      lines.push("Probe budget: " + String(controller.budget.used || 0) + "/" +
        String(controller.budget.max_probes || 0));
    }
    if (controller && controller.stop) {
      lines.push("Stop: " + String(controller.stop));
    }
    if (controller && controller.uncovered && controller.uncovered.length) {
      lines.push("Uncovered: " + controller.uncovered.join("; "));
    }
    if (route.reason) { lines.push("Why: " + String(route.reason)); }
    if (route.applied && route.applied.length) {
      lines.push("Policy applied: " + route.applied.join("; "));
    }
    var taskPlan = payload && payload.task_plan;
    if (taskPlan && taskPlan.steps && taskPlan.steps.length) {
      var done = taskPlan.steps.filter(function (step) {
        return step.status === "complete";
      }).length;
      lines.push("Task plan: " + done + "/" + taskPlan.steps.length + " steps complete · " +
        String(((taskPlan.coverage || {}).ratio) == null ? "—" : taskPlan.coverage.ratio) +
        " provider coverage");
      var planTask = taskPlan.task || {};
      if (planTask.executor) {
        // The executor is the classifier's decision, not a guess made here.
        var auto = taskPlan.autosim || {};
        lines.push("Executor: " + String(planTask.executor) +
          (auto.delegated ? " · AutoSim step " + String(auto.step || "autosim") : ""));
      }
      taskPlan.steps.forEach(function (step) {
        var needs = []
          .concat(step.skills || [])
          .concat(step.tools || [])
          .concat(step.services || []);
        lines.push("  " + String(step.id) + " · " + String(step.label) + " — " +
          String(step.status) + (needs.length ? " · " + needs.join(", ") : ""));
      });
      var missing = ["skills", "tools", "services"].reduce(function (out, kind) {
        return out.concat(((taskPlan.coverage || {})[kind] || {}).missing || []);
      }, []);
      if (missing.length) { lines.push("Missing providers: " + missing.join(", ")); }
    }
    var body = el("div", "pf-route-body");
    lines.forEach(function (line) { body.appendChild(el("p", "", line)); });
    details.appendChild(body);
    host.appendChild(details);
  }

  /* Build the print-edition blocks from the same record the final-output
   * reader renders. Claim chips become bracketed citations; a diagram is a
   * sanitised SVG; an artifact is a line with its reason, never a promise that
   * a build happened. */
  function researchBlocks(payload, synth, markdown) {
    var blocks = [];
    var direct = payload && payload.direct;
    if (direct && direct.text) {
      blocks.push({ type: "callout", tone: "warn",
        text: "Direct model answer — not grounded in this run's sources. " +
          "The grounded report follows under its own heading." });
      String(direct.text || "").split(/\n{2,}/).forEach(function (chunk) {
        if (chunk.trim()) { blocks.push({ type: "paragraph", text: chunk.trim() }); }
      });
      if (direct.model) {
        blocks.push({ type: "paragraph", text: "Model: " + String(direct.model) +
          (direct.provider_id ? " · " + String(direct.provider_id) : "") });
      }
    }
    ((synth && synth.sections) || []).forEach(function (section) {
      if (section.heading) { blocks.push({ type: "heading", level: 2, text: section.heading }); }
      (section.paragraphs || []).forEach(function (para) {
        var text = String((para && para.text) || "");
        ((para && para.citations) || []).forEach(function (id) {
          if (text.indexOf("[" + id + "]") === -1) { text += " [" + id + "]"; }
        });
        if (text.trim()) { blocks.push({ type: "paragraph", text: text }); }
      });
      (section.blocks || []).forEach(function (row) { blocks.push(row); });
    });
    var uncertainties = (synth && synth.uncertainties) || [];
    if (uncertainties.length) {
      blocks.push({ type: "heading", level: 2, text: "Uncertainties" });
      blocks.push({ type: "list", items: uncertainties.map(function (row) {
        return typeof row === "string" ? row : JSON.stringify(row);
      }) });
    }
    ((payload && payload.diagrams) || []).forEach(function (row) {
      if (row && row.svg) {
        blocks.push({ type: "svg", svg: row.svg, title: row.title || "Figure",
          caption: row.subtitle || "" });
      }
    });
    var artifacts = (payload && payload.artifacts) || [];
    if (artifacts.length) {
      blocks.push({ type: "heading", level: 2, text: "Suitable artifacts" });
      blocks.push({ type: "list", items: artifacts.map(function (row) {
        return String(row.title || row.id || "artifact") +
          (row.reason ? " — " + String(row.reason) : "");
      }) });
    }
    if (!blocks.length && markdown && global.PFDocStyle) {
      return global.PFDocStyle.markdownBlocks(markdown);
    }
    return blocks;
  }

  function renderFormalArtifacts(host, rows) {
    if (!rows || !rows.length) { return; }
    var section = el("section", "pf-final-formal");
    section.appendChild(el("h3", "pf-final-formal-title",
      t("research.workbench.formal_artifacts", "Formal artifacts")));
    rows.forEach(function (row) {
      section.appendChild(el("p", "pf-final-formal-path",
        String(row.label || "Formal") + " · " + String(row.path || row.name || "")));
      var code = el("pre", "pf-final-code", String(row.text || ""));
      if (row.lang) {
        code.setAttribute("data-lang", String(row.lang));
        if (row.label) { code.setAttribute("data-lang-label", String(row.label)); }
      }
      if (row.gloss) {
        var gloss = el("p", "pf-final-gloss");
        gloss.appendChild(el("b", "", "English reading"));
        gloss.appendChild(el("span", "", String(row.gloss)));
        section.appendChild(gloss);
        var source = el("details", "pf-final-source");
        source.appendChild(el("summary", "pf-final-source-summary",
          String(row.label || "Formal") + " source"));
        source.appendChild(code);
        section.appendChild(source);
      } else {
        section.appendChild(code);
      }
      if (row.truncated) {
        section.appendChild(el("p", "pf-final-note",
          "This artifact was truncated for the reader; the file on disk is complete."));
      }
    });
    section.appendChild(el("p", "pf-final-note",
      t("research.workbench.formal_note",
        "Formal source is rendered as recorded. No English gloss or proof pass is implied by this reader.")));
    host.appendChild(section);
  }

  function showFinal(payload, synth, isHtml, trigger, markdown) {
    finalNotice = "";
    closeFinal();
    finalOpen = true;
    finalSaveTarget = null;
    finalSaveAsNext = false;
    finalReturnFocus = trigger || null;
    var overlay = el("div", "pf-final-overlay");
    overlay.setAttribute("data-role", "final-overlay");
    var dialog = el("div", "pf-final-dialog");
    var readingStyle = "serif";
    try {
      readingStyle = global.localStorage.getItem("pf-reading-style") || "serif";
    } catch (ignored) { /* storage unavailable */ }
    dialog.setAttribute("data-reading-style", readingStyle);
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-labelledby", "pf-final-title");
    dialog.tabIndex = -1;

    var head = el("div", "pf-final-head");
    var titleBox = el("div", "pf-final-title-box");
    var title = el("h2", "pf-final-title", payload.question || headingText());
    title.id = "pf-final-title";
    titleBox.appendChild(title);
    var bits = [t("research.workbench.final_output", "Final output")];
    if (isHtml) {
      bits.push(payload.name || "HTML");
      if (payload.bytes) { bits.push(formatBytes(payload.bytes)); }
    } else {
      if (synth.model) { bits.push(synth.model); }
      var validation = synth.validation || {};
      if (validation.accepted !== undefined && validation.accepted !== null) {
        bits.push(validation.accepted + " " +
          t("research.workbench.accepted", "accepted"));
      }
    }
    titleBox.appendChild(el("p", "pf-final-meta", bits.join(" \u00b7 ")));
    head.appendChild(titleBox);
    var actions = el("div", "pf-final-actions");
    if (!isHtml) {
      var save = el("button", "pf-final-action",
        t("research.workbench.download_md", "Download .md"));
      save.type = "button";
      save.title = "Save this final output as Markdown";
      save.setAttribute("data-save-action", "true");
      save.addEventListener("click", function () {
        saveFinalOutput("md", payload, synth, markdown, dialog);
      });
      actions.appendChild(save);
      var saveTex = el("button", "pf-final-action",
        t("research.workbench.download_tex", "Download .tex"));
      saveTex.type = "button";
      saveTex.title = "Save the deterministic LaTeX manuscript for this report";
      saveTex.setAttribute("data-save-action", "true");
      saveTex.addEventListener("click", function () {
        saveFinalOutput("tex", payload, synth, markdown, dialog);
      });
      actions.appendChild(saveTex);
    } else {
      var saveHtml = el("button", "pf-final-action",
        t("research.workbench.download_html", "Download .html"));
      saveHtml.type = "button";
      saveHtml.title = "Save this rendered final output as standalone HTML";
      saveHtml.setAttribute("data-save-action", "true");
      saveHtml.addEventListener("click", function () {
        saveFinalOutput("html", payload, synth, "", dialog);
      });
      actions.appendChild(saveHtml);
    }
    var print = el("button", "pf-final-action",
      t("research.workbench.print_pdf", "Print / PDF"));
    print.type = "button";
    print.title = "Print this final output, or save it as PDF from the print dialog";
    print.addEventListener("click", function () { printFinal(dialog); });
    actions.appendChild(print);
    if (!isHtml && global.PFDocStyle) {
      var styles = el("button", "pf-final-action",
        t("research.workbench.styles", "Styles"));
      styles.type = "button";
      styles.title = "Preview and export this answer in a document style";
      styles.addEventListener("click", function () { openStylePane(styles); });
      actions.appendChild(styles);
    }
    head.appendChild(actions);
    var close = el("button", "pf-final-close", "\u00d7");
    close.type = "button";
    close.setAttribute("aria-label", t("research.workbench.close_final", "Close final output"));
    close.addEventListener("click", closeFinal);
    head.appendChild(close);
    dialog.appendChild(head);

    /* Session save location: one folder per opening of this dialog. Every save
     * control inside the dialog writes there; closing forgets the choice. */
    var saveLocation = el("div", "pf-save-location");
    saveLocation.setAttribute("data-role", "final-save-location");
    var saveLocationText = el("span", "pf-save-location-text", "");
    saveLocationText.setAttribute("data-role", "final-save-location-text");
    saveLocation.appendChild(saveLocationText);
    var changeLocation = el("button", "pf-final-action pf-save-change",
      t("research.workbench.save_location_choose", "Choose location…"));
    changeLocation.type = "button";
    changeLocation.setAttribute("data-role", "final-save-change");
    changeLocation.addEventListener("click", function () {
      ensureSaveTarget(true, dialog).then(function (target) {
        if (target) { return; }
        var status = dialog.querySelector("[data-role='final-save-status']");
        if (status) {
          status.hidden = false;
          status.textContent = t("research.workbench.save_cancelled", "Save cancelled");
          status.classList.remove("is-error");
        }
      }).catch(function (error) {
        var status = dialog.querySelector("[data-role='final-save-status']");
        if (status) {
          status.hidden = false;
          status.textContent = errorMessage(error, "Could not choose a folder");
          status.classList.add("is-error");
        }
      });
    });
    saveLocation.appendChild(changeLocation);
    dialog.appendChild(saveLocation);
    var saveStatus = el("p", "pf-final-save-status", "");
    saveStatus.setAttribute("data-role", "final-save-status");
    saveStatus.hidden = true;
    dialog.appendChild(saveStatus);
    updateFinalSaveLocation(dialog);
    wireSaveContextMenu(dialog);

    var body = el("div", "pf-final-body");
    var direct = payload && payload.direct;
    if (direct && direct.text) {
      renderDirectAnswer(body, direct);
    }
    if (isHtml) {
      var frame = el("iframe", "pf-final-frame");
      frame.setAttribute("sandbox", "allow-scripts");
      frame.setAttribute("referrerpolicy", "no-referrer");
      frame.setAttribute("title", t("research.workbench.final_output", "Final output"));
      /* A normal same-origin URL, not srcdoc: the console's CSP forbids inline
       * scripts and srcdoc inherits it. The HTML route sends its own policy for
       * this one sandboxed document. */
      frame.src = API + "/final-output-html?task_id=" +
        encodeURIComponent(taskId) + "&v=" + Date.now();
      body.appendChild(frame);
      finalFrame = frame;
    } else if ((synth.sections || []).length) {
      /* The documented presentation is the structured answer: one paragraph per
       * section with the claim chips a reader can open. It used to be reachable
       * only when the payload carried no `markdown`, which is never — every run
       * with a report writes one — so the viewer printed the raw .md file and
       * the citation chips never rendered. The structured text leads; the file
       * itself stays one click away instead of replacing it. */
      renderFinalText(body, synth);
      if (markdown) {
        var source = el("details", "pf-final-source");
        source.appendChild(el("summary", "pf-final-source-summary",
          t("research.workbench.markdown_source",
            "Markdown source — the file this view renders")));
        source.appendChild(el("pre", "pf-final-markdown", markdown));
        body.appendChild(source);
      }
    } else if (markdown) {
      /* A report with no synthesis still has a heading/list/table structure.
       * Dumping the file into a <pre> made a perfectly good Markdown report
       * look like a log. The shared converter renders the same document the
       * PDF/HTML styles consume. */
      var markdownBlocks = null;
      /* The report's first lines are provenance about the run, written as
       * italic Markdown. The block converter joins them into a paragraph, so
       * they are separated here and rendered as small print above the answer
       * instead of reading as the first sentence of it. */
      var provenanceLines = [];
      var markdownForReader = String(markdown || "").split(/\r?\n/).filter(function (line) {
        var trimmed = line.trim();
        if (/^_[^_].*_$/.test(trimmed)) {
          provenanceLines.push(trimmed.replace(/^_|_$/g, "").trim());
          return false;
        }
        return true;
      }).join("\n");
      if (global.PFDocStyle && global.PFDocStyle.markdownBlocks) {
        markdownBlocks = global.PFDocStyle.markdownBlocks(markdownForReader);
      }
      if (markdownBlocks && markdownBlocks.length) {
        var markdownArticle = el("div", "pf-final-article");
        provenanceLines.forEach(function (line) {
          if (line) { markdownArticle.appendChild(el("p", "pf-final-provenance", line)); }
        });
        markdownBlocks.forEach(function (block) {
          /* The modal title already carries the question; the report's H1
           * would repeat it. Provenance lines wrapped in underscores are
           * evidence about the run, so they stay but read as small print. */
          if (block.type === "heading" && Number(block.level) === 1 &&
              String(block.text || "").trim() ===
              String(payload.question || "").trim()) {
            return;
          }
          if (block.type === "paragraph" &&
              /^_[^_][\s\S]*_$/.test(String(block.text || "").trim())) {
            markdownArticle.appendChild(el("p", "pf-final-provenance",
              String(block.text || "").trim().replace(/^_|_$/g, "")));
            return;
          }
          renderFinalBlock(markdownArticle, block, {});
        });
        body.appendChild(markdownArticle);
      } else {
        body.appendChild(el("pre", "pf-final-markdown", markdown));
      }
    } else {
      renderFinalText(body, synth);
    }
    renderDiagrams(body, payload, dialog);
    if (!isHtml && payload.htmlDeliverable) {
      var deliverable = el("details", "pf-final-deliverable");
      deliverable.appendChild(el("summary", "pf-final-source-summary",
        t("research.workbench.interactive_deliverable", "Interactive deliverable") +
        " — " + String(payload.htmlDeliverable)));
      var deliverableFrame = el("iframe", "pf-final-frame");
      deliverableFrame.setAttribute("sandbox", "allow-scripts");
      deliverableFrame.setAttribute("referrerpolicy", "no-referrer");
      deliverableFrame.setAttribute("title",
        t("research.workbench.final_output", "Final output") + " — " +
        String(payload.htmlDeliverable));
      deliverableFrame.src = API + "/final-output-html?task_id=" +
        encodeURIComponent(taskId);
      deliverable.appendChild(deliverableFrame);
      body.appendChild(deliverable);
    }
    renderFormalArtifacts(body, payload.formal);
    /* Diagnostics are not the answer. The route summary, the task plan and the
     * artifact suggestions used to sit in the reader's body beside the prose;
     * an everyday reader saw error codes, adapter names and probe budgets
     * before the answer. They stay in the same reader, one disclosure away. */
    var diagnostics = el("details", "pf-final-diagnostics");
    diagnostics.appendChild(el("summary", "pf-final-source-summary",
      t("research.workbench.diagnostics", "Run details and diagnostics")));
    renderPaperGrounding(diagnostics, payload.paper_grounding);
    renderArtifacts(diagnostics, payload, dialog);
    renderSourceRoute(diagnostics, payload);
    if (diagnostics.childNodes.length > 1) { body.appendChild(diagnostics); }
    dialog.appendChild(body);
    dialog.appendChild(el("p", "pf-final-hint",
      t("research.workbench.final_output_footer",
        "Esc closes \u00b7 drag the corner to resize")));

    overlay.appendChild(dialog);
    global.document.body.appendChild(overlay);
    global.document.body.classList.add("pf-final-locked");
    finalOverlay = overlay;
    finalDialog = dialog;
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay) { closeFinal(); }
    });
    finalKeyHandler = function (event) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeFinal();
        return;
      }
      if (event.key !== "Tab" || !finalDialog) { return; }
      var nodes = Array.prototype.slice.call(finalDialog.querySelectorAll(
        "button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])"));
      nodes = nodes.filter(function (node) { return node.offsetParent !== null; });
      if (!nodes.length) { return; }
      var first = nodes[0];
      var lastNode = nodes[nodes.length - 1];
      if (event.shiftKey && global.document.activeElement === first) {
        event.preventDefault(); lastNode.focus();
      } else if (!event.shiftKey && global.document.activeElement === lastNode) {
        event.preventDefault(); first.focus();
      }
    };
    global.document.addEventListener("keydown", finalKeyHandler);
    if (finalFrame) {
      finalMessageHandler = function (event) {
        if (!finalFrame || event.source !== finalFrame.contentWindow) { return; }
        var data = event.data || {};
        if (data.type === "pf-final-key" && data.key === "Escape") {
          closeFinal();
          return;
        }
        if (data.type !== "pf-final-height") { return; }
        var height = Number(data.height);
        if (!isFinite(height) || height <= 0) { return; }
        var cap = Math.max(260, (global.innerHeight || 800) * 0.72);
        finalFrame.style.height = Math.min(Math.max(220, height + 2), cap) + "px";
      };
      global.addEventListener("message", finalMessageHandler);
    }
    function openStylePane(trigger) {
      if (!global.PFDocStyle) { return; }
      if (stylePane) { stylePane.open(); return; }
      var subtitle = [t("research.workbench.final_output", "Final output")];
      if (synth && synth.model) { subtitle.push(String(synth.model)); }
      stylePane = global.PFDocStyle.createPane({
        host: dialog,
        body: body,
        options: {
          title: String((payload && payload.question) || headingText() || "Final output"),
          subtitle: subtitle.join(" · "),
          meta: "",
          blocks: researchBlocks(payload, synth, markdown),
          stem: String(taskId || "final-output"),
          prepareSave: function () {
            return ensureSaveTarget(consumeSaveAs(), dialog);
          },
          saveFile: function (name, data, mime) {
            if (!finalSaveTarget) {
              var missing = new Error("No save location chosen");
              missing.cancelled = true;
              return global.Promise.reject(missing);
            }
            return writeToSaveTarget(finalSaveTarget, name, data, mime);
          }
        },
        initialStyle: "generic",
        initialFormat: "pdf",
        returnTo: trigger,
        print: true
      });
      if (stylePane) { stylePane.open(); }
    }
    close.focus();
  }

  function focusFinal() {
    if (!finalDialog) { return; }
    var close = finalDialog.querySelector(".pf-final-close");
    if (close && close.focus) { close.focus(); }
  }

  function closeFinal() {
    closeSaveMenu();
    finalSaveTarget = null;
    finalSaveAsNext = false;
    if (finalMessageHandler) {
      global.removeEventListener("message", finalMessageHandler);
      finalMessageHandler = null;
    }
    if (finalKeyHandler) {
      global.document.removeEventListener("keydown", finalKeyHandler);
      finalKeyHandler = null;
    }
    if (stylePane) {
      stylePane.destroy();
      stylePane = null;
    }
    if (finalOverlay && finalOverlay.parentNode) {
      finalOverlay.parentNode.removeChild(finalOverlay);
    }
    if (global.document.body) {
      global.document.body.classList.remove("pf-final-locked");
    }
    var returnTo = finalReturnFocus;
    finalOpen = false;
    finalOverlay = null;
    finalDialog = null;
    finalFrame = null;
    finalReturnFocus = null;
    if (returnTo && returnTo.focus) {
      try { returnTo.focus(); } catch (err) { /* removed node */ }
    }
  }

  function render() {
    var root = mountRoot();
    if (!root) { return; }
    if (!state) { return; }
    /* A click or an arrow key rebuilds the tree, and the evidence fetch
     * rebuilds it again when it lands: focus was dropped on the first rebuild
     * and the keyboard user was returned to the body. Remember which row owned
     * focus and give it back after the panes are rebuilt. */
    var active = global.document.activeElement;
    var activeNode = active && active.getAttribute ? active.getAttribute("data-node") : null;
    if (!root.classList.contains("pf-workbench")) { shell(root); }
    var head = root.querySelector(".pf-workbench-question");
    if (head) { head.textContent = headingText(); }
    var meta = root.querySelector(".pf-workbench-meta");
    if (meta) { meta.textContent = metaText(); }
    root.querySelectorAll(".pf-workbench-tab").forEach(function (button) {
      var id = button.getAttribute("data-tab");
      var row = TAB_KEYS.filter(function (entry) { return entry[0] === id; })[0];
      if (row) { button.textContent = t(row[2], row[1]); }
      var active = id === tab;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
      button.setAttribute("tabindex", active ? "0" : "-1");
    });
    var readingHost = root.querySelector(".pf-workbench-reading");
    if (readingHost) {
      readingHost.setAttribute("aria-labelledby", "pf-workbench-tab-" + tab);
    }
    renderTree(root.querySelector(".pf-workbench-tree"));
    renderReading(readingHost);
    renderEvidence(root.querySelector(".pf-workbench-evidence"));
    updateFinalButton(root);
    if (activeNode) { focusNode(activeNode); }
    var strip = root.querySelector(".pf-workbench-strip");
    if (strip) {
      strip.textContent = lastError
        ? t("research.workbench.stale", "Evidence could not be refreshed: ") + lastError
        : (finalNotice || (report ? t("research.workbench.measured",
            "Evidence read from this run's artifacts.") : ""));
      strip.setAttribute("data-tone", lastError ? "warn" : "muted");
    }
  }

  function select(nodeId) {
    selected = nodeId;
    fetchEvidence();
    render();
  }

  function fetchEvidence() {
    if (!taskId) { return; }
    var body = { task_id: taskId };
    if (selected.indexOf("claim:") === 0) {
      body.claim_id = selected.slice(6);
      postJSON(API + "/claim", body).then(function (res) {
        var payload = payloadOf(res.body);
        evidence = { claim: payload.claim || null, missing: [] };
        render();
      }).catch(function (err) {
        lastError = (err && err.message) || "network"; render();
      });
      return;
    }
    body.node_id = selected;
    postJSON(API + "/evidence", body).then(function (res) {
      evidence = payloadOf(res.body);
      render();
    }).catch(function (err) {
      lastError = (err && err.message) || "network"; render();
    });
  }

  function refresh(force, previousPhase) {
    if (!state) { return; }
    if (!state.session || state.phase === "absent") {
      /* The frame now names no session. Keeping the previous run's tree and
       * report on screen would show one run's evidence under a heading that no
       * longer names it; the first load keeps its baseline sentence because
       * there is nothing to clear. */
      if (tree || report) {
        tree = null;
        report = null;
        evidence = null;
        cards = [];
        oa = null;
        stamp = "";
        taskId = "";
        finalNotice = "";
        render();
      }
      return;
    }
    var nextStamp = stampOf(state);
    if (!force && nextStamp === stamp && tree && report) {
      /* The report may already be on screen when the phase flips; the modal
       * still has to open for that transition even though no fetch is needed. */
      maybeAutoOpenFinal(previousPhase);
      return;
    }
    taskId = String(state.session);
    if (pending) { return; }
    pending = true;
    var body = { task_id: taskId };
    /* The cards read is additive: an older server (or a task without a report)
     * answers 404, and the drawer then simply renders no card. It must not take
     * the tree/report read down with it. */
    var cardsRequest = postJSON(API + "/cards", body).catch(function () {
      return { body: {} };
    });
    Promise.all([postJSON(API + "/tree", body), postJSON(API + "/report", body),
                 cardsRequest])
      .then(function (rows) {
        pending = false;
        lastError = "";
        tree = payloadOf(rows[0].body);
        report = (payloadOf(rows[1].body) || {}).report || null;
        cards = payloadOf(rows[2].body).cards || [];
        /* The stamp is recorded only after a read succeeded. Storing it up
         * front swallowed the frame that arrived while this one was in flight:
         * it had already been "seen", so nothing asked again and the workbench
         * kept a report the run had replaced. */
        stamp = nextStamp;
        render();
        fetchEvidence();
        maybeAutoOpenFinal(previousPhase);
        if (stampOf(state) !== stamp) { refresh(false); }
      }).catch(function (err) {
        pending = false;
        lastError = (err && err.message) || "network";
        render();
      });
  }

  function onState(event) {
    var detail = event && event.detail ? event.detail : {};
    if (!detail.state) { return; }
    var previousPhase = state ? state.phase : "";
    state = detail.state;
    announceRunState(state);
    if (!event.target || !event.target.querySelector ||
        !event.target.querySelector("[data-role='workbench']")) { return; }
    refresh(false, previousPhase);
  }

  /* The persistent status strip carries one run fact. This module already
   * receives every frame that changes it, so it is the publisher: the shell
   * listens and paints, and no second stream is opened. */
  function announceRunState(next) {
    if (!global.document || typeof global.CustomEvent !== "function") { return; }
    var pipeline = (next && next.pipeline) || {};
    global.document.dispatchEvent(new global.CustomEvent("pf:run-state", {
      detail: {
        phase: String((next && next.phase) || pipeline.phase || ""),
        pipeline: { running: pipeline.running === true }
      }
    }));
  }

  function init() {
    mountRoot();
    if (global.document) {
      global.document.addEventListener("pf:research-state", onState);
      /* Tabs are built once, so a locale change has to re-read their keys;
       * everything else is rebuilt by render() anyway. */
      global.document.addEventListener("pf:locale", function () { render(); });
    }
    if (global.AdvergeResearchPanel) { refresh(true); }
  }

  global.AdvergeResearchWorkbench = {
    init: init,
    render: render,
    refresh: refresh,
    /* Test seam: the block renderer without a live run, so the rich-content
     * contract can be exercised against the shipped bytes. */
    renderBlocks: function (host, blocks) {
      (Array.isArray(blocks) ? blocks : []).forEach(function (block) {
        renderFinalBlock(host, block, null);
      });
    },
    /* A snapshot taken at definition time was always null; the frame arrives
     * after this module loads, so the reader has to ask for the current one. */
    get state() { return state; },
    get tree() { return tree; },
    get report() { return report; },
    /* Test seam: drive the modal save session without an operating-system
     * dialog; the shipped helpers are the same ones the buttons call. */
    _save: {
      saveFinal: saveFinalOutput,
      saveDiagram: saveDiagram,
      artifact: saveArtifactRow,
      media: saveMediaRow,
      write: writeToSaveTarget,
      target: function () { return finalSaveTarget; },
      requestSaveAs: function () { finalSaveAsNext = true; },
      reset: function () { finalSaveTarget = null; finalSaveAsNext = false; closeSaveMenu(); },
      close: closeFinal
    }
  };

  if (global.document) {
    if (global.document.readyState === "loading") {
      global.document.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  }
}(typeof window !== "undefined" ? window : globalThis));
