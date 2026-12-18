'use strict';
// Limit offline storage and cleanup to the current app, even on shared hosts.
const ROOT = self.registration.scope;
const PREFIX = 'homesound-flow:' + ROOT + ':';
const CACHE = PREFIX + 'flow-20261217-2';
const PAGE = new URL('index.html', ROOT).href;
const ASSETS = ['index.html', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png',
  'maskable-512.png', 'favicon.png', 'homesound-qr.png', 'manifest.webmanifest']
  .map(name => new URL(name, ROOT).href);
self.addEventListener('install', event => event.waitUntil((async () => {
  const cache = await caches.open(CACHE);
  await cache.addAll(ASSETS.map(url => new Request(url, {cache:'reload'})));
  await self.skipWaiting();
})()));
self.addEventListener('activate', event => event.waitUntil((async () => {
  const names = await caches.keys();
  await Promise.all(names.filter(n => n.startsWith(PREFIX) && n !== CACHE).map(n => caches.delete(n)));
  await self.clients.claim();
})()));
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  url.search = '';
  url.hash = '';
  const key = url.href === ROOT ? PAGE : url.href;
  if (!ASSETS.includes(key)) return;
  event.respondWith((async () => {
    try {
      const cached = await caches.match(key, {cacheName:CACHE});
      if (cached) return cached;
    } catch {}
    return fetch(req);
  })());
});
