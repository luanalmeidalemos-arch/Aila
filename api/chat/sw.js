// ============================================================
// AILA — Service Worker (apenas o mínimo para PWA instalável)
// ============================================================
// Estratégia: NÃO interceptar assets. O servidor já responde com
// no-store (ChatSemCache, em api/main.py), então o navegador
// sempre busca a versão fresca na rede.
//
// O cache abaixo serve só de reserva offline para a página.
// Antes: cache-first em todo JS, o que travava versões antigas
// e exigia Ctrl+Shift+R para atualizar (corrigido em 05/12/2026).

const CACHE = "aila-v43";
const OFFLINE = [
  "/chat/main.html",
  "/chat/manifest.webmanifest"
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE)
      .then((c) => c.addAll(OFFLINE))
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
  // Só navegação é tratada aqui; todo o resto vai direto na rede
  if (e.request.mode !== "navigate") return;
  e.respondWith(
    fetch(e.request).catch(() => caches.match("/chat/main.html"))
  );
});
