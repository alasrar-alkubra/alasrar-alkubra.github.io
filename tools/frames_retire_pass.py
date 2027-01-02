#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تمريرة التقاعد — بعد البناء، على كل صفحة منشورة (main 29/12 07:56 و07:59).

الملف المرجعي لوحده ديكور لو البناء سايب صفحات من بناء قديم. التمريرة دي بتقرا
المكتبة المولّدة من المرجع (assets/fallback/index.json + content/frames-by-section.json)
وتمشي على **كل** صفحة في docs، مش على اللي البناء كتبها بس:

  فريم مش في المرجع أو متشال → بيتبدّل بفريم من قسم الصفحة نفسه من المرجع.
  القسم مالهوش فريم في المرجع (حوادث/وفيات) → الفيجور بيتشال، الصفحة تفضل بدون صورة.
  الكابشن على أي فيجور مصدره /assets/fallback/: «صورة تعبيرية» وصفر كريدت ناشر.

الاسم بيتغيّر في كل مكان في الصفحة: src بمقاسين الاقتباس، srcset، وonerror
(`this.src='/assets/fallback/x.jpg'`) — اللي كان بيخلّي العدّاد يقول ٤٠٦٩ والتمريرة تشوف ١٧٠.

السطر بيطلع في كل بناء، ومعاه سطر لكل فريم لسه ظاهر: `<frame> on <n> page(s)`.
"""
import hashlib
import json
import os
import re
import sys

ROOT = '.'
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
FIG = re.compile(r'<figure class="pfig"[\s\S]*?</figure>')
ANYREF = re.compile(r'/assets/fallback/([^"\'\s>)]+)')
# (main 29/12 09:13) صفحات الأخبار اللي مالهاش فيجور خالص: بتاخد فريم قسمها.
# والحوادث بتاخد فريم محايد ليه علاقة بالحادث ومفيهوش وش حد — عربية شرطة، إسعاف، محكمة، حريق.
# الاتنين اتشافوا بالعين قبل ما يدخلوا القائمة.
# (main 29/12 09:17) الفريم بيتطابق مع **كلام الخبر**، مش مع القسم ولا بالتساوي.
# حريق على خبر مخدرات = نفس عيب SECTION_PHOTO. والفريم الأنعم لما مفيش ولا كلمة من دول.
HAW_FIRE = ('حريق', 'اشتعل', 'احتراق', 'النيران', 'نيران', 'التهمت', 'حريق هائل')
HAW_AMB = ('وفاة', 'وفيات', 'متوفى', 'متوفاة', 'توفي', 'توفيت', 'جثة', 'جثامين', 'جثمان',
           'مصرع', 'لقى مصرعه', 'قتيل', 'قتلى', 'إصابة', 'اصابة', 'مصاب', 'مصابين', 'إصابات')
HAW_COURT = ('محكمة', 'المحكمة', 'حكم', 'أحكام', 'قضت', 'إحالة', 'النيابة', 'نيابة', 'حبس',
             'استئناف', 'مؤبد', 'براءة', 'غرامة', 'جلسة', 'قضائي')
HAW_POLICE = ('ضبط', 'ضبطت', 'القبض', 'قبض', 'أمن', 'الأمن', 'شرطة', 'مخدرات', 'متهم',
              'متهمين', 'تشكيل عصابي', 'مباحث', 'كمين', 'تفتيش')
# (main 29/12 09:23) خبر الشارع: حادث/تصادم/دهس = شرطة. و«طريق» لوحدها مش كفاية —
# «طريق الأوتوستراد» بتيجي في أخبار ملهاش علاقة بالحوادث، فبتتحسب بس مع كلمة حادث.
HAW_TRAFFIC = ('حادث', 'حوادث', 'تصادم', 'دهس')
HAW_ROAD = ('طريق', 'طرق')
# الأقوى الأول عند التعادل: النار أقوى صورة، فمتحطش على خبر ملهوش علاقة بالنار
HAW_ORDER = (('fire', HAW_FIRE, 'neutral-news-fire-building-night.jpg'),
             ('ambulance', HAW_AMB, 'ambulance-egypt.jpg'),
             ('court', HAW_COURT, 'neutral-eg-court-high-court.jpg'),
             ('police', HAW_POLICE, 'police-car-egypt.jpg'))
# مفيش ولا كلمة من دول: أنعم فريم، مش حريق
HAW_NEUTRAL = ('neutral-news-court-empty-hall.jpg', 'police-car-egypt-2.jpg')
# (main 29/12 09:46) پول الشرطة: عربية شرطة + تقاطع طرق + ساحة عربيات.
# الفريم بيقول «مكان» مش «فعل» — مفيش حريق ولا إسعاف على خبر ضبط.
POLICE_POOL = ('police-car-egypt.jpg', 'police-car-egypt-2.jpg',
               'neutral-cars-highway-junction.jpg', 'neutral-cars-storage-yard.jpg')
SEC_ALIAS = {'sihha': 'seha', 'seha': 'seha', 'mohafazat': 'misr'}
_FRAME_CAPS = None


def _norm_frame_name(n):
    """نفس تطبيع frame_retired: بلا مجلد، بلا neutral-، بلا امتداد، بلا -thumb."""
    n = os.path.basename(str(n or '')).strip().lower()
    if n.startswith('neutral-'):
        n = n[len('neutral-'):]
    for _ext in ('.jpg', '.jpeg', '.png', '.webp'):
        if n.endswith(_ext):
            n = n[:-len(_ext)]
            break
    if n.endswith('-thumb'):
        n = n[:-len('-thumb')]
    return n


def _frame_caps():
    """(main 2/1 14:36) الكابشن من content/frame-captions.json بس — مكتب الصور، ٢٢٦ فريم."""
    global _FRAME_CAPS
    if _FRAME_CAPS is None:
        _FRAME_CAPS = {}
        try:
            with open(os.path.join('content', 'frame-captions.json'), encoding='utf-8') as _fh:
                for _k, _v in (json.load(_fh) or {}).items():
                    _n = _norm_frame_name(_k)
                    _c = re.sub(r'\s+', ' ', str(_v or '')).strip()
                    if _n and _c:
                        _FRAME_CAPS[_n] = _c
        except (OSError, ValueError) as _exc:
            sys.stderr.write('frame captions unreadable: %r\n' % (_exc,))
    return _FRAME_CAPS


def frame_caption(src):
    return _frame_caps().get(_norm_frame_name(src), '')


def _fig_caption_inner(fig, cap):
    """نص الكابشن الجديد لفيجور: كابشن الفريم + كريدت لو موجود، ووسم القسم زي ما هو."""
    mc = CAP.search(fig)
    if not mc:
        return ''
    inner = mc.group(2)
    cat = ''
    rest = inner
    mcat = re.match(r'^\s*(<span class="pfig-cat">[\s\S]*?</span>)', rest)
    if mcat:
        cat = mcat.group(1)
        rest = rest[mcat.end():]
    credit = ''
    mcr = re.search(r'(—\s*الصورة:\s*[^<]*)\s*$', rest)
    if mcr:
        credit = ' ' + mcr.group(1).strip()
    text = cap + credit
    return ('%s %s' % (cat, text)) if cat else text


def swap_frame_caption(text, old_src, new_src):
    """(main 2/1 14:36) الصورة والكابشن بيتغيّروا مع بعض أو مايتغيّرش ولا واحد فيهم.
    كانت التمريرة بتستبدل مسار الصورة بس، فالقارئ يشوف فريم محايد وتحته كابشن قديم."""
    cap = frame_caption(new_src)
    if not cap:
        return text, False
    changed = False
    for m in list(FIG.finditer(text)):
        fig = m.group(0)
        if ('/assets/fallback/' + old_src) not in fig:
            continue
        mc = CAP.search(fig)
        if not mc:
            continue
        new_fig = fig.replace('/assets/fallback/' + old_src, '/assets/fallback/' + new_src)
        inner = _fig_caption_inner(fig, cap)
        mc2 = CAP.search(new_fig)
        if not inner or not mc2:
            continue
        new_fig = new_fig[:mc2.start()] + mc2.group(1) + inner + mc2.group(3) + new_fig[mc2.end():]
        text = text.replace(fig, new_fig, 1)
        changed = True
        break
    return text, changed


FIG_TPL = ('<figure class="pfig"><img src="/assets/fallback/%s" alt="صورة تعبيرية" width="728" '
           'height="410" loading="eager" referrerpolicy="no-referrer">'
           '<figcaption class="pfig-cap"><span class="pfig-cat">%s</span>صورة تعبيرية</figcaption></figure>')

FIG_FB = re.compile(r'<figure class="pfig"[\s\S]{0,400}?/assets/fallback/([^"\']+)')
FIRE_FRAMES = ('neutral-news-fire-building-night.jpg', 'neutral-news-fire-window-smoke.jpg')


def _story_text(html):
    """كلام الخبر نفسه: العنوان + المتن لحد آخر البلوك (مش الصفحة كلها)."""
    h1 = re.search(r'<h1 class="ph1">([\s\S]*?)</h1>', html)
    head = h1.group(1) if h1 else ''
    body = html.split('<div class="pbody">')
    tail = body[1] if len(body) > 1 else ''
    for stop in ('<div class="pfollow"', '<div class="ptags"', '</article>'):
        cut = tail.find(stop)
        if cut > 0:
            tail = tail[:cut]
    return re.sub(r'<[^>]+>', ' ', head + ' ' + tail)


def _pick_frame(sec, slug, text, fire_ok, by_sec):
    """الفريم من كلام الخبر. النار متتحطش على خبر مفيهوش نار، حتى في قسم الحوادث."""
    if sec == 'hawadeth':
        scores = []
        for name, words, img in HAW_ORDER:
            hits = [w for w in words if w in text]
            if name == 'police':
                thits = [w for w in HAW_TRAFFIC if w in text]
                hits += thits
                if thits and any(w in text for w in HAW_ROAD):
                    hits.append('road')
            if hits and (name != 'fire' or fire_ok):
                scores.append((len(hits), -len(scores), name, img))
        if scores:
            scores.sort(reverse=True)
            return scores[0][3], scores[0][2]
        return HAW_NEUTRAL[int(hashlib.md5(slug.encode()).hexdigest(), 16) % len(HAW_NEUTRAL)], 'neutral'
    base = list(by_sec.get(SEC_ALIAS.get(sec, sec)) or [])
    pool = [f for f in base if fire_ok or f not in FIRE_FRAMES] or \
           [f for f in base if f not in FIRE_FRAMES]
    if not pool:
        return '', ''
    return pool[int(hashlib.md5(slug.encode()).hexdigest(), 16) % len(pool)], 'section'


SEC_OWN = re.compile(r'class="pmore pmore--sec" href="/section/([a-z]+)/"')
SEC_ANY = re.compile(r'/section/([a-z]+)/')
CAP = re.compile(r'(<figcaption[^>]*>)([\s\S]*?)(</figcaption>)')
# كارت الصورة في القوائم: <span class="pimg...">...img...</span><span class="pimg-cap">نص</span>
# (main 29/12 08:26) الفريم على الكارت كان بيقول «الصورة: الشرق الأوسط» — نسبة غلط لقارئ.
# (main 29/12 08:28) الـonerror بيسقط على فريم من مكتبتنا، والكابشن بيفضل كريدت الناشر.
# فبنجبر الـhandler نفسه يغيّر الكابشن في نفس اللحظة — البحث من فوق (closest) مش من الجنب.
# (main 29/12 12:45) حارس الشعار على المسار مش على العنصر: أي <img src="/assets/lib/...">
# بره الهيدر ممنوع. الكارت في الرئيسية <span class="f2-card-m"> مش فيجور، فحارس الفيجور عدّاه.
LOGO_ANY = re.compile(r'<img[^>]*src="/assets/lib/[^"]+"[^>]*>')
AR2SEC = {'حوادث': 'hawadeth', 'رياضة': 'riyada', 'فن': 'fan', 'عالمي': 'alami', 'عربي': 'arabi',
          'اقتصاد': 'iqtisad', 'سياسة': 'siyasa', 'محافظات': 'mohafazat', 'أخبار': 'akhbar',
          'مصر': 'misr', 'تعليم': 'taelim', 'صحة': 'sihha', 'سيارات': 'sayarat',
          'تكنولوجيا': 'teknologia', 'تاريخ': 'tarikh'}
CHIP = re.compile(r'<span class="f2-chip">([^<]{1,20})</span>')

ONERR = re.compile(r"onerror=\"this\.onerror=null;this\.src='(/assets/(?:fallback|lib)/[^']+)'\"")
ONERR_NEW = ("onerror=\"this.onerror=null;this.src='%s';"
             "var c=this.closest('a')||this.parentNode;if(c){var k=c.querySelector('.pimg-cap');"
             "if(k)k.textContent='صورة تعبيرية'}\"")
CARD = re.compile(r'(<span class="pimg[^"]*">[\s\S]{0,800}?</span>\s*<span class="pimg-cap">)([\s\S]{0,160}?)(</span>)')


def _load(p, key=None):
    try:
        d = json.load(open(os.path.join(ROOT, p), encoding='utf-8'))
    except Exception:
        return {}
    return (d.get(key) or {}) if key else d


def _stems(name):
    """مطابقة بالاسم نفسه بس (main 29/12 08:02): شيل fb-/neutral- كان بيخلّي الفريم
    الصح (fb-x) يتحسب نسخة من الاسم الغلط المتشال (x) فيتشال بالغلط."""
    n = os.path.basename(str(name or '')).strip()
    out = {n}
    if n.endswith('.jpg'):
        out.add(n[:-4])
    else:
        out.add(n + '.jpg')
    return out


def main():
    lib = _load('assets/fallback/index.json')
    by_sec = _load('content/frames-by-section.json', 'sections')
    retired = set()
    for x in (_load('content/frames-retired.json').get('retired') or []):
        n = str((x or {}).get('frame') or '').strip()
        if n:
            retired |= _stems(n)

    allowed = set()
    for f in (lib.get('frames') or []):
        allowed |= _stems(f.get('file'))
        allowed |= _stems(f.get('id'))
    if not allowed:
        print('frame retire pass: NO LIBRARY - nothing checked')
        return 1
    # (main 1/1 13:10) المرجع هو نفس المرجع اللي البناء بيقرا منه. مكتبة
    # assets/fallback/index.json فضلت ٢١٨ فريم، وcontent/frames-index.json فيه ٣٨٣،
    # فـ٢٨٦ فريم شغال على الموقع كان بيتحسب «برّه المرجع» ويتستبدل في كل بناء —
    # ومنهم إطار كوبا الجوي، وده سبب إن صفحة كوبا كانت ترجع لفريم الميناء كل مرة.
    _lib_n = len(lib.get('frames') or [])
    _ci_n = 0
    for _sec, _fr in ((_load('content/frames-index.json').get('sections') or {})).items():
        for _f in (_fr or []):
            _fn = str((_f or {}).get('file') or '').strip()
            if _fn:
                allowed |= _stems(_fn)
                _ci_n += 1
    # (main 2/1 14:43) الخريطة نفسها مرجع. `fallback-map.json` هو اللي البناء بيختار منه،
    # وفيه ٩ فريمات سليمة مش في frames-index، فكان البناء يحطها والتمريرة تستبدلها في نفس
    # البناء: شغل ضايع، والفريم ما بيظهرش أبدًا. المرجع بقى اتحاد التلاتة.
    _map_n = 0
    for _msec, _mv in ((_load('content/fallback-map.json').get('sections') or {})).items():
        for _mf in ((_mv or {}).get('frames') or []):
            if str(_mf or '').strip():
                allowed |= _stems(_mf)
                _map_n += 1
    print('frame retire reference: library=%d frame(s) + content/frames-index=%d + fallback-map=%d '
          '= %d name(s), retired=%d'
          % (_lib_n, _ci_n, _map_n, len(allowed), len(retired)))

    pool_all = [f for v in by_sec.values() for f in (v or [])]
    pages = refs = bad = replaced = removed = unresolved = captions = 0
    changed_pages = 0
    bad_names = 0
    cards_before = cards_after = 0
    onerr_guarded = 0
    hero_added = 0
    hero_hawadeth = 0
    hero_skipped = 0
    haw_why = {}
    fire_swapped = 0
    logo_removed = 0
    logo_card_removed = 0
    logo_card_empty = [0]
    typo_cards = 0
    orphan_caps = 0
    logo_onerr_fixed = 0
    police_spread = 0
    rep = {}
    badnames = {}
    still = {}

    for root, _dirs, files in os.walk(os.path.join(ROOT, DOCS)):
        if 'index.html' not in files:
            continue
        path = os.path.join(root, 'index.html')
        try:
            html = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        pages += 1
        names = ANYREF.findall(html)
        if not names:
            continue
        refs += len(names)
        sec = ''
        m = SEC_OWN.search(html) or SEC_ANY.search(html)
        if m:
            sec = m.group(1)
        pool = list(by_sec.get(sec) or []) or list(pool_all)
        used = set(os.path.basename(n) for n in names if _stems(n) & allowed)
        new = html
        page_bad = {}
        for name in names:
            if not (_stems(name) & retired) and (_stems(name) & allowed):
                continue
            page_bad[name] = page_bad.get(name, 0) + 1
            if new.count('/assets/fallback/' + name) == 0:
                continue  # اتبدّل خلاص في نفس الصفحة
            pick = ''
            for c in pool:
                if c not in used:
                    pick = c
                    used.add(c)
                    break
            if pick:
                # (main 2/1 14:36) الصورة والكابشن مع بعض: الكابشن من الفريم الجديد
                new2, _capped = swap_frame_caption(new, name, pick)
                new = new2
                if not _capped:
                    new = new.replace('/assets/fallback/' + name, '/assets/fallback/' + pick)
                replaced += 1
            else:
                # مفيش فريم في القسم: الفيجور كله بيتشال
                gone = False
                for m2 in FIG.finditer(new):
                    if '/assets/fallback/' + name in m2.group(0):
                        new = new.replace(m2.group(0), '')
                        gone = True
                        break
                if gone:
                    removed += 1
                else:
                    # (main 29/12 09:51) الشعار مش صورة خبر: لو الفيجور مش قابل للحذف،
                    # بنحذف الصورة نفسها من الفيجور والتعبئة بعدها بتديله فريم قسمه.
                    new = re.sub(r'<img[^>]*src="/assets/fallback/' + re.escape(name) + r'"[^>]*>', '', new)
                    unresolved += 1
        for name, c in page_bad.items():
            bad += c
            bad_names += 1
            badnames[name] = badnames.get(name, 0) + 1
            still[name] = still.get(name, 0) + 1

        # (main 29/12 09:51) شعار الموقع دخل كصورة خبر على صفحات: بيتشال والفيجور يتعاد تعبئته
        if '/assets/lib/neutral.jpg' in new:
            for m9 in list(FIG.finditer(new)):
                if '/assets/lib/neutral.jpg' in m9.group(0):
                    new = new.replace(m9.group(0), '')
                    logo_removed += 1
        # (main 29/12 12:45) الشعار بره الهيدر: بيتشال من أي كارت، والكارت بياخد فريم قسمه.
        if '/assets/lib/' in new:
            _hm = re.search(r'<header[\s\S]*?</header>', new)
            _hs, _he = (_hm.start(), _hm.end()) if _hm else (-1, -1)

            def _logo_card(m10):
                nonlocal logo_card_removed
                if _hs <= m10.start() < _he:
                    return m10.group(0)
                logo_card_removed += 1
                _chip = None
                for _c in CHIP.finditer(new[max(0, m10.start() - 1200):m10.start()]):
                    _chip = _c.group(1).strip()
                _csec = AR2SEC.get(_chip or '', sec)
                _cpool = list(by_sec.get(_csec) or []) or list(by_sec.get(sec) or []) or list(pool_all)
                _cpick = ''
                for _f in _cpool:
                    if _f not in used:
                        _cpick = _f
                        used.add(_f)
                        break
                if not _cpick:
                    # (main 29/12 14:55) مش بنكرر فريم مستعمل: الصورة تتشال، والتمريرة
                    # اللي بعدها بتحوّل الكارت تايبوجرافي نضيف (pimg--none) — مش سبان فاضي.
                    logo_card_empty[0] += 1
                    return ''
                _tag = m10.group(0).replace('/assets/lib/', '/assets/fallback/').replace(
                    re.search(r'src="/assets/lib/([^"]+)"', m10.group(0)).group(1), _cpick)
                _tag = re.sub(r'alt="[^"]*"', 'alt=""', _tag)
                return _tag
            new = LOGO_ANY.sub(_logo_card, new)

        # (main 29/12 14:55) كارت من غير صورة = كارت تايبوجرافي نضيف، مش سبان فاضي
        # وكابشن يتيم تحته. الصورة والسبان والكابشن بيتشالوا مع بعض، والكارت بياخد
        # pimg--none بعنوانه وقسمه — نفس شكل _cap_seals بالظبط.
        _EMPTY11 = re.compile(r'<span class="(pimg[^"]*)">\s*</span>'
                              r'(\s*<span class="(?:pimg-cap|f2-cap)">[^<]*</span>)?')
        _ART11 = re.compile(r'<article\b[\s\S]*?</article>')

        def _art11(m12):
            nonlocal typo_cards, orphan_caps
            blk = m12.group(0)

            def _rep11(m13):
                nonlocal typo_cards
                typo_cards += 1
                _cm = CHIP.search(blk) or re.search(r'class="pchip">([^<]+)<', blk)
                _nm = _cm.group(1).strip() if _cm else ''
                _nm = _nm or {_v: _k for _k, _v in AR2SEC.items()}.get(sec, sec)
                _slug11 = AR2SEC.get(_nm, sec) if isinstance(AR2SEC, dict) else sec
                _h3m = re.search(r'<h[23][^>]*>([\s\S]*?)</h[23]>', blk)
                _w11 = ' '.join(re.sub(r'<[^>]+>', '', _h3m.group(1)).split()[:3]) if _h3m else ''
                _cls11 = m13.group(1)
                if 'pimg--none' not in _cls11:
                    _cls11 += ' pimg--none'
                return ('<span class="%s" data-section="%s"><span class="pimg-c">'
                        '<span class="pimg-c-s">%s</span><span class="pimg-c-h">%s</span>'
                        '</span></span>' % (_cls11, _slug11, _nm, _w11))
            blk = _EMPTY11.sub(_rep11, blk)
            if '<img' not in blk and 'pimg-cap' in blk:
                _n_before = blk.count('pimg-cap')
                blk = re.sub(r'<span class="(?:pimg-cap|f2-cap)">[^<]*</span>', '', blk)
                orphan_caps += _n_before - blk.count('pimg-cap')
            return blk
        new = _ART11.sub(_art11, new)
        # الكابشن: على فيجور الفريم بس — كابشن صورة المصدر بيفضل زي ما هو
        # الـonerror لازم يغيّر الكابشن مع الصورة
        def _onerr(m7):
            nonlocal onerr_guarded, logo_onerr_fixed
            onerr_guarded += 1
            _tgt = m7.group(1)
            if _tgt.startswith('/assets/lib/'):
                # (main 29/12 13:04) احتياطي الصورة المكسورة لازم يبقى فريم القسم، مش شعار
                # الموقع — الشعار على كارت بيبان زي «الصورة مش نزلت»، وهو نفس اللي بنحاربه.
                _fpick = ''
                for _f in pool:
                    _fpick = _f
                    break
                if _fpick:
                    _tgt = '/assets/fallback/' + _fpick
                    logo_onerr_fixed += 1
            return ONERR_NEW % _tgt
        new = ONERR.sub(_onerr, new)

        # كارت الصورة: فريم من عندنا ← «صورة تعبيرية» بدون أي كريدت ناشر
        def _card(m5):
            nonlocal cards_before, cards_after
            head, body, tail = m5.group(1), m5.group(2), m5.group(3)
            # الصورة اللي الكارت بيعرضها فعلاً (src) — مش onerror. صورة المصدر كارت الـonerror
            # بتاعها فيه فريم، ومسح كريدت الناشر عنها كان هيمسح ١٤ ألف كريدت حقيقي.
            mi = re.search(r'<img[^>]*\bsrc="([^"]+)"', head)
            src = mi.group(1) if mi else ''
            if not (src.startswith('/assets/fallback/') or src == '/assets/lib/neutral.jpg'):
                return m5.group(0)
            if 'الصورة' in body or 'المصدر' in body:
                cards_before += 1
                return head + 'صورة تعبيرية' + tail
            if 'صورة تعبيرية' not in body:
                cards_after += 1
                return head + 'صورة تعبيرية' + tail
            return m5.group(0)
        new = CARD.sub(_card, new)

        def _fig(m4):
            """(main 2/1 14:36) الكابشن بيتحدد من الفريم اللي على الصفحة دلوقتي.
            الفهرس مالوش كابشن للفريم ده = النص مايتلمسش، ومفيش كابشن عام بديل."""
            nonlocal captions
            fig = m4.group(0)
            if '/assets/fallback/' not in fig:
                return fig
            mi = re.search(r'<img[^>]*\bsrc="([^"]+)"', fig)
            cap = frame_caption(mi.group(1)) if mi else ''
            if not cap:
                return fig
            mc = CAP.search(fig)
            if not mc:
                return fig
            want = _fig_caption_inner(fig, cap)
            if not want:
                return fig
            if re.sub(r'\s+', ' ', mc.group(2)).strip() == re.sub(r'\s+', ' ', want).strip():
                return fig
            captions += 1
            return fig[:mc.start()] + mc.group(1) + want + mc.group(3) + fig[mc.end():]

        new = FIG.sub(_fig, new)
        # صفحة خبر مالهاش فيجور خالص: بتاخد فريم قسمها، والحوادث فريم محايد للحادث
        # الحصر في البلوك نفسه: مفيش فيجور في المقال خالص. البحث المفتوح في الصفحة
        # بيلاقي كروت الشريط الجانبي ويحسبها صورة الخبر (نفس غلط عدّ الـ٢٧٠).
        slug = os.path.basename(root)
        stext = _story_text(new)
        fire_ok = any(w in stext for w in HAW_FIRE)
        if not FIG.search(new) and '<figure' not in new.split('<div class="pbody">')[0]:
            pick, kind = _pick_frame(sec, slug, stext, fire_ok, by_sec)
            if pick:
                # نفس مكان الفيجور في كل صفحة موجودة: بعد العنوان وقبل سطر التوقيع
                pos = -1
                h1 = new.find('<h1 class="ph1"')
                if h1 >= 0:
                    endh = new.find('</h1>', h1)
                    if endh >= 0:
                        pos = endh + len('</h1>')
                if pos < 0:
                    anchor = '<div class="pbody">'
                    pos = new.find(anchor) if anchor in new else -1
                if pos >= 0:
                    new = new[:pos] + FIG_TPL % (pick, sec) + new[pos:]
                    hero_added += 1
                    if sec == 'hawadeth':
                        hero_hawadeth += 1
                        haw_why[kind] = haw_why.get(kind, 0) + 1
                else:
                    hero_skipped += 1
            else:
                hero_skipped += 1
        else:
            # حارس النار: فريم حريق على خبر مفيهوش ولا كلمة نار = بيقول للقارئ إن ده خبر حريق
            fm = FIG_FB.search(new)
            if fm and fm.group(1) in FIRE_FRAMES and not fire_ok:
                pick2, _kind2 = _pick_frame(sec, slug, stext, False, by_sec)
                if pick2 and pick2 not in FIRE_FRAMES:
                    new2, _capped2 = swap_frame_caption(new, fm.group(1), pick2)
                    new = new2
                    if not _capped2:
                        new = new.replace('/assets/fallback/' + fm.group(1),
                                          '/assets/fallback/' + pick2, 1)
                    fire_swapped += 1

        fm2 = FIG_FB.search(new)
        if fm2:
            rep[(sec, fm2.group(1))] = rep.get((sec, fm2.group(1)), 0) + 1
        if new != html:
            open(path, 'w', encoding='utf-8').write(new)
            changed_pages += 1

    # تحقق بعد الكتابة: الصفحات اللي لسه فيها اسم متشال
    left = {}
    left_pages = {}
    left_refs = 0
    for root, _dirs, files in os.walk(os.path.join(ROOT, DOCS)):
        if 'index.html' not in files:
            continue
        try:
            html = open(os.path.join(root, 'index.html'), encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        for name in ANYREF.findall(html):
            if (_stems(name) & retired) or not (_stems(name) & allowed):
                left[name] = left.get(name, 0) + 1
                left_refs += 1
                # (main 29/12 22:12) الرقم من غير اسم الصفحة مش إجابة: «remaining_refs=1»
                # كان بيفضل أسبوع ومحدش يعرف هو فين. كل مرجع بيتسجل بمساره.
                left_pages.setdefault(name, [])
                if len(left_pages[name]) < 5:
                    left_pages[name].append(os.path.relpath(root, DOCS))

    # (main 2/1 14:43) العددان مختلفان بالمعنى: `swaps` عدد مرات تبديل اسم فريم،
    # و`changed` عدد الصفحات اللي الـHTML بتاعها اتغيّر فعلًا. الأول كان اسمه replaced
    # والناس فهمته «صفحات» — ٤٣٥٤ مقابل ٤٦٧٨ صفحة كان بيوحي إن التمريرة بتمسح الموقع.
    print('frame retire pass: pages=%d changed=%d refs=%d bad_refs=%d bad_names=%d swaps=%d '
          'removed=%d seal=%d captions=%d'
          % (pages, changed_pages, refs, bad, bad_names, replaced, removed, unresolved, captions))
    print('frame card credits: publisher_credit_removed=%d caption_normalised=%d' % (cards_before, cards_after))
    print('frame onerror guard: %d handler(s) set the caption too' % onerr_guarded)
    print('frame hero: %d page(s) given a section frame (hawadeth=%d, skipped=%d)'
          % (hero_added, hero_hawadeth, hero_skipped))
    # (main 29/12 09:46) توزيع صفحات الحوادث على پول الشرطة — تمريرة مستقلة على الملفات
    # المكتوبة، بترتيب ثابت حسب السلَغ (نفس الصفحة تاخد نفس الفريم في كل بناء).
    police_spread = 0
    for root3, _d3, files3 in os.walk(os.path.join(DOCS, 'news')):
        if 'index.html' not in files3:
            continue
        pth = os.path.join(root3, 'index.html')
        with open(pth, encoding='utf-8', errors='replace') as fh:
            body = fh.read()
        # (main 1/1 13:44) البوابة كانت على القسم: التمريرة دي بتشتغل على صفحات
        # حوادث بس. الفريم البوليسي غلط على أي خبر مش حادث، فالحكم على الفريم
        # نفسه مش على قسم الصفحة.
        fmm = FIG_FB.search(body)
        if not fmm or fmm.group(1) not in POLICE_POOL:
            continue
        slug3 = os.path.basename(root3)
        npick = POLICE_POOL[int(hashlib.md5(slug3.encode()).hexdigest(), 16) % len(POLICE_POOL)]
        if npick != fmm.group(1):
            body = body.replace('/assets/fallback/' + fmm.group(1), '/assets/fallback/' + npick, 1)
            with open(pth, 'w', encoding='utf-8') as fh:
                fh.write(body)
            police_spread += 1
    # الحارس بيتقاس على الحالة النهائية بعد التوزيع، مش على اللي قبلها
    rep = {}
    for root4, _d4, files4 in os.walk(os.path.join(DOCS, 'news')):
        if 'index.html' not in files4:
            continue
        with open(os.path.join(root4, 'index.html'), encoding='utf-8', errors='replace') as fh:
            body4 = fh.read()
        f4 = FIG_FB.search(body4)
        if not f4:
            continue
        s4 = SEC_OWN.search(body4)
        rep[((s4.group(1) if s4 else '?'), f4.group(1))] = rep.get(((s4.group(1) if s4 else '?'), f4.group(1)), 0) + 1
    # (main 29/12 17:50) الاسم left كان محجوز لديكت الفريمات الباقية فوق، والعدّاد ده
    # كان بيصفّره، فالسطر الأخير كان بيقع على int. عدّاد مستقل باسمه.
    hero_no_fig = 0
    stubs = 0
    for root2, _d, files2 in os.walk(os.path.join(DOCS, 'news')):
        if 'index.html' not in files2:
            continue
        with open(os.path.join(root2, 'index.html'), encoding='utf-8', errors='replace') as fh:
            body = fh.read()
        if '<figure class="pfig"' in body:
            continue
        # صفحات الريدايركت مش مقالات: مالهاش متن ولا عنوان، فمالهاش صورة أصلًا
        if 'http-equiv="refresh"' in body or 'انتقلت المادة' in body:
            stubs += 1
        else:
            hero_no_fig += 1
    print('frame hero verify: real articles without a figure = %d' % hero_no_fig)
    print('frame hero verify: redirect stubs (no article) = %d' % stubs)
    print('frame fire guard: %d page(s) had a fire frame with no fire in the story (swapped)' % fire_swapped)
    print('frame logo guard: %d figure(s) + %d card image(s) showing the site logo removed + %d broken-image fallback(s) moved off the logo' % (logo_removed, logo_card_removed, logo_onerr_fixed))
    print('frame card typographic: %d card(s) with no frame made typographic + %d orphan caption(s) removed · %d logo card(s) had no free frame' % (typo_cards, orphan_caps, logo_card_empty[0]))
    print('frame police spread: %d page(s) moved to another police-pool frame' % police_spread)
    # (main 29/12 09:28) assets/ هو المصدر، وdocs/ مرآة. لو اختلفوا، البناء هو الصح.
    _fsrc = os.path.join(ROOT, 'assets', 'fixtures.json')
    _fdst = os.path.join(ROOT, DOCS, 'assets', 'fixtures.json')
    if os.path.isfile(_fsrc):
        try:
            with open(_fsrc, 'rb') as f1, open(_fdst, 'rb') as f2:
                _same = f1.read() == f2.read()
        except OSError:
            _same = False
        print('fixtures mirror: %s' % ('identical' if _same else 'differs'))
    else:
        print('fixtures mirror: source missing (assets/fixtures.json)')
    if rep:
        (wsec, wname), wn = max(rep.items(), key=lambda kv: kv[1])
        print('frame repeat guard: max repeats of one frame in a section = %d (%s in %s)'
              % (wn, wname, wsec))
    if haw_why:
        print('frame hero hawadeth match: %s (من كلام الخبر)'
              % ' '.join('%s=%d' % (k, haw_why[k]) for k in ('fire', 'ambulance', 'court', 'police', 'neutral') if k in haw_why))
    for n, c in sorted(still.items(), key=lambda x: -x[1]):
        why = 'retired' if (_stems(n) & retired) else 'outside reference'
        print('frame outside reference: %s on %d page(s) (%s)' % (n, c, why))
    print('frame retire verify: remaining_refs=%d remaining_names=%d' % (left_refs, len(left)))
    for n, c in sorted(left.items(), key=lambda x: -x[1])[:20]:
        print('frame still on page: %s on %d page(s)' % (n, c))
        print('frame still on page: %s at %s' % (n, ' · '.join(left_pages.get(n, []) or ['?'])))
    # (main 29/12 22:05) السطر الإلزامي بيتطبع في **كل** بناء والرقم جواه: `0` معلومة،
    # والغياب مش معلومة. قبل كده كان بيطبع بس لما يلاقي فريم متقاعد، فبناء نضيف = سطر
    # ناقص = الحارس بيوقف النشر — وده اللي وقّع ٧٥٣٦ و٧٥٣٧ و٧٥٣٨.
    print('frame still on page: %d name(s) on %d ref(s) left after the pass'
          % (len(left), left_refs))
    return 0


if __name__ == '__main__':
    sys.exit(main())
