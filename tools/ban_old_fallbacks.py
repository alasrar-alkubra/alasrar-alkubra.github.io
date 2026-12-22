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
_PAGE = {'spill': 0}


def load_sets():
    try:
        doc = json.load(open(SETS_FILE, encoding='utf-8'))
        secs = {k: [str(x) for x in v if x] for k, v in (doc.get('sections') or {}).items()}
        dflt = [str(x) for x in (doc.get('default') or DEFAULT) if x]
        return secs, dflt
    except Exception as exc:
        sys.stderr.write('fallback guard: sets file unreadable (%r)\n' % (exc,))
        return {}, DEFAULT


def _segments(html):
    """الصفحة الرئيسية بلوكات لكل قسم: نقسم عند pblock، وكل بلوك ياخد قسمه من أول لينك قسم جواه.
    من غير كده أول قايمة أقسام في القائمة (nav) كانت بتخلي كل الكروت تاخد قسم واحد."""
    parts = re.split(r'(?=<div class="pblock")', html)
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
    return any(h in n for h in EG_FILE)


def ctx_is_eg(html, pos):
    """الخبر اللي حوالين الصورة: مصري ولا لأ. بلا سياق واضح نعتبره غير مصري،
    لأن فريم مصري على خبر مش مصري هو الغلط اللي بنمنعه."""
    a = html.rfind('<article', 0, pos)
    b = html.find('</article>', pos)
    ctx = html[a:b] if (a != -1 and b != -1) else html[max(0, pos - 500):pos + 500]
    flat = re.sub(r'<[^>]+>', ' ', ctx)
    return any(w in flat for w in EG_WORDS)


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


def _clean_part(html, sec, sets, default, union, used, pickers, caps=(CAP_TIGHT, CAP_WIDE), st=None):
    first = sets.get(sec) or default
    # ممنوع سحب صورة من مجموعة قسم تاني (main 19/12 20:40):
    # صورة مصرية على خبر صيني أسوأ من كارت بلا صورة. بعد ما مجموعة القسم تخلص،
    # بنكمل بالمجموعة المحايدة بس، وبعد كده الكارت يفضل بلا صورة.
    pool = list(first) + [f for f in default if f not in first]
    pool_intl = [f for f in pool if not is_eg_name(f)] or [f for f in default if not is_eg_name(f)]
    # خبر مصري: فريم غير مصري عليه كذب بصري (main 20/12 06:46 و22/12 18:24). قبل كده
    # كان الحارس بيمنع الاتجاه الواحد بس، فلما مجموعة القسم تخلص كان بياخد belgrade-city
    # ويحطها على خبر حوادث في المنيا. دلوقتي القاعدة الاتجاهين، والأولوية للهوية على التنويع.
    pool_eg = [f for f in pool if is_eg_name(f)] or [f for f in default if is_eg_name(f)]
    key = sec or '_'

    def _picker(eg_ok):
        k = (key, eg_ok)
        _pl = pool_eg if eg_ok else pool_intl
        if not _pl:
            _pl = pool
        if k not in pickers:
            pickers[k] = Picker(_pl, used, caps)
        p = pickers[k]
        p.pool = _pl
        return p

    _block_used = set()

    def img(m):
        block = m.group(0)
        picker = _picker(ctx_is_eg(html, m.start()))
        _max = (st or {}).get('max')
        _allow = True if _max is None else ((st or {}).get('empty', 0) >= _max)
        pick = picker.take(_block_used, _allow)
        if pick is None:
            # مفيش صورة من غير تكرار: الكارت يتنشر بلا صورة (main 19/12 20:14)
            if st is not None and _max is not None and st.get('empty', 0) < _max:
                st['empty'] = st.get('empty', 0) + 1
            return '\x00'
        _block_used.add(pick)
        if pick not in first:
            _PAGE['spill'] += 1
        block = block.replace(m.group(1), pick)
        block = re.sub(r'(<img\b[^>]*?)alt="[^"]*"', r'\1alt="صورة تعبيرية"', block, count=1)
        return block

    # 1) مسارات الـonerror الأول (مالهاش عدّاد) — قبل الصور عشان ما تلمسش src اتعدّ
    _first_intl = [f for f in first if not is_eg_name(f)] or \
        [f for f in default if not is_eg_name(f)] or list(first)

    def _one(m):
        name = m.group(1)
        _ok = ctx_is_eg(html, m.start())
        if _ok:
            # خبر مصري: ممنوع عليه فريم غير مصري، والهوية أهم من التنويع
            return m.group(0) if name in first else m.group(0).replace(name, first[0])
        # خبر مش مصري: الممنوع هو فريم مصري عليه. غير كده سيب فريم القسم زي ما البناء
        # كتبه — التحويل لفريم واحد هنا هو اللي كان بيمسح فريمات الأقسام كلها
        # (main 22/12 2:47: كل onerror في الموقع كان بيرجع neutral-world-airport-terminal).
        if is_eg_name(name):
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
            _fig_eg = (_fig_sec == 'misr') or any(w in _htxt for w in EG_WORDS)
            html = html[:_fm.start()] + '\x01PFIG\x01' + html[_fm.end():]
    out = []
    for part, psec in _segments(html):
        # صفحة الخبر: قسم الخبر هو الحاكم على الصفحة كلها (main 22/12 16:19: الفريم بيوصف
        # موضوع الخبر). أول لينك قسم جوه بلوك في صفحة خبر بيبقى لينك سايدبار، وكان بيقلب
        # صفحة مصرية لقسم الحوادث فتشيل الفريم المصري.
        _psec = sec if (article and sec) else (psec or sec)
        out.append(_clean_part(part, _psec, sets, default, union, used, pickers, caps, st))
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
        if _fimg and is_eg_name(_fimg.group(1)) and not _fig_eg:
            _pool = [f for f in (sets.get(_fig_sec) or default) if not is_eg_name(f)]
            if not _pool:
                _pool = [f for f in default if not is_eg_name(f)]
            if not _pool:
                _pool = list(default)
            _fig = _fig.replace(_fimg.group(1), _pool[0], 1)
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
        res = res.replace('\x01PFIG\x01', _fig, 1)
    return res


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
    _pstats = {'matched': 0, 'default': 0, 'mismatch': 0}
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
            _slug0 = rel[1] if (rel and rel[0] == 'news' and len(rel) > 1) else ''
            t2 = clean(t, sec, sets, default, union, _caps, _st,
                       article=(rel[0] == 'news' if rel else False), slug=_slug0)
            if any(_o in t2 for _o in CRED_OUTLETS):
                _cred_pages[0] += 1
            if t2 != t:
                open(p, 'w', encoding='utf-8').write(t2)
                changed += 1
            # سطر إثبات (main 22/12 07:52 و16:19): الفريم من قسم الصفحة فعلًا، ولا واقعة
            # على المجموعة الافتراضية، ولا فريم من برّه مجموعة القسم.
            if not (sets.get(sec) if sec else None):
                _pstats['default'] += 1
            elif _PAGE['spill']:
                _pstats['mismatch'] += 1
                if len(_pstats.setdefault('names', [])) < 6:
                    _pstats['names'].append('%s(%d)' % ('/'.join(rel), _PAGE['spill']))
            else:
                _pstats['matched'] += 1
    sys.stderr.write('fallback guard: %d page(s) cleaned\n' % changed)
    if _RESTORED:
        sys.stderr.write('photo restore: %d page(s) got their source photo back\n' % (_RESTORED,))
    sys.stderr.write('credit guard: %d page(s) with outlet credit (count only, nothing changed)\n' % (_cred_pages[0],))
    sys.stderr.write('fallback guard: %d pages section-matched / %d on default set / %d mismatched\n'
                     % (_pstats['matched'], _pstats['default'], _pstats['mismatch']))
    if _pstats.get('names'):
        sys.stderr.write('fallback guard: mismatched sample: %s\n' % ', '.join(_pstats['names']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'docs'))
