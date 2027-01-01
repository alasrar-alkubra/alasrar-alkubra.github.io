# -*- coding: utf-8 -*-
"""صفحة الأسعار: العملات والذهب والفضة (لحظي في المتصفح) والحديد والأسمنت (آخر نشرة معلنة).

قاعدة العرض (main 16 Dec 22:48):
- الذهب والفضة: «السعر العالمي بالجنيه» + سطر يوضح إنه محوَّل بسعر الدولار الرسمي،
  وإن سعر السوق المصري يختلف بالمصنعية والدمغة وهامش التاجر. ممنوع تسميته سعرًا محليًا.
- الحديد والأسمنت: أسعار توريد بتتغير أسبوعيًا/شهريًا، فتُعرض «آخر سعر معلن + تاريخه + مصدره»،
  ومفيش رقم بدون مصدر. لو مفيش نشرة، يظهر «قيد التحديث».
"""
import datetime
import json
import os

METALS_EVERY = 60          # ثانية: الذهب والفضة (المصدر يسمح 6 طلبات/ثانية وكاش 26 ثانية)
FX_EVERY = 15 * 60         # ثانية: الدولار/الجنيه (المصدر يومي)

DISCLAIMER = ('السعر العالمي محوَّل بسعر الدولار الرسمي. سعر السوق المحلي يختلف '
              'بسبب المصنعية والدمغة وهامش التاجر.')

CSS = """
<style>
.pr-wrap{--pr-line:#e6e1d6}
.pr-hero{border-bottom:2px solid var(--line,#e6e1d6);padding:18px 0 10px;margin-bottom:6px}
.pr-hero h1{font-size:30px;margin:0 0 6px}
.pr-hero p{margin:0;color:#666;font-size:15px;line-height:1.7}
.pr-grid{display:grid;grid-template-columns:1fr;gap:18px;margin:18px 0}
@media(min-width:760px){.pr-grid{grid-template-columns:1fr 1fr}}
.pr-card{border:1px solid #e6e1d6;border-radius:14px;padding:14px 14px 6px;background:#fff}
.pr-card h2{font-size:20px;margin:0 0 2px}
.pr-sub{color:#666;font-size:13.5px;line-height:1.65;margin:4px 0 10px}
.pr-stamp{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;color:#666;
  background:#f5f2ea;border-radius:999px;padding:3px 10px;margin-bottom:8px}
.pr-stamp i{width:7px;height:7px;border-radius:50%;background:#2e9e5b;display:inline-block}
.pr-stamp.off i{background:#c23b22}
table.pr-t{width:100%;border-collapse:collapse;font-size:15px}
table.pr-t th,table.pr-t td{padding:9px 6px;border-bottom:1px solid #efeae0;text-align:right}
table.pr-t th{font-size:13px;color:#666;font-weight:600}
table.pr-t td.pr-n{font-variant-numeric:tabular-nums;font-weight:700;white-space:nowrap}
table.pr-t tr:last-child td{border-bottom:0}
.pr-note{font-size:12.5px;color:#7a7267;line-height:1.7;margin:8px 0 12px}
.pr-src{font-size:12.5px;color:#7a7267;margin:6px 0 12px;line-height:1.7}
.pr-src a{color:#8a6d1f}
.pr-pending{background:#f7f4ec;border:1px dashed #d8cfba;border-radius:12px;
  padding:12px;color:#6b6255;font-size:14px;line-height:1.7}
</style>
"""

BODY = """
<div class="pr-wrap">
  <div class="pr-hero">
    <h1>الأسعار</h1>
    <p>العملات والذهب والفضة تُحدَّث تلقائيًا من مصادرها العالمية، والحديد والأسمنت بآخر نشرة معلنة.
       الصفحة لا تحتاج إعادة تحميل: الأرقام تتحرك من نفسها.</p>
  </div>

  <div class="pr-grid">

    <section class="pr-card" id="pr-metals">
      <h2>الذهب — السعر العالمي بالجنيه</h2>
      <p class="pr-sub">__DISCLAIMER__</p>
      <span class="pr-stamp" id="pr-metal-stamp"><i></i><span>جارٍ التحديث…</span></span>
      <table class="pr-t">
        <thead><tr><th>الوحدة</th><th>بالجنيه المصري</th></tr></thead>
        <tbody>
          <tr><td>عيار 24 — جرام</td><td class="pr-n" id="pr-g24">—</td></tr>
          <tr><td>عيار 21 — جرام</td><td class="pr-n" id="pr-g21">—</td></tr>
          <tr><td>عيار 18 — جرام</td><td class="pr-n" id="pr-g18">—</td></tr>
          <tr><td>عيار 14 — جرام</td><td class="pr-n" id="pr-g14">—</td></tr>
          <tr><td>الأونصة (بالدولار)</td><td class="pr-n" id="pr-ozusd">—</td></tr>
          <tr><td>الأونصة (بالجنيه)</td><td class="pr-n" id="pr-ozegp">—</td></tr>
        </tbody>
      </table>
      <p class="pr-note">الحساب: سعر الأونصة العالمي ÷ 31.1035 × سعر الدولار الرسمي × نسبة العيار.</p>
    </section>

    <section class="pr-card" id="pr-silver">
      <h2>الفضة — السعر العالمي بالجنيه</h2>
      <p class="pr-sub">__DISCLAIMER__</p>
      <span class="pr-stamp" id="pr-silver-stamp"><i></i><span>جارٍ التحديث…</span></span>
      <table class="pr-t">
        <thead><tr><th>الوحدة</th><th>بالجنيه المصري</th></tr></thead>
        <tbody>
          <tr><td>جرام 999</td><td class="pr-n" id="pr-s999">—</td></tr>
          <tr><td>جرام 925</td><td class="pr-n" id="pr-s925">—</td></tr>
          <tr><td>الأونصة (بالدولار)</td><td class="pr-n" id="pr-sozusd">—</td></tr>
          <tr><td>الأونصة (بالجنيه)</td><td class="pr-n" id="pr-sozegp">—</td></tr>
        </tbody>
      </table>
    </section>

    <section class="pr-card" id="pr-cur">
      <h2>العملات مقابل الجنيه المصري</h2>
      <p class="pr-sub">سعر مرجعي بين البنوك (سوق بين البنوك)، مش سعر بيع أو شراء بنك بعينه.</p>
      <span class="pr-stamp" id="pr-cur-stamp"><i></i><span>جارٍ التحديث…</span></span>
      <table class="pr-t">
        <thead><tr><th>العملة</th><th>بالجنيه المصري</th></tr></thead>
        <tbody id="pr-cur-body">
          <tr><td>الدولار الأمريكي</td><td class="pr-n" data-c="USD">—</td></tr>
          <tr><td>اليورو</td><td class="pr-n" data-c="EUR">—</td></tr>
          <tr><td>الجنيه الإسترليني</td><td class="pr-n" data-c="GBP">—</td></tr>
          <tr><td>الريال السعودي</td><td class="pr-n" data-c="SAR">—</td></tr>
          <tr><td>الدرهم الإماراتي</td><td class="pr-n" data-c="AED">—</td></tr>
          <tr><td>الدينار الكويتي</td><td class="pr-n" data-c="KWD">—</td></tr>
          <tr><td>الريال القطري</td><td class="pr-n" data-c="QAR">—</td></tr>
          <tr><td>الدينار البحريني</td><td class="pr-n" data-c="BHD">—</td></tr>
          <tr><td>الريال العماني</td><td class="pr-n" data-c="OMR">—</td></tr>
          <tr><td>الدينار الأردني</td><td class="pr-n" data-c="JOD">—</td></tr>
          <tr><td>الليرة التركية</td><td class="pr-n" data-c="TRY">—</td></tr>
          <tr><td>اليوان الصيني</td><td class="pr-n" data-c="CNY">—</td></tr>
        </tbody>
      </table>
      <p class="pr-note">المصدر بيتحدّث مرة في اليوم، فالأرقام دي مرجع يومي مش حركة لحظية.</p>
    </section>

    <section class="pr-card" id="pr-build">
      <h2>الحديد والأسمنت — آخر سعر معلن</h2>
      <p class="pr-sub">أسعار توريد بتتغير أسبوعيًا أو شهريًا، مش لحظيًا — والمعروض هنا آخر رقم
         معلن بتاريخه. أساس كل رقم (متوسط المستهلك أو تسليم أرض المصنع) مكتوب جنبه في الجدول.</p>
      __BUILD_TABLES__
    </section>

  </div>
</div>
<script>
(function(){
  var METALS_EVERY = __METALS_EVERY__, FX_EVERY = __FX_EVERY__;
  var FB = __FALLBACK__;
  var OZ = 31.1035;
  var fx = FB.egp || 0, fxStamp = FB.ts || '';

  function n(v, d){ if(!isFinite(v)) return '—';
    return v.toLocaleString('ar-EG',{minimumFractionDigits:(d||0),maximumFractionDigits:(d||0)}); }
  function stamp(id, txt, ok){
    var el = document.getElementById(id); if(!el) return;
    el.className = 'pr-stamp' + (ok ? '' : ' off');
    el.lastElementChild.textContent = txt;
  }
  function paintMetals(xau, xag, src){
    if(!fx) return;
    var g = xau / OZ * fx;
    document.getElementById('pr-g24').textContent = n(g);
    document.getElementById('pr-g21').textContent = n(g*21/24);
    document.getElementById('pr-g18').textContent = n(g*18/24);
    document.getElementById('pr-g14').textContent = n(g*14/24);
    document.getElementById('pr-ozusd').textContent = n(xau,2) + ' $';
    document.getElementById('pr-ozegp').textContent = n(xau*fx);
    var s = xag / OZ * fx;
    document.getElementById('pr-s999').textContent = n(s);
    document.getElementById('pr-s925').textContent = n(s*0.925);
    document.getElementById('pr-sozusd').textContent = n(xag,2) + ' $';
    document.getElementById('pr-sozegp').textContent = n(xag*fx);
    var t = src || 'الآن';
    stamp('pr-metal-stamp', 'آخر تحديث ' + t, true);
    stamp('pr-silver-stamp', 'آخر تحديث ' + t, true);
  }
  function paintCur(rates, t){
    if(!rates || !rates.EGP) return;
    var base = rates.EGP;
    var cells = document.querySelectorAll('#pr-cur-body td[data-c]');
    for(var i=0;i<cells.length;i++){
      var c = cells[i].getAttribute('data-c'), r = rates[c];
      cells[i].textContent = r ? n(base / r, 2) : '—';
    }
    stamp('pr-cur-stamp', 'آخر تحديث ' + (t || ''), true);
  }
  function paintOffline(){
    paintMetals(FB.xau, FB.xag, FB.ts ? FB.ts + ' (آخر قيمة معروفة)' : '');
    stamp('pr-metal-stamp', 'تعذّر الاتصال بالمصدر — آخر قيمة معروفة ' + (FB.ts||''), false);
    stamp('pr-silver-stamp', 'تعذّر الاتصال بالمصدر — آخر قيمة معروفة ' + (FB.ts||''), false);
  }
  function get(u){ return fetch(u, {cache:'no-store'}).then(function(r){
    if(!r.ok) throw new Error('http ' + r.status); return r.json(); }); }

  function metals(){
    // gold-api بيرفض أي query string ويعتبرها رمز غلط («Symbol not found») — الكاش بلاستر هنا بيكسر الطلب
    Promise.all([get('https://api.gold-api.com/price/XAU'),
                 get('https://api.gold-api.com/price/XAG')])
      .then(function(a){
        var ts = (a[0].updatedAt || '').slice(11,16);
        paintMetals(a[0].price, a[1].price, ts ? ts + ' UTC' : '');
      })
      .catch(function(){ paintOffline(); });
  }
  function currencies(){
    get('https://open.er-api.com/v6/latest/USD?t=' + Date.now()).then(function(d){
      if(!d || !d.rates) throw new Error('no rates');
      var egp = d.rates.EGP;
      if(egp){ fx = egp; fxStamp = d.time_last_update_utc || ''; }
      paintCur(d.rates, (d.time_last_update_utc || '').slice(0,16));
      if(!document.getElementById('pr-g24').textContent.match(/[0-9٠-٩]/)) paintMetals(FB.xau, FB.xag, FB.ts);
    }).catch(function(){
      stamp('pr-cur-stamp', 'تعذّر الاتصال بمصدر العملات — الأرقام محجوبة لحد ما يرجع', false);
    });
  }
  currencies();
  metals();
  setInterval(metals, METALS_EVERY * 1000);
  setInterval(currencies, FX_EVERY * 1000);
})();
</script>
"""


def _load_build(ROOT):
    try:
        with open(os.path.join(ROOT, 'content/prices-build.json'), encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return {}


def _fetch_live(now, timeout=8):
    """جلب وقت البناء (main 19/12 09:50): الأرقام المحقونة في HTML لازم تكون
    من قراءة وقت البناء نفسه. لو الجلب فشل نرجّع {} ونكتب «تعذر التحديث»،
    مش أرقام قديمة من ملف fallback."""
    import urllib.request as _u
    out = {}
    try:
        # (main 1/1 15:38) وقت السعر مش وقت البناء: كل مصدر بيقول آخر تحديث ليه،
        # والشريط بياخد الأقدم — الشريط بقدر أقدم رقم فيه مش بأحدث رقم.
        _stamps = []
        for _k, _url in (('xau', 'https://api.gold-api.com/price/XAU'),
                         ('xag', 'https://api.gold-api.com/price/XAG')):
            with _u.urlopen(_url, timeout=timeout) as _r:
                _d = json.load(_r)
                out[_k] = float(_d.get('price') or 0)
                _t = _d.get('updated_at') or _d.get('updatedAt') or _d.get('timestamp')
                if _t:
                    _stamps.append(str(_t))
        with _u.urlopen('https://open.er-api.com/v6/latest/USD', timeout=timeout) as _r:
            _d = json.load(_r)
            _rates = _d.get('rates') or {}
            out['egp'] = float(_rates.get('EGP') or 0)
            if _d.get('time_last_update_unix'):
                try:
                    _stamps.append(datetime.datetime.fromtimestamp(
                        int(_d['time_last_update_unix']), datetime.timezone.utc).isoformat())
                except Exception:
                    pass
            # جدول العملات كامل (main 20/12 10:21): من غيره الصفحة بتفضل فيها شرطات
            # لكل عملة غير الدولار لما الجلب يفشل.
            out['rates'] = dict((c, float(_rates.get(c) or 0)) for c in CCY_CODES)
    except Exception:
        return {}
    if not (out.get('xau') and out.get('xag') and out.get('egp')):
        return {}
    out['ts'] = now.isoformat() if hasattr(now, 'isoformat') else str(now)
    _parsed = []
    for _x in _stamps:
        try:
            _p = datetime.datetime.fromisoformat(str(_x).replace('Z', '+00:00'))
            if _p.tzinfo is None:
                _p = _p.replace(tzinfo=datetime.timezone.utc)
            _parsed.append(_p)
        except ValueError:
            continue
    if _parsed:
        out['src_ts'] = min(_parsed).isoformat()
    out['live'] = True
    return out


def _load_fallback(ROOT):
    # آخر قراءة ناجحة من البناء السابق أولًا (بتتكتب في docs وتتكومّت مع الموقع)،
    # وبعدها الملف الثابت في content.
    for _p in (os.path.join(ROOT, 'docs/prices-last.json'),
               os.path.join(ROOT, 'content/prices-fallback.json')):
        try:
            with open(_p, encoding='utf-8') as fh:
                _d = json.load(fh)
            if _d:
                return _d
        except Exception:
            continue
    return {}


CCY_CODES = ('USD', 'EUR', 'GBP', 'SAR', 'AED', 'KWD', 'QAR', 'BHD', 'OMR', 'JOD', 'TRY', 'CNY')


def _ar_num(v, d=0):
    try:
        s = ('%.' + str(d) + 'f') % float(v)
    except Exception:
        return '—'
    whole, _, frac = s.partition('.')
    whole = '{:,}'.format(int(whole)).replace(',', '٬')
    return whole + ('٫' + frac if frac else '')


def _table(rows, name_col, price_col):
    out = ['<table class="pr-t"><thead><tr><th>%s</th><th>%s</th></tr></thead><tbody>'
           % (name_col, price_col)]
    for r in rows:
        out.append('<tr><td>%s</td><td class="pr-n">%s</td></tr>'
                   % (r.get('name') or '', _ar_num(r.get('price'))))
    out.append('</tbody></table>')
    return ''.join(out)


def build_tables(ROOT):
    d = _load_build(ROOT)
    iron = d.get('iron') or []
    cement = d.get('cement') or []
    out = []
    if iron:
        out.append('<h3 style="font-size:16px;margin:14px 0 6px">الحديد</h3>')
        out.append(_table(iron, 'المنتج', 'جنيه / طن'))
    if cement:
        out.append('<h3 style="font-size:16px;margin:16px 0 6px">الأسمنت</h3>')
        out.append(_table(cement, 'النوع', 'جنيه / طن'))
    if not iron and not cement:
        out.append('<div class="pr-pending">قيد التحديث — لسه مفيش نشرة أسعار معلنة مربوطة بالصفحة. '
                   'مش بنعرض رقم من غير مصدر.</div>')
    note = d.get('note')
    if note:
        out.append('<p class="pr-note">%s</p>' % note)
    if d.get('as_of') or d.get('source'):
        src = d.get('source') or ''
        url = d.get('source_url') or ''
        asof = d.get('as_of') or ''
        line = 'آخر نشرة معلنة: %s' % asof if asof else ''
        if src:
            line += (' — ' if line else '') + ('<a href="%s" rel="nofollow noopener">%s</a>' % (url, src)
                                               if url else src)
        out.append('<p class="pr-src">%s</p>' % line)
    return ''.join(out)


def _ssr_fill(html, fb, now):
    """يحقن آخر قراءة معروفة في خلايا HTML نفسها (main 19/12 09:28): الزائر
    اللي الجافاسكريبت مقفول عنده أو الـAPI واقع يشوف رقم، مش شرطة."""
    try:
        oz = 31.1035
        xau = float(fb.get('xau') or 0)
        xag = float(fb.get('xag') or 0)
        egp = float(fb.get('egp') or 0)
        if not (xau and egp):
            for _sid in ('pr-metal-stamp', 'pr-silver-stamp', 'pr-cur-stamp'):
                html = html.replace(
                    '<span class="pr-stamp" id="%s"><i></i><span>جارٍ التحديث…</span></span>' % _sid,
                    '<span class="pr-stamp off" id="%s"><i></i><span>' % _sid
                    + 'تعذر التحديث دلوقتي — الأرقام هتظهر أول ما المصدر يرد</span></span>')
            return html
        g24 = xau / oz * egp
        vals = {
            'pr-g24': _ar_num(g24, 0), 'pr-g21': _ar_num(g24 * 21 / 24.0, 0),
            'pr-g18': _ar_num(g24 * 18 / 24.0, 0), 'pr-g14': _ar_num(g24 * 14 / 24.0, 0),
            'pr-ozusd': _ar_num(xau, 2), 'pr-ozegp': _ar_num(xau * egp, 0),
            'pr-s999': _ar_num(xag / oz * egp, 0), 'pr-s925': _ar_num(xag / oz * egp * 0.925, 0),
            'pr-sozusd': _ar_num(xag, 2), 'pr-sozegp': _ar_num(xag * egp, 0),
        }
        for _id, _v in vals.items():
            html = html.replace('id="%s">—<' % _id, 'id="%s">%s<' % (_id, _v))
        _rates = fb.get('rates') or {}
        for _c in CCY_CODES:
            _r = float(_rates.get(_c) or 0)
            if _c == 'USD':
                _v = egp
            elif _r:
                _v = egp / _r
            else:
                continue
            html = html.replace('data-c="%s">—<' % _c, 'data-c="%s">%s<' % (_c, _ar_num(_v, 2)))
        _tr = lambda s: str(s).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))
        _ts_ar = ''
        try:
            import datetime as _dt
            _d = _dt.datetime.fromisoformat(str(fb.get('ts') or '').replace('Z', '+00:00'))
            if _d.tzinfo is not None:
                _d = _d.astimezone(_dt.timezone(_dt.timedelta(hours=2)))
            _months = ('يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو',
                       'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر')
            _h = _d.hour % 12 or 12
            _ts_ar = '%s %s %s — %s:%s %s' % (_tr(_d.day), _months[_d.month - 1], _tr(_d.year),
                                              _tr(_h), _tr(('0%d' % _d.minute)[-2:]),
                                              'ص' if _d.hour < 12 else 'م')
        except Exception:
            _ts_ar = ''
        _stale = bool(fb.get('stale'))
        _line = ('آخر قراءة محفوظة: %s — الأرقام دي من آخر تحديث ناجح، والصفحة بتحدّثها لحظيًا' % _ts_ar
                 if (_ts_ar and _stale) else
                 ('آخر تحديث: %s — الأرقام دي محسوبة وقت البناء والصفحة بتحدّثها لحظيًا' % _ts_ar
                  if _ts_ar else 'تعذر التحديث دلوقتي — الأرقام هتظهر أول ما المصدر يرد'))
        # نفس الختم لكل بلوك: رقم مطبوع جنبه «جارٍ التحديث» بيبان تناقض (main 19/12 10:36)
        for _sid in ('pr-metal-stamp', 'pr-silver-stamp', 'pr-cur-stamp'):
            html = html.replace(
                '<span class="pr-stamp" id="%s"><i></i><span>جارٍ التحديث…</span></span>' % _sid,
                '<span class="pr-stamp" id="%s"><i></i><span>%s</span></span>' % (_sid, _line))
        return html
    except Exception:
        return html


def write_prices(write, R, NOW, ROOT, sections):
    fb = _fetch_live(NOW)
    if fb and not fb.get('stale'):
        try:
            # آخر قراءة ناجحة تتحفظ مع الموقع نفسه، فالبناء الجاي يلاقيها لو الجلب فشل
            write('prices-last.json', json.dumps(fb, ensure_ascii=False))
        except Exception:
            pass
    if not fb:
        # الجلب فشل وقت البناء: نكتب آخر قراءة محفوظة بوقتها (main 20/12 10:18).
        # صفحة أسعار مفيهاش أرقام بتضرب فهرستها، والزائر بيشوف شرطات.
        fb = _load_fallback(ROOT)
        if fb:
            fb['stale'] = True
    body = (CSS + BODY.replace('__DISCLAIMER__', DISCLAIMER)
            .replace('__BUILD_TABLES__', build_tables(ROOT))
            .replace('__METALS_EVERY__', str(METALS_EVERY))
            .replace('__FX_EVERY__', str(FX_EVERY))
            .replace('__FALLBACK__', json.dumps(fb, ensure_ascii=False)))
    body = _ssr_fill(body, fb, NOW)
    # (main 1/1 15:38) ساعة الصفحة = ساعة السعر. لو المصدر مالوش وقت، العمر بالكلام.
    _pg_now = NOW
    _age_line = ''
    _src_ts = (fb or {}).get('src_ts')
    if _src_ts:
        try:
            _pt = datetime.datetime.fromisoformat(str(_src_ts).replace('Z', '+00:00'))
            if _pt.tzinfo is None:
                _pt = _pt.replace(tzinfo=datetime.timezone.utc)
            _pt = _pt.astimezone(NOW.tzinfo) if getattr(NOW, 'tzinfo', None) else _pt
            if _pt > NOW:
                _pt = NOW          # مصدر بيتقدّم على وقت البناء: بنقفل على البناء
            _pg_now = _pt
            _mins = max(0, int((NOW - _pt).total_seconds() // 60))
            if _mins >= 60:
                _age_line = ('<p class="pr-src">آخر تحديث للسعر قبل %d ساعة و%d دقيقة — '
                             'الأرقام دي وقتها مش وقت الصفحة.</p>'
                             % (_mins // 60, _mins % 60))
            elif _mins >= 5:
                _age_line = ('<p class="pr-src">آخر تحديث للسعر قبل %d دقيقة.</p>' % _mins)
        except Exception:
            _pg_now = NOW
    else:
        _age_line = ('<p class="pr-src">المصدر مش بيقول وقت تحديث — الأرقام آخر قراءة '
                     'وقت البناء، والصفحة بتقول كده بدل ما تدّعي وقت مش موجود.</p>')
    if _age_line:
        body = body + _age_line
    write('prices/index.html', R.page(
        'الأسعار — العملات والذهب والفضة والحديد والأسمنت',
        'أسعار العملات والذهب والفضة (السعر العالمي بالجنيه) والحديد والأسمنت بآخر نشرة معلنة.',
        '/prices/', body, _pg_now, sections, 'prices'))
