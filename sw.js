// Keeps a copy of the page so it opens with no signal. The forecast itself is not kept here: the page keeps its own last copy, with its time.
const CACHE = 'sea-dev'; // the build puts a new name here for every version
const SHELL = ['./', 'manifest.webmanifest', 'icon-192.png', 'fonts/sea-400.woff2', 'fonts/sea-500.woff2', 'fonts/sea-600.woff2', 'fonts/sea-700.woff2'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE)
    .then(c => Promise.allSettled(SHELL.map(u => c.add(new Request(u, { cache: 'reload' })))))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith('sea-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  const kept = () => caches.match(e.request, { ignoreSearch: true });
  if (/\/(fonts|icon)/.test(url.pathname)) { // these never change without a new version
    e.respondWith(kept().then(hit => hit || fetch(e.request)));
    return;
  }
  const fresh = fetch(e.request).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return res;
  });
  // Newest first. With weak signal the kept copy opens after three seconds; with none, at once.
  const slow = new Promise(done => setTimeout(done, 3000)).then(kept).then(hit => hit || fresh);
  e.respondWith(Promise.race([fresh, slow]).catch(() =>
    kept().then(hit => hit || (e.request.mode === 'navigate' ? caches.match('./') : Response.error()))));
});
