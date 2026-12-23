// 폰 홈 화면 앱용: 인터넷이 되면 항상 최신 브리핑을, 안 되면 마지막으로 본 브리핑을 보여 줍니다.
const CACHE = "briefing-v3";
self.addEventListener("install", (e) => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith("briefing-") && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim())
));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  // now.json?t=시각 처럼 주소 뒤에 붙는 값은 떼고 저장 (안 떼면 볼 때마다 새 파일이 쌓이고, 오프라인일 때 못 찾음)
  const key = url.origin + url.pathname;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          e.waitUntil(caches.open(CACHE).then((c) => c.put(key, copy)));
        }
        return res;
      })
      .catch(() => caches.match(key).then((hit) => hit || Response.error()))
  );
});
