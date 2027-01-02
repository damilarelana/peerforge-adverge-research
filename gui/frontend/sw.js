/* Absolute path: /opt/peerforge
 * PeerForge console service worker. Versioned cache "peerforge-v2"
 * serves static assets cache-first; /api/* requests go network-first
 * with an offline 503 JSON fallback. The activate handler deletes
 * caches from older versions, and a skip-waiting message handler lets
 * a newly installed worker take over on demand.
 */
"use strict";

var CACHE_VERSION = "peerforge-v2";
var STATIC_ASSETS = [
  "./",
  "./index.html",
  "./fonts.css",
  "./theme.css",
  "./density.css",
  "./style.css",
  "./progress-dock.js",
  "./panels.js",
  "./i18n.js",
  "./sync.js"
];
var API_PREFIX = "/api/";

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE_VERSION).then(function (cache) {
      return cache.addAll(STATIC_ASSETS);
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      var deletions = names
        .filter(function (name) {
          return name.indexOf("peerforge-") === 0 && name !== CACHE_VERSION;
        })
        .map(function (name) {
          return caches.delete(name);
        });
      return Promise.all(deletions);
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener("message", function (event) {
  if (event && event.data === "skip-waiting") {
    self.skipWaiting();
  }
});

function offlineApiResponse(url) {
  var body = JSON.stringify({
    error: "offline",
    status: 503,
    url: url,
    note: "service worker network-first fallback; no cached API response available"
  });
  return new Response(body, {
    status: 503,
    headers: { "Content-Type": "application/json" }
  });
}

function isApiRequest(request) {
  try {
    var url = new URL(request.url);
    return url.pathname.indexOf(API_PREFIX) !== -1;
  } catch (err) {
    return request.url.indexOf(API_PREFIX) !== -1;
  }
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") {
    return;
  }
  if (isApiRequest(request)) {
    event.respondWith(
      fetch(request).then(function (response) {
        return response;
      }).catch(function () {
        return offlineApiResponse(request.url);
      })
    );
    return;
  }
  event.respondWith(
    caches.match(request, { ignoreSearch: false }).then(function (hit) {
      if (hit) {
        return hit;
      }
      return fetch(request).then(function (response) {
        if (response && response.status === 200 && response.type === "basic") {
          var copy = response.clone();
          caches.open(CACHE_VERSION).then(function (cache) {
            cache.put(request, copy);
          });
        }
        return response;
      }).catch(function () {
        return caches.match("./index.html");
      });
    })
  );
});
