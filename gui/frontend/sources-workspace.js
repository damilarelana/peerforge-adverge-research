/* PeerForge Adverge — curated sources workspace (PART 316 §316.7, PART 323 §323.2).
 *
 * One route, `/research/sources`, three numbered steps on a single screen:
 *
 *   1 Add      drop files, paste files or images, pick files, or paste a list of
 *              links. Every added row gets a verdict from the server, never
 *              from this file.
 *   2 Review   the list of what is on the shelf. Selecting a row fills the
 *              inspector; the inspector is the only place an item is changed
 *              or removed, because those verbs need a selection.
 *   3 Use      what the next run would receive, and which runs consumed an
 *              item. Read from usage.jsonl through the API.
 *
 * Rules this file follows, and that the contract tests pin:
 *
 *   - The toolbar holds only the three verbs that create or reveal (add files,
 *     add links, more). Retry / open / remove / tag live in the inspector.
 *   - Intake is three gestures, not one: drag onto the panel, paste onto it, or
 *     use a labelled control. The earlier build promised "drop files" in its
 *     step copy and bound no drop handler at all, and it collected links
 *     through `window.prompt`, which takes one URL, cannot be styled, and
 *     throws the paste away on cancel.
 *   - One file per request. Twenty files in one body is up to twenty base64
 *     copies of files that may each be the size limit, and one bad file then
 *     fails the other nineteen. Sequential also gives every row its own state,
 *     which is the thing a user actually wants to watch.
 *   - Nothing is parsed here. The client posts raw input and renders the
 *     server's record, so a preview can never disagree with what was saved.
 *   - A row with more than three facts is a two-line cell: name on line one,
 *     identifier muted on line two with a title.
 *   - The list caps its render at 200 rows and says "N of M shown".
 *   - Every interactive element carries a title stating what it does and when
 *     to use it, in the form "what — when".
 *   - Destructive verbs ask twice. `Remove` tombstones, so the first press asks
 *     and the second commits; there is no modal, because a modal for a
 *     reversible action trains people to dismiss modals.
 *
 * Transport comes from the caller: `getJSON`/`postJSON` are handed in by
 * `boot.js`. This module dereferences no transport of its own, which is why a
 * Node test can render it with a stub.
 */
(function (global) {
  "use strict";

  var RENDER_CAP = 200;
  var MAX_LINKS_PER_REQUEST = 50;
  var MAX_ITEM_BYTES = 64 * 1024 * 1024;
  var CONFIRM_MS = 6000;
  var VERDICT_LABEL = {
    ready: "ready",
    attachment_only: "stored, no text",
    unreadable: "could not be read",
    unusable: "unusable",
    removed: "removed"
  };

  /* Count agreement, resolved at render time from the catalogue's own rule.
   * This mirrors tr() because the catalogue loads after this module and a Node
   * import may load this module alone. */
  function plural(n, one, many) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (i18n && typeof i18n.plural === "function") { return i18n.plural(n, one, many); }
    return Number(n) === 1 ? one : many;
  }

  function dockReport(payload) {
    var dock = global.AdvergeProgressDock;
    if (dock && typeof dock.report === "function") { dock.report("panel:sources", payload); }
  }

  function dockClear() {
    var dock = global.AdvergeProgressDock;
    if (dock && typeof dock.clear === "function") { dock.clear("panel:sources"); }
  }

  function el(tag, className, text) {
    var node = global.document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function badge(record) {
    var node = el("span", "pf-src-badge pf-src-" + record.status,
                  VERDICT_LABEL[record.status] || record.status);
    node.title = "Status — " + (VERDICT_LABEL[record.status] || record.status) +
                 "; hover a row or open its inspector to see why";
    return node;
  }

  function footprint(bytes) {
    if (!bytes) { return "—"; }
    if (bytes < 1024) { return bytes + " B"; }
    if (bytes < 1024 * 1024) { return (bytes / 1024).toFixed(1) + " KB"; }
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  /* Pull http(s) links out of arbitrary pasted text: a list, a paragraph, a
   * browser selection, a bibliography line. Order is preserved and duplicates
   * are dropped here so the server is not asked to fetch the same page twice
   * in one batch. */
  var URL_IN_TEXT = /https?:\/\/[^\s<>"')\]]+/g;

  function urlsFromText(text) {
    var found = String(text || "").match(URL_IN_TEXT) || [];
    var seen = Object.create(null);
    var out = [];
    found.forEach(function (url) {
      var cleaned = url.replace(/[.,;:]+$/, "");
      if (seen[cleaned]) { return; }
      seen[cleaned] = true;
      out.push(cleaned);
    });
    return out;
  }

  function SourcesWorkspace(options) {
    var opts = options || {};
    this.root = opts.root;
    this.getJSON = opts.getJSON;
    this.postJSON = opts.postJSON;
    this.items = [];
    /* GAP-MEM-03: the saved queries from the same index read. */
    this.searches = [];
    this.selected = null;
    this.filter = "";
    this.step = 1;
    this.includeRemoved = false;
    /* PART 424: the shelf-health panel. `identityView` is which tab is open,
     * `identityPolicy` is the retention preview (never a deletion), and the two
     * caches hold the last server report so a re-render does not re-fetch. */
    this.identityView = null;
    this.identityPolicy = "notify_only";
    this.identityReport = null;
    this.identityTrash = null;
    this.identityNotifications = null;
    this.pending = 0;
    this.queue = [];
    this.chain = Promise.resolve();
    this.confirmTimer = null;
    this.dockTotal = 0;
    this.dockDone = 0;
    this.dockFailed = 0;
    this.dockClearTimer = null;
  }

  SourcesWorkspace.prototype.load = function () {
    var self = this;
    var request = this.includeRemoved
      ? this.postJSON("/api/v3/references/list", { include_removed: true })
      : this.getJSON("/api/v3/references/list");
    return request.then(function (payload) {
      /* The stdlib router wraps every reply as {status, payload}. Unwrap once
       * here so the rest of this file sees the record set, not the envelope. */
      var data = (payload && payload.payload) || payload || {};
      self.items = data.items || [];
      self.searches = data.saved_searches || [];
      self.render();
      /* A shelf reload makes the identity report stale. Re-read the open view
       * rather than leaving a count that describes the shelf before the last
       * upload; the section is not an independent cache. */
      if (self.identityView) { self.showIdentity(self.identityView); }
      return self.items;
    }).catch(function (error) {
      self.error("Cannot read the shelf: " + error);
    });
  };

  SourcesWorkspace.prototype.error = function (message) {
    var notice = this.root.querySelector(".pf-src-notice");
    if (notice) {
      notice.textContent = message;
      notice.hidden = false;
    }
  };

  SourcesWorkspace.prototype.notice = function (message) {
    var notice = this.root.querySelector(".pf-src-notice");
    if (notice) {
      notice.textContent = message;
      notice.hidden = false;
    }
  };

  SourcesWorkspace.prototype.render = function () {
    var self = this;
    var root = this.root;
    root.textContent = "";
    root.classList.add("pf-src-workspace");

    var head = el("header", "pf-src-head");
    head.appendChild(el("h1", "pf-src-title", "Curated sources"));
    head.appendChild(el("p", "pf-src-lede",
      "Files, images and links you vouch for. Kept across runs, passed only when readable."));
    root.appendChild(head);

    var steps = el("ol", "pf-src-steps");
    [["Add", "drop files and links here, or use the buttons"],
     ["Review", "check what the shelf holds and fix what it cannot read"],
     ["Use", "see what the next run receives and which runs consumed an item"]
    ].forEach(function (entry, index) {
      var li = el("li", "pf-src-step" + (self.step === index + 1 ? " pf-src-step-active" : ""));
      li.dataset.step = String(index + 1);
      li.title = "Step " + (index + 1) + " — " + entry[1];
      li.appendChild(el("span", "pf-src-step-n", String(index + 1)));
      li.appendChild(el("span", "pf-src-step-label", entry[0]));
      steps.appendChild(li);
    });
    root.appendChild(steps);

    var notice = el("p", "pf-src-notice");
    notice.hidden = true;
    notice.setAttribute("role", "status");
    root.appendChild(notice);

    var body = el("div", "pf-src-body");
    var listPane = el("section", "pf-src-list");

    /* ── intake: the drop target ─────────────────────────────────────────
     * A drop target is a statement, not a decoration: it names what it
     * accepts and what happens next. It is not a <button>, because a panel
     * that swallows a click is a panel the user cannot select text in. */
    var drop = el("div", "pf-src-drop");
    drop.title = "Drop files here to add them — or paste with Ctrl/Cmd+V while this page has focus";
    drop.appendChild(el("p", "pf-src-drop-title", "Drop files, images or links here"));
    drop.appendChild(el("p", "pf-src-drop-hint",
      "PDF, Markdown, text, CSV, images; http(s) links are fetched and snapshotted. Each item is de-duplicated by content hash."));
    drop.appendChild(el("p", "pf-src-drop-aside",
      "Single file limit " + footprint(MAX_ITEM_BYTES) + ". A file with no readable text is stored, marked “stored, no text”, and never sent to a model."));
    listPane.appendChild(drop);
    this.bindIntake(drop);
    this.dropNode = drop;

    var tools = el("div", "pf-src-tools");
    var addFiles = el("button", "pf-src-primary", "Add files");
    addFiles.type = "button";
    addFiles.title = "Add files — opens the file picker; every file is copied into the shelf and de-duplicated by content hash";
    addFiles.addEventListener("click", function () { self.pickFiles(); });
    tools.appendChild(addFiles);

    var addLink = el("button", "pf-src-secondary", "Add links");
    addLink.type = "button";
    addLink.title = "Add links — paste one or many http(s) links; each page is fetched, its text extracted, and its snapshot kept";
    addLink.addEventListener("click", function () { self.openLinkComposer(); });
    tools.appendChild(addLink);

    var more = el("button", "pf-src-ghost", "More");
    more.type = "button";
    more.title = "More — reload the shelf, or show the items you removed; both are reversible";
    more.addEventListener("click", function () { self.toggleMenu(); });
    tools.appendChild(more);
    listPane.appendChild(tools);

    /* The menu is a sibling of the toolbar, never a fourth toolbar button: the
     * toolbar is the create verbs and stays scannable. */
    var menu = el("div", "pf-src-menu");
    menu.hidden = true;

    var reload = el("button", "pf-src-menu-item", "Reload shelf");
    reload.type = "button";
    reload.title = "Reload shelf — re-reads the index from disk; use when a CLI added something";
    reload.addEventListener("click", function () { self.toggleMenu(false); self.load(); });
    menu.appendChild(reload);

    var removed = el("button", "pf-src-menu-item", "Show removed");
    removed.type = "button";
    removed.title = "Show removed — lists tombstoned items so a removal can be seen, not undone silently";
    removed.addEventListener("click", function () {
      self.includeRemoved = !self.includeRemoved;
      self.toggleMenu(false);
      self.load();
    });
    menu.appendChild(removed);

    var distill = el("button", "pf-src-menu-item", "Extract patterns");
    distill.type = "button";
    distill.title = "Extract patterns — quotes the outline, evaluation cues, definitions, numbers and captions from every readable source";
    distill.addEventListener("click", function () { self.toggleMenu(false); self.distill(); });
    menu.appendChild(distill);
    listPane.appendChild(menu);
    this.menuNode = menu;
    this.removedNode = removed;

    /* The composer replaces the modal. It is inline, it accepts many links,
     * and it shows the count before a socket is opened. */
    var composer = el("form", "pf-src-composer");
    composer.hidden = true;
    var composerLabel = el("label", "pf-src-composer-label",
                           "Paste links, one per line");
    composerLabel.setAttribute("for", "pf-src-composer-input");
    var composerInput = el("textarea", "pf-src-composer-input");
    composerInput.id = "pf-src-composer-input";
    composerInput.rows = 5;
    composerInput.placeholder = "https://example.org/paper\nhttps://example.org/blog-post";
    composerInput.title = "Links to fetch — one per line; lines that are not http(s) links are ignored, and duplicates are collapsed before any request";
    /* The visible label is programmatically associated already; the explicit
     * name keeps the control named even if the label is restyled away (R-11). */
    composerInput.setAttribute("aria-label", "Paste links to fetch, one per line");
    composer.appendChild(composerLabel);
    composer.appendChild(composerInput);
    var composerActions = el("div", "pf-src-composer-actions");
    var composerSubmit = el("button", "pf-src-primary", "Fetch and add");
    composerSubmit.type = "submit";
    composerSubmit.title = "Fetch and add — requests each link in turn, extracts its text, and stores a snapshot with the HTTP status";
    composerActions.appendChild(composerSubmit);
    var composerCancel = el("button", "pf-src-ghost", "Cancel");
    composerCancel.type = "button";
    composerCancel.title = "Cancel — closes this box and discards the pasted text";
    composerCancel.addEventListener("click", function () {
      self.closeLinkComposer();
    });
    composerActions.appendChild(composerCancel);
    composer.appendChild(composerActions);
    composer.addEventListener("submit", function (event) {
      if (event && typeof event.preventDefault === "function") { event.preventDefault(); }
      self.submitLinks(composerInput.value || "");
      return false;
    });
    listPane.appendChild(composer);
    this.composerNode = composer;
    this.composerInput = composerInput;

    /* Per-file progress. One row per file, because "12 files" is not progress
     * and "3 of 12 added" is. */
    var queue = el("div", "pf-src-queue");
    queue.hidden = true;
    queue.setAttribute("role", "status");
    listPane.appendChild(queue);
    this.queueNode = queue;

    var search = el("input", "pf-src-search");
    search.type = "search";
    search.placeholder = "filter by name or tag…";
    search.setAttribute("aria-label", "Filter the shelf by name or tag");
    search.title = "Filter the shelf — matches file name, link host or tag; filtering never removes anything";
    search.addEventListener("input", function (event) {
      self.filter = event.target.value || "";
      self.updateSaveButton();
      self.renderList(listNode, countNode, useNode);
    });
    listPane.appendChild(search);
    this.searchInput = search;

    /* One verb, next to the filter it bookmarks. The saved query is the shelf
     * filter itself — a bookmark stores the words you searched with and the run
     * facts you would use next time, never a second copy of the shelf. */
    var saveSearch = el("button", "pf-src-secondary", "Save search");
    saveSearch.type = "button";
    saveSearch.title = "Save search — bookmarks the current filter so you can re-apply it; saving it again updates the bookmark";
    saveSearch.addEventListener("click", function () { self.saveSearch(); });
    listPane.appendChild(saveSearch);
    this.saveSearchNode = saveSearch;

    var searches = el("div", "pf-src-searches");
    searches.setAttribute("role", "group");
    searches.setAttribute("aria-label", "Saved searches");
    listPane.appendChild(searches);
    this.searchesNode = searches;

    var countNode = el("p", "pf-src-count");
    listPane.appendChild(countNode);
    var listNode = el("div", "pf-src-rows");
    listNode.setAttribute("role", "list");
    listPane.appendChild(listNode);
    var useNode = el("p", "pf-src-use-summary");
    listPane.appendChild(useNode);

    /* PART 424 — shelf health. The duplicate report and the trash were service
     * calls with no rendered surface; this section is that surface. It sits
     * under the list because it is about the shelf, not about the selected
     * item, and it never deletes from the preview: restore, purge and empty are
     * explicit verbs with a second press. */
    var identity = el("section", "pf-src-identity");
    identity.setAttribute("aria-label", "Shelf health");
    listPane.appendChild(identity);
    this.identityNode = identity;

    body.appendChild(listPane);

    var inspector = el("aside", "pf-src-inspector");
    inspector.setAttribute("aria-label", "Selected source");
    body.appendChild(inspector);

    root.appendChild(body);
    this.listNode = listNode;
    this.countNode = countNode;
    this.useNode = useNode;
    this.inspectorNode = inspector;
    this.renderSearches();
    this.updateSaveButton();
    this.renderList(listNode, countNode, useNode);
    this.renderInspector(inspector);
    this.renderIdentity();
    return root;
  };

  /* ── shelf health: duplicates and trash (PART 424) ──────────────────────
   * The two service surfaces PART 422 added — `/references/duplicates` and
   * `/references/trash` — rendered where the shelf lives. Two rules:
   *   - a retention policy is a preview and never deletes; the only deletion
   *     verbs are restore/purge/empty, and each asks twice;
   *   - the report is rendered from the server's groups, never recomputed here,
   *     so the panel cannot disagree with the shelf.
   */
  SourcesWorkspace.prototype.identityCall = function (url, body) {
    var self = this;
    return this.postJSON(url, body).then(function (payload) {
      return (payload && payload.payload) || payload || {};
    }).catch(function (error) {
      self.error("Cannot read the shelf health: " + error);
      return null;
    });
  };

  SourcesWorkspace.prototype.renderIdentity = function () {
    var self = this;
    var node = this.identityNode;
    if (!node) { return; }
    node.textContent = "";

    var head = el("div", "pf-src-identity-head");
    head.appendChild(el("h2", "pf-src-identity-title", "Shelf health"));
    head.appendChild(el("p", "pf-src-identity-lede",
      "One file, one link, one document — one source. Trash keeps a removal reversible for 30 days."));
    node.appendChild(head);

    var tools = el("div", "pf-src-identity-tools");
    var duplicates = el("button", "pf-src-secondary",
                        this.identityView === "duplicates" ? "Duplicates · open" : "Check duplicates");
    duplicates.type = "button";
    duplicates.title = "Check duplicates — groups items by bytes, canonical link and extracted text, and previews what a retention policy would drop; it never deletes";
    duplicates.setAttribute("aria-pressed", this.identityView === "duplicates" ? "true" : "false");
    duplicates.addEventListener("click", function () { self.showIdentity("duplicates"); });
    tools.appendChild(duplicates);
    var semantic = el("button", "pf-src-ghost", "Semantic check");
    semantic.type = "button";
    semantic.title = "Semantic check — asks a local embedding model for cross-host content candidates; advisory only";
    semantic.addEventListener("click", function () { self.showIdentity("duplicates", true); });
    tools.appendChild(semantic);

    var trash = el("button", "pf-src-ghost",
                   this.identityView === "trash" ? "Trash · open" : "Trash");
    trash.type = "button";
    trash.title = "Trash — lists removed sources and offers restore, purge or empty; a purge is permanent and asks twice";
    trash.setAttribute("aria-pressed", this.identityView === "trash" ? "true" : "false");
    trash.addEventListener("click", function () { self.showIdentity("trash"); });
    tools.appendChild(trash);
    node.appendChild(tools);

    var body = el("div", "pf-src-identity-body");
    body.setAttribute("role", "status");
    node.appendChild(body);
    this.identityBodyNode = body;
    this.renderIdentityBody();
  };

  SourcesWorkspace.prototype.showIdentity = function (view, semantic) {
    var self = this;
    this.identityView = view;
    if (view === "duplicates") { this.identityReport = null; }
    if (view === "trash") { this.identityTrash = null; }
    this.renderIdentity();
    var request = view === "duplicates"
      ? this.identityCall("/api/v3/references/duplicates",
                          { policy: this.identityPolicy,
                            semantic: Boolean(semantic) })
      : this.identityCall("/api/v3/references/trash", { action: "list" });
    return request.then(function (data) {
      if (!data) {
        if (self.identityView === view && self.identityBodyNode) {
          self.identityBodyNode.textContent = "";
          self.identityBodyNode.appendChild(el(
            "p", "pf-src-identity-empty",
            "The report did not return; the notice above says why. The shelf itself is unchanged."));
        }
        return null;
      }
      if (self.identityView !== view) { return null; }
      if (view === "duplicates") { self.identityReport = data; }
      else { self.identityTrash = data; }
      self.renderIdentityBody();
      return data;
    });
  };

  SourcesWorkspace.prototype.renderIdentityBody = function () {
    var self = this;
    var body = this.identityBodyNode;
    if (!body) { return; }
    body.textContent = "";

    if (!this.identityView) {
      body.appendChild(el("p", "pf-src-identity-empty",
        "Nothing read yet. “Check duplicates” groups the shelf without changing it; “Trash” lists what a removal took off the shelf."));
      return;
    }

    if (this.identityView === "duplicates") {
      var report = this.identityReport;
      if (!report) {
        body.appendChild(el("p", "pf-src-identity-empty", "Reading the duplicate report…"));
        return;
      }
      var counts = report.counts || {};
      var items = counts.items || 0;
      var exact = counts.exact || 0;
      var canonical = counts.canonical || 0;
      var textGroups = counts.text || 0;
      var pairs = counts.relations || 0;
      body.appendChild(el("p", "pf-src-identity-count",
        items + " " + plural(items, "item", "items") + " · " +
        exact + " " + plural(exact, "byte group", "byte groups") + " · " +
        canonical + " " + plural(canonical, "link group", "link groups") + " · " +
        textGroups + " " + plural(textGroups, "text group", "text groups") + " · " +
        pairs + " " + plural(pairs, "version pair", "version pairs") + " · " +
        footprint(report.reclaimable || 0) + " reclaimable"));

      var policyRow = el("div", "pf-src-identity-policy-row");
      var policyLabel = el("label", "pf-src-identity-label", "Retention preview");
      policyLabel.setAttribute("for", "pf-src-identity-policy");
      policyRow.appendChild(policyLabel);
      var select = el("select", "pf-src-identity-policy");
      select.id = "pf-src-identity-policy";
      select.setAttribute("aria-label", "Retention policy preview");
      select.title = "Retention preview — names what a policy would keep and drop; the preview never deletes anything";
      ["notify_only", "keep_newest", "keep_oldest", "keep_largest", "keep_superset", "sanitize_only"]
        .forEach(function (name) {
          var option = el("option", null, name.replace(/_/g, " "));
          option.value = name;
          if (name === self.identityPolicy) { option.selected = true; }
          select.appendChild(option);
        });
      select.addEventListener("change", function (event) {
        self.identityPolicy = (event && event.target && event.target.value) || "notify_only";
        self.showIdentity("duplicates");
      });
      policyRow.appendChild(select);
      policyRow.appendChild(el("p", "pf-src-identity-note",
        "A preview only. keep_newest/oldest/largest name a drop list; notify_only and sanitize_only name a notification list and drop nothing."));
      body.appendChild(policyRow);

      var recommendation = report.recommendation || {};
      var groups = recommendation.groups || [];
      if (!groups.length) {
        body.appendChild(el("p", "pf-src-identity-empty",
          "No duplicate group by bytes, canonical link or extracted text."));
      }
      var cap = Math.min(groups.length, RENDER_CAP);
      for (var index = 0; index < cap; index += 1) {
        var group = groups[index];
        var row = el("div", "pf-src-identity-row");
        row.appendChild(el("p", "pf-src-identity-row-title",
          String(group.group || "group") + " · " + (group.ids || []).join(", ")));
        var drops = group.drop || [];
        var notices = group.notify || [];
        var detail = drops.length
          ? "policy would move " + drops.length + " " +
            plural(drops.length, "item", "items") + " to trash · " +
            footprint(group.reclaimable || 0)
          : "policy would notify about " + notices.length + " " +
            plural(notices.length, "item", "items") + " and drop nothing · " +
            footprint(group.reclaimable || 0);
        row.appendChild(el("p", "pf-src-identity-row-detail", detail));
        body.appendChild(row);
      }
      if (groups.length > cap) {
        var moreGroups = groups.length - cap;
        body.appendChild(el("p", "pf-src-identity-note",
          moreGroups + " more " + plural(moreGroups, "group", "groups") + " not shown."));
      }

      var relations = report.relations || [];
      if (relations.length) {
        var version = el("p", "pf-src-identity-relations",
          relations.length + " " + plural(relations.length, "version pair", "version pairs") +
          ": the newer text is a superset or subset of the older one. The first three: " +
          relations.slice(0, 3).map(function (pair) {
            return pair.older + " → " + pair.newer + " (" + pair.relation + ")";
          }).join("; "));
        version.title = "Version pairs — a newer document that contains, or is contained by, an older one; informational, never a deletion";
        body.appendChild(version);
      }

      /* The scan is read-only. Apply is the explicit act: it moves exactly the
       * policy's drop list to the reversible trash, one remove per id, and
       * never purges. It asks twice, like every destructive verb on this page. */
      var drops = [];
      groups.forEach(function (group) {
        (group.drop || []).forEach(function (row) {
          if (row && row.id) { drops.push(String(row.id)); }
        });
      });
      var similarPairs = report.similar || [];
      if (similarPairs.length) {
        var similar = el("p", "pf-src-identity-similar",
          similarPairs.length + " " + plural(similarPairs.length, "possible duplicate pair", "possible duplicate pairs") +
          " by text overlap — review only; no policy drops them. First: " +
          similarPairs.slice(0, 2).map(function (pair) {
            return pair.older + " → " + pair.newer + " (Jaccard " + pair.jaccard + ")";
          }).join("; "));
        similar.title = "Possible duplicates — different keys with substantial shared text; informational, never an automatic drop";
        body.appendChild(similar);
      }
      var opportunities = report.opportunity_candidates || [];
      if (opportunities.length) {
        var opp = el("p", "pf-src-identity-similar",
          opportunities.length + " " + plural(opportunities.length, "same-host opportunity candidate", "same-host opportunity candidates") +
          " — review only; no policy drops them. First: " +
          opportunities.slice(0, 2).map(function (row) {
            return row.site + " (" + row.documents + " pages)";
          }).join("; "));
        opp.title = "Same-host opportunity candidates — pages on one host that are different documents; informational, never an automatic drop";
        body.appendChild(opp);
      }
      var crossHost = report.cross_host_candidates || [];
      if (crossHost.length) {
        var cross = el("p", "pf-src-identity-similar",
          crossHost.length + " " + plural(crossHost.length, "cross-host title candidate", "cross-host title candidates") +
          " — review only; no policy drops them. First: " +
          crossHost.slice(0, 2).map(function (row) {
            return row.older + " → " + row.newer + " (score " + row.score + ")";
          }).join("; "));
        cross.title = "Cross-host title candidates — different hosts with overlapping title words; informational, never an automatic drop";
        body.appendChild(cross);
      }
      var crossContent = report.cross_host_content_candidates || [];
      if (crossContent.length) {
        var content = el("p", "pf-src-identity-similar",
          crossContent.length + " " + plural(crossContent.length, "cross-host content candidate", "cross-host content candidates") +
          " — review only; no policy drops them. First: " +
          crossContent.slice(0, 2).map(function (row) {
            return row.older + " → " + row.newer + " (" + row.relation + ", Jaccard " + row.jaccard + ")";
          }).join("; "));
        content.title = "Cross-host content candidates — different hosts whose extracted text overlaps; lexical evidence, informational, never an automatic drop";
        body.appendChild(content);
      }
      var semanticPairs = report.cross_host_semantic_candidates || [];
      if (semanticPairs.length) {
        var sem = el("p", "pf-src-identity-similar",
          semanticPairs.length + " " + plural(semanticPairs.length, "cross-host semantic candidate", "cross-host semantic candidates") +
          " — review only; no policy drops them. First: " +
          semanticPairs.slice(0, 2).map(function (row) {
            return row.older + " → " + row.newer + " (cosine " + row.cosine + ")";
          }).join("; "));
        sem.title = "Cross-host semantic candidates — local embedding similarity; advisory, never an automatic drop";
        body.appendChild(sem);
      }
      var track = el("button", "pf-src-secondary", "Track recommendations");
      track.type = "button";
      track.title = "Reprice the shelf — record drops and review items.";
      track.addEventListener("click", function () { self.trackSanitation(); });
      body.appendChild(track);
      if (this.identityNotifications) { this.renderNotifications(body); }

      if (drops.length) {
        var apply = el("button", "pf-src-danger", "Apply policy");
        apply.type = "button";
        apply.title = "Apply policy — moves the listed drops to the reversible trash; press twice to confirm, and nothing is purged";
        apply.addEventListener("click", function () {
          self.confirmIdentity("apply:" + self.identityPolicy, apply,
            "Press again to move " + drops.length + " to trash",
            function () { self.sanitationApply(drops); });
        });
        body.appendChild(apply);
        body.appendChild(el("p", "pf-src-identity-note",
          "Apply moves only the drop list to the trash; the items stay restorable for 30 days and nothing is purged."));
      }
      return;
    }

    /* Trash */
    var payload = this.identityTrash;
    if (!payload) {
      body.appendChild(el("p", "pf-src-identity-empty", "Reading the trash…"));
      return;
    }
    var items = payload.items || [];
    var retention = payload.retention_days || 30;
    var top = el("div", "pf-src-identity-policy-row");
    top.appendChild(el("p", "pf-src-identity-count",
      items.length + " " + plural(items.length, "item", "items") +
      " in the trash · purged automatically after " + retention + " " +
      plural(retention, "day", "days")));
    var empty = el("button", "pf-src-danger", "Empty trash");
    empty.type = "button";
    empty.title = "Empty trash — permanently purges every trashed item and its blobs; press twice to confirm";
    empty.addEventListener("click", function () {
      self.confirmIdentity("empty", empty, "Press again to purge all", function () {
        self.identityAction({ action: "empty" });
      });
    });
    top.appendChild(empty);
    body.appendChild(top);

    if (!items.length) {
      body.appendChild(el("p", "pf-src-identity-empty", "The trash is empty."));
      return;
    }
    var shown = Math.min(items.length, RENDER_CAP);
    for (var rowIndex = 0; rowIndex < shown; rowIndex += 1) {
      (function (item) {
        var line = el("div", "pf-src-identity-row");
        line.appendChild(el("p", "pf-src-identity-row-title",
          (item.title || item.id) + " · " + item.id));
        var removed = item.removed_at
          ? new Date(item.removed_at * 1000).toISOString().slice(0, 16).replace("T", " ")
          : "—";
        line.appendChild(el("p", "pf-src-identity-row-detail",
          "removed " + removed + " · " + footprint(item.bytes || 0)));
        var actions = el("div", "pf-src-actions");
        var restore = el("button", "pf-src-secondary", "Restore");
        restore.type = "button";
        restore.title = "Restore — puts the item back on the shelf; the bytes and extracted text were kept";
        restore.addEventListener("click", function () {
          self.identityAction({ action: "restore", id: item.id });
        });
        actions.appendChild(restore);
        var purge = el("button", "pf-src-danger", "Purge");
        purge.type = "button";
        purge.title = "Purge — permanently deletes this trashed item and its blob; press twice to confirm, and it cannot be undone";
        purge.addEventListener("click", function () {
          self.confirmIdentity("purge:" + item.id, purge, "Press again to purge", function () {
            self.identityAction({ action: "purge", id: item.id });
          });
        });
        actions.appendChild(purge);
        line.appendChild(actions);
        body.appendChild(line);
      })(items[rowIndex]);
    }
    if (items.length > shown) {
      var moreItems = items.length - shown;
      body.appendChild(el("p", "pf-src-identity-note",
        moreItems + " more " + plural(moreItems, "item", "items") + " not shown."));
    }
  };

  SourcesWorkspace.prototype.sanitationApply = function (ids) {
    var self = this;
    var moved = 0;
    var failed = 0;
    var chain = Promise.resolve();
    ids.forEach(function (id) {
      chain = chain.then(function () {
        return self.postJSON("/api/v3/references/remove", { id: id })
          .then(function () { moved += 1; })
          .catch(function () { failed += 1; });
      });
    });
    return chain.then(function () {
      self.identityReport = null;
      self.notice("Moved " + moved + " " + plural(moved, "item", "items") +
        " to the trash" + (failed ? "; " + failed + " could not be moved" : "") +
        ". Restore or purge them in the Trash view.");
      return self.load();
    });
  };

  SourcesWorkspace.prototype.trackSanitation = function () {
    var self = this;
    return this.postJSON("/api/v3/references/notifications",
                         { action: "track", policy: this.identityPolicy })
      .then(function (payload) {
        var data = (payload && payload.payload) || payload || {};
        var groups = data.notifications || 0;
        self.notice("Tracked " + groups + " " +
          plural(groups, "recommendation group", "recommendation groups") +
          "; nothing was deleted.");
        return self.refreshNotifications();
      })
      .catch(function (error) { self.error("Cannot track recommendations: " + error); });
  };

  SourcesWorkspace.prototype.refreshNotifications = function () {
    var self = this;
    return this.postJSON("/api/v3/references/notifications",
                         { action: "list" })
      .then(function (payload) {
        var data = (payload && payload.payload) || payload || {};
        self.identityNotifications = data;
        if (self.identityView === "duplicates") { self.renderIdentityBody(); }
        return data;
      })
      .catch(function (error) {
        self.error("Cannot read the recommendation ledger: " + error);
        return null;
      });
  };

  SourcesWorkspace.prototype.renderNotifications = function (body) {
    var self = this;
    var data = this.identityNotifications || {};
    var items = data.items || [];
    body.appendChild(el("p", "pf-src-identity-count",
      (data.unread || 0) + " unread " +
      plural(data.unread || 0, "recommendation", "recommendations") +
      " · " + (data.active || 0) + " active"));
    var shown = Math.min(items.length, 5);
    for (var index = 0; index < shown; index += 1) {
      (function (row) {
        var line = el("div", "pf-src-identity-row");
        line.appendChild(el("p", "pf-src-identity-row-title",
          (row.read ? "read · " : "") + (row.title || row.kind || "recommendation")));
        line.appendChild(el("p", "pf-src-identity-row-detail",
          row.detail || ""));
        if (!row.read) {
          var mark = el("button", "pf-src-ghost", "Mark read");
          mark.type = "button";
          mark.title = "Mark read — clears the unread flag on this recommendation; it deletes and moves nothing";
          mark.addEventListener("click", function () { self.markNotification(row.id); });
          line.appendChild(mark);
        }
        body.appendChild(line);
      })(items[index]);
    }
    if (items.length > shown) {
      var more = items.length - shown;
      body.appendChild(el("p", "pf-src-identity-note",
        more + " more " + plural(more, "recommendation", "recommendations") +
        " not shown."));
    }
  };

  SourcesWorkspace.prototype.markNotification = function (ident) {
    var self = this;
    return this.postJSON("/api/v3/references/notifications",
                         { action: "read", id: ident, read: true })
      .then(function () { return self.refreshNotifications(); })
      .catch(function (error) { self.error("Cannot mark the recommendation read: " + error); });
  };

  SourcesWorkspace.prototype.confirmIdentity = function (key, button, armedLabel, run) {
    var self = this;
    if (this.identityConfirm !== key) {
      this.identityConfirm = key;
      button.dataset.originalLabel = button.textContent;
      button.textContent = armedLabel;
      if (this.identityTimer) { global.clearTimeout(this.identityTimer); }
      this.identityTimer = global.setTimeout(function () {
        if (self.identityConfirm !== key) { return; }
        self.identityConfirm = null;
        button.textContent = button.dataset.originalLabel || button.textContent;
      }, CONFIRM_MS);
      return;
    }
    this.identityConfirm = null;
    if (this.identityTimer) { global.clearTimeout(this.identityTimer); }
    button.textContent = button.dataset.originalLabel || button.textContent;
    run();
  };

  SourcesWorkspace.prototype.identityAction = function (body) {
    var self = this;
    return this.identityCall("/api/v3/references/trash", body).then(function (data) {
      if (!data) { return null; }
      self.identityReport = null;
      self.notice(body.action === "restore" ? "Restored. The shelf was reloaded."
                 : body.action === "purge" ? "Purged. The blob is gone."
                 : "Trash emptied.");
      return self.load();
    });
  };

  SourcesWorkspace.prototype.visible = function () {
    var needle = this.filter.trim().toLowerCase();
    var showRemoved = this.includeRemoved;
    var rows = this.items.filter(function (item) {
      return showRemoved || item.status !== "removed";
    });
    if (!needle) { return rows; }
    return rows.filter(function (item) {
      return (item.title || "").toLowerCase().indexOf(needle) !== -1 ||
             (item.url || "").toLowerCase().indexOf(needle) !== -1 ||
             (item.tags || []).some(function (tag) {
               return String(tag).toLowerCase().indexOf(needle) !== -1;
             });
    });
  };

  /* ── saved searches (GAP-MEM-03) ─────────────────────────────────────────
   * The strip above the list. A saved query applies to the shelf filter and is
   * marked used on the server (`/references/search/run`); removing one asks
   * nothing twice because it is one reversible click, and the shelf itself is
   * untouched either way. */
  SourcesWorkspace.prototype.updateSaveButton = function () {
    if (!this.saveSearchNode) { return; }
    this.saveSearchNode.disabled = !this.filter.trim();
    this.saveSearchNode.setAttribute("aria-disabled",
      this.filter.trim() ? "false" : "true");
  };

  SourcesWorkspace.prototype.renderSearches = function () {
    var self = this;
    var host = this.searchesNode;
    if (!host) { return; }
    host.textContent = "";
    if (!this.searches.length) {
      host.hidden = true;
      return;
    }
    host.hidden = false;
    host.appendChild(el("span", "pf-src-searches-label", "Saved searches:"));
    this.searches.forEach(function (row) {
      var chip = el("span", "pf-src-search-chip");
      var apply = el("button", "pf-src-search-run",
                     row.label || row.query || row.id);
      apply.type = "button";
      apply.title = "Re-apply this saved search — fills the filter with its query" +
        (row.runs ? "; run " + row.runs + " " + plural(row.runs, "time", "times") : "");
      apply.addEventListener("click", function () { self.applySavedSearch(row); });
      chip.appendChild(apply);
      var remove = el("button", "pf-src-search-remove", "\u00d7");
      remove.type = "button";
      remove.title = "Remove this saved search — the shelf is not changed";
      remove.setAttribute("aria-label",
        "Remove saved search " + (row.label || row.query || row.id));
      remove.addEventListener("click", function () { self.removeSavedSearch(row); });
      chip.appendChild(remove);
      host.appendChild(chip);
    });
  };

  SourcesWorkspace.prototype.saveSearch = function () {
    var self = this;
    var query = this.filter.trim();
    if (!query) {
      this.error("Type a filter first; a saved search needs a query.");
      return Promise.resolve(null);
    }
    return this.postJSON("/api/v3/references/search/save", { query: query, label: query })
      .then(function (payload) {
        var saved = (payload && payload.payload) || payload || {};
        var existing = self.searches.filter(function (row) { return row.id === saved.id; })[0];
        if (existing) { Object.assign(existing, saved); }
        else if (saved.id) { self.searches.unshift(saved); }
        self.renderSearches();
        self.notice("Saved search: " + (saved.query || query));
        return saved;
      })
      .catch(function (error) {
        self.error("Search not saved: " + error);
        return null;
      });
  };

  SourcesWorkspace.prototype.applySavedSearch = function (row) {
    var self = this;
    if (!row || !row.query) { return Promise.resolve(null); }
    this.filter = row.query;
    if (this.searchInput) { this.searchInput.value = row.query; }
    this.updateSaveButton();
    this.renderList(this.listNode, this.countNode, this.useNode);
    this.notice("Saved search applied: " + row.query +
                (row.filters && row.filters.depth
                  ? " (depth " + row.filters.depth + ")" : ""));
    return this.postJSON("/api/v3/references/search/run", { id: row.id })
      .then(function (payload) {
        var used = (payload && payload.payload) || payload || {};
        Object.assign(row, used);
        self.renderSearches();
        return used;
      })
      .catch(function (error) {
        self.error("Saved search could not be marked used: " + error);
        return null;
      });
  };

  SourcesWorkspace.prototype.removeSavedSearch = function (row) {
    var self = this;
    if (!row || !row.id) { return Promise.resolve(null); }
    return this.postJSON("/api/v3/references/search/remove", { id: row.id })
      .then(function () {
        self.searches = self.searches.filter(function (entry) { return entry.id !== row.id; });
        self.renderSearches();
        self.notice("Saved search removed");
        return true;
      })
      .catch(function (error) {
        self.error("Saved search not removed: " + error);
        return null;
      });
  };

  SourcesWorkspace.prototype.renderList = function (listNode, countNode, useNode) {
    var self = this;
    var rows = this.visible();
    listNode.textContent = "";
    if (countNode) {
      // The render is capped; the count must describe what is on screen, not
      // the size of the filtered set. "2314 of 2314 shown" beside 200 rows is
      // a claim the page cannot keep.
      countNode.textContent = Math.min(rows.length, RENDER_CAP) + " of " +
        this.items.length + " shown";
    }
    if (useNode) {
      var ready = 0;
      var unreadable = 0;
      this.items.forEach(function (item) {
        if (item.status === "ready") { ready += 1; }
        else if (item.status === "attachment_only" || item.status === "unusable" ||
                 item.status === "unreadable") {
          unreadable += 1;
        }
      });
      useNode.textContent = ready + " " +
        plural(ready, "readable source will", "readable sources will") +
        " be given to the next run" +
        (unreadable ? " · " + unreadable + " stored but unreadable (not sent)" : "");
    }

    if (!rows.length) {
      var empty = el("div", "pf-src-empty");
      empty.appendChild(el("p", "pf-src-empty-title", "The shelf is empty"));
      empty.appendChild(el("p", "pf-src-empty-copy",
        "Add the papers, figures or links this work should follow. A run can start without them; they are context, not a gate."));
      listNode.appendChild(empty);
      return;
    }

    rows.slice(0, RENDER_CAP).forEach(function (item) {
      var holder = el("div", "pf-src-row-holder");
      holder.setAttribute("role", "listitem");
      var row = el("button", "pf-src-row" +
        (self.selected === item.id ? " pf-src-row-active" : ""));
      row.type = "button";
      row.dataset.id = item.id;
      row.title = (item.title || item.id) + " — " +
                  (item.kind === "link" ? (item.url || "link") : footprint(item.bytes)) +
                  "; select to review, retag or remove";
      row.appendChild(el("span", "pf-src-row-name", item.title || item.id));
      var meta = el("span", "pf-src-row-meta");
      meta.textContent = item.kind + " · " +
        (item.kind === "link" ? (item.verdict || "not fetched") : footprint(item.bytes)) +
        (item.origin === "discovered" ? " · found by " + (item.notes || "research") : "") +
        (item.tags && item.tags.length ? " · " + item.tags.join(", ") : "");
      row.appendChild(meta);
      row.appendChild(badge(item));
      row.addEventListener("click", function () {
        self.selected = item.id;
        self.step = 2;
        self.renderList(listNode, countNode, useNode);
        self.renderInspector(self.inspectorNode);
      });
      holder.appendChild(row);
      listNode.appendChild(holder);
    });

    if (rows.length > RENDER_CAP) {
      listNode.appendChild(el("p", "pf-src-more-rows",
        (rows.length - RENDER_CAP) + " more " +
        plural(rows.length - RENDER_CAP, "row hidden", "rows hidden") +
        ". Filter to narrow the list."));
    }
  };

  SourcesWorkspace.prototype.renderInspector = function (inspector) {
    var self = this;
    inspector.textContent = "";
    var item = null;
    for (var i = 0; i < this.items.length; i += 1) {
      if (this.items[i].id === this.selected) { item = this.items[i]; break; }
    }
    if (!item) {
      var hint = el("div", "pf-src-insp-empty");
      hint.appendChild(el("p", "pf-src-insp-title", "Select a source"));
      hint.appendChild(el("p", "pf-src-insp-copy",
        "Extraction, refusal reason and usage. Actions need a selection."));
      inspector.appendChild(hint);
      return;
    }

    inspector.appendChild(el("p", "pf-src-insp-title", item.title || item.id));
    var facts = el("dl", "pf-src-facts");
    var pairs = [
      ["Kind", item.kind],
      ["Status", VERDICT_LABEL[item.status] || item.status],
      ["Extractor", item.extractor === "none" ? "none — stored without text" : item.extractor],
      ["Size", item.kind === "link" ? (item.bytes || 0) + " B body" : footprint(item.bytes)],
      ["Added", item.added_at ? new Date(item.added_at * 1000).toISOString().slice(0, 16).replace("T", " ") : "—"],
      ["Used by", item.last_used_run || "no run yet"]
    ];
    pairs.forEach(function (pair) {
      facts.appendChild(el("dt", null, pair[0]));
      facts.appendChild(el("dd", null, pair[1]));
    });
    inspector.appendChild(facts);

    if (item.reason) {
      var reason = el("p", "pf-src-reason", item.reason);
      reason.title = "Why the fetch produced this verdict — a 200 with no text is not content";
      inspector.appendChild(reason);
    }

    var actions = el("div", "pf-src-actions");
    if (item.kind === "link" && item.status !== "ready") {
      var retry = el("button", "pf-src-secondary", "Retry fetch");
      retry.type = "button";
      retry.title = "Retry fetch — re-requests the URL and replaces the snapshot; use after a site was temporarily blocking";
      retry.addEventListener("click", function () { self.retry(item.id); });
      actions.appendChild(retry);
    }
    var open = el("button", "pf-src-secondary", "Open extracted text");
    open.type = "button";
    open.title = "Open extracted text — shows exactly the characters a run would be given, or says that none were extracted";
    open.addEventListener("click", function () { self.openText(item.id); });
    actions.appendChild(open);

    var remove = el("button", "pf-src-danger", "Remove");
    remove.type = "button";
    remove.title = "Remove — tombstones the item and keeps its evidence on disk; press twice to confirm";
    remove.addEventListener("click", function () { self.confirmRemove(item.id, remove); });
    actions.appendChild(remove);
    inspector.appendChild(actions);

    if (item.last_used_run) {
      inspector.appendChild(el("p", "pf-src-use",
        "Included in the context of run " + item.last_used_run + "."));
    }
    this.step = 3;
  };

  /* Upsert a returned record into the in-memory list without a full
   * re-render: a reload after every file would rebuild the DOM and throw away
   * the queue rows the user is watching. */
  SourcesWorkspace.prototype.applyRecord = function (record) {
    if (!record || !record.id) { return; }
    var replaced = false;
    for (var i = 0; i < this.items.length; i += 1) {
      if (this.items[i].id === record.id) {
        this.items[i] = record;
        replaced = true;
        break;
      }
    }
    if (!replaced) { this.items.push(record); }
    this.items.sort(function (a, b) { return (b.added_at || 0) - (a.added_at || 0); });
    this.renderList(this.listNode, this.countNode, this.useNode);
  };

  /* ── intake ───────────────────────────────────────────────────────────── */

  SourcesWorkspace.prototype.bindIntake = function (dropNode) {
    var self = this;
    function over(event) {
      if (event && typeof event.preventDefault === "function") { event.preventDefault(); }
      dropNode.classList.add("pf-src-drop-active");
    }
    function leave() { dropNode.classList.remove("pf-src-drop-active"); }
    function dropped(event) {
      if (event && typeof event.preventDefault === "function") { event.preventDefault(); }
      leave();
      var transfer = (event && event.dataTransfer) || null;
      if (!transfer) { return; }
      if (transfer.files && transfer.files.length) {
        self.enqueue(transfer.files);
        return;
      }
      var text = transfer.getData ? (transfer.getData("text/uri-list") ||
                                     transfer.getData("text/plain")) : "";
      var urls = urlsFromText(text);
      if (urls.length) { self.addLinks(urls); }
      else { self.error("Nothing usable was dropped: drop files, or text containing http(s) links."); }
    }
    dropNode.addEventListener("dragover", over);
    dropNode.addEventListener("dragenter", over);
    dropNode.addEventListener("dragleave", leave);
    dropNode.addEventListener("drop", dropped);

    /* Paste with the page focused: a screenshot becomes a shelf image, a URL
     * list becomes links, a file becomes a file. This is the gesture people
     * already use, and it needs no target inside the panel. */
    var doc = global.document;
    if (doc && typeof doc.addEventListener === "function") {
      doc.addEventListener("paste", function (event) {
        var data = (event && event.clipboardData) || null;
        if (!data || self.pending) { return; }
        if (data.files && data.files.length) {
          self.enqueue(data.files);
          return;
        }
        var urls = urlsFromText(data.getData ? data.getData("text/plain") : "");
        if (!urls.length) { return; }
        self.openLinkComposer(urls.join("\n"));
      });
    }
  };

  SourcesWorkspace.prototype.pickFiles = function () {
    var self = this;
    var input = global.document.createElement("input");
    input.type = "file";
    input.multiple = true;
    input.accept = ".pdf,.md,.txt,.json,.csv,.png,.jpg,.jpeg,.webp,.svg";
    input.title = "Choose files — the picker accepts PDF, Markdown, text, CSV and images; you can select several at once";
    input.addEventListener("change", function () {
      self.enqueue(input.files);
    });
    input.click();
  };

  SourcesWorkspace.prototype.toggleMenu = function (force) {
    if (!this.menuNode) { return; }
    var next = typeof force === "boolean" ? force : this.menuNode.hidden;
    this.menuNode.hidden = !next;
    if (this.removedNode) {
      this.removedNode.textContent = this.includeRemoved ? "Hide removed" : "Show removed";
    }
  };

  SourcesWorkspace.prototype.openLinkComposer = function (prefill) {
    if (!this.composerNode) { return; }
    this.composerNode.hidden = false;
    if (typeof prefill === "string" && this.composerInput) {
      this.composerInput.value = prefill;
    }
    if (this.composerInput && typeof this.composerInput.focus === "function") {
      this.composerInput.focus();
    }
    this.step = 1;
  };

  SourcesWorkspace.prototype.closeLinkComposer = function () {
    if (!this.composerNode) { return; }
    this.composerNode.hidden = true;
    if (this.composerInput) { this.composerInput.value = ""; }
  };

  SourcesWorkspace.prototype.submitLinks = function (text) {
    var urls = urlsFromText(text);
    if (!urls.length) {
      this.error("No http(s) links found in that text. Each link must start with http:// or https://.");
      return Promise.resolve([]);
    }
    if (urls.length > MAX_LINKS_PER_REQUEST) {
      this.error("That is " + urls.length + " links; this box accepts at most " +
                 MAX_LINKS_PER_REQUEST + " at a time. The first " +
                 MAX_LINKS_PER_REQUEST + " will be fetched.");
      urls = urls.slice(0, MAX_LINKS_PER_REQUEST);
    }
    this.closeLinkComposer();
    return this.addLinks(urls);
  };

  SourcesWorkspace.prototype.addLinks = function (urls) {
    var self = this;
    var total = urls.length;
    var row = this.queueRow(total + " " + plural(urls.length, "link", "links"));
    this.queueState(row, "fetching one by one…", "");
    this.notice("Fetching " + total + " " + plural(urls.length, "link", "links") +
                ". A page that returns no text is stored as unusable, not as content.");
    if (this.dockClearTimer) { global.clearTimeout(this.dockClearTimer); this.dockClearTimer = null; }
    dockReport({
      title: "Curated sources",
      detail: "Fetching " + total + " " + plural(urls.length, "link", "links") + "…",
      value: "0/" + total, percent: 0, state: "live", stages: null,
      valueText: "Fetching links"
    });
    return this.postJSON("/api/v3/references/links", { urls: urls })
      .then(function (payload) {
        var data = (payload && payload.payload) || payload || {};
        var added = data.added || [];
        var refused = data.refused || [];
        self.queueState(row, added.length + " added, " + refused.length + " refused",
                        refused.length ? "bad" : "ok");
        if (refused.length) {
          self.error(refused.length + " " +
                     plural(refused.length, "link could", "links could") +
                     " not be fetched: " +
                     refused.slice(0, 3).map(function (entry) {
                       return entry.url + " (" + entry.reason + ")";
                     }).join("; "));
        }
        var detail = added.length + " " + plural(added.length, "link added", "links added") +
          (refused.length ? " · " + refused.length + " refused" : "");
        dockReport({
          title: "Curated sources", detail: detail,
          value: (added.length + refused.length) + "/" + total,
          percent: 100, state: refused.length ? "warn" : "ok", stages: null,
          valueText: detail
        });
        self.scheduleDockClear();
        added.forEach(function (record) { self.applyRecord(record); });
        return added;
      })
      .catch(function (error) {
        self.queueState(row, "batch failed", "bad");
        self.error("Links not added: " + error);
        dockReport({
          title: "Curated sources", detail: "Link fetch failed",
          value: "0/" + total, percent: 0, state: "bad", stages: null,
          valueText: "Link fetch failed"
        });
        self.scheduleDockClear();
        return [];
      });
  };

  SourcesWorkspace.prototype.beginDockBatch = function (count) {
    if (!count) { return; }
    if (!this.dockTotal || this.dockDone >= this.dockTotal) {
      this.dockTotal = 0;
      this.dockDone = 0;
      this.dockFailed = 0;
    }
    this.dockTotal += count;
    if (this.dockClearTimer) {
      global.clearTimeout(this.dockClearTimer);
      this.dockClearTimer = null;
    }
    this.paintDockProgress();
  };

  SourcesWorkspace.prototype.paintDockProgress = function () {
    var total = this.dockTotal;
    if (!total) { return; }
    var done = this.dockDone;
    var failed = this.dockFailed;
    var live = done < total;
    var detail = live
      ? "Uploading " + done + " of " + total
      : (done + " " + plural(done, "file processed", "files processed") +
         (failed ? " · " + failed + " failed" : ""));
    dockReport({
      title: "Curated sources", detail: detail, value: done + "/" + total,
      percent: Math.round((done / total) * 100),
      state: live ? "live" : (failed ? "warn" : "ok"),
      stages: null, valueText: detail
    });
    if (!live) { this.scheduleDockClear(); }
  };

  SourcesWorkspace.prototype.scheduleDockClear = function () {
    var self = this;
    if (this.dockClearTimer) { global.clearTimeout(this.dockClearTimer); }
    this.dockClearTimer = global.setTimeout(function () {
      self.dockClearTimer = null;
      if (self.dockTotal && self.dockDone < self.dockTotal) { return; }
      self.dockTotal = 0;
      self.dockDone = 0;
      self.dockFailed = 0;
      dockClear();
    }, 8000);
  };

  /* Sequential, one request per file. `this.chain` is the queue: a second drop
   * while the first is uploading appends rather than races, so the shelf index
   * is never written by two requests that read the same version. */
  SourcesWorkspace.prototype.enqueue = function (files) {
    var self = this;
    var picked = Array.prototype.slice.call(files || []);
    if (!picked.length) { return this.chain; }
    this.queueNode.hidden = false;
    var accepted = picked.filter(function (file) {
      return !(file && typeof file.size === "number" && file.size > MAX_ITEM_BYTES);
    }).length;
    if (accepted) { this.beginDockBatch(accepted); }
    picked.forEach(function (file) {
      if (file && typeof file.size === "number" && file.size > MAX_ITEM_BYTES) {
        var tooBig = self.queueRow(file.name);
        self.queueState(tooBig, "refused: " + file.size + " B exceeds the " +
                        MAX_ITEM_BYTES + " B limit", "bad");
        self.error(file.name + " is " + file.size + " bytes; the shelf accepts at most " +
                   MAX_ITEM_BYTES + " bytes per item.");
        return;
      }
      var row = self.queueRow(file.name);
      self.queueState(row, "queued", "");
      self.chain = self.chain.then(function () {
        return self.uploadOne(file, row);
      });
    });
    return this.chain;
  };

  SourcesWorkspace.prototype.queueRow = function (name) {
    var row = el("div", "pf-src-queue-row");
    row.appendChild(el("span", "pf-src-queue-name", name));
    row.appendChild(el("span", "pf-src-queue-state", ""));
    if (this.queueNode) { this.queueNode.appendChild(row); }
    return row;
  };

  SourcesWorkspace.prototype.queueState = function (row, text, tone) {
    if (!row) { return; }
    var state = row.children && row.children[1];
    if (state) { state.textContent = text; }
    row.className = "pf-src-queue-row" + (tone ? " pf-src-queue-" + tone : "");
  };

  SourcesWorkspace.prototype.readFile = function (file) {
    return new Promise(function (resolve, reject) {
      var reader = new global.FileReader();
      reader.onerror = function () { reject(new Error("cannot read " + file.name)); };
      reader.onload = function () {
        var result = String(reader.result || "");
        var comma = result.indexOf(",");
        if (comma === -1) { reject(new Error("unexpected encoding for " + file.name)); return; }
        resolve({ name: file.name, content_b64: result.slice(comma + 1) });
      };
      reader.readAsDataURL(file);
    });
  };

  SourcesWorkspace.prototype.uploadOne = function (file, row) {
    var self = this;
    this.pending += 1;
    this.queueState(row, "reading…", "");
    return this.readFile(file)
      .then(function (entry) {
        self.queueState(row, "uploading…", "");
        return self.postJSON("/api/v3/references/upload", { files: [entry] });
      })
      .then(function (payload) {
        var data = (payload && payload.payload) || payload || {};
        var added = data.added || [];
        var refused = data.refused || [];
        if (added.length) {
          self.queueState(row, "added as " + added[0].id + " · " + added[0].status, "ok");
          return added[0];
        }
        var reason = refused.length ? refused[0].reason : "no record returned";
        self.queueState(row, "refused: " + reason, "bad");
        self.error((file && file.name ? file.name + ": " : "") + reason);
        return null;
      })
      .catch(function (error) {
        self.queueState(row, "failed: " + error, "bad");
        self.error((file && file.name ? file.name + ": " : "") + error);
        return null;
      })
      .then(function (record) {
        self.pending -= 1;
        if (self.dockTotal) {
          self.dockDone += 1;
          if (!record) { self.dockFailed += 1; }
          self.paintDockProgress();
        }
        if (record) { self.applyRecord(record); }
        return record;
      });
  };

  SourcesWorkspace.prototype.retry = function (id) {
    var self = this;
    return this.postJSON("/api/v3/references/retry", { id: id }).then(function (record) {
      if (record && record.status !== "ready") {
        self.error("Still not usable: " + (record.reason || record.verdict));
      }
      return self.load();
    });
  };

  SourcesWorkspace.prototype.openText = function (id) {
    var self = this;
    return this.postJSON("/api/v3/references/text", { id: id }).then(function (payload) {
      var box = self.inspectorNode.querySelector(".pf-src-preview");
      if (!box) {
        box = el("pre", "pf-src-preview");
        box.title = "The exact text a run would receive for this source — compare it with the page before trusting it";
        box.setAttribute("tabindex", "0");
        self.inspectorNode.appendChild(box);
      }
      var data = (payload && payload.payload) || payload || {};
      box.textContent = data.text ||
        "No text was extracted for this item. It is stored as an attachment only.";
    });
  };

  /* Two presses, six seconds, no modal (PART 323 §323.3). */
  SourcesWorkspace.prototype.confirmRemove = function (id, button) {
    var self = this;
    if (this.confirmId !== id) {
      this.confirmId = id;
      button.textContent = "Confirm remove";
      button.className = "pf-src-danger pf-src-danger-armed";
      if (this.confirmTimer) { global.clearTimeout(this.confirmTimer); }
      this.confirmTimer = global.setTimeout(function () {
        self.confirmId = null;
        button.textContent = "Remove";
        button.className = "pf-src-danger";
      }, CONFIRM_MS);
      return;
    }
    this.confirmId = null;
    if (this.confirmTimer) { global.clearTimeout(this.confirmTimer); }
    return this.postJSON("/api/v3/references/remove", { id: id }).then(function () {
      self.selected = null;
      return self.load();
    });
  };

  SourcesWorkspace.prototype.remove = function (id) {
    /* Kept for callers that already confirmed (CLI-parity tests): the GUI path
     * goes through confirmRemove, which is the only two-press route. */
    var self = this;
    return this.postJSON("/api/v3/references/remove", { id: id }).then(function () {
      self.selected = null;
      return self.load();
    });
  };

  SourcesWorkspace.prototype.distill = function () {
    var self = this;
    this.notice("Extracting patterns from every readable source…");
    return this.postJSON("/api/v3/references/distill", {}).then(function (payload) {
      var data = (payload && payload.payload) || payload || {};
      var count = (data.patterns || []).length;
      /* Report the verdicts, not a bucket called "skipped": a source with no
       * extractor and a source with nothing recognisable are different facts,
       * and the user's next action differs (add OCR material vs. nothing). */
      var why = { no_text: 0, too_short: 0, no_patterns: 0, other: 0 };
      Object.keys(data.per_source || {}).forEach(function (id) {
        var verdict = data.per_source[id].verdict;
        if (verdict === "ok") { return; }
        if (Object.prototype.hasOwnProperty.call(why, verdict)) { why[verdict] += 1; }
        else { why.other += 1; }
      });
      var parts = [];
      if (why.too_short) { parts.push(why.too_short + " too short to distil"); }
      if (why.no_text) { parts.push(why.no_text + " with no extracted text"); }
      if (why.no_patterns) { parts.push(why.no_patterns + " with nothing recognisable"); }
      if (why.other) { parts.push(why.other + " not readable yet"); }
      self.notice(count + " " + plural(count, "pattern", "patterns") +
                  " quoted from " + (data.shelf_items || 0) + " " +
                  plural(data.shelf_items || 0, "item", "items") +
                  (parts.length ? " (" + parts.join(", ") + ")" : "") +
                  ". They are quoted context for the next run, not findings.");
      return data;
    }).catch(function (error) {
      self.error("Pattern extraction failed: " + error);
      return null;
    });
  };

  /* The shell mounts drill-downs through a registry so it never imports a
   * feature by name (§323.7). The factory keeps the instance on the module, so
   * returning to the route refreshes instead of rebuilding. */
  function registerDrilldown(transport) {
    var host = null;
    var instance = null;
    var factory = function (node, deps) {
      host = node;
      var ports = deps || transport || {};
      instance = new SourcesWorkspace({
        root: node, getJSON: ports.getJSON, postJSON: ports.postJSON
      });
      instance.render();
      instance.load();
      return true;
    };
    factory.refresh = function () {
      if (instance) { instance.load(); }
      return Boolean(instance);
    };
    factory.instance = function () { return instance; };
    global.AdvergeDrilldowns = global.AdvergeDrilldowns || {};
    global.AdvergeDrilldowns.sources = factory;
    return factory;
  }

  var api = {
    SourcesWorkspace: SourcesWorkspace,
    registerDrilldown: registerDrilldown,
    RENDER_CAP: RENDER_CAP,
    MAX_ITEM_BYTES: MAX_ITEM_BYTES,
    MAX_LINKS_PER_REQUEST: MAX_LINKS_PER_REQUEST,
    savedSearchQuery: function (filter) { return String(filter || "").trim(); },
    urlsFromText: urlsFromText
  };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  global.AdvergeSources = api;
  if (global.document) { registerDrilldown(); }
})(typeof globalThis !== "undefined" ? globalThis : this);
