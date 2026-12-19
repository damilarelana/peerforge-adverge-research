/* Adverge route-consumer matrix (PART 271). No dangling references. */
(function () {
  "use strict";
  const ROUTES = {
    "/api/v3/research": ["research-panel", "host-integration-panel"],
    "/api/v3/lab": ["research-panel"],
    "/api/v3/tirx": ["research-panel"],
    "/api/v3/kernal": ["research-panel"],
    "/api/v3/rch": ["research-panel"],
    "/api/v3/ui": ["app-shell", "hygiene-dashboard"]
  };
  function consumersFor(route) {
    return ROUTES[route] ? ROUTES[route].slice() : [];
  }
  function hasDangling(routes, mounted) {
    return routes.filter(function (r) { return consumersFor(r).every(function (c) { return mounted.indexOf(c) === -1; }); });
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { ROUTES: ROUTES, consumersFor: consumersFor, hasDangling: hasDangling };
  } else {
    window.AdvergeRoutes = { ROUTES: ROUTES, consumersFor: consumersFor, hasDangling: hasDangling };
  }
})();
