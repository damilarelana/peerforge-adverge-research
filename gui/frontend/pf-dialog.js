/* pf-dialog.js — the in-app confirmation/prompt primitive.
 *
 * `window.confirm` / `alert` / `prompt` are browser chrome, not page DOM: they
 * block the event loop, cannot carry a product label or evidence, cannot be
 * styled, and are suppressed by the browser after repeated use. This module
 * provides the same three intents as a Promise over one <dialog> element.
 *
 *   PF.dialog.confirm({title, body, confirmLabel, cancelLabel, danger})
 *     -> Promise<boolean>
 *   PF.dialog.prompt({title, body, label, value, confirmLabel, cancelLabel})
 *     -> Promise<string|null>
 *   PF.dialog.alert({title, body, confirmLabel})
 *     -> Promise<void>
 *
 * The dialog owns focus (`showModal`), Escape is a cancel, and the destructive
 * default focuses Cancel rather than Confirm.
 */
(function () {
  "use strict";

  var PF = window.PF || (window.PF = {});
  if (PF.dialog) { return; }

  var active = null;

  function node(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) { el.className = cls; }
    if (text != null) { el.textContent = String(text); }
    return el;
  }

  function close(dialog, value) {
    try { dialog.close(value); } catch (ignored) {
      dialog.remove();
      active = null;
    }
  }

  function open(options) {
    var opts = options || {};
    if (active) { close(active, "cancel"); }
    return new Promise(function (resolve) {
      var dialog = node("dialog", "pf-dialog");
      var form = node("form", "pf-dialog__form");
      form.method = "dialog";
      var titleId = "pf-dialog-title";
      var bodyId = "pf-dialog-body";
      dialog.setAttribute("aria-labelledby", titleId);
      if (opts.body) { dialog.setAttribute("aria-describedby", bodyId); }

      var title = node("h2", "pf-dialog__title", opts.title || "Confirm");
      title.id = titleId;
      form.appendChild(title);

      if (opts.body) {
        var body = node("p", "pf-dialog__body", opts.body);
        body.id = bodyId;
        form.appendChild(body);
      }

      var input = null;
      if (opts.input) {
        var label = node("label", "pf-dialog__label", opts.label || "Value");
        input = node("input", "pf-input");
        input.type = "text";
        input.value = opts.value || "";
        input.required = opts.required !== false;
        label.appendChild(input);
        form.appendChild(label);
      }

      var actions = node("div", "pf-dialog__actions");
      var cancel = node("button", "pf-btn pf-btn--ghost", opts.cancelLabel || "Cancel");
      cancel.type = "submit";
      cancel.value = "cancel";
      cancel.setAttribute("formnovalidate", "");
      var confirm = node("button", "pf-btn " + (opts.danger ? "pf-btn--danger" : "pf-btn--primary"),
        opts.confirmLabel || "Confirm");
      confirm.type = "submit";
      confirm.value = "confirm";
      if (!opts.single) { actions.appendChild(cancel); }
      actions.appendChild(confirm);
      form.appendChild(actions);
      dialog.appendChild(form);

      dialog.addEventListener("cancel", function (event) {
        event.preventDefault();
        close(dialog, "cancel");
      });
      dialog.addEventListener("close", function () {
        var confirmed = dialog.returnValue === "confirm";
        var value = null;
        if (confirmed) {
          value = input ? String(input.value || "") : true;
        }
        dialog.remove();
        active = null;
        resolve(value);
      });

      document.body.appendChild(dialog);
      active = dialog;
      if (typeof dialog.showModal === "function") {
        dialog.showModal();
      } else {
        dialog.setAttribute("open", "");
      }
      if (input) {
        input.focus();
        if (input.select) { input.select(); }
      } else if (opts.danger && cancel.focus) {
        cancel.focus();
      } else if (confirm.focus) {
        confirm.focus();
      }
    });
  }

  PF.dialog = {
    confirm: function (options) {
      var opts = Object.assign({}, options, { input: false });
      return open(opts).then(function (value) { return value === true; });
    },
    prompt: function (options) {
      var opts = Object.assign({}, options, { input: true });
      return open(opts).then(function (value) {
        return value === true ? "" : value;
      });
    },
    alert: function (options) {
      var opts = Object.assign({}, options, {
        confirmLabel: options && options.confirmLabel ? options.confirmLabel : "OK",
        single: true
      });
      return open(opts).then(function () { return undefined; });
    }
  };
})();
