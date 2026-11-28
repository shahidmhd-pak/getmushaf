/* Get Mushaf service worker: keeps the Mushaf available offline once it has been opened or installed.
   When Mushaf.html is replaced with a new version, raise MUSHAF_VERSION so installed apps fetch it again. */
const MUSHAF_VERSION = 'mushaf-2026-11-28';
const SHELL = 'shell-v3';
const offline = () => self.navigator && self.navigator.onLine === false;
const MUSHAF_URL = '/Mushaf.html';
const SHELL_FILES = ['/app/', '/', '/ur/', '/assets/site.css', '/assets/app/icon-192.png', '/manifest.webmanifest'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = [SHELL, MUSHAF_VERSION];
    const names = await caches.keys();
    // A newer Mushaf version: if this device had the old one saved, fetch the new one before dropping the old.
    const hadOld = names.some((n) => n.startsWith('mushaf-') && n !== MUSHAF_VERSION);
    if (hadOld) { try { await saveMushaf(); } catch (e) { /* offline now; old copy stays until next time */ return self.clients.claim(); } }
    await Promise.all(names.filter((n) => !keep.includes(n)).map((n) => caches.delete(n)));
    await self.clients.claim();
  })());
});

async function saveMushaf() {
  const res = await fetch(MUSHAF_URL, { cache: 'no-store' });
  if (!res.ok) throw new Error('HTTP ' + res.status);
  await (await caches.open(MUSHAF_VERSION)).put(MUSHAF_URL, res);
}

async function hasMushaf() {
  return !!(await caches.match(MUSHAF_URL, { ignoreSearch: true }));
}

// Pages ask "save the Mushaf now" (after installing) and "is it saved?".
self.addEventListener('message', (event) => {
  const port = event.ports && event.ports[0];
  const reply = (m) => port && port.postMessage(m);
  if (!event.data) return;
  if (event.data.type === 'save-mushaf') {
    event.waitUntil(hasMushaf().then((h) => h || saveMushaf()).then(() => reply({ ok: true }), (e) => reply({ ok: false, error: String(e) })));
  } else if (event.data.type === 'has-mushaf') {
    event.waitUntil(hasMushaf().then((h) => reply({ ok: h })));
  }
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // recitation audio, fonts: straight to the network

  // The Mushaf: saved copy first (49 MB, so never re-downloaded on each launch); save it the first time it is opened.
  if (url.pathname === MUSHAF_URL) {
    event.respondWith((async () => {
      const hit = await caches.match(MUSHAF_URL, { ignoreSearch: true });
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok && res.status === 200) {
        const copy = res.clone();
        event.waitUntil(caches.open(MUSHAF_VERSION).then((c) => c.put(MUSHAF_URL, copy)).catch(() => {}));
      }
      return res;
    })());
    return;
  }

  // Pages: network first so updates show, saved copy when offline.
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      const saved = () => caches.match(req, { ignoreSearch: true }).then((r) => r || caches.match(url.pathname.startsWith('/ur') ? '/ur/' : '/app/'));
      if (offline()) { const r = await saved(); if (r) return r; }
      try {
        const res = await fetch(req);
        if (res.ok) { const copy = res.clone(); event.waitUntil(caches.open(SHELL).then((c) => c.put(req, copy))); }
        return res;
      } catch (e) {
        return saved();
      }
    })());
    return;
  }

  // Small files (styles, images, icons): saved copy if present, refreshed in the background.
  event.respondWith((async () => {
    const cache = await caches.open(SHELL);
    const hit = await cache.match(req);
    if (hit && offline()) return hit;
    const net = fetch(req).then((res) => { if (res.ok && res.status === 200) cache.put(req, res.clone()); return res; });
    if (hit) { event.waitUntil(net.catch(() => {})); return hit; }
    return net;
  })());
});
