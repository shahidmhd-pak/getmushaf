/* Get Mushaf service worker.
   The app opens /app/mushaf.html (the fast edition built by tools/build-app.py). The Quran text appears after a
   few MB; the Urdu font and the tafsirs follow in the background and are saved for offline use.
   After replacing Mushaf.html, run tools/build-app.py: it updates the BUILD block below and installed apps update themselves. */
/* BUILD:start (written by tools/build-app.py) */
const BUILD = {"version": "f3b2f050", "core": ["/app/mushaf.html", "/app/fonts/jameel-39c54f16.woff2"], "extra": ["/app/tf/tfMJ-a3e88195.txt", "/app/tf/tfUS-0ccd2a03.txt", "/app/tf/tfJL-6f16591d.txt", "/app/tf/tfMZ-42f8238a.txt", "/app/tf/tfIK-2615a093.txt", "/app/tf/tfQU-19391885.txt"]};
/* BUILD:end */

const SHELL = 'shell-v5';
const MUSHAF = 'mushaf-' + BUILD.version;
const APP_URL = '/app/mushaf.html';
const SHELL_FILES = ['/app/', '/', '/ur/', '/assets/site.css', '/assets/app/icon-192.png', '/manifest.webmanifest'];
const ALL = BUILD.core.concat(BUILD.extra);
const offline = () => self.navigator && self.navigator.onLine === false;

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    const old = names.filter((n) => n.startsWith('mushaf-') && n !== MUSHAF);
    // This device had an earlier edition saved: get the new reader before dropping the old one, so it never loses offline use.
    if (old.length && !(await has(BUILD.core))) {
      try { await save(BUILD.core); } catch (e) { return self.clients.claim(); }
    }
    await Promise.all(names.filter((n) => n !== SHELL && n !== MUSHAF).map((n) => caches.delete(n)));
    await self.clients.claim();
    if (old.length) saveAllQuietly();
  })());
});

async function has(urls) {
  const c = await caches.open(MUSHAF);
  for (const u of urls) if (!(await c.match(u))) return false;
  return true;
}
async function save(urls) {
  const c = await caches.open(MUSHAF);
  for (const u of urls) {                      // one at a time, so the reader is never competing for bandwidth
    if (await c.match(u)) continue;
    const res = await fetch(u, { cache: 'no-store' });
    if (!res.ok) throw new Error(u + ' HTTP ' + res.status);
    await c.put(u, res);
  }
}
let saving = null;
function saveAllQuietly() {
  if (!saving) saving = save(ALL).catch(() => {}).finally(() => { saving = null; });
  return saving;
}

// Pages ask "save everything now" (after installing) and "is it saved?".
self.addEventListener('message', (event) => {
  const port = event.ports && event.ports[0];
  const reply = (m) => port && port.postMessage(m);
  if (!event.data) return;
  if (event.data.type === 'save-mushaf') event.waitUntil(save(ALL).then(() => reply({ ok: true }), (e) => reply({ ok: false, error: String(e) })));
  else if (event.data.type === 'has-mushaf') event.waitUntil(has(BUILD.core).then((h) => reply({ ok: h })));
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // recitation audio, web fonts: straight to the network
  if (url.pathname === '/Mushaf.html') return;        // the 49 MB download: always straight from the server

  // The reader, its font and its tafsirs: saved copy first; saved the first time they are fetched.
  if (url.pathname === APP_URL || ALL.includes(url.pathname)) {
    event.respondWith((async () => {
      const key = url.pathname;
      const hit = await caches.match(key);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok && res.status === 200) {
        const copy = res.clone();
        event.waitUntil((async () => {
          await (await caches.open(MUSHAF)).put(key, copy);
          // First launch: once the reader itself is in, fetch the font and tafsirs quietly for offline use.
          if (key === APP_URL) await saveAllQuietly();
        })().catch(() => {}));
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
