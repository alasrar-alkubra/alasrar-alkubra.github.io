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
