# -*- coding: utf-8 -*-
"""قسم البث المباشر: صفحة فهرس + صفحة لكل ماتش + JSON قصير بيتقرا بالـpolling.

قاعدة المحتوى: النتيجة والمتابعة النصية بس. الفيديو مشغّل embed بيظهر **فقط**
لما ييجي مصدر رسمي مسموح بالتضمين (يوتيوب/فيسبوك الجهة صاحبة الحق)؛ لو مفيش،
الخانة بتتشال خالص - مفيش مشغّل فاضي ولا صورة مكانه.

الملفات بتتولد من content/live.json، وبتتكتب في مجلد البناء. نفس الدالة
بتستخدمها tools/live_fast.py وقت الماتش عشان التحديث يوصل في أقل من دقيقة
من غير إعادة بناء الموقع كله.
"""
import html
import json
import os
import re
import sys
import datetime
import urllib.request

TZ = datetime.timezone(datetime.timedelta(hours=2))
BRAND = 'الأسرار'
TAG = 'السر في الخبر'

# مسموح بالتضمين من دول بس: نطاق رسمي وصيغة embed
EMBED_ALLOW = (
    'https://www.youtube.com/embed/',
    'https://www.youtube-nocookie.com/embed/',
    'https://www.facebook.com/plugins/video.php',
)

AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def e(x):
    return html.escape(str(x or ''), quote=True)


def ar_num(n):
    return str(n).translate(AR_DIGITS)


def _dt(s):
    try:
        d = datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00').replace(' ', 'T'))
    except Exception:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=TZ)
    return d.astimezone(TZ)


def _clock(d):
    # ١٢ ساعة زي باقي الموقع (main 21/12 00:44): الموقع كله بيكتب «٩:٣٢ م»
    _h = d.hour % 12 or 12
    return '%s:%s %s' % (ar_num(_h), ar_num('%02d' % d.minute), 'ص' if d.hour < 12 else 'م')


def _day_label(d, now):
    delta = (d.date() - now.date()).days
    if delta == 0:
        return 'النهاردة'
    if delta == 1:
        return 'بكرة'
    if delta == -1:
        return 'إمبارح'
    return ar_num('%d/%d' % (d.day, d.month))


def load(path):
    try:
        with open(path, encoding='utf-8') as fh:
            doc = json.load(fh)
    except Exception:
        return {'updated': '', 'matches': []}
    if not isinstance(doc, dict):
        return {'updated': '', 'matches': []}
    doc.setdefault('matches', [])
    return doc


def video_ok(m):
    """الفيديو بيتحمّل بس من مصدر رسمي معلَّم ومسموح بالتضمين."""
    v = m.get('video') or {}
    if not isinstance(v, dict) or not v.get('official'):
        return ''
    url = str(v.get('url') or '').strip()
    if not any(url.startswith(p) for p in EMBED_ALLOW):
        return ''
    return url


def _countdown(ko, now):
    """عدّاد حقيقي بالوقت الفعلي، مش نص ثابت."""
    if not ko:
        return ''
    d = ko - now
    mins = int(d.total_seconds() // 60)
    if mins < 0:
        return 'بدأت'
    h, m = mins // 60, mins % 60
    if h and m:
        return 'بعد %s ساعة و%s دقيقة' % (ar_num(h), ar_num(m))
    if h:
        return 'بعد %s ساعة' % ar_num(h)
    return 'بعد %s دقيقة' % ar_num(m)


def _status_line(m):
    st = str(m.get('status') or 'scheduled')
    sc = m.get('score') or {}
    minute = m.get('minute')
    if st == 'live':
        tail = (' — الدقيقة %s' % ar_num(minute)) if minute not in (None, '') else ''
        return 'مباشر الآن' + tail
    if st in ('1H', 'first'):
        return 'الشوط الأول'
    if st in ('HT', 'half'):
        return 'بين الشوطين'
    if st in ('2H', 'second'):
        return 'الشوط الثاني'
    if st == 'ft':
        return 'انتهت'
    if st == 'postponed':
        return 'مؤجلة'
    ko = _dt(m.get('kickoff'))
    return ('البداية %s' % _clock(ko)) if ko else 'لم تبدأ'


def _score_block(m):
    sc = m.get('score') or {}
    h, a = sc.get('home'), sc.get('away')
    if h is None or a is None:
        ko = _dt(m.get('kickoff'))
        if ko:
            return '<div class="lv-score lv-kick" id="lv-score">%s</div>' % ar_num(_clock(ko))
        return '<div class="lv-score lv-kick" id="lv-score">— : —</div>'
    return '<div class="lv-score" id="lv-score"><b>%s</b><span>–</span><b>%s</b></div>' % (ar_num(h), ar_num(a))


CSS = """
.lv-wrap{max-width:760px;margin:0 auto;padding:18px 16px 40px}
.lv-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;border-bottom:1px solid #e6e0d4;padding-bottom:10px;margin-bottom:16px}
.lv-brand{font-weight:800;font-size:20px;color:#1a1a1a;text-decoration:none}
.lv-tag{font-size:12px;color:#8a7a55}
.lv-title{font-size:22px;font-weight:800;margin:6px 0 14px}
.lv-card{border:1px solid #e6e0d4;border-radius:10px;padding:14px;margin-bottom:12px;background:#fffdf8}
.lv-row{display:flex;align-items:center;justify-content:space-between;gap:10px}
.lv-team{font-weight:700;font-size:17px}
.lv-score{font-size:26px;font-weight:800;letter-spacing:1px;display:flex;gap:8px;align-items:baseline}
.lv-score span{color:#8a7a55;font-weight:400}
.lv-vs{font-size:15px;color:#8a7a55;font-weight:400}
.lv-meta{font-size:13px;color:#6b6b6b;margin-top:6px}
.lv-live{color:#b3261e;font-weight:700}
.lv-video{position:relative;width:100%;padding-top:56.25%;margin:0 0 16px;background:#000;border-radius:10px;overflow:hidden}
.lv-video iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.lv-note{font-size:12px;color:#6b6b6b;margin:-8px 0 16px}
.lv-note-row{font-size:12px;color:#6b6b6b;line-height:1.6;margin:-4px 14px 10px}
.lv-tl{list-style:none;padding:0;margin:0}
.lv-tl li{border-right:3px solid #d9c98f;padding:8px 12px 8px 0;margin-bottom:8px;background:#fffdf8}
.lv-min{font-weight:800;color:#8a7a55;font-size:13px;display:block}
.lv-upd{font-size:15px;line-height:1.7}
.lv-kind{font-size:12px;color:#b3261e;font-weight:700}
.lv-empty{color:#6b6b6b;padding:24px 0;text-align:center}
.lv-h2{font-size:17px;margin:20px 0 8px;font-weight:800}
.lv-daylabel{font-size:12.5px;color:#8a7a55;font-weight:700;margin:8px 0 6px}
.lv-comp{font-size:15px;font-weight:800;margin:22px 0 4px;padding-right:2px;border-right:3px solid #d9c98f;padding-right:8px}
.lv-row-live{border-color:#d9c98f;background:#fffaf0}
.lv-rc-side{display:flex;flex-direction:column;align-items:flex-start;gap:3px;min-width:64px}
.lv-rc-time{font-size:17px;font-weight:800;color:#1a1a1a;letter-spacing:.5px}
.lv-sc{font-size:19px;font-weight:800;letter-spacing:1px}
.lv-rc-live{font-size:11px;color:#b3261e;font-weight:800;white-space:nowrap}
.lv-row-card{padding:13px 15px}
.lv-stamp{margin:-6px 0 14px}
.lv-row-card{display:flex;align-items:center;justify-content:space-between;gap:10px;border:1px solid #e6e0d4;border-radius:10px;padding:11px 13px;margin-bottom:8px;background:#fffdf8;text-decoration:none;color:#1a1a1a}
.lv-rc-main{display:flex;flex-direction:column;gap:2px}
.lv-rc-side{display:flex;align-items:center;gap:8px}
.lv-pre{border:1px solid #e6e0d4;border-radius:10px;background:#fffdf8;padding:6px 14px;margin-bottom:6px}
.lv-pre-row{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid #f1ebdd;font-size:14px}
.lv-pre-row:last-child{border-bottom:0}
.lv-pre-k{color:#8a7a55;font-weight:700}
.lv-pre-v{font-weight:600;text-align:left}
.lv-kick{font-size:22px;color:#1a1a1a}
.lv-more{margin-top:22px;font-size:14px}
.lv-more a{color:#8a7a55;text-decoration:none;font-weight:700}
.lv-list a{color:#1a1a1a;text-decoration:none}
.lv-list a:hover{text-decoration:underline}
"""


def _shell(title, canonical, body, extra_head=''):
    return (
        '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>%s</title>'
        '<link rel="canonical" href="%s">'
        '<meta property="og:title" content="%s">'
        '<meta property="og:url" content="%s">'
        '<link rel="stylesheet" href="/assets/style.css">'
        '<style>%s</style>%s</head><body>'
        '<div class="lv-wrap">'
        '<div class="lv-head"><a class="lv-brand" href="/">%s</a>'
        '<span class="lv-tag"><a href="/" style="color:#8a7a55;text-decoration:none">الرئيسية</a>'
        ' · %s</span></div>%s</div></body></html>'
    ) % (e(title), e(canonical), e(title), e(canonical), CSS, extra_head, e(BRAND), e(TAG), body)


KIND_AR = {'corner': 'ركنية', 'var': 'فيديو', 'goal': 'هدف', 'ht': 'نهاية الشوط',
           'kickoff': 'انطلاق', 'card': 'كارت', 'sub': 'تبديل', 'lineup': 'تشكيل',
           'note': 'ملاحظة', 'half': 'نهاية الشوط', '2h': 'الشوط الثاني', '1h': 'الشوط الأول', 'ft': 'نهاية الماتش', 'full': 'نهاية الماتش'}


def _updates_html(m):
    ups = m.get('updates') or []
    if not ups:
        if _st(m) in DONE_ST:
            return '<div class="lv-empty">مفيش تحديثات نصية مسجّلة لهذا الماتش.</div>'
        return '<div class="lv-empty">المتابعة النصية هتبدأ مع صافرة البداية.</div>'
    rows = []
    for u in ups:
        minute = u.get('minute')
        min_txt = u.get('minute_label') or (('د %s' % ar_num(minute)) if minute not in (None, '') else '')
        kind = u.get('kind') or ''
        kind_txt = ('<span class="lv-kind">%s</span> ' % e(KIND_AR.get(kind, kind))) if kind else ''
        rows.append(
            '<li><span class="lv-min">%s</span><span class="lv-upd">%s%s</span></li>'
            % (e(min_txt), kind_txt, e(u.get('text')))
        )
    return '<ul class="lv-tl">%s</ul>' % ''.join(rows)


def match_payload(m):
    return {
        'id': m.get('id') or m.get('slug') or '',
        'status': m.get('status') or 'scheduled',
        'minute': m.get('minute'),
        'score': m.get('score') or {},
        'updated': m.get('updated') or '',
        'updates': m.get('updates') or [],
    }


def render_match(m, now, base, doc_updated='', canon=None):
    slug = m.get('id') or m.get('slug') or ''
    title = '%s × %s' % (m.get('home') or '', m.get('away') or '')
    comp = ' · '.join(x for x in (m.get('comp') or '', ar_num(m.get('round') or '')) if x)
    ko = _dt(m.get('kickoff'))
    st = str(m.get('status') or 'scheduled')
    live_cls = ' lv-live' if st == 'live' else ''
    head = (
        '<h1 class="lv-title">%s</h1>'
        '<div class="lv-card"><div class="lv-row">'
        '<span class="lv-team">%s</span>%s<span class="lv-team">%s</span>'
        '</div><div class="lv-meta%s">%s%s</div></div>'
    ) % (
        e(title),
        e(m.get('home') or ''), _score_block(m), e(m.get('away') or ''),
        live_cls,
        e(comp),
        (' · <span id="lv-badge">' + e(_status_line(m)) + '</span>'),
    )
    vid = video_ok(m)
    vblock = ''
    if vid:
        # عنوان ظاهر فوق الفيديو (main 23:17): القارئ لازم يعرف إنه ملخص رسمي ولمين
        _vt = str((m.get('video') or {}).get('title') or '').strip() or 'ملخص المباراة'
        vblock = ('<h2 class="lv-h2">%s</h2>'
                  '<div class="lv-video"><iframe src="%s" title="%s" allowfullscreen '
                  'allow="autoplay; encrypted-media; picture-in-picture" '
                  'referrerpolicy="strict-origin-when-cross-origin"></iframe></div>'
                  '<div class="lv-note">الفيديو من المصدر الرسمي صاحب الحق.</div>') % (e(_vt), e(vid), e(_vt))
    if ko:
        head += '<div class="lv-meta">%s — %s%s</div>' % (
            e(_day_label(ko, now)), e(_clock(ko)),
            (' · ' + e(m.get('venue'))) if m.get('venue') else '')
    pre = m.get('pre') or {}
    _pre_rows = []
    if m.get('round'):
        _pre_rows.append(('الجولة', ar_num(m.get('round'))))
    _ch = pre.get('channel') or m.get('channel') or ''
    if _ch and 'لم يُعلن' not in _ch:
        _pre_rows.append(('القناة الناقلة', _ch))
    _vn = pre.get('venue') or m.get('venue') or ''
    if _vn and 'لم يُعلن' not in _vn:
        _pre_rows.append(('الملعب', _vn))
    _ph, _pa = pre.get('home') or {}, pre.get('away') or {}
    if _ph.get('pts') is not None and _pa.get('pts') is not None:
        def _side(name, d):
            bits = []
            if d.get('pos') is not None:
                bits.append('المركز %s' % ar_num(d.get('pos')))
            if d.get('played') is not None:
                bits.append('%s مباريات' % ar_num(d.get('played')))
            if d.get('pts') is not None:
                bits.append('%s نقطة' % ar_num(d.get('pts')))
            if d.get('gf') is not None:
                bits.append('له %s' % ar_num(d.get('gf')))
            if d.get('ga') is not None:
                bits.append('عليه %s' % ar_num(d.get('ga')))
            return '%s: %s' % (e(name), ' · '.join(bits))
        _pre_rows.append(('الترتيب', _side(m.get('home') or '', _ph)))
        _pre_rows.append(('', _side(m.get('away') or '', _pa)))
        if _ph.get('last'):
            _pre_rows.append(('آخر ماتش — %s' % (m.get('home') or ''), _ph['last']))
        if _pa.get('last'):
            _pre_rows.append(('آخر ماتش — %s' % (m.get('away') or ''), _pa['last']))
        if _ph.get('coach'):
            _pre_rows.append(('المدرب — %s' % (m.get('home') or ''), _ph['coach']))
        if _pa.get('coach'):
            _pre_rows.append(('المدرب — %s' % (m.get('away') or ''), _pa['coach']))
    _pre = ''
    if st == 'scheduled' and (_pre_rows or ko):  # «قبل الماتش» مش على ماتش انتهى (main 21/12 00:44)
        rows = ''.join('<div class="lv-pre-row"><span class="lv-pre-k">%s</span>'
                       '<span class="lv-pre-v">%s</span></div>' % (e(k), e(v)) for k, v in _pre_rows)
        cd = ('<div class="lv-pre-row"><span class="lv-pre-k">البداية</span>'
              '<span class="lv-pre-v" id="lv-count">%s</span></div>' % e(_countdown(ko, now))) if (ko and st == 'scheduled') else ''
        _pre = '<h2 class="lv-h2">قبل الماتش</h2><div class="lv-pre">%s%s</div>' % (rows, cd)
    _u = _dt(m.get('updated') or doc_updated)
    if _u:
        # main 27/12 16:35: الوقت لوحده مضلل — التاريخ لازم يبقى جنبه.
        head += ('<div class="lv-meta lv-stamp" id="lv-stamp">آخر تحديث %s — %s · التوقيت بتوقيت القاهرة</div>'
                 % (_clock(_u), ar_num(_u.strftime('%Y-%m-%d'))))
    # بلوك المتابعة يختفي خالص لو مفيش تحديثات (main 21/12 14:18): صفحة فاضية أسوأ من بلوك ناقص
    _tl = _updates_html(m)
    # lv-empty = بلوك «مفيش تحديثات» الفاضي، فمالوش لازمة يتعرض خالص
    _tl_txt = '' if 'lv-empty' in _tl else re.sub(r'<[^>]+>', '', _tl).strip()
    # مكان تقرير الماتش (٣-٤ أسطر من ديسك الرياضة) — بيتعرض لما يوصل في live.json
    _rep = str(m.get('report') or '').strip()
    repblock = ''.join('<p>%s</p>' % e(_l.strip()) for _l in _rep.split('\n') if _l.strip())
    if repblock:
        repblock = '<div class="lv-report">%s</div>' % repblock
    # هدّافي الماتش لو متاحين
    scblock = ''
    _rows = []
    for _s in (m.get('scorers') or []):
        if isinstance(_s, dict):
            _who = str(_s.get('player') or _s.get('name') or '').strip()
            _min = str(_s.get('minute') or '').strip()
            _tm = str(_s.get('team') or '').strip()
            _t = (_tm + ': ' if _tm else '') + _who + (' ' + _min if _min else '')
        else:
            _t = str(_s)
        if _t.strip():
            _rows.append('<li>%s</li>' % e(_t.strip()))
    if _rows:
        scblock = '<h2 class="lv-h2">الهدافين</h2><ul class="lv-scorers">%s</ul>' % ''.join(_rows)
    # الملخص الرسمي: تحت التقرير، عنوان واضح، لودينج ليزي، ومتجاوب ١٠٠٪ (main 21/12 14:39)
    _emb = m.get('embed') or {}
    _vid = str((_emb or {}).get('video_id') or '').strip() if isinstance(_emb, dict) else ''
    eblock = ''
    if _vid and _emb.get('link_only'):
        # صاحب الحق بيمنع التضمين على النطاق ده، فبنحط لينك للفيديو الرسمي بدل مشغل مكسور
        _ch = str(_emb.get('channel') or '').strip()
        _wu = str(_emb.get('watch_url') or '').strip()
        eblock = ('<h2 class="lv-h2">الملخص الرسمي</h2>'
                  '<p class="lv-link"><a href="%s" target="_blank" rel="noopener">شاهد الملخص الرسمي على يوتيوب</a>%s</p>') % (
            e(_wu), (' — قناة ' + e(_ch)) if _ch else '')
        _vid = ''
    if _vid:
        _et = str(_emb.get('title') or 'الملخص الرسمي').strip()
        _ch = str(_emb.get('channel') or '').strip()
        eblock = ('<h2 class="lv-h2">الملخص الرسمي</h2>'
                  '<div class="lv-video"><iframe src="https://www.youtube.com/embed/%s" title="%s" '
                  'loading="lazy" frameborder="0" allow="accelerometer; autoplay; clipboard-write; '
                  'encrypted-media; gyroscope; picture-in-picture; web-share" '
                  'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe></div>'
                  '<div class="lv-note">الملخص الرسمي من قناة %s.</div>') % (
            e(_vid), e(_et), e(_ch or 'صاحب الحق'))
    # لينك خبر الماتش لو موجود على الموقع
    _slug = str(m.get('story') or m.get('news_slug') or '').strip()
    stblock = ('<a class="lv-tag" href="/news/%s/">الخبر الكامل عن الماتش</a>' % e(_slug)) if _slug else ''
    body = (
        '<a class="lv-tag" href="/live/">كل الماتشات</a>'
        + head + _pre + repblock + scblock
        + eblock
        + ((('<h2 class="lv-title" style="font-size:17px">المتابعة النصية</h2>'
             '<div id="lv-tl">%s</div>') % _tl) if _tl_txt else '')
        # الملخص الرسمي تحت التايم لاين (main 22:50): النتيجة والتايم لاين أهم من الفيديو
        + ('' if eblock else vblock) + stblock
    )
    # التحديث الذاتي: الملف الصغير بيتقرا كل 20 ثانية، ولو الـupdated اتغير بنعيد الرسم
    js = """
(function(){
  var el=document.getElementById('lv-tl'); if(!el) return;
  var MID=%s, cur=%s;
  var RAW='https://raw.githubusercontent.com/alasrar-alkubra/alasrar-alkubra.github.io/main/content/live.json';
  function ar(n){var A='\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669';return String(n).replace(/[0-9]/g,function(d){return A[+d];});}
  function draw(d){
    if(!d||!d.updates||!d.updates.length) return;
    var out='<ul class="lv-tl">';
    for(var i=0;i<d.updates.length;i++){var u=d.updates[i];
      var mn=u.minute_label?u.minute_label:((u.minute===null||u.minute===undefined||u.minute==='')?'':('د '+ar(u.minute)));
      var KN={'corner':'ركنية','var':'فيديو','goal':'هدف','ht':'نهاية الشوط','kickoff':'انطلاق','card':'كارت','sub':'تبديل','lineup':'تشكيل','note':'ملاحظة','2h':'الشوط الثاني','1h':'الشوط الأول','ft':'نهاية الماتش'};
      var k=u.kind?('<span class="lv-kind">'+(KN[u.kind]||u.kind)+'</span> '):'';
      out+='<li><span class="lv-min">'+mn+'</span><span class="lv-upd">'+k+(u.text||'')+'</span></li>';}
    el.innerHTML=out+'</ul>';
  }
  function live(d){
    var sd=document.getElementById('lv-score');
    var st=d.status||'';
    if(sd){
      var sc=d.score||{};
      var has=sc.home!==null&&sc.home!==undefined&&sc.away!==null&&sc.away!==undefined;
      if(has&&st!=='scheduled'&&st!=='pre'){
        sd.className='lv-score';
        sd.innerHTML='<b>'+ar(sc.home)+'</b><span>–</span><b>'+ar(sc.away)+'</b>';
      }
    }
    var bd=document.getElementById('lv-badge');
    if(bd){
      var map={'scheduled':'البداية','pre':'البداية','live':'مباشر الآن','1H':'الشوط الأول','HT':'بين الشوطين','2H':'الشوط الثاني','ft':'انتهت','postponed':'مؤجلة'};
      if(map[st]!==undefined) bd.textContent=map[st];
    }
  }
  function apply(d){
    if(!d) return;
    if(d.status||d.score) live(d);
    if(!d.updated||d.updated===cur) return;
    cur=d.updated; draw(d);
    var st=document.getElementById('lv-stamp');
    if(st){var t=new Date(d.updated); if(!isNaN(t)) st.textContent='آخر تحديث '+ar(('0'+t.getHours()).slice(-2))+':'+ar(('0'+t.getMinutes()).slice(-2))+' — '+ar(t.getFullYear())+'-'+ar(('0'+(t.getMonth()+1)).slice(-2))+'-'+ar(('0'+t.getDate()).slice(-2))+' · التوقيت بتوقيت القاهرة';}
  }
  function tick(){
    fetch(RAW+'?t='+Date.now(),{cache:'no-store'})
      .then(function(r){ if(!r.ok) throw 0; return r.json(); })
      .then(function(doc){
        var m=(doc.matches||[]).filter(function(x){return x.id===MID;})[0];
        if(m) apply({updated:m.updated||doc.updated,updates:m.updates,status:m.status,score:m.score});
      })
      .catch(function(){
        fetch('live.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json();}).then(apply).catch(function(){});
      });
  }
  var KO=%s;
  function cd(){
    var el2=document.getElementById('lv-count'); if(!el2||!KO) return;
    var d=(new Date(KO)).getTime()-Date.now();
    if(isNaN(d)) return;
    var mins=Math.floor(d/60000);
    if(mins<0){el2.textContent='بدأت';return;}
    var h=Math.floor(mins/60), m=mins%%60;
    el2.textContent = h&&m ? ('بعد '+ar(h)+' ساعة و'+ar(m)+' دقيقة') : (h? ('بعد '+ar(h)+' ساعة') : ('بعد '+ar(m)+' دقيقة'));
  }
  cd(); setInterval(cd,30000);
  setInterval(tick,20000);
})();
""" % (json.dumps(str(m.get('id') or '')), json.dumps(str(m.get('updated') or doc_updated or '')),
       json.dumps(str(m.get('kickoff') or '')))
    # السكربت لازم ينزل آخر الصفحة: في الـhead كان بيلاقي #lv-tl لسه مش موجود
    # فيرجّع من أول سطر وما بيجدولش أي تحديث (اتأكد 16/12 18:09: الصفحة ما بتتحدثش).
    extra = '<script>%s</script>' % js
    page = _shell('%s — نتايج وماتشات | %s' % (title, BRAND), canon or (base + '/live/%s/' % slug), body + extra, '')
    return page, json.dumps(match_payload(m), ensure_ascii=False, indent=1)


WDAYS = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد']


def _day_badge(d, now):
    delta = (d.date() - now.date()).days
    if delta == 0:
        return 'النهاردة'
    if delta == 1:
        return 'بكرة'
    if delta == -1:
        return 'إمبارح'
    return '%s %s' % (WDAYS[d.weekday()], ar_num(d.day))


LIVE_ST = ('live', '1h', '2h', 'ht', 'et', 'pens')
DONE_ST = ('ft', 'postponed', 'cancelled', 'awarded')

# حارس العرض (main 20/12 20:07): الملف اليدوي وقف يوم كامل، فالصفحة كانت بتقول «مباشر»
# على ماتشات خلصت من ٢٤ ساعة. القواعد: مفيش «مباشر» ولا سكور من ملف أقدم من ٤٥ دقيقة،
# وماتش بدأ من أكتر من ٤ ساعات ولسه بلا نتيجة مؤكدة يتشال من العرض.
STALE_MIN = 45
# التحذير الظاهر على الصفحة لساعة واحدة بس: الملف أقدم من ٦ ساعات (main 20/12 23:08).
# قبل كده سطر معلومات عادي بوقت آخر تحديث — التحذير اللي بيظهر دايمًا بيبقى ضوضاء.
WARN_MIN = 360
DROP_AFTER_MIN = 240
SRC_MIN_LEN = 3
MAX_AGE_MIN = 2880  # صفحة البث بتعرض آخر ٤٨ ساعة بس (main 20/12 20:25)


def _src_ok(m):
    """السكور من غير مصدر مكتوب = مش سكور (main 20/12 20:22)."""
    return len(str(m.get('source') or '').strip()) >= SRC_MIN_LEN


def _guard(ms, doc_updated, now):
    """يرجّع (ماتشات محروسة، هل الملف قديم). الملف بلا وقت تحديث = قديم."""
    upd = _dt(doc_updated)
    _upd_age = None if upd is None else (now - upd).total_seconds() / 60.0
    # ختم في المستقبل (أكتر من ٥ دقايق) = مش موثوق، نعتبره قديم (main 20/12 20:37)
    stale = True if _upd_age is None else (_upd_age > STALE_MIN or _upd_age < -5)
    out = []
    for m in ms:
        m = dict(m)
        # صف من غير وقت انطلاق: نستعمل التاريخ المكتوب في الصف عشان نافذة الـ٤٨ ساعة تشتغل عليه (main 20/12 20:25)
        ko = _dt(m.get('kickoff')) or _dt(m.get('date'))
        st = str(m.get('status') or 'scheduled').strip().lower()
        mins = ((now - ko).total_seconds() / 60.0) if ko else None
        if mins is not None and mins > MAX_AGE_MIN:
            continue
        if mins is not None and mins > DROP_AFTER_MIN and st not in DONE_ST:
            continue
        sc0 = m.get('score') or {}
        if sc0.get('home') is not None and sc0.get('away') is not None and not _src_ok(m):
            continue
        if stale and (st in LIVE_ST or st == 'started'):
            m['status'] = 'unavailable'
            m['score'] = {}
            m['minute'] = None
        out.append(m)
    return out, stale


def _st(m):
    return str(m.get('status') or 'scheduled').strip().lower()


def _is_live(st):
    return st in LIVE_ST


def _effective(m, now):
    """الحالة من الوقت الحقيقي مش من نص الملف (main 19/12 18:50): بدأ من أقل من
    ١٢٠ دقيقة → جارٍ الآن، أكتر → انتهت، لسه → الميعاد."""
    m = dict(m)
    ko = _dt(m.get('kickoff'))
    st = str(m.get('status') or 'scheduled').strip().lower()
    if not ko or m.get('hold'):
        # ماتش معلَّق بقرار الديسك (ميعاد غير مؤكد): الحالة تفضل زي ما هي، مش نخمّن
        return m
    mins = (now - ko).total_seconds() / 60.0
    if st in ('live', '1h', '2h', 'ht', 'et', 'pens'):
        if mins >= 120:
            m['status'] = 'ft'
            if m.get('minute') in (None, ''):
                m['minute'] = 90
    elif st in ('', 'scheduled', 'upcoming'):
        # «مباشر» من التغذية بس. الوقت بيقول «بدأ» أو «انتهت»، ومش بيخترع مباشر
        # (main 19/12 19:08: ١١ «جارٍ الآن» على صفحة واحدة رقم مش معقول).
        if mins >= 120:
            m['status'] = 'ft'
        elif mins >= 0:
            m['status'] = 'started'
    return m


def _state_label(m):
    st = _st(m)
    if _is_live(st):
        return 'جارٍ الآن'
    if st == 'started':
        ko = _dt(m.get('kickoff'))
        return ('بدأ %s' % _clock(ko)) if ko else 'بدأت'
    if st == 'ft':
        return 'انتهت'
    if st == 'postponed':
        return 'مؤجلة'
    if st in ('cancelled', 'awarded'):
        return 'ملغاة'
    if st == 'unavailable':
        return 'غير متاح'
    return ''


def _match_row(m, now):
    slug = m.get('id') or m.get('slug') or ''
    st = str(m.get('status') or 'scheduled')
    ko = _dt(m.get('kickoff'))
    when = _clock(ko) if ko else ''
    dayb = _day_badge(ko, now) if ko else ''
    comp = ' · '.join(x for x in (m.get('comp') or '', ar_num(m.get('round') or '')) if x)
    badge = '<span class="lv-live">مباشر</span>' if st == 'live' else ''
    score = _score_block(m) if st in ('live', 'ft') else ''
    meta = ' · '.join(x for x in (e(comp), e(dayb), e(when)) if x)
    return (
        '<a class="lv-row-card" href="/live/%s/">'
        '<span class="lv-rc-main"><span class="lv-team">%s × %s</span>'
        '<span class="lv-meta">%s</span></span>'
        '<span class="lv-rc-side">%s%s</span></a>'
    ) % (e(slug), e(m.get('home') or ''), e(m.get('away') or ''), meta, badge, score)


def _group_by_day(ms, now):
    buckets = []
    seen = []
    for m in sorted(ms, key=lambda x: (_dt(x.get('kickoff')) or now)):
        ko = _dt(m.get('kickoff'))
        key = ko.date().isoformat() if ko else 'unknown'
        if key not in seen:
            seen.append(key)
            buckets.append((key, ko, []))
        for b in buckets:
            if b[0] == key:
                b[2].append(m)
                break
    return buckets


def _has_page(m):
    return bool(m.get('live') or m.get('page'))


# صفحات الماتشات الكبيرة (main 21/12 13:58): /match/<id>/ لكل ماتش منتهي كبير،
# تتبني وقت البناء من نفس live.json — من غير جافاسكريبت عشان تتفهرس.
BIG_IDS = set()


BIG_EG = ('الأهلي', 'الزمالك', 'بيراميدز', 'المصري', 'الإسماعيلي', 'المنتخب')
BIG_EU = ('ريال مدريد', 'برشلونة', 'أرسنال', 'مانشستر سيتي', 'مانشستر يونايتد',
          'ليفربول', 'بايرن', 'إنتر', 'ميلان')


def _big_tier(m):
    # ترتيب الأهمية: ١ أندية مصرية، ٢ نهائي/سوبر، ٣ أندية أوروبا الكبيرة
    if str(m.get('status') or '').lower() != 'ft':
        return 0
    sc = m.get('score') or {}
    if sc.get('home') is None or sc.get('away') is None:
        return 0
    t = (m.get('home') or '') + ' ' + (m.get('away') or '')
    comp = m.get('comp') or ''
    if any(c in t for c in BIG_EG):
        return 1
    if 'نهائي' in comp or 'السوبر' in comp:
        return 2
    if any(c in t for c in BIG_EU):
        return 3
    return 0


def pick_big(ms, n=10):
    c = [(_big_tier(m), m) for m in (ms or [])]
    c = [(t, m) for (t, m) in c if t and m.get('id')]
    c.sort(key=lambda x: str(x[1].get('kickoff') or ''), reverse=True)
    c.sort(key=lambda x: x[0])
    return [m for (_, m) in c[:n]]


def _row(m, now, linked):
    st = _st(m)
    ko = _dt(m.get('kickoff'))
    when = _clock(ko) if ko else 'لم يُعلن'
    comp_round = ar_num(m.get('round') or '')
    score = ''
    sc = m.get('score') or {}
    lab = _state_label(m)
    if st in ('ft', 'postponed', 'cancelled', 'awarded', 'started') or _is_live(st):
        if sc.get('home') is not None and sc.get('away') is not None:
            score = '<span class="lv-sc">%s – %s</span>' % (ar_num(sc['home']), ar_num(sc['away']))
        _has_num = sc.get('home') is not None and sc.get('away') is not None
        if st == 'ft' and not _has_num:
            # «انتهت» ادّعاء لماتش مفيش له نتيجة مسجّلة — نقول الحقيقة (main 21/12 00:34)
            lab = 'لسه بلا نتيجة'
        if lab:
            _cls = 'lv-rc-live' if _is_live(st) else 'lv-rc-time'
            score = '<span class="%s">%s</span>' % (_cls, e(lab)) + score
        if st == 'started' and not sc.get('home'):
            pass
    venue = (m.get('venue') or '').strip()
    chan = (m.get('channel') or '').strip()
    _un = 'لم يُعلن'
    _v = '' if (not venue or _un in venue) else e(venue)
    _c = e(chan) if (chan and _un not in chan) else ''  # «لم يُعلن» مكررة = ضوضاء (main 21/12 00:44)
    if _v and _c:
        tail = '%s · %s' % (_v, _c)
    elif _v:
        tail = _v
    elif _c:
        tail = _c
    else:
        tail = ''
    meta = ' · '.join(x for x in (e(comp_round), tail) if x)
    main = ('<span class="lv-rc-main"><span class="lv-team">%s × %s</span>'
            '<span class="lv-meta">%s</span></span>') % (e(m.get('home') or ''), e(m.get('away') or ''), meta)
    if score and ko and not (st == 'started' and lab):
        side = score + '<span class="lv-rc-time">%s</span>' % e(when)
    else:
        side = score or '<span class="lv-rc-time">%s</span>' % e(when)
    _mid = str(m.get('id') or '')
    if _mid and _mid in BIG_IDS:
        linked = True
    if linked:
        side += ('<span class="lv-rc-live">بث مباشر ←</span>' if _is_live(st)
                 else '<span class="lv-rc-time">التفاصيل ←</span>')
        _cls2 = 'lv-row-card lv-row-live' if _is_live(st) else 'lv-row-card'
        _href = ('/match/%s/' % e(_mid)) if (_mid in BIG_IDS) else ('/live/%s/' % e(_mid))
        card = ('<a class="%s" href="%s">%s'
                '<span class="lv-rc-side" data-mid="%s">%s</span></a>') % (
            _cls2, _href, main, e(m.get('id') or ''), side)
    else:
        card = ('<div class="lv-row-card">%s<span class="lv-rc-side" data-mid="%s">%s</span></div>') % (
            main, e(m.get('id') or ''), side)
    _nt = (m.get('note') or '').strip()
    if _nt:
        card += '<div class="lv-note-row" data-note="%s">%s</div>' % (e(m.get('id') or ''), e(_nt))
    return card


INDEX_REFRESH_JS = """
<script>
(function(){
  var RAW='https://raw.githubusercontent.com/alasrar-alkubra/alasrar-alkubra.github.io/main/content/live.json';
  var LIVE=['live','1h','2h','ht','et','pens'], DONE=['ft','postponed','cancelled','awarded'];
  var STALE=false;
  function ar(n){var A='\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669';return String(n).replace(/[0-9]/g,function(d){return A[+d];});}
  function clk(iso){var d=new Date(iso); if(isNaN(d)) return '';
    var h=d.getHours(), m=d.getMinutes();
    return ar(('0'+h).slice(-2))+':'+ar(('0'+m).slice(-2));}
  function side(m){
    var st=String(m.status||'scheduled').toLowerCase(), sc=m.score||{}, out='';
    if(st==='unavailable'){return '<span class="lv-rc-time">غير متاح</span>';}
    var isLIVE=LIVE.indexOf(st)>=0, isDONE=DONE.indexOf(st)>=0;
    var ko0=new Date(m.kickoff||'');
    if(!isNaN(ko0)){ var mins0=(Date.now()-ko0.getTime())/60000;
      if(isLIVE && (STALE || mins0>=120)){ isLIVE=false; isDONE=false; st='unavailable'; }
    }
    if(isLIVE) out+='<span class="lv-rc-live">\u0645\u0628\u0627\u0634\u0631</span>';
    else if(st==='ft') out+='<span class="lv-rc-time">\u0627\u0646\u062a\u0647\u062a</span>';
    else if(st==='postponed') out+='<span class="lv-rc-time">\u0645\u0624\u062c\u0644\u0629</span>';
    else if(st==='unavailable') out+='<span class="lv-rc-time">غير متاح</span>';
    var _src=String(m.source||'').replace(/^\s+|\s+$/g,'');
    if((isLIVE||isDONE) && sc.home!=null && sc.away!=null && _src.length>=3)
      out+='<span class="lv-sc">'+ar(sc.home)+' \u2013 '+ar(sc.away)+'</span>';
    if(m.live && m.live.minute!=null && isLIVE) out+='<span class="lv-rc-time">'+ar(m.live.minute)+'</span>';
    if(m.kickoff && (isLIVE||isDONE)) out+='<span class="lv-rc-time">'+clk(m.kickoff)+'</span>';
    if(!out) out='<span class="lv-rc-time">'+clk(m.kickoff)+'</span>';
    if(m.live) out+=(isLIVE?'<span class="lv-rc-live">\u0628\u062b \u0645\u0628\u0627\u0634\u0631 \u2190</span>':'<span class="lv-rc-time">\u0627\u0644\u062a\u0641\u0627\u0635\u064a\u0644 \u2190</span>');
    return out;
  }
  function draw(doc){
    var ms=(doc&&doc.matches)||[];
    var _u=(doc&&doc.updated)?new Date(doc.updated):null;
    STALE=(!_u)||isNaN(_u)||((Date.now()-_u.getTime())/60000>45);
    var _seen={};
    for(var _k=0;_k<ms.length;_k++){ if(ms[_k]&&ms[_k].id) _seen[ms[_k].id]=1; }
    var _all=document.querySelectorAll('[data-mid]');
    for(var _q=0;_q<_all.length;_q++){
      var _mid=_all[_q].getAttribute('data-mid');
      if(_mid && !_seen[_mid]){
        var _row=_all[_q].closest?_all[_q].closest('.lv-row-card'):null;
        if(_row) _row.style.display='none';
      }
    }
    for(var i=0;i<ms.length;i++){
      var m=ms[i], el=document.querySelector('[data-mid="'+m.id+'"]');
      if(el) el.innerHTML=side(m);
      var nt=document.querySelector('[data-note="'+m.id+'"]');
      if(nt){ var _t=String(m.note||'').replace(/^\s+|\s+$/g,''); nt.textContent=_t; nt.style.display=_t?'':'none'; }
    }
    /* الختم بيجي من وقت البناء في الصفحة نفسها؛ ملف البيانات مبيغيّروش (main 19/12 18:50) */
  }
  function tick(){
    fetch(RAW+'?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json();})
      .then(draw).catch(function(){});
  }
  tick(); setInterval(tick,25000);
})();
</script>
"""

def _fixtures_generated_at(root):
    """وقت توليد ملف المواعيد — بيحدد مين الأحدث في الدمج (main 24/12 10:29)."""
    doc = load(os.path.join(root, 'content/fixtures.json'))
    v = str(doc.get('generated_at') or '').strip()
    return _dt(v) if v else None


def _fixture_rows(root):
    """مواعيد الأسبوع من content/fixtures.json: تُعرض في «المواعيد» ولا تُنشئ صفحات ماتش."""
    doc = load(os.path.join(root, 'content/fixtures.json'))
    rows = []
    for m in doc.get('matches') or []:
        date = str(m.get('date') or '').strip()
        t = str(m.get('time_cairo') or '').strip()
        home = str(m.get('home') or '').strip()
        away = str(m.get('away') or '').strip()
        if not (len(date) == 10 and date[4] == '-' and t and home and away):
            continue
        if str(m.get('status') or '').strip().lower() not in ('upcoming', 'scheduled', ''):
            continue
        rows.append({'id': '', 'match_id': m.get('match_id') or m.get('fixture_id') or '',
                     'home_id': m.get('home_id') or '', 'away_id': m.get('away_id') or '',
                     'comp': m.get('competition') or 'ماتشات',
                     'round': m.get('round') or '', 'home': home, 'away': away,
                     'kickoff': '%sT%s:00+02:00' % (date, t[:5]),
                     'venue': m.get('venue') or '', 'channel': m.get('channel') or '',
                     'status': 'scheduled', 'score': {}, 'live': False,
                     'video': None, 'updates': [], 'from_fixtures': True})
    return rows


def _fill_results(root, ms, now):
    """نتايج من ملف المواعيد تملأ الفراغات بس (main 22/12 09:39).

    النتيجة اللي في الفيد هي الأصل: أي ماتش عنده سكور في live.json مايتلمسش،
    حتى لو ملف المواعيد قال رقم تاني. الصف اللي جاي من الديسك بيتعلّم بمصدره
    (source='fixtures') لأن السكور من غير مصدر مكتوب بيترمي في _guard.
    """
    import sys
    path = os.path.join(root, 'content/fixtures.json')
    if not os.path.exists(path):
        print('live results: SKIPPED - content/fixtures.json is not there', file=sys.stderr)
        return ms
    doc = load(path)
    rows = doc.get('yesterday_fill') or []
    filled, skipped = [], []
    for r in rows:
        home = str(r.get('home') or '').strip()
        away = str(r.get('away') or '').strip()
        date = str(r.get('date') or '').strip()
        score = str(r.get('score') or '').strip().replace('–', '-').replace('—', '-')
        if not (home and away and date and score):
            continue
        bits = [b.strip() for b in score.split('-')]
        if len(bits) != 2 or not all(b.isdigit() for b in bits):
            skipped.append('%s-%s (score %r)' % (home, away, score))
            continue
        h, a = int(bits[0]), int(bits[1])
        cand = None
        for m in ms:
            if str(m.get('home') or '').strip() != home:
                continue
            if str(m.get('away') or '').strip() != away:
                continue
            ko = _dt(m.get('kickoff')) or _dt(m.get('date'))
            if ko and ko.date().isoformat() != date:
                continue
            cand = m
            break
        if cand is None:
            skipped.append('%s-%s (not in the feed)' % (home, away))
            continue
        sc = cand.get('score') or {}
        if sc.get('home') is not None and sc.get('away') is not None:
            continue  # الفيد عنده نتيجة: مايغلبوش
        cand['score'] = {'home': h, 'away': a}
        cand['status'] = 'ft'
        cand['source'] = 'fixtures'
        cand['score_source'] = 'fixtures'
        filled.append('%s %d-%d %s' % (home, h, a, away))
    print('live results: %d filled from fixtures%s%s'
          % (len(filled), (': ' + ', '.join(filled)) if filled else '',
             (' | skipped: ' + ', '.join(skipped)) if skipped else ''),
          file=sys.stderr)
    return ms


_ALIAS = [None]


def _norm_team(name):
    return re.sub(r'\s+', ' ', str(name or '').strip())


def _club_aliases(root):
    """الاسم آخر خيار في الدمج (main 24/12 10:01): content/club-aliases.json هو
    المرجع الوحيد للاختلافات الإملائية — مفيش قاموس تاني مكتوب هنا."""
    if _ALIAS[0] is not None:
        return _ALIAS[0]
    out = {}
    doc = load(os.path.join(root, 'content/club-aliases.json')) or {}
    for c in (doc.get('clubs') or []):
        if not isinstance(c, dict):
            continue
        canon = _norm_team(c.get('canonical'))
        if not canon:
            continue
        for v in [canon] + list(c.get('variants') or []):
            n = _norm_team(v)
            if n:
                out[n] = canon
    _ALIAS[0] = out
    return out


def _has_match_page(root, m):
    mid = str(m.get('id') or '').strip()
    if not mid:
        return False
    return os.path.exists(os.path.join(root, 'docs', 'match', mid, 'index.html'))


def _fixture_keys(root, m, alias):
    """مفاتيح الماتش كلها (main 24/12 10:01): match_id، ثم home_id+away_id+اليوم،
    والاسم آخر خيار ومن club-aliases.json بس. بنولّد كل المفاتيح المتاحة للماتش
    ونعتبره مكرر لو أي مفتاح منهم اتطابق — لأن الصف الجاي من الودجت مش دايماً
    حامل نفس نوع المفتاح اللي في الفيد."""
    keys = set()
    mid = str(m.get('match_id') or m.get('fixture_id') or '').strip()
    if mid:
        keys.add(('mid', mid))
    hid = str(m.get('home_id') or '').strip()
    aid = str(m.get('away_id') or '').strip()
    ko = _dt(m.get('kickoff')) or _dt(m.get('date'))
    day = ko.date().isoformat() if ko else ''
    if hid and aid and day:
        keys.add(('ids', hid, aid, day))
    h = _norm_team(m.get('home'))
    a = _norm_team(m.get('away'))
    if day and (h or a):
        keys.add(('names', alias.get(h, h), alias.get(a, a), day))
    return keys


def _merge_fixtures(root, ms, now, days=7, live_updated=None):
    """مواعيد ١٧→٢٤ (main 17:50): سحب fixtures.json تتجمع على مواعيد live.json بلا تكرار وبلا صفحات جديدة.

    الدمج بمُعرِّف ثابت (main 24/12 10:01): match_id، ثم home_id+away_id+اليوم،
    والاسم آخر خيار ومن club-aliases.json بس. نفس الماتش = كارت واحد.
    """
    alias = _club_aliases(root)
    # مين الأحدث؟ ملف المواعيد ولا الفيد؟ (main 24/12 10:29) الاسم مش معيار للأحدثية.
    _fx_gen = _fixtures_generated_at(root)
    _live_upd = _dt(live_updated) if live_updated else None
    _fx_newer = bool(_fx_gen) and (not _live_upd or _fx_gen >= _live_upd)
    _src_fx = 'fixtures(%s)' % (_fx_gen.isoformat() if _fx_gen else '-')
    _src_lv = 'live(%s)' % (_live_upd.isoformat() if _live_upd else '-')
    _n_dedup = [0]
    idx = {}
    for _i, _m in enumerate(ms):
        for _k in _fixture_keys(root, _m, alias):
            idx.setdefault(_k, _i)
    horizon = now.date() + datetime.timedelta(days=days)
    for m in _fixture_rows(root):
        ko = _dt(m.get('kickoff'))
        if not ko or ko.date() < now.date() or ko.date() > horizon:
            continue
        keys = _fixture_keys(root, m, alias)
        _j = None
        for _k in keys:
            if _k in idx:
                _j = idx[_k]
                break
        if _j is not None:
            _kept = ms[_j]
            if _fx_newer:
                _row = dict(m)
                if not _row.get('id') and _kept.get('id'):
                    _row['id'] = _kept['id']
                ms[_j] = _row
                for _k2 in list(keys) + list(_fixture_keys(root, _kept, alias)):
                    idx[_k2] = _j
                print('fixture dedup: %s kept=%s dropped=%s (%s | %s)'
                      % (str(_row.get('id') or _row.get('match_id') or '-'), _src_fx, _src_lv,
                         _kept.get('home'), m.get('home')), file=sys.stderr)
            else:
                print('fixture dedup: %s kept=%s dropped=%s (%s | %s)'
                      % (str(_kept.get('id') or m.get('match_id') or '-'), _src_lv, _src_fx,
                         _kept.get('home'), m.get('home')), file=sys.stderr)
            _n_dedup[0] += 1
            continue
        for _k in keys:
            idx[_k] = len(ms)
        ms.append(m)
    if _n_dedup[0]:
        print('fixture dedup: %d row(s) merged from 2 sources' % _n_dedup[0], file=sys.stderr)
    ms.sort(key=lambda x: _dt(x.get('kickoff')) or now)
    return ms


def render_index(doc, now, base, stale=False):
    ms = doc.get('matches') or []
    live = [m for m in ms if _is_live(_st(m))]
    soon = [m for m in ms if _st(m) not in LIVE_ST and _st(m) not in DONE_ST]
    done = [m for m in ms if _st(m) in DONE_ST]
    # سطر معلومات عادي بوقت ملف النتايج، والتحذير لملف أقدم من ٦ ساعات بس (main 20/12 23:08)
    _upd = _dt(doc.get('updated')) or now
    _age = (now - _upd).total_seconds() / 60.0
    _warn = _age > WARN_MIN or _age < -5
    stamp = 'آخر تحديث للنتايج: %s — %s' % (_clock(_upd), ar_num(_upd.strftime('%Y-%m-%d')))

    parts = ['<h1 class="lv-title">مواعيد الماتشات والنتايج</h1>']
    if _warn:
        # صياغة البانر (main 22/12 09:55): الفيد المباشر واقف، لكن اللي معروض مؤكد
        # ومصدره مسجّل. البانر يفضل، بس يقول الفرق بدل ما يقول للقارئ إن اللي قدامه مش مؤكد.
        parts.append('<div class="lv-stale">التحديث التلقائي للنتايج واقف من %s. '
                     'النتايج المعروضة مؤكدة ومصدرها مسجّل، والنتايج الجديدة هتتأخر لحد ما '
                     'التحديث يرجع. الماتشات اللي كانت شغالة بتظهر «غير متاح» لحد ما '
                     'النتيجة تتأكد من مصدر.</div>' % e(ar_num(_upd.strftime('%Y-%m-%d %H:%M'))))
    if stamp:
        parts.append('<div class="lv-meta lv-stamp">%s · التوقيت بتوقيت القاهرة</div>' % e(stamp))

    if live:
        parts.append('<h2 class="lv-h2">شغال دلوقتي</h2>')
        parts += [_row(m, now, _has_page(m)) for m in live]

    feat = [m for m in soon if m.get('feature')]
    if feat:
        fm = feat[0]
        soon = [m for m in soon if m is not fm]
        parts.append('<h2 class="lv-h2">أهم ماتش النهاردة</h2>')
        parts.append(_row(fm, now, _has_page(fm)))

    if soon:
        parts.append('<h2 class="lv-h2">المواعيد</h2>')
        comps = []
        for m in soon:
            c = m.get('comp') or 'ماتشات'
            if c not in comps:
                comps.append(c)
        for c in comps:
            group = [m for m in soon if (m.get('comp') or 'ماتشات') == c]
            parts.append('<div class="lv-comp">%s</div>' % e(c))
            for key, ko, day_group in _group_by_day(group, now):
                label = _day_badge(ko, now) if ko else 'لم يُعلن'
                parts.append('<div class="lv-daylabel">%s</div>' % e(label))
                parts += [_row(m, now, _has_page(m)) for m in day_group]

    # main 26/12 08:48: ملف النتايج واقف = مفيش نتايج قديمة على الصفحة خالص.
    if done and not _warn:
        parts.append('<h2 class="lv-h2">نتايج</h2>')
        for m in sorted(done, key=lambda x: (_dt(x.get('kickoff')) or now), reverse=True):
            parts.append(_row(m, now, _has_page(m)))

    if not ms:
        parts.append('<div class="lv-empty">مفيش ماتشات مضافة دلوقتي.</div>')

    parts.append('<div class="lv-more"><a href="/section/riyada/">أخبار الرياضة كلها ←</a></div>')
    parts.append(INDEX_REFRESH_JS)
    return _shell('مواعيد الماتشات والنتايج | %s' % BRAND, base + '/live/', ''.join(parts))


def band(doc, now):
    """شريط الرئيسية: بيظهر بس لو فيه ماتش مباشر أو ماتش النهاردة."""
    ms = doc.get('matches') or []
    live = [m for m in ms if str(m.get('status')) == 'live']
    today = [m for m in ms if str(m.get('status')) == 'scheduled'
             and _dt(m.get('kickoff')) and _dt(m.get('kickoff')).date() == now.date()]
    pick = live or today
    if not pick:
        return ''
    m = pick[0]
    slug = m.get('id') or m.get('slug') or ''
    ko = _dt(m.get('kickoff'))
    if str(m.get('status')) == 'live':
        line = _status_line(m)
        pref = 'بث مباشر:'
    else:
        line = 'النهاردة %s' % (_clock(ko) if ko else '')
        pref = 'ماتش النهاردة:'
    sc = m.get('score') or {}
    score = ''
    if sc.get('home') is not None and sc.get('away') is not None:
        score = ' %s – %s' % (ar_num(sc['home']), ar_num(sc['away']))
    _inner = ('<span style="font-weight:800">%s %s × %s%s</span>'
              '<span style="font-size:13px;color:#b3261e;font-weight:700">%s</span>') % (
        e(pref), e(m.get('home') or ''), e(m.get('away') or ''), e(score), e(line))
    _style = ('display:flex;gap:10px;align-items:center;justify-content:space-between;'
              'border:1px solid #e6e0d4;border-radius:10px;padding:10px 14px;margin:0 0 14px;'
              'text-decoration:none;background:#fffdf8')
    # الشريط كان بيربط دايمًا، فماتش بلا صفحة = ٤٠٤ من الرئيسية (main 21/12 00:44)
    if _has_page(m):
        return '<a class="lv-band" href="/live/%s/" style="%s">%s</a>' % (e(slug), _style, _inner)
    return '<div class="lv-band" style="%s">%s</div>' % (_style, _inner)


def render_all(root, dist, base, now=None):
    """يكتب /live/ و/live/<id>/ و/live/<id>/live.json تحت مجلد البناء."""
    now = now or datetime.datetime.now(TZ)
    doc = load(os.path.join(root, 'content/live.json'))
    # تقارير الماتشات من ديسك الرياضة في ملف مستقل (main 21/12 14:20):
    # live.json بيتولّد من الفيد، فأي حقل تحريري لازم يبقى بره الملف ده.
    try:
        _reps = load(os.path.join(root, 'content/match-reports.json'))
        _rl = _reps.get('reports') if isinstance(_reps, dict) else _reps
        _rmap = {}
        for _r in (_rl or []):
            _mid = str((_r or {}).get('match_id') or '').strip()
            if _mid:
                _rmap[_mid] = _r
        for _m in (doc.get('matches') or []):
            _r = _rmap.get(str(_m.get('id') or ''))
            if not _r:
                continue
            if not str(_m.get('report') or '').strip():
                _m['report'] = str(_r.get('report') or '').strip()
            if not str(_m.get('story') or '').strip() and str(_r.get('story') or '').strip():
                _m['story'] = str(_r.get('story') or '').strip()
            if not (_m.get('scorers') or []) and (_r.get('scorers') or []):
                _m['scorers'] = _r.get('scorers')
    except Exception:
        pass
    # الملخصات الرسمية القابلة للتضمين (main 21/12 14:39) — ملف مستقل برضه
    try:
        _embf = load(os.path.join(root, 'content/match-embeds.json'))
        _el = _embf.get('embeds') if isinstance(_embf, dict) else _embf
        _emap = {}
        for _x in (_el or []):
            _mid = str((_x or {}).get('match_id') or '').strip()
            if _mid and str((_x or {}).get('video_id') or '').strip():
                _emap[_mid] = _x
        for _m in (doc.get('matches') or []):
            _x = _emap.get(str(_m.get('id') or ''))
            if _x and not _m.get('embed'):
                _m['embed'] = _x
    except Exception:
        pass
    # المواعيد ١٧→٢٤: سحب fixtures.json تُضاف للعرض وحده (بلا صفحات ماتش جديدة)
    doc['matches'] = _merge_fixtures(root, doc.get('matches') or [], now, live_updated=doc.get('updated'))
    try:
        doc['matches'] = _fill_results(root, doc['matches'], now)
    except Exception as _fexc:
        print('live results: SKIPPED - %r' % (_fexc,), file=sys.stderr)

    doc['matches'], _stale = _guard(doc['matches'], doc.get('updated'), now)
    doc['matches'] = [_effective(m, now) for m in doc['matches']]
    global BIG_IDS
    BIG_IDS = {m.get('id') for m in pick_big(doc['matches'], 10) if m.get('id')}
    # السايت ماب بيقرا القائمة دي بدل ما يحسبها تاني (live.json بيتغير في نص البناء)
    try:
        with open(os.path.join(dist, 'live-big.json'), 'w', encoding='utf-8') as _bf:
            json.dump({'ids': sorted(BIG_IDS)}, _bf)
    except Exception:
        pass
    out = os.path.join(dist, 'live')
    os.makedirs(out, exist_ok=True)
    written = []
    idx = os.path.join(out, 'index.html')
    with open(idx, 'w', encoding='utf-8') as fh:
        fh.write(render_index(doc, now, base, stale=_stale))
    written.append(idx)
    for m in doc.get('matches') or []:
        if not _has_page(m):
            continue
        slug = m.get('id') or m.get('slug') or ''
        if not slug:
            continue
        d = os.path.join(out, slug)
        os.makedirs(d, exist_ok=True)
        page, payload = render_match(m, now, base, now.isoformat())
        with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write(page)
        with open(os.path.join(d, 'live.json'), 'w', encoding='utf-8') as fh:
            fh.write(payload)
        written += [os.path.join(d, 'index.html'), os.path.join(d, 'live.json')]
    # صفحات /match/<id>/ للماتشات الكبيرة المنتهية (main 21/12 13:58): HTML ثابت بلا جافاسكريبت
    for m in doc.get('matches') or []:
        _mid = str(m.get('id') or '')
        if _mid not in BIG_IDS:
            continue
        md = os.path.join(dist, 'match', _mid)
        os.makedirs(md, exist_ok=True)
        _page, _ = render_match(m, now, base, now.isoformat(), canon=base + '/match/%s/' % _mid)
        with open(os.path.join(md, 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write(_page)
        written.append(os.path.join(md, 'index.html'))
    return written, band(doc, now)
