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
