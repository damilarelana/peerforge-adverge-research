/* PeerForge Adverge — keyboard-visible tooltips (PART 323 §323.4).
 *
 * `title` is the cheapest tooltip that exists and it is invisible to two input
 * methods: it never appears on keyboard focus, and it cannot appear on touch.
 * A dense screen of icons and one-word buttons therefore explains itself to a
 * mouse and to nobody else.
 *
 * This module closes that gap without a second source of truth: the `title`
 * attribute stays exactly where it is (every gate, every static check and the
 * native hover tooltip keep working), and the text is copied into one shared
 * bubble when a control receives focus. The bubble is `role="tooltip"`, is
 * linked with `aria-describedby` so a screen reader announces the same words,
 * and is removed on blur or Escape.
 *
 * Deliberate limits:
 *
 *   - Hover keeps the native tooltip. Two tooltips at once is worse than one
 *     tooltip in the wrong place, and the native one is already correct on
 *     hover.
 *   - The bubble never takes pointer events, so it cannot shadow the control it
 *     describes.
 *   - No arrow, no delay, no animation: focus is already a deliberate act.
 *   - Nothing here is required for the page to work. If `document` is missing
 *     (a Node test) the module returns immediately.
 */
(function (global) {
  "use strict";

  var MAX_CHARS = 320;
  var TIP_ID = "pf-tip";

  function ensureBubble(doc) {
    var existing = doc.getElementById ? doc.getElementById(TIP_ID) : null;
    if (existing) { return existing; }
    var bubble = doc.createElement("div");
    bubble.id = TIP_ID;
    bubble.className = "pf-tip";
    bubble.setAttribute("role", "tooltip");
    bubble.hidden = true;
    (doc.body || doc.documentElement).appendChild(bubble);
    return bubble;
  }

  function textFor(node) {
    var title = node && node.getAttribute ? (node.getAttribute("title") || "") : "";
    if (!title) { return ""; }
    return title.length > MAX_CHARS ? title.slice(0, MAX_CHARS - 1) + "…" : title;
  }

  function show(doc, bubble, node) {
    var text = textFor(node);
    if (!text) { return; }
    bubble.textContent = text;
    bubble.hidden = false;
    if (node.setAttribute) { node.setAttribute("aria-describedby", TIP_ID); }
    if (typeof node.getBoundingClientRect !== "function") { return; }
    var rect = node.getBoundingClientRect();
    if (!rect || (rect.width === 0 && rect.height === 0)) { return; }
    var width = 320;
    var left = Math.max(8, Math.min(rect.left, (global.innerWidth || width) - width - 8));
    var top = rect.bottom + 8;
    if (typeof global.innerHeight === "number" && top + 60 > global.innerHeight) {
      top = Math.max(8, rect.top - 60);
    }
    bubble.style.left = left + "px";
    bubble.style.top = top + "px";
  }

  function hide(bubble, node) {
    if (bubble) { bubble.hidden = true; }
    if (node && node.removeAttribute) { node.removeAttribute("aria-describedby"); }
  }

  function install(doc) {
    if (!doc || typeof doc.addEventListener !== "function" || !doc.body) { return null; }
    var bubble = ensureBubble(doc);
    var current = null;

    doc.addEventListener("focusin", function (event) {
      var node = event.target;
      if (!node || node === bubble) { return; }
      if (current && current !== node) { hide(bubble, current); }
      current = node;
      show(doc, bubble, node);
    });

    doc.addEventListener("focusout", function (event) {
      if (current && event.target === current) {
        hide(bubble, current);
        current = null;
      }
    });

    doc.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && current) {
        hide(bubble, current);
        current = null;
      }
    });

    /* Scrolling moves the control out from under a fixed bubble; hiding is
     * cheaper and more honest than tracking the rectangle on every frame. */
    doc.addEventListener("scroll", function () {
      if (current) { hide(bubble, current); current = null; }
    }, true);

    return bubble;
  }

  var api = { install: install, TIP_ID: TIP_ID, MAX_CHARS: MAX_CHARS };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeTip = api;
    if (global.document && global.document.readyState !== "loading") {
      install(global.document);
    } else if (global.document && typeof global.document.addEventListener === "function") {
      global.document.addEventListener("DOMContentLoaded", function () {
        install(global.document);
      });
    }
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
