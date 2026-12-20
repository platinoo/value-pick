// Keeps the app opening offline. When online it always asks the server for the newest
// version of every file (picks included), and falls back to the saved copy if that fails.
const CACHE = "value-pick-v11";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png", "icon-180.png"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  const key = url.origin + url.pathname;
  e.respondWith((async () => {
    try {
      const r = await fetch(url.href, { cache: "no-cache" });
      if (r.ok) {
        const copy = r.clone();
        caches.open(CACHE).then(c => c.put(key, copy)).catch(() => {});
      }
      return r;
    } catch (err) {
      const hit = await caches.match(key) || (e.request.mode === "navigate" && await caches.match(url.origin + url.pathname.replace(/[^/]*$/, "")));
      return hit || Response.error();
    }
  })());
});
