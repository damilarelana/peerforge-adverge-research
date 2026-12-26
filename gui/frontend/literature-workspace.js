/* PeerForge Adverge — Literature provenance workspace.
 *
 * One mount inside Library → Docs for two local capabilities:
 *   - Citation audit: parse references/claims, verify metadata, resolve a
 *     cited passage and show the verbatim quote and verdicts.
 *   - Dataset curation: schema-first extraction with cell/page provenance and
 *     warnings for anything the deterministic verifier could not confirm.
 *
 * The client never edits verdicts. It displays the server's artifacts and
 * sends file contents as base64 JSON, matching the stdlib router contract.
 */
(function (global) {
  "use strict";

  var API = {
    citationsCheck: "/api/v3/literature/citations/check",
    citationsList: "/api/v3/literature/citations/list",
    citationsGet: "/api/v3/literature/citations/get",
    datasetsCurate: "/api/v3/literature/datasets/curate",
    datasetsList: "/api/v3/literature/datasets/list",
    datasetsGet: "/api/v3/literature/datasets/get"
  };

  var EXAMPLE_SCHEMA = JSON.stringify({
    title: "Curated dataset",
    fields: [
      {name: "site_name", type: "string", required: true},
      {name: "country", type: "string", required: true},
      {name: "stand_age", type: "number", unit: "years"},
      {name: "agc_mg_ha", type: "number", unit: "Mg/ha"}
    ]
  }, null, 2);

  function el(doc, tag, className, text) {
    var node = doc.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function readFileBase64(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () {
        var value = String(reader.result || "");
        var comma = value.indexOf(",");
        resolve({name: file.name, content_b64: comma >= 0 ? value.slice(comma + 1) : value});
      };
      reader.onerror = function () { reject(new Error("could not read " + file.name)); };
      reader.readAsDataURL(file);
    });
  }

  function readFiles(input) {
    var files = input && input.files ? Array.prototype.slice.call(input.files) : [];
    return Promise.all(files.map(readFileBase64));
  }

  function transport(context) {
    if (context && context.getJSON && context.postJSON) {
      return {getJSON: context.getJSON, postJSON: context.postJSON};
    }
    if (global.AdvergeHttp && typeof global.AdvergeHttp.make === "function") {
      return global.AdvergeHttp.make();
    }
    return {
      getJSON: function (path) { return fetch(path).then(function (r) { return r.json(); }); },
      postJSON: function (path, body) {
        return fetch(path, {method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify(body || {})}).then(function (r) { return r.json(); });
      }
    };
  }

  function unwrap(reply) {
    if (reply && typeof reply === "object" && reply.payload !== undefined) {
      return reply.payload;
    }
    return reply;
  }

  function setStatus(node, message, state) {
    if (!node) { return; }
    node.textContent = message || "";
    if (state) { node.setAttribute("data-state", state); }
  }

  function table(doc, headers, rows) {
    var wrap = el(doc, "div", "pf-lit-table-wrap");
    var tableNode = el(doc, "table", "pf-lit-table");
    var thead = el(doc, "thead");
    var tr = el(doc, "tr");
    headers.forEach(function (header) { tr.appendChild(el(doc, "th", null, header)); });
    thead.appendChild(tr);
    tableNode.appendChild(thead);
    var tbody = el(doc, "tbody");
    rows.forEach(function (cells) {
      var row = el(doc, "tr");
      cells.forEach(function (cell) {
        var td = el(doc, "td", null, cell === null || cell === undefined ? "" : cell);
        row.appendChild(td);
      });
      tbody.appendChild(row);
    });
    tableNode.appendChild(tbody);
    wrap.appendChild(tableNode);
    return wrap;
  }

  function renderCitation(doc, host, audit) {
    host.textContent = "";
    var summary = audit.summary || {};
    host.appendChild(el(doc, "p", "pf-lit-summary",
      "References: " + (summary.references || 0) +
      " · Claims: " + (summary.claims || 0) +
      " · Full texts: " + (summary.fulltexts || 0) +
      " · Offline: " + (summary.offline ? "yes" : "no") +
      (audit.id ? " · Run: " + audit.id : "")));
    var refs = (audit.verification && audit.verification.references) || [];
    host.appendChild(el(doc, "h4", null, "Reference existence"));
    host.appendChild(table(doc, ["Ref", "Verdict", "Matched record", "Notes"],
      refs.map(function (row) {
        var matched = row.matched_record || {};
        return [row.id, row.verdict,
          [matched.title || "", matched.doi || ""].filter(Boolean).join(" · "),
          (row.notes || []).join("; ")];
      })));
    var facts = (audit.fact_check && audit.fact_check.claims) || [];
    host.appendChild(el(doc, "h4", null, "Attributed claim verification"));
    host.appendChild(table(doc, ["Claim", "Ref", "Verdict", "Supported passage", "Source", "Rationale"],
      facts.map(function (row) {
        return [row.claim_id, row.ref_id, row.verdict,
          row.quote || "—",
          [row.fulltext_source || "", row.coords ? "[" + row.coords.join(",") + "]" : ""]
            .filter(Boolean).join(" · "),
          row.rationale || ""];
      })));
    var claims = (audit.extraction && audit.extraction.claims) || [];
    if (claims.length) {
      host.appendChild(el(doc, "h4", null, "Citation contexts"));
      host.appendChild(table(doc, ["Claim", "Citing sentence", "Attributed", "Directly verifiable"],
        claims.map(function (row) {
          return [row.id, row.citing_quote || "",
            row.unambiguously_attributed ? "yes" : "no",
            row.directly_verifiable ? "yes" : "no"];
        })));
    }
  }

  function renderDataset(doc, host, curation) {
    host.textContent = "";
    var summary = curation.summary || {};
    host.appendChild(el(doc, "p", "pf-lit-summary",
      "Sources: " + (summary.sources || 0) +
      " · Records: " + (summary.records || 0) +
      " · Verified: " + (summary.verified || 0) +
      " · Warnings: " + (summary.warnings || 0) +
      (curation.id ? " · Run: " + curation.id : "")));
    var perSource = curation.per_source || [];
    if (perSource.length) {
      host.appendChild(el(doc, "h4", null, "Sources"));
      host.appendChild(table(doc, ["Source", "Records", "Warnings"],
        perSource.map(function (row) {
          return [row.name, row.records, (row.warnings || []).join("; ")];
        })));
    }
    var schema = (curation.schema_definition && curation.schema_definition.fields) || [];
    var names = schema.map(function (field) { return field.name; });
    var records = curation.records || [];
    host.appendChild(el(doc, "h4", null, "Curated records"));
    host.appendChild(table(doc, ["ID", "Source", "Status"].concat(names).concat(["Warnings"]),
      records.map(function (row) {
        var values = row.values || {};
        var provenance = row.provenance || {};
        return [row.id, row.source, row.status].concat(names.map(function (name) {
          var entry = provenance[name];
          var marker = entry ? (entry.verified ? "✓" : "⚠") : "";
          return (values[name] === undefined ? "—" : String(values[name])) + (marker ? " " + marker : "");
        })).concat([(row.warnings || []).join("; ")]);
      })));
    var details = el(doc, "details", "pf-lit-details");
    details.appendChild(el(doc, "summary", null, "Provenance quotes and locations"));
    var rows = [];
    records.forEach(function (row) {
      var provenance = row.provenance || {};
      Object.keys(provenance).forEach(function (field) {
        var entry = provenance[field] || {};
        var location = entry.location || {};
        rows.push([row.id, field, entry.quote || "", JSON.stringify(location),
          entry.verified ? "verified" : "unverified"]);
      });
    });
    details.appendChild(table(doc, ["Record", "Field", "Quote", "Location", "Status"], rows));
    host.appendChild(details);
  }

  function build(doc, context) {
    var root = doc.getElementById("pf-literature-workspace");
    if (!root) { return null; }
    if (root.getAttribute("data-pf-lit-mounted") === "1") { return null; }
    root.setAttribute("data-pf-lit-mounted", "1");
    var api = transport(context);
    root.textContent = "";

    var heading = el(doc, "div", "pf-lit-heading");
    heading.appendChild(el(doc, "h3", null, "Literature provenance"));
    heading.appendChild(el(doc, "p", "pf-lit-intro",
      "Verify references and attributed claims, or curate a dataset with exact verbatim provenance. " +
      "All artifacts stay in local state and the verified quote is resolved from the source, never generated."));
    root.appendChild(heading);

    var tabs = el(doc, "div", "pf-lit-tabs");
    tabs.setAttribute("role", "tablist");
    var citationTab = el(doc, "button", "pf-btn pf-btn-ghost", "Citation audit");
    var datasetTab = el(doc, "button", "pf-btn pf-btn-ghost", "Dataset curation");
    citationTab.type = datasetTab.type = "button";
    citationTab.setAttribute("role", "tab");
    datasetTab.setAttribute("role", "tab");
    citationTab.setAttribute("aria-selected", "true");
    tabs.appendChild(citationTab);
    tabs.appendChild(datasetTab);
    root.appendChild(tabs);

    var citationPanel = el(doc, "section", "pf-lit-panel");
    var datasetPanel = el(doc, "section", "pf-lit-panel");
    datasetPanel.hidden = true;
    root.appendChild(citationPanel);
    root.appendChild(datasetPanel);

    citationTab.addEventListener("click", function () {
      citationPanel.hidden = false; datasetPanel.hidden = true;
      citationTab.setAttribute("aria-selected", "true"); datasetTab.setAttribute("aria-selected", "false");
    });
    datasetTab.addEventListener("click", function () {
      citationPanel.hidden = true; datasetPanel.hidden = false;
      citationTab.setAttribute("aria-selected", "false"); datasetTab.setAttribute("aria-selected", "true");
    });

    /* ── Citation audit ── */
    var cForm = el(doc, "form", "pf-lit-form");
    var cName = el(doc, "input"); cName.type = "text"; cName.placeholder = "Manuscript name (optional)";
    var cText = el(doc, "textarea"); cText.rows = 7;
    cText.placeholder = "Paste manuscript text with a References section and in-text citations…";
    var cPdf = el(doc, "input"); cPdf.type = "file"; cPdf.accept = ".pdf,.md,.markdown,.txt,.docx";
    var cCited = el(doc, "input"); cCited.type = "file"; cCited.multiple = true;
    cCited.accept = ".pdf,.txt,.md,.docx";
    var cOffline = el(doc, "input"); cOffline.type = "checkbox";
    var cModel = el(doc, "input"); cModel.type = "checkbox";
    var cState = el(doc, "p", "pf-state"); cState.setAttribute("role", "status");
    var cSubmit = el(doc, "button", "pf-btn pf-btn-primary", "Run citation audit"); cSubmit.type = "submit";
    function field(labelText, node) {
      var label = el(doc, "label", "pf-lit-field");
      label.appendChild(el(doc, "span", null, labelText));
      label.appendChild(node);
      return label;
    }
    cForm.appendChild(field("Manuscript", cText));
    cForm.appendChild(field("Or upload manuscript", cPdf));
    cForm.appendChild(field("Cited full texts (optional)", cCited));
    var opts = el(doc, "div", "pf-lit-options");
    var offLabel = el(doc, "label"); offLabel.appendChild(cOffline); offLabel.appendChild(el(doc, "span", null, " Offline (skip Crossref/OpenAlex and downloads)"));
    var modelLabel = el(doc, "label"); modelLabel.appendChild(cModel); modelLabel.appendChild(el(doc, "span", null, " Use configured model judge"));
    opts.appendChild(offLabel); opts.appendChild(modelLabel);
    opts.appendChild(cSubmit);
    cForm.appendChild(opts);
    cForm.appendChild(cState);
    citationPanel.appendChild(cForm);
    var cResult = el(doc, "div", "pf-lit-result");
    citationPanel.appendChild(cResult);
    cForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (cSubmit.disabled) { return; }
      cSubmit.disabled = true;
      setStatus(cState, "auditing…", "loading");
      readFiles(cPdf).then(function (manuscriptFiles) {
        return readFiles(cCited).then(function (citedFiles) {
          var body = {cited_pdfs: citedFiles, offline: cOffline.checked, use_model: cModel.checked};
          if (cText.value.trim()) {
            body.text = cText.value;
            if (cName.value.trim()) { body.name = cName.value.trim(); }
          } else if (manuscriptFiles.length) {
            body.files = [manuscriptFiles[0]];
            if (cName.value.trim()) { body.name = cName.value.trim(); }
          } else {
            return Promise.reject(new Error("paste manuscript text or choose a manuscript file"));
          }
          return api.postJSON(API.citationsCheck, body);
        });
      }).then(function (reply) {
        var audit = unwrap(reply);
        renderCitation(doc, cResult, audit);
        setStatus(cState, "completed", "ready");
      }).catch(function (error) {
        setStatus(cState, error.message || String(error), "error");
      }).then(function () { cSubmit.disabled = false; });
    });

    /* ── Dataset curation ── */
    var dForm = el(doc, "form", "pf-lit-form");
    var dSchema = el(doc, "textarea"); dSchema.rows = 10; dSchema.value = EXAMPLE_SCHEMA;
    var dFiles = el(doc, "input"); dFiles.type = "file"; dFiles.multiple = true;
    dFiles.accept = ".csv,.tsv,.xlsx,.pdf,.docx,.txt,.md,.json";
    var dTextName = el(doc, "input"); dTextName.type = "text"; dTextName.placeholder = "Pasted source name (optional)";
    var dText = el(doc, "textarea"); dText.rows = 5;
    dText.placeholder = "Or paste labeled text (site_name: …, stand_age: …)…";
    var dForward = el(doc, "input"); dForward.type = "checkbox"; dForward.checked = true;
    var dState = el(doc, "p", "pf-state"); dState.setAttribute("role", "status");
    var dSubmit = el(doc, "button", "pf-btn pf-btn-primary", "Curate dataset"); dSubmit.type = "submit";
    dForm.appendChild(field("Schema (JSON)", dSchema));
    dForm.appendChild(field("Source files", dFiles));
    dForm.appendChild(field("Source text", dText));
    dForm.appendChild(field("Source name for pasted text", dTextName));
    var dOpts = el(doc, "div", "pf-lit-options");
    var ffLabel = el(doc, "label"); ffLabel.appendChild(dForward); ffLabel.appendChild(el(doc, "span", null, " Forward-fill grouped table rows"));
    dOpts.appendChild(ffLabel); dOpts.appendChild(dSubmit);
    dForm.appendChild(dOpts);
    dForm.appendChild(dState);
    datasetPanel.appendChild(dForm);
    var dResult = el(doc, "div", "pf-lit-result");
    datasetPanel.appendChild(dResult);
    dForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (dSubmit.disabled) { return; }
      dSubmit.disabled = true;
      setStatus(dState, "curating…", "loading");
      var schema;
      try {
        schema = JSON.parse(dSchema.value || "{}");
      } catch (error) {
        setStatus(dState, "schema is not valid JSON: " + error.message, "error");
        dSubmit.disabled = false;
        return;
      }
      readFiles(dFiles).then(function (files) {
        var body = {schema: schema, files: files, forward_fill: dForward.checked};
        if (dText.value.trim()) {
          body.text = dText.value;
          if (dTextName.value.trim()) { body.name = dTextName.value.trim(); }
        }
        if (!files.length && !body.text) {
          return Promise.reject(new Error("choose source files or paste source text"));
        }
        return api.postJSON(API.datasetsCurate, body);
      }).then(function (reply) {
        var curation = unwrap(reply);
        renderDataset(doc, dResult, curation);
        setStatus(dState, "completed", "ready");
      }).catch(function (error) {
        setStatus(dState, error.message || String(error), "error");
      }).then(function () { dSubmit.disabled = false; });
    });

    return function dispose() {
      root.removeAttribute("data-pf-lit-mounted");
    };
  }

  var api = {build: build, APIS: API};
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  global.AdvergeLiterature = api;
  if (global.document && typeof global.document.addEventListener === "function") {
    global.document.addEventListener("DOMContentLoaded", function () {
      var context = global.AdvergeShell && global.AdvergeShell.context
        ? global.AdvergeShell.context : {};
      api.build(global.document, context);
    });
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
