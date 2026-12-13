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

(function () {
  var track = document.querySelector('[data-hero]');
  if (!track) return;
  var dots = Array.prototype.slice.call(document.querySelectorAll('.hero-dots button'));
  function mark(i) { dots.forEach(function (d, n) { d.classList.toggle('on', n === i); }); }
  dots.forEach(function (d) {
    d.addEventListener('click', function () {
      var i = parseInt(d.getAttribute('data-i'), 10) || 0;
      track.scrollTo({ left: track.clientWidth * i * (document.dir === 'rtl' ? -1 : 1), behavior: 'smooth' });
      mark(i);
    });
  });
  track.addEventListener('scroll', function () {
    var i = Math.round(Math.abs(track.scrollLeft) / track.clientWidth);
    mark(i);
  }, { passive: true });
})();

/* الدرج */
(function () {
  var d = document.getElementById('drawer');
  if (!d) return;
  var btn = document.querySelector('[data-menu]');
  function open() { d.hidden = false; if (btn) btn.setAttribute('aria-expanded', 'true'); }
  function close() { d.hidden = true; if (btn) btn.setAttribute('aria-expanded', 'false'); }
  if (btn) btn.addEventListener('click', function () { d.hidden ? open() : close(); });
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
  fetch('/assets/search-index.json').then(function (r) { return r.json(); }).then(function (j) { idx = j; });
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
