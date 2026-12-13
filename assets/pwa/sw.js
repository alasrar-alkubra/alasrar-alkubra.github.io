/* الأسرار — عامل الخدمة.
   القاعدة الأولى على موقع إخباري: الخبر لا يُخدَم من الذاكرة أبدًا والمتصفح متصل.
   الصفحات: الشبكة أولًا، والذاكرة عند الانقطاع فقط. الأصول الثابتة: من الذاكرة فورًا مع تحديث في الخلفية. */
var V = 'asrar-2';
var SHELL = 'asrar-shell-' + V;
var PAGES = 'asrar-pages-' + V;
var MAX_PAGES = 120;
var PRECACHE = ['/', '/offline.html', '/assets/style.css', '/assets/asrar-cards.css',
  '/assets/app.js', '/assets/manifest.webmanifest',
  '/assets/5-pwa-icon-512.png',
  '/assets/10-al-asrar-logo-phone-3x.png',
  '/assets/fonts/plex400.woff2', '/assets/fonts/kufi700.woff2'];

/* كل ملف على حدة: ملف واحد ناقص لا يُفشل التثبيت كله */
function precache(cache) {
  return Promise.all(PRECACHE.map(function (u) {
    return cache.add(new Request(u, { cache: 'reload' })).catch(function () { return null; });
  }));
}

/* إن مُسحت ذاكرة الموقع من الجهاز وبقي العامل مسجّلًا، تُعاد القشرة عند أول زيارة */
function heal() {
  caches.open(SHELL).then(function (c) {
    return c.keys().then(function (keys) {
      if (keys.length >= PRECACHE.length) return null;
      return precache(c);
    });
  }).catch(function () {});
}

self.addEventListener('install', function (ev) {
  ev.waitUntil(caches.open(SHELL).then(precache).then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (ev) {
  ev.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.map(function (k) {
      if (k !== SHELL && k !== PAGES) return caches.delete(k);
      return null;
    }));
  }).then(function () { heal(); return self.clients.claim(); }));
});

/* سقف للذاكرة: الأقدم يخرج أولًا، فلا تكبر بلا حد على جهاز القارئ */
function trim() {
  return caches.open(PAGES).then(function (c) {
    return c.keys().then(function (keys) {
      var extra = keys.length - MAX_PAGES;
      if (extra <= 0) return null;
      return Promise.all(keys.slice(0, extra).map(function (r) { return c.delete(r); }));
    });
  }).catch(function () {});
}

function save(cacheName, req, res) {
  if (!res || !res.ok || res.type !== 'basic') return res;
  var copy = res.clone();
  caches.open(cacheName).then(function (c) { return c.put(req, copy); })
    .then(trim).catch(function () {});
  return res;
}

self.addEventListener('fetch', function (ev) {
  var req = ev.request;
  if (req.method !== 'GET') return;
  var url;
  try { url = new URL(req.url); } catch (err) { return; }
  /* العداد والصور من مصادر خارجية: لا نتدخل فيها */
  if (url.origin !== self.location.origin) return;
  /* حالة الموجز والتغذية والخرائط: من الشبكة دائمًا، فهي إشارة الحداثة */
  if (url.pathname === '/wire-state.json' || url.pathname === '/feed.xml' ||
      url.pathname === '/sitemap.xml' || url.pathname === '/robots.txt') return;

  if (req.mode === 'navigate') {
    ev.respondWith(fetch(new Request(req, { cache: 'no-cache' })).then(function (res) {
      heal();
      return save(PAGES, req, res);
    }).catch(function () {
      /* بلا شبكة: الصفحة نفسها إن كانت محفوظة، وإلا صفحة تقول الحقيقة */
      return caches.match(req, { ignoreSearch: true }).then(function (hit) {
        if (hit) return hit;
        return caches.match('/offline.html').then(function (off) {
          return off || new Response('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">' +
            '<title>لا يوجد اتصال</title><body style="font:16px/1.8 system-ui;padding:24px">' +
            '<h1>لا يوجد اتصال بالإنترنت</h1><p><a href="/">الصفحة الرئيسية</a></p></body></html>',
            { headers: { 'Content-Type': 'text/html; charset=utf-8' } });
        });
      });
    }));
    return;
  }

  if (url.pathname.indexOf('/assets/') === 0) {
    ev.respondWith(caches.match(req).then(function (hit) {
      var net = fetch(req).then(function (res) { return save(PAGES, req, res); })
        .catch(function () { return hit; });
      return hit || net;
    }));
  }
});
