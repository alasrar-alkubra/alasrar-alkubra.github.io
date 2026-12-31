"""طبقة العرض: توليد صفحات HTML ثابتة، بلا أي مكتبة واجهة."""
import html, datetime, re, json, os, sys
from urllib.parse import quote as _q
from data import ar, clock, day, rel, iso, when, YT_URL

# ===== شريط مواقيت الصلاة والطقس (main 20/12 13:02) =====
# القيم بتتحقن في HTML وقت البناء؛ الجافاسكريبت بيصحّحها بعد التحميل.
# لو الجلب فشل: آخر قراءة محفوظة بوقتها، مش شرطة.
_PW = {'state': {}, 'tried': False}
_PW_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'docs', 'prayer-weather.json')
_PW_CITY = {'name': 'القاهرة', 'lat': 30.0444, 'lon': 31.2357}
_PW_NAMES = [('Fajr', 'الفجر'), ('Sunrise', 'الشروق'), ('Dhuhr', 'الظهر'),
             ('Asr', 'العصر'), ('Maghrib', 'المغرب'), ('Isha', 'العشاء')]


def _pw_now():
    """توقيت القاهرة: سيرفر البناء بيشتغل بـUTC، فالحساب لازم يكون بتوقيت المدينة (main 20/12 13:09)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo('Africa/Cairo'))
    except Exception:
        return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2)))


def _pw_ar(v):
    return str(v).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))


def _pw_get(url, timeout=8):
    import urllib.request
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (alasrar-build)'})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8'))


_PW_WORDS = ('طقس', 'الأرصاد', 'الحرارة', 'العظمى', 'الصغرى')


def _ar2en(v):
    return str(v).translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789'))


def _pw_official(now):
    """عظمى/صغرى القاهرة من خبر الطقس المنشور النهاردة من بيان الأرصاد (main 26/12 08:34).
    مفيش خبر رسمي = مفيش رقمين. ممنوع نحط أرقام موديل عالمي جنب خبر رسمي."""
    import glob as _glob
    import time as _time
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'news')
    today = now.date().isoformat()
    found = []
    try:
        for f in _glob.glob(os.path.join(root, '*', 'index.html')):
            try:
                if os.path.getmtime(f) < _time.time() - 48 * 3600:
                    continue
                t = open(f, encoding='utf-8', errors='ignore').read()
            except Exception:
                continue
            m = re.search(r'<time datetime="([^"]+)"', t)
            if not m or not m.group(1).startswith(today):
                continue
            h1 = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S)
            head = re.sub(r'<[^>]+>', ' ', h1.group(1)) if h1 else ''
            if not any(x in head for x in _PW_WORDS):
                continue
            body = _ar2en(re.sub(r'<[^>]+>', ' ', re.sub(r'(?s)<(script|style).*?</\1>', ' ', t)))
            body = re.sub(r'\s+', ' ', body)
            hi = _pw_pick(body, r'(?:العظمى|الحرارة العظمى)')
            lo = _pw_pick(body, r'(?:الصغرى|الحرارة الصغرى)')
            if hi is not None or lo is not None:
                found.append({'high': hi, 'low': lo, 'slug': f.split(os.sep)[-2]})
    except Exception as exc:
        print('official weather read failed: %r' % (exc,), file=sys.stderr)
        return None
    if not found:
        return None
    found.sort(key=lambda r: r['slug'])
    return found[0]


def _pw_pick(text, label):
    """أول رقم (أو مدى) بعد كلمة العظمى/الصغرى في سياق القاهرة."""
    best = None
    for m in re.finditer(label + r'[^0-9]{0,70}?(\d{1,2})(?:\s*(?:و|إلى|-|–)\s*(\d{1,2}))?\s*درج(?:ة|ات|ةً)', text):
        win = text[max(0, m.start() - 60):m.end()]
        near = ('القاهرة' in win)
        vals = [int(g) for g in m.groups() if g]
        if not vals:
            continue
        cand = (0 if near else 1, -m.start(), vals)
        if best is None or cand[:2] < best[:2]:
            best = cand
    if not best:
        return None
    vals = best[2]
    if 'العظمى' in label:
        return max(vals)
    return min(vals)


def _pw_fetch(now):
    out = {'city': _PW_CITY['name'], 'date': now.date().isoformat(),
           'fetched_at': now.strftime('%Y-%m-%dT%H:%M'), 'prayers': {}, 'weather': {}}
    try:
        a = _pw_get('https://api.aladhan.com/v1/timings/%s?latitude=%s&longitude=%s&method=5'
                    % (now.strftime('%d-%m-%Y'), _PW_CITY['lat'], _PW_CITY['lon']))
        t = (a.get('data') or {}).get('timings') or {}
        for key, name in _PW_NAMES:
            v = str(t.get(key) or '')[:5]
            if v:
                out['prayers'][key] = {'name': name, 'time': v}
    except Exception as exc:
        out['prayer_error'] = str(exc)[:80]
    try:
        w = _pw_get('https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s'
                    '&current=temperature_2m&daily=temperature_2m_max,temperature_2m_min'
                    '&timezone=Africa%%2FCairo&forecast_days=1'
                    % (_PW_CITY['lat'], _PW_CITY['lon']))
        cur = (w.get('current') or {}).get('temperature_2m')
        if cur is not None:
            ww = {'now': round(float(cur)), 'high': None, 'low': None}
            off = _pw_official(now)
            if off and (off.get('high') is not None or off.get('low') is not None):
                ww['high'] = off.get('high')
                ww['low'] = off.get('low')
                ww['source'] = 'bulletin'
                ww['src_slug'] = off.get('slug') or ''
            else:
                ww['estimate'] = True
            out['weather'] = ww
    except Exception as exc:
        out['weather_error'] = str(exc)[:80]
    return out


def _pw_refresh():
    """مرة واحدة في أول صفحة: جلب، ولو فشل نكمّل من آخر قراءة محفوظة."""
    if _PW['tried']:
        return _PW['state']
    _PW['tried'] = True
    now = _pw_now()
    fresh = _pw_fetch(now)
    last = {}
    try:
        last = json.load(open(_PW_DATA, encoding='utf-8'))
    except Exception:
        last = {}
    for k in ('prayers', 'weather'):
        if not fresh.get(k) and last.get(k):
            fresh[k] = last[k]
            fresh[k + '_from'] = last.get('fetched_at') or ''
            if not fresh.get('fetched_at'):
                fresh['fetched_at'] = last.get('fetched_at') or ''
    _PW['state'] = fresh
    if fresh.get('prayers') and fresh.get('weather'):
        try:
            os.makedirs(os.path.dirname(_PW_DATA), exist_ok=True)
            with open(_PW_DATA + '.tmp', 'w', encoding='utf-8') as fh:
                fh.write(json.dumps(fresh, ensure_ascii=False))
            os.replace(_PW_DATA + '.tmp', _PW_DATA)
        except Exception as exc:
            print('prayer/weather save failed: %r' % (exc,), file=sys.stderr)
    return fresh


def _pw_seq(now):
    """مواقيت النهاردة وبكرة كطوابع (وقت، اسم، ساعة:دقيقة) — القائمة ثابتة طول اليوم،
    والمتصفح بيختار اللي جاي ويحسب الباقي (main 31/12 08:40)."""
    seq = []
    for key, name in _PW_NAMES:
        if key == 'Sunrise':
            continue
        t = ((_PW['state'].get('prayers') or {}).get(key) or {}).get('time') or ''
        if ':' not in t:
            continue
        try:
            hh, mm = [int(x) for x in t.split(':')[:2]]
        except ValueError:
            continue
        for _d in (0, 1):
            when = (now + datetime.timedelta(days=_d)).replace(
                hour=hh, minute=mm, second=0, microsecond=0)
            seq.append((when, name, t))
    seq.sort()
    return seq


def _pw_next(now):
    # النص اللي بيطلع من السيرفر فضل زي ما هو (fallback لو الجافاسكريبت ماشتغلش)،
    # والطوابع جنبه في data-pw عشان المتصفح يعدّل الباقي كل دقيقة.
    seq = _pw_seq(now)
    if not seq:
        return ''
    _future = [x for x in seq if x[0] > now] or seq
    best = _future[0]
    # (main 31/12 08:40) النص اللي السيرفر بيطبعه ممنوع يعتمد على ساعة البناء،
    # وإلا كل صفحة بتتغيّر كل بناء. اللي بيطلع: اسم الصلاة ووقتها بالساعة — ثابت طول
    # اليوم. العدّاد نفسه بيتحسب في المتصفح من data-pw.
    data = json.dumps([[n, int(w.timestamp())] for w, n, _t in seq], ensure_ascii=False,
                      separators=(',', ':'))
    data = data.replace('&', '&amp;').replace('<', '&lt;').replace("'", '&#39;')
    return ("<span class=\"pwb-next\" data-pw='%s'>%s %s</span>"
            % (data, best[1], _pw_ar(best[2])))


def _pw_bar():
    """شريط نصي بحدود بس، من غير صور."""
    try:
        st = _pw_refresh()
    except Exception:
        return ''
    p = st.get('prayers') or {}
    w = st.get('weather') or {}
    if not p and not w:
        return ''
    now = _pw_now()
    css = ('<style>.pwb{border-top:1px solid #e6e6e6;border-bottom:1px solid #e6e6e6;'
           'background:#fafafa;font-size:13px;line-height:1.9;color:#333}'
           '.pwb-in{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;'
           'padding:6px 0;justify-content:center}.pwb-grp{font-weight:700;color:#111}'
           '.pwb-i{white-space:nowrap}.pwb-i b{font-weight:700}'
           '.pwb-next{background:#101a24;color:#fff;border-radius:10px;padding:1px 8px;white-space:nowrap}'
           '.pwb-w .pwb-mm{font-weight:400;color:#555;margin-inline-start:6px}'
           '.pwb-src{font-size:11px;color:#888;margin-inline-start:5px}'
           '.pwb-est{font-size:11px;color:#888;margin-inline-start:4px}'
           '.pwb-t{color:#777;font-size:12px}'
           '@media(max-width:640px){.pwb{font-size:12px;line-height:1.7}'
           '.pwb-in{gap:2px 10px;padding:5px 0}.pwb-t{display:none}}</style>')
    out = [css, '<div class="pwb"><div class="wrap pwb-in">']
    if p:
        items = ''.join('<span class="pwb-i" data-k="%s"><b>%s</b> %s</span>'
                        % (k, p[k]['name'], _pw_ar(p[k]['time']))
                        for k, _ in _PW_NAMES if k in p)
        out.append('<span class="pwb-grp">مواقيت الصلاة · %s</span>%s%s'
                   % (st.get('city') or _PW_CITY['name'], items, _pw_next(now)))
    if w:
        if w.get('high') is not None or w.get('low') is not None:
            parts = []
            if w.get('high') is not None:
                parts.append('عظمى %s°' % _pw_ar(w['high']))
            if w.get('low') is not None:
                parts.append('صغرى %s°' % _pw_ar(w['low']))
            mm = ('<span class="pwb-mm">%s'
                  '<span class="pwb-src">بيان الأرصاد</span></span>' % ' '.join(parts))
        else:
            mm = '<span class="pwb-mm pwb-est">تقدير</span>'
        # (main 31/12 10:05) رقم الحرارة مش يتطبع من السيرفر: البناء بيتغيّر كل ٨–١٠
        # دقايق، فالرقم بيتغيّر معاه وكل ~٤٢٠٠ صفحة بتتكتب من جديد (churn). السيرفر
        # بيطبع اسم المدينة بس، والـJS تحت بيحط الرقم من نفس نداء Open-Meteo ومعاه «تقدير».
        out.append('<span class="pwb-grp pwb-w">الطقس · %s <span class="pwb-now"></span>%s</span>'
                   % (st.get('city') or _PW_CITY['name'], mm))
    stamp = st.get('fetched_at') or ''
    if stamp and (st.get('prayers_from') or st.get('weather_from')):
        out.append('<span class="pwb-t">آخر قراءة محفوظة %s</span>'
                   % _pw_ar(stamp.replace('T', ' ')))
    out.append('</div></div>')
    out.append(
        '<script>(function(){try{'
        'var AR=function(v){return String(v).replace(/[0-9]/g,function(d){return "٠١٢٣٤٥٦٧٨٩"[d];});};'
        'fetch("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s'
        '&current=temperature_2m&daily=temperature_2m_max,temperature_2m_min'
        '&timezone=Africa%%2FCairo&forecast_days=1").then(function(r){return r.json();})'
        '.then(function(j){var w=document.querySelector(".pwb-w");if(!w||!j.current)return;'
        'var n=w.querySelector(".pwb-now");'
        'if(n){n.textContent=AR(Math.round(j.current.temperature_2m))+"°";'
        'if(!w.querySelector(".pwb-est")){'
        'var e=document.createElement("span");e.className="pwb-est";e.textContent="تقدير";'
        'if(n.parentNode)n.parentNode.insertBefore(e,n.nextSibling);}}'
        '}).catch(function(){});}catch(e){}})();</script>'
        % (_PW_CITY['lat'], _PW_CITY['lon']))
    out.append(
        '<script>(function(){try{'
        'var el=document.querySelector(".pwb-next");if(!el)return;'
        'var seq=JSON.parse(el.getAttribute("data-pw")||"[]");if(!seq.length)return;'
        'var AR=function(v){return String(v).replace(/[0-9]/g,function(d){'
        'return "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"[d];});};'
        'function tick(){var t=Date.now()/1000,pick=null,i;'
        'for(i=0;i<seq.length;i++){if(seq[i][1]>t){pick=seq[i];break;}}'
        'if(!pick)return;var left=Math.floor((pick[1]-t)/60);if(left<0)left=0;'
        'var h=Math.floor(left/60),m=left%60;'
        'el.textContent=pick[0]+" "+(h?("\u0628\u0639\u062f "+h+" \u0633 "+m+" \u062f")'
        ':("\u0628\u0639\u062f "+m+" \u062f")).replace(/[0-9]/g,function(d){'
        'return "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"[d];});}'
        'tick();setInterval(tick,30000);}catch(e){}})();</script>')
    return ''.join(out)
# ===== نهاية شريط المواقيت والطقس =====


e = html.escape



# ===== المساحات الإعلانية =====
# لا تُصدر أي HTML إن لم توجد حملة سارية في data/ads.json: مفيش فراغ ولا بلاصهولدر.
_ADS_CACHE = {'v': None}


def _ads():
    if _ADS_CACHE['v'] is None:
        try:
            _p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'ads.json')
            _ADS_CACHE['v'] = json.load(open(_p, encoding='utf-8')).get('campaigns') or []
        except Exception:
            _ADS_CACHE['v'] = []
    return _ADS_CACHE['v']


def ad_slot(slot, cls=''):
    """مساحة إعلانية مباعة مباشرة. ترجع '' لما مفيش حملة سارية في تاريخ البناء."""
    _today = datetime.date.today().isoformat()
    for c in _ads():
        if (c.get('slot') or '') != slot:
            continue
        if _today < str(c.get('start') or ''):
            continue
        if _today > str(c.get('end') or '9999-12-31'):
            continue
        src = str(c.get('src') or '')
        if not src:
            continue
        return ('<div class="ad-slot %s" data-slot="%s"><span class="ad-label">%s</span>'
                '<a href="%s" rel="sponsored nofollow noopener" target="_blank" data-sponsored="true">'
                '<img src="%s" alt="%s" width="%s" height="%s" loading="lazy" referrerpolicy="no-referrer">'
                '</a></div>'
                % (cls, e(slot), e(c.get('label') or 'إعلان'), e(str(c.get('href') or '#')),
                   e(src), e(str(c.get('alt') or '')), int(c.get('w') or 0), int(c.get('h') or 0)))
    return ''


def _lic_latin(s):
    """رخصة CC تُعرض لاتينية كما تُكتب (main 21/12 12:01): «CC BY-SA 3.0» مش ٣.٠.
    الأرقام الهندية في معرّف الرخصة تخالف نص الرخصة نفسها."""
    import re as _re
    _AR2LAT = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
    _txt = str(s or '')
    # سطر الرخصة بيتطبع لاتيني بالكامل، مش أول رقم بس (main 24/12 12:46): الرابط
    # اللي جوه السطر (…/licenses/by-sa/3.0) كان بيفضل أرقام هندية.
    if 'CC ' in _txt or 'cc ' in _txt or 'creativecommons' in _txt.lower():
        _txt = _txt.translate(_AR2LAT)
    return _re.sub(r'((?:CC|cc)[ -](?:BY|by)[ -](?:SA|sa)?)\s*([٠-٩0-9.]+)',
                   lambda m: m.group(1) + ' ' + m.group(2).translate(_AR2LAT), _txt)


def plain(s):
    """نصّ صافٍ من سلسلة قد تحمل وسوم HTML (سطر حقوق الإطار)."""
    return re.sub(r'<[^>]+>', '', html.unescape(str(s or ''))).strip()


_FRAMES_DIR = None


def _sec_frame(sec):
    """فريم القسم، ولا 404 أبدًا: قسم جديد بلا فريم مصمّم ياخد فريمًا موجودًا.

    أقسام sayarat/taelim اتضافت قبل ما الديسك يسلّم فريماتها، فكانت البطاقة
    تطلب ملفًا غير موجود وتظهر مكسورة (18 Dec 14:28).
    """
    global _FRAMES_DIR
    sec = str(sec or 'akhbar')
    try:
        if _FRAMES_DIR is None:
            import os as _os
            _d = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'assets', 'frames')
            _FRAMES_DIR = set(_os.listdir(_d)) if _os.path.isdir(_d) else set()
        if ('sec-%s.svg' % sec) in _FRAMES_DIR:
            return '/assets/frames/sec-%s.svg' % sec
        if 'sec-akhbar.svg' in _FRAMES_DIR:
            return '/assets/frames/sec-akhbar.svg'
    except Exception:
        pass
    return '/assets/frames/sec-%s.svg' % sec


def secname(it):
    """وسم القسم كما يُعرض للقارئ: خانة التحرير إن وُجدت، وإلا قسم الخبر نفسه."""
    lab = str(it.get('ed_label') or '').strip()
    _sec = it.get('section') or ''
    _nm = SECNAME.get(_sec)
    if not _nm:
        # قسم غير معروف في الخريطة: يُعرض بمعرّفه ويُسجَّل تحذيرًا — لا يوقف البناء أبدًا
        if _sec not in _WARNED_SECS:
            _WARNED_SECS.add(_sec)
            sys.stderr.write('unknown section in SECNAME: %r\n' % (_sec,))
        return lab or _sec
    return lab or _nm

SEC_SHORT = {'akhbar': 'أخبار'}
CSS_V = '4'
SITE = {
    'name': 'الأسرار',
    'agency': 'الأسرار',
    'base': 'https://alasrar-alkubra.surge.sh',
    'desc': 'موقع إخباري عربي مستقل: موجز أخبار على مدار اليوم، كل مادة بوقتها.',
    'lockup': False,
}

NAV = [('misr', 'مصر'), ('mohafazat', 'محافظات'), ('hawadeth', 'حوادث'), ('fan', 'فن'),
       ('arabi', 'عربي'), ('alami', 'عالمي'), ('iqtisad', 'اقتصاد'),
       ('siyasa', 'سياسة'), ('riyada', 'رياضة'), ('teknologia', 'تكنولوجيا'),
       ('sihha', 'صحة'), ('tarikh', 'تاريخ وجغرافيا'), ('taelim', 'تعليم'),
       # قسم الفيديو (main 21/12 12:35): محتوى بننتجه كل يوم وماكانش على الموقع
       ('video', 'فيديو'), ('akhbar', 'أحدث الأخبار')]

SECNAME = dict(NAV)
# أقسام تُضاف من البناء عند أول خبر (17-build.py يضيفها إلى NAV حينها) — الاسم هنا
# حتى لا يسقط البناء بـKeyError قبل أن تصل للناڤبار.
SECNAME.update({'taelim': 'تعليم', 'sayarat': 'سيارات'})
_WARNED_SECS = set()
FOOT = [('/about/', 'عن الأسرار'), ('/standards/', 'المعايير التحريرية'),
        ('/corrections/', 'التصحيحات'), ('/contact/', 'تواصل'), ('/privacy/', 'الخصوصية'),
        ('/feed.xml', 'RSS')]


def head(title, desc, path, now, jsonld='', og_type='website', og_image='/assets/og/default.png?v=2', noindex=False, og_w=None, og_h=None, feed_href=None, feed_title=None, source_url=None):
    # بطاقة المشاركة: صورة الشعار الداكنة، وهي الصورة الوحيدة التي صُمم بها الشعار ليُرى
    og_abs = og_image if og_image.startswith('http') else SITE['base'] + og_image
    if og_w is None and og_image.split('?')[0].endswith('.png') and '/assets/og/' in og_image:
        og_w, og_h = 1200, 630
    og_dims = ''
    if og_w and og_h:
        og_dims = ('<meta property="og:image:width" content="%d">\n<meta property="og:image:height" content="%d">'
                   % (int(og_w), int(og_h)))
    url = SITE['base'] + path
    # مصدر الخبر في الهيد بس (main 21/12 20:38): سكربت صور المصدر بيقراه،
    # والقاعدة «مفيش مصدر في متن الخبر» زي ما هي — مش ظاهر للقارئ.
    _src_meta = ('<meta name="source" content="%s">' % e(source_url)) if str(source_url or '').strip() else ''
    return f'''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{_src_meta}
<link rel="canonical" href="{url}">
<meta name="robots" content="{'noindex,follow' if noindex else 'index,follow,max-image-preview:large'}">
<meta name="theme-color" content="#101a24">
<meta name="google-site-verification" content="0hkgHW2U-4UDAMydFBv7EQY33fE8A_V983Rgm9ou1M4">
<meta name="google-site-verification" content="T6W1b6bdgkkeD6WM_HSPdbBL-o46Nsm2zdzeIU3l56s">
<link rel="icon" href="/assets/13-favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/assets/14-favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/assets/15-favicon-16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/assets/17-apple-touch-icon.png">
<link rel="manifest" href="/assets/manifest.webmanifest">
<meta name="asrar-built" content="{iso(now)[:10]}">
<link rel="alternate" type="application/json" href="/wire-state.json" title="حالة الموجز">
<meta name="application-name" content="{e(SITE['agency'])}">
<meta name="apple-mobile-web-app-title" content="{e(SITE['name'])}">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{e(SITE['agency'])}">
<meta property="og:locale" content="ar_EG">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og_abs}">
{og_dims}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{og_abs}">
<link rel="alternate" type="application/rss+xml" title="{e(feed_title or SITE['agency'])}" href="{feed_href or (SITE['base'] + '/feed.xml')}">
<link rel="preload" href="/assets/fonts/plex400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/kufi700.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css?v={CSS_V}">
<link rel="stylesheet" href="/assets/asrar-cards.css?v={CSS_V}">
<link rel="stylesheet" href="/assets/parity.css?v={CSS_V}">
{jsonld}
<script data-goatcounter="https://alasrar.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</head>
<body>
<a class="sr" href="#main">تجاوز إلى المحتوى</a>
<div class="top"><div class="wrap top-in"><span class="top-live"><i class="top-dot"></i>تغطية مستمرة</span><span class="top-date"><time class="jsclock" datetime="{iso(now)[:10]}">{day(now)}</time></span><span class="top-links"><a href="/feed.xml">RSS</a><a href="{YT_URL}" rel="noopener">يوتيوب</a></span></div></div>
<header class="mast mast-bar">
  <div class="wrap pmast">
    <a class="pmast-logo" href="/"><img src="/assets/10-al-asrar-logo-phone-3x.png" alt="الأسرار" width="250" height="67"></a>
    <div class="pmast-side"><span class="pmast-k">موقع إخباري عربي</span><span class="pmast-t">السر في الخبر</span></div>
    {p_house()}
  </div>
  <div class="wrap bar">
    <a class="bar-btn bar-search" href="/search/" aria-label="بحث"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg></a>
    <a class="bar-mark" href="/"><img class="bar-word" src="/assets/10-al-asrar-logo-phone-3x.png" alt="الأسرار" width="250" height="67"></a>
    <button class="bar-btn bar-menu" type="button" data-menu aria-label="الأقسام" aria-expanded="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
    <div class="bar-links"><a href="/search/">بحث</a></div>
  </div>
  <div class="wrap bar-tag">السر في الخبر</div>
</header>
{_pw_bar()}
'''



ICONS = {
 'urgent': 'M13 2 4 14h6l-1 8 9-12h-6z',
 'misr': 'M3 20h18L12 4z',
 'mohafazat': 'M12 21s7-6.3 7-11a7 7 0 1 0-14 0c0 4.7 7 11 7 11z|M12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
 'hawadeth': 'M12 3 22 20H2z|M12 9v5|M12 17h.01',
 'fan': 'M9 18V6l10-2v12|M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0|M19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0',
 'arabi': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z|M3 12h18|M12 3c3 3 3 15 0 18|M12 3c-3 3-3 15 0 18',
 'alami': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z|M3 12h18|M12 3v18',
 'iqtisad': 'M4 20V10|M10 20V4|M16 20v-7|M2 20h20',
 'siyasa': 'M3 10 12 4l9 6|M5 10v10|M19 10v10|M3 20h18',
 'riyada': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z|M12 7v10|M7 12h10',
 'teknologia': 'M8 8h8v8H8z|M4 10V8h2|M18 8h2v2|M4 16v-2h2|M18 16h2v-2|M12 4v2|M12 18v2',
 'sihha': 'M12 20s-7-4.4-7-9.5A4 4 0 0 1 12 7a4 4 0 0 1 7 3.5C19 15.6 12 20 12 20z',
 'tarikh': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z|M12 7v5l3 2',
 'akhbar': 'M4 5h13v14H4z|M17 9h3v10H7|M7 9h6|M7 13h6',
 'taelim': 'M3 9l9-4 9 4-9 4z|M7 11v5c0 1.4 2.2 2.5 5 2.5s5-1.1 5-2.5v-5',
}


def _icon(key, cls='ic'):
    d = ICONS.get(key, ICONS['akhbar'])
    parts = ''.join(f'<path d="{p}"/>' for p in d.split('|'))
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{parts}</svg>')

def nav(active, sections):
    out = ['<nav class="tiles" aria-label="الأقسام"><div class="wrap tiles-in">']
    out.append('<a class="tile%s" href="/urgent/">%s<span>عاجل</span></a>'
               % (' on' if active == 'urgent' else '', _icon('urgent')))
    out.append('<a class="tile%s" href="/live/">%s<span>المباريات</span></a>'
               % (' on' if active == 'live' else '', _icon('riyada')))
    out.append('<a class="tile%s" href="/prices/">%s<span>الأسعار</span></a>'
               % (' on' if active == 'prices' else '', _icon('iqtisad')))
    for slug, name in NAV:
        # اسم خانة داخلي (front مثلاً) مايتطبعش للقارئ أبدًا (main 24/12 16:32)
        if not re.search(r'[\u0600-\u06FF]', str(name or '')):
            continue
        cur = ' on' if active == slug else ''
        out.append(f'<a class="tile{cur}" href="/section/{slug}/">{_icon(slug)}<span>{e(name)}</span></a>')
    out.append('</div></nav>')
    # شريط الأقسام على سطح المكتب: نص لا شرائح، ومعه «المزيد» في الطرف
    out.append('<nav class="psecbar" aria-label="الأقسام"><div class="wrap psecbar-in">')
    out.append('<a class="psec%s" href="/urgent/">عاجل</a>' % (' on' if active == 'urgent' else ''))
    # (main 30/12 09:29) المباريات بقت صفحة مولّدة من content/fixtures.json على /match/.
    # /live/ كان stub «القسم اتشال مؤقتًا» — اللينك مكانش بيوصل لحاجة.
    out.append('<a class="psec%s" href="/match/">المباريات</a>' % (' on' if active == 'match' else ''))
    out.append('<a class="psec%s" href="/prices/">الأسعار</a>' % (' on' if active == 'prices' else ''))
    for slug, name in NAV:
        if not re.search(r'[\u0600-\u06FF]', str(name or '')):
            continue
        out.append('<a class="psec%s" href="/section/%s/">%s</a>'
                   % (' on' if active == slug else '', slug, e(name)))
    out.append('<a class="psec" href="/search/">بحث</a>')
    out.append('<button class="psec-more" type="button" data-menu aria-expanded="false">'
               '<span class="psec-bars" aria-hidden="true"></span>المزيد</button>')
    out.append('</div></nav>')
    out.append(drawer())
    return ''.join(out)


def drawer():
    links = ''.join(f'<a href="/section/{slug}/">{_icon(slug)}<span>{e(name)}</span></a>' for slug, name in NAV)
    return ('<div class="drawer" id="drawer" hidden><div class="drawer-bg" data-close></div>'
            '<aside class="drawer-panel" role="dialog" aria-label="كل الأقسام">'
            '<div class="drawer-top"><b>الأقسام</b><button type="button" class="bar-btn" data-close aria-label="إغلاق">×</button></div>'
            f'<nav class="drawer-list"><a href="/urgent/">{_icon("urgent")}<span>عاجل</span></a>{links}'
            '<a href="/search/">' + _icon('akhbar') + '<span>بحث</span></a></nav></div></div>')


def foot(now):
    links = ''.join(f'<a href="{h}">{e(t)}</a>' for h, t in FOOT)
    return f'''<footer class="site"><div class="wrap">
<div class="fgrid">
  <div class="fbrand"><b>{e(SITE['agency'])}</b></div>
  <nav aria-label="روابط">{links}</nav>
</div>
<div class="fine">{e(SITE['agency'])} — تُبنى هذه الصفحة آليًا. <span dir="ltr">© {ar(now.year)}</span></div>
</div></footer>
<script src="/assets/app.js?v={CSS_V}" defer></script>
</body></html>'''


def meta_line(it, now, fresh=False):
    age = now - it['dt']
    bits = [f'<time datetime="{iso(it["dt"])}">{when(it["dt"], now)}</time>']
    if it['kind'] == 'video':
        bits.append('<span class="chip video">فيديو</span>')
    if it.get('own'):
        bits.append('<span class="chip own">من إنتاج الأسرار</span>')
    if age < datetime.timedelta(hours=1):
        bits.append(f'<span class="dot">·</span><span>{rel(it["dt"], now)}</span>')
    bits.append(f'<span class="dot">·</span><span>{e(secname(it))}</span>')
    bits = [b for b in bits if b and b.strip() and 'dot' not in b or b.strip() == '']
    # لا فواصل معلّقة: نقطة لا يتبعها شيء تُحذف
    while bits and 'dot' in bits[-1]:
        bits.pop()
    clean = []
    for b in bits:
        if 'dot' in b and (not clean or 'dot' in clean[-1]):
            continue
        clean.append(b)
    return '<div class="meta">' + ''.join(clean) + '</div>'


def item_li(it, now, fresh=False):
    """صف خبري على طريقة البوابات: صورة مصغّرة، وسم القسم، عنوان سطرين، والوقت."""
    sec = secname(it)
    thumb = f'<span class="row-thumb tile tc" data-section="{e(it["section"])}"><span>{e(sec)}</span></span>'
    if it.get('image') and not _no_photo(it):
        thumb = (f'<span class="row-thumb"><img src="{e(it["image"])}" alt="" loading="lazy" '
                 f'width="208" height="156" referrerpolicy="no-referrer"></span>')
    elif it['kind'] == 'video' and it.get('video_id'):
        thumb = (f'<span class="row-thumb"><img src="/assets/news/yt-{it["video_id"]}.jpg" '
                 f'alt="" loading="lazy" width="200" height="112" referrerpolicy="no-referrer"></span>')
    fresh_chip = ''
    own = ' · من إنتاج الأسرار' if it.get('own') else ''
    pill = '' if it['section'] == 'akhbar' else f'<span class="pill">{e(sec)}</span>'
    return (f'<li class="row"><a href="/news/{it["slug"]}/">{thumb}'
            f'<span class="row-txt">{pill}{fresh_chip}'
            f'<h2>{e(it["headline"])}</h2>'
            f'<time datetime="{iso(it["dt"])}">{when(it["dt"], now)}{own}</time></span></a></li>')


def video_figure(it):
    vid = it['video_id']
    return f'''<figure class="figure">
<a class="thumb" href="https://www.youtube.com/watch?v={vid}" data-yt="{vid}" aria-label="تشغيل فيديو: {e(it['headline'])}">
<img src="/assets/news/yt-{vid}.jpg" alt="" width="480" height="270" loading="lazy" referrerpolicy="no-referrer">
<span class="play"><span>▶</span></span>
</a>
<figcaption>فيديو من قناة {e(SITE['name'])} على يوتيوب. المدة قصيرة، والمشاهد التوضيحية مذكورة في الوصف.</figcaption>
</figure>'''


NO_PHOTO_SLUGS = {'wzyr-alzraaa-ykshf-khta-mwajha-alklab-aldala-twfry-200-alf-j-ecdc'}


_NO_PHOTO_CACHE = [None]

def _excluded_slugs():
    if _NO_PHOTO_CACHE[0] is not None:
        return _NO_PHOTO_CACHE[0]
    _out = set()
    try:
        _f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          'content', 'photo-exclusions.json')
        _d = json.load(open(_f, encoding='utf-8'))
        for _r in (_d.get('reject') or []):
            if isinstance(_r, dict) and _r.get('slug'):
                _out.add(str(_r['slug']).strip())
            elif isinstance(_r, str):
                _out.add(_r.strip())
    except Exception:
        _out = set()
    _NO_PHOTO_CACHE[0] = _out
    return _out


def _no_photo(it):
    _s = str((it or {}).get('slug') or '').strip()
    return _s in NO_PHOTO_SLUGS or _s in _excluded_slugs()


def caption(it):
    """تعليق صادق أسفل الصورة، وسطر الحقوق تحته حين تشترطه الرخصة."""
    cap = plain(it.get('img_caption'))
    cred = _lic_latin(plain(it.get('img_credit')))
    curl = str(it.get('img_credit_url') or '').strip()
    if not cap and not cred:
        return ''
    bits = e(cap) if cap else ''
    if cred:
        _c = e(cred)
        if curl.startswith('https://'):
            _c = ('<a href="%s" rel="license noopener" target="_blank">%s</a>' % (e(curl), _c))
        bits = (bits + '<br>' if bits else '') + _c
    return '<figcaption class="fig-cap">%s</figcaption>' % bits


def article_banner(it):
    """بطاقة القسم أعلى صفحة المادة حين لا صورة تصوّر الخبر: تحمل العنوان والمقدمة والوقت،
    وبلا سطر إسناد لأن الصورة غائبة. العنوان هنا هو h1 الصفحة، فلا يتكرر."""
    mark = f'<img class="tc__mark" src="{TC_MARK}" alt="" width="56" height="27">'
    dek = (it.get('standfirst') or '').strip()
    dek_html = f'<p class="tc__dek">{e(dek)}</p>' if dek else ''
    return ('<article class="tc tc--banner art-card" data-section="%s">%s'
            '<div class="tc__top"><span class="tc__sec">%s</span></div>'
            '<div class="tc__body"><h1 class="tc__h">%s</h1>%s'
            '<div class="tc__foot"><span class="tc__rule"></span>%s</div></div></article>'
            % (e(it['section']), mark, e(tab(it)), e(it['headline']), dek_html, card_time(it)))


# فريم مصري على خبر مش مصري ممنوع (main 23/12 19:00)
_EG_FRAME = ('neutral-eg-', 'egypt', 'giza', 'cairo', 'alexandria', 'nile', 'suez',
             'banha', 'aswan', 'luxor', 'city-traffic')
_FOREIGN_W = ('غزة', 'فلسطين', 'إسرائيل', 'لبنان', 'سوريا', 'العراق', 'إيران', 'تركيا',
              'روسيا', 'أوكرانيا', 'الصين', 'اليابان', 'كوريا', 'الهند', 'باكستان',
              'أوروبا', 'بريطانيا', 'فرنسا', 'ألمانيا', 'إيطاليا', 'إسبانيا', 'كندا',
              'أمريكا', 'واشنطن', 'ترامب', 'البرازيل', 'المكسيك', 'السعودية', 'الإمارات',
              'قطر', 'الكويت', 'البحرين', 'عُمان', 'اليمن', 'السودان', 'ليبيا', 'تونس',
              'الجزائر', 'المغرب', 'موريتانيا', 'الصومال', 'إثيوبيا', 'كينيا', 'نيجيريا',
              'أفريقيا', 'آسيا', 'أستراليا', 'أفغانستان', 'موسكو', 'كييف', 'بيروت',
              'دمشق', 'بغداد', 'طهران', 'أنقرة', 'إسطنبول', 'صنعاء', 'الخرطوم', 'بكين',
              'طوكيو', 'برلين', 'باريس', 'لندن', 'إسلام آباد', 'بن لادن')
_EG_W = ('مصر', 'مصري', 'مصرية', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المنصورة', 'أسيوط',
         'سوهاج', 'المنيا', 'طنطا', 'بورسعيد', 'دمياط', 'السويس', 'أسوان', 'الأقصر',
         'الإسماعيلية', 'بنها', 'الفيوم', 'قنا', 'شبين', 'بلبيس', 'كفر الشيخ', 'البحيرة',
         'الشرقية', 'القليوبية', 'بني سويف', 'الغردقة', 'العلمين', 'مطروح', 'دمنهور',
         'الزقازيق', 'شبرا', 'حلوان')


def _is_eg_frame(src):
    n = str(src or '').lower()
    return any(h in n for h in _EG_FRAME)


def story_is_eg(it):
    """بلد الخبر مش قسمه (main 23/12 19:12): مكان أجنبي في العنوان يغلب القسم.
    ولو مش قادر أستنتج → مش مصري (التايبوجرافي هو الاحتياطي الآمن)."""
    t = str(it.get('headline') or '') + ' ' + str(it.get('standfirst') or '')
    if any(w in t for w in _FOREIGN_W):
        return False
    if str(it.get('section') or '') == 'misr':
        return True
    return any(w in t for w in _EG_W)


def article_figure(it, now=None):
    """صورة الخبر نفسها أعلى صفحة المادة، مع سطر الإسناد إلى الجهة التي نشرتها."""
    if _no_photo(it) or not (it.get('page_image') or it.get('image')):
        return ''
    # فريم مصري على خبر مش مصري ممنوع (main 23/12 19:00): الفريم بيتشال من الصفحة كلها
    if _is_eg_frame(it.get('page_image') or it.get('image')) and not story_is_eg(it):
        return ''
    _alt = 'رسم توضيحي' if it.get('img_illustrative') else (it.get('img_alt') or it.get('img_caption') or '')
    return ('<figure class="lead-fig art-fig" style="margin:0 0 16px"><img src="%s" alt="%s" width="800" height="450" loading="eager" '
            'referrerpolicy="no-referrer">%s</figure>' % (e(it.get('page_image') or it['image']), e(_alt), caption(it)))


def lead_block(it, now, fresh=True):
    body = meta_line(it, now, fresh)
    if it.get('image'):
        body += (f'<figure class="lead-fig"><img src="{e(it["image"])}" alt="" width="800" height="450" '
                 f'loading="eager" referrerpolicy="no-referrer">{caption(it)}</figure>')
    elif it['kind'] == 'video':
        body += video_figure(it)
    body += f'<h1><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h1>'
    if it.get('standfirst'):
        body += f'<p>{e(it["standfirst"])}</p>'
    return f'<section class="lead" aria-label="الخبر الأول">{body}</section>'


def tier2(items, now):
    if not items:
        return ''
    lis = ''.join(f'<li>{meta_line(i, now)}<h2><a href="/news/{i["slug"]}/">{e(i["headline"])}</a></h2>'
                  + (f'<p>{e(i["standfirst"])}</p>' if i.get('standfirst') else '') + '</li>' for i in items)
    return f'<ul class="tier2">{lis}</ul>'


def video_block(it, now):
    if not it:
        return ''
    return (f'<section class="vblock" aria-label="فيديو">'
            + video_figure(it)
            + meta_line(it, now)
            + f'<h2><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h2>'
            + (f'<p>{e(it["standfirst"])}</p>' if it.get('standfirst') else '')
            + '</section>')


def urgent_strip(items, now):
    if not items:
        return ''
    rows = ''.join(f'<a href="/news/{i["slug"]}/"><time>{when(i["dt"], now)}</time>{e(i["headline"])}</a><span class="tk-sep">•</span>' for i in items)
    # «عاجل» لا تُكتب إلا إذا كان في الشريط مادة عمرها ساعة ونصف أو أقل؛
    # وإلا فالشريط آخر الأخبار، ويقول ذلك في تسميته.
    _brk = any((now - i['dt']).total_seconds() <= 90 * 60 for i in items)
    _lab = 'عاجل' if _brk else 'آخر الأخبار'
    return (f'<div class="ticker" aria-label="{_lab}"><span class="tag">{_lab}</span>'
            f'<div class="tk-track">{rows}<a class="tk-all" href="/urgent/">كل العاجل</a></div></div>')


def hero(items, now):
    """شريط الخبر الأول: خمس مواد بصورها، وسم القسم، ونقاط أسفل الشريط."""
    if not items:
        return ''
    slides = []
    for n, it in enumerate(items):
        cover = False
        # كارت الهيرو بياخد صورة الكارت بس — الرسمة التوضيحية صفحة، مش كارت (main 18/12 21:12)
        _card_img = str(it.get('image') or '')
        if _card_img.startswith('/assets/explain/') or _card_img.startswith('/assets/frames/'):
            _card_img = ''
        if _card_img:
            media = (f'<img src="{e(_card_img)}" alt="" width="800" height="450" loading="{"eager" if n == 0 else "lazy"}" '
                     f'referrerpolicy="no-referrer">')
        elif it['kind'] == 'video' and it.get('video_id'):
            media = (f'<img src="/assets/news/yt-{it["video_id"]}.jpg" alt="" width="800" height="450" '
                     f'loading="lazy" referrerpolicy="no-referrer">')
        elif True:
            # بلا صورة صادقة: غلاف مصمّم — حقل بلون القسم وختم الأسرار الذهبي واسم القسم.
            # لا رسم شرائح ولا مربع فارغ: الصفحة تبدأ بغلاف مقصود لا بصورة ناقصة.
            media = (f'<span class="hero-cover" data-section="{e(it["section"])}">'
                     f'<img src="{TC_MARK}" alt="" width="120" height="57">'
                     f'<span class="hero-cover-s">{e(secname(it))}</span></span>')
            cover = True
        else:
            media = ('<span class="hero-brand">'
                     '<img src="/assets/10-al-asrar-logo-phone-3x.png" alt="" width="120" height="57">'
                     f'<b>{e(it["headline"])}</b><i></i></span>')
        chip = '' if (cover or it['section'] == 'akhbar' or 'hero-brand' in media) else f'<span class="chip hero-chip">{e(secname(it))}</span>'
        stand = ''
        meta = ''
        if n == 0: 
            sf = (it.get('standfirst') or '').strip()
            if sf: 
                stand = f'<p class="hero-stand">{e(sf)}</p>'
            meta = (f'<div class="hero-meta hero-meta-lead"><span class="chip sec">{e(secname(it))}</span>'
                    f'<time datetime="{iso(it["dt"])}">{when(it["dt"], now)}</time>'
                    + (f'<span class="chip upd">آخر تحديث {clock(upd_time(it))}</span>' if upd_time(it) else '')
                    + f'<span class="dot">·</span><span>{reading(it)}</span></div>')
        tail = meta if n == 0 else (f'<div class="hero-meta"><time datetime="{iso(it["dt"])}">{when(it["dt"], now)}</time></div>')
        slides.append(f'<article class="hero-slide"><a class="hero-media" href="/news/{it["slug"]}/">{media}{chip}</a>{caption(it)}'
                      f'<h2><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h2>{stand}{tail}</article>')
    on = ' class="on"'
    dots = ''.join(
        '<button type="button" data-i="%d" aria-label="الشريحة %s"%s></button>' % (n, ar(n + 1), on if n == 0 else '')
        for n in range(len(items)))
    return (f'<section class="hero" aria-label="أهم الأخبار"><div class="hero-track" data-hero>{"".join(slides)}</div>'
            f'<div class="hero-dots">{dots}</div></section>')


def upd_time(it):
    """وقت التحديث الموثّق من المحرر فقط. يعود None إن غاب أو كان أقدم من النشر.

    (main 30/12 11:29) المصدر بقى `mod_iso` — آخر تغيير حقيقي في المتن من سجل التعديل،
    اللي الباني بيحسبه مرة واحدة. `updated_at` (ختم الجزء) ما بقاش مصدر للتاريخ، ووقت
    النشر بيتقارن بـ`pub_iso` — نفس الحقل اللي البيانات المنظمة بتعلنه — عشان السطر
    والـJSON-LD ما يختلفوش أبدًا."""
    v = it.get('mod_iso') if 'mod_iso' in it else it.get('updated_at')
    if not v:
        return None
    d = it.get('pub_iso') or it.get('dt')
    if isinstance(d, str):
        try:
            d = datetime.datetime.fromisoformat(d.replace('Z', '+00:00'))
        except Exception:
            d = None
    try:
        u = datetime.datetime.fromisoformat(str(v).replace('Z', '+00:00'))
    except Exception:
        return None
    if not isinstance(d, datetime.datetime):
        # مفيش وقت نشر نقدر نقارن بيه: الحقل موثّق من المحرر، فبيتعرض زي ما هو.
        return u
    if u.tzinfo is None:
        u = u.replace(tzinfo=d.tzinfo)
    if d.tzinfo is None:
        d = d.replace(tzinfo=u.tzinfo)
    return u if u > d else None


def reading(it):
    n = max(1, round((it.get('body_chars') or 900) / 900))
    return 'قراءة %s دقائق' % ar(n)


TC_SECTION = {'akhbar': 'news', 'misr': 'news', 'alami': 'world', 'arabi': 'world', 'siyasa': 'world',
              'iqtisad': 'economy', 'mohafazat': 'governorates', 'hawadeth': 'crime', 'riyada': 'sport',
              'fan': 'culture', 'teknologia': 'culture', 'sihha': 'culture', 'tarikh': 'culture'}
TC_MARK = '/assets/10-al-asrar-logo-phone-3x.png'


def card_time(it, now=None):
    """وقت النشر الحقيقي وحده: أرقام غربية ومساء عربي، ولا وقت بديل حين لا وقت للخبر.
    خبر من يوم سابق ياخد تاريخه بدل الوقت (main 20/12 02:39)."""
    dt = it.get('dt')
    if not dt or not it.get('time_real', True):
        return ''
    return '<span class="tc__time">%s</span>' % when(dt, now)


def tab(it):
    """وسم القسم داخل البطاقة: خانة التحرير، وإلا الاسم القصير للقسم، لا عنوان القسم الكامل."""
    lab = str(it.get('ed_label') or '').strip()
    return lab or SEC_SHORT.get(it['section']) or SECNAME.get(it['section']) or str(it.get('section') or '')


def tile(it, kind, now=None):
    """بطاقة القسم بلا صورة: ختم ذهبي، رسم القسم، وسم القسم، العنوان، ومسطرة ذهبية.
    الرسم والختم من asrar-cards.css، ولا صورة داخل البطاقة أبدًا."""
    mark = f'<img class="tc__mark" src="{TC_MARK}" alt="" width="56" height="27">'
    top = f'<div class="tc__top"><span class="tc__sec">{e(tab(it))}</span></div>'
    foot = f'<div class="tc__foot"><span class="tc__rule"></span>{card_time(it)}</div>'
    sec_attr = e(it['section'])
    if kind == 'card':
        return (f'<article class="tc tc--card" data-section="{sec_attr}">{mark}{top}'
                f'<div class="tc__body"><h3 class="tc__h">{e(it["headline"])}</h3>{foot}</div></article>')
    dek = (it.get('standfirst') or '').strip()
    dek_html = f'<p class="tc__dek">{e(dek)}</p>' if dek else ''
    return (f'<article class="tc tc--lead" data-section="{sec_attr}">{mark}{top}'
            f'<div class="tc__body"><h1 class="tc__h">{e(it["headline"])}</h1>{dek_html}{foot}</div></article>')


def card(it, now):
    """بطاقة خبر: صورة، وسم القسم، عنوان، ووقت."""
    if _no_photo(it) or not it.get('image'):
        return f'<article class="card card--tile"><a class="card-tile" href="/news/{it["slug"]}/">{tile(it, "card", now)}</a></article>'
    img = (f'<a class="card-media" href="/news/{it["slug"]}/"><img src="{e(it["image"])}" alt="" '
           f'width="800" height="450" loading="lazy" referrerpolicy="no-referrer"></a>{caption(it)}')
    chip = '' if it['section'] == 'akhbar' else f'<span class="chip sec">{e(secname(it))}</span>'
    return (f'<article class="card">{img}<div class="card-k">{chip}'
            f'<time datetime="{iso(it["dt"])}">{when(it["dt"], now)}</time></div>'
            f'<h3><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h3></article>')


def grid(items, now):
    if not items:
        return ''
    out = []
    for i in items:
        thumb = f'<span class="cell-thumb tile tc" data-section="{e(i["section"])}"><span>{e(secname(i))}</span></span>'
        top = ''
        if i.get('image') and not _no_photo(i):
            thumb = (f'<span class="cell-thumb"><img src="{e(i["image"])}" alt="" loading="lazy" '
                     f'width="480" height="270" referrerpolicy="no-referrer"></span>')
            top = '' if i['section'] == 'akhbar' else f'<span class="chip sec">{e(secname(i))}</span>'
        elif i['kind'] == 'video' and i.get('video_id'):
            thumb = (f'<span class="cell-thumb"><img src="/assets/news/yt-{i["video_id"]}.jpg" '
                     f'alt="" loading="lazy" width="480" height="270" referrerpolicy="no-referrer"></span>')
            # الصورة لا تحمل اسم القسم، فنضيف وسمًا واحدًا فقط
            top = f'<span class="chip sec">{e(secname(i))}</span>'
        out.append(f'<li><a class="cell" href="/news/{i["slug"]}/">{thumb}'
                   f'<span class="cell-body"><span class="cell-top">{top}'
                   f'<time datetime="{iso(i["dt"])}">{when(i["dt"], now)}</time></span>'
                   f'<span class="cell-h">{e(i["headline"])}</span>'
                   + (f'<span class="cell-s">{e(i["standfirst"])}</span>' if i.get('standfirst') else '')
                   + '</span></a></li>')
    return f'<ul class="grid">{"".join(out)}</ul>'


def mobile_videos(items, limit=3):
    vids = [i for i in items if i['kind'] == 'video'][:limit]
    if not vids:
        return ''
    cards = ''.join(
        f'<li><a href="/news/{i["slug"]}/"><img src="/assets/news/yt-{i["video_id"]}.jpg" alt="" '
        f'loading="lazy" width="480" height="270" referrerpolicy="no-referrer"><span class="vh">{e(i["headline"])}</span>'
        f'<time datetime="{iso(i["dt"])}">{when(i["dt"])} · {e(SECNAME.get(i["section"]) or i["section"])}</time></a></li>' for i in vids)
    return f'<section class="mvids"><h2>أحدث الفيديوهات</h2><ul class="vids">{cards}</ul></section>'


def mostwatched(items, limit=5):
    vids = [i for i in items if i['kind'] == 'video' and i.get('views')]
    vids.sort(key=lambda i: i['views'], reverse=True)
    if not vids:
        return ''
    lis = ''.join(f'<li><a href="/news/{i["slug"]}/">{e(i["headline"][:70])}</a><span>{ar(i["views"])}</span></li>' for i in vids[:limit])
    return f'<h2>الأكثر مشاهدة على القناة</h2><ul class="mostviewed">{lis}</ul>'


def latest_videos(items, limit=3):
    vids = [i for i in items if i['kind'] == 'video'][:limit]
    if not vids:
        return ''
    cards = ''.join(
        f'<li><a href="/news/{i["slug"]}/"><img src="/assets/news/yt-{i["video_id"]}.jpg" alt="" '
        f'loading="lazy" width="480" height="270" referrerpolicy="no-referrer"><span class="vh">{e(i["headline"])}</span>'
        f'<time datetime="{iso(i["dt"])}">{when(i["dt"])} · {e(SECNAME.get(i["section"]) or i["section"])}</time></a></li>' for i in vids)
    return f'<h2>أحدث الفيديوهات</h2><ul class="vids">{cards}</ul>'


def aside(sections, counts, now, most='', vids=''):
    lis = ''.join(f'<li><a href="/section/{s}/">{e(n)}</a><span>{ar(counts[s])}</span></li>' for s, n in NAV if s in sections)
    return f'''<aside class="aside" aria-label="أقسام وروابط">
<h2>الأقسام</h2><ul>{lis}</ul>
{ad_slot('home-sidebar', 'ad-slot--box')}
<div class="box"><p>موقع إخباري عربي: كل مادة بوقتها، والأرقام بسنتها. الفيديو إضافة، والنص هو الأصل.</p><a href="/about/">عن الأسرار</a></div>
{most}{vids}<h2>الالتزام</h2><ul>
<li><a href="/standards/">المعايير التحريرية</a></li>
<li><a href="/corrections/">سجل التصحيحات</a></li>
<li><a href="/contact/">أرسل تصحيحًا</a></li>
</ul></aside>'''


def page(title, desc, path, body, now, sections, active, jsonld='', og_type='website', og_image='/assets/og/default.png?v=2', noindex=False, og_w=None, og_h=None, source_url=None):
    # المُجمِّع يلاقي الفيد بنفسه (main 20/12 18:23): صفحة القسم بتعلن فيدها، وباقي
    # الصفحات بتعلن فيد الرئيسية. العنوان بالعربي زي باقي الفيدات.
    _fsec = str(active or '')
    if _fsec in SECNAME:
        _fhref = '%s/section/%s/feed.xml' % (SITE['base'], _fsec)
        _ftitle = '%s — %s' % (SITE['agency'], SECNAME[_fsec])
    else:
        _fhref = None
        _ftitle = None
    return (head(title, desc, path, now, jsonld, og_type, og_image, noindex, og_w, og_h, _fhref, _ftitle, source_url)
            + nav(active, sections) + '<main id="main" class="wrap">' + body + '</main>' + foot(now))


# ===== طبقة تكافؤ القاهرة 24: أشرطة وكروت وأنماط بلوك =====
# تُبنى من نفس بيانات الموقع؛ لا صور ولا نصوص من القاهرة 24.

# فالباك الـonerror (main 20/12 09:08): ما يروحش على كادر مصري إلا لخبر مصري.
# صورة فشلت كانت بتحوّل خبر هرمز لصورة إسكندرية، وده تضليل مش زينة. الفالباك من
# نفس عائلة القسم، ولو مفيش، فريم القسم المصمم. والملف لازم يكون موجود في البناء.
_FB_ARAB = '/assets/fallback/neutral-arab-amman.jpg'
_FB_WORLD = '/assets/fallback/neutral-world-airport-terminal.jpg'
_SEC_ARAB = ('arabi',)
_SEC_WORLD = ('alami', 'siyasa', 'iqtisad', 'teknologia')

# ===== خريطة الـfallback المعتمدة (main 21/12 06:54) =====
# البديل بيتختار من فريمات القسم في content/fallback-map.json، وممنوع نفس الصورة
# البديلة أكتر من ٣ أخبار في اليوم. قبل كده كل الأقسام العالمية كانت بتقع على
# صورة واحدة (world-airport-terminal) فبقى ٣٧ خبر في ١٢٠ على نفس الصورة.
# وقاعدة الهوية: فريم eg- ممنوع على خبر مش مصري، ولا حتى كبديل.
_FB_MAP_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'content', 'fallback-map.json')
_FB_CAP = 3
_FB_SEC = {
    'alami': 'عالمي', 'siyasa': 'سياسة', 'arabi': 'عربي', 'misr': 'مصر',
    'mohafazat': 'مصر', 'iqtisad': 'اقتصاد', 'riyada': 'رياضة', 'taleem': 'تعليم',
    'seha': 'صحة', 'hawadeth': 'حوادث', 'akhbar': 'أحدث الأخبار', 'fan': 'فن',
    'teknologia': 'تكنولوجيا', 'sayarat': 'أحدث الأخبار',
}
_FB = {'map': None, 'pool': None, 'used': {}, 'by_slug': {}}

# فريم السقوط (onerror) لكل قسم (main 22/12 1:53): الفريم اللي كان هيتحط لو الخبر ملهوش
# صورة مصدر — فريم القسم، مش فريم عام واحد للموقع كله. الجدول ده مرجع ثابت وما بيعتمدش
# على وجود الملف على القرص وقت البناء: الفريمات بتعيش في docs/assets/fallback، والبناء
# بيكتب docs/ من جديد، ففحص الوجود كان بيرجع فاضي فيسقط كل الموقع على فريم واحد.
_ONERR_SEC = {
    'عالمي': '/assets/fallback/neutral-world-globe.jpg',
    'سياسة': '/assets/fallback/neutral-world-government-night.jpg',
    'عربي': '/assets/fallback/neutral-arab-amman.jpg',
    'مصر': '/assets/fallback/neutral-eg-cairo-street.jpg',
    'اقتصاد': '/assets/fallback/neutral-econ-numbers-screen.jpg',
    'رياضة': '/assets/fallback/neutral-sport-pitch-empty.jpg',
    'صحة': '/assets/fallback/neutral-health-hospital-exterior.jpg',
    'حوادث': '/assets/fallback/neutral-health-ambulance.jpg',
    'فن': '/assets/fallback/neutral-art-stage.jpg',
    'تكنولوجيا': '/assets/fallback/tech-code.jpg',
    'تعليم': '/assets/fallback/neutral-edu-classroom.jpg',
    'أحدث الأخبار': '/assets/fallback/neutral-world-globe.jpg',
}
_ONERR_STATS = {'articles': 0, 'frames': {}}


def _onerror_for(it):
    """فريم السقوط لكارت فيه صورة: فريم القسم، وممنوع فريم عام واحد للموقع كله."""
    _s = _FB_SEC.get(str((it or {}).get('section') or ''), 'أحدث الأخبار')
    _p = _ONERR_SEC.get(_s) or _ONERR_SEC['أحدث الأخبار']
    _ONERR_STATS['articles'] += 1
    _ONERR_STATS['frames'][_p] = _ONERR_STATS['frames'].get(_p, 0) + 1
    return _p


def _fb_frames():
    """خريطة الأقسام، ومكتبة موحّدة للطوارئ (لو قسم استنفد سقفه اليومي)."""
    if _FB['map'] is None:
        try:
            with open(_FB_MAP_FILE, encoding='utf-8') as _fh:
                _m = (json.load(_fh) or {}).get('sections') or {}
        except Exception:
            _m = {}
        _pool = []
        for _s in _m.values():
            for _f in (_s.get('frames') or []):
                if _f not in _pool:
                    _pool.append(_f)
        _FB['map'] = _m
        _FB['pool'] = _pool
    return _FB['map']


def _fb_exists(name):
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fn = 'neutral-%s.jpg' % name
    for p in (os.path.join(base, 'docs', 'assets', 'fallback', fn),
              os.path.join(base, 'assets', 'fallback', fn)):
        if os.path.exists(p):
            return True
    return False


def fb_for(section, slug, day_key):
    """صورة البديل لخبر: فريم من خريطة قسمه، الأقل استخدامًا في اليوم (حد ٣)."""
    sec = str(section or 'akhbar')
    key = str(slug or '') or ('%s|%s' % (sec, day_key))
    if key in _FB['by_slug']:
        return _FB['by_slug'][key]
    m = _fb_frames()
    frames = list(((m.get(_FB_SEC.get(sec, 'أحدث الأخبار')) or {}).get('frames')) or [])
    eg_ok = sec in ('misr', 'mohafazat')
    if not eg_ok:
        frames = [f for f in frames if not f.startswith('eg-')]
    frames = [f for f in frames if _fb_exists(f)]
    day = str(day_key or '')
    used = _FB['used']

    def _n(f):
        return used.get((day, f), 0)

    pick = None
    for f in frames:
        if _n(f) < _FB_CAP:
            pick = f
            break
    if pick is None:
        # القسم استنفد سقفه اليومي (main 26/12 04:40): ممنوع التوسيع لمكتبة قسم تاني.
        # الترتيب المعتمد: فريمات القسم نفسه، وبعدها الختم، وبعدها الكارت التايبوجرافي.
        # فريم رياضة على خبر سياسي هو نفس غلط الفريم المصري على خبر أجنبي.
        return None
    used[(day, pick)] = _n(pick) + 1
    _FB['by_slug'][key] = pick
    return pick


_FB_ASSIGN_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'content', 'fallback-assign.json')


def _fb_assign():
    """توزيع main المعتمد (21/12 06:57): سلَغ → مسار البديل، محسوب على سكشن الخبر."""
    if _FB.get('assign') is None:
        try:
            with open(_FB_ASSIGN_FILE, encoding='utf-8') as _fh:
                _FB['assign'] = (json.load(_fh) or {}).get('items') or {}
        except Exception:
            _FB['assign'] = {}
    return _FB['assign']


def _fb_photo(it):
    it = it or {}
    sec = str(it.get('section') or 'akhbar')
    day = str(it.get('date') or it.get('published') or it.get('ts') or '')[:10] \
        or datetime.date.today().isoformat()
    slug = it.get('slug') or it.get('id') or it.get('url')
    # توزيع main الأول، والكود بيفرض القاعدتين عليه: سقف ٣ في اليوم، ومفيش eg- على
    # خبر مش مصري. اللي بيتجاوز القاعدة بينزل على التناوب من خريطة السكشن.
    _a = _fb_assign().get(str(slug or ''))
    if isinstance(_a, dict):
        _a = _a.get('onerror') or ''
    if _a:
        _p = str(_a) if str(_a).startswith('/') else '/assets/fallback/neutral-%s.jpg' % str(_a)
        # main 26/12 04:57: قرار الديسك كمان بيخضع للقاعدة — فريم من جدول قسم الخبر بس،
        # واللي من قسم تاني بيتشال وياخد الختم.
        _allow = set(((_fb_frames().get(_FB_SEC.get(sec, 'أحدث الأخبار')) or {}).get('frames')) or [])
        _nm0 = _p.rsplit('neutral-', 1)[-1][:-4] if _p.startswith('/assets/fallback/neutral-') else ''
        if _nm0 and _allow and _nm0 not in _allow:
            _a = ''
            _p = ''
        _d = day
        _eg_ok = sec in ('misr', 'mohafazat')
        # مسار كامل = قرار ديسك صريح على الفريم نفسه (main 22/12 07:01).
        _explicit = str(_a).startswith('/')
        if _p.startswith('/assets/fallback/neutral-') and (_eg_ok or '/neutral-eg-' not in _p or _explicit):
            _nm = _p.rsplit('neutral-', 1)[-1][:-4]
            if _FB['used'].get((_d, _nm), 0) < _FB_CAP:
                _FB['used'][(_d, _nm)] = _FB['used'].get((_d, _nm), 0) + 1
                _FB['used'][(_d, _p)] = _FB['used'].get((_d, _p), 0) + 1
                _FB['by_slug'][str(slug or '')] = _nm
                return _p
    name = fb_for(sec, slug, day)
    if name:
        return '/assets/fallback/neutral-%s.jpg' % name
    # main 29/12 13:04: الشعار مايتحطش كصورة على أي كارت — الشعار على كارت بيبان زي
    # «الصورة مش نزلت». آخر حل بقى فريم عام من مكتبة الفريمات، مش اللوجو.
    return '/assets/fallback/neutral-world-globe.jpg'


_MISSING_SECTION = [0]


def p_media(it, kind='16x9', typo_first=False):
    if str(it.get('slug') or '').startswith('atlaq-nar-fy-mabd'):
        import sys as _s2
        print('DBG PM: image=%r typo=%s keys=%s' % (it.get('image'), typo_first, ','.join(sorted(it.keys()))[:160]), file=_s2.stderr)
    """صورة العنصر: صورة الخبر، أو إطار يوتيوب للفيديو، أو مربع هادئ بلا صورة."""
    cls = {'16x9': 'pimg pimg--16x9', 'sq': 'pimg pimg--sq', '43': 'pimg pimg--43'}[kind]
    src = None if _no_photo(it) else it.get('image')
    # الفريم الاحتياطي «صورة تعبيرية» آخر حل (main 24/12 15:34): في الأقسام الكارت
    # التايبوجرافي أولى منه - قسم كله فريمات عامة بيبان مهجور زي قسم فاضي.
    # src فاضي (خبر بلا صورة) كان بيفلت من الشرط وبياخد «صورة تعبيرية» من الغلاف،
    # وده آخر حل عند main (24/12 15:34). الفاضي يتعامل زي الفريم: كارت تايبوجرافي.
    # main 29/12 13:38: قاعدة «الكارت التايبوجرافي أولى من الفريم» أُلغيت — كان سببها
    # إن پول القسم ٣ فريمات، والپول بقى ١٢-٨٤. القاعدة من دلوقتي: صورة المصدر لو موجودة،
    # وإلا فريم القسم. مفيش كارت تايبوجرافي في الأقسام، ومفيش كارت بلا صورة.
    if False and typo_first and (not str(src or '').strip() or str(src).startswith('/assets/fallback/')):
        src = None
    if not src and it.get('kind') == 'video' and it.get('video_id'):
        src = '/assets/news/yt-%s.jpg' % it['video_id']
    if src:
        _tag = ''
        _cap = ''
        if str(src).startswith('/assets/fallback/'):
            _short = plain(it.get('img_credit_short'))
            _url = str(it.get('img_credit_url') or '').strip()
            _lab = 'صورة تعبيرية' if 'تعبيرية' in plain(it.get('img_caption')) else 'صورة أرشيفية'
            # الكريديت نص فقط داخل البطاقة: رابط داخل رابط يقطع بنية البطاقة في المتصفح.
            # الرابط يبقى في صفحة الخبر وحدها (figcaption خارج أي رابط).
            _cap = ('<span class="pimg-cap">%s · %s</span>' % (_lab, e(_short))) if _short \
                else '<span class="pimg-cap">%s</span>' % _lab
        elif plain(it.get('img_caption')) and not (
                str(src).startswith('/assets/news/')
                and plain(it.get('img_caption')) in ('صورة تعبيرية', 'رسم توضيحي', 'صورة أرشيفية')):
            # كابشن الصورة الحقيقية يظهر تحت الكارت نفسه (main 18 Dec 20:07):
            # سطر صغير رمادي، وفقط حين يوجد كابشن فعلي — ومش «صورة تعبيرية» على صورة حقيقية.
            _cap = '<span class="pimg-cap">%s</span>' % e(plain(it.get('img_caption')))
        elif plain(it.get('img_credit')) and str(src) != '/assets/lib/neutral.jpg':
            # صورة المصدر بلا كابشن: كريدتها يظهر صغيرًا تحت الكارت (main 21/12 11:52).
            # رخصة CC BY-SA تُلزم ذكر المؤلف على أي عرض للصورة، لا في المقال وحده.
            _cap = '<span class="pimg-cap">%s</span>' % e(_lic_latin(plain(it.get('img_credit'))))
        # أي صورة تفشل في التحميل تسقط على فريم القسم، فلا يظهر كارت بلا صورة أبدًا
        # (main 18 Dec 10:21: «مفيش خبر من غير صورة»). onerror مرة واحدة ثم يُلغى.
        _fb = _onerror_for(it)
        return ('<span class="%s"><img src="%s" alt="" loading="lazy" width="800" height="450" '
                'referrerpolicy="no-referrer" onerror="this.onerror=null;this.src=\'%s\'"></span>%s'
                % (cls, e(src), _fb, _cap))
    # بلا صورة: إطار مصمّم للقسم (صورة حقيقية في الوسم، لا بطاقة بيضاء) والنص فوقه.
    # أيتم بلا section (main 25/12 08:00): كان بيوقع البناء كله بـKeyError في آخر خطوة.
    # القسم الافتراضي «أحدث الأخبار»، وبنسجّل أول حالة في اللوج عشان تبان.
    _words = ' '.join((it.get('headline') or '').split()[:3])
    _sec = str(it.get('section') or '').strip() or 'akhbar'
    if not it.get('section'):
        global _MISSING_SECTION
        _MISSING_SECTION[0] += 1
        if _MISSING_SECTION[0] <= 5:
            print('p_media: item without section, defaulted to akhbar: %s'
                  % (it.get('slug') or it.get('headline') or '?'), file=sys.stderr)
    return ('<span class="%s pimg--none" data-section="%s">'
            '<img src="%s" alt="" loading="lazy" width="800" height="450">'
            '<span class="pimg-c">'
            '<span class="pimg-c-s">%s</span>'
            '<span class="pimg-c-h">%s</span></span></span>'
            % (cls, e(_sec), _sec_frame(_sec), e(secname(it)), e(_words)))


def p_meta(it):
    _dt = it.get('dt')
    if _dt is None:
        _MISSING_KEYS[0] += 1
        if _MISSING_KEYS[0] <= 5:
            print('render: item without dt, time omitted: %s' % (_safe_slug(it) or '?',), file=sys.stderr)
        return '<div class="pmeta"><span class="pchip">%s</span></div>' % e(secname(it))
    return ('<div class="pmeta"><span class="pchip">%s</span>'
            '<time datetime="%s">%s</time></div>' % (e(secname(it)), iso(_dt), when(_dt)))


def _split_cap(html):
    """يفصل كريدت/كابشن الصورة عن وسم الصورة.

    الكريدت كان بيتولد جوّه <a> البطاقة، والبطاقة flex، فالكريدت يبقى عنصر فليكس
    تالت يزاحم العنوان ويكسره كلمة كلمة (main 22/12 12:46). دلوقتي بيتطبع بره
    الرابط، بلوك تحت الكارت بعرضه الكامل، والعنوان ياخد مساحته."""
    i = html.find('<span class="pimg-cap">')
    if i < 0:
        return html, ''
    return html[:i], html[i:]


_MISSING_KEYS = [0]


def _safe_slug(it):
    """سلَغ أيتم ناقص مايوقعش البناء (main 25/12 08:00): القيمة الفاضية أهون من
    KeyError في آخر خطوة، وبنطبع أول حالة مع مفاتيح الأيتم عشان السبب يبان."""
    _s = str(it.get('slug') or '').strip()
    if not _s:
        _MISSING_KEYS[0] += 1
        if _MISSING_KEYS[0] <= 5:
            print('render: item without slug, card link empty: keys=%s'
                  % (','.join(sorted(it.keys()))[:300],), file=sys.stderr)
    return _s


def p_card(it, typo_first=False):
    """بطاقة كبيرة: صورة 16:9 فوق العنوان، عنوان سطرين، وسم القسم والوقت تحته."""
    _img, _cap = _split_cap(p_media(it, '16x9', typo_first))
    return ('<article class="pcarditem"><a href="/news/%s/">%s<div class="ptxt"><h3>%s</h3>%s</div></a>%s</article>'
            % (_safe_slug(it), _img, e(it.get('headline') or ''), p_meta(it), _cap))


def p_lead(it):
    """العنصر الرئيسي: صورة 4:3 على اليمين والنص على اليسار."""
    _img, _cap = _split_cap(p_media(it, '43'))
    return ('<article class="plead"><a href="/news/%s/">%s<div class="ptxt"><h3>%s</h3>%s</div></a>%s</article>'
            % (_safe_slug(it), _img, e(it.get('headline') or ''), p_meta(it), _cap))


def p_item(it, typo_first=False):
    """العنصر الصغير: صورة مربعة على اليمين وعنوان حتى أربعة أسطر."""
    _img, _cap = _split_cap(p_media(it, 'sq', typo_first))
    return ('<article class="pitem"><a href="/news/%s/">%s<div class="ptxt"><h3>%s</h3>%s</div></a>%s</article>'
            % (_safe_slug(it), _img, e(it.get('headline') or ''), p_meta(it), _cap))


def p_more(slug, label='عرض المزيد'):
    return '<a class="pmore" href="/section/%s/"><span>%s</span></a>' % (slug, e(label))


def p_block(slug, title, kind, items):
    """بلوك قسم بأحد الأنماط الأربعة: أ (2 كبار + 3 صغار)، ب (1 + 6)، ج (1 + 4)، د (2 + 4)."""
    items = list(items)
    if kind == 'a' and len(items) >= 5:
        inner = ('<div class="pgrid pgrid--2">' + p_card(items[0]) + p_card(items[1]) + '</div>'
                 '<div class="pgrid pgrid--3 pgrid--mt">' + ''.join(p_item(i) for i in items[2:5]) + '</div>')
    elif kind == 'b' and len(items) >= 5:
        inner = ('<div class="pgrid pgrid--1">' + p_lead(items[0]) + '</div>'
                 '<div class="pgrid pgrid--2 pgrid--mt">' + ''.join(p_item(i) for i in items[1:7]) + '</div>')
    elif kind == 'c' and len(items) >= 5:
        inner = ('<div class="pgrid pgrid--1">' + p_lead(items[0]) + '</div>'
                 '<div class="pgrid pgrid--2 pgrid--mt">' + ''.join(p_item(i) for i in items[1:5]) + '</div>')
    elif kind == 'd' and len(items) >= 6:
        inner = ('<div class="pgrid pgrid--2">' + p_lead(items[0]) + p_lead(items[1]) + '</div>'
                 '<div class="pgrid pgrid--4 pgrid--mt">' + ''.join(p_item(i) for i in items[2:6]) + '</div>')
    else:
        inner = ('<div class="pgrid pgrid--1">' + p_lead(items[0]) + '</div>'
                 '<div class="pgrid pgrid--2 pgrid--mt">' + ''.join(p_item(i) for i in items[1:5]) + '</div>')
    return ('<div class="pblock"><div class="pblock-t"><h2><a href="/section/%s/">%s</a></h2></div>'
            '<div class="pcard">%s%s</div></div>' % (slug, e(title), inner, p_more(slug)))


def p_band(kind, inner, gray=False):
    cls = 'pband pband--gray' if gray else 'pband pband--plain'
    return '<section class="%s"><div class="pwrap">%s</div></section>' % (cls, inner)


def p_video_band(vids, limit=6):
    """شريط الفيديو: مواد قناة الأسرار نفسها، بمصغّرات يوتيوب الحقيقية ووقت النشر.
    كل بطاقة تفتح صفحة الفيديو على الموقع، وفيها مشغّل ومصدره القناة."""
    vids = [v for v in (vids or []) if v.get('video_id')][:limit]
    if not vids:
        return ''
    cards = ''.join(
        '<li><a href="/news/%s/">'
        '<span class="pv-th"><img src="/assets/news/yt-%s.jpg" alt="" width="480" '
        'height="360" loading="lazy" referrerpolicy="no-referrer"><span class="pv-play" aria-hidden="true"></span></span>'
        '<span class="pv-h">%s</span><time datetime="%s">%s</time></a></li>'
        % (v['slug'], v['video_id'], e(v['headline']), iso(v['dt']), when(v['dt'])) for v in vids)
    return ('<section class="pband pband--plain pvband"><div class="pwrap"><div class="pblock">'
            '<div class="pblock-t"><h2><a href="%s" rel="noopener">فيديو · قناة الأسرار</a></h2></div>'
            '<ul class="pvrow">%s</ul>'
            '<a class="pmore" href="%s" rel="noopener"><span>القناة على يوتيوب</span></a>'
            '</div></div></section>' % (YT_URL, cards, YT_URL))


def p_side(vid, most):
    """العمود الجانبي: بطاقة بث/فيديو، ثم مختارات المحرر. لا صناديق إعلان فارغة."""
    out = ['<aside class="pside">']
    if vid:
        out.append('<div class="pside-card"><h2>فيديو</h2><a class="pside-vid" href="/news/%s/">%s'
                   '<span class="play"></span>%s</a></div>'
                   % (vid['slug'], p_media(vid, '16x9'), '<h3>%s</h3>' % e(vid['headline'])))
    if most:
        out.append('<div class="pside-card"><h2>%s</h2>' % MOST_TITLE
                   + ''.join(p_item(i) for i in most[:4]) + '</div>')
    out.append(ad_slot('home-sidebar', 'ad-slot--box'))
    out.append('</aside>')
    return ''.join(out)


def p_hero(hero_items, secondary, vid=None, most=None):
    """الشريط الأول: كاروسيل بعرض 730 وتحته ست مواد صغيرة، وبجانبه العمود الجانبي."""
    grid = ''
    if secondary:
        grid = '<div class="phero-grid">' + ''.join(p_item(i) for i in secondary[:6]) + '</div>'
    return ('<section class="pband"><div class="pwrap"><div class="phero"><div class="phero-main">'
            + hero(hero_items, None) + grid + '</div>' + p_side(vid, most) + '</div></div></section>')

# ===== الترويسة: خانة بيتية بعرض 728×90 =====
HOUSE = {'lead': None, 'kicker': 'خاص بالأسرار'}


def p_house():
    """خانة الترويسة: مادة من عندنا، لا إعلان وهمي ولا صورة من غيرنا."""
    it = HOUSE.get('lead')
    if it:
        return ('<a class="phouse" href="/news/%s/"><span class="phouse-k">%s</span>'
                '<span class="phouse-t">%s</span></a>'
                % (it['slug'], e(HOUSE.get('kicker') or 'خاص بالأسرار'), e(it['headline'])))
    return ('<a class="phouse" href="/about/"><span class="phouse-k">الأسرار</span>'
            '<span class="phouse-t">موقع إخباري عربي: كل مادة بوقتها، والأرقام بسنتها.</span></a>')


def _svg(key):
    d = {'pen': 'M4 20h4L20 8l-4-4L4 16v4z',
         'clock': 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z|M12 7v5l3 2',
         'mark': 'M6 4h12v17l-6-4-6 4z',
         'share': 'M4 12v7h16v-7|M12 16V3|M8 7l4-4 4 4'}.get(key, '')
    parts = ''.join('<path d="%s"/>' % p for p in d.split('|'))
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>' % parts)


# عنوان صندوق المختارات: «الأكثر قراءة» لما يكون فيه عدّاد حقيقي،
# و«مختارات المحرر» لما الأرقام مش متاحة (main 26/12 16:42).
MOST_TITLE = 'مختارات المحرر'


def p_most_item(it):
    """عنصر «مختارات المحرر»: صورة مربعة وعنوان سطرين، بلا وقت ولا وسم."""
    return ('<a class="pmr" href="/news/%s/">%s<h3>%s</h3></a>'
            % (it['slug'], p_media(it, 'sq'), e(it['headline'])))


def pub_time_html(it, svg):
    """وقت النشر على الصفحة. الصف الذي لا وقت نشر معروف له لا يُعرض بساعة:
    الساعة المطبوعة كانت وقت بناء، وهي ليست وقت نشر (main 17/12 22:33)."""
    if it.get('time_real') is False:
        return '%s<span class="pby-unknown">وقت النشر غير معلوم</span>' % svg
    return '%s<time datetime="%s">%s — %s</time>' % (svg, iso(it['dt']), day(it['dt']), clock(it['dt']))


def p_story(it, now, rel=(), most=(), tags=(), note=''):
    """صفحة الخبر بترتيب القاهرة 24: عنوان، صورة وشريط تعليق، صف توقيع، متن،
    ثم «تابعوا» والكلمات المفتاحية و«مواد متعلقة»، وبجانبها «مختارات المحرر»."""
    # شيب القسم: اسم عربي حقيقي أو مفيش شيب (main 24/12 12:46). اسم خانة داخلي زي
    # «front» مش قسم، ومايتعرضش للقارئ — الشيب الداخلي كان بيطلع للجمهور.
    _sec_key = str(it.get('section') or '')
    sec = SECNAME.get(_sec_key) or ''
    if not sec:
        _lbl = str(it.get('ed_label') or '')
        sec = _lbl if (_lbl and not _lbl.isascii()) else ''
    _chip = ('<span class="pfig-cat">%s</span>' % e(sec)) if sec else ''
    out = ['<div class="pstory"><article class="part">']
    out.append('<div class="pcrumbs"><a href="/">الرئيسية</a><span>›</span>'
               '<a href="/section/%s/">%s</a></div>' % (it['section'], e(SECNAME.get(it['section']) or it['section'])))
    out.append('<h1 class="ph1">%s</h1>' % e(it['headline']))
    # المقدمة أول فقرة في المتن، لا بلوك ملخص منفصل (main 26/12 13:05): المتن بيفتح
    # بـ«وقال/وأوضح» وهو استمرار طبيعي للجملة اللي قبلها، فالسطرين لازم يبقوا مقال واحد.
    # صورة الباكدج تغلب الختم (main 25/12 07:51): لو الأيتم جاي من حارس صور المصادر
    # وصورته الحقيقية /assets/news/… لكن page_image فاضل فيه الختم/الفريم، نستخدم
    # الحقيقية — كريدتها img_credit بتاع صورة المصدر نفسه، مش كريدت ناشر.
    _pp0 = str(it.get('page_image') or '')
    _im0 = str(it.get('image') or '')
    if (it.get('img_source_photo') and _im0.startswith('/assets/news/')
            and ('/assets/lib/neutral.jpg' in _pp0 or '/assets/fallback/' in _pp0 or not _pp0)):
        it = dict(it)
        it['page_image'] = _im0
    _story_img = str(it.get('page_image') or it.get('image') or '')
    if _is_eg_frame(_story_img) and not story_is_eg(it):
        # خبر مش مصري بفريم مصري: الفريم بيتشال والهيدر يبقى تايبوجرافي (main 23/12 19:00)
        it = dict(it)
        it['page_image'] = ''
        it['image'] = ''
    # صفحة الخبر: الصورة الغايبة تتعالج بالحذف مش بالاستبدال (main 23/12 19:48).
    # العنوان + التعريف هما الهيدر، والوسم في الـ breadcrumb فوق. مفيش بلوك تايبوجرافي
    # ومفيش فريم بديل في صفحة الخبر — الفريمات مكانها الكروت في الرئيسية والأقسام.
    #
    # (main 28/12 06:00) القاعدة اللي فوق اتغيّرت — والقديمة مسيبوها زي ما هي عشان
    # اللي بعدنا يعرف إنها اتغيرت وإمتى وليه. السبب: الحذف حمى من فريم بيدّعي إنه صورة
    # الحدث، لكنه ساب ٢٦٪ من الصفحات بمكان صورة فاضي، وأشرف بيشوف ده بعينه.
    # البديل دلوقتي: فريم **قسم الخبر نفسه** من جدول القسم، وتحته «صورة تعبيرية»،
    # والختم آخر ملاذ لو الجدول فاضي. الممنوع زي ما هو: فريم قسم تاني، وفريم على خبر
    # فيه قتلى أو وفيات أو حريق أو غرق (والشك يروح ناحية مفيش فريم).
    # التنفيذ في 17-build.py: section_frame_for() بتحدد الصفحة، والكروت بتاخد نفس الصورة.
    _story_img_now = str(it.get('page_image') or it.get('image') or '')
    # الختم مش صورة خبر (main 25/12 07:51): لو الحقل لسه الختم، مفيش صورة خبر — ولا
    # فيجور ولا كريدت. كريدت ناشر تحت ختم الأسرار أسوأ من مفيش كريدت.
    # (main 28/12 06:00) فريم قسم الخبر بقى صورة الصفحة: بيتعرض فيجور تحته «صورة تعبيرية».
    # الختم لسه مش صورة خبر (main 25/12 07:51) — هو شعار، مش صورة.
    _real_story_img = (bool(_story_img_now)
                       and '/assets/lib/neutral.jpg' not in _story_img_now)
    if (it.get('slug') or '') in ('amrw-slama-aan-rHyl-mHmd-mnyr-qa-ala-fn-fy-qlwb-alnas',
                                   'hal-syty-yfrd-altaadl-ala-lyfrbwl-fy-aldwry-alanjlyzy-a4eb',
                                   'altalym-alaaly-nhw-138-alf-talb-wafd-mn-119-dwla-baljamaat-a-30f0'):
        try:
            with open('docs/_pfig-diag.txt', 'a', encoding='utf-8') as _df:
                _df.write('%s|page_image=%r|image=%r|real=%s|no_photo=%s|src_photo=%s\n'
                          % (it.get('slug'), it.get('page_image'), it.get('image'),
                             bool(_real_story_img), bool(_no_photo(it)),
                             bool(it.get('img_source_photo'))))
        except Exception:
            pass
    if _real_story_img and not _no_photo(it):
        cap = plain(it.get('img_caption'))
        # «صورة تعبيرية» تخص الفريمات البديلة وحدها (main 21/12 13:47): أي صورة حقيقية
        # من assets/news سطرها الكريدت بس، مش كابشن وصفي.
        if (str(it.get('page_image') or it.get('image') or '').startswith('/assets/news/')
                and cap in ('صورة تعبيرية', 'رسم توضيحي', 'صورة أرشيفية')):
            cap = ''
        cred = _lic_latin(plain(it.get('img_credit')))
        # تشخيص مرة واحدة (main 24/12 14:09): لو الرقم لسه هندي بعد _lic_latin، ده مش
        # سطر الرخصة — ده تحويل بيحصل بعدنا. بنصلّحه هنا وبنقول إنه اشتغل.
        try:
            if 'creativecommons' in cred.lower() and any('\u0660' <= _c <= '\u0669' for _c in cred):
                cred = cred.translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789'))
                print('credit latin forced at render: %s' % (it.get('slug') or ''), file=sys.stderr)
        except Exception:
            pass
        curl = str(it.get('img_credit_url') or '').strip()
        if cred and curl.startswith('https://'):
            cred = ('<a href="%s" rel="license noopener" target="_blank">%s</a>' % (e(curl), e(cred)))
        else:
            cred = e(cred) if cred else ''
        capt = ' · '.join(x for x in ((e(cap) if cap else ''), cred) if x)
        # alt لصورة الخبر = عنوان الخبر (main 21/12 05:35): «رسم توضيحي» على صورة حقيقية
        # غلط للسيو والوصول. الكريدت بيفضل في الكابشن.
        _alt = plain(it.get('img_alt')) or ''
        if not _alt or _alt in ('رسم توضيحي', 'صورة تعبيرية'):
            _hl = plain(it.get('headline')) or ''
            _alt = (_hl[:110].rstrip() if _hl else '')
        if not _alt:
            _alt = plain(it.get('img_caption')) or 'صورة الخبر'
        out.append('<figure class="pfig"><img src="%s" alt="%s" width="728" height="410" loading="eager" '
                   'referrerpolicy="no-referrer"><figcaption class="pfig-cap">%s'
                   '%s</figcaption></figure>' % (e(it.get('page_image') or it['image']), e(_alt), _chip, capt))
    out.append('<div class="pbyline">'
               '<span class="pby-a">%sهيئة تحرير الأسرار</span>'
               '<span class="pby-d">%s</span>'
               '<button class="pby-b" type="button" data-fav="%s">%sأضف للمفضلة</button>'
               '<button class="pby-b" type="button" data-share>%sشارك</button>'
               '</div>' % (_svg('pen'), pub_time_html(it, _svg('clock')),
                           it['slug'], _svg('mark'), _svg('share')))
    # «آخر تحديث» سطر أصغر بخط رمادي تحت وقت النشر (main 26/12 14:55). وقت النشر
    # الأصلي ما بيتغيّرش، والحقل ما بيتخترعش: مفيش updated_at = مفيش سطر.
    if upd_time(it):
        out.append('<p class="pby-upd">آخر تحديث: <time datetime="%s">%s</time></p>'
                   % (iso(upd_time(it)), clock(upd_time(it))))
    out.append('<div class="pbody">')
    if it['kind'] == 'video':
        out.append(video_figure(it))
    # فقرة بتبدأ بفاصلة أو نقطة بتبان كخطأ مطبعي لكل قارئ (main 23/12 20:01):
    # التنضيف في الرندر، لأن الصف في الطبعة سليم والتقسيم هو اللي بيسيب الفاصلة.
    _paras = []
    _sf = str(it.get('standfirst') or '').strip()
    if _sf:
        # نفس نوع ومقاس فقرات المتن بالظبط: الحارس بيميّزها بالكلاس، والقارئ مايفرقش.
        _paras.append('<span class="pbody-lead">%s</span>' % e(_sf.lstrip(' \u060c,.\u061b:!?\u2026-\u2013\u2014')))
    _body_ps = list(it.get('ed_body') or [])
    # المقدمة لو هي نفس الفقرة الأولى: الفقرة تتشال من المتن (main 26/12 15:15).
    # الكاتب بيكتب الملخص بنفس نص أول فقرة كتير، والنتيجة فقرة مكررة ورا المقدمة.
    # المقارنة بأول ٤٠ حرف بعد تسوية المسافات، ومفيش معلومة بتضيع — النص في المقدمة.
    if _sf and _body_ps:
        _key = re.sub(r'\s+', ' ', _sf).strip()[:40]
        _b0 = re.sub(r'\s+', ' ', str(_body_ps[0])).strip()
        if _key and _b0[:40] == _key:
            _body_ps = _body_ps[1:]
    for _p in _body_ps:
        _clean = str(_p).lstrip(' \u060c,.\u061b:!?\u2026-\u2013\u2014')
        _paras.append(e(_clean))
    for _i, _p in enumerate(_paras):
        out.append('<p>%s</p>' % _p)
        # موضع الإعلان بعد ثالث فقرة متن (المقدمة بقت أول فقرة، فالفهرس اتحرك واحد)
        if _i == 3:
            out.append(ad_slot('article-inline', 'ad-slot--inline'))
    out.append('</div>')
    out.append(ad_slot('article-footer', 'ad-slot--leaderboard'))
    if note:
        out.append(note)
    _sl = it.get('src_line') or {}
    _slu = str(_sl.get('url') or '').strip()
    _slt = str(_sl.get('title') or '').strip()
    if _slu.startswith('https://') and _slt:
        out.append('<p class="pnote psrc">%s <a href="%s" rel="noopener nofollow" target="_blank">%s</a></p>'
                   % (e(_sl.get('label') or 'الورقة الأصلية:'), e(_slu), e(_slt)))
    out.append('<div class="pfollow"><b>تابعوا الأسرار</b>'
               '<span>كل مادة بوقتها، والتصحيح منشور في سجله.</span>'
               '<a class="pbtn" href="%s" rel="noopener">يوتيوب</a>'
               '<a class="pbtn pbtn--line" href="/feed.xml">RSS</a></div>' % YT_URL)
    if tags:
        out.append('<div class="ptags"><span>الكلمات المفتاحية</span>'
                   + ''.join('<a href="/search/?q=%s">%s</a>' % (e(_q(t)), e(t)) for t in tags) + '</div>')
    if rel:
        out.append('<section class="prel"><h2>مواد متعلقة</h2><div class="prel-in">')
        out.append(p_lead(rel[0]))
        if len(rel) > 1:
            out.append('<div class="prel-sm">' + ''.join(p_item(x) for x in rel[1:3]) + '</div>')
        out.append('</div></section>')
    # على الهاتف يُخفى العمود الجانبي، فتصل المادة إلى نهايتها بلا شيء يقرأه القارئ بعده.
    # هنا «الأكثر قراءة» ومدخل القسم، وهما مخفيان على الشاشة العريضة حيث العمود قائم.
    if most:
        # العنوان يتبع المصدر زي باقي الصندوق (main 26/12 18:08): كان مثبّت على
        # «مختارات المحرر» حتى لما القايمة تبقى من العدّاد.
        out.append('<section class="pmob"><h2>%s</h2><ol class="pmob-l">' % MOST_TITLE
                   + ''.join('<li><a href="/news/%s/">%s</a></li>' % (i['slug'], e(i['headline']))
                             for i in most[:5]) + '</ol></section>')
    out.append('<a class="pmore pmore--sec" href="/section/%s/"><span>المزيد من قسم %s</span></a>'
               % (it['section'], e(SECNAME.get(it['section']) or it['section'])))
    out.append('</article><aside class="pside pside--story">')
    if most:
        out.append('<div class="pside-card"><h2>%s</h2>' % MOST_TITLE
                   + ''.join(p_most_item(i) for i in most[:8]) + '</div>')
    out.append(ad_slot('article-sidebar', 'ad-slot--box'))
    out.append('</aside></div>')
    return ''.join(out)

