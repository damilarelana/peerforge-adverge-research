/* Connections page: one model, one shim, one command per declared harness.
 *
 * Everything on this page comes from GET /api/v3/connections. There is no
 * second model list and no guessed CLI flag: a harness's command is printed
 * exactly as agents.yaml declares it. The page reads no key and writes nothing.
 */
(function () {
  "use strict";

  var API = "/api/v3";

  function byId(id) { return document.getElementById(id); }
  function setText(node, value) {
    if (node) { node.textContent = value == null ? "" : String(value); }
  }
  function showError(message) {
    var node = byId("pf-conn-error");
    if (!node) { return; }
    node.hidden = false;
    node.textContent = message;
  }
  function clearError() {
    var node = byId("pf-conn-error");
    if (!node) { return; }
    node.hidden = true;
    node.textContent = "";
  }

  function fetchJSON(path) {
    return fetch(path, { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) { throw new Error("HTTP " + response.status); }
        return response.json();
      })
      .then(function (body) {
        return (body && body.payload) ? body.payload : body;
      });
  }

  function copyText(text, button) {
    function done() {
      var old = button.textContent;
      button.textContent = "Copied";
      setTimeout(function () { button.textContent = old; }, 1400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallback(); });
      return;
    }
    fallback();
    function fallback() {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try { document.execCommand("copy"); done(); } catch (error) {
        showError("Copy failed; select the command and copy it manually.");
      }
      document.body.removeChild(area);
    }
  }

  function button(label, onClick) {
    var node = document.createElement("button");
    node.type = "button";
    node.className = "pf-conn-button";
    node.textContent = label;
    node.addEventListener("click", onClick);
    return node;
  }

  function curlFor(origin, model) {
    var chosen = model || "<model>";
    var body = {
      model: chosen,
      messages: [{ role: "user", content: "Hello" }],
    };
    return "curl -s " + origin + API + "/chat/completions \\\n" +
      "  -H 'Content-Type: application/json' \\\n" +
      "  -d '" + JSON.stringify(body) + "'";
  }

  function envRecipe(origin, command) {
    return "export OPENAI_BASE_URL=" + origin + API + "\n" +
      "export OPENAI_API_KEY=local\n" +
      (command ? "# declared command from agents.yaml:\n" + command
               : "# no command is declared for this harness in agents.yaml");
  }

  function harnessRow(origin, row) {
    var card = document.createElement("div");
    card.className = "pf-conn-harness";

    var head = document.createElement("div");
    head.className = "pf-conn-harness-head";
    var name = document.createElement("span");
    name.className = "pf-conn-harness-name";
    name.textContent = row.harness || row.id || "harness";
    head.appendChild(name);

    function chip(label, tone) {
      var node = document.createElement("span");
      node.className = "pf-conn-chip" + (tone ? " " + tone : "");
      node.textContent = label;
      head.appendChild(node);
    }
    if (row.declared && row.available) { chip("declared", "ok"); }
    else if (row.declared) { chip("declared · not runnable", "bad"); }
    else { chip("no agent command", "bad"); }
    if (row.schedulable) { chip("routable", "ok"); }
    else { chip("blocked", "bad"); }
    if (row.key_present === true) { chip("key present", "ok"); }
    else if (row.key_present === false) { chip("key missing", "bad"); }
    card.appendChild(head);

    var facts = document.createElement("p");
    facts.className = "pf-conn-note";
    facts.textContent = "model: " + (row.model || "none") +
      " · provider: " + (row.provider_id || "unbound") +
      (row.last_error ? " · " + row.last_error : "");
    card.appendChild(facts);

    var recipe = envRecipe(origin, row.command || "");
    var pre = document.createElement("pre");
    pre.className = "pf-conn-code";
    pre.textContent = recipe;
    card.appendChild(pre);
    var copy = button("Copy recipe", function () {});
    copy.addEventListener("click", function () { copyText(recipe, copy); });
    card.appendChild(copy);
    return card;
  }

  function renderHardware(view) {
    var container = byId("pf-conn-hardware");
    if (!container) { return; }
    container.textContent = "";
    var details = document.createElement("details");
    details.className = "pf-conn-advanced";
    var detailsSummary = document.createElement("summary");
    detailsSummary.textContent = "Hardware envelope (reference)";
    details.appendChild(detailsSummary);
    var purpose = document.createElement("p");
    purpose.className = "pf-conn-note";
    purpose.textContent = "Use this only when choosing a GPU tier to rent or sizing a model for local serving. It is a measured reference; it does not change how this console routes calls.";
    details.appendChild(purpose);
    container.appendChild(details);
    var host = details;
    if (!view || !Array.isArray(view.rows)) {
      var missing = document.createElement("p");
      missing.className = "pf-conn-note";
      missing.textContent = "No hardware read was returned; nothing is shown as a price.";
      host.appendChild(missing);
      return;
    }
    if (!view.available) {
      var refusal = document.createElement("p");
      refusal.className = "pf-conn-note pf-conn-missing";
      refusal.textContent = view.refusal || "No hardware recipe table is available.";
      host.appendChild(refusal);
    }
    var table = document.createElement("table");
    var caption = document.createElement("caption");
    caption.textContent = "Reference hardware envelope (USD per million output tokens)";
    table.appendChild(caption);
    var head = document.createElement("thead");
    var headRow = document.createElement("tr");
    ["Tier", "Strongest model", "$/h", "Tok/s", "$/M", "Provenance"].forEach(function (label) {
      var th = document.createElement("th");
      th.scope = "col";
      th.textContent = label;
      headRow.appendChild(th);
    });
    head.appendChild(headRow);
    table.appendChild(head);
    var body = document.createElement("tbody");
    (view.rows || []).forEach(function (row) {
      var tr = document.createElement("tr");
      function cell(text, cls) {
        var td = document.createElement("td");
        if (cls) { td.className = cls; }
        td.textContent = text == null ? "—" : String(text);
        tr.appendChild(td);
        return td;
      }
      var tier = cell(row.name || row.id);
      if (row.vram_gb) {
        var sub = document.createElement("span");
        sub.className = "pf-conn-sub";
        sub.textContent = row.vram_gb + " GB";
        tier.appendChild(sub);
      }
      if (row.status !== "ok") {
        var reason = cell(row.reason || "unavailable", "pf-conn-missing");
        reason.colSpan = 5;
        body.appendChild(tr);
        return;
      }
      var model = cell(row.strongest_model);
      var quant = document.createElement("span");
      quant.className = "pf-conn-sub";
      quant.textContent = row.quantization || "";
      model.appendChild(quant);
      cell("$" + Number(row.usd_per_hour).toFixed(3) + " · " + (row.usd_per_hour_basis || ""), "num");
      cell(Number(row.tokens_per_second).toFixed(1), "num");
      var price = cell("$" + Number(row.usd_per_million_tokens).toFixed(4), "num");
      var unit = document.createElement("span");
      unit.className = "pf-conn-sub";
      unit.textContent = "per " + (row.unit || "output-token");
      price.appendChild(unit);
      var proof = document.createElement("td");
      var proofDetails = document.createElement("details");
      var summary = document.createElement("summary");
      summary.textContent = row.observed_at || "source";
      var source = document.createElement("p");
      source.textContent = row.source || "";
      proofDetails.appendChild(summary);
      proofDetails.appendChild(source);
      proof.appendChild(proofDetails);
      tr.appendChild(proof);
      body.appendChild(tr);
    });
    table.appendChild(body);
    host.appendChild(table);
    if (view.errors && Object.keys(view.errors).length) {
      var errors = document.createElement("p");
      errors.className = "pf-conn-note";
      errors.textContent = Object.keys(view.errors).map(function (key) {
        return key + ": " + view.errors[key];
      }).join(" · ");
      host.appendChild(errors);
    }
  }

  function render(data) {
    var origin = (window.location && window.location.origin) || "http://127.0.0.1";
    var shim = data.shim || {};
    var basePath = shim.base_path || API;
    var base = origin + basePath;
    setText(byId("pf-conn-base"), base);
    setText(byId("pf-conn-chat"), shim.chat ? origin + shim.chat : base + "/chat/completions");
    setText(byId("pf-conn-models"), shim.models ? origin + shim.models : base + "/models");

    var models = Array.isArray(data.models) ? data.models : [];
    var select = byId("pf-conn-model");
    select.textContent = "";
    if (!models.length) {
      var none = document.createElement("option");
      none.value = "";
      none.textContent = "No model is configured";
      select.appendChild(none);
      select.disabled = true;
      setText(byId("pf-conn-model-note"),
        "No provider record names a model. Add one in Settings → Providers; " +
        "this page does not invent a model.");
    } else {
      select.disabled = false;
      models.forEach(function (row) {
        var option = document.createElement("option");
        option.value = row.id;
        option.textContent = row.id + (row.provider_id ? " · " + row.provider_id : "");
        select.appendChild(option);
      });
      setText(byId("pf-conn-model-note"),
        "The dropdown is the model the curl and the harness recipes point at; " +
        "a harness's routed model is printed on its row.");
    }

    function paintCurl() {
      var chosen = select.value || "";
      setText(byId("pf-conn-curl"), curlFor(origin, chosen));
    }
    select.addEventListener("change", paintCurl);
    paintCurl();
    var copyCurl = byId("pf-conn-copy-curl");
    if (copyCurl) {
      copyCurl.addEventListener("click", function () {
        copyText(byId("pf-conn-curl").textContent, copyCurl);
      });
    }

    var host = byId("pf-conn-harnesses");
    host.textContent = "";
    var rows = Array.isArray(data.harnesses) ? data.harnesses : [];
    if (!rows.length) {
      var empty = document.createElement("p");
      empty.className = "pf-conn-note";
      empty.textContent = data.error || "No harness rows were returned.";
      host.appendChild(empty);
    } else {
      rows.forEach(function (row) { host.appendChild(harnessRow(origin, row)); });
    }

    renderHardware(data.hardware);

    var config = byId("pf-conn-config");
    config.textContent = "";
    var paths = data.config || {};
    Object.keys(paths).sort().forEach(function (key) {
      var item = document.createElement("li");
      item.textContent = key + ": " + paths[key];
      config.appendChild(item);
    });
  }

  fetchJSON("/api/v3/connections").then(function (data) {
    clearError();
    render(data || {});
  }).catch(function (error) {
    showError("Cannot read the connection facts: " + error +
      ". Nothing on this page is a default invented to fill the gap.");
  });
})();

/* Program discovery: the AutoSim card.
 *
 * The card renders three states and never a dead button:
 *
 *   unavailable — no token this console can read, or no broker answering: the
 *                 reason and the operator path are printed, the form is hidden;
 *   not ready   — the broker answers but its AutoSim runtime does not: same;
 *   ready       — the form, the bounded run list, and the viewer link.
 *
 * A read never starts a search: the only POSTs are the ones the operator
 * presses. The token is never in this page; the backend holds it.
 */
(function () {
  "use strict";

  var API = "/api/v3";
  var POLL_MS = 5000;
  var pollTimer = null;

  function byId(id) { return document.getElementById(id); }
  function setText(node, value) {
    if (node) { node.textContent = value == null ? "" : String(value); }
  }
  function clear(node) {
    if (node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  }

  function request(method, path, body) {
    var options = { method: method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body || {});
    }
    return fetch(path, options).then(function (response) {
      return response.text().then(function (raw) {
        var parsed = null;
        try { parsed = raw ? JSON.parse(raw) : null; } catch (ignored) { parsed = null; }
        if (!response.ok) {
          var reason = (parsed && (parsed.reason || parsed.error)) || ("HTTP " + response.status);
          throw new Error(String(reason));
        }
        return (parsed && parsed.payload) ? parsed.payload : parsed;
      });
    });
  }

  function refusal(message) {
    var node = byId("pf-conn-autosim-refusal");
    if (!node) { return; }
    node.hidden = !message;
    node.textContent = message || "";
  }

  function statusChip(status) {
    var chip = document.createElement("span");
    chip.className = "pf-conn-chip " + (status === "completed" ? "ok"
      : (status === "failed" ? "bad" : ""));
    chip.textContent = status || "unknown";
    return chip;
  }

  function runRow(run, view) {
    var item = document.createElement("li");
    item.className = "pf-conn-autosim-run";

    var head = document.createElement("div");
    head.className = "pf-conn-autosim-run-head";
    var name = document.createElement("span");
    name.className = "pf-conn-autosim-run-name";
    name.textContent = (run.dataset || "(dataset)") + " · " + (run.id || "");
    head.appendChild(name);
    head.appendChild(statusChip(run.status));
    var count = document.createElement("span");
    count.className = "pf-conn-autosim-run-note";
    count.textContent = String(run.iterations || 0) + " iteration"
      + (String(run.iterations) === "1" ? "" : "s");
    head.appendChild(count);
    item.appendChild(head);

    var actions = document.createElement("div");
    actions.className = "pf-conn-autosim-run-actions";

    var viewer = document.createElement("button");
    viewer.type = "button";
    viewer.className = "pf-conn-button";
    viewer.textContent = "Open viewer";
    viewer.setAttribute("aria-label", "Open viewer for run " + run.id);
    viewer.addEventListener("click", function () {
      viewer.disabled = true;
      refusal("");
      request("POST", API + "/autosim/viewer", { run_id: run.id })
        .then(function (payload) {
          if (payload && payload.url) {
            var opened = window.open(payload.url, "_blank", "noopener");
            if (!opened) {
              refusal("The viewer is at " + payload.url +
                " — the browser blocked the new window; open it directly.");
            }
          } else {
            refusal("The broker did not return a viewer URL.");
          }
        })
        .catch(function (error) { refusal("Cannot open the viewer: " + error.message); })
        .then(function () { viewer.disabled = false; });
    });
    actions.appendChild(viewer);

    if (run.status === "completed") {
      var handoff = document.createElement("button");
      handoff.type = "button";
      handoff.className = "pf-conn-button";
      handoff.textContent = "Write to Library";
      handoff.setAttribute("aria-label", "Write run " + run.id + " to the Library");
      handoff.addEventListener("click", function () {
        handoff.disabled = true;
        refusal("");
        request("POST", API + "/autosim/handoff", { run_id: run.id })
          .then(function (payload) {
            var link = document.createElement("a");
            link.href = "/research";
            link.textContent = " open it in Research →";
            var note = document.createElement("span");
            note.textContent = "Task " + (payload.task_id || "") + " written.";
            note.appendChild(link);
            item.appendChild(note);
          })
          .catch(function (error) { refusal("Cannot hand the run off: " + error.message); })
          .then(function () { handoff.disabled = false; });
      });
      actions.appendChild(handoff);
    }

    if (run.kb) {
      var kb = document.createElement("code");
      kb.className = "pf-conn-autosim-kb";
      kb.textContent = run.kb;
      actions.appendChild(kb);
    }
    item.appendChild(actions);
    return item;
  }

  function renderRuns(view) {
    var host = byId("pf-conn-autosim-runs");
    clear(host);
    var rows = Array.isArray(view.runs) ? view.runs : [];
    if (!rows.length) {
      var empty = document.createElement("li");
      empty.className = "pf-conn-note";
      empty.textContent = "No discovery run has been started from this console.";
      host.appendChild(empty);
      return;
    }
    rows.forEach(function (run) { host.appendChild(runRow(run, view)); });
  }

  function renderForm(view) {
    var form = byId("pf-conn-autosim-form");
    var select = byId("pf-conn-autosim-app");
    var start = byId("pf-conn-autosim-start");
    var apps = Array.isArray(view.apps) ? view.apps : [];
    clear(select);
    if (!apps.length) {
      form.hidden = true;
      var roots = Array.isArray(view.apps_root) ? view.apps_root.join(", ") : "";
      refusal("No AutoSim application directory is configured. Place one under " +
        (roots || "the apps root") + " or set PEERFORGE_AUTOSIM_APPS, then reload.");
      return;
    }
    apps.forEach(function (row) {
      var option = document.createElement("option");
      option.value = row.name;
      option.textContent = row.name;
      select.appendChild(option);
    });
    start.disabled = false;
    form.hidden = false;
  }

  function render(view) {
    var host = byId("pf-conn-autosim");
    if (host) { host.setAttribute("aria-busy", "false"); }
    var state = byId("pf-conn-autosim-state");
    var form = byId("pf-conn-autosim-form");
    if (!view || !view.available || !view.ready) {
      if (form) { form.hidden = true; }
      var text = (view && view.reason) || "The AutoSim broker is not available.";
      if (view && view.operator_path) {
        text += " Operator path: " + view.operator_path + ".";
      }
      setText(state, text);
      renderRuns(view || { runs: [] });
      return;
    }
    var head = "Broker ready · AutoSim " + (view.autosim || "unknown") +
      " · " + ((view.resolved && view.resolved.agent) || view.agent || "agent") +
      " · token read from " + (view.token_source || "environment");
    setText(state, head);
    refusal("");
    renderForm(view);
    renderAgent(view);
    renderRuns(view);
    var running = (view.runs || []).some(function (run) {
      return run.status === "running" || !run.status;
    });
    if (running && !pollTimer && !document.hidden) {
      pollTimer = window.setTimeout(function () {
        pollTimer = null;
        load();
      }, POLL_MS);
    }
  }

  function renderAgent(view) {
    var select = byId("pf-conn-autosim-agent-pin");
    var note = byId("pf-conn-autosim-agent-note");
    var allow = byId("pf-conn-autosim-allow-unverified");
    if (!select) { return; }
    var resolved = (view && view.resolved) || {};
    var pin = (view && view.pin) || { mode: "inherit" };
    clear(select);
    function add(value, label, selected) {
      var option = document.createElement("option");
      option.value = value; option.textContent = label;
      option.selected = !!selected;
      select.appendChild(option);
    }
    add("inherit", "Inherit the workflow (" + (resolved.source === "inherit"
        ? (resolved.agent || "unresolved") : "resolves at run start") + ")",
        pin.mode === "inherit");
    (view && view.options || []).forEach(function (row) {
      var flags = [row.tier === "free" ? "free" : "unknown cost"];
      if (row.context_window) { flags.push("ctx " + row.context_window); }
      flags.push(row.verified ? "verified" : "unverified");
      add("model:" + row.provider + "/" + row.model,
          row.provider + " · " + row.model + "  (" + flags.join(" · ") + ")",
          pin.mode === "model" && pin.provider === row.provider
            && pin.model === row.model);
    });
    add("disabled", "Disabled — no AutoSim runs", pin.mode === "disabled");
    if (allow) { allow.checked = !!pin.allow_unverified; }
    if (note) {
      note.textContent = resolved.ok
        ? "Runs will use " + resolved.agent + " (" + resolved.source + ")."
        : "Runs are blocked: " + (resolved.reason || "no agent resolves") + ".";
    }
  }

  function saveAgent() {
    var select = byId("pf-conn-autosim-agent-pin");
    var allow = byId("pf-conn-autosim-allow-unverified");
    var raw = select ? select.value : "inherit";
    var body = { mode: "inherit", allow_unverified: allow ? allow.checked : false };
    if (raw === "disabled") { body.mode = "disabled"; }
    else if (raw.indexOf("model:") === 0) {
      var parts = raw.slice(6).split("/");
      body.mode = "model";
      body.provider = parts[0] || "";
      body.model = parts.slice(1).join("/") || "";
    }
    refusal("");
    request("POST", API + "/autosim/agent", body)
      .then(function (view) { renderAgent(view || {}); load(); })
      .catch(function (error) { refusal("Cannot save the model: " + error.message); });
  }

  function load() {
    request("GET", API + "/autosim/status")
      .then(function (view) { render(view || {}); })
      .catch(function (error) {
        var host = byId("pf-conn-autosim");
        if (host) { host.setAttribute("aria-busy", "false"); }
        setText(byId("pf-conn-autosim-state"),
          "Cannot read the AutoSim broker: " + error.message);
      });
  }

  function submit(event) {
    event.preventDefault();
    var app = byId("pf-conn-autosim-app").value;
    var dataset = byId("pf-conn-autosim-dataset").value.trim();
    var iterations = Number(byId("pf-conn-autosim-iterations").value || 2);
    var button = byId("pf-conn-autosim-start");
    refusal("");
    button.disabled = true;
    request("POST", API + "/autosim/discover", {
      app: app, dataset: dataset, iterations: iterations
    })
      .then(function () {
        byId("pf-conn-autosim-dataset").value = "";
        load();
      })
      .catch(function (error) { refusal("Cannot start the discovery: " + error.message); })
      .then(function () { button.disabled = false; });
  }

  var form = byId("pf-conn-autosim-form");
  if (form) { form.addEventListener("submit", submit); }
  var save = byId("pf-conn-autosim-agent-save");
  if (save) { save.addEventListener("click", saveAgent); }
  load();
})();

/* Experimental evidence (SpecDeck).
 *
 * Discovery only: the page reads the system install status and prints the
 * generic MCP snippet an operator can give any MCP-capable harness. It never
 * launches an analysis, spawns the MCP server or exposes experimental data.
 */
(function () {
  "use strict";

  var API = "/api/v3";

  function byId(id) { return document.getElementById(id); }
  function setText(node, value) {
    if (node) { node.textContent = value == null ? "" : String(value); }
  }
  function copyText(text, button) {
    function done() {
      var old = button.textContent;
      button.textContent = "Copied";
      setTimeout(function () { button.textContent = old; }, 1400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallback(); });
      return;
    }
    fallback();
    function fallback() {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try { document.execCommand("copy"); done(); } catch (error) {
        setText(byId("pf-conn-specdeck-state"), "Copy failed; select the command and copy it manually.");
      }
      document.body.removeChild(area);
    }
  }
  function fact(dl, label, value) {
    var dt = document.createElement("dt");
    dt.textContent = label;
    var dd = document.createElement("dd");
    dd.textContent = value == null || value === "" ? "—" : String(value);
    dl.appendChild(dt);
    dl.appendChild(dd);
  }
  function render(view) {
    var host = byId("pf-conn-specdeck");
    var state = byId("pf-conn-specdeck-state");
    var body = byId("pf-conn-specdeck-body");
    if (!host || !state || !body) { return; }
    host.setAttribute("aria-busy", "false");
    body.textContent = "";
    var ready = !!(view && view.ready);
    var available = !!(view && view.available);
    if (ready) {
      setText(state, "Installed and ready · " + (view.version || "SpecDeck") +
        " · " + (view.mcp_command && view.mcp_command[0] ? view.mcp_command[0] : "MCP command missing"));
    } else if (available) {
      setText(state, "Installed but runtime not ready: " +
        ((view.missing || []).join(", ") || (view.reason || "missing runtime")));
    } else {
      setText(state, (view && view.reason) || "SpecDeck is not installed system-wide.");
    }
    var facts = document.createElement("dl");
    facts.className = "pf-conn-facts";
    fact(facts, "MCP command", view && view.mcp_command && view.mcp_command[0]);
    fact(facts, "Version", view && view.version);
    fact(facts, "Source commit", view && view.commit);
    fact(facts, "Node", view && view.node && view.node.version);
    fact(facts, "Science runtime", view && view.science && view.science.python);
    var service = (view && view.service) || {};
    var serviceText = service.available
      ? ((service.ready ? "ready" : "starting") + " · " + (service.url || ""))
      : ((service.reason || "not running yet") + " · peerforge-specdeck-provision.service");
    fact(facts, "Local service", serviceText);
    fact(facts, "Report library", view && view.library_root);
    fact(facts, "Skills", view && view.skills_root);
    fact(facts, "Operator path", view && view.operator_path);
    body.appendChild(facts);
    var snippet = view && view.mcp_config && Object.keys(view.mcp_config).length
      ? JSON.stringify(view.mcp_config, null, 2) : "";
    if (snippet) {
      var pre = document.createElement("pre");
      pre.className = "pf-conn-code";
      pre.textContent = snippet;
      body.appendChild(pre);
      var copy = document.createElement("button");
      copy.type = "button";
      copy.className = "pf-conn-button";
      copy.textContent = "Copy MCP config";
      copy.addEventListener("click", function () { copyText(snippet, copy); });
      body.appendChild(copy);
    }
    if (view && view.reason && ready) {
      var notice = document.createElement("p");
      notice.className = "pf-conn-note";
      notice.textContent = view.reason;
      body.appendChild(notice);
    }
    if (!service.available) {
      var provision = document.createElement("p");
      provision.className = "pf-conn-note";
      provision.textContent = "The package's provision service installs the pinned runtime asynchronously after install; on an offline host retry with: sudo systemctl start peerforge-specdeck-provision.service";
      body.appendChild(provision);
    }
    body.hidden = false;
  }
  var host = byId("pf-conn-specdeck");
  if (!host) { return; }
  fetch(API + "/specdeck/status", { headers: { Accept: "application/json" } })
    .then(function (response) {
      if (!response.ok) { throw new Error("HTTP " + response.status); }
      return response.json();
    })
    .then(function (body) { render((body && body.payload) || body || {}); })
    .catch(function (error) {
      var state = byId("pf-conn-specdeck-state");
      var hostNode = byId("pf-conn-specdeck");
      if (hostNode) { hostNode.setAttribute("aria-busy", "false"); }
      setText(state, "Cannot read the SpecDeck installation: " + error.message);
    });
})();
