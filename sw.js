/* Get Mushaf service worker: keeps the single-file Mushaf available offline once it has been opened or installed.
   Updates are automatic: when online, it asks the server (a tiny request) whether Mushaf.html has changed, and if so
   saves the new copy in the background for the next launch. Replacing Mushaf.html on the site is all an update needs. */
const SHELL = 'shell-v7';
const MUSHAF = 'mushaf-v4';
const MUSHAF_URL = '/Mushaf.html';
const SHELL_FILES = ['/app/', '/', '/ur/', '/assets/site.css', '/assets/app/icon-192.png', '/manifest.webmanifest'];
const offline = () => self.navigator && self.navigator.onLine === false;

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((n) => n.startsWith('shell-') && n !== SHELL).map((n) => caches.delete(n)));
    // Earlier saved editions are dropped only once the current Mushaf is saved, so the app never loses offline use.
    if (await saved()) await dropOldEditions();
    await self.clients.claim();
  })());
});

async function saved() { return !!(await (await caches.open(MUSHAF)).match(MUSHAF_URL)); }
async function dropOldEditions() {
  const names = await caches.keys();
  await Promise.all(names.filter((n) => n.startsWith('mushaf-') && n !== MUSHAF).map((n) => caches.delete(n)));
}
async function store(res) {
  await (await caches.open(MUSHAF)).put(MUSHAF_URL, res);
  await dropOldEditions();
}
/* Only one copy of the 42 MB Mushaf should ever be downloading. A background save (after installing, or an update)
   gives way the moment the reader opens the Mushaf: that download is saved instead, so the two never compete. */
let background = null;   // { abort, done }
let opening = null;      // promise: the reader's own download being saved
function download() {
  if (opening) return opening;
  if (background) return background.done;
  const ctl = new AbortController();
  const done = (async () => {
    const res = await fetch(MUSHAF_URL, { cache: 'no-store', signal: ctl.signal });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    await store(res);
  })().finally(() => { if (background && background.abort === ctl) background = null; });
  background = { abort: ctl, done };
  return done;
}

// Has the Mushaf on the server changed since it was saved? (checked at most every 30 minutes)
let lastCheck = 0, checking = null;
function refreshIfChanged(cachedRes) {
  if (offline() || checking || Date.now() - lastCheck < 30 * 60 * 1000) return checking || Promise.resolve();
  lastCheck = Date.now();
  checking = (async () => {
    const head = await fetch(MUSHAF_URL, { method: 'HEAD', cache: 'no-store' });
    if (!head.ok) return;
    const tag = (r) => r.headers.get('etag') || r.headers.get('last-modified') || '';
    if (tag(head) && tag(head) !== tag(cachedRes)) await download();
  })().catch(() => {}).finally(() => { checking = null; });
  return checking;
}

self.addEventListener('message', (event) => {
  const port = event.ports && event.ports[0];
  const reply = (m) => port && port.postMessage(m);
  if (!event.data) return;
  if (event.data.type === 'save-mushaf') {
    event.waitUntil(saved().then((h) => h || download()).catch(() => opening)   // gave way to the reader's download
      .then(() => saved()).then((h) => reply({ ok: h }), (e) => reply({ ok: false, error: String(e) })));
  }
  else if (event.data.type === 'has-mushaf') event.waitUntil(saved().then((h) => reply({ ok: h })));
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // recitation audio, web fonts: straight to the network

  // The Mushaf: saved copy first (opens instantly and offline); saved the first time it is opened.
  if (url.pathname === MUSHAF_URL) {
    event.respondWith((async () => {
      const hit = await (await caches.open(MUSHAF)).match(MUSHAF_URL);
      if (hit) { event.waitUntil(refreshIfChanged(hit)); return hit; }
      try {
        if (background) { background.abort.abort(); background = null; }   // the reader's download takes priority
        const res = await fetch(req);
        if (res.ok && res.status === 200) {
          const copy = res.clone();
          opening = store(copy).catch(() => {}).finally(() => { opening = null; });
          event.waitUntil(opening);
        }
        return res;
      } catch (e) {
        // Offline and not saved yet in this format: fall back to an earlier saved edition if this device has one.
        return (await caches.match('/app/mushaf.html')) || (await caches.match(MUSHAF_URL)) || Response.error();
      }
    })());
    return;
  }

  // Pages: network first so updates show, saved copy when offline.
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      const fallback = () => caches.match(req, { ignoreSearch: true }).then((r) => r || caches.match(url.pathname.startsWith('/ur') ? '/ur/' : '/app/'));
      if (offline()) { const r = await fallback(); if (r) return r; }
      try {
        const res = await fetch(req);
        if (res.ok) { const copy = res.clone(); event.waitUntil(caches.open(SHELL).then((c) => c.put(req, copy))); }
        return res;
      } catch (e) {
        return fallback();
      }
    })());
    return;
  }

  // Small files (styles, images, icons): saved copy if present, refreshed in the background.
  event.respondWith((async () => {
    const cache = await caches.open(SHELL);
    const hit = (await cache.match(req)) || (await caches.match(req));
    if (hit && offline()) return hit;
    const net = fetch(req).then((res) => { if (res.ok && res.status === 200) cache.put(req, res.clone()); return res; });
    if (hit) { event.waitUntil(net.catch(() => {})); return hit; }
    return net;
  })());
});
