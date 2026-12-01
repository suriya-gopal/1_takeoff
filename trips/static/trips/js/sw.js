// TakeOff service worker.
// - Static files (CSS, JS, images): network first, so a new release is never hidden behind old files;
//   the saved copy is used only when the phone is offline. "no-cache" makes the browser ask the server each
//   time instead of reusing its own old copy (an unchanged file costs only a short "not modified" reply).
// - Pages: network first. A trip page you opened is kept so you can read it without a connection.
//   Other pages fall back to the "offline" page.
// Pages are only kept for /trips/<number>/ and are cleared on logout (see app.js).
const VERSION = "takeoff-v4";
const SHELL = "takeoff-shell-" + VERSION;
const PAGES = "takeoff-pages-" + VERSION;
const TRIP_PAGE = /^\/trips\/\d+\/$/;

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(SHELL).then(function (cache) { return cache.add("/offline/"); }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== SHELL && k !== PAGES; }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("message", function (event) {
  if (event.data === "clear-pages") event.waitUntil(caches.delete(PAGES));
});

self.addEventListener("fetch", function (event) {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== location.origin) return;

  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      fetch(request, { cache: "no-cache" }).then(function (response) {
        if (response.ok) {
          const copy = response.clone();
          caches.open(SHELL).then(function (cache) { cache.put(request, copy); });
        }
        return response;
      }).catch(function () { return caches.match(request); })
    );
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).then(function (response) {
        if (response.ok && TRIP_PAGE.test(url.pathname)) {
          const copy = response.clone();
          caches.open(PAGES).then(function (cache) { cache.put(request, copy); });
        }
        return response;
      }).catch(function () {
        return caches.match(request).then(function (hit) { return hit || caches.match("/offline/"); });
      })
    );
  }
});
