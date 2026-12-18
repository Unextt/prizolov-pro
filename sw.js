const prefix = 'prizolov-pro-shell-',
  key = prefix + '0.4.2-r2'
const shell = [
  './',
  './index.html',
  './app.css',
  './app.js',
  './core.js',
  './receipt-qr.js',
  './vendor/jsQR-1.4.0.js',
  './storage.js',
  './calendar.js',
  './view.js',
  './app.webmanifest',
  './gift.webp',
  './icon180.png',
  './icon192.png',
  './icon512.png',
]
const urls = shell.map((p) => new URL(p, self.registration.scope).href)
self.addEventListener('install', (event) =>
  event.waitUntil(
    caches
      .open(key)
      .then((c) =>
        c.addAll(urls.map((url) => new Request(url, { cache: 'reload' }))),
      ),
  ),
)
self.addEventListener('activate', (event) =>
  event.waitUntil(
    (async () => {
      for (const old of await caches.keys())
        if (old.startsWith(prefix) && old !== key) await caches.delete(old)
      await self.clients.claim()
    })(),
  ),
)
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return
  const url = new URL(event.request.url)
  url.search = ''
  if (!urls.includes(url.href)) return
  event.respondWith(
    caches
      .open(key)
      .then(async (c) => (await c.match(url.href)) || fetch(event.request)),
  )
})
