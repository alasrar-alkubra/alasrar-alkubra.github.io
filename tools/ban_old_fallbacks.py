#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حماية دائمة (main 19/12 18:13، 18:44، 19:08 — و20/12 03:08):
صور البدائل مؤسسية بس، ومفيش كارتين متجاورين بنفس الصورة، وسقف التكرار ٢ لما مجموعة
القسم تكفي، و٤ لما ما تكفيش. المجموعات في content/fallback-sets.json — مصدر واحد
للموقع وللحماية."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SETS_FILE = os.path.join(ROOT, 'content', 'fallback-sets.json')
DEFAULT = ['giza-street.jpg', 'parliament-of-egypt.jpg', 'city-traffic.jpg',
           'nile-cairo.jpg', 'belgrade-city.jpg']

# مصدر واحد للفريمات (main 23/12 15:58): الحارس بيقرا نفس خريطة البناء،
# مفيش ملف تاني ومفيش سقوط على مكتبة عامة.
MAP_FILE = os.path.join(ROOT, 'content', 'fallback-map.json')

# (main 30/12 21:26) الفريم المصري بيتعرف من content/frames-index.json بالبلد مش
# بالاسم: abu-simbel-temple.jpg مسجّل country=Egypt وعدّى على كارت خبر لبناني لأن
# اسمه مفيهوش أي كلمة مصرية، والحارس طبع ٠ وهو مش صفر.
FRAMES_INDEX = os.path.join(ROOT, 'content', 'frames-index.json')
_COUNTRY = {}
try:
    _fi = json.load(open(FRAMES_INDEX, encoding='utf-8'))
    for _s, _fr in (_fi.get('sections') or {}).items():
        for _f in (_fr or []):
            _nm = str(_f.get('file') or '').strip().lower()
            if _nm:
                _COUNTRY[_nm] = str(_f.get('country') or '')
except Exception as _e_fi:
    sys.stderr.write('fallback guard: frames-index unreadable (%r)\n' % (_e_fi,))
SEAL_SRC = '/assets/lib/neutral.jpg'
SEC_AR = {'misr': 'مصر', 'hawadeth': 'حوادث', 'fan': 'فن', 'arabi': 'عربي',
          'alami': 'عالمي', 'iqtisad': 'اقتصاد', 'siyasa': 'سياسة', 'riyada': 'رياضة',
          'teknologia': 'تكنولوجيا', 'sihha': 'صحة', 'tarikh': 'تاريخ وجغرافيا',
          'taelim': 'تعليم', 'akhbar': 'أحدث الأخبار', 'sayarat': 'سيارات', 'video': 'فيديو'}
# فريم مصري على خبر مش مصري ممنوع (main 23/12 15:58: خبر غزة بصورة شارع مصري).
EG_CORE = re.compile(r'(?:^|[\s،:.\-])(?:مصر|مصري|مصرية|المصري|المصرية|مصريون|مصريين|'
                     r'المصريون|المصريين|السيسي|مدبولي|الأزهر)(?:[\s،:.\-]|$)')
EG_PLACE = re.compile(r'القاهرة|الإسكندرية|الجيزة|المنصورة|أسيوط|سوهاج|المنيا|طنطا|'
                      r'بورسعيد|دمياط|السويس|أسوان|الأقصر|الإسماعيلية|بنها|الفيوم|قنا|'
                      r'شبين|بلبيس|كفر الشيخ|البحيرة|الشرقية|القليوبية|بني سويف|'
                      r'شرم الشيخ|الغردقة|العلمين|العاصمة الإدارية|مدينة نصر|المعادي|بولاق|'
                      r'الوادي الجديد|مطروح|دمنهور|الزقازيق|شبرا|المرج|حلوان')
FOREIGN = re.compile(r'غزة|فلسطين|إسرائيل|لبنان|سوريا|العراق|إيران|تركيا|روسيا|أوكرانيا|'
                     r'الصين|اليابان|كوريا|الهند|باكستان|أوروبا|بريطانيا|فرنسا|ألمانيا|'
                     r'إيطاليا|إسبانيا|كندا|أمريكا|الأميركية|واشنطن|ترامب|البرازيل|المكسيك|'
                     r'فنزويلا|الأرجنتين|السعودية|الإمارات|قطر|الكويت|البحرين|عُمان|اليمن|'
                     r'السودان|ليبيا|تونس|الجزائر|المغرب|موريتانيا|الصومال|إثيوبيا|كينيا|'
                     r'نيجيريا|أفريقيا|آسيا|أستراليا|أفغانستان|النيجر|مالي|الكاريبي|'
                     r'بيلجورود|كييف|موسكو|تل أبيب|بيروت|دمشق|بغداد|طهران|أنقرة|إسطنبول|'
                     r'صنعاء|الخرطوم|بنغازي|كابول|باكو|يريفان|بكين|طوكيو|برلين|باريس|لندن')

# main 22/12 19:20: مفيش شيل ولا استبدال لصورة صاحبها. الحارس بيعمل حاجتين بس:
# (١) بيرجّع صورة المصدر للصفحات اللي اتبدلت النهاردة (قايمة صريحة في
# content/photo-restore.json)، (٢) بيعدّ الصفحات اللي عليها كريدت موقع منافس
# ويطبع الرقم — من غير ما يغيّر حاجة.
EXCL_FILE = os.path.join(ROOT, 'content', 'photo-exclusions.json')
RESTORE_FILE = os.path.join(ROOT, 'content', 'photo-restore.json')
CARDS_FILE = os.path.join(ROOT, 'content', 'source-photos.json')
_RESTORE = None
_CARDS = None
_RESTORED = 0
CRED_OUTLETS = ('القاهرة ٢٤', 'البلد', 'مصراوي', 'المصري المصري اليوم', 'المصري اليوم',
                'اليوم السابع', 'الشروق', 'أخبار اليوم', 'الشرق الأوسط', 'الشرق الاوسط')


def restore_set():
    global _RESTORE
    if _RESTORE is None:
        try:
            doc = json.load(open(RESTORE_FILE, encoding='utf-8'))
            _RESTORE = {str(x).strip() for x in (doc.get('slugs') or [])} - {''}
        except Exception:
            _RESTORE = set()
    return _RESTORE


def photo_cards():
    global _CARDS
    if _CARDS is None:
        try:
            doc = json.load(open(CARDS_FILE, encoding='utf-8'))
            _CARDS = {str(k): v for k, v in ((doc.get('cards') or {})).items() if isinstance(v, dict)}
        except Exception as exc:
            sys.stderr.write('photo restore: cards unreadable (%r)\n' % (exc,))
            _CARDS = {}
    return _CARDS


def excluded_outlets():
    # أسماء المنافس اللي بتتكتب في الكريدت — الكارت بيتعرف من نص الكريدت نفسه،
    # مش من قايمة سلَغات (main 22/12 18:49: في صور منافس مش متسجلة في photo-sources).
    try:
        doc = json.load(open(EXCL_FILE, encoding='utf-8'))
        out = [str(x) for x in (doc.get('outlets') or []) if str(x).strip()]
    except Exception:
        out = []
    return out or ['القاهرة ٢٤']


def excluded_slugs():
    global _EXCL
    if _EXCL is None:
        try:
            doc = json.load(open(EXCL_FILE, encoding='utf-8'))
            _EXCL = {str((r or {}).get('slug') or '').strip() for r in (doc.get('reject') or [])}
            _EXCL.discard('')
        except Exception as exc:
            sys.stderr.write('credit guard: exclusions unreadable (%r)\n' % (exc,))
            _EXCL = set()
    return _EXCL

# الرئيسية: منع التكرار المتجاور بس، والسقف اليومي ٣ زي باقي الصفحات
# (main 21/12 09:55: الكارت العادي ياخد صورة مقاله حتى لو فريم مكتبة — منع الصورة
# المحايدة كان على الهيرو بس. الشرط الوحيد: مفيش نفس الصورة في كرتين متجاورين).
CAP_FRONT = 3
CAP_TIGHT = 2
CAP_WIDE = 4
# الرئيسية: أقصى عدد كروت بلا صورة، وبعد كده نسمح بإعادة استخدام بعيدة (main 21/12 05:07):
# مش متجاورة ومش جوه نفس البلوك.
FRONT_TEXT_ONLY_MAX = 10

# عدّاد الصفحة الواحدة: كم صورة سقطت من برّه مجموعة القسم (سطر الإثبات، main 22/12 16:19)
_PAGE = {'spill': 0, 'seal': 0, 'fixed': 0, 'outside': 0, 'egbad': 0, 'err': 0}
# عدّاد العناصر اللي فشلت جوه الصفحة (main 23/12 20:09): عنصر واحد مايوقفش الصفحة.
_SEGFAIL = [0]
# main 24/12 18:14: عدّاد بيقول «٦ فشلت» ومش بيقول مين = مش بيوصلنا لحاجة.
# كل فشل بيتسجل باسم العنصر وسببه، والسطر بيتطبع في الملخص عشان يفضل في build-notes.
_SEGLIST = []
# main 24/12 18:30: الفريم الغلط مش بديل محايد. الحالات اللي مفيش فيها فريم غير مصري
# بتاخد الختم، وبتتعد في نفس سطر العدّاد عشان الرقم ما يقولش صفر وهو مش صفر.
_SEALED = [0]
_SEALED_N = []


def load_sets():
    """جدول كل قسم من content/fallback-map.json — نفس الملف اللي البناء بيقرا منه.
    مفيش مجموعة افتراضية: القسم اللي مالهوش جدول صوره بتفضل زي ما البناء كتبها."""
    try:
        doc = json.load(open(MAP_FILE, encoding='utf-8'))
        secs = {}
        for slug, ar in SEC_AR.items():
            _fr = ((doc.get('sections') or {}).get(ar) or {}).get('frames') or []
            out = []
            for f in _fr:
                n = str(f).strip()
                if not n:
                    continue
                # (main 28/12 11:18) الفريم لازم يكون موجود على القرص بالاسم اللي
                # هيتكتب. الخريطة فيها أسماء بلا امتداد وأسماء ببادئة وأسماء من غيرها،
                # والقاعدة القديمة («لو مش neutral- أو مش .jpg ضيف neutral-») كانت
                # بتطلّع neutral-hospital-emergency.jpg وهو مش موجود — صورة مكسورة
                # على صفحة الحوادث، وبوابة مسار الفريم وقفت البناء بسببها.
                if n.endswith(('.jpg', '.jpeg', '.png', '.webp')):
                    _c = [n, 'neutral-' + n]
                else:
                    _c = [n + '.jpg', 'neutral-' + n + '.jpg', n]
                _pick = next((x for x in _c
                              if os.path.exists(os.path.join('assets', 'fallback', x))), None)
                if not _pick:
                    continue
                n = _pick
                if n not in out:
                    out.append(n)
            if out:
                secs[slug] = out
        if secs:
            return secs, []
        sys.stderr.write('fallback guard: map has no section tables\n')
    except Exception as exc:
        sys.stderr.write('fallback guard: map unreadable (%r)\n' % (exc,))
    try:
        doc = json.load(open(SETS_FILE, encoding='utf-8'))
        secs = {k: [str(x) for x in v if x] for k, v in (doc.get('sections') or {}).items()}
        dflt = [str(x) for x in (doc.get('default') or DEFAULT) if x]
        sys.stderr.write('fallback guard: fell back to fallback-sets.json\n')
        return secs, dflt
    except Exception as exc:
        sys.stderr.write('fallback guard: sets file unreadable (%r)\n' % (exc,))
        return {}, DEFAULT


def _segments(html):
    """الصفحة الرئيسية بلوكات لكل قسم: نقسم عند pblock، وكل بلوك ياخد قسمه من أول لينك قسم جواه.
    من غير كده أول قايمة أقسام في القائمة (nav) كانت بتخلي كل الكروت تاخد قسم واحد."""
    parts = re.split(r'(?=<div class="pblock"|<section class="f2-sec")', html)
    if len(parts) == 1:
        return [(html, None)]
    out = []
    for i, p in enumerate(parts):
        m = re.search(r'/section/([a-z-]+)/', p)
        sec = m.group(1) if m else None
        if i == 0:
            # أول جزء = الهيدر والواجهة والسايدبار: مالهوش قسم، يبقى «أخبار»
            sec = 'akhbar'
        out.append((p, sec))
    return out


IMG_RE = re.compile(r'<img\b[^>]*src="/assets/fallback/([^"]+)"[^>]*>', re.I)
CARD_RE = re.compile(r'<img\b[^>]*src="/assets/news/([^"/?#]+)\.jpe?g"[^>]*>[\s\S]{0,600}?<span class="pimg-cap">([^<]*)</span>', re.I)

# فريم مصري على خبر مش مصري ممنوع (main 20/12 06:46). الأداة دي بتشتغل بعد البناء
# على HTML المنشور، وهي آخر من بيحط الصور — فالحارس لازم يكون هنا كمان. الخبر
# بيتعرف من نص الكارت نفسه (العنوان والوسم) اللي حوالين الصورة.
EG_WORDS = ('مصر', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المصري', 'السويس', 'أسوان',
            'الأقصر', 'طنطا', 'المنصورة', 'أسيوط', 'القليوبية', 'الشرقية', 'الفيوم',
            'قنا', 'سوهاج', 'المنيا', 'بورسعيد', 'دمياط', 'البحيرة', 'كفر الشيخ',
            'الإسماعيلية', 'بني سويف', 'شبين', 'بلبيس', 'الخصوص', 'منشأة ناصر')
EG_FILE = ('neutral-eg-', 'egypt', 'giza', 'cairo', 'alexandria', 'nile', 'suez',
           'banha', 'aswan', 'luxor', 'city-traffic')


def is_eg_name(name):
    n = str(name or '').lower()
    if any(h in n for h in EG_FILE):
        return True
    # الفريم اللي الخريطة مسجّلة عليه country=Egypt مصري مهما كان اسمه (main 30/12 21:26)
    return _COUNTRY.get(n.rsplit('/', 1)[-1]) == 'Egypt'


def ctx_is_eg(html, pos):
    """الخبر اللي حوالين الصورة: مصري ولا لأ. بلا سياق واضح نعتبره غير مصري،
    لأن فريم مصري على خبر مش مصري هو الغلط اللي بنمنعه."""
    a = html.rfind('<article', 0, pos)
    b = html.find('</article>', pos)
    ctx = html[a:b] if (a != -1 and b != -1) else html[max(0, pos - 500):pos + 500]
    flat = re.sub(r'<[^>]+>', ' ', ctx)
    return any(w in flat for w in EG_WORDS)


CHIP_RE = re.compile(r'<span class="f2-chip[^"]*">([^<]+)</span>')
AR2SLUG = {'مصر': 'misr', 'حوادث': 'hawadeth', 'فن': 'fan', 'عربي': 'arabi',
           'عالمي': 'alami', 'اقتصاد': 'iqtisad', 'سياسة': 'siyasa', 'رياضة': 'riyada',
           'تكنولوجيا': 'teknologia', 'صحة': 'sihha', 'تاريخ وجغرافيا': 'tarikh',
           'تعليم': 'taelim', 'أحدث الأخبار': 'akhbar', 'سيارات': 'sayarat', 'فيديو': 'video'}


def card_sec(html, pos, fallback):
    """قسم الكارت من وسمه هو (main 23/12 16:28) — مش قسم البلوك ولا شريط التنقل."""
    a = html.rfind('<article', 0, pos)
    b = html.find('</article>', pos)
    # كروت القايمة جوه الهيرو (f2-six): الوسم بتاع كل <li>، مش وسم الخبر الكبير.
    # آخر وسم قبل الصورة هو الأقرب لها — وده الصح في الحالتين (main 23/12 17:22).
    _li = html.rfind('<li', 0, pos)
    _start = max(a, _li) if (_li != -1 and (a == -1 or _li > a)) else a
    if _start != -1:
        _chips = CHIP_RE.findall(html[_start:pos])
        if _chips:
            _s = AR2SLUG.get(_chips[-1].strip())
            if _s:
                return _s
    # صورة برّه <article> (كروت الشرائط): أقرب وسم قسم قبلها
    seg = html[max(0, pos - 700):pos]
    _chips = CHIP_RE.findall(seg)
    if _chips:
        _s = AR2SLUG.get(_chips[-1].strip())
        if _s:
            return _s
    return fallback


def card_text(html, pos):
    """نص الكارت اللي حوالين الصورة: عنوانه ووسمه، مش نص الصفحة كلها."""
    a = html.rfind('<article', 0, pos)
    b = html.find('</article>', pos)
    ctx = html[a:b] if (a != -1 and b != -1) else html[max(0, pos - 1400):pos + 300]
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', ctx)).strip()


def title_is_eg(t, sec):
    """القاعدة واحدة للفيجور وللكارت: مكان أجنبي في العنوان يغلب أي ذكر لمصر.
    وبلد الخبر يغلب القسم (main 23/12 19:12): خبر باكستاني في قسم «مصر» مش مصري."""
    t = str(t or '')
    if FOREIGN.search(t):
        return False
    if sec == 'misr':
        return True
    return bool(EG_CORE.search(t) or EG_PLACE.search(t))


def card_is_eg(html, pos, sec):
    """خبر مصري؟ نفس قاعدة الفيجور بالحرف (main 24/12 18:48: القاعدة واحدة للاتنين).
    الكارت كان بيحسم بـ«القسم مصري» قبل ما يبص للعنوان، فكارت خبر سوريا/ليبيا في قسم
    «مصر» كان بياخد فريم شارع مصري، والفيجور بتاع نفس الخبر بياخد الختم. الاتنين بقوا
    على title_is_eg: مكان أجنبي في العنوان يغلب القسم."""
    return title_is_eg(card_text(html, pos), sec)


class Picker(object):
    """موزّع صور القسم: مؤشر بيلف على مجموعة القسم بالترتيب، وما يكررش آخر صورة،
    وما يتجاوزش السقف. العدّاد على مستوى الصفحة، والمؤشر على مستوى القسم."""

    def __init__(self, pool, used, caps=(CAP_TIGHT, CAP_WIDE)):
        self.pool = list(pool)
        self.used = used
        self.pos = 0
        self.last = None
        self.caps = caps

    def take(self, block_used=None, allow_reuse=True):
        n = len(self.pool)
        if not n:
            return None
        block_used = block_used or set()
        for cap in self.caps:
            for k in range(n):
                cand = self.pool[(self.pos + k) % n]
                if cand == self.last or cand in block_used:
                    continue
                if self.used.get(cand, 0) < cap:
                    self.pos = (self.pos + k + 1) % n
                    self.last = cand
                    self.used[cand] = self.used.get(cand, 0) + 1
                    return cand
        if allow_reuse:
            _cap = max(self.caps) + 1
            for k in range(n):
                cand = self.pool[(self.pos + k) % n]
                if cand == self.last or cand in block_used:
                    continue
                if self.used.get(cand, 0) < _cap:
                    self.pos = (self.pos + k + 1) % n
                    self.last = cand
                    self.used[cand] = self.used.get(cand, 0) + 1
                    return cand
        # كل الصور استُنفدت: الكارت يتنشر بلا صورة (main 19/12 20:14)
        return None


def _clean_part(html, sec, sets, default, union, used, pickers, caps=(CAP_TIGHT, CAP_WIDE), st=None, page_sec=None):
    def _pools(cs):
        _f = sets.get(cs) or default
        return _f, [x for x in _f if not is_eg_name(x)], [x for x in _f if is_eg_name(x)]

    first = sets.get(sec) or default
    # ممنوع سحب صورة من مجموعة قسم تاني (main 19/12 20:40):
    # صورة مصرية على خبر صيني أسوأ من كارت بلا صورة. بعد ما مجموعة القسم تخلص،
    # بنكمل بالمجموعة المحايدة بس، وبعد كده الكارت يفضل بلا صورة.
    # مفيش سقوط على مكتبة عامة (main 23/12 15:58): الفريم برّه جدول القسم بيتغيّر من 
    # الجدول، ولو الجدول خلص بيتحط الختم. القسم اللي مالهوش جدول صوره بتفضل زي ما هي.
    pool = list(first)
    pool_intl = [f for f in pool if not is_eg_name(f)]
    # خبر مصري: فريم غير مصري عليه كذب بصري (main 20/12 06:46 و22/12 18:24)،
    # والفريم المصري على خبر مش مصري أسوأ (main 23/12 15:58).
    pool_eg = [f for f in pool if is_eg_name(f)]
    key = sec or '_'

    def _picker(cs, eg_ok):
        _f, _intl, _egp = _pools(cs)
        _pl = (_egp or _intl) if eg_ok else _intl
        k = (cs or '_', eg_ok)
        if k not in pickers:
            pickers[k] = Picker(_pl, used, caps)
        p = pickers[k]
        p.pool = _pl
        return p

    _block_used = set()
    # قسم الكارت: وسمه، وإلا قسم الصفحة نفسها — مش قسم البلوك
    _pg = page_sec or sec

    def img(m):
        block = m.group(0)
        _nm = m.group(1)
        _cs = card_sec(html, m.start(), _pg)
        _first, _intl, _egp = _pools(_cs)
        _eg = card_is_eg(html, m.start(), _cs)
        # فريم من جدول قسم الكارت نفسه وسليم اتجاهيًا: سيبها زي ما البناء كتبها
        if _nm in _first and (not is_eg_name(_nm) or _eg):
            return block
        if not _first:
            return block
        picker = _picker(_cs, _eg)
        _max = (st or {}).get('max')
        _allow = True if _max is None else ((st or {}).get('empty', 0) >= _max)
        pick = picker.take(_block_used, _allow)
        if pick is None:
            # مفيش صورة من غير تكرار: الكارت يتنشر بلا صورة (main 19/12 20:14)
            if st is not None and _max is not None and st.get('empty', 0) < _max:
                st['empty'] = st.get('empty', 0) + 1
                return '\x00'
            # بعد سقف القسم: الختم (main 23/12 15:15 و15:58)
            _PAGE['seal'] += 1
            block = block.replace('/assets/fallback/' + _nm, SEAL_SRC, 1)
            block = re.sub(r'(<img\b[^>]*?)alt="[^"]*"', r'\1alt="صورة تعبيرية"', block, count=1)
            return block
        _block_used.add(pick)
        _PAGE['fixed'] += 1
        block = block.replace(_nm, pick)
        block = re.sub(r'(<img\b[^>]*?)alt="[^"]*"', r'\1alt="صورة تعبيرية"', block, count=1)
        return block

    # 1) مسارات الـonerror الأول (مالهاش عدّاد) — قبل الصور عشان ما تلمسش src اتعدّ
    _first_intl = [f for f in first if not is_eg_name(f)] or \
        [f for f in default if not is_eg_name(f)] or list(first)

    def _one(m):
        name = m.group(1)
        _cs = card_sec(html, m.start(), _pg)
        _ok = card_is_eg(html, m.start(), _cs)
        if _ok:
            # خبر مصري: ممنوع عليه فريم غير مصري، والهوية أهم من التنويع
            if name in first or not first:
                return m.group(0)
            return m.group(0).replace(name, first[0])
        # خبر مش مصري: الممنوع هو فريم مصري عليه. غير كده سيب فريم القسم زي ما البناء
        # كتبه — التحويل لفريم واحد هنا هو اللي كان بيمسح فريمات الأقسام كلها
        # (main 22/12 2:47: كل onerror في الموقع كان بيرجع neutral-world-airport-terminal).
        if is_eg_name(name) and _first_intl:
            return m.group(0).replace(name, _first_intl[0])
        return m.group(0)
    html = re.sub(r"/assets/fallback/([^\"'\s>)]+)", _one, html)
    # 2) صور الكروت: توزيع بالدور، ممنوع التكرار المتجاور، وبعد استنفاد المجموعة الكارت بلا صورة
    html = IMG_RE.sub(img, html)
    # main 22/12 19:20: مفيش استبدال لكريدت حد. الكارت زي ما هو.
    html = re.sub(r'\x00(?:\s*<span class="pimg-cap">.*?</span>)?(?:\s*<figcaption[^>]*>.*?</figcaption>)?', '', html, flags=re.S)
    return html


def clean(html, sec, sets, default, union, caps=(CAP_TIGHT, CAP_WIDE), st=None, article=False, slug=''):
    # العدّاد على مستوى الصفحة كلها، مش البلوك (main 19/12 20:14)
    used = {}
    pickers = {}
    # صفحة المقال (main 21/12 08:05): فيجور الخبر نفسه بيتحمّى من إعادة التوزيع.
    # الحارس كان بياخد مجموعة «الافتراضي» لأن قسم صفحة الخبر مش معروف، فبيعيد
    # توزيع الصورة الوحيدة في الصفحة على أول عنصر في القائمة — كل خبر بيقع على
    # نفس الصورة، وتوزيع build.py بيتمسح. هنا الحارس بيطبّق قاعدة الفريم المصري
    # بس على فيجور المقال، وباقي صور الصفحة (السايدبار) زي ما هي.
    _fig = None
    _fig_eg = True
    _fig_sec = ''
    if article:
        # الوصف لازم يستحمل أي خاصية زيادة على الفيجور، وإلا الحماية بتفشل في صمت
        # والحارس يعيد توزيع صورة الخبر نفسه (main 22/12 18:24).
        _fm = re.search(r'<figure class="pfig"[^>]*>[\s\S]*?</figure>', html)
        if _fm:
            _fig = _fm.group(0)
            # القسم هو الحكم مش النص (main 21/12 10:23): خبر لبنان/فورد كان بياخد فريم
            # مصري لأن كلمة «مصر» وردت في سياق الصفحة. قسم مش «مصر» ⇒ ممنوع فريم مصري.
            _ms = re.search(r'class="pmore pmore--sec" href="/section/([a-z]+)/"', html)
            _fig_sec = _ms.group(1) if _ms else ''
            # العنوان هو الفيصل مش نص الصفحة كلها: «قنا» في عنوان خبر مصري في «أخبار»
            # معناها الفريم المصري صح، وكلمة «مصر» في سايدبار خبر لبناني مش معناها حاجة.
            _mh = re.search(r'<h1[^>]*>([\s\S]{0,300}?)</h1>', html)
            _htxt = re.sub(r'<[^>]+>', ' ', _mh.group(1)) if _mh else ''
            _fig_eg = title_is_eg(_htxt, _fig_sec)
            html = html[:_fm.start()] + '\x01PFIG\x01' + html[_fm.end():]
    out = []
    for part, psec in _segments(html):
        # صفحة الخبر: قسم الخبر هو الحاكم على الصفحة كلها (main 22/12 16:19: الفريم بيوصف
        # موضوع الخبر). أول لينك قسم جوه بلوك في صفحة خبر بيبقى لينك سايدبار، وكان بيقلب
        # صفحة مصرية لقسم الحوادث فتشيل الفريم المصري.
        _psec = sec if (article and sec) else (psec or sec)
        try:
            out.append(_clean_part(part, _psec, sets, default, union, used, pickers, caps, st, page_sec=sec))
        except Exception as _sexc:
            # عنصر واحد بيفشل مايقطعش الصفحة (main 23/12 20:09): يتسجل، والجزء يفضل زي ما هو.
            _SEGFAIL[0] += 1
            _SEGLIST.append('%s: %s' % (slug or '?', str(_sexc)[:70]))
            sys.stderr.write('fallback guard: segment failed %s (%r)\n' % (slug or '-', _sexc))
            out.append(part)
    res = ''.join(out)
    if _fig is not None:
        global _CRED_HITS
        _fsrc = re.search(r'<img\b[^>]*src="([^"]+)"', _fig)
        # استرجاع صورة المصدر (main 22/12 19:20): صفحة كانت فيها صورة الخبر وبقى فيها
        # فريم — ترجع صورتها وكريدتها زي ما كانت. القايمة صريحة، ومايتلمسش غيرها.
        if _fsrc and slug and slug in restore_set() and _fsrc.group(1).startswith('/assets/fallback/'):
            _card = photo_cards().get(slug) or {}
            _img = str(_card.get('image') or '')
            _okfile = bool(_img.startswith('/assets/news/')) and (
                os.path.exists(os.path.join(ROOT, _img.lstrip('/'))) or
                os.path.exists(os.path.join(ROOT, 'docs', _img.lstrip('/'))))
            if _okfile:
                global _RESTORED
                _fig = _fig.replace(_fsrc.group(1), _img, 1)
                _alt = re.sub(r'\s+', ' ', _htxt).strip() if _htxt else ''
                if _alt:
                    _fig = re.sub(r'(<img\b[^>]*?)alt="[^"]*"', lambda m: m.group(1) + 'alt="' + _alt.replace('"', '') + '"', _fig, count=1)
                _cred = str(_card.get('credit') or '').strip()
                if _cred:
                    if re.search(r'<figcaption[^>]*>[\s\S]*?</span>', _fig):
                        _fig = re.sub(r'(</span>)[^<]*(</figcaption>)',
                                      lambda m: m.group(1) + _cred + m.group(2), _fig, count=1)
                    else:
                        _fig = re.sub(r'(<figcaption[^>]*>)[^<]*(</figcaption>)',
                                      lambda m: m.group(1) + _cred + m.group(2), _fig, count=1)
                _RESTORED += 1
        _fimg = IMG_RE.search(_fig)
        # فيجور الخبر برضه لازم يكون من جدول قسمه (main 23/12 15:58)
        if _fimg:
            _ftab = sets.get(_fig_sec) or []
            _fnm = _fimg.group(1)
            if _ftab and _fnm not in _ftab:
                _fpool = list(_ftab) if _fig_eg else [f for f in _ftab if not is_eg_name(f)]
                if _fpool:
                    _ix = (sum(ord(_c) for _c in _htxt) % len(_fpool)) if _htxt else 0
                    _fig = _fig.replace(_fnm, _fpool[_ix], 1)
                else:
                    _PAGE['seal'] += 1
                    _fig = _fig.replace('/assets/fallback/' + _fnm, SEAL_SRC, 1)
                _fimg = IMG_RE.search(_fig)
        if _fimg and is_eg_name(_fimg.group(1)) and not _fig_eg:
            _pool = [f for f in (sets.get(_fig_sec) or default) if not is_eg_name(f)]
            if not _pool:
                _pool = [f for f in default if not is_eg_name(f)]
            if not _pool:
                _pool = list(default)
            if _pool:
                _fig = _fig.replace(_fimg.group(1), _pool[0], 1)
            else:
                # مفيش فريم غير مصري في جدول القسم ولا في الافتراضي: الفيجور ياخد الختم.
                # الختم محايد؛ فريم شارع مصري على خبر ليبيا/غزة خبر غلط (main 24/12 18:30).
                _fnm2 = _fimg.group(1)
                _done = False
                for _pat in ('/assets/fallback/' + _fnm2, _fnm2):
                    if _pat in _fig:
                        _fig = _fig.replace(_pat, SEAL_SRC, 1)
                        _done = True
                        break
                if _done:
                    _SEALED[0] += 1
                    _PAGE['seal'] += 1
                    if len(_SEALED_N) < 8:
                        _SEALED_N.append('%s(%s)' % (slug or '?', _fig_sec or 'default'))
                else:
                    # الاستبدال نفسه ما اتمش: يتعدّ فشل صريح، ما يتعدّش ختم وهو مش ختم
                    _SEGFAIL[0] += 1
                    _SEGLIST.append('%s: seal swap found no path (%s)' % (slug or '?', _fnm2))
        elif _fimg and (not is_eg_name(_fimg.group(1))) and _fig_eg:
            # الاتجاه التاني: خبر مصري بفريم أجنبي. الهوية أهم من التنويع، ولو مفيش
            # فريم مصري خالص نسيب الفيجور زي ما هو بدل ما نمسح صورة الخبر.
            _pool = [f for f in (sets.get(_fig_sec) or default) if is_eg_name(f)]
            if not _pool:
                _pool = [f for f in default if is_eg_name(f)]
            if _pool:
                # مش أول فريم لكل الصفحات: كل خبر ياخد واحد مختلف بالدور من عنوانه،
                # وإلا ٧٠٠ صفحة تطلع بنفس صورة الشارع (main 22/12 2:47).
                _ix = sum(ord(_c) for _c in _htxt) % len(_pool) if _htxt else 0
                _fig = _fig.replace(_fimg.group(1), _pool[_ix], 1)
        # الصفحة اللي اختارت تايبوجرافي خلصت قرارها (main 23/12 19:38): مفيش فريم
        # احتياطي عليها، مش فريم محايد مع هيدر تايبوجرافي.
        # (main 28/12 08:00) الفريم اللي جواه «صورة تعبيرية» مابيدّعيش إنه صورة الخبر،
        # فالقاعدة دي مابقالهاش موضوع عليه: الفيجور بيعدّي. اللي لسه بيتشال هو فيجور
        # /assets/fallback/ من غير الكابشن ده.
        if (re.search(r'<img\b[^>]*src="/assets/fallback/', _fig)
                and 'صورة تعبيرية' not in _fig):
            _fig = ''
        res = res.replace('\x01PFIG\x01', _fig, 1)
    return res


def _audit(t2, sec, sets, default, article=False):
    """فحص بعد التنضيف على اللي القارئ هيشوفه فعلًا: كام فريم برّه جدول قسمه،
    وكام فريم مصري على خبر مش مصري."""
    outside = 0
    egbad = 0
    _h1 = ''
    _figimg = ''
    if article:
        _m = re.search(r'<h1[^>]*>([\s\S]{0,300}?)</h1>', t2)
        _h1 = re.sub(r'<[^>]+>', ' ', _m.group(1)) if _m else ''
        _fm = re.search(r'<figure class="pfig"[\s\S]*?</figure>', t2)
        if _fm:
            _fi = re.search(r'/assets/fallback/([^"]+)', _fm.group(0))
            _figimg = _fi.group(1) if _fi else ''
    for part, psec in _segments(t2):
        _s = sec if sec else (psec or sec)
        first = sets.get(_s) or default
        for m in IMG_RE.finditer(part):
            n = m.group(1)
            _cs = card_sec(part, m.start(), _s)
            _ft = sets.get(_cs) or default
            if _ft and n not in _ft:
                outside += 1
            if not is_eg_name(n):
                continue
            if article and n == _figimg:
                if not title_is_eg(_h1, sec):
                    egbad += 1
            elif not card_is_eg(part, m.start(), card_sec(part, m.start(), _s)):
                egbad += 1
    return outside, egbad


def _lead_fig_name(html):
    """اسم فريم الفيجور الرئيسية في صفحة الخبر. الصفحات بتكتب <figure class="pfig">
    مش art-lead، فالتعبير القديم ما كان بيطابق ولا صفحة — والحارس كان بيحكم على
    الكروت الجانبية بدل صورة الخبر (main 30/12 22:27)."""
    _mf = re.search(r'<figure[^>]*>[\s\S]{0,700}?<img[^>]*src="/assets/fallback/([^"]+)"', html)
    return _mf.group(1) if _mf else ''


def _eg_country_hits(html, sec, article=False):
    """فريم مسجّل country=Egypt على خبر مش مصري — بالبلد من frames-index، مش بالاسم.
    (main 30/12 21:26) العدد ده بيطبع في كل بناء، ومش بيوقف النشر."""
    out = []
    _h1 = ''
    if article:
        _mh = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', html)
        _h1 = re.sub(r'<[^>]+>', ' ', _mh.group(1)) if _mh else ''
    _figimg = _lead_fig_name(html)
    for m in IMG_RE.finditer(html):
        n = m.group(1)
        if _COUNTRY.get(n.lower()) != 'Egypt':
            continue
        # (main 30/12 22:27) على صفحة الخبر الحكم على **صورة الخبر نفسها** بس (الفيجور
        # الرئيسية). الكروت الجانبية «الأكثر قراءة» عنوانها مش عنوان الخبر، فالحارس
        # كان بيحسبها خبر تاني ويطلع ٧٧٩٢ إنذار على صفحات الأخبار — نفس الغلطة بتاعة
        # الأرشيف بس بشكل تاني.
        if article:
            if n == _figimg and not title_is_eg(_h1, sec):
                out.append(n)
            continue
        if not card_is_eg(html, m.start(), card_sec(html, m.start(), sec)):
            out.append(n)
    return out


def _page_lead_img(root, slug):
    """صورة صفحة الخبر نفسها: الفيجور الرئيسية، وبعدها أول صورة في الصفحة."""
    try:
        _s = open(os.path.join(root, 'news', slug, 'index.html'), encoding='utf-8').read()
    except Exception:
        return ''
    _m = re.search(r'<figure[^>]*class="[^"]*art-lead[\s\S]{0,900}?<img[^>]*src="(/assets/(?:news|fallback)/[^"]+)"', _s)
    if not _m:
        _m = re.search(r'<img[^>]*src="(/assets/(?:news|fallback)/[^"]+)"', _s)
    return _m.group(1) if _m else ''


def _align_cards_to_pages(root):
    """(main 30/12 21:26) الكارت والصفحة بنفس الصورة: كارت الرئيسية اللي صورته فريم
    بديل بياخد صورة صفحته هو. الزائر مايدوسش على صورة ويلاقي غيرها. لو صورة الصفحة
    مستخدمة في كارت تاني، الكارت بيسيب صورته — التكرار على الرئيسية ممنوع برضه.
    الكارت بيتعرف من البلوك نفسه (li/article): أول لينك خبر جواه وأول صورة فريم."""
    _p = os.path.join(root, 'index.html')
    try:
        _t = open(_p, encoding='utf-8').read()
    except Exception:
        return 0, 0, []
    _used = {}
    for _m in re.finditer(r'src="(/assets/(?:news|fallback)/[^"]+)"', _t):
        _used[_m.group(1)] = _used.get(_m.group(1), 0) + 1
    _st = {'aligned': 0, 'same': 0}
    _skip = []

    def _blk(m):
        _b = m.group(0)
        _sl = re.search(r'href="/news/([^"/]+)/"', _b)
        # الختم كمان: الحارس بيحط الختم لما مفيش فريم غير مصري في جدول القسم،
        # والصفحة نفسها عندها فريم — فالكارت ياخده بدل الختم (main 30/12 21:26)
        _im = re.search(r'<img[^>]*src="(/assets/(?:fallback/[^"]+|lib/neutral\.jpg))"', _b)
        if not _sl:
            return _b
        _want = _page_lead_img(root, _sl.group(1))
        if not _im:
            # كارت من غير صورة خالص (فريم اتشال أو الختم اتلم): لو صفحته عندها صورة،
            # الكارت ياخدها بدل ما يفضل فاضي (main 30/12 21:26)
            _empty = re.search(r'<span class="f2-th"></span>', _b)
            if not _want or not _empty or _used.get(_want, 0) > 0:
                _st['same'] += 1
                return _b
            _used[_want] = _used.get(_want, 0) + 1
            _st['aligned'] += 1
            return _b.replace(
                '<span class="f2-th"></span>',
                '<span class="f2-th"><img src="%s" alt="صورة تعبيرية" width="160" height="120" '
                'loading="lazy" referrerpolicy="no-referrer"></span>' % _want, 1)
        _have = _im.group(1)
        if not _want or _want == _have:
            _st['same'] += 1
            return _b
        if _used.get(_want, 0) > 0:
            _skip.append('%s(need %s)' % (_sl.group(1), _want.rsplit('/', 1)[-1]))
            return _b
        _used[_want] = _used.get(_want, 0) + 1
        _used[_have] = max(0, _used.get(_have, 1) - 1)
        _st['aligned'] += 1
        return _b.replace(_have, _want, 1)

    _t2 = re.sub(r'<(?:li|article)\b[^>]*>[\s\S]*?</(?:li|article)>', _blk, _t)
    if _t2 != _t:
        open(_p, 'w', encoding='utf-8').write(_t2)
    return _st['aligned'], _st['same'], _skip


def main(root='docs'):
    sets, default = load_sets()
    union = []
    for _v in sets.values():
        for _f in _v:
            if _f not in union:
                union.append(_f)
    if not union:
        union = list(default)
    changed = 0
    _pstats = {'matched': 0, 'default': 0, 'mismatch': 0, 'fixed': 0, 'seal': 0,
               'outside': 0, 'egbad': 0}
    _cred_pages = [0]
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            rel = os.path.relpath(p, root).replace(os.sep, '/').split('/')
            sec = rel[1] if len(rel) > 2 and rel[0] == 'section' else ''
            try:
                t = open(p, encoding='utf-8').read()
            except Exception:
                continue
            if not sec and rel and rel[0] == 'news':
                # قسم صفحة الخبر من الصفحة نفسها: مسارها news/<slug> فمفيش قسم في المسار،
                # وكانت بتروح على المجموعة الافتراضية (كلها عالمية) فيتشال الفريم المصري
                # من الخبر المصري، وتلغى فريمات الأقسام (main 22/12 2:47).
                _ms2 = re.search(r'class="pmore pmore--sec" href="/section/([a-z]+)/"', t)
                if _ms2:
                    sec = _ms2.group(1)
            # صفحات صورها المصدر بس (مش فريمات) كانت بتتخطى، فصورة مستبعدة على صفحة
            # قديمة كانت تفضل (main 22/12 18:47).
            if '/assets/fallback/' not in t and '/assets/news/' not in t:
                continue
            if rel == ['index.html']:
                _caps, _st = (CAP_FRONT, CAP_FRONT), {'empty': 0, 'max': FRONT_TEXT_ONLY_MAX}
            else:
                _caps, _st = (CAP_TIGHT, CAP_WIDE), None
            _PAGE['spill'] = 0
            _PAGE['seal'] = 0
            _PAGE['fixed'] = 0
            _slug0 = rel[1] if (rel and rel[0] == 'news' and len(rel) > 1) else ''
            # (main 30/12 22:12) العدّ والتسمية على صفحات الأخبار والرئيسية بس: في
            # صفحات الأرشيف الكارت ملوش <article> حواليه، فالحارس بيقرا نص الصفحة
            # ويحسب الخبر «مش مصري» وهو مصري — ٩٨١٣ إنذار كاذب على ٣٧٤٠ صفحة.
            # الأرشيف بيطلع في سطر «غير محسوم» بره الأحمر.
            _egc = _eg_country_hits(t, sec, article=(rel[0] == 'news' if rel else False))
            if _egc and (rel[:1] == ['news'] or rel == ['index.html']):
                _pstats['egcountry'] = _pstats.get('egcountry', 0) + len(_egc)
                _pstats.setdefault('egcnames', []).append(
                    '%s[%s]' % ('/'.join(rel) or 'index', ','.join(sorted(set(_egc)))))
            elif _egc:
                _pstats['egunjudged'] = _pstats.get('egunjudged', 0) + 1
            try:
                t2 = clean(t, sec, sets, default, union, _caps, _st,
                           article=(rel[0] == 'news' if rel else False), slug=_slug0)
            except Exception as _exc:
                _pstats['err'] = _pstats.get('err', 0) + 1
                if len(_pstats.setdefault('errnames', [])) < 6:
                    _pstats['errnames'].append('%s(%r)' % ('/'.join(rel), _exc))
                continue
            if any(_o in t2 for _o in CRED_OUTLETS):
                _cred_pages[0] += 1
            if t2 != t:
                open(p, 'w', encoding='utf-8').write(t2)
                changed += 1
            _out, _egbad = _audit(t2, sec, sets, default,
                                  article=(rel[0] == 'news' if rel else False))
            _pstats['fixed'] += _PAGE['fixed']
            _pstats['seal'] += _PAGE['seal']
            _pstats['outside'] += _out
            _pstats['egbad'] += _egbad
            _tables = [sets.get(p_ or '') for p_, _x in _segments(t2)]
            if not any(_tables) and not sets.get(sec or ''):
                _pstats['default'] += 1
            elif _out:
                _pstats['mismatch'] += 1
                if len(_pstats.setdefault('names', [])) < 6:
                    _pstats['names'].append('%s(%d)' % ('/'.join(rel), _out))
            elif _egbad:
                _pstats['egbad_pages'] = _pstats.get('egbad_pages', 0) + 1
                if len(_pstats.setdefault('egnames', [])) < 6:
                    _pstats['egnames'].append('/'.join(rel))
            else:
                _pstats['matched'] += 1
    sys.stderr.write('fallback guard: %d page(s) cleaned\n' % changed)
    sys.stderr.write('fallback guard: %d element(s) failed and were left as-is\n' % (_SEGFAIL[0],))
    if _SEGLIST:
        sys.stderr.write('fallback guard: failed element(s): %s\n' % '; '.join(_SEGLIST[:10]))
    if _RESTORED:
        sys.stderr.write('photo restore: %d page(s) got their source photo back\n' % (_RESTORED,))
    sys.stderr.write('credit guard: %d page(s) with outlet credit (count only, nothing changed)\n' % (_cred_pages[0],))
    sys.stderr.write('fallback guard: %d frames replaced from outside the section table / '
                     '%d cards set to the seal\n' % (_pstats['fixed'], _pstats['seal']))
    sys.stderr.write('fallback guard: %d pages section-matched / %d on default set / %d mismatched\n'
                     % (_pstats['matched'], _pstats['default'], _pstats['mismatch']))
    if _pstats.get('names'):
        sys.stderr.write('fallback guard: mismatched sample: %s\n' % ', '.join(_pstats['names']))
    if _pstats.get('err'):
        sys.stderr.write('fallback guard: %d page(s) failed (%s)\n'
                         % (_pstats['err'], ', '.join(_pstats.get('errnames') or [])))
    sys.stderr.write('fallback guard: %d page(s) with an Egyptian frame on a non-Egyptian story '
                     '(%d swapped to the seal: the section table had no non-EG frame)\n'
                     % (_pstats.get('egbad_pages', 0), _SEALED[0]))
    if _SEALED_N:
        sys.stderr.write('fallback guard: seal instead of an Egyptian frame: %s\n' % ', '.join(_SEALED_N))
    if _pstats.get('egnames'):
        sys.stderr.write('fallback guard: eg-on-foreign sample: %s\n' % ', '.join(_pstats['egnames']))
    # main 25/12 00:17: تمريرة الصور المكررة جوه البناء مش خطوة برّه. الحارس ده آخر
    # حاجة بتلمس صور الصفحات، فأي مسار بناء بيعدّي عليه لازم يخرج بصورة واحدة لكل
    # صورة مكتبة على الرئيسية. مكرر بياخد بديل تاني من نفس قسمه — مش بيتشال.
    try:
        import os as _os_fd
        _root_fd = _os_fd.path.dirname(_os_fd.path.dirname(_os_fd.path.abspath(__file__)))
        sys.path.insert(0, _os_fd.path.join(_root_fd, 'gen'))
        import front as _F_fd
        _p_fd = _os_fd.path.join(_root_fd, 'docs', 'index.html')
        _s_fd = open(_p_fd, encoding='utf-8').read()
        _d_fd = _F_fd._dedupe_fallbacks(_s_fd)
        if _d_fd != _s_fd:
            open(_p_fd, 'w', encoding='utf-8').write(_d_fd)
        sys.stderr.write('front dup dedupe: %d library photo(s) swapped for another from the same section\n'
                         % (len(re.findall(r'/assets/fallback/', _s_fd)) - len(set(re.findall(r'/assets/fallback/([^"\'\s>]+)', _s_fd)))))
    except Exception as _e_fd:
        sys.stderr.write('front dup dedupe skipped: %r\n' % (_e_fd,))
    # (main 30/12 21:26) الرقم اللي بيحاسب: الفريم المصري اللي فضل على الرئيسية
    # بعد تمريرة المكرر — دي آخر حاجة بتلمس الصور، واللي بيوصل الزائر.
    # (main 30/12 22:12) السطر بيتطبع مهما حصل: لو index.html مش موجود الرقم مايغيبش.
    _left = []
    try:
        _sf = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
        _left = _eg_country_hits(_sf, '', article=False)
    except Exception as _e_lf:
        sys.stderr.write('fallback guard: front country check skipped: %r\n' % (_e_lf,))
    _egc_miss = [x for x in _COUNTRY if _COUNTRY.get(x) == 'Egypt'
                 and not any(h in x for h in EG_FILE)]
    _en = _pstats.get('egcnames') or []
    _more = (' (+%d page(s))' % (len(_en) - 8)) if len(_en) > 8 else ''
    sys.stderr.write(
        'egyptian frames: %d frame(s) marked Egypt in frames-index, %d the name pattern '
        'alone would miss · %d Egyptian-country frame(s) on a non-Egyptian story '
        '(news pages + home) · %d left on the front page after the dup pass · '
        'unjudged: %d archive page(s)%s\n'
        % (sum(1 for v in _COUNTRY.values() if v == 'Egypt'), len(_egc_miss),
           _pstats.get('egcountry', 0), len(_left), _pstats.get('egunjudged', 0),
           (' · names: ' + '; '.join(_en[:8]) + _more) if _en else ''))
    # (main 30/12 21:26) الكارت والصفحة بنفس الصورة — بعد المكرر، عشان ده آخر حاجة
    # بتحدد اللي الزائر بيشوفه.
    try:
        _al, _sm, _sk = _align_cards_to_pages(root)
        # (main 30/12 21:52) بادئة موجودة في فلتر build-notes (home images:) عشان السطر
        # يوصل للملف — «front card=page:» كانت هتتقصف.
        sys.stderr.write('home images: card=page — %d card(s) aligned to their page image, '
                         '%d already equal, %d left different (page image already used)\n'
                         % (_al, _sm, len(_sk)))
        if _sk:
            sys.stderr.write('home images: card=page left different: %s\n' % ', '.join(_sk[:8]))
    except Exception as _e_al:
        sys.stderr.write('front card=page skipped: %r\n' % (_e_al,))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'docs'))
