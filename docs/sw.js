// The app no longer keeps an offline copy. This file only exists so phones that
// installed an older version remove it: it deletes the saved copies, unregisters
// itself and reloads open windows so they get the live app.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.map(k => caches.delete(k)));
    await self.registration.unregister();
    const wins = await self.clients.matchAll({ type: "window" });
    wins.forEach(w => w.navigate(w.url));
  })());
});
self.addEventListener("fetch", () => {});   // let every request go straight to the network
