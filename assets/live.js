/* الأسرار — الوارد الآن.
   طبقة صغيرة فوق الصفحة الأولى: تسأل نقطة واحدة عن العناوين التي وصلت بعد آخر بناء،
   فتعرضها في شريط «وارد الآن» وفي شريط العاجل بلا إعادة تحميل وبلا بناء جديد.
   القاعدة: الصفحة المبنية هي الأرض، وهذه الطبقة لا تمسح شيئًا أبدًا. إن تأخرت النقطة
   أو سقطت أو جاءت فارغة، تبقى الصفحة كما هي بالضبط. */
(function () {
  var LIVE = 'https://alasrar-live-wire.ft0t60.workers.dev/wire';
  if (location.pathname !== '/' && location.pathname !== '/index.html') return;
  if (typeof fetch !== 'function') return;
  var main = document.getElementById('main');
  if (!main) return;
  var ticker = main.querySelector('.ticker .tk-track');
  var built = document.querySelector('meta[name="asrar-built"]');
  var builtAt = built ? Date.parse(built.getAttribute('content') || '') : NaN;
  if (!isFinite(builtAt)) builtAt = 0;

  var MAX_BAND = 6, MAX_TICKER = 4, TIMEOUT = 7000;
  /* على الهاتف: الشريط ثلاثة صفوف، وبطاقة واحدة في الشبكة، حتى لا يزاح الخبر الرئيسي */
  function narrow() { return (window.innerWidth || 1024) <= 560; }
  var shown = [];        // ما عرضناه من النقطة الآن
  var band = null;
  var busy = false, dead = false, fails = 0;

  /* الأرقام العربية كما في الموقع */
  var AR = ['٠', '١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩'];
  function ar(n) { return String(n).replace(/\d/g, function (d) { return AR[+d]; }); }

  /* الوقت بتوقيت القاهرة، بصيغة ١٢ ساعة، من الجهاز لا من وقت البناء */
  function clock(ms) {
    try {
      var p = {};
      new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Africa/Cairo', hour12: false, hour: '2-digit', minute: '2-digit'
      }).formatToParts(new Date(ms)).forEach(function (x) { p[x.type] = x.value; });
      var h24 = parseInt(p.hour, 10) % 24, h = h24 % 12;
      if (h === 0) h = 12;
      return ar(h) + ':' + ar(p.minute) + ' ' + (h24 < 12 ? 'ص' : 'م');
    } catch (e) {
      var d = new Date(ms);
      return ar(d.getHours()) + ':' + ar(('0' + d.getMinutes()).slice(-2));
    }
  }

  /* مفتاح المقارنة: العنوان نفسه بلا تشكيل ولا علامات، حتى لا يتكرر الخبر */
  function key(s) {
    return String(s || '').replace(/[\u064B-\u0652\u0640]/g, '')
      .replace(/[^\u0621-\u064A0-9A-Za-z]+/g, '').slice(0, 70);
  }

  /* ما هو معروض في الصفحة المبنية الآن: لا نعرضه مرة ثانية كوارد */
  function onPage() {
    var set = {};
    var nodes = main.querySelectorAll('.tk-track a, .tc__h, .tc__h a, h1 a, h2 a, h3 a, .hero-media');
    for (var i = 0; i < nodes.length; i++) {
      var t = nodes[i].getAttribute('title') || nodes[i].textContent || '';
      var k = key(t);
      if (k) set[k] = 1;
    }
    return set;
  }

  function style() {
    if (document.getElementById('live-style')) return;
    var css = '' +
      '.liveband{background:#fff;border-bottom:1px solid var(--line2);border-top:1px solid var(--line);}' +
      '.liveband-in{display:flex;align-items:stretch;gap:0;overflow:hidden}' +
      '.liveband .lb-tag{flex:none;display:flex;align-items:center;gap:6px;padding:0 12px;background:var(--accent-wash);' +
      'color:var(--accent);font-weight:700;font-size:10.5px;letter-spacing:.02em}' +
      '.liveband .lb-dot{width:6px;height:6px;border-radius:50%;background:#c0392b;display:inline-block;' +
      'animation:lbpulse 2s ease-in-out infinite}' +
      '@keyframes lbpulse{0%,100%{opacity:1}50%{opacity:.25}}' +
      '.liveband ul{list-style:none;margin:0;padding:8px 0;flex:1;min-width:0}' +
      '.liveband li{display:flex;align-items:baseline;gap:8px;padding:2px 12px;font-size:13.5px;line-height:1.6}' +
      '.liveband li a{color:var(--ink);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
      '.liveband li a:hover{color:var(--accent)}' +
      '.liveband time{color:var(--ink3);font-size:11px;font-weight:600;font-variant-numeric:tabular-nums;flex:none}' +
      '.liveband .lb-src{color:var(--ink3);font-size:10.5px;flex:none}' +
      '.liveband .lb-new{color:#c0392b;font-size:10px;font-weight:700;flex:none}' +
      '.tk-track a.live-now{color:#fff}' +
      '@media (max-width:560px){.liveband li{font-size:12.5px}.liveband .lb-src{display:none}.liveband li:nth-child(n+4){display:none}.live-card .pimg--none{aspect-ratio:auto!important;height:112px}.live-card h3{font-size:17px;line-height:26px}}';
    var st = document.createElement('style');
    st.id = 'live-style';
    st.textContent = css;
    (document.head || document.documentElement).appendChild(st);
  }


  /* بطاقات الوارد: تُدرج في أول شبكة في الصفحة وفي شبكة القسم المطابق،
     بنفس ترميز بطاقات الموقع، بلا صورة (لا ننسخ صور غيرنا) وباسم المصدر ووقته. */
  var SEC_AR = {misr:'مصر', arabi:'عربي', alami:'عالمي', iqtisad:'اقتصاد', siyasa:'سياسة',
    riyada:'رياضة', teknologia:'تكنولوجيا', sihha:'صحة', tarikh:'تاريخ وجغرافيا',
    mohafazat:'محافظات', hawadeth:'حوادث', fan:'فن', akhbar:'أحدث الأخبار'};

  function cardEl(it, grid) {
    var square = !/pgrid--2/.test(grid.className);
    var a = document.createElement('a');
    a.href = it.url;
    a.target = '_blank';
    a.rel = 'noopener nofollow';
    var img = document.createElement('span');
    img.className = 'pimg ' + (square ? 'pimg--sq' : 'pimg--16x9') + ' pimg--none';
    var inner = document.createElement('span');
    inner.className = 'pimg-c';
    var lg = document.createElement('img');
    lg.className = 'pimg-c-m';
    lg.src = '/assets/10-al-asrar-logo-phone-3x.png';
    lg.alt = '';
    lg.width = 54; lg.height = 26;
    var lab = document.createElement('span');
    lab.className = 'pimg-c-s';
    lab.textContent = 'وارد الآن';
    inner.appendChild(lg);
    inner.appendChild(lab);
    img.appendChild(inner);
    var txt = document.createElement('div');
    txt.className = 'ptxt';
    var h = document.createElement('h3');
    h.textContent = it.title;
    var meta = document.createElement('div');
    meta.className = 'pmeta';
    var chip = document.createElement('span');
    chip.className = 'pchip';
    chip.textContent = it.source;
    var t = document.createElement('time');
    t.setAttribute('datetime', it.dt);
    t.textContent = clock(Date.parse(it.dt));
    meta.appendChild(chip);
    meta.appendChild(t);
    txt.appendChild(h);
    txt.appendChild(meta);
    a.appendChild(img);
    a.appendChild(txt);
    var art = document.createElement('article');
    art.className = (grid.querySelector('.pcarditem') ? 'pcarditem' : 'pitem') + ' live-card';
    art.setAttribute('data-live', '1');
    art.appendChild(a);
    return art;
  }

  function clearCards() {
    var old = main.querySelectorAll('[data-live="1"]');
    for (var i = old.length - 1; i >= 0; i--) {
      if (old[i].parentNode) old[i].parentNode.removeChild(old[i]);
    }
  }

  function cards(items) {
    clearCards();
    if (!items.length) return;
    var grids = main.querySelectorAll('.pgrid');
    if (!grids.length) return;
    var front = grids[0], inFront = 0;
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      var name = SEC_AR[it.section];
      var target = null;
      if (name) {
        for (var g = 0; g < grids.length; g++) {
          var band = grids[g].closest ? grids[g].closest('section') : null;
          if (!band) continue;
          var chip = band.querySelector('.pchip');
          if (!chip || chip.textContent.trim() !== name) continue;
          if (band.querySelector('[data-live="1"]')) { target = null; break; }
          target = grids[g];
          break;
        }
      }
      if (target) { target.insertBefore(cardEl(it, target), target.firstChild); continue; }
      /* قسمه لا شبكة له في هذه الصفحة، أو بلا قسم: أول شبكة، وبطاقتان على الأكثر */
      if (inFront < (narrow() ? 1 : 2)) { front.insertBefore(cardEl(it, front), front.firstChild); inFront++; }
    }
  }

  function paint(items) {
    if (!items.length) { if (band) { band.parentNode.removeChild(band); band = null; } return; }
    style();
    if (!band) {
      band = document.createElement('div');
      band.className = 'liveband';
      band.setAttribute('aria-label', 'وارد الآن');
      var anchor = ticker && ticker.parentNode ? ticker.parentNode : null;
      if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(band, anchor.nextSibling);
      else main.insertBefore(band, main.firstChild);
    }
    var html = '<div class="liveband-in"><span class="lb-tag"><span class="lb-dot"></span>وارد الآن</span><ul>';
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      html += '<li><time datetime="' + it.dt + '">' + clock(Date.parse(it.dt)) + '</time>' +
        '<a href="' + it.url.replace(/"/g, '&quot;') + '" target="_blank" rel="noopener nofollow">' +
        it.title.replace(/</g, '&lt;').replace(/>/g, '&gt;') + '</a>' +
        '<span class="lb-src">' + it.source + '</span></li>';
    }
    html += '</ul></div>';
    band.innerHTML = html;
  }

  function pushTicker(items) {
    if (!ticker) return;
    var old = ticker.querySelectorAll('a.live-now');
    for (var i = old.length - 1; i >= 0; i--) {
      if (old[i].parentNode) old[i].parentNode.removeChild(old[i]);
    }
    var frag = document.createDocumentFragment();
    for (var j = 0; j < items.length; j++) {
      var a = document.createElement('a');
      a.className = 'live-now';
      a.href = items[j].url;
      a.target = '_blank';
      a.rel = 'noopener nofollow';
      var t = document.createElement('time');
      t.textContent = clock(Date.parse(items[j].dt));
      a.appendChild(t);
      a.appendChild(document.createTextNode(items[j].title));
      var sep = document.createElement('span');
      sep.className = 'tk-sep';
      sep.textContent = '•';
      frag.appendChild(a);
      frag.appendChild(sep);
    }
    ticker.insertBefore(frag, ticker.firstChild);
  }

  function check() {
    if (busy || dead || document.hidden || navigator.onLine === false) return;
    busy = true;
    var ctl = typeof AbortController === 'function' ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, TIMEOUT);
    fetch(LIVE + '?t=' + Date.now(), {
      cache: 'no-store', mode: 'cors', signal: ctl ? ctl.signal : undefined
    }).then(function (r) {
      return r.ok ? r.json() : null;
    }).then(function (data) {
      clearTimeout(timer);
      fails = 0;
      if (!data || !data.items || !data.items.length) { paint([]); clearCards(); return; }
      var seen = onPage(), all = [], used = {};
      for (var i = 0; i < data.items.length; i++) {
        var it = data.items[i];
        var k = key(it.title);
        var t = Date.parse(it.dt);
        if (!k || !isFinite(t) || seen[k] || used[k]) continue;
        if (t <= builtAt) continue;          // البناء غطّاه: يظهر من الصفحة لا من هنا
        used[k] = 1;
        all.push(it);
        if (all.length >= 12) break;
      }
      var bandMax = narrow() ? 3 : MAX_BAND;
      var out = all.slice(0, bandMax);
      shown = out;
      paint(out);
      pushTicker(out.slice(0, MAX_TICKER));
      /* الخبر الذي في الشريط لا يتكرر بطاقةً: كل خبر في مكان واحد */
      cards(all.slice(bandMax));
    }).catch(function () {
      clearTimeout(timer);
      fails += 1;
      /* النقطة سقطت: نُبقي ما ظهر، ونقلّل المحاولات بدل أن نضربها كل دقيقة */
      if (fails >= 3) { if (band) { band.parentNode.removeChild(band); band = null; } clearCards(); }
    }).then(function () { busy = false; });
  }

  setInterval(check, 60000);
  setTimeout(check, 3000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) check(); });
  window.addEventListener('online', check);
})();
