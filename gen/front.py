"""الصفحة الأولى الجديدة: هيكل صحيفة، من نفس بيانات البناء الحقيقية.

تُركَّب من طبقة العرض بدل تعديل كود البناء: نلتقط المواد التي يمرّرها البناء
إلى مكوّنات الواجهة (الخبر الرئيسي، بلوكات الأقسام، شريط العاجل، الفيديو،
مختارات المحرر) ثم نرسم الصفحة من جديد عند كتابة index.html.

قواعد ثابتة: كل كارت بصورة (حقيقية أو عامة)، ممنوع أي رسمة على أي كارت،
ولا كارت من غير صورة، ولا بلوك فارغ. أي خطأ هنا لا يوقف البناء: الصفحة
القديمة تُكتب كما هي.
"""
import os
import re
import sys
import json
import hashlib

_R = None
_D = {}
_ORIG = {}

# صور عامة محايدة (بلا وجوه) من مكتبة /assets/fallback/ — آخر ملاذ لكارت بلا صورة
GENERIC = [
    'cairo-sultan-hassan.jpg', 'city-traffic.jpg', 'al-azhar.jpg', 'felucca-nile.jpg',
    'electricity-pylon.jpg', 'factory-egypt.jpg', 'data-center.jpg', 'dollar-note.jpg',
    'bread-loaves.jpg', 'ambulance-egypt.jpg', 'damietta-nile.jpg', 'airport-apron.jpg',
]

BAD_PREFIX = ('/assets/explain/', '/assets/frames/', '/assets/og/')
BAD_SUB = ('10-al-asrar-logo', '14-favicon', '15-favicon', 'pwa-', 'neutral.jpg')


def _is_photo(src):
    s = str(src or '')
    if not s or not s.startswith('/'):
        return False
    if s.startswith(BAD_PREFIX):
        return False
    for b in BAD_SUB:
        if b in s:
            return False
    return s.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))


# فريم مصري على خبر مش مصري ممنوع (main 20/12 06:46): الرئيسية بتتبني من هنا،
# و١٧-build بيبني الصفحات، فالقاعدة لازم تكون في الاتنين.
_EG_HINTS = ('neutral-eg-', 'egypt', 'giza', 'alexandria', 'cairo', 'nile',
             'suez', 'banha', 'aswan', 'luxor', 'parliament-of-egypt', 'city-traffic')


def _is_eg_img(p):
    _n = str(p or '').rsplit('/', 1)[-1].lower()
    return any(_h in _n for _h in _EG_HINTS)


def _story_eg(it):
    if str((it or {}).get('section') or '') == 'misr':
        return True
    _head = str((it or {}).get('headline') or '')
    return any(_w in _head for _w in ('مصر', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المصري'))



# عدّاد صور الواجهة (main 24/12 23:16): السطر بيتطبع في آخر البناء عشان يفضل
# في build-notes — عدّاد بيطبع بدري ما حدش بيشوفه.
_PH_COUNT = {'source': 0, 'section': 0, 'typographic': 0}


def _report_front_photos():
    try:
        print('front photos: %d source, %d section, %d typographic'
              % (_PH_COUNT['source'], _PH_COUNT['section'], _PH_COUNT['typographic']),
              file=sys.stderr)
    except Exception:
        pass


_AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def _ard(txt):
    """main 26/12 05:33: أي رقم في عنوان أو نص عربي يظهر عربي-هندي في العرض."""
    return str(txt or '').translate(_AR_DIGITS)


_SP_CRED = {}


def _sp_credit(slug):
    """كريدت صورة المصدر من content/source-photos.json (main 27/12 10:33)."""
    if 'v' not in _SP_CRED:
        _d = {}
        try:
            _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            with open(os.path.join(_root, 'content', 'source-photos.json'), encoding='utf-8') as _fh:
                for _k, _v in (json.load(_fh).get('cards') or {}).items():
                    _c = str((_v or {}).get('credit') or '').strip()
                    if _c:
                        _d[str(_k).strip()] = re.sub(r'^الصورة:\s*', '', _c)
        except Exception:
            _d = {}
        _SP_CRED['v'] = _d
    return _SP_CRED['v'].get(str(slug or '').strip(), '')


def _credit(it, src):
    """main 26/12 05:33: الكريدت على كارت الرئيسية، مش على صفحة الخبر بس.
    main 27/12 10:33: «الأسرار» ممنوع تبقى كريدت صورة. صورة مش بتاعتنا ما تتكتبش
    باسمنا: الكارت ياخد كريدت صورة المصدر من source-photos.json، ولو مفيش يسكت.
    الترتيب: كريدت محرر على الخبر، وبعده كريدت صورة المصدر، وبعده اسم المصدر، وبعده سكوت."""
    if not str(src or '').startswith('/assets/news/'):
        return ''
    for k in ('img_credit_short', 'img_credit'):
        v = str(it.get(k) or '').strip()
        if v:
            return v[:40]
    v = _sp_credit(it.get('slug'))
    if v:
        return v[:40]
    for k in ('source_name', 'img_source'):
        v = str(it.get(k) or '').strip()
        if v and v not in ('الأسرار', 'قناة الأسرار'):
            return v[:40]
    u = str(it.get('source_url') or it.get('url') or '')
    m = re.match(r'https?://(?:www\.)?([^/]+)', u)
    if m:
        return m.group(1)
    return ''


_GRAPHIC_CACHE = {}


def _is_graphic(src):
    """main 26/12 04:57: صورة المصدر اللي أصلها جرافيك/رسمة مش صورة حقيقية.

    «أشرف» بيرفض الرسمة على الكارت زي ما بيرفض الفريم المصري على خبر أجنبي.
    القايمة في content/graphic-photos.json بأسماء الملفات.
    """
    if 'v' not in _GRAPHIC_CACHE:
        _files = set()
        try:
            _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            with open(os.path.join(_root, 'content', 'graphic-photos.json'), encoding='utf-8') as _fh:
                _files = set(str(x) for x in (json.load(_fh).get('files') or []))
        except Exception:
            _files = set()
        _GRAPHIC_CACHE['v'] = _files
    return str(src or '').rsplit('/', 1)[-1] in _GRAPHIC_CACHE['v']


def _fresh(items, now, hours=24):
    """main 26/12 04:57: أي بلوك على الرئيسية بيعرض «أحدث» لازم يبقى من آخر ٢٤ ساعة.

    خبر من ٢١ ديسمبر في بلوك «أحدث الأخبار» يوم ٢٦ بيضلّل القارئ. اللي أقدم من ٢٤
    ساعة بيتشال من البلوك، ولو البلوك فضل فاضي بيتشال خالص.
    """
    out = []
    for i in items or []:
        if not isinstance(i, dict):
            continue
        dt = i.get('dt')
        if dt is None or now is None:
            continue
        try:
            age_h = (now - dt).total_seconds() / 3600.0
        except Exception:
            continue
        if -1.0 <= age_h <= hours:
            out.append(i)
    return out


class _Used(object):
    """صور مستخدمة على الصفحة: ممنوع نفس الصورة على كارتين لخبرين مختلفين."""

    def __init__(self):
        self.imgs = set()
        self.count = {}

    def _take(self, f):
        self.imgs.add(f)
        self.count[f] = self.count.get(f, 0) + 1
        return f

    def _pool(self, it):
        # main 26/12 04:40: جدول القسم نفسه وبس. ممنوع مكتبة قسم تاني — فريم رياضة على
        # خبر سياسي هو نفس غلط الفريم المصري على خبر أجنبي. اللي مفيش له فريم حر في
        # جدول قسمه بياخد الختم، وبعدها الكارت التايبوجرافي (سقف الختم في _cap_seals).
        return ['/assets/fallback/' + f for f in _section_photos(it)]

    def _ok_img(self, v, it):
        _eg_ok = _story_eg(it)
        return (_is_photo(v) and v not in self.imgs and not _is_graphic(v)
                and (_eg_ok or not _is_eg_img(v)))

    def pick(self, it):
        # main 28/12 00:25: صورة الكارت = صورة الصفحة. صفحة الخبر بتقرا page_image
        # قبل image (render.p_story)، والكارت لازم يقرا بنفس الترتيب — وإلا القارئ
        # بيدخل يلاقي صورة تانية. صورة المصدر الحقيقية تغلب في الحالتين.
        for k in ('image', 'front_image', 'thumb', 'page_image'):
            v = str(it.get(k) or '')
            if v.startswith('/assets/news/') and self._ok_img(v, it):
                return self._take(v), False
        for k in ('page_image', 'image', 'front_image', 'thumb'):
            v = str(it.get(k) or '')
            if self._ok_img(v, it):
                return self._take(v), False
        cands = [c for c in self._pool(it) if self._ok_img(c, it)]
        for c in cands:
            if c not in self.imgs:
                return self._take(c), True
        # (main 31/12 10:54) جدول القسم بيخلص بسرعة: سياسة ٦ فريم · تكنولوجيا وسيارات ١٢ ·
        # حوادث ١٣ · عربي ١٩ وكثير منها مصري فبيتشال لخبر غير مصري. والنتيجة كانت ليد
        # قسم بلا صورة وفيه ٩٢٠ فريم على الديسك. السلسلة بقت:
        #   نفس القسم ← «أحدث الأخبار» ← أي فريم حر من أي قسم (بعد كل الفلاتر) ← تايبوجرافي.
        # والختم خرج من السلسلة: لوجو مش صورة خبر — كارت بالختم = «محتاج صورة».
        for _sec_key in ('akhbar', None):
            _pool2 = (_section_photos({'section': _sec_key}) if _sec_key else _all_frames())
            for c in ['/assets/fallback/' + f for f in _pool2]:
                if c not in self.imgs and self._ok_img(c, it):
                    return self._take(c), True
        return '', True


def _plain(s):
    return re.sub(r'<[^>]+>', '', str(s or '')).strip()


def _dek(it, words=28):
    sf = _plain(it.get('standfirst'))
    if sf:
        return sf
    body = it.get('ed_body') or []
    if isinstance(body, str):
        body = [body]
    for p in body:
        t = _plain(p)
        if len(t) > 40:
            parts = t.split()
            return ' '.join(parts[:words]) + ('…' if len(parts) > words else '')
    return ''


def _cap(it, generic):
    if generic:
        return 'صورة تعبيرية'
    c = _plain(it.get('img_caption'))
    return c


def _img(src, alt='', w=800, h=450, eager=False):
    return ('<img src="%s" alt="%s" width="%d" height="%d" loading="%s" '
            'referrerpolicy="no-referrer">'
            % (_R.e(src), _R.e(alt), w, h, 'eager' if eager else 'lazy'))


def _typo(it, small=False):
    """كارت تايبوجرافي (main 23/12 17:32): بدل فريم صورة موضوع على خبر بلا صورة مصدر.
    لون القسم + اسمه، والعنوان في الكارت العادي — محايد وما بيضلّش."""
    sec = _R.secname(it)
    if small:
        return ('<span class="f2-typo f2-typo--th" data-sec="%s"><b>%s</b></span>'
                % (_R.e(it['section']), _R.e(sec)))
    # العنوان بيتكتب تحت البلوك (h3/h1)، فما يتكررش جوه البلوك (main 23/12 18:39)
    return ('<span class="f2-typo" data-sec="%s"><b>%s</b></span>'
            % (_R.e(it['section']), _R.e(sec)))


def _own_photo(it):
    """عنده صورة مصدر حقيقية؟ (main 23/12 19:00)"""
    return any(str(it.get(k) or '').startswith('/assets/news/')
               for k in ('image', 'front_image', 'thumb'))


def _thumb(it, used, cls='f2-th'):
    src, gen = used.pick(it)
    if gen or not src:
        # النسخة الصغيرة: شريط لون + اسم القسم، من غير أي مساحة صورة فاضية
        return '<span class="%s %s--typo">%s</span>' % (cls, cls, _typo(it, small=True))
    return ('<span class="%s">%s</span>' % (cls, _img(src, '', 160, 120)))


def _thumb_lead(it, used, cls='f2-th'):
    """main 28/12 00:11: المصغّر في أول مكانين من الستة لازم يبقى صورة، وفريم جدول
    القسم مقبول هنا (مش مكتبة قسم تاني). الختم مش صورة كارت — لو مفيش فريم حر
    نرجع للشريط التايبوجرافي بدل ما نعرض الختم."""
    src, gen = used.pick(it)
    if not src or src.endswith('/assets/lib/neutral.jpg'):
        return '<span class="%s %s--typo">%s</span>' % (cls, cls, _typo(it, small=True))
    return '<span class="%s">%s</span>' % (cls, _img(src, '', 160, 120))


def _card(it, used, cls='f2-card'):
    src, gen = used.pick(it)
    cap = _cap(it, gen)
    caph = ('<span class="f2-cap">%s</span>' % _R.e(cap)) if cap else ''
    # main 26/12 04:40: الترتيب المعتمد: فريم من جدول قسمه، وبعدها الختم، وبعدها الكارت
    # التايبوجرافي. ممنوع فريم من مكتبة قسم تاني (used.pick بتنفّذ ده).
    _typo_card = not src
    if _typo_card:
        _PH_COUNT['typographic'] += 1
    elif gen:
        _PH_COUNT['section'] += 1
    else:
        _PH_COUNT['source'] += 1
    _cred = '' if _typo_card else _credit(it, src)
    _m = _typo(it) if _typo_card else _img(src, '', 800, 450)
    if _cred and not _typo_card:
        _m = _m.replace('<img ', '<img title="الصورة: %s" ' % _R.e(_cred), 1)
    if _typo_card:
        # كارت تايبوجرافي مالوش صورة: مايتكتبش تحته «صورة تعبيرية»
        caph = ''
    _credl = ('<span class="f2-cred">الصورة: %s</span>' % _R.e(_cred)) if _cred else ''
    return ('<article class="%s"><a href="/news/%s/">'
            '<span class="f2-card-m">%s</span>'
            '<h3>%s</h3>%s%s'
            '<div class="f2-meta"><span class="f2-chip">%s</span>'
            '<time datetime="%s">%s</time></div></a></article>'
            % (cls, it['slug'], _m,
               _R.e(_ard(it['headline'])), caph, _credl,
               _R.e(_R.secname(it)), _R.iso(it['dt']), _R.when(it['dt'])))


def _prices():
    """شريط الأسعار: آخر قراءة معلنة في البناء، لا رقم مخترع. لو الملف غاب، الشريط يغيب."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # القراءة اليومية أولًا، والسناب شوت القديم بديل بس (main 23/12 17:32)
    for name in ('prices-build.json', 'prices-fallback.json'):
        p = os.path.join(root, 'content', name)
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        egp = d.get('egp')
        xau = d.get('xau')
        xag = d.get('xag')
        if not (egp or xau or xag):
            continue
        rows = []
        if egp:
            try:
                rows.append(('الدولار', _fmt(float(egp), 2), 'ج.م'))
            except Exception:
                pass
        if xau:
            try:
                rows.append(('الذهب', _fmt(float(xau), 0), 'دولار/أونصة'))
            except Exception:
                pass
        if xag:
            try:
                rows.append(('الفضة', _fmt(float(xag), 2), 'دولار/أونصة'))
            except Exception:
                pass
        if not rows:
            continue
        ts = str(d.get('ts') or d.get('as_of') or '').strip()
        # الشريط يغيب لو الرقم قديم (main 23/12 17:32)
        if _stale_price(d, ts):
            continue
        _legs = d.get('legs') or {}
        def _leg(name):
            return str((_legs.get(name) or {}).get('source') or '').strip()
        _lab = {}
        for _k, _nm in (('egp', 'الدولار'), ('xau', 'الذهب'), ('xag', 'الفضة')):
            _lg = _legs.get(_k) or {}
            _lbl = str(_lg.get('label') or '').strip()
            if _lbl:
                _lab[_nm] = _lbl
            elif _k == 'egp':
                _lab[_nm] = 'الدولار (المركزي)' if 'cbe' in _leg('egp').lower() else 'الدولار'
        rows = [(_lab.get(a, a), b, c) for a, b, c in rows]
        cells = ''.join('<div class="f2-pr"><span>%s</span><b>%s</b><i>%s</i></div>'
                        % (_R.e(a), _R.e(b), _R.e(c)) for a, b, c in rows)
        return ('<div class="f2-prices"><a class="f2-prices-in" href="/prices/">'
                + cells +
                '<div class="f2-pr f2-pr--note"><span>آخر قراءة</span><b>%s</b>'
                '<i>الأسعار لحظيًا في صفحة الأسعار</i></div></a></div>' % _R.e(_when(ts)))
    return ''


def _stale_price(d, ts):
    """الشريط يغيب لو الرقم أقدم من ٢٤ ساعة أو المصدر قال إنه بايت (main 23/12 17:32)."""
    try:
        if d.get('stale') or d.get('fx_stale'):
            return True
        _legs = d.get('legs') or {}
        _ages = []
        for _k in ('egp', 'xau', 'xag'):
            _lg = _legs.get(_k) or {}
            if _lg.get('stale'):
                return True
            _t = str(_lg.get('as_of') or '').strip()
            if _t:
                _ages.append(_hours_old(_t))
        if _ages:
            return min(_ages) > 24
        return _hours_old(ts) > 24 if ts else False
    except Exception:
        return False


def _hours_old(ts):
    import datetime as _dt
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?', str(ts or ''))
    if not m:
        return 0
    y, mo, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh = int(m.group(4) or 0)
    mi = int(m.group(5) or 0)
    try:
        then = _dt.datetime(y, mo, dd, hh, mi, tzinfo=_dt.timezone.utc)
    except Exception:
        return 0
    now = _dt.datetime.now(_dt.timezone.utc)
    return (now - then).total_seconds() / 3600.0


def _when(ts):
    if not ts:
        return 'البناء الحالي'
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', ts)
    if not m:
        return ts
    months = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو',
              'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
    try:
        return '%s %s' % (_R.ar(int(m.group(3))), months[int(m.group(2)) - 1])
    except Exception:
        return ts


# (main 1/1 13:40) رقم مقتبس من نص بيتنشر زي ما اتكتب — مفيش فاصل آلاف عليه.
# رقم الموقع بيحسبه بنفسه (زي الأسعار هنا) ممكن يتنسّق: الفاصل بيساعد القارئ
# وما بيغيّرش معلومة. رقم قانون أو قضية أو قرار مقتبس = تغيير شكله تغيير لمعناه.
def _fmt(v, d=0):
    s = ('%.' + str(d) + 'f') % v
    whole, _, frac = s.partition('.')
    whole = '{:,}'.format(int(whole)).replace(',', '٬')
    out = whole if not frac else whole + '٫' + frac
    trans = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
    return out.translate(trans)


def _ticker(items):
    if not items:
        return ''
    _brk = any((_D['now'] - i['dt']).total_seconds() <= 90 * 60 for i in items)
    lab = 'عاجل' if _brk else 'آخر الأخبار'
    row = ''.join('<a href="/news/%s/"><time dir="ltr">%s</time>%s</a><span class="f2-dot">•</span>'
                  % (i['slug'], _R.when(i['dt']), _R.e(i['headline'])) for i in items[:5])
    return ('<div class="f2-ticker" aria-label="%s"><span class="f2-tag">%s</span>'
            '<div class="f2-tk"><div class="f2-tk-in">%s%s</div></div>'
            '<a class="f2-tk-all" href="/urgent/">كل العاجل</a></div>'
            % (_R.e(lab), _R.e(lab), row, row))


def _lead(it, used):
    dek = _dek(it)
    dekh = ('<p class="f2-dek">%s</p>' % _R.e(dek)) if dek else ''
    _txt = ('<div class="f2-big-t"><span class="f2-chip f2-chip--red">%s</span>'
            '<h1><a href="/news/%s/">%s</a></h1>%s'
            '<div class="f2-meta"><time datetime="%s">%s</time><span class="f2-dot">·</span>'
            '<span>%s</span></div></div>'
            % (_R.e(_R.secname(it)), it['slug'], _R.e(it['headline']), dekh,
               _R.iso(it['dt']), _R.clock(it['dt']), _R.e(_R.day(it['dt']))))
    # main 28/12 00:11: الكارت النصّي في الصدارة ممنوع. الخبر اللي ملهوش صورة مصدر
    # ياخد فريم جدول قسمه ويظهر معلنًا «صورة تعبيرية» — زي صفحة الخبر نفسها بالظبط،
    # بدل ما يفضل عنوان على أبيض في وش الصفحة. الكارت النصّي يبقى آخر ملاذ لو
    # جدول القسم خلص (ساعتها الفريم بيرجع الختم، والختم مش صورة هيرو).
    src, gen = used.pick(it)
    # (main 28/12 10:26 ثم 10:36) الرئيسي عمره ما يبقى بفريم قسم: صورة الخبر نفسه بس.
    # لو الصورة جاية من جدول القسم (gen) أو من الختم، الرئيسي يبقى كارت نصّي بلا صورة —
    # مش جلوب ولا فريم. صورة المصدر لما توصل من مكتب الصور بتظهر لوحدها.
    if gen or not src or src.endswith('/assets/lib/neutral.jpg'):
        return '<article class="f2-big f2-big--text">%s</article>' % _txt
    cap = _cap(it, gen)
    caph = ('<figcaption class="f2-cap">%s</figcaption>' % _R.e(cap)) if cap else ''
    return ('<article class="f2-big"><a class="f2-big-m" href="/news/%s/">'
            '<figure>%s%s</figure></a>%s</article>'
            % (it['slug'], _img(src, '', 960, 540, eager=True), caph, _txt))


def _six(items, used):
    if not items:
        return ''
    # (main 30/12 21:07) النافذة بقت ١٢ ساعة: حاجة من بعد الضهر تحت «مختارات» مقبولة،
    # وحاجة من الصبح تحت أي عنوان مش مقبولة. (كانت ٦ ساعات.)
    # (main 30/12 20:32) العمود بقى «مختارات»: مفيش مادة أقدم من النافذة، والترتيب
    # جواه زي ما هو (قسم ثم عمر). لو النافذة خلّت أقل من كارتين، نكمّل من الأحدث
    # بغض النظر عن القسم — العمود مايفضلش فاضي ولا كارتين. الهيرو والشريط
    # و«أحدث الأخبار» ما بيتغيّروش.
    _now6 = _D.get('now') or _R.now()

    def _age6(i):
        try:
            return max(0.0, (_now6 - i['dt']).total_seconds() / 3600.0)
        except Exception:
            return 999.0

    _win = [i for i in items if _age6(i) <= 12.0]
    if len(_win) < 2:
        _out = [i for i in items if i not in _win]
        _out.sort(key=_age6)
        _win = _win + _out[:2 - len(_win)]
    items = _win
    _seen6 = set()
    _u6 = []
    for _i in items:
        _s = _i.get('slug') or ''
        if _s in _seen6:
            continue
        _seen6.add(_s)
        _u6.append(_i)
    items = _u6
    lis = []
    for _n, it in enumerate(items[:6]):
        if _own_photo(it):
            _li_cls, _media = '', _thumb(it, used)
        elif _n < 2:
            # main 28/12 00:11: أول مكانين في الستة داخلين في «أول ٣ أماكن» على الرئيسية،
            # فلازم يكون معاهم صورة. اللي ملهوش صورة مصدر ياخد فريم جدول قسمه.
            _li_cls, _media = '', _thumb_lead(it, used)
        else:
            _li_cls = ' class="f2-six-i--typo" data-sec="%s"' % _R.e(it['section'])
            _media = ''
        lis.append('<li%s><a href="/news/%s/">%s<span class="f2-six-t">'
                   '<span class="f2-chip">%s</span><h3>%s</h3>'
                   '<time datetime="%s">%s</time></span></a></li>'
                   % (_li_cls, it['slug'], _media, _R.e(_R.secname(it)),
                      _R.e(it['headline']), _R.iso(it['dt']), _R.when(it['dt'])))
    if not lis:
        return ''
    return ('<div class="f2-pick"><div class="f2-pick-h"><h2>مختارات</h2></div>'
            '<ul class="f2-six">%s</ul></div>' % ''.join(lis))


def _section(slug, title, items, used):
    if not items:
        return ''
    lead = items[0]
    src, gen = used.pick(lead)
    cap = _cap(lead, gen)
    caph = ('<span class="f2-cap">%s</span>' % _R.e(cap)) if cap else ''
    if gen or not src:
        # كارت تايبوجرافي مالوش صورة: مايتكتبش تحته «صورة تعبيرية» (main 23/12 17:32)
        caph = ''
    _cred = '' if (gen or not src) else _credit(lead, src)
    if _cred:
        caph += '<span class="f2-cred">الصورة: %s</span>' % _R.e(_cred)
    titles = ''.join('<li><a href="/news/%s/">%s<span class="f2-sec-t">%s</span></a></li>'
                     % (i['slug'], '<span class="f2-sec-dot"></span>', _R.e(_ard(i['headline'])))
                     for i in items[1:4])
    return ('<section class="f2-sec"><div class="f2-sec-h"><h2><a href="/section/%s/">%s</a></h2>'
            '<a class="f2-more" href="/section/%s/">المزيد</a></div>'
            '<div class="f2-sec-in"><article class="f2-card f2-card--sec"><a href="/news/%s/">'
            '<span class="f2-card-m">%s</span><h3>%s</h3>%s'
            '<div class="f2-meta"><time datetime="%s">%s</time></div></a></article>'
            '<ul class="f2-titles">%s</ul></div></section>'
            % (slug, _R.e(title), slug, lead['slug'],
               (_typo(lead) if (gen or not src) else _img(src, '', 800, 450).replace(
                   '<img ', '<img title="الصورة: %s" ' % _R.e(_cred), 1) if _cred else
                (_typo(lead) if (gen or not src) else _img(src, '', 800, 450))),
               _R.e(_ard(lead['headline'])), caph, _R.iso(lead['dt']), _R.when(lead['dt']), titles))


def _vids(vids, used):
    vids = [v for v in (vids or []) if v.get('video_id')][:4]
    if not vids:
        return ''
    cards = ''.join('<li><a href="/news/%s/"><span class="f2-vth">' 
                    '<img src="/assets/news/yt-%s.jpg" alt="" width="480" height="360" '
                    'loading="lazy" referrerpolicy="no-referrer"><span class="f2-play"></span></span>'
                    '<span class="f2-vh">%s</span></a></li>'
                    % (v['slug'], v['video_id'], _R.e(v['headline'])) for v in vids)
    yt = _R.e(getattr(_R, 'YT_URL', 'https://www.youtube.com/')) 
    return ('<section class="f2-vband"><div class="f2-vh2"><h2>فيديو · قناة الأسرار</h2>'
            '<a class="f2-more" href="' + yt + '" rel="noopener">كل الفيديو</a></div>'
            '<ul class="f2-vrow">' + cards + '</ul></section>')
  
 
def build(now):
    hero = _D.get('hero') or ([], [], None, None)
    hero_items, secondary, vid, most = hero[0], hero[1], hero[2], hero[3]
    blocks = _D.get('blocks') or []
    ticker = _D.get('ticker') or []
    vids = _D.get('vids') or []
    _D['now'] = now
    used = _Used()
    if not hero_items:
        return ''
    # الهيرو = أول سلايد في الترتيب، مهما كان (main 24/12 03:10).
    # الترتيب في 17-build.py بقى: وقته مقروء، وجوه آخر ٢٤ ساعة، وأعلى أهمية —
    # ولو بلا صورة مصدر يبقى هيرو نصّي. ممنوع نبدّله بسلايد عنده صورة: ده اللي
    # كان بيرجّع خبر عمره ٣ أيام لوش الصفحة لمجرد إنه مصوّر (main 24/12 03:39).
    lead = hero_items[0]
    out = ['<div class="f2">']
    out.append(_ticker(ticker))
    out.append('<div class="f2-lead">%s%s</div>' % (_lead(lead, used), _six(secondary, used))) 
    out.append(_prices()) 
    seen = {lead['slug']}
    seen |= {i['slug'] for i in (secondary or [])[:6]}
    # أحدث الأخبار: أحدث ٤ مواد لم تظهر فوق — من نفس المواد الحقيقية للبناء
    pool = []
    _lists = [[i for i in hero_items[1:]]]
    for _b in blocks:
        if isinstance(_b, (list, tuple)) and len(_b) == 4 and isinstance(_b[3], (list, tuple)):
            _lists.append(list(_b[3]))
    _lists.append([i for i in ticker])
    _pool_slugs = set(seen)
    for src_list in _lists:
        for i in src_list:
            if not isinstance(i, dict) or not i.get('slug'):
                continue
            # سلَغ واحد مرة واحدة في الصفحة (main 23/12 18:29)
            if i['slug'] not in _pool_slugs and i not in pool:
                pool.append(i)
                _pool_slugs.add(i['slug'])
    pool.sort(key=lambda x: x['dt'], reverse=True)
    # main 26/12 04:57: «أحدث الأخبار» من آخر ٢٤ ساعة بس
    # (main 30/12 20:00) أول ٤ كروت على الرئيسية: اللي عنده صورة مصدر الأول، والفريم
    # مسموح ليهم زي باقي الكروت — مش شرط دخول. الترتيب جوه كل مجموعة زي ما هو.
    _fresh_pool = _fresh(pool, now)
    _fresh_pool = ([i for i in _fresh_pool if _own_photo(i)]
                   + [i for i in _fresh_pool if not _own_photo(i)])
    latest = _fresh_pool[:4]
    if latest:
        seen |= {i['slug'] for i in latest}
        out.append('<section class="f2-latest"><div class="f2-sec-h"><h2>أحدث الأخبار</h2>'
                   '<a class="f2-more" href="/urgent/">كل الأخبار</a></div>'
                   '<div class="f2-grid4">%s</div></section>'
                   % ''.join(_card(i, used) for i in latest))
    main_col, side = [], []
    for _b in blocks:
        if not (isinstance(_b, (list, tuple)) and len(_b) == 4):
            continue
        slug, title, kind, items = _b
        items = [i for i in (items or []) if isinstance(i, dict) and i.get('slug')]
        _seen_b = set()
        _uniq = []
        for _i in items:
            if _i['slug'] in _seen_b:
                continue
            _seen_b.add(_i['slug'])
            _uniq.append(_i)
        items = _uniq
        picked = [i for i in items if i['slug'] not in seen]
        # main 26/12 04:57: بلوك القسم على الرئيسية من آخر ٢٤ ساعة بس
        picked = _fresh(picked, now)
        if not picked:
            continue
        seen |= {i['slug'] for i in picked[:4]}
        main_col.append(_section(slug, title, picked, used))
    if main_col:
        if most:
            # الترقيم مربوط بمصدر القايمة مش بالصندوق (main 26/12 18:08): رقم في
            # «الأكثر قراءة» = ترتيب زيارات ومفهوم؛ رقم في «مختارات المحرر» = بلا معنى
            # وبيوحي بترتيب أهمية إحنا مش بنقوله. فالاحتياطي بلا أرقام.
            _ord = (_R.MOST_TITLE == 'الأكثر قراءة')
            side.append('<div class="f2-side-c"><h2>%s</h2><ol class="f2-most">' % _R.MOST_TITLE
                        + ''.join('<li><a href="/news/%s/">%s<span>%s</span></a></li>'
                                  % (i['slug'],
                                     ('<b>%s</b>' % _R.ar(n + 1)) if _ord else '',
                                     _R.e(i['headline']))
                                  for n, i in enumerate(most[:6])) + '</ol></div>')
        # main 26/12 04:57: «حصاد اللحظة» بلوك ثابت بطبيعته وبيعرض أخبار أقدم من ٢٤ ساعة
        # على الرئيسية — اتشال خلاص.
        out.append('<div class="f2-body"><div class="f2-main">%s</div>'
                   '<aside class="f2-side">%s</aside></div>'
                   % (''.join(main_col), ''.join(side)))
    out.append(_vids(vids, used))
    # أرضية ٦٠ كارت (main 19/12 09:57): لو المواد المؤهلة أقل، نوسّع ونضيف
    # بلوكات أقسام تحت — ٤ كروت لكل قسم، ومفيش كارت من غير صورة (used.pick بيضمن صورة).
    _html = ''.join(out)
    _cards = _html.count('class="f2-card') + _html.count('class="f2-big')
    if _cards < 60:
        _reserve = []
        for _b in blocks:
            if isinstance(_b, (list, tuple)) and len(_b) == 4 and isinstance(_b[3], (list, tuple)):
                _reserve += [i for i in _b[3] if isinstance(i, dict) and i.get('slug')]
        _reserve += [i for i in hero_items if isinstance(i, dict) and i.get('slug')]
        _reserve += [i for i in ticker if isinstance(i, dict) and i.get('slug')]
        _bys = {}
        for _i in _reserve:
            if _i['slug'] in seen:
                continue
            seen.add(_i['slug'])
            _bys.setdefault(_i.get('section') or 'akhbar', []).append(_i)
        _extra = []
        _have = _cards
        for _sec, _its in _bys.items():
            if _have >= 60:
                break
            _take = _its[:4]
            if not _take:
                continue
            _extra.append('<section class="f2-latest"><div class="f2-sec-h"><h2>'
                          '<a href="/section/%s/">%s</a></h2>'
                          '<a class="f2-more" href="/section/%s/">المزيد</a></div>'
                          '<div class="f2-grid4">%s</div></section>'
                          % (_sec, _R.e(_R.secname(_take[0])), _sec,
                             ''.join(_card(i, used) for i in _take)))
            _have += len(_take)
        if _extra:
            out.append(''.join(_extra))
    out.append('</div>')
    return ''.join(out)


# ===== التركيب =====

def install(R):
    """يُركَّب مرة واحدة قبل تنفيذ البناء."""
    global _R
    _R = R
    _ORIG['page'] = R.page
    _ORIG['head'] = R.head
    for name in ('p_hero', 'p_block', 'p_video_band', 'urgent_strip'):
        if hasattr(R, name):
            _ORIG[name] = getattr(R, name)
    if hasattr(R, 'p_media'):
        _ORIG['p_media'] = R.p_media
        R.p_media = _w_media
    R.p_hero = _w_hero
    R.p_block = _w_block
    R.p_video_band = _w_vids
    R.urgent_strip = _w_ticker
    R.page = _w_page
    R.head = _w_head



_NEU_CACHE = {}


def _neutral_list():
    """المجموعة المحايدة (main 19/12 09:56): كل صور pkg/neutral بدل ١٢ صورة ثابتة."""
    if 'v' in _NEU_CACHE:
        return _NEU_CACHE['v']
    out = []
    try:
        for _root, _dirs, _files in os.walk(os.path.join('pkg', 'neutral')):
            for _f in sorted(_files):
                if _f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                    out.append('/pkg/neutral/' + _f)
    except Exception:
        out = []
    _NEU_CACHE['v'] = out
    return out


_RETIRED_STEMS = {}


def _retired_stems():
    """أسماء الفريمات المتقاعدة من content/frames-retired.json (بلا .jpg).

    (main 30/12 08:42) الفلترة عند الاستخدام: الاسم المتقاعد مايتحطش على الصفحة من
    الأصل، بدل ما تمريرة التقاعد تشيله بعد كده وتسيب مرجع شايله على الصفحة.
    """
    if 'v' in _RETIRED_STEMS:
        return _RETIRED_STEMS['v']
    out = set()
    try:
        with open(os.path.join('content', 'frames-retired.json'), encoding='utf-8') as fh:
            for x in (json.load(fh) or {}).get('retired') or []:
                n = str((x.get('frame') if isinstance(x, dict) else x) or '').strip()
                if n:
                    out.add(n[:-4] if n.lower().endswith('.jpg') else n)
    except Exception:
        out = set()
    _RETIRED_STEMS['v'] = out
    return out


_SEC_AR = {'misr': 'مصر', 'akhbar': 'أحدث الأخبار', 'arabi': 'عربي', 'alami': 'عالمي',
           'siyasa': 'سياسة', 'iqtisad': 'اقتصاد', 'teknologia': 'تكنولوجيا', 'riyada': 'رياضة',
           'fan': 'فن', 'hawadeth': 'حوادث', 'sihha': 'صحة', 'taelim': 'تعليم',
           'tarikh': 'تاريخ', 'sayarat': 'سيارات'}
_FB_MAP_CACHE = {}


def _frame_on_disk(name):
    """الاسم بامتداد .jpg لو الملف موجود على القرص، وإلا None (main 30/12 08:42)."""
    fn = name if name.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')) else name + '.jpg'
    for base in ('docs', ''):
        p = os.path.join(base, 'assets', 'fallback', fn) if base else os.path.join('assets', 'fallback', fn)
        try:
            if os.path.exists(p):
                return fn
        except OSError:
            pass
    return None


def _section_neutral(slug):
    """فريمات القسم من content/fallback-map.json — اللي على الديسك بس."""
    if 'v' not in _FB_MAP_CACHE:
        try:
            with open(os.path.join('content', 'fallback-map.json'), encoding='utf-8') as fh:
                _FB_MAP_CACHE['v'] = (json.load(fh) or {}).get('sections') or {}
        except Exception:
            _FB_MAP_CACHE['v'] = {}
    _ar = _SEC_AR.get(str(slug or '')) or ''
    _fr = ((_FB_MAP_CACHE['v'].get(_ar) or {}).get('frames') or [])
    out = []
    for _f in _fr:
        if not _live_frame(_f):
            continue
        _fn = _frame_on_disk(_f)
        if _fn:
            out.append(_fn)
    return out


def _live_frame(name):
    """اسم فريم صالح للاستخدام، أو None لو متقاعد."""
    n = str(name or '').strip()
    if not n:
        return None
    stem = n[:-4] if n.lower().endswith('.jpg') else n
    return None if stem in _retired_stems() else n


# بديل مؤسسي محايد لكل قسم — مفيش معالم سياحية ولا معابد، ومفيش «أي صورة في القسم» (main 19/12 18:13)
SECTION_PHOTO = {
    'misr': ('parliament-of-egypt.jpg', 'giza-street.jpg', 'banha-nile.jpg'),
    'akhbar': ('giza-street.jpg', 'street-market-egypt.jpg', 'parliament-of-egypt.jpg'),
    'arabi': ('aleppo-city.jpg', 'baghdad-city.jpg', 'street-market-egypt.jpg'),
    'alami': ('belgrade-city.jpg', 'united-states-state-department.jpg', 'us-flag.jpg'),
    'siyasa': ('parliament-of-egypt.jpg', 'united-states-state-department.jpg', 'supreme-court-us.jpg'),
    'iqtisad': ('trading-screen.jpg', 'dollar-note.jpg', 'european-central-bank.jpg'),
    'teknologia': ('data-center.jpg', 'laboratory-work.jpg', 'factory-machine.jpg'),
    'riyada': ('sport-stadium-2.jpg', 'fb-sport-stadium-empty.jpg', 'fb-sport-athletics-stadium.jpg'),
    'fan': ('street-market-egypt.jpg', 'giza-street.jpg', 'belgrade-city.jpg'),
    'hawadeth': ('police-car-egypt.jpg', 'police-car-egypt-2.jpg', 'hospital-emergency.jpg'),
    'sayarat': ('infra-road-2.jpg', 'transport-train.jpg', 'airport-apron.jpg'),
    'sihha': ('hospital-egypt.jpg', 'hospital-emergency.jpg', 'lab-research.jpg'),
    'taelim': ('school-classroom.jpg', 'classroom-desks.jpg', 'laboratory-work.jpg'),
    'tarikh': ('street-market-egypt.jpg', 'aleppo-city.jpg', 'baghdad-city.jpg'),
}

# (main 29/12 07:50 و07:56) جدول القسم مش مكتوب بالإيد تاني: بيتولّد من الملف المرجعي
# الواحد content/frames-index.json وقت البناء. الجدول اللي فوق بقى احتياطي بس لو
# الملف المولّد مش موجود. ده اللي كان بيحط بلجراد على ٧٤٨ صفحة والعلم الأمريكي على ٣٤٥.
try:
    _sp_gen = json.load(open(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'content', 'frames-by-section.json'), encoding='utf-8')).get('sections') or {}
    if _sp_gen:
        SECTION_PHOTO = dict((_k, tuple(_v)) for _k, _v in _sp_gen.items() if _v)
except Exception:
    pass

# أي صورة معلم سياحي أو معبد تتشال من البدائل خالص: أسوأ من مفيش صورة (main 19/12 18:13)
LANDMARK = ('abu-simbel', 'pyramid', 'sphinx', 'karnak', 'luxor', 'temple',
            'eiffel', 'colosseum', 'taj-mahal', 'al-azhar', 'brooklyn-bridge',
            'golden-gate', 'fortress', 'mosque', 'church', 'museum', 'castle')

_USED_GENERIC = {}


def _all_frames():
    # (main 31/12 10:54) كل الفريمات من كل الأقسام، بلا تكرار وبترتيب ثابت — آخر حل
    # قبل الكارت التايبوجرافي. فلاتر _ok_img (مصري/جرافيك/مستخدم) لسه بتتحكم.
    _seen = []
    for _v in SECTION_PHOTO.values():
        for _f in (_v or ()):
            if _f not in _seen:
                _seen.append(_f)
    return tuple(_seen)


def _section_photos(it):
    _base = SECTION_PHOTO.get(str(it.get('section') or ''),
                              ('giza-street.jpg', 'parliament-of-egypt.jpg', 'street-market-egypt.jpg'))
    _live = tuple(_f for _f in _base if _live_frame(_f))
    if _live:
        return _live
    _neutral = _section_neutral(it.get('section'))
    if _neutral:
        return tuple(_neutral)
    return tuple(_f for _f in ('parliament-of-egypt.jpg', 'street-market-egypt.jpg', 'trading-screen.jpg')
                 if _live_frame(_f)) or ('parliament-of-egypt.jpg',)


def _section_photo(it):
    """بديل مناسب للقسم مش ملف واحد للكل (main 19/12 16:30)."""
    return '/assets/fallback/' + _section_photos(it)[0]


_FB_CACHE = {}


def _institutional_ok(it, img):
    """صورة المكتبة مسموحة بس لو من مجموعة القسم المؤسسية — غير كده تتشال (main 19/12 18:13)."""
    if '/assets/fallback/' not in str(img or ''):
        return True
    name = str(img).rsplit('/', 1)[-1]
    return name in _section_photos(it)


def _san(it):
    """أي بديل مش مؤسسي (معلم سياحي، سد، كوبري، بحر) بيتبدل ببديل القسم المؤسسي."""
    try:
        if not _institutional_ok(it, it.get('image')):
            it['image'] = _section_photo(it)
    except Exception:
        pass
    return it


_SWAP = {
    'al-azhar.jpg': 'giza-street.jpg', 'alexandria-2.jpg': 'giza-street.jpg',
    'belgrade-fortress.jpg': 'belgrade-city.jpg', 'belgrade-city-2.jpg': 'belgrade-city.jpg',
    'serbia-church.jpg': 'belgrade-city.jpg', 'serbia-church-2.jpg': 'belgrade-city.jpg',
    'serbia-parliament.jpg': 'united-states-state-department.jpg',
    'serbia-parliament-2.jpg': 'united-states-state-department.jpg',
    'novi-sad.jpg': 'belgrade-city.jpg', 'novi-sad-2.jpg': 'belgrade-city.jpg',
    'ship-cargo.jpg': 'infra-port.jpg', 'ship-tanker.jpg': 'infra-port.jpg',
    'ship-navy.jpg': 'united-states-state-department.jpg',
    'energy-wind.jpg': 'power-pylon.jpg', 'energy-wind-2.jpg': 'power-pylon.jpg',
    'infra-bridge-2.jpg': 'infra-road-2.jpg',
}


def _swap_default(name):
    n = name.lower()
    if any(k in n for k in ('azhar', 'alexandria', 'cairo', 'egypt', 'giza', 'nile', 'suez')):
        return (_live_frame('giza-street.jpg') or _live_frame('parliament-of-egypt.jpg')
                or _live_frame('street-market-egypt.jpg') or 'street-market-egypt.jpg')
    return (_live_frame('belgrade-city.jpg') or _live_frame('us-flag.jpg')
            or _live_frame('street-market-egypt.jpg') or 'street-market-egypt.jpg')


def _clean_fallbacks(h):
    """تمريرة أخيرة على HTML الصفحة: أي صورة من المكتبة مش من مجموعة الأقسام المؤسسية
    بتتبدل، وalt البديل يبقى «صورة تعبيرية» (main 19/12 18:13)."""
    _ok = set()
    for _v in SECTION_PHOTO.values():
        for _f in _v:
            if _live_frame(_f):
                _ok.add(_f)

    def _rep(m):
        _n = m.group(1)
        if _n in _ok and _live_frame(_n):
            return m.group(0)
        _t = _live_frame(_SWAP.get(_n) or '') or _swap_default(_n)
        return '/assets/fallback/' + _t

    h = re.sub(r'/assets/fallback/([^"\'\s>]+)', _rep, h)
    h = re.sub(r'(<img\b[^>]*?src="/assets/fallback/[^"]*"[^>]*?)alt="[^"]*"',
               r'\1alt="صورة تعبيرية"', h)
    return _dedupe_fallbacks(h)


def _dedupe_fallbacks(h):
    """صورة المكتبة مرة واحدة في الصفحة (main 24/12 23:16، القاعدة ٣).
    تمريرة dup في build.py بتمسح المكرر المتتالي بس، والمكرر اللي بعيد كان بيفضل.
    هنا المكرر بياخد بديل تاني من نفس قسمه — مش بيتشال، عشان الكارت مايفضاش."""
    used = set()
    by_name = {}
    for _sec, _names in SECTION_PHOTO.items():
        for _n in _names:
            by_name.setdefault(_n, []).append(_sec)

    # main 26/12 04:40: المكرر بياخد فريم تاني من جدول قسمه، ولو الجدول خلص بياخد الختم.
    # مفيش سحب من مكتبة قسم تاني.

    def _rep2(m):
        name = m.group(1)
        if name not in used:
            used.add(name)
            return m.group(0)
        # البديل من جدول قسم الصورة نفسه فقط (main 23/12: ممنوع فريم من برّه الجدول).
        # لو جدول القسم كله مستخدم، البديل هو الختم — مسموح في كل الأقسام.
        cands = []
        for _sec in by_name.get(name, []):
            cands.extend(SECTION_PHOTO[_sec])
        for c in cands:
            if c not in used:
                used.add(c)
                return '/assets/fallback/' + c
        return '/assets/lib/neutral.jpg'

    # صور المصدر كمان (main 25/12 01:17): نفس صورة /assets/news/ على كارتين بتتشال
    # بتمريرة المكرر المتتالي وبيسيب كارت فاضي. التانية بتاخد بديل من المكتبة.
    def _rep3(m):
        name = m.group(1)
        if name not in used:
            used.add(name)
            return m.group(0)
        return '/assets/lib/neutral.jpg'

    h = re.sub(r'/assets/fallback/([^"\'\s>]+)', _rep2, h)
    h = re.sub(r'/assets/news/([^"\'\s>]+)', _rep3, h)
    h = _dedupe_seal(h)
    return _no_caption_without_image(h)


def _dedupe_seal(h):
    """الختم مرة واحدة في الصفحة (main 28/12 10:26، القاعدة 23/12 17:32: ممنوع نفس
    الصورة على كارتين). _rep2 و_rep3 بيحطّوا الختم كبديل أخير، فكارتين بلا فريم في
    قسمهم بياخدوا نفس الصورة. التاني بيتشال منه <img> ويبقى كارت تايبوجرافي —
    الكابشن بيتشال بعده في _no_caption_without_image."""
    seen = [0]

    def _rep4(m):
        seen[0] += 1
        return m.group(0) if seen[0] == 1 else ''

    return re.sub(r'<img[^>]*/assets/lib/neutral\.jpg[^>]*>', _rep4, h)


def _no_caption_without_image(h):
    """main 28/12 00:25: كابشن «صورة تعبيرية» تحت كارت بلا صورة عيب — سطر بيوصف
    حاجة مش موجودة. تمريرة أخيرة: أي كارت/فيجر مفيهوش <img> بيتشال منه الكابشن والكريدت."""
    def _fix(m):
        seg = m.group(0)
        if '<img' in seg:
            return seg
        seg = re.sub(r'<span class="f2-cap">[\s\S]*?</span>', '', seg)
        seg = re.sub(r'<span class="f2-cred">[\s\S]*?</span>', '', seg)
        seg = re.sub(r'<figcaption[^>]*>[\s\S]*?</figcaption>', '', seg)
        return seg
    h = re.sub(r'<article\b[\s\S]*?</article>', _fix, h)
    return re.sub(r'<figure\b[\s\S]*?</figure>', _fix, h)


def _fallback_pool():
    """صور المكتبة العامة (بلا -thumb) بديلًا للكروت اللي مالهاش صورة."""
    if 'v' in _FB_CACHE:
        return _FB_CACHE['v']
    out = []
    try:
        _d = os.path.join('assets', 'fallback')
        for _f in sorted(os.listdir(_d)):
            _l = _f.lower()
            if not _l.endswith(('.jpg', '.jpeg', '.png', '.webp')) or '-thumb' in _l:
                continue
            if any(_k in _l for _k in LANDMARK):
                continue
            out.append('/assets/fallback/' + _f)
    except Exception:
        out = []
    _FB_CACHE['v'] = out
    return out


def _generic_for(it):
    # مفتاح ثابت لكل كارت: السلَغ، وإلا العنوان، وإلا الرابط. الكروت اللي مفيهاش سلَغ
    # كانت بتاخد نفس الهاش فبتاخد نفس الصورة (٧ كروت بصوره برج واحدة — main 19/12 16:30).
    key = str(it.get('slug') or it.get('headline') or it.get('url') or '')
    h = int(hashlib.md5(key.encode('utf-8')).hexdigest(), 16)
    # بديل القسم الأول (main 19/12 17:55): صورة فوتوغرافية مناسبة للقسم، بحد مرتين.
    # مفيش سحب من المكتبة العشوائية خلاص: البديل من مجموعة القسم المؤسسية بس،
    # عشان مايطلعش سد أو كوبري أو بحر مضطرب لخبر مالوش علاقة (main 19/12 18:13).
    _opts = ['/assets/fallback/' + _f for _f in _section_photos(it)]
    n = max(1, len(_opts))
    for k in range(n):
        p = _opts[(h + k) % n]
        if _USED_GENERIC.get(p, 0) < 2:
            _USED_GENERIC[p] = _USED_GENERIC.get(p, 0) + 1
            return p
    p = _opts[h % n]
    _USED_GENERIC[p] = _USED_GENERIC.get(p, 0) + 1
    return p


def _w_media(it, kind='16x9', typo_first=False):
    """كارت الصورة: لو الصورة فشلت في التحميل، السقوط على صورة فوتوغرافية عامة —
    مش على فريم القسم المرسوم (main 18/12 21:28: مفيش مسار بيرجّع رسمة لكارت)."""
    # typo_first (main 24/12 15:34): الكارت التايبوجرافي في الأقسام - لازم يتنقل
    # للدالة الأصلية، وإلا p_item بتنادي ب٣ وسائط والبناء بيقع بـTypeError.
    html_out = _ORIG['p_media'](it, kind, typo_first)
    if 'pimg--none' in html_out:
        # كارت بلا صورة: صورة فوتوغرافية عامة، مش فريم القسم (main 18/12 22:28)
        _cls = {'16x9': 'pimg pimg--16x9', 'sq': 'pimg pimg--sq', '43': 'pimg pimg--43'}.get(kind, 'pimg pimg--16x9')
        _src = _generic_for(it)
        return ('<span class="%s"><img src="%s" alt="صورة تعبيرية" width="800" height="450" loading="lazy" '
                'referrerpolicy="no-referrer" onerror="this.onerror=null;this.src=\'%s\'"></span>'
                '<span class="pimg-cap">صورة تعبيرية</span>' % (_cls, _R.e(_src), _R.e(_src)))
    if '/assets/frames/' in html_out:
        photo = _section_photo(it)
        html_out = re.sub(r"this\.src='/assets/frames/[^']*'", "this.src='" + photo + "'", html_out)
    # أي صورة مكتبة مش مؤسسية (معلم، كنيسة، قلعة، كوبري، ناقلة) بتتبدل ببديل القسم هنا،
    # في نقطة واحدة لكل كارت (main 19/12 18:13).
    _fb = re.findall(r"/assets/fallback/([^\"']+)", html_out)
    if any(not _institutional_ok(it, '/assets/fallback/' + _b) for _b in _fb):
        _rep = _section_photo(it)
        html_out = re.sub(r"/assets/fallback/[^\"']+", _rep, html_out)
        html_out = re.sub(r'(<img\b[^>]*?)alt="[^"]*"', r'\1alt="صورة تعبيرية"', html_out, count=1)
    return html_out


def _w_hero(hero_items, secondary, vid=None, most=None):
    for _it in list(hero_items or []) + list(secondary or []) + list(most or []):
        if isinstance(_it, dict):
            _san(_it)
    _D['hero'] = (list(hero_items or []), list(secondary or []), vid, list(most or []))
    _D['blocks'] = []
    _D['on'] = True
    return _ORIG['p_hero'](hero_items, secondary, vid, most)


def _w_block(slug, title, kind, items):
    for _it in list(items or []):
        if isinstance(_it, dict):
            _san(_it)
    if _D.get('on'):
        _D.setdefault('blocks', []).append((slug, title, kind, list(items or [])))
    return _ORIG['p_block'](slug, title, kind, items)


def _w_vids(vids, limit=6):
    _D['vids'] = list(vids or [])
    return _ORIG['p_video_band'](vids, limit)


def _w_ticker(items, now):
    _D['ticker'] = list(items or [])
    return _ORIG['urgent_strip'](items, now)


def _w_head(title, desc, path, now, *a, **kw):
    html_out = _ORIG['head'](title, desc, path, now, *a, **kw)
    if '/assets/front.css' in html_out:
        return html_out
    link = '<link rel="stylesheet" href="/assets/front.css?v=1">\n</head>'
    return html_out.replace('</head>', link, 1)



def _cap_seals(h, sec_slug):
    """سقف الختم (main 25/12 02:13): ختم/لوجو واحد لكل ٨ كروت في الصفحة.
    الكروت الزيادة بتتحول كارت نصي (pimg--none) بلون القسم واسمه وأول ٣ كلمات،
    بدل ما الختم يتكرر. الترتيب ثابت: جدول القسم، بعدين الختم، بعدين الكارت النصي."""
    import html as _h
    _arts = list(re.finditer(r'<article\b.*?</article>', h, re.S))
    if not _arts:
        return h
    _allowed = max(1, len(_arts) // 8)
    _seen = 0
    _out = []
    _last = 0
    for _m in _arts:
        _seg = _m.group(0)
        if '<img src="/assets/lib/neutral.jpg"' not in _seg:
            continue
        _seen += 1
        if _seen <= _allowed:
            continue
        _h3 = re.search(r'<h3[^>]*>(.*?)</h3>', _seg, re.S)
        _chip = re.search(r'class="pchip">([^<]*)<', _seg)
        _cls = re.search(r'class="(pimg[^"]*)"', _seg)
        _kind = _cls.group(1) if _cls else 'pimg pimg--16x9'
        _name = _h.escape(_chip.group(1) or '', quote=True) if _chip else ''
        _words = _h.escape(' '.join(re.sub(r'<[^>]+>', '', _h3.group(1)).split()[:3]), quote=True) if _h3 else ''
        _inner = ('<span class="pimg-c"><span class="pimg-c-s">%s</span>'
                  '<span class="pimg-c-h">%s</span></span>' % (_name, _words))
        # استبدال وسم الصورة وحده (مش البلوك كله): بعض الكروت جواها عناصر متداخلة،
        # فمطابقة البلوك بالكامل كانت بتفشل ويفضل الختم. الشرط: الصورة تختفي والكلاس
        # ياخد pimg--none، والباقي في مكانه.
        _seg2 = re.sub(r'<img src="/assets/lib/neutral\.jpg"[^>]*>', _inner, _seg, count=1)
        if _seg2 != _seg:
            _seg2 = re.sub(r'<span class="(pimg[^"]*)">', r'<span class="\1 pimg--none">', _seg2, count=1)
            _seg2 = re.sub(r'(<span class="[^"]*pimg--none"[^>]*)>',
                           r'\1 data-section="%s">' % _h.escape(sec_slug or '', quote=True), _seg2, count=1)
            _seg2 = _seg2.replace('<span class="pimg-cap">صورة تعبيرية</span>', '')
        else:
            continue
        _out.append(h[_last:_m.start()])
        _out.append(_seg2)
        _last = _m.end()
    if not _out:
        return h
    _out.append(h[_last:])
    return ''.join(_out)


def _w_page(title, desc, path, body, now, sections, active, *a, **kw):
    if path == '/' and _D.get('on') and _D.get('hero'):
        try:
            new_body = build(now)
            if new_body:
                body = new_body
        except Exception as exc:  # لا يوقف البناء أبدًا
            import sys as _s, traceback as _tb
            _s.stderr.write('front page failed, old body kept: %r\n' % (exc,))
            _tb.print_exc(file=_s.stderr)
    html_out = _ORIG['page'](title, desc, path, body, now, sections, active, *a, **kw)
    # rel=next/prev على صفحات الأقسام (main 18/12 22:28): من أزرار التنقّل نفسها
    if str(path).startswith('/section/'):
        _links = []
        _nx = re.search(r'class="pg pg-next" href="([^"]+)"', body or '')
        if _nx:
            _links.append('<link rel="next" href="%s">' % _nx.group(1))
        _pv = re.search(r'class="pg pg-prev" href="([^"]+)"', body or '')
        if _pv:
            _links.append('<link rel="prev" href="%s">' % _pv.group(1))
        if _links and '<link rel="next"' not in html_out and '<link rel="prev"' not in html_out:
            html_out = html_out.replace('</head>', '\n'.join(_links) + '\n</head>', 1)
    if path == '/':
        _D['on'] = False
    html_out = _clean_fallbacks(html_out)
    # سقف الختم (main 25/12 02:13): ختم واحد لكل ٨ كروت في الصفحة، والباقي كارت نصي.
    if str(path).startswith('/section/'):
        _parts = [x for x in str(path).split('/') if x]
        _sec = _parts[1] if len(_parts) > 1 else ''
        try:
            html_out = _cap_seals(html_out, _sec)
        except Exception as _exc:  # لا يوقف البناء أبدًا
            import sys as _s
            _s.stderr.write('seal cap failed: %r\n' % (_exc,))
    return html_out
