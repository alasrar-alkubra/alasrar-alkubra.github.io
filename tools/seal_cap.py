#!/usr/bin/env python3
"""سقف الختم كخطوة أخيرة بعد الحارس (main 25/12 02:13).

`build.py` بيطبّق السقف في الآخر، لكن `refresh.yml` بيشغّل بعده
`tools/ban_old_fallbacks.py` اللي بيبدّل فريمات من برّه جدول القسم — والتبديل ده
بيرجّع ختم على كارت بعد ما السقف عدّى. الخطوة دي بتطبّق نفس الدالة على صفحات
الأقسام بعد آخر حارس، فالنتيجة النهائية هي اللي بتتنشر.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import re


def _load_cap():
    try:
        from gen import front as _F  # noqa: F401
        return getattr(_F, '_cap_seals', None)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('seal cap: cannot import gen.front (%r)\n' % (exc,))
        return None


SEAL = '/assets/lib/neutral.jpg'
_FB_ANY = re.compile(r'/assets/fallback/([A-Za-z0-9._\-]+)')
_FB_REF = re.compile(r'/assets/fallback/([A-Za-z0-9._\-]+\.(?:jpe?g|png|webp))')

_EG_WORDS = ('eg-', 'egypt', 'cairo', 'alexandria', 'giza', 'nile')


def frame_is_eg_name(name):
    """الفريم مصري؟ بالاسم مش بالبادئة بس (main 26/12 14:45)."""
    n = str(name or '').lower()
    return any(w in n for w in _EG_WORDS)


def _fb_resolve(root, name):
    """المسار الموجود فعلاً للفريم: neutral-X.jpg وإلا X.jpg وإلا None (main 26/12 14:45).

    مكتبة الفريمات فيها ملفات بالبادئة وأخرى من غيرها، فأي مسار مش موجود على القرص
    ممنوع يتكتب في صفحة — التخطّي أرحم من 404.
    """
    name = os.path.basename(str(name or '').strip())
    if not name:
        return None
    base = os.path.join(os.path.abspath(root), 'assets', 'fallback')
    stem, ext = os.path.splitext(name)
    if not ext:
        ext = '.jpg'
    cands = [stem + ext]
    if stem.startswith('neutral-'):
        cands.append(stem[len('neutral-'):] + ext)
    else:
        cands.append('neutral-' + stem + ext)
    for c in cands:
        if os.path.exists(os.path.join(base, c)):
            return '/assets/fallback/' + c
    return None
_CAP_RE = re.compile(r'<span class="(pimg-cap|f2-cap)">([^<]*)</span>')
_CARD_RE = re.compile(r'<span class="(?:f2-card-m|pimg[^"]*)">(?:(?!</span>)[\s\S])*?</span>'
                      r'(<span class="(?:pimg-cap|f2-cap)">[^<]*</span>)?')


def seal_naming(root, max_home=2):
    """الختم مش «صورة تعبيرية» (main 25/12 09:09): اللوجو ليه اسمه في الـalt والكابشن،
    وعلى الرئيسية كارتين بالكتير. بتتنفّذ بعد آخر حارس عشان النتيجة هي اللي تتنشر."""
    alt = cap = dropped = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if SEAL not in t:
                continue
            orig = t

            def _alt(m):
                tag = m.group(0)
                if SEAL in tag and 'alt="صورة تعبيرية"' in tag:
                    return tag.replace('alt="صورة تعبيرية"', 'alt="شعار الأسرار"')
                return tag
            t = re.sub(r'<img\b[^>]*>', _alt, t)
            alt += len(re.findall(r'<img[^>]*src="/assets/lib/neutral\.jpg"[^>]*alt="شعار الأسرار"', t)) - \
                len(re.findall(r'<img[^>]*src="/assets/lib/neutral\.jpg"[^>]*alt="شعار الأسرار"', orig))
            pos = 0
            while True:
                i = t.find(SEAL, pos)
                if i < 0:
                    break
                m = _CAP_RE.search(t, i, i + 900)
                if m and 'صورة تعبيرية' in m.group(2):
                    t = t[:m.start()] + '<span class="%s">الأسرار</span>' % m.group(1) + t[m.end():]
                    cap += 1
                    pos = m.end()
                else:
                    pos = i + len(SEAL)
            if os.path.dirname(p).rstrip(os.sep) == root.rstrip(os.sep) and fn == 'index.html':
                seen = [0]

                def _card(m):
                    if SEAL not in m.group(0):
                        return m.group(0)
                    seen[0] += 1
                    if seen[0] <= max_home:
                        return m.group(0)
                    return ''
                before = t
                t = _CARD_RE.sub(_card, t)
                dropped += max(0, seen[0] - max_home) if t != before else 0
            if t != orig:
                try:
                    open(p, 'w', encoding='utf-8').write(t)
                except OSError:
                    pass
    sys.stderr.write('seal naming: %d alt(s) named, %d caption(s) renamed, %d home card(s) made text-only\n'
                     % (alt, cap, dropped))
    return alt, cap, dropped


SECNAME = {'misr': 'مصر', 'hawadeth': 'حوادث', 'fan': 'فن', 'arabi': 'عربي', 'alami': 'عالمي',
           'iqtisad': 'اقتصاد', 'siyasa': 'سياسة', 'riyada': 'رياضة', 'teknologia': 'تكنولوجيا',
           'sihha': 'صحة', 'tarikh': 'تاريخ', 'taelim': 'تعليم', 'akhbar': 'أحدث الأخبار'}
_ART = re.compile(r'<article\b[\s\S]*?</article>')
_IMG = re.compile(r'<img\b[^>]*?src="([^"]+)"')
_SPAN = re.compile(r'<span class="(?:pimg|f2-card-m|cell-thumb)[^"]*">(?:(?!</span>)[\s\S])*?</span>')
_CAP = re.compile(r'<span class="(?:pimg-cap|f2-cap)">[^<]*</span>')


def _dedupe_page(path, sec, table, root):
    """ممنوع نفس الصورة على كارتين في نفس الصفحة (main 25/12 13:23): المتكرر ياخد
    فريم تاني من نفس القسم، ولو القسم خلص فريماته الكارت يبقى نصّي. الختم مسموح
    يتكرر بشرط مايكونش كارتين ورا بعض."""
    t = open(path, encoding='utf-8').read()
    used = set()
    # (main 28/12 11:00) المسار بيتحل على القرص قبل ما يتكتب: الجدول فيه أسماء
    # بالبادئة وأخرى من غيرها، و«neutral-» + الاسم كان بيطلّع ملف مش موجود
    # (neutral-hospital-emergency.jpg) — صورة مكسورة على صفحة لايف.
    frames = [p for p in (_fb_resolve(root, f) for f in table.get(SECNAME.get(sec, ''), [])) if p]
    valid = set(frames) | {SEAL}
    changed = [0]
    prev = ['']

    def fix(m):
        blk = m.group(0)
        mi = _IMG.search(blk)
        if not mi:
            return blk
        src = mi.group(1)
        if src.startswith('/assets/fallback/neutral-') and src not in valid:
            # src ميت (فريم مش موجود على الديسك): ياخد فريم من جدول القسم بدل ما يفضل 404
            repl = next((f for f in frames if f not in used), None)
            blk = blk.replace(src, repl, 1) if repl else _CAP.sub('', _SPAN.sub('', blk))
            changed[0] += 1
            src = repl or src
        if src == SEAL:
            if prev[0] == SEAL:
                repl = next((f for f in frames if f not in used), None)
                blk = blk.replace(src, repl, 1) if repl else _CAP.sub('', _SPAN.sub('', blk))
                changed[0] += 1
                src = repl or src
            prev[0] = src
            used.add(src)
            return blk
        if src in used:
            repl = next((f for f in frames if f not in used), None)
            blk = blk.replace(src, repl, 1) if repl else _CAP.sub('', _SPAN.sub('', blk))
            changed[0] += 1
            src = repl or src
        used.add(src)
        prev[0] = src
        return blk

    t2 = _ART.sub(fix, t)
    # أي مسار فريم ميت باقي في الصفحة (حتى جوّه onerror) ياخد فريم حقيقي من القسم
    if frames:
        for d in set(re.findall(r"/assets/fallback/(neutral-[^\"']+\.jpg)", t2)):
            if ('/assets/fallback/%s' % d) not in valid:
                t2 = t2.replace('/assets/fallback/%s' % d, frames[0])
                changed[0] += 1
    if t2 != t:
        try:
            open(path, 'w', encoding='utf-8').write(t2)
        except OSError:
            return 0
    return changed[0]


_CHIPCARD = re.compile(r'<span class="(?:f2-chip|pchip)[^"]*">([^<]+)</span>')
_IMG_TAG = re.compile(r'<img\b[^>]*>')
_CHIP_ALIAS = {'أخبار': 'أحدث الأخبار', 'محافظات': 'مصر', 'تاريخ وجغرافيا': 'تاريخ',
               'سيارات': 'أحدث الأخبار'}


def _card_frames(tbl, chip, root):
    """فريمات قسم الكارت من جدول القسم (بأسماء عربية زي ما الخريطة مكتوبة)."""
    name = _CHIP_ALIAS.get(str(chip or '').strip(), str(chip or '').strip())
    frames = tbl.get(name)
    if not frames:
        return None
    # نفس القاعدة: الموجود على القرص بس. اسم مش موجود = فريم مش موجود = 404 على الصفحة.
    return [p for p in (_fb_resolve(root, f) for f in frames) if p]


_SLUG_OF = {v: k for k, v in SECNAME.items()}


def _to_typo(blk, chip):
    """كارت بلا فريم من جدول قسمه وبلا خانة ختم: كارت تايبوجرافي (لون القسم واسمه).

    نفس شكل _cap_seals: الصورة تتشال والكارت يفضل — ممنوع نشيل كارت من الصفحة.
    """
    name = str(chip or '').strip() or 'أخبار'
    slug = _SLUG_OF.get(name, 'akhbar')
    mi = _IMG_TAG.search(blk)
    if not mi:
        return blk
    if 'f2-card-m' in blk:
        inner = '<span class="f2-typo" data-sec="%s"><b>%s</b></span>' % (slug, name)
        blk = blk.replace(mi.group(0), inner, 1)
        return _CAP.sub('', blk)
    h3 = re.search(r'<h[23][^>]*>(.*?)</h[23]>', blk, re.S)
    words = ' '.join(re.sub(r'<[^>]+>', '', h3.group(1)).split()[:3]) if h3 else ''
    inner = ('<span class="pimg-c"><span class="pimg-c-s">%s</span>'
             '<span class="pimg-c-h">%s</span></span>' % (name, words))
    blk = blk.replace(mi.group(0), inner, 1)
    blk = re.sub(r'<span class="(pimg[^"]*)">', r'<span class="\1 pimg--none">', blk, count=1)
    return _CAP.sub('', blk)


def _to_typo_src(blk, chip, src):
    """كارت تايبوجرافي للصورة المحددة بس (مش أول صورة في الكارت — ممكن تكون صورة مصدر)."""
    name = str(chip or '').strip() or 'أخبار'
    slug = _SLUG_OF.get(name, 'akhbar')
    m = re.search(r'<img[^>]+src="%s"[^>]*>' % re.escape(str(src)), blk)
    if not m:
        return blk
    if 'f2-card-m' in blk:
        inner = '<span class="f2-typo" data-sec="%s"><b>%s</b></span>' % (slug, name)
        return _CAP.sub('', blk.replace(m.group(0), inner, 1))
    h3 = re.search(r'<h[23][^>]*>(.*?)</h[23]>', blk, re.S)
    words = ' '.join(re.sub(r'<[^>]+>', '', h3.group(1)).split()[:3]) if h3 else ''
    inner = ('<span class="pimg-c"><span class="pimg-c-s">%s</span>'
             '<span class="pimg-c-h">%s</span></span>' % (name, words))
    blk = blk.replace(m.group(0), inner, 1)
    blk = re.sub(r'<span class="(pimg[^"]*)">', r'<span class="\1 pimg--none">', blk, count=1)
    return _CAP.sub('', blk)


_NEAR = re.compile(r'href="/section/([a-z0-9\-]+)/"[^>]*>([^<]{2,20})<')

_EXAMINED = [0]

# (main 1/1 12:11) فريم مربوط بمكان (scope=place، زي «كوبا فقط») بيخص الخبر نفسه،
# فمسموح في أي قسم. القيد اللي الفريم شايله عن الموضوع مش عن الديسك، وحارس
# «فريم على مكان غلط» ما اتغيرش: الفريم بيتقبل بس لما اسم المكان يبقى في عنوان الكارت.
_PLACE_OF = None
_PLACE_HITS = [0]


def _place_map():
    global _PLACE_OF
    if _PLACE_OF is not None:
        return _PLACE_OF
    _PLACE_OF = {}
    try:
        _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        d = json.load(open(os.path.join(_root, 'content', 'frames-index.json'), encoding='utf-8'))
        for _sec, _frames in (d.get('sections') or {}).items():
            for _f in (_frames or []):
                if str((_f or {}).get('scope') or '') != 'place':
                    continue
                _pl = str((_f or {}).get('place') or '').strip()
                _fn = os.path.basename(str((_f or {}).get('file') or ''))
                if _pl and _fn and len(_pl) >= 3 and '—' not in _pl:
                    _PLACE_OF[_fn] = _pl
    except (OSError, ValueError):
        _PLACE_OF = {}
    return _PLACE_OF


def _place_allows(blk, src):
    """الكارت ده بيتكلم عن المكان اللي الفريم مقيّد بيه؟ العنوان بس، مش المتن."""
    _pm = _place_map()
    _pl = _pm.get(os.path.basename(str(src or '')))
    if not _pl:
        return False
    h = re.search(r'<h[23][^>]*>(.*?)</h[23]>', blk, re.S)
    head = re.sub(r'<[^>]+>', ' ', h.group(1)) if h else ''
    if _pl in head:
        _PLACE_HITS[0] += 1
        return True
    return False



def _own_section_pass(path, tbl, max_seals=None, page_sec='', root='docs'):
    """main 26/12 04:40: كل فريم من جدول قسم الكارت، وبعدها الختم، وممنوع مكتبة قسم تاني.

    فريم رياضة على خبر سياسي هو نفس غلط الفريم المصري على خبر أجنبي. المرور ده على
    الصفحات المنشورة (ومنها الرئيسية) هو اللي بيضمن القاعدة فعلًا، لأن الصفحة
    المنشورة ما بتتبنيش تاني.

    الترتيب: فريم حر من جدول قسم الكارت، وبعدها الختم في حدود سقفه، ولو السقف اتملى
    الفريم زي ما هو (مش بنشيل كارت ومش بنكسر الصفحة) — والعدد المتبقي بيتطبع في اللوج.
    """
    try:
        t = open(path, encoding='utf-8').read()
    except OSError:
        return 0, 0
    cards = _ART.findall(t)
    allowed = max(1, len(cards) // 8)
    if max_seals is not None:
        allowed = min(allowed, max_seals)
    seals = len(re.findall(r'src="/assets/lib/neutral\.jpg"', t))
    slots = [max(0, allowed - seals)]
    used = set('/assets/fallback/%s' % n for n in
               re.findall(r'/assets/fallback/(neutral-[^"\']+\.jpg)', t))
    changed = [0]
    left = [0]
    seen = [0]

    def fix(m):
        blk = m.group(0)
        mi = _IMG.search(blk)
        if not mi:
            return blk
        src = mi.group(1)
        # main 26/12 06:57: أي كارت فريمه من /assets/fallback/ بيتحكم — مش الـneutral- بس.
        if not src.startswith('/assets/fallback/') or src == SEAL:
            return blk
        if 'neutral-' not in src:
            seen[0] += 1
        chip = _CHIPCARD.search(blk)
        _cname = chip.group(1) if chip else ''
        if not _cname:
            # main 26/12 06:57: كارت بلا شيب على الرئيسية — القسم أقرب عنوان قسم قبله.
            _ms = list(_NEAR.finditer(t[:m.start()]))
            if _ms:
                _cname = _ms[-1].group(2)
        if not _cname and page_sec:
            # main 26/12 20:50: كارت بلا شيب ومفيش عنوان قسم قبله كان بيتخطى بصمت،
            # فبقى فريم قسم تاني عايش على صفحة القسم. الخلفية: قسم الصفحة نفسها.
            _cname = page_sec
        frames = _card_frames(tbl, _cname, root)
        if not frames:
            return blk  # قسم مش في الخريطة: ما بنحكمش
        if src in frames:
            return blk
        # (main 1/1 12:11) فريم مكاني بيخص الخبر: مسموح قبل أي استبدال بفريم القسم.
        if _place_allows(blk, src):
            return blk
            return blk
        repl = next((f for f in frames if f not in used), None)
        if repl is None and slots[0] > 0:
            repl = SEAL
            slots[0] -= 1
        if repl is None:
            # مفيش فريم حر في جدول القسم ومفيش خانة ختم: كارت تايبوجرافي (مش فريم قسم تاني).
            left[0] += 1
            return _to_typo(blk, _cname)
        used.add(repl)
        changed[0] += 1
        return blk.replace(src, repl, 1)

    t2 = _ART.sub(fix, t)
    if t2 != t:
        try:
            open(path, 'w', encoding='utf-8').write(t2)
        except OSError:
            return 0, left[0]
    _EXAMINED[0] += seen[0]
    return changed[0], left[0]



def _doc_frame_usage(root):
    """عدّ استخدام كل فريم في الصفحات المنشورة (اسم بلا امتداد)."""
    news = os.path.join(root, 'news')
    use = {}
    try:
        dirs = os.listdir(news)
    except OSError:
        return use
    for dn in dirs:
        p = os.path.join(news, dn, 'index.html')
        if not os.path.isfile(p):
            continue
        try:
            h = open(p, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        for n in re.findall(r'/assets/fallback/neutral-([^"\']+)\.jpg', h):
            use[n] = use.get(n, 0) + 1
    return use


def _frame_table(root):
    """{اسم القسم: [أسماء فريمات موجودة على الديسك]}.

    التصحيح 25/12: قيمة القسم في `fallback-map.json` بقت `{frames: [...]}` مش قايمة،
    فالمرور عليها بيرجّع المفاتيح (`frames`) وبعدها `neutral-frames.jpg` — src ميت
    (404) كان بيتحط مكان الصورة المتكررة على ٢٣ صفحة قسم.
    """
    raw = {}
    root = os.path.abspath(root)
    for cand in (os.path.join(os.path.dirname(root), 'content', 'fallback-map.json'),
                 os.path.join(root, 'content', 'fallback-map.json')):
        try:
            raw = json.load(open(cand, encoding='utf-8')).get('sections') or {}
            break
        except Exception:
            continue
    tbl = {}
    eg_ok = {'مصر', 'محافظات', 'حوادث'}
    for name, val in raw.items():
        fr = val.get('frames') if isinstance(val, dict) else val
        keep = []
        for f in (fr or []):
            f = str(f)
            # فريم مصري ممنوع على قسم مش مصري (نفس قاعدة الحارس)
            if frame_is_eg_name(f) and str(name) not in eg_ok:
                continue
            if _fb_resolve(root, f) or _fb_resolve(os.path.dirname(root), f):
                keep.append(f)
        tbl[str(name)] = keep
    # main 26/12 20:41: ترتيب الخريطة معناه إن أول فريم في كل قسم بياخد القسم كله
    # (١٩ فريم على ١٢٣١ صفحة، وأعلى فريم ١٦٫٢٪). الترتيب بقى بالأقل استخدامًا في
    # الشجرة الحالية، والتعادل بترتيب الخريطة — وكل التمريرات بتقرا من الجدول ده.
    try:
        _use = _doc_frame_usage(root)
        for _k, _lst in list(tbl.items()):
            tbl[_k] = [n for _, n in sorted(enumerate(_lst),
                                            key=lambda q: (_use.get(q[1], 0), q[0]))]
    except Exception as _exc:  # pragma: no cover
        sys.stderr.write('frame usage order failed: %r\n' % (_exc,))
    return tbl


def dedupe_images(root):
    tbl = _frame_table(root)
    pages = fixed = total = 0
    for base, _d, files in os.walk(os.path.join(root, 'section')):
        if 'index.html' not in files:
            continue
        rel = os.path.relpath(base, os.path.join(root, 'section')).split(os.sep)
        pages += 1
        n = _dedupe_page(os.path.join(base, 'index.html'), rel[0], tbl, root)
        if n:
            fixed += 1
            total += n
    sys.stderr.write('image dedupe: %d page(s) scanned, %d fixed, %d repeated image(s) replaced\n'
                     % (pages, fixed, total))
    dead = dead_pages = 0
    for base, _d, files in os.walk(os.path.join(os.path.abspath(root))):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            miss = 0
            for src in set(re.findall(r'/assets/fallback/(neutral-[^"\']+\.jpg)', t)):
                if not os.path.exists(os.path.join(os.path.abspath(root), 'assets', 'fallback', src)):
                    miss += 1
            if miss:
                dead_pages += 1
                dead += miss
    sys.stderr.write('frame files: %d missing src(s) on %d page(s)\n' % (dead, dead_pages))
    return total


_ARD = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def alt_digits(root):
    """الـalt بيتولّد من العنوان، والعنوان ممكن يوصل بأرقام لاتينية (main 26/12 05:33).
    الموقع append-only، فالتصحيح لازم يمر على الصفحات المنشورة نفسها."""
    n = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if 'alt="' not in t:
                continue
            box = [0]

            def _fx(m):
                v = m.group(1)
                if re.search(r'[0-9]', v) and re.search(r'[\u0600-\u06FF]', v):
                    box[0] += 1
                    return 'alt="%s"' % v.translate(_ARD)
                return m.group(0)
            t2 = re.sub(r'alt="([^"]*)"', _fx, t)
            if t2 != t:
                n += box[0]
                try:
                    open(p, 'w', encoding='utf-8').write(t2)
                except OSError:
                    pass
    if n:
        sys.stderr.write('alt digits: %d alt(s) fixed\n' % n)
    return n


def wrong_photos(root, tbl=None):
    """content/wrong-photos.json: صورة غلط على خبر بعينه (main 26/12 موافق على الآلية).

    الملف: {"<slug>": {"image": "/assets/news/xxx.jpg", "why": "..."}}
    بتشيل الصورة من أي صفحة منشورة فيها، ومعاها سطر الكريديت اللي بيوصفها —
    كريديت تحت صورة غلط أسوأ من مفيش كريديت.
    """
    fp = 'content/wrong-photos.json'
    # (main 30/12 07:45) التمريرة كانت بترجع ٠ في صمت، والرقم الغايب مش معلومة.
    # السطر ده بيقول الملف اللي اتقرا وكام صورة عرفها، قبل أي مطابقة.
    try:
        data = json.load(open(fp, encoding='utf-8'))
    except Exception as _wexc:
        sys.stderr.write('wrong-photos: cannot read %s (%r)\n' % (fp, _wexc))
        return 0
    if not isinstance(data, dict):
        sys.stderr.write('wrong-photos: %s is not an object\n' % (fp,))
        return 0
    imgs = []
    og_map = {}
    for _slug, rec in data.items():
        if isinstance(rec, str):
            imgs.append(rec)
        elif isinstance(rec, dict):
            for k in ('image', 'images', 'src'):
                v = rec.get(k)
                if isinstance(v, str) and v:
                    imgs.append(v)
                    if rec.get('og'):
                        og_map[v.strip()] = str(rec['og']).strip()
                elif isinstance(v, list):
                    imgs += [x for x in v if isinstance(x, str) and x]
    imgs = sorted({i.strip() for i in imgs if i.strip()})
    sys.stderr.write('wrong-photos: %d image(s) known from %s\n' % (len(imgs), fp))
    if not imgs:
        return 0
    dropped = pages = 0
    seal_used = [0]
    frame_used = [0]
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            orig = t
            hit = 0
            _psec = ''
            try:
                # قسم الصفحة الحقيقي: articleSection في JSON-LD (main 26/12 09:29)
                _ms = re.search(r'"articleSection"\s*:\s*"([^"]+)"', t)
                if _ms:
                    _psec = _ms.group(1).strip()
                if not _psec:
                    _mp = re.search(r'/section/([a-z0-9\-]+)/', p.replace(os.sep, '/'))
                    if _mp:
                        _slug2ar = {v: k for k, v in SECNAME.items()}
                        _psec = _slug2ar.get(_mp.group(1), '')
                if not _psec:
                    _mh = re.search(r'href="/section/([a-z0-9\-]+)/"', t)
                    if _mh:
                        _slug2ar = {v: k for k, v in SECNAME.items()}
                        _psec = _slug2ar.get(_mh.group(1), '')
            except Exception:
                _psec = ''
            for im in imgs:
                key = im.split('?')[0]
                if key in og_map:
                    og = re.compile(r'(property="og:image" content="[^"]*)%s' % re.escape(key))
                    if og.search(t):
                        t = og.sub(lambda mm: mm.group(1) + og_map[key], t)
                        hit += 1
                    if tbl is not None:
                        def _card(m):
                            blk = m.group(0)
                            if key not in blk:
                                return blk
                            mi = _IMG.search(blk)
                            if not mi:
                                return blk
                            chip = _CHIPCARD.search(blk)
                            frames = _card_frames(tbl, chip.group(1) if chip else _psec, root)
                            repl = next((f for f in frames if f not in t), None) or SEAL
                            if repl == SEAL:
                                seal_used[0] += 1
                            else:
                                frame_used[0] += 1
                            return blk.replace(mi.group(1), repl, 1)
                        t = _ART.sub(_card, t)
                    continue
                # (main 30/12 08:39) شيل الصورة من غير بديل بيسيب figure فاضي وكريدت
                # مصدر تحت ولا حاجة — أسوأ من صورة غلط. الصورة الغلط بتتبدل بفريم القسم
                # والكابشن بيقول «صورة تعبيرية»، مش «الصورة: <الناشر>».
                _fig = re.compile(r'<figure\b[^>]*>(?:(?!</figure>).)*?%s(?:(?!</figure>).)*?</figure>'
                                  % re.escape(key), re.S)
                _fm = _fig.search(t)
                if _fm:
                    hit += 1
                    _blk = _fm.group(0)
                    _cat = re.search(r'<span class="pfig-cat">([^<]*)</span>', _blk)
                    _frames = (_card_frames(tbl, _psec, root) or []) if tbl is not None else []
                    _repl = next((f for f in _frames if f not in t), None) or SEAL
                    if _repl == SEAL:
                        seal_used[0] += 1
                    else:
                        frame_used[0] += 1
                    _new = ('<figure class="pfig"><img src="%s" alt="صورة تعبيرية" width="728" '
                            'height="410" loading="eager" referrerpolicy="no-referrer">'
                            '<figcaption class="pfig-cap"><span class="pfig-cat">%s</span>'
                            'صورة تعبيرية</figcaption></figure>'
                            % (_repl, _cat.group(1) if _cat else _psec or 'أحدث الأخبار'))
                    t = t[:_fm.start()] + _new + t[_fm.end():]
                pat = re.compile(r'<img\b[^>]*src="[^"]*%s[^"]*"[^>]*>' % re.escape(key))
                while True:
                    m = pat.search(t)
                    if not m:
                        break
                    hit += 1
                    tail = t[m.end():m.end() + 900]
                    cm = re.search(r'<span class="f2-cred">[^<]*</span>', tail)
                    if cm:
                        t = t[:m.start()] + t[m.end():m.end() + cm.start()] + t[m.end() + cm.end():]
                    else:
                        t = t[:m.start()] + t[m.end():]
                # og:image بيفضل بيوري الصورة الغلط في المشاركة — بيتبدل بلوجو الموقع
                og = re.compile(r'(property="og:image" content="[^"]*)%s' % re.escape(key))
                if og.search(t):
                    t = og.sub(lambda mm: mm.group(1) + '/assets/lib/neutral.jpg', t)
            if t != orig:
                pages += 1
                dropped += hit
                try:
                    open(p, 'w', encoding='utf-8').write(t)
                except OSError:
                    pass
    if dropped:
        sys.stderr.write('wrong-photos: %d image(s) dropped on %d page(s) · card frames: %d from the section, %d the seal\n' % (dropped, pages, frame_used[0], seal_used[0]))
    return dropped


def repair_empty_pfig(root, tbl=None):
    """figure بلا صورة: كابشن وكريدت مصدر تحت ولا حاجة (main 30/12 08:39).

    تمريرة wrong-photos كانت بتشيل الصورة وتسيب الـfigure — الصفحة بتطلع بكابشن
    «الصورة: القاهرة ٢٤» تحت فراغ. هنا الفريم بيترجع من جدول القسم والكابشن بيقول
    «صورة تعبيرية»، والعدد بيتطبع بالاسم.
    """
    pat = re.compile(r'<figure class="pfig">(?:(?!</figure>).)*?</figure>', re.S)
    fixed = 0
    names = []
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if '<figure class="pfig">' not in t:
                continue

            def _fix(m):
                blk = m.group(0)
                if '<img' in blk:
                    return blk
                _cat = re.search(r'<span class="pfig-cat">([^<]*)</span>', blk)
                _psec = _cat.group(1) if _cat else ''
                _frames = (_card_frames(tbl, _psec, root) or []) if tbl is not None else []
                _repl = next((f for f in _frames if f not in t), None) or SEAL
                return ('<figure class="pfig"><img src="%s" alt="صورة تعبيرية" width="728" '
                        'height="410" loading="eager" referrerpolicy="no-referrer">'
                        '<figcaption class="pfig-cap"><span class="pfig-cat">%s</span>'
                        'صورة تعبيرية</figcaption></figure>' % (_repl, _psec or 'أحدث الأخبار'))

            nt = pat.sub(_fix, t)
            if nt != t:
                fixed += 1
                names.append(p.replace(os.sep, '/').split('/docs/')[-1])
                try:
                    open(p, 'w', encoding='utf-8').write(nt)
                except OSError:
                    pass
    sys.stderr.write('empty pfig repaired: %d page(s)%s\n'
                     % (fixed, (' - ' + ' - '.join(names[:20])) if names else ''))
    return fixed


def mounir_swap(root):
    """main 26/12 08:40: صورة واحدة مؤكدة لكل صفحات منير — حمامات ٢٠١٧ (Issam Barhoumi, CC BY-SA 3.0)."""
    ham = '/assets/news/rhyl-mhmd-mnyr-wzara-althqafa-tna-alkynj-bad-msyra-ghyrt-alaghnya-almsrya.jpg'
    cred = 'الصورة: <a href="https://commons.wikimedia.org/wiki/File:Mohamed_Mounir_in_Hammamet_2017.jpg" rel="noopener">Issam Barhoumi</a> / ويكيميديا كومنز — <a href="https://creativecommons.org/licenses/by-sa/3.0/" rel="noopener">CC BY-SA 3.0</a>'
    old_imgs = ('/assets/news/mounir-2-euku.jpg', '/assets/news/mounir-3-euku.jpg')
    seen = changed = cards = creds = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if not any(o in t for o in old_imgs):
                continue
            seen += 1
            orig = t
            for o in old_imgs:
                n = t.count(o)
                if n:
                    cards += n
                    t = t.replace(o, ham)
            t2 = re.sub(r'<span class="pimg-cap">[^<]*Euku[^<]*</span>',
                        '<span class="pimg-cap">' + cred + '</span>', t)
            t2 = re.sub(r'<span class="pimg-cap">[^<]*Issam Barhoumi[^<]*</span>',
                        '<span class="pimg-cap">' + cred + '</span>', t2)
            if t2 != t:
                creds += t.count('Euku')
                t = t2
            if t != orig:
                changed += 1
                with open(p, 'w', encoding='utf-8') as fh:
                    fh.write(t)
    print('mounir swap: %d page(s) had the two images, %d card(s) swapped to Hammamet, %d credit line(s) fixed, %d page(s) written'
          % (seen, cards, creds, changed))
    return changed


def image_credits(root):
    """main 26/12 08:28: صورة برخصة بتلزم نسبة لازم يبان سطرها على الصفحة."""
    fp = 'content/image-credits.json'
    try:
        data = json.load(open(fp, encoding='utf-8'))
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    added = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            orig = t
            for img, rec in data.items():
                if not isinstance(rec, dict):
                    continue
                credit = str(rec.get('credit') or '').strip()
                key = str(img).strip().split('?')[0]
                if not credit or not key or key not in t:
                    continue
                plain = re.sub(r'<[^>]+>', '', credit)
                if plain[:40] in t:
                    continue
                pos = t.find(key)
                prel = t.find('class="prel"')
                if prel > 0 and pos > prel:
                    continue
                end = t.find('</span>', pos)
                if end < 0:
                    continue
                end += len('</span>')
                t = t[:end] + '<span class="pimg-cap">%s</span>' % credit + t[end:]
                added += 1
            if t != orig:
                try:
                    open(p, 'w', encoding='utf-8').write(t)
                except OSError:
                    pass
    if added:
        sys.stderr.write('image credits: %d credit line(s) added\n' % added)
    return added


# ===== نوع الحادث وكريدت الفريم (main 26/12 13:56) =====
# قاعدة حمراء: ممنوع «الصورة: X» على كارت صورته فريم محايد — نسبة كاذبة لجهة.
# والقاعدة التانية: فريم الحادث من مجموعة نوعه، من نفس ملف الجدول (مصدر واحد).
# كابشن الكارت في القسم pimg-cap وفي الرئيسية f2-cap — الاتنين لازم يتظبطوا
_HW_CAP = re.compile(r'<span class="(?:pimg-cap|f2-cap)">(.*?)</span>', re.S)


def _hw_groups(root):
    import json as _j
    for cand in (os.path.join(os.path.dirname(os.path.abspath(root)), 'content', 'fallback-map.json'),
                 os.path.join('content', 'fallback-map.json')):
        try:
            d = _j.load(open(cand, encoding='utf-8'))
            hw = ((d.get('sections') or {}).get('حوادث') or {})
            return (hw.get('type_frames') or {}), (hw.get('type_patterns') or {})
        except Exception:
            continue
    return {}, {}


def _neutral_credit_map():
    import json as _j
    out = {}
    for cand in ('content/neutral-images.json', '../content/neutral-images.json'):
        try:
            d = _j.load(open(cand, encoding='utf-8'))
        except Exception:
            continue
        for it in (d.get('images') or []):
            n = str(it.get('name') or '')
            if n and str(it.get('credit') or '').strip():
                out[n] = str(it.get('credit')).strip()
        break
    return out


def _hw_kind(text, pats):
    for k, p in pats.items():
        try:
            if re.search(str(p), text or ''):
                return k
        except re.error:
            continue
    return ''


def _frame_key(name):
    n = str(name or '')
    if n.startswith('neutral-'):
        n = n[len('neutral-'):]
    return n.rsplit('.', 1)[0]


def _fix_block(b, root, groups, pats, credits, stat, used=None, psec=''):
    # لازم src نفسه يكون الفريم: البحث الحر كان بيمسك onerror بتاع صورة مصدر
    # فيمسح كريدت صحيح (main 26/12 13:56 — خط أحمر على الكريدت).
    im = re.search(r'<img[^>]+src="/assets/fallback/([A-Za-z0-9_.\-]+\.(?:jpg|jpeg|png|webp))"', b)
    if not im:
        return b
    name = im.group(1)
    key = _frame_key(name)
    want = credits.get(key) or 'صورة تعبيرية'
    # alt الفريم «صورة تعبيرية» دايمًا (main 26/12 14:07): «شعار الأسرار» على صورة
    # حريق كذب على القارئ وعلى screen reader وعلى بحث الصور، وعنوان الخبر برضه غلط.
    # alt الفريم = «صورة تعبيرية» في أي ترتيب خصائص (main 26/12 14:09)
    def _altfix(mm):
        tag = mm.group(0)
        if re.search(r'\balt="', tag):
            return re.sub(r'\balt="[^"]*"', 'alt="صورة تعبيرية"', tag, count=1)
        if tag.endswith('/>'):
            return tag[:-2] + ' alt="صورة تعبيرية"/>'
        return tag[:-1] + ' alt="صورة تعبيرية">'
    b = re.sub(r'<img[^>]*src="/assets/fallback/[^"]*"[^>]*>', _altfix, b)
    cap = _HW_CAP.search(b)
    if cap:
        cur = re.sub(r'<[^>]+>', '', cap.group(1)).strip()
        if cur != want:
            b = b.replace(cap.group(0), '<span class="pimg-cap">%s</span>' % want, 1)
            stat['credit'] += 1
    else:
        # كل فريم ليه كابشن (main 26/12 14:07): «صورة تعبيرية» أو كريدت الرخصة.
        # الكريدت لازم يظهر على أي عرض للصورة، مش في صفحة الخبر وحدها.
        _cls = 'f2-cap' if 'class="f2-card' in b else 'pimg-cap'
        b = b.replace('</article>', '<span class="%s">%s</span></article>' % (_cls, want), 1)
        stat['credit'] += 1
    if not groups:
        return b
    txt = re.sub(r'<[^>]+>', ' ', b)
    # main 26/12 20:50: جدول نوع الحادث بتاع حوادث، وكان بيشتغل على كل الصفحات —
    # فخبر سياسة فيه كلمة «وفاة» أو خبر صحة فيه «جراحة» كانوا بياخدوا فريم إسعاف
    # من جدول حوادث. القاعدة: فريم من جدول قسم الكارت بس. الكارت مش حوادث = مفيش تبديل نوع.
    _chip0 = _CHIPCARD.search(b)
    _cname0 = (_CHIP_ALIAS.get(str(_chip0.group(1)).strip(), str(_chip0.group(1)).strip())
               if _chip0 else '')
    if not (str(psec or '') == 'حوادث' or _cname0 == 'حوادث'):
        return b
    kind = _hw_kind(txt, pats)
    if not kind or kind not in groups:
        return b
    allowed = [re.sub(r'\.(?:jpg|jpeg|png|webp)$', '', str(x)) for x in groups[kind]]
    if key in allowed:
        return b
    # الفريم البديل لازم: (١) موجود على القرص، (٢) مش مستعمل على نفس الصفحة
    # (وإلا التبديل بيعمل صورة مكررة — main 26/12 14:45)، (٣) مش مصري على خبر مش مصري.
    _chip = _CHIPCARD.search(b)
    _cname = _CHIP_ALIAS.get(str(_chip.group(1)).strip(), str(_chip.group(1)).strip()) if _chip else ''
    _eg_ok = (psec in _EG_SECTIONS) or (_cname in _EG_SECTIONS) or bool(_EG_TEXT.search(txt))

    def _ok(a):
        pth = _fb_resolve(root, a)
        if not pth:
            return ''
        if used is not None and pth in used:
            return ''
        if frame_is_eg_name(a) and not _eg_ok:
            return ''
        return pth

    pick = next((a for a in allowed if _ok(a)), '')
    if not pick:
        return b
    _pfile = os.path.basename(_fb_resolve(root, pick) or '')
    if not _pfile:
        return b
    b = b.replace(name, _pfile, 1)
    if used is not None:
        used.add('/assets/fallback/' + _pfile)
    stat['retyped'] += 1
    want2 = credits.get(pick) or 'صورة تعبيرية'
    cap2 = _HW_CAP.search(b)
    if cap2:
        b = b.replace(cap2.group(0), '<span class="pimg-cap">%s</span>' % want2, 1)
    return b


def frame_type_credit(root):
    """يمنع كريدت مصدر على فريم، ويحوّل فريم الحادث لمجموعة نوعه. يرجّع عدد الكروت اللي لسه غلط."""
    groups, pats = _hw_groups(root)
    credits = _neutral_credit_map()
    stat = {'credit': 0, 'retyped': 0}
    scanned = bad = 0
    for base, _d, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            blocks = re.findall(r'(?s)<article\b.*?</article>', t)
            if not blocks:
                continue
            _rel = os.path.relpath(base, root).split(os.sep)
            _psec = SECNAME.get(_rel[1], '') if _rel and _rel[0] == 'section' and len(_rel) > 1 else ''
            used = set(re.findall(r'src="(/assets/fallback/[^"]+)"', t))
            changed = False
            for b in blocks:
                scanned += 1
                nb = _fix_block(b, root, groups, pats, credits, stat, used, _psec)
                if nb != b:
                    # نفس الكارت بيتكرر في الصفحة (هيرو + كارت): التبديل لكلهم
                    t = t.replace(b, nb)
                    changed = True
            if changed:
                try:
                    open(p, 'w', encoding='utf-8').write(t)
                except OSError:
                    pass
            for b in re.findall(r'(?s)<article\b.*?</article>', t):
                # صورة الكارت الأولى هي الحكم: البلوك ممكن يحتوي كروت «مواد متعلقة»
                # أو onerror لفريم، والبحث الحر كان بيحاسب صورة الختم على فريم مش بتاعها.
                _first = re.search(r'<img[^>]*>', b)
                im = re.search(r'src="/assets/fallback/([A-Za-z0-9_.\-]+\.(?:jpg|jpeg|png|webp))"',
                               _first.group(0)) if _first else None
                if not im:
                    continue
                # alt الفريم لازم يكون «صورة تعبيرية» أو كريدت الرخصة (main 26/12 14:09)
                _alt = re.search(r'<img[^>]*\balt="([^"]*)"', b)
                # alt الفريم: «شعار الأسرار» أو عنوان خبر = خطأ (main 26/12 14:09)
                if (not _alt) or (not _alt.group(1).strip()) \
                        or _alt.group(1).strip() == 'شعار الأسرار' or len(_alt.group(1).strip()) > 60:
                    bad += 1
                    continue
                cap = _HW_CAP.search(b)
                if not cap:
                    continue
                cur = re.sub(r'<[^>]+>', '', cap.group(1)).strip()
                # الكريدت الكاذب: «الصورة: X» على فريم = فشل. كريدت الرخصة أو
                # «صورة تعبيرية» أو اسم مصوّر Pexels مقبول.
                if cur.startswith('الصورة:') and cur != (credits.get(_frame_key(im.group(1))) or ''):
                    bad += 1
    sys.stderr.write('frame type/credit: %d card(s) scanned, %d credit fixed, %d re-typed, %d still wrong\n'
                     % (scanned, stat['credit'], stat['retyped'], bad))
    return bad


_EG_TEXT = re.compile(r'مصر|المصرية|القاهرة|الإسكندرية|الاسكندرية|الجيزة|سوهاج|الدقهلية|الشرقية|'
                      r'أسيوط|اسيوط|المنيا|بني سويف|الفيوم|كفر الشيخ|الغربية|المنوفية|البحيرة|دمياط|'
                      r'بورسعيد|الإسماعيلية|السويس|سيناء|الأقصر|قنا|أسوان|البحر الأحمر|الوادي الجديد|'
                      r'مطروح|حلوان|العاصمة الإدارية|طنطا|الزقازيق|شبين|بنها|ملوي|دمنهور')
_EG_SECTIONS = ('مصر', 'حوادث', 'محافظات')


def frame_final_pass(root, tbl):
    """آخر كلمة على مسارات الفريمات (main 26/12 14:45).

    - مفيش مسار /assets/fallback/ مش موجود على القرص: يتغيّر لفريم من جدول القسم،
      وإلا الختم في حدود سقفه، وإلا الكارت يبقى تايبوجرافي (نص) — مش صورة مكسورة.
    - مفيش نفس الصورة على كارتين في نفس الصفحة.
    - فريم مصري على خبر مش مصري: يتغيّر لفريم غير مصري من جدول القسم.
    - أي onerror على مسار ميت: يتشال ويخفي الصورة بدل ما يحمّل رابط مكسور.
    """
    root = os.path.abspath(root)
    pages = fixed = 0
    for base, _d, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if '/assets/fallback/' not in t:
                continue
            pages += 1
            rel = os.path.relpath(base, root).split(os.sep)
            psec = SECNAME.get(rel[1], '') if rel and rel[0] == 'section' and len(rel) > 1 else ''
            pframes = [x for x in (_fb_resolve(root, f) for f in (tbl.get(psec) or [])) if x]
            arts = list(_ART.finditer(t))
            spans = [(a.start(), a.end()) for a in arts]
            used = set()
            # كل فريم موجود على الصفحة أصلًا: البديل لازم يكون برّه المجموعة دي كمان،
            # وإلا التبديل بيعمل مكرر جديد مع كارت لسه ما اتقراش.
            page_frames = set(re.findall(r'src="(/assets/fallback/[^"]+)"', t))
            box = [0]
            seals = len(re.findall(r'src="/assets/lib/neutral\.jpg"', t))
            allowed = max(1, len(arts) // 8)
            if not psec:
                allowed = min(allowed, 2)
            slots = [max(0, allowed - seals)]

            def _eg_bad(src, pos, blk):
                if not frame_is_eg_name(os.path.basename(src)):
                    return False
                if psec in _EG_SECTIONS:
                    return False
                chip = _CHIPCARD.search(blk) if blk else None
                if chip and _CHIP_ALIAS.get(chip.group(1).strip(), chip.group(1).strip()) in _EG_SECTIONS:
                    return False
                txt = re.sub(r'<[^>]+>', ' ', blk) if blk else re.sub(
                    r'<[^>]+>', ' ', t[max(0, pos - 420):pos + 120])
                return not _EG_TEXT.search(txt)

            def _replace(src, pos, blk):
                chip = _CHIPCARD.search(blk) if blk else None
                cname = chip.group(1) if chip else ''
                if not cname:
                    _ms = [x for x in _NEAR.finditer(t[:pos])]
                    if _ms:
                        cname = _ms[-1].group(2)
                key = _CHIP_ALIAS.get(str(cname).strip(), str(cname).strip())
                fr = [x for x in (_fb_resolve(root, f) for f in (tbl.get(key) or [])) if x]
                if not fr:
                    fr = list(pframes)
                if _eg_bad(src, pos, blk):
                    fr = [f for f in fr if not frame_is_eg_name(os.path.basename(f))] or fr
                repl = next((f for f in fr if f not in used and f not in page_frames), None)
                # (main 29/12 18:52) شعار الموقع مش صورة خبر: الكارت اللي مفيش له فريم
                # قسم فاضي بيفضل من غير صورة، والتمريرة اللي بعده بتحوّله تايبوجرافي.
                if repl is None and slots[0] > 0:
                    slots[0] -= 1
                if repl is not None:
                    used.add(repl)
                    page_frames.add(repl)
                return repl, cname

            edits = []
            for a in arts:
                blk = a.group(0)
                nb = blk
                for mm in re.finditer(r'<img[^>]+src="(/assets/fallback/[^"]+)"[^>]*>', blk):
                    src = mm.group(1)
                    exists = os.path.exists(os.path.join(root, src.lstrip('/')))
                    if exists and not _eg_bad(src, a.start() + mm.start(), blk) and src not in used:
                        used.add(src)
                        continue
                    repl, cname = _replace(src, a.start() + mm.start(), blk)
                    box[0] += 1
                    if repl is None:
                        nb = _to_typo_src(nb, cname, src)
                        break
                    nb = nb.replace(src, repl, 1)
                if nb != blk:
                    edits.append((a.start(), a.end(), nb))

            for m in _IMG_TAG.finditer(t):
                if any(st <= m.start() < en for st, en in spans):
                    continue
                mm = re.search(r'src="(/assets/fallback/[^"]+)"', m.group(0))
                if not mm:
                    continue
                src = mm.group(1)
                exists = os.path.exists(os.path.join(root, src.lstrip('/')))
                if exists and not _eg_bad(src, m.start(), '') and src not in used:
                    used.add(src)
                    continue
                repl, _c = _replace(src, m.start(), '')
                box[0] += 1
                edits.append((m.start(), m.end(), m.group(0).replace(src, repl, 1) if repl else ''))

            t2 = t
            for st, en, new in reversed(edits):
                t2 = t2[:st] + new + t2[en:]

            def _oe(m):
                u = m.group(1)
                if u.startswith('/assets/fallback/') and not os.path.exists(os.path.join(root, u.lstrip('/'))):
                    box[0] += 1
                    return "onerror=\"this.style.display='none'\""
                return m.group(0)
            t2 = re.sub(r"onerror=\"this\.onerror=null;this\.src='([^']*)'\"", _oe, t2)
            # صورة اتشالت: مفيش span فاضي ولا كابشن معلّق
            t2 = re.sub(r'<span class="(?:f2-card-m|pimg[^"]*)"></span>', '', t2)
            if t2 != t:
                try:
                    open(p, 'w', encoding='utf-8').write(t2)
                    fixed += box[0]
                except OSError:
                    pass
    sys.stderr.write('frame final pass: %d page(s) scanned, %d card(s) fixed\n' % (pages, fixed))
    return fixed


def frame_alt_pass(root):
    """alt أي فريم «صورة تعبيرية» — على كل صفحة، مش على الكروت بس (main 26/12 14:07).

    الفريم اللي alt بتاعه «شعار الأسرار» أو عنوان خبر كذب على القارئ وعلى screen reader
    وعلى بحث الصور — وصفحات الخبر المنشورة مش بتتبني تاني، فالتمريرة دي هي اللي بتصلها.
    """
    root = os.path.abspath(root)
    n = 0
    for base, _d, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if '/assets/fallback/' not in t:
                continue

            def _a(m):
                tag = m.group(0)
                if re.search(r'\balt="صورة تعبيرية"', tag):
                    return tag
                if re.search(r'\balt="', tag):
                    return re.sub(r'\balt="[^"]*"', 'alt="صورة تعبيرية"', tag, count=1)
                if tag.endswith('/>'):
                    return tag[:-2] + ' alt="صورة تعبيرية"/>'
                return tag[:-1] + ' alt="صورة تعبيرية">'
            t2 = re.sub(r'<img[^>]+src="/assets/fallback/[^"]+"[^>]*>', _a, t)
            if t2 != t:
                n += 1
                try:
                    open(p, 'w', encoding='utf-8').write(t2)
                except OSError:
                    pass
    sys.stderr.write('frame alt pass: %d page(s) fixed\n' % n)
    return n


def _repair_one(fbase, name, pool):
    """أقرب ملف موجود لنفس الفريم: شيل بادئة neutral-، زوّد .jpg، وبعدها فريم القسم."""
    stem, ext = os.path.splitext(name)
    cands = []
    if not ext:
        cands.append(name + '.jpg')
    s = stem if ext else name
    for _i in range(3):
        if not s.startswith('neutral-'):
            break
        s = s[len('neutral-'):]
        cands.append(s + '.jpg')
        cands.append('neutral-' + s + '.jpg')
    for c in cands:
        if os.path.exists(os.path.join(fbase, c)):
            return '/assets/fallback/' + c
    if pool:
        return pool[0]
    return '/assets/lib/neutral.jpg'


def repair_dead_refs(root):
    """مسار /assets/fallback/ ميت على صفحة منشورة = لينك مكسور (main 28/12 08:13).

    البوابة بتوقف النشر على المسار الميت وده صح، لكن الصفحة نفسها لازم تتصلّح:
    الملف الحقيقي من نفس الاسم (شيل بادئة neutral- مرة أو مرتين، أو زوّد .jpg)،
    وإلا فريم قسم الصفحة، وإلا الختم. البوابة تفضل زي ما هي.
    """
    root = os.path.abspath(root)
    fbase = os.path.join(root, 'assets', 'fallback')
    try:
        tbl = _frame_table(root)
    except Exception:
        tbl = {}
    seen = {}
    pages = 0
    refs = 0
    for base, _d, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            # (main 28/12 08:15) المسار الميت مش بس اللي بامتداد صورة: فيه صفحات
            # بتشاور على neutral-<name> من غير .jpg، والملف الحقيقي موجود بامتداده.
            dead = sorted(n for n in set(_FB_ANY.findall(t))
                          if not os.path.exists(os.path.join(fbase, n)))
            if not dead:
                continue
            _m = re.search(r'class="pmore pmore--sec" href="/section/([a-z]+)/"', t)
            sec = _m.group(1) if _m else ''
            pool = [x for x in (_fb_resolve(root, f) for f in (tbl.get(sec) or [])) if x]
            t2 = t
            for n in dead:
                repl = _repair_one(fbase, n, pool)
                seen[n] = repl
                t2 = t2.replace('/assets/fallback/' + n, repl)
                refs += 1
            if t2 != t:
                try:
                    open(p, 'w', encoding='utf-8').write(t2)
                    pages += 1
                except OSError:
                    pass
    sys.stderr.write('dead frame paths repaired: %d ref(s) on %d page(s), %d distinct name(s)\n'
                     % (refs, pages, len(seen)))
    for n in list(seen)[:8]:
        sys.stderr.write('dead frame path: %s -> %s\n' % (n, seen[n]))
    return refs


def frame_path_guard(root):
    """مفيش بناء ينجح وفيه صورة مكسورة (main 26/12 14:45): أي مسار /assets/fallback/
    في docs مش موجود على القرص = فشل بكود ٤."""
    root = os.path.abspath(root)
    missing = {}
    pages = 0
    for base, _d, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            pages += 1
            # (main 28/12 08:19) البوابة تشوف المسار الميت بامتداد وبغير امتداد:
            # الإصلاح فوق بيغطي الحالتين، فلو فضل واحد منهم البناء يفشل — وده الصح.
            for ref in set(_FB_ANY.findall(t)):
                if not os.path.exists(os.path.join(root, 'assets', 'fallback', ref)):
                    missing.setdefault(ref, p)
    sys.stderr.write('frame path guard: %d page(s) scanned, %d missing frame file(s)\n'
                     % (pages, len(missing)))
    for ref, p in list(missing.items())[:10]:
        sys.stderr.write('frame path guard: MISSING %s (first page %s)\n' % (ref, p))
    if missing:
        sys.stderr.write('frame path guard: FAILED - a card would show a broken image\n')
        return 4
    sys.stderr.write('frame path guard: ok\n')
    return 0


def main(root):
    cap = _load_cap()
    if not cap:
        sys.stderr.write('seal cap: _cap_seals missing, nothing applied\n')
        return 0
    # main 26/12 04:40: قاعدة «فريم القسم بس، وبعدها الختم» بتمر على الصفحات المنشورة
    # كلها — ومنها الرئيسية، اللي مكانتش بتتمر على أي مرور قبل كده.
    tbl = _frame_table(root)
    own_fixed = 0
    own_pages = 0
    targets = [os.path.join(root, 'index.html')]
    for r, _d, files in os.walk(os.path.join(root, 'section')):
        if 'index.html' in files:
            targets.append(os.path.join(r, 'index.html'))
    own_left = 0
    for p in targets:
        if not os.path.exists(p):
            continue
        # الرئيسية: سقف الختم عليها ١ (main 26/12 20:50: نفس الصورة مرتين في نفس الشاشة
        # ختم جديد عليها، الفريم الحر من جدول القسم وبعده الفريم زي ما هو.
        _is_home = os.path.dirname(os.path.abspath(p)).rstrip('/') == os.path.abspath(root).rstrip('/')
        _rel = os.path.relpath(p, root).split(os.sep)
        _psec = SECNAME.get(_rel[1], '') if len(_rel) > 2 and _rel[0] == 'section' else ''
        n, left = _own_section_pass(p, tbl, max_seals=1 if _is_home else None, page_sec=_psec, root=root)
        own_left += left
        if n:
            own_pages += 1
            own_fixed += n
    sys.stderr.write('own-section frames: %d frame(s) swapped on %d page(s), %d made typographic, %d legacy frame(s) examined\n'
                     % (own_fixed, own_pages, own_left, _EXAMINED[0]))
    pages = 0
    trimmed = 0
    for p in targets:
        if not os.path.exists(p):
            continue
        _dir = os.path.dirname(p)
        sec = os.path.basename(_dir.rstrip('/'))
        if sec.isdigit():
            sec = os.path.basename(os.path.dirname(_dir.rstrip('/')))
        if _dir.rstrip('/') == os.path.abspath(root).rstrip('/'):
            sec = ''
        try:
            t = open(p, encoding='utf-8').read()
        except OSError:
            continue
        pages += 1
        try:
            t2 = cap(t, sec)
        except Exception as exc:
            sys.stderr.write('seal cap: %s failed (%r)\n' % (p, exc))
            continue
        if t2 != t:
            try:
                open(p, 'w', encoding='utf-8').write(t2)
                trimmed += 1
            except OSError:
                pass
    arts = 0
    over = 0
    for p in targets:
        if not os.path.exists(p):
            continue
        try:
            t = open(p, encoding='utf-8').read()
        except OSError:
            continue
        blocks = re.findall(r'<article\b.*?</article>', t, re.S)
        if not blocks:
            continue
        arts += 1
        seals = sum(1 for b in blocks if '<img src="/assets/lib/neutral.jpg"' in b)
        allowed = max(1, len(blocks) // 8)
        if seals > allowed:
            over += 1
            sys.stderr.write('seal cap: %s still %d seals over a cap of %d\n' % (p, seals, allowed))
    sys.stderr.write('seal cap: %d page(s) scanned, %d trimmed, %d still over the cap\n'
                     % (pages, trimmed, over))
    try:
        seal_naming(root, max_home=1)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('seal naming failed: %r\n' % (exc,))
    try:
        dedupe_images(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('image dedupe failed: %r\n' % (exc,))
    try:
        wrong_photos(root, _frame_table(root))
        repair_empty_pfig(root, _frame_table(root))
        mounir_swap(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('wrong-photos failed: %r\n' % (exc,))
    try:
        image_credits(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('image credits failed: %r\n' % (exc,))
    try:
        alt_digits(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('alt digits failed: %r\n' % (exc,))
    # مسارات الفريمات: مفيش مسار ميت ولا صورة مكررة على نفس الصفحة (main 26/12 14:45)
    try:
        frame_final_pass(root, _frame_table(root))
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('frame final pass failed: %r\n' % (exc,))
    # آخر تمريرة: الكريدت والنوع على الكروت اللي فيها فريم (main 26/12 13:56)
    try:
        _bad = frame_type_credit(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('frame type/credit failed: %r\n' % (exc,))
        _bad = 0
    if _bad:
        sys.stderr.write('frame type/credit: FAILED - %d card(s) carry a credit that is not the image owner\n' % _bad)
        return 4
    # alt الفريم على كل صفحة منشورة، مش على الكروت بس (main 26/12 14:07)
    try:
        frame_alt_pass(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('frame alt pass failed: %r\n' % (exc,))
    # مسارات ميتة على صفحات قديمة (main 28/12 08:13): تتصلّح قبل البوابة، والبوابة
    # تفضل زي ما هي — مايتعدّاش بناء فيه صورة مكسورة.
    try:
        repair_dead_refs(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('dead frame path repair failed: %r\n' % (exc,))
    # البوابة الأخيرة: صورة مكسورة = بناء فاشل، مهما كان السبب (main 26/12 14:45)
    _gp = frame_path_guard(root)
    if _gp:
        return _gp
    return 0



def image_counters(root='docs'):
    """عدّادات الصور بعد التمريرة الأخيرة (main 26/12 20:37): الرقم اللي كان بيتطبع
    جوه 17-build.py كان بيتقاس قبل seal_cap، فما كانش رقم الموقع. الختم =
    /assets/lib/neutral.jpg بالظبط، والفريمات = /assets/fallback/ — والاتنين فيهم
    «neutral»، وده اللي كان بيخلط الرقمين. التلاتة بيتطبعوا كل بناء ولو صفر.
    """
    news = os.path.join(root, 'news')
    seal_n = lib_n = tot = 0
    lib_use = {}
    for dn in sorted(os.listdir(news)):
        p = os.path.join(news, dn, 'index.html')
        if not os.path.isfile(p):
            continue
        try:
            hh = open(p, encoding='utf-8').read()
        except OSError:
            continue
        im = [x for x in re.findall(r'<img[^>]+src="([^"]+)"', hh) if 'logo' not in x]
        if not im:
            continue
        tot += 1
        i0 = str(im[0]).split('?')[0].strip()
        if i0.rstrip('/').endswith('/lib/neutral.jpg'):
            seal_n += 1
        elif '/assets/fallback/' in i0:
            lib_n += 1
            ln = os.path.basename(i0)
            lib_use[ln] = lib_use.get(ln, 0) + 1
    print('seal as fallback: %d of %d (%.1f%%)'
          % (seal_n, tot, 100.0 * seal_n / max(1, tot)), file=sys.stderr)
    print('library frame: %d of %d (%.1f%%)'
          % (lib_n, tot, 100.0 * lib_n / max(1, tot)), file=sys.stderr)
    ltop = max(lib_use.values()) if lib_use else 0
    print('library frame diversity: %d distinct, top frame used %d times (%.1f%% of library pages)'
          % (len(lib_use), ltop, 100.0 * ltop / max(1, lib_n)), file=sys.stderr)
    return 0


if __name__ == '__main__':
    _root = sys.argv[1] if len(sys.argv) > 1 else 'docs'
    _rc = main(_root)
    # العدّادات بتتطبع مهما كان مسار الخروج — الغياب مش معلومة (main 26/12 20:05).
    try:
        image_counters(_root)
    except Exception as _exc:  # pragma: no cover
        sys.stderr.write('image counters failed: %r\n' % (_exc,))
    sys.exit(_rc)
