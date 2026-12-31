#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تمريرة الكروت على الـHTML النهائي: صورة المصدر ← فريم القسم ← تايبوجرافي.

(main 29/12 18:20) السلسلة الصح على الكارت، وبنفس الترتيب:
  ١) صورة المصدر /assets/news/ لو موجودة.
  ٢) فريم القسم من مرجعنا /assets/fallback/neutral-… لو مفيش صورة مصدر.
  ٣) تايبوجرافي pimg--none — بس لخبر فيه موت/إصابة/حريق أو قسم بلا فريم.
  ٤) كارت من غير img ومن غير pimg--none = عيب، مش حالة.
وكمان: الشعار على كارت يتشال، وكابشن مصدر ممنوع (سكاي نيوز) يتشال مع الصورة.

بيشتغل على الملفات المنشورة نفسها (docs/**/index.html) ويطبع سطره بالعدادات.
"""
import os, re, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
BANNED = ('سكاي نيوز', 'sky news', 'سكاي نيوز عربية')
DEATH = ('قتل', 'مقتل', 'جثة', 'جثث', 'جثمان', 'وفاة', 'وفيات', 'توفي', 'حريق', 'حرائق',
         'غرق', 'انتحار', 'ضحايا', 'إصابة', 'اصابة', 'مصاب', 'مفقود')
AR2SEC = {'حوادث': 'hawadeth', 'رياضة': 'riyada', 'فن': 'fan', 'عالمي': 'alami', 'عربي': 'arabi',
          'اقتصاد': 'iqtisad', 'سياسة': 'siyasa', 'أخبار': 'akhbar', 'مصر': 'misr',
          'تعليم': 'taelim', 'صحة': 'sihha', 'سيارات': 'sayarat', 'تاريخ': 'tarikh',
          'تكنولوجيا': 'teknologia', 'أحدث الأخبار': 'akhbar'}
SECNAME = {v: k for k, v in AR2SEC.items()}
# (main 29/12 21:50) كروت الرئيسية بتتكتب بـ`f2-card`، والكريدت في `f2-cred` وعلى
# `title` الصورة — والتمريرة كانت بتقرا `pitem/pcarditem` و`pimg-cap` بس، فكانت
# بتعدّي الرئيسية كلها. الرئيسية هي اللي بيتقاس عليها الموقع، فبتدخل من هنا.
CARD = re.compile(r'<article class="(?:pitem|pcarditem|f2-card[^"]*)"[\s\S]*?</article>')
CAP = re.compile(r'<span class="(?:pimg-cap|f2-cap|f2-cred)">([\s\S]*?)</span>')
HERO = re.compile(r'<article class="f2-big[\s\S]*?</article>')


def load_pool():
    """مرجع الفريمات: frames-by-section.json (المولّد في البناء) وإلا frames-index.json
    (المcommitted) — والمفاتيح عربية فيه، فبتتحول لسلَغ القسم."""
    for name in ('frames-by-section.json', 'frames-index.json'):
        p = os.path.join(ROOT, 'content', name)
        if not os.path.isfile(p):
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        raw = d.get('sections') if isinstance(d, dict) else None
        if not raw:
            continue
        secs, allf = {}, []
        for k, v in raw.items():
            key = AR2SEC.get(k, k)
            files = []
            for item in (v or []):
                f = item.get('file') if isinstance(item, dict) else item
                if not f:
                    continue
                if f not in allf:
                    allf.append(f)
                files.append(f)
            if files:
                secs[key] = files
        if allf:
            return secs, allf
    return {}, []


def plain(s):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', s or '')).strip()


def main():
    secs, allf = load_pool()
    if not allf:
        print('card guard: frames-by-section.json missing or empty')
        return 0
    pages = cards = 0
    logo_fixed = banned_fixed = typo_added = empty_left = missing_fixed = 0
    names = []
    for root, _d, files in os.walk(os.path.join(ROOT, DOCS)):
        if 'index.html' not in files:
            continue
        path = os.path.join(root, 'index.html')
        try:
            html = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        # (main 29/12 22:28) البوابة دي كانت بتعدّي أي صفحة مالهاش pitem/pcarditem —
        # والرئيسية كلها f2-card، فكانت بتتخطى **قبل** أي فحص. البوابة لازم تعرف نفس
        # الأشكال اللي CARD بيعرفها، وإلا الإصلاح بيبقى على الورق.
        if ('<article class="pitem"' not in html and '<article class="pcarditem"' not in html
                and '<article class="f2-card' not in html):
            continue
        pages += 1
        changed = [False]

        def fix(m):
            nonlocal cards, logo_fixed, banned_fixed, typo_added, empty_left, missing_fixed
            blk = m.group(0)
            cards += 1
            chip = re.search(r'class="(?:pchip|f2-chip)">([^<]+)<', blk)
            _cname = plain(chip.group(1)) if chip else ''
            sec = AR2SEC.get(_cname, '')
            if not sec and _cname and _cname.isascii():
                sec = _cname if _cname in SECNAME else ''
            pool = list(secs.get(sec) or []) or list(allf)
            h3 = re.search(r'<h[23][^>]*>([\s\S]*?)</h[23]>', blk)
            head = plain(h3.group(1)) if h3 else ''
            capm = CAP.search(blk)
            capt = plain(capm.group(1)) if capm else ''
            imgm = re.search(r'<img[^>]*>', blk)
            src = ''
            if imgm:
                sm = re.search(r'src="([^"]+)"', imgm.group(0))
                src = sm.group(1) if sm else ''
            bad_cap = any(b in capt.lower() for b in BANNED)
            is_logo = '/assets/lib/' in src
            # (main 29/12 22:27) الـsrc اللي بيوصل لـ٤٠٤ أسوأ من مكان فاضي: الزائر
            # بيشوف أيقونة مكسورة. بنتأكد إن الملف موجود في الشجرة اللي بتتنشر أو في
            # المصدر (النسخ لـdocs بيحصل بعد التمريرة، فالحكم على الاتنين مش على واحد).
            missing_file = False
            if src.startswith('/'):
                _rel = src.lstrip('/')
                missing_file = not (os.path.isfile(os.path.join(ROOT, DOCS, _rel))
                                    or os.path.isfile(os.path.join(ROOT, _rel)))
            need_frame = (is_logo or bad_cap or missing_file) or (not src)
            death = any(w in head for w in DEATH) or sec == 'hawadeth'
            pick = ''
            if need_frame and not death:
                for f in pool:
                    if f not in _USED:
                        pick = f
                        _USED.add(f)
                        break
            if is_logo or bad_cap or missing_file:
                if pick:
                    blk = re.sub(r'<img[^>]*>', '<img src="/assets/fallback/%s" alt="" loading="lazy" '
                                 'width="800" height="450" referrerpolicy="no-referrer">' % pick,
                                 blk, count=1)
                    if is_logo:
                        logo_fixed += 1
                    if bad_cap:
                        banned_fixed += 1
                    if missing_file:
                        missing_fixed += 1
                else:
                    blk = re.sub(r'<span class="pimg[^"]*">[\s\S]*?</span>', '', blk, count=1)
                    blk = CAP.sub('', blk)
                    typo_added += 1
                    if is_logo:
                        logo_fixed += 1
                    if bad_cap:
                        banned_fixed += 1
                    if missing_file:
                        missing_fixed += 1
                # (main 29/12 18:20) كابشن الفريم «صورة تعبيرية»، ومش بيفضل كريدت
                # الشعار ولا كريدت المصدر الممنوع.
                if CAP.search(blk):
                    blk = CAP.sub('<span class="pimg-cap">صورة تعبيرية</span>', blk, count=1)
                changed[0] = True
            if '<img' not in blk and 'pimg--none' not in blk:
                nm = SECNAME.get(sec, '')
                words = ' '.join(head.split()[:3])
                span = ('<span class="pimg pimg--none" data-section="%s"><span class="pimg-c">'
                        '<span class="pimg-c-s">%s</span><span class="pimg-c-h">%s</span>'
                        '</span></span>' % (sec, nm, words))
                blk = blk.replace('<div class="ptxt">', span + '<div class="ptxt">', 1)
                typo_added += 1
                changed[0] = True
            elif '<img' not in blk:
                pass
            if '<img' not in blk and 'pimg--none' not in blk:
                empty_left += 1
                names.append(path)
            return blk
        new = CARD.sub(fix, html)
        if new != html:
            open(path, 'w', encoding='utf-8').write(new)
    # (main 31/12 09:11) العدّاد بيمشي معاه اسم: أول ٣ صفحات فاضية بالاسم.
    line = ('card guard: %d page(s) · %d card(s) · logo %d · banned-credit %d · typographic %d · empty %d'
            ' · missing-file %d · empty: %s'
            % (pages, cards, logo_fixed, banned_fixed, typo_added, empty_left, missing_fixed,
               ', '.join(names[:3]) if names else 'none'))
    print(line)
    try:
        with open(os.path.join(ROOT, 'content', 'build-notes.txt'), 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError:
        pass
    return 0


_USED = set()
if __name__ == '__main__':
    sys.exit(main())
