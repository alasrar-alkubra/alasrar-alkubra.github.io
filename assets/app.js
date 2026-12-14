document.addEventListener('click', function (ev) {
  var a = ev.target.closest('[data-yt]');
  if (!a) return;
  ev.preventDefault();
  var id = a.getAttribute('data-yt');
  var f = document.createElement('iframe');
  f.src = 'https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1&rel=0';
  f.title = a.getAttribute('aria-label') || 'فيديو';
  f.className = 'yt';
  f.setAttribute('allow', 'accelerometer; autoplay; encrypted-media; picture-in-picture; fullscreen');
  f.setAttribute('allowfullscreen', '');
  a.replaceWith(f);
});

function initHero() {
  var track = document.querySelector('[data-hero]');
  if (!track) return;
  var dots = Array.prototype.slice.call(document.querySelectorAll('.hero-dots button'));
  var slides = Array.prototype.slice.call(track.children);
  function mark(i) { dots.forEach(function (d, n) { d.classList.toggle('on', n === i); }); }
  /* الشريحة الظاهرة تُقاس بموضعها لا بإشارة التمرير: في RTL يختلف اتجاه scrollLeft بين المتصفحات */
  function current() {
    var tr = track.getBoundingClientRect(), best = 0, bestd = Infinity;
    var rtl = getComputedStyle(track).direction === 'rtl';
    slides.forEach(function (sl, n) {
      var r = sl.getBoundingClientRect();
      var d = rtl ? Math.abs(tr.right - r.right) : Math.abs(r.left - tr.left);
      if (d < bestd) { bestd = d; best = n; }
    });
    return best;
  }
  dots.forEach(function (d) {
    d.addEventListener('click', function () {
      var i = parseInt(d.getAttribute('data-i'), 10) || 0;
      if (slides[i] && slides[i].scrollIntoView) {
        slides[i].scrollIntoView({ inline: 'start', block: 'nearest', behavior: 'smooth' });
      }
      mark(i);
    });
  });
  track.addEventListener('scroll', function () { mark(current()); }, { passive: true });
  mark(current());
}
initHero();

/* الدرج */
(function () {
  var d = document.getElementById('drawer');
  if (!d) return;
  var btns = Array.prototype.slice.call(document.querySelectorAll('[data-menu]'));
  function set(open) { btns.forEach(function (b) { b.setAttribute('aria-expanded', open ? 'true' : 'false'); }); }
  function open() { d.hidden = false; set(true); }
  function close() { d.hidden = true; set(false); }
  btns.forEach(function (b) { b.addEventListener('click', function () { d.hidden ? open() : close(); }); });
  Array.prototype.forEach.call(d.querySelectorAll('[data-close]'), function (el) { el.addEventListener('click', close); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
})();

/* البحث */
(function () {
  var input = document.getElementById('q');
  if (!input) return;
  var list = document.getElementById('res');
  var box = document.getElementById('resbox');
  var idx = [];
  fetch('/assets/search-index.json').then(function (r) { return r.json(); }).then(function (j) {
    idx = j;
    var q0 = (new URLSearchParams(location.search)).get('q');
    if (q0) { input.value = q0; render(); }
  });
  function norm(s) {
    return (s || '').replace(/[\u064B-\u0652]/g, '').replace(/[أإآ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه').toLowerCase();
  }
  function render() {
    var q = norm(input.value.trim());
    if (q.length < 2) { list.innerHTML = ''; box.hidden = true; return; }
    var hits = idx.filter(function (x) { return norm(x.t).indexOf(q) >= 0; }).slice(0, 40);
    list.innerHTML = hits.map(function (x) {
      return '<li><a href="' + x.u + '">' + x.t + '</a><time>' + x.d + ' · ' + x.n + '</time></li>';
    }).join('');
    box.hidden = false;
  }
  input.addEventListener('input', render);
})();

/* تطبيق الويب: تسجيل عامل الخدمة. لا يمسّ شيئًا إن لم يدعمه المتصفح أو رفض التسجيل. */
(function () {
  if (!('serviceWorker' in navigator)) return;
  window.addEventListener('load', function () {
    try { navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {}); } catch (e) {}
  });
})();

/* المفضلة والمشاركة في صفحة الخبر */
(function () {
  var K = 'asrar:fav';
  function read() { try { return JSON.parse(localStorage.getItem(K) || '[]'); } catch (e) { return []; } }
  function write(l) { try { localStorage.setItem(K, JSON.stringify(l)); } catch (e) {} }
  function mark() {
    var l = read();
    Array.prototype.forEach.call(document.querySelectorAll('[data-fav]'), function (b) {
      b.classList.toggle('on', l.indexOf(b.getAttribute('data-fav')) >= 0);
    });
  }
  document.addEventListener('click', function (ev) {
    var fav = ev.target.closest('[data-fav]');
    if (fav) {
      var l = read(), id = fav.getAttribute('data-fav'), at = l.indexOf(id);
      if (at >= 0) { l.splice(at, 1); } else { l.push(id); }
      write(l);
      mark();
      return;
    }
    var sh = ev.target.closest('[data-share]');
    if (sh) {
      if (navigator.share) { navigator.share({ title: document.title, url: location.href }).catch(function () {}); return; }
      if (navigator.clipboard) {
        navigator.clipboard.writeText(location.href).then(function () {
          sh.classList.add('on');
          sh.setAttribute('title', 'تم نسخ الرابط');
        }).catch(function () {});
      }
    }
  });
  mark();
})();


/* الساعة: توقيت القاهرة من جهاز القارئ، لا وقت البناء المحفوظ في الصفحة.
   بلا جافاسكربت يبقى النص «آخر تحديث» وهو صادق؛ ومعها تصير ساعة تتحرك. */
(function () {
  var els = Array.prototype.slice.call(document.querySelectorAll('.jsclock'));
  if (!els.length || typeof Intl === 'undefined') return;
  var DAYS = ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];
  var MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
  var WD = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };
  function cairo() {
    var p = {};
    new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Africa/Cairo', hour12: false, weekday: 'short',
      year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
    }).formatToParts(new Date()).forEach(function (x) { p[x.type] = x.value; });
    var h24 = parseInt(p.hour, 10) % 24, h = h24 % 12;
    if (h === 0) h = 12;
    var wd = WD[p.weekday];
    return (DAYS[wd === undefined ? new Date().getDay() : wd] + ' ' + parseInt(p.day, 10) + ' ' +
            MONTHS[parseInt(p.month, 10) - 1] + ' ' + p.year + ' · القاهرة ' +
            h + ':' + p.minute + ' ' + (h24 < 12 ? 'ص' : 'م'));
  }
  function paint() {
    var t = cairo();
    els.forEach(function (el) {
      el.textContent = t;
      el.setAttribute('title', 'توقيت القاهرة الآن');
    });
  }
  paint();
  setInterval(paint, 15000);
})();

/* تحديث لحظي: الصفحة الأولى تسأل عن بصمة البناء كل دقيقة، فإذا نُشر بناء جديد
   بدّلت محتواها في مكانه بلا إعادة تحميل وبلا فقد موضع القراءة.
   الحد الصادق: الموجز نفسه يُبنى كل خمس دقائق تقريبًا، فالتحديث يصل مع البناء
   الجديد لا مع ورود الخبر من المصدر. لا نعيد كتابة وقت ولا نرتّب لنبدو أحدث. */
(function () {
  if (location.pathname !== '/' && location.pathname !== '/index.html') return;
  var meta = document.querySelector('meta[name="asrar-built"]');
  var main = document.getElementById('main');
  if (!meta || !main || typeof fetch !== 'function' || typeof DOMParser === 'undefined') return;
  var built = meta.getAttribute('content') || '';
  var busy = false;
  var conn = navigator.connection || {};
  var every = conn.saveData ? 180000 : 60000;
  function check() {
    if (busy || document.hidden || navigator.onLine === false) return;
    var ae = document.activeElement;
    if (ae && main.contains(ae) && /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName)) return;
    busy = true;
    fetch('/wire-version.json?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (v) {
        if (!v || !v.built_at || v.built_at === built) return null;
        return fetch('/?v=' + encodeURIComponent(v.built_at), { cache: 'no-store' })
          .then(function (r) { return r.ok ? r.text() : ''; })
          .then(function (html) {
            if (!html) return;
            var doc = new DOMParser().parseFromString(html, 'text/html');
            var nm = doc.getElementById('main');
            var nb = doc.querySelector('meta[name="asrar-built"]');
            if (!nm || !nb) return;
            var y = window.scrollY;
            main.innerHTML = nm.innerHTML;
            built = nb.getAttribute('content') || built;
            meta.setAttribute('content', built);
            window.scrollTo(0, y);
            initHero();
          });
      })
      .catch(function () { /* اتصال ضعيف: تبقى الصفحة كما هي، والمحاولة تتكرر */ })
      .then(function () { busy = false; });
  }
  setInterval(check, every);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) check(); });
  window.addEventListener('online', check);
  setTimeout(check, 20000);
})();

/* شريط «عاجل»: يمشي وحده بدل أن يبقى سطرًا ساكنًا. اللمس يوقفه، ويُستأنف وحده.
   يتحمّل استبدال محتوى #main عند التحديث الحيّ: يعيد الربط حين يتغيّر العنصر. */
(function () {
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var cur = null, w1 = 0, paused = false, idle = 0, rtl = true, last = 0;

  function setup(t) {
    if (t.dataset.mq) return;
    var items = [].slice.call(t.querySelectorAll('a:not(.tk-all)'));
    if (!items.length) return;
    t.dataset.mq = '1';
    var all = t.querySelector('.tk-all');
    var html = items.map(function (a) { return a.outerHTML; }).join('');
    if (all) all.insertAdjacentHTML('beforebegin', html);
    else t.insertAdjacentHTML('beforeend', html);
    w1 = items.reduce(function (s, a) { return s + a.getBoundingClientRect().width; }, 0);
    t.addEventListener('pointerenter', function () { paused = true; });
    t.addEventListener('pointerleave', function () { paused = false; idle = 0; });
    t.addEventListener('pointerdown', function () { paused = true; idle = Date.now(); });
    t.addEventListener('touchstart', function () { paused = true; idle = Date.now(); }, { passive: true });
  }

  function tick(ts) {
    var t = document.querySelector('.tk-track');
    if (t !== cur) {
      cur = t;
      if (t) { rtl = getComputedStyle(t).direction === 'rtl'; w1 = 0; setup(t); }
    }
    if (!last) last = ts;
    var d = Math.min(48, ts - last); last = ts;
    if (t && w1 > 0) {
      if (paused && idle && Date.now() - idle > 5000) { paused = false; idle = 0; }
      if (!paused) {
        if (rtl) { t.scrollLeft -= d * 0.035; if (t.scrollLeft <= -w1) t.scrollLeft += w1; }
        else { t.scrollLeft += d * 0.035; if (t.scrollLeft >= w1) t.scrollLeft -= w1; }
      }
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
})();

/* الوارد الآن: طبقة تحديث لحظي من نقطة خارجية، تُحمّل وحدها ولا تعطّل الصفحة إن غابت */
(function () {
  if (document.getElementById('live-layer')) return;
  var s = document.createElement('script');
  s.id = 'live-layer';
  s.src = '/assets/live.js?v=1';
  s.defer = true;
  (document.head || document.documentElement).appendChild(s);
})();
