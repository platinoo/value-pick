// Keeps the app opening offline; picks.json is always fetched fresh when online.
const CACHE = "value-pick-v3";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png", "icon-180.png"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  // Network first, cache as fallback, so updates show up straight away.
  e.respondWith(
    fetch(e.request, { cache: "no-cache" }).then(r => {
      if (r.ok && new URL(e.request.url).origin === location.origin) {
        const copy = r.clone();
        const key = e.request.url.split("?")[0];
        caches.open(CACHE).then(c => c.put(key, copy));
      }
      return r;
    }).catch(() => caches.match(e.request.url.split("?")[0]))
  );
});
