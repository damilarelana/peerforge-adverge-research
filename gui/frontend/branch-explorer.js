// gui/frontend/branch-explorer.js — v9.6 PART 294
// Tree view of session branches (PART 293). Vanilla JS, no dependencies.
// Expects GET /api/v3/branches?session=<id> -> {branches: [{branch_id, parent_id, label}]}
// and POST /api/v3/branches {action:"switch", branch_id, view} for switching.
(function () {
  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function load(sessionId) {
    const host = document.getElementById("pf-branch-explorer");
    if (!host) return;
    host.innerHTML = "";
    fetch("/api/v3/branches?session=" + encodeURIComponent(sessionId), {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({action: "list", session: sessionId}),
    })
      .then((r) => r.json())
      .then((data) => {
        const branches = ((data && data.payload) || {}).branches || [];
        if (!branches.length) {
          host.appendChild(el("p", "No branches yet. Exploration lanes create branches.", "pf-empty"));
          return;
        }
        const list = el("ul", "", "pf-branch-list");
        branches.forEach((b) => {
          const item = el("li", "", "pf-branch-item");
          const btn = el("button", (b.label || "branch") + " (" + b.branch_id + ")", "pf-branch-btn");
          btn.setAttribute("data-branch", b.branch_id);
          btn.addEventListener("click", () => switchBranch(sessionId, b.branch_id, host));
          item.appendChild(btn);
          item.appendChild(el("span", "parent: " + (b.parent_id || "root"), "pf-branch-parent"));
          list.appendChild(item);
        });
        host.appendChild(list);
      })
      .catch(() => {
        host.appendChild(el("p", "Branch data unavailable.", "pf-error"));
      });
  }
  function switchBranch(sessionId, branchId, host) {
    fetch("/api/v3/branches", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({action: "switch", branch_id: branchId, view: "session_view.json"}),
    })
      .then((r) => r.json())
      .then(() => load(sessionId))
      .catch(() => {
        host.appendChild(el("p", "Switch failed; prior branch stays active.", "pf-error"));
      });
  }
  window.PeerForgeBranchExplorer = {load: load};
  document.addEventListener("DOMContentLoaded", () => {
    const host = document.getElementById("pf-branch-explorer");
    if (host && host.dataset.session) load(host.dataset.session);
  });
})();
