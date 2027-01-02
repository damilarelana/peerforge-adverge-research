/* Shared Data clean panel for the five PeerForge consoles.
 *
 * Usage: PFDataClean.mount(host, { apiBase, post, get, onInspect })
 *   apiBase  default "/api/data-clean"
 *   post(url, payload) optional JSON writer (defaults to fetch + CSRF)
 *   get(url) optional JSON reader (defaults to fetch)
 *
 * The server owns path validation and the 30-day trash. This panel never
 * invents counts: every item comes from GET <apiBase>.
 */
(function (global) {
  "use strict";

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function plural(n, one, many) {
    var i18n = global.PeerForgeI18n;
    if (i18n && typeof i18n.plural === "function") return i18n.plural(n, one, many);
    return Number(n) === 1 ? one : many;
  }

  function human(bytes) {
    var n = Number(bytes);
    if (bytes == null || !isFinite(n) || n < 0) return "—";
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KiB";
    if (n < 1024 * 1024 * 1024) return (n / (1024 * 1024)).toFixed(1) + " MiB";
    return (n / (1024 * 1024 * 1024)).toFixed(2) + " GiB";
  }

  function daysText(value) {
    var ms = value ? Date.parse(String(value)) : NaN;
    if (isNaN(ms)) return "—";
    return Math.max(0, Math.round((ms - Date.now()) / 86400000)) + " d";
  }

  function defaultGet(url) {
    return fetch(url, { cache: "no-store", headers: { Accept: "application/json" } })
      .then(function (response) {
        return response.json().catch(function () { return null; }).then(function (body) {
          if (!response.ok || (body && body.ok === false)) {
            throw new Error((body && (body.error || body.message)) || ("HTTP " + response.status));
          }
          return body;
        });
      });
  }

  function defaultPost(url, payload) {
    var token = "";
    var ready = (global.PF && typeof global.PF.csrf === "function")
      ? global.PF.csrf().catch(function () { return ""; }) : Promise.resolve("");
    return ready.then(function (value) {
      token = value || "";
      return fetch(url, {
        method: "POST",
        cache: "no-store",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-PF-CSRF": token
        },
        body: JSON.stringify(payload || {})
      });
    }).then(function (response) {
      return response.json().catch(function () { return null; }).then(function (body) {
        if (!response.ok || (body && body.ok === false)) {
          var error = new Error((body && (body.error || body.message)) || ("HTTP " + response.status));
          error.body = body;
          throw error;
        }
        return body;
      });
    });
  }

  function modal(title, bodyHtml, confirmLabel, danger, onConfirm) {
    var backdrop = document.createElement("div");
    backdrop.className = "dc-modal-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.innerHTML =
      '<div class="dc-modal' + (danger ? " dc-danger" : "") + '">' +
      '<header><h2>' + esc(title) + '</h2><button type="button" data-close="1" aria-label="Close">✕</button></header>' +
      '<div class="dc-modal-body">' + bodyHtml + '</div>' +
      '<footer><button type="button" data-close="1">Cancel</button>' +
      '<button type="button" class="dc-primary' + (danger ? " dc-danger-btn" : "") + '" data-confirm="1">' +
      esc(confirmLabel) + "</button></footer></div>";
    document.body.appendChild(backdrop);
    function close() { if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop); }
    backdrop.addEventListener("click", function (event) {
      if (event.target === backdrop || event.target.closest("[data-close]")) close();
    });
    var confirm = backdrop.querySelector("[data-confirm]");
    confirm.addEventListener("click", function () {
      var result = onConfirm(backdrop, close);
      if (result === true) return;
      if (result && typeof result.then === "function") {
        confirm.disabled = true;
        result.then(function () { close(); }).catch(function (error) {
          confirm.disabled = false;
          var note = backdrop.querySelector("[data-error]");
          if (note) note.textContent = error.message || String(error);
        });
      } else {
        close();
      }
    });
    return backdrop;
  }

  function mount(host, options) {
    var opts = options || {};
    var apiBase = String(opts.apiBase || "/api/data-clean").replace(/\/$/, "");
    var getJSON = opts.get || defaultGet;
    var postJSON = opts.post || defaultPost;
    var state = {
      data: null, error: "", loading: false, category: "",
      selected: {}, trashView: false, actionsView: false, query: "", statusFilter: "all", ageFilter: "all"
    };

    host.innerHTML = '<div class="dc-root"><div class="dc-loading">Reading data-clean inventory…</div></div>';
    var root = host.querySelector(".dc-root");

    function selectedCategory() {
      var list = (state.data && state.data.categories) || [];
      return list.filter(function (row) { return row.id === state.category; })[0] || list[0] || null;
    }

    function selectedIds() {
      return Object.keys(state.selected).filter(function (id) { return state.selected[id]; });
    }

    function filteredItems(category) {
      var now = Date.now();
      return (category.items || []).filter(function (item) {
        if (state.query && item.name.toLowerCase().indexOf(state.query.toLowerCase()) < 0) return false;
        if (state.statusFilter !== "all" && item.status !== state.statusFilter) return false;
        if (state.ageFilter !== "all") {
          var ms = Date.parse(item.modified);
          if (!isNaN(ms)) {
            var ageDays = (now - ms) / 86400000;
            if (ageDays < Number(state.ageFilter)) return false;
          }
        }
        return true;
      });
    }

    function load() {
      state.loading = true;
      return getJSON(apiBase).then(function (data) {
        state.data = data;
        state.error = "";
        var categories = data.categories || [];
        if (!state.category || !categories.some(function (c) { return c.id === state.category; })) {
          state.category = categories.length ? categories[0].id : "";
        }
        state.loading = false;
        render();
        if (typeof opts.onInspect === "function") opts.onInspect(data, selectedCategory(), selectedIds());
        return data;
      }).catch(function (error) {
        state.loading = false;
        state.error = error.message || String(error);
        render();
      });
    }

    function confirmDelete(mode) {
      var category = selectedCategory();
      var ids = selectedIds();
      if (!category || !ids.length) return;
      var permanent = mode === "permanent";
      var body =
        '<p class="dc-note">' + (permanent
          ? "Permanently delete <b>" + ids.length + "</b> selected " + plural(ids.length, "item", "items") + " from <b>" + esc(category.label) + "</b>? This cannot be undone."
          : "Move <b>" + ids.length + "</b> selected " + plural(ids.length, "item", "items") + " from <b>" + esc(category.label) + "</b> to the 30-day trash? You can restore them until then.") + "</p>" +
        '<ul class="dc-confirm-list">' + ids.slice(0, 12).map(function (id) { return "<li>" + esc(id) + "</li>"; }).join("") +
        (ids.length > 12 ? "<li>… " + (ids.length - 12) + " more</li>" : "") + "</ul>" +
        (permanent ? '<label class="dc-phrase">Type <code>DELETE</code> to confirm<input type="text" data-phrase autocomplete="off" spellcheck="false" /></label>' : "") +
        '<p class="dc-error" data-error role="alert"></p>';
      modal(permanent ? "Delete permanently?" : "Move to trash?", body,
        permanent ? "Delete permanently" : "Move to trash (30 days)", true,
        function (backdrop) {
          var confirm = permanent ? (backdrop.querySelector("[data-phrase]") || {}).value : true;
          if (permanent && confirm !== "DELETE") {
            backdrop.querySelector("[data-error]").textContent = "Type DELETE to confirm.";
            return true;
          }
          return postJSON(apiBase + "/delete", {
            category: category.id, items: ids, mode: mode,
            confirm: permanent ? "DELETE" : true, reason: "Data clean UI"
          }).then(function () {
            state.selected = {};
            return load();
          });
        });
    }

    function renderTrash() {
      var trash = (state.data && state.data.trash) || { bundles: [], count: 0, bytes: 0 };
      var bundles = trash.bundles || [];
      return '<div class="dc-pane-head"><div><h3>Trash</h3><p>' +
        "Recoverable for 30 days; expired bundles are removed automatically.</p></div>" +
        '<button type="button" data-refresh="1">↻ Refresh</button></div>' +
        '<div class="dc-trash">' + (bundles.length ? bundles.map(function (bundle) {
          return '<article class="dc-trash-card"><div><b>' + esc(bundle.id) + "</b> · " +
            esc(bundle.category || "bundle") + " · " + (bundle.count || 0) + " " + plural(bundle.count || 0, "item", "items") + " · " +
            human(bundle.bytes) + '<br><span class="dc-muted">expires ' + esc(bundle.expires_at || "—") +
            " · " + esc(daysText(bundle.expires_at)) + " left</span></div>" +
            '<div class="dc-actions"><button type="button" data-restore="' + esc(bundle.id) + '">Restore</button>' +
            '<button type="button" class="dc-danger-btn" data-purge="' + esc(bundle.id) + '">Purge now</button></div></article>';
        }).join("") : '<div class="dc-empty"><b>Trash is empty</b>No deleted bundles are waiting.</div>') + "</div>";
    }

    function actionFields(action) {
      return (action.fields || []).map(function (field) {
        var name = "f-" + action.id + "-" + field.name;
        var label = esc(field.label || field.name);
        if (field.type === "checkbox") {
          return '<label class="dc-field dc-check"><span>' + label + '</span><input type="checkbox" data-field="' + esc(field.name) +
            '"' + (field.default ? " checked" : "") + " /></label>";
        }
        return '<label class="dc-field"><span>' + label + '</span><input type="' +
          (field.type === "number" ? "number" : "text") + '" data-field="' + esc(field.name) +
          '" value="' + esc(field.default == null ? "" : field.default) + '" /></label>';
      }).join("");
    }

    function actionParams(card) {
      var params = {};
      card.querySelectorAll("[data-field]").forEach(function (input) {
        var name = input.getAttribute("data-field");
        if (input.type === "checkbox") params[name] = input.checked;
        else if (input.type === "number") params[name] = input.value === "" ? null : Number(input.value);
        else params[name] = input.value;
      });
      return params;
    }

    function renderActions(data) {
      var actions = data.actions || [];
      if (!actions.length) return '<div class="dc-empty"><b>No cleanup actions</b>No legacy cleanup tools are wired for this product.</div>';
      return '<div class="dc-pane-head"><div><h3>Cleanup actions</h3><p>Run the existing maintenance tools through one confirmed interface. Preview first; every apply is logged.</p></div>' +
        '<button type="button" data-refresh="1">↻ Refresh</button></div><div class="dc-actions-list">' +
        actions.map(function (action) {
          return '<article class="dc-action-card" data-action-card="' + esc(action.id) + '">' +
            '<div class="dc-action-head"><div><b>' + esc(action.label) + "</b>" +
            (action.available ? "" : ' <span class="dc-badge fail">unavailable</span>') +
            '<p>' + esc(action.description || "") + "</p>" +
            (action.available ? "" : '<span class="dc-muted">' + esc(action.reason || "not available") + "</span>") +
            "</div></div>" +
            actionFields(action) +
            '<div class="dc-actions"><button type="button" data-action-preview="' + esc(action.id) + '"' +
            (action.available ? "" : " disabled") + ">Preview</button>" +
            '<button type="button" class="dc-danger-btn" data-action-apply="' + esc(action.id) + '"' +
            (action.available ? "" : " disabled") + ">Apply" +
            (action.confirm ? " (" + esc(action.confirm) + ")" : "") + "</button></div></article>";
        }).join("") + "</div>";
    }

    function renderCategory(category) {
      if (!category) return '<div class="dc-empty"><b>No managed categories</b>Nothing is configured for this product.</div>';
      var items = filteredItems(category);
      var allChecked = items.length > 0 && items.every(function (i) { return state.selected[i.id]; });
      return '<div class="dc-pane-head"><div><h3>' + esc(category.label) + "</h3><p>" +
        esc(category.description || "") + '</p><span class="dc-muted">' + esc(category.root) + "</span></div>" +
        '<button type="button" data-refresh="1">↻ Refresh</button></div>' +
        '<div class="dc-filters"><input type="search" data-query placeholder="Filter items…" value="' + esc(state.query) + '" aria-label="Filter items" />' +
        '<select data-status aria-label="Status filter"><option value="all">All status</option>' +
        ["failed", "completed", "running", "unknown"].map(function (status) {
          return '<option value="' + status + '"' + (state.statusFilter === status ? " selected" : "") + ">" + status + "</option>";
        }).join("") + "</select>" +
        '<select data-age aria-label="Age filter"><option value="all">Any age</option>' +
        ["7", "30", "90"].map(function (a) {
          return '<option value="' + a + '"' + (state.ageFilter === a ? " selected" : "") + ">Older than " + a + " days</option>";
        }).join("") + "</select></div>" +
        '<div class="dc-table-wrap"><table class="dc-table"><thead><tr>' +
        '<th><input type="checkbox" data-select-all aria-label="Select all" ' + (allChecked ? "checked" : "") + " /></th>" +
        "<th>Item</th><th>Status</th><th>Size</th><th>Modified</th></tr></thead><tbody>" +
        (items.length ? items.map(function (item) {
          var checked = !!state.selected[item.id];
          return '<tr class="' + (checked ? "dc-selected " : "") + (item.live ? "dc-live" : "") + '">' +
            '<td><input type="checkbox" data-item="' + esc(item.id) + '"' + (checked ? " checked" : "") +
            (item.selectable === false ? " disabled" : "") + " /></td>" +
            "<td><b>" + esc(item.name) + "</b>" + (item.live ? ' <span class="dc-badge warn">live</span>' : "") + "</td>" +
            '<td><span class="dc-badge ' + (item.status === "failed" ? "fail" : item.status === "completed" ? "ok" : "") + '">' + esc(item.status) + "</span></td>" +
            '<td class="dc-num">' + human(item.bytes) + "</td><td>" + esc(item.modified ? item.modified.replace("T", " ").replace("Z", "") : "—") + "</td></tr>";
        }).join("") : '<tr><td colspan="5" class="dc-empty-cell">No items match the current filters.</td></tr>') +
        "</tbody></table></div>" +
        '<div class="dc-bulk"><span><b>' + selectedIds().length + "</b> selected · " +
        category.count + " " + plural(category.count, "item", "items") + " · " + human(category.bytes) + "</span>" +
        '<button type="button" data-soft' + (selectedIds().length ? "" : " disabled") + ">Move to trash (30 days)</button>" +
        '<button type="button" class="dc-danger-btn" data-hard' + (selectedIds().length ? "" : " disabled") + ">Delete permanently</button></div>";
    }

    function renderInspector() {
      var category = selectedCategory();
      var data = state.data;
      if (!data) return "";
      var selected = selectedIds();
      var trash = data.trash || {};
      return '<aside class="dc-inspector"><h3>' + (state.actionsView ? "Cleanup actions" : state.trashView ? "Trash details" : esc(category ? category.label : "Data clean")) + "</h3>" +
        '<div class="dc-kv"><span>Recovery window</span><b>' + esc(data.trash_days || 30) + " days</b>" +
        "<span>Managed categories</span><b>" + (data.categories || []).length + "</b>" +
        "<span>Trash bundles</span><b>" + (trash.count || 0) + " · " + human(trash.bytes || 0) + "</b>" +
        "<span>Selected</span><b>" + selected.length + "</b></div>" +
        (data.auto_purged && data.auto_purged.length ? '<p class="dc-note ok">Auto-purged ' + data.auto_purged.length + " expired " + plural(data.auto_purged.length, "bundle", "bundles") + ".</p>" : "") +
        '<p class="dc-note">Soft delete moves the selected items into the trash and restores them until the 30-day expiry. Permanent delete removes them now and cannot be undone.</p>' +
        '<p class="dc-note">Storage root: <code>' + esc(data.state_root || "—") + "</code></p></aside>";
    }

    function render() {
      if (state.loading && !state.data) return;
      if (state.error && !state.data) {
        root.innerHTML = '<div class="dc-error-panel"><b>Data clean unavailable</b><p>' + esc(state.error) + "</p></div>";
        return;
      }
      var data = state.data || {};
      var category = selectedCategory();
      var categories = data.categories || [];
      var trash = data.trash || {};
      var tabs = categories.map(function (row) {
        return '<button type="button" role="tab" data-cat="' + esc(row.id) + '" aria-selected="' +
          (!state.trashView && !state.actionsView && category && row.id === category.id) + '">' + esc(row.label) +
          '<span class="dc-count">' + (row.count || 0) + "</span></button>";
      }).join("") +
        '<button type="button" role="tab" data-trash="1" aria-selected="' + (state.trashView ? "true" : "false") +
        '">Trash<span class="dc-count">' + (trash.count || 0) + "</span></button>" +
        '<button type="button" role="tab" data-actions="1" aria-selected="' + (state.actionsView ? "true" : "false") +
        '">Actions<span class="dc-count">' + ((data.actions || []).length) + "</span></button>";
      root.innerHTML =
        '<div class="dc-head"><div><h3>Data clean</h3><p>Delete failed runs, caches, exports and generated data. Every deletion asks for confirmation; trash keeps items 30 days.</p></div>' +
        '<div class="dc-head-actions"><button type="button" data-refresh="1">↻ Refresh</button></div></div>' +
        (state.error ? '<div class="dc-error" role="alert">' + esc(state.error) + "</div>" : "") +
        '<div class="dc-tabs" role="tablist" aria-label="Data clean scenarios">' + tabs + "</div>" +
        '<div class="dc-layout"><section class="dc-main">' + (state.actionsView ? renderActions(data) : state.trashView ? renderTrash() : renderCategory(category)) +
        "</section>" + renderInspector() + "</div>";

      root.querySelectorAll("[data-cat]").forEach(function (button) {
        button.addEventListener("click", function () {
          state.category = button.getAttribute("data-cat");
          state.selected = {}; state.trashView = false; state.actionsView = false; render();
          if (typeof opts.onInspect === "function") opts.onInspect(state.data, selectedCategory(), selectedIds());
        });
      });
      var trashTab = root.querySelector("[data-trash]");
      if (trashTab) trashTab.addEventListener("click", function () {
        state.trashView = true; state.actionsView = false; render();
        if (typeof opts.onInspect === "function") opts.onInspect(state.data, selectedCategory(), selectedIds());
      });
      var actionsTab = root.querySelector("[data-actions]");
      if (actionsTab) actionsTab.addEventListener("click", function () {
        state.actionsView = true; state.trashView = false; render();
        if (typeof opts.onInspect === "function") opts.onInspect(state.data, selectedCategory(), selectedIds());
      });
      root.querySelectorAll("[data-refresh]").forEach(function (button) {
        button.addEventListener("click", function () { load(); });
      });
      var query = root.querySelector("[data-query]");
      if (query) query.addEventListener("input", function () { state.query = query.value || ""; render(); });
      var status = root.querySelector("[data-status]");
      if (status) status.addEventListener("change", function () { state.statusFilter = status.value; render(); });
      var age = root.querySelector("[data-age]");
      if (age) age.addEventListener("change", function () { state.ageFilter = age.value; render(); });
      var all = root.querySelector("[data-select-all]");
      if (all) all.addEventListener("change", function () {
        var cat = selectedCategory();
        (cat ? filteredItems(cat) : []).forEach(function (item) {
          if (item.selectable !== false) state.selected[item.id] = all.checked;
        });
        render();
      });
      root.querySelectorAll("[data-item]").forEach(function (box) {
        box.addEventListener("change", function () {
          state.selected[box.getAttribute("data-item")] = box.checked;
          render();
        });
      });
      var soft = root.querySelector("[data-soft]");
      if (soft) soft.addEventListener("click", function () { confirmDelete("soft"); });
      var hard = root.querySelector("[data-hard]");
      if (hard) hard.addEventListener("click", function () { confirmDelete("permanent"); });
      root.querySelectorAll("[data-restore]").forEach(function (button) {
        button.addEventListener("click", function () {
          postJSON(apiBase + "/restore", { trash_id: button.getAttribute("data-restore") })
            .then(function () { return load(); })
            .catch(function (error) { state.error = error.message || String(error); render(); });
        });
      });
      root.querySelectorAll("[data-action-preview]").forEach(function (button) {
        button.addEventListener("click", function () {
          var id = button.getAttribute("data-action-preview");
          var card = button.closest("[data-action-card]");
          var action = (data.actions || []).filter(function (row) { return row.id === id; })[0] || {};
          postJSON(apiBase + "/actions/preview", { action: id, params: actionParams(card) })
            .then(function (reply) {
              var preview = (reply && reply.preview) || reply || {};
              modal("Preview · " + (action.label || id), '<pre class="dc-preview">' +
                esc(JSON.stringify(preview, null, 2)) + "</pre>", "Close", false, function () { return true; });
            })
            .catch(function (error) { state.error = error.message || String(error); render(); });
        });
      });
      root.querySelectorAll("[data-action-apply]").forEach(function (button) {
        button.addEventListener("click", function () {
          var id = button.getAttribute("data-action-apply");
          var card = button.closest("[data-action-card]");
          var action = (data.actions || []).filter(function (row) { return row.id === id; })[0] || {};
          var phrase = action.confirm || "";
          var body = '<p class="dc-note">Apply <b>' + esc(action.label || id) + "</b>? " +
            esc(action.description || "") + "</p>" +
            (phrase ? '<label class="dc-phrase">Type <code>' + esc(phrase) + '</code> to confirm<input type="text" data-phrase autocomplete="off" spellcheck="false" /></label>' : "") +
            '<p class="dc-error" data-error role="alert"></p>';
          modal("Run cleanup action?", body, "Apply", true, function (backdrop) {
            var entered = (backdrop.querySelector("[data-phrase]") || {}).value;
            if (phrase && entered !== phrase) {
              backdrop.querySelector("[data-error]").textContent = "Type " + phrase + " to confirm.";
              return true;
            }
            return postJSON(apiBase + "/actions/apply", {
              action: id, params: actionParams(card), confirm: phrase || ""
            }).then(function () {
              state.actionsView = true;
              return load();
            });
          });
        });
      });
      root.querySelectorAll("[data-purge]").forEach(function (button) {
        button.addEventListener("click", function () {
          var id = button.getAttribute("data-purge");
          modal("Purge trash bundle?", '<p class="dc-note">Permanently remove bundle <b>' + esc(id) +
            "</b>? Type <code>DELETE</code> to confirm.</p>" +
            '<label class="dc-phrase">Type <code>DELETE</code><input type="text" data-phrase autocomplete="off" spellcheck="false" /></label>' +
            '<p class="dc-error" data-error role="alert"></p>', "Purge permanently", true,
            function (backdrop) {
              var phrase = (backdrop.querySelector("[data-phrase]") || {}).value;
              if (phrase !== "DELETE") {
                backdrop.querySelector("[data-error]").textContent = "Type DELETE to confirm.";
                return true;
              }
              return postJSON(apiBase + "/purge", { trash_id: id, confirm: "DELETE" }).then(function () { return load(); });
            });
        });
      });
    }

    load();
    return { refresh: load };
  }

  global.PFDataClean = { mount: mount, version: 1 };
  if (typeof module !== "undefined" && module.exports) module.exports = global.PFDataClean;
})(typeof globalThis !== "undefined" ? globalThis : this);
