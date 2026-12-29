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
import json
import os
import re
import sys

ROOT = '.'
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
FIG = re.compile(r'<figure class="pfig"[\s\S]*?</figure>')
ANYREF = re.compile(r'/assets/fallback/([^"\'\s>)]+)')
SEC_OWN = re.compile(r'class="pmore pmore--sec" href="/section/([a-z]+)/"')
SEC_ANY = re.compile(r'/section/([a-z]+)/')
CAP = re.compile(r'(<figcaption[^>]*>)([\s\S]*?)(</figcaption>)')
# كارت الصورة في القوائم: <span class="pimg...">...img...</span><span class="pimg-cap">نص</span>
# (main 29/12 08:26) الفريم على الكارت كان بيقول «الصورة: الشرق الأوسط» — نسبة غلط لقارئ.
# (main 29/12 08:28) الـonerror بيسقط على فريم من مكتبتنا، والكابشن بيفضل كريدت الناشر.
# فبنجبر الـhandler نفسه يغيّر الكابشن في نفس اللحظة — البحث من فوق (closest) مش من الجنب.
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

    pool_all = [f for v in by_sec.values() for f in (v or [])]
    pages = refs = bad = replaced = removed = unresolved = captions = 0
    bad_names = 0
    cards_before = cards_after = 0
    onerr_guarded = 0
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
                    new = new.replace('/assets/fallback/' + name, '/assets/lib/neutral.jpg')
                    unresolved += 1
        for name, c in page_bad.items():
            bad += c
            bad_names += 1
            badnames[name] = badnames.get(name, 0) + 1
            still[name] = still.get(name, 0) + 1

        # الكابشن: على فيجور الفريم بس — كابشن صورة المصدر بيفضل زي ما هو
        # الـonerror لازم يغيّر الكابشن مع الصورة
        def _onerr(m7):
            nonlocal onerr_guarded
            onerr_guarded += 1
            return ONERR_NEW % m7.group(1)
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

        def _cap(m3):
            nonlocal captions
            body = m3.group(2)
            if 'صورة تعبيرية' in body and 'الصورة:' not in body:
                return m3.group(0)
            captions += 1
            return m3.group(1) + 'صورة تعبيرية' + m3.group(3)
        def _fig(m4):
            fig = m4.group(0)
            if '/assets/fallback/' not in fig:
                return fig
            return CAP.sub(_cap, fig, count=1)
        new = FIG.sub(_fig, new)
        if new != html:
            open(path, 'w', encoding='utf-8').write(new)

    # تحقق بعد الكتابة: الصفحات اللي لسه فيها اسم متشال
    left = {}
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

    print('frame retire pass: pages=%d refs=%d bad_refs=%d bad_names=%d replaced=%d removed=%d seal=%d captions=%d'
          % (pages, refs, bad, bad_names, replaced, removed, unresolved, captions))
    print('frame card credits: publisher_credit_removed=%d caption_normalised=%d' % (cards_before, cards_after))
    print('frame onerror guard: %d handler(s) set the caption too' % onerr_guarded)
    for n, c in sorted(still.items(), key=lambda x: -x[1]):
        why = 'retired' if (_stems(n) & retired) else 'outside reference'
        print('frame outside reference: %s on %d page(s) (%s)' % (n, c, why))
    print('frame retire verify: remaining_refs=%d remaining_names=%d' % (left_refs, len(left)))
    for n, c in sorted(left.items(), key=lambda x: -x[1])[:20]:
        print('frame still on page: %s on %d page(s)' % (n, c))
    return 0


if __name__ == '__main__':
    sys.exit(main())
