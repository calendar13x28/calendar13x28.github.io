// Offline režim: aplikace se načte i bez internetu.
// Strategie: síť má přednost (vždy nejnovější verze), při výpadku se použije uložená kopie.
const CACHE = 'k13-v29-brand';
const FILES = ['/', '/index.html', '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png', '/icons/apple-touch-icon.png', '/icons/brand-v2-192.png', '/icons/brand-v2-512.png', '/icons/brand-v2-maskable-512.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const nav = e.request.mode === 'navigate';
  e.respondWith(fetch(e.request).then(r => {
    // ukládají se jen úspěšné odpovědi, chybová stránka nesmí přepsat funkční kopii
    if (r.ok && r.type === 'basic') { const c = r.clone(); caches.open(CACHE).then(cc => cc.put(e.request, c)); }
    else if (!r.ok && nav) return caches.match(e.request).then(m => m || caches.match('/index.html')).then(m => m || r);
    return r;
  }).catch(() => caches.match(e.request).then(m => m || (nav ? caches.match('/index.html') : Response.error()))));
});
