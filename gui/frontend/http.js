/* PeerForge Adverge — the one transport (PART 325 §325.5).
 *
 * Before this file, `boot.js` built both readers with the same four lines and
 * threw the reply body away:
 *
 *     if (!response.ok) { throw new Error("HTTP " + response.status); }
 *
 * Every refusal the router can produce was therefore rendered as a number. A
 * 413 carrying `limit: 100663296` and the sentence "request body exceeds
 * 100663296 bytes" reached the page as "HTTP 413"; a 400 carrying per-field
 * validation errors reached it as "HTTP 400". The server was answering the
 * question and the transport was deleting the answer, which is why the page
 * could only ever say *that* something failed.
 *
 * Three rules:
 *
 *   1. **A refusal keeps its body.** `status`, `code`, `fields` and the raw
 *      `body` are attached to the Error, so a form can put a message beside the
 *      field that caused it instead of a banner at the top of the page.
 *   2. **A message says what the server said.** `invalid_record (400): …`,
 *      `body too large (413) — limit 100663296 bytes`. Numbers alone are not a
 *      message.
 *   3. **Nothing is swallowed.** A body that is not JSON still throws with the
 *      status, and the error carries the empty body rather than a guess.
 */
(function (global) {
  "use strict";

  function describe(status, body) {
    var message = "HTTP " + status;
    if (body && body.error) {
      message = String(body.error).replace(/_/g, " ") + " (" + status + ")";
      if (body.reason) { message += ": " + body.reason; }
      if (body.limit) { message += " — limit " + body.limit + " bytes"; }
    }
    return message;
  }

  function refusal(response) {
    var status = (response && response.status) || 0;
    var read = typeof response.text === "function"
      ? response.text()
      : Promise.resolve("");
    return read.then(function (raw) {
      var body = null;
      try { body = JSON.parse(raw); } catch (ignored) { body = null; }
      var error = new Error(describe(status, body));
      error.status = status;
      error.code = (body && body.error) || "";
      error.fields = (body && body.fields) || {};
      error.body = body;
      return error;
    });
  }

  function request(fetchImpl, method, path, body) {
    var options = { method: method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body || {});
    }
    return fetchImpl(path, options).then(function (response) {
      if (!response.ok) {
        return refusal(response).then(function (error) { throw error; });
      }
      return response.json();
    });
  }

  function make(fetchImpl) {
    var send = fetchImpl || (typeof global.fetch === "function" ? global.fetch : null);
    if (!send) {
      var absent = function () { return Promise.reject(new Error("no transport")); };
      return { getJSON: absent, postJSON: absent };
    }
    return {
      getJSON: function (path) { return request(send, "GET", path, undefined); },
      postJSON: function (path, body) { return request(send, "POST", path, body || {}); }
    };
  }

  var api = { make: make, describe: describe, refusal: refusal };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  global.AdvergeHttp = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
