// ============================================================
// AILA — Service Worker (habilita PWA instalável)
// ============================================================

const CACHE = "aila-v41";
const ARQUIVOS = [
  "/chat/main.html",
  "/chat/script.js?v=30",
  "/chat/wake-mode.js?v=12",
  "/chat/pcm-worklet.js?v=1",
  "/chat/grafo.js?v=17",
  "/chat/three.min.js",
  "/chat/manifest.webmanifest"
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE)
      .then((c) => c.addAll(ARQUIVOS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  // Navegações: tenta a rede; se offline, cai no cache da página
  if (e.request.mode === "navigate") {
    e.respondWith(
      fetch(e.request).catch(() => caches.match("/chat/main.html"))
    );
    return;
  }
  // Demais requisições: cache-first com fallback pra rede
  e.respondWith(
    caches.match(e.request).then((r) => r || fetch(e.request))
  );
});
