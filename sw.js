const prefix = 'prizolov-pro-shell-',
  key = prefix + '0.4.5-r17'
const shell = [
  './',
  './index.html',
  './app.css',
  './app.js',
  './core.js',
  './receipt-qr.js',
  './receipt-match.js',
  './vendor/jsQR-1.4.0.js',
  './storage.js',
  './savings.js',
  './calendar.js',
  './view.js',
  './app.webmanifest',
  './gift.webp',
  './icon180.png',
  './icon192.png',
  './icon512.png',
]
const urls = shell.map((p) => new URL(p, self.registration.scope).href)
const ocrCache = 'prizolov-pro-ocr-v1'
const ocrAssets = [
  './receipt-ocr.js',
  './vendor/ocr-v1/worker.min.js',
  './vendor/ocr-v1/tesseract-core-lstm.js',
  './vendor/ocr-v1/tesseract-core-lstm.wasm',
  './vendor/ocr-v1/rus.traineddata.gz',
  './vendor/ocr-v1/eng.traineddata.gz',
].map(path => new URL(path,self.registration.scope).href)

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
  if (ocrAssets.includes(event.request.url)) {
    event.respondWith((async () => {
      const cache=await caches.open(ocrCache), hit=await cache.match(event.request.url)
      if (hit) return hit
      const response=await fetch(event.request)
      if (response.ok && response.type==='basic') await cache.put(event.request.url,response.clone()).catch(()=>{})
      return response
    })())
    return
  }
  const url = new URL(event.request.url)
  url.search = ''
  if (!urls.includes(url.href)) return
  event.respondWith(
    caches
      .open(key)
      .then(async (c) => (await c.match(url.href)) || fetch(event.request)),
  )
})
