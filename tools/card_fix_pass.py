#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تمريرة الإصلاح على الـHTML النهائي — بتصلّح بس، وبتطبع كل حاجة عملتها بالعدد والاسم.

(main 31/12 10:21) فصلنا الإصلاح عن العدّاد: ده الملف اللي بيلمس الملفات،
و`tools/card_guard.py` بيعدّ بس وما بيلمسش حاجة. الترتيب في الوركفلو: fix الأول،
guard بعده — لو الـguard لقى حاجة بعد الـfix يبقى الـfix مش كفاية، وده اللي عايزين نشوفه.

قاعدة الموت (main 1/1 13:44): ٢٣ كلمة، العنوان والستاندفرست، والاستثناء لكل خبر مش لكل قسم.
الإصلاحات الأربعة:
  ١) شعار الموقع على كارت → فريم من قسمه (والكابشن «صورة تعبيرية»).
  ٢) كابشن مصدر ممنوع (سكاي نيوز) → يتشال مع الصورة، والفريم بداله.
  ٣) صورة ملفها مش موجود (٤٠٤) → فريم من القسم.
  ٤) كارت بلا أي وسائط → تايبوجرافي `pimg--none`. الكارت التايبوجرافي `f2-typo`
     وسائط سليمة وما بيتلمسش. اللي مفيش مكان يتحط فيه النص بيتسمى unfixable.
"""
import os, re, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
BANNED = ('سكاي نيوز', 'sky news', 'سكاي نيوز عربية')
AR2SEC = {'حوادث': 'hawadeth', 'رياضة': 'riyada', 'فن': 'fan', 'عالمي': 'alami', 'عربي': 'arabi',
          'اقتصاد': 'iqtisad', 'سياسة': 'siyasa', 'أخبار': 'akhbar', 'مصر': 'misr',
          'تعليم': 'taelim', 'صحة': 'sihha', 'سيارات': 'sayarat', 'تاريخ': 'tarikh',
          'تكنولوجيا': 'teknologia', 'أحدث الأخبار': 'akhbar'}
SECNAME = {v: k for k, v in AR2SEC.items()}
CARD = re.compile(r'<article class="(?:pitem|pcarditem|f2-card[^"]*)"[\s\S]*?</article>')
CAP = re.compile(r'<span class="(?:pimg-cap|f2-cap|f2-cred)">([\s\S]*?)</span>')


def has_media(blk):
    return ('<img' in blk) or ('pimg--none' in blk) or ('f2-typo' in blk)


def load_pool():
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
        print('card fix: frames-by-section.json missing or empty — SCANNED 0, nothing fixed')
        return 1
    used = set()
    pages = cards = 0
    logo_fixed = banned_fixed = missing_fixed = empty_fixed = 0
    unfixable = []
    for root, _d, files in os.walk(os.path.join(ROOT, DOCS)):
        if 'index.html' not in files:
            continue
        path = os.path.join(root, 'index.html')
        try:
            html = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        if ('<article class="pitem"' not in html and '<article class="pcarditem"' not in html
                and '<article class="f2-card' not in html):
            continue
        pages += 1
        changed = [False]

        def fix(m):
            nonlocal cards, logo_fixed, banned_fixed, missing_fixed, empty_fixed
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
            missing_file = False
            if src.startswith('/'):
                _rel = src.lstrip('/')
                missing_file = not (os.path.isfile(os.path.join(ROOT, DOCS, _rel))
                                    or os.path.isfile(os.path.join(ROOT, _rel)))
            need_frame = (is_logo or bad_cap or missing_file) or (not src)
            # (main 1/1 13:44) القاعدة على الخبر مش على القسم: الحوادث مش كلها موت،
            # وسرقة أو ضبط في «حوادث» بياخد فريمه. و«إصابة/مصاب» اتشالوا: دول مش موت.
            death = any(w in head for w in ('قتل', 'مقتل', 'قتيل', 'قتلى', 'جثة', 'جثث',
                                            'جثمان', 'جثامين', 'وفاة', 'وفيات', 'توفيت',
                                            'مصرع', 'حريق', 'حرائق', 'غرق', 'انتحار',
                                            'ضحايا', 'دموي', 'صعق', 'مفقود', 'مفقودين',
                                            'فقدنا', 'انتشال')) or bool(
                re.search(r'(?<![ء-ي])ال?(?:موت|توفي)(?![ء-ي])', head))
            pick = ''
            if need_frame and not death:
                for f in pool:
                    if f not in used:
                        pick = f
                        used.add(f)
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
                    if is_logo:
                        logo_fixed += 1
                    if bad_cap:
                        banned_fixed += 1
                    if missing_file:
                        missing_fixed += 1
                if CAP.search(blk):
                    blk = CAP.sub('<span class="pimg-cap">صورة تعبيرية</span>', blk, count=1)
                changed[0] = True
            if not has_media(blk):
                nm = SECNAME.get(sec, '') or _cname
                words = ' '.join(head.split()[:3])
                # (main 31/12 10:05) كارت الرئيسية `f2-card` وسائطه في `f2-card-m` وبلوكه
                # التايبوجرافي `f2-typo` (نفس اللي المولّد بيحطه) — مش `pimg--none` بتاع
                # صفحة الخبر. كل شكل ياخد وسائطه الصح، وإلا الكارت يطلع ببلوك غريب.
                if re.match(r'<article class="f2-card', blk):
                    span = ('<span class="f2-card-m"><span class="f2-typo"%s><b>%s</b></span></span>'
                            % ((' data-sec="%s"' % sec) if sec else '', nm))
                else:
                    span = ('<span class="pimg pimg--none" data-section="%s"><span class="pimg-c">'
                            '<span class="pimg-c-s">%s</span><span class="pimg-c-h">%s</span>'
                            '</span></span>' % (sec, nm, words))
                _anchors = ('<div class="ptxt">', '<div class="f2-txt">', '<h3', '<h2')
                _done = False
                for _a in _anchors:
                    if _a in blk:
                        blk = blk.replace(_a, span + _a, 1)
                        _done = True
                        break
                if not _done:
                    _open = re.match(r'<article\b[^>]*>', blk)
                    if _open:
                        blk = _open.group(0) + span + blk[_open.end():]
                        _done = True
                if _done:
                    empty_fixed += 1
                    changed[0] = True
                else:
                    unfixable.append('%s[%s]' % (path, (head or '?')[:40]))
            return blk
        new = CARD.sub(fix, html)
        if new != html:
            open(path, 'w', encoding='utf-8').write(new)
    line = ('card fix: %d page(s) · %d card(s) · logo %d · banned-credit %d · missing-file %d'
            ' · empty fixed %d · unfixable %d%s'
            % (pages, cards, logo_fixed, banned_fixed, missing_fixed, empty_fixed, len(unfixable),
               (' · unfixable: ' + ', '.join(unfixable[:3])) if unfixable else ''))
    print(line)
    try:
        with open(os.path.join(ROOT, 'content', 'build-notes.txt'), 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
