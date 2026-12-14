/* HydroHomie service worker: offline app shell + notification taps.
   Live data (/api/*) is never cached. */
const CACHE = 'hydrohomie-hub-v3';
const SHELL = ['./', 'index.html', 'css/app.css', 'js/config.js', 'js/core.js', 'js/backend.js', 'js/map.js', 'js/app.js', 'manifest.webmanifest',
  'vendor/leaflet/leaflet.css', 'vendor/leaflet/leaflet.js',
  'vendor/leaflet/images/layers.png', 'vendor/leaflet/images/layers-2x.png',
  'vendor/leaflet/images/marker-icon.png', 'vendor/leaflet/images/marker-icon-2x.png',
  'vendor/leaflet/images/marker-shadow.png', 'sounds/alert.wav', 'sounds/alarm.wav',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/favicon.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.pathname.startsWith('/api/')) return;               // live data: network only
  if (url.hostname.endsWith('tile.openstreetmap.org')) return; // map tiles: network only
  if (url.origin === location.origin) {                        // app shell: network first, fall back to cache
    e.respondWith(fetch(req).then((r) => {
      const copy = r.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); return r;
    }).catch(() => caches.match(req).then((m) => m || caches.match('index.html'))));
  } else if (url.hostname.endsWith('gstatic.com') || url.hostname.endsWith('googleapis.com')) {
    e.respondWith(caches.match(req).then((m) => m || fetch(req).then((r) => {
      const copy = r.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); return r;
    })));
  }
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const target = (e.notification.data && e.notification.data.url) || './';
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
    for (const c of list) { if ('focus' in c) { c.navigate && c.navigate(target); return c.focus(); } }
    return self.clients.openWindow(target);
  }));
});

/* Hook for true background Web Push (needs a push server + VAPID keys, see README "Next steps"). */
self.addEventListener('push', (e) => {
  let d = {}; try { d = e.data ? e.data.json() : {}; } catch (_) { d = { title: 'HydroHomie', body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || 'HydroHomie alert', {
    body: d.body || '', icon: 'icons/icon-192.png', badge: 'icons/favicon.png', tag: d.tag || 'hh', requireInteraction: d.level === 'danger',
    vibrate: [400, 200, 400, 200, 800], data: { url: d.url || './#/alerts' }
  }));
});
