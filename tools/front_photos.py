#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""سطر صور الواجهة (main 24/12 23:16).

بيشتغل بعد حارس البدائل، على HTML الرئيسية النهائي — يعني الرقم من نفس الحاجة اللي
القارئ بيشوفها، مش من عدّاد جوه البناء.
- المكرر من مكتبة /assets/fallback بياخد بديل تاني من نفس قسمه (مش بيتشال، الكارت مايفضاش).
- بعد كده يعدّ الكروت: صورة مصدر / صورة قسم / كارت تايبوجرافي.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'gen'))

PAGE = 'docs/index.html'


def main():
    try:
        import front as F
    except Exception as exc:                       # noqa: BLE001
        print('front dup dedupe skipped: %r' % (exc,))
        return 0
    try:
        s = open(PAGE, encoding='utf-8').read()
    except OSError as exc:                         # noqa: BLE001
        print('front dup dedupe skipped: %r' % (exc,))
        return 0
    before = re.findall(r'/assets/fallback/([^"\'\s>]+)', s)
    try:
        d = F._dedupe_fallbacks(s)
    except Exception as exc:                       # noqa: BLE001
        print('front dup dedupe skipped: %r' % (exc,))
        d = s
    if d != s:
        open(PAGE, 'w', encoding='utf-8').write(d)
    after = re.findall(r'/assets/fallback/([^"\'\s>]+)', d)
    print('front dup dedupe: %d library photo(s) swapped for another from the same section'
          % (len(before) - len(set(after))))
    cards = re.findall(r'<article class="[^"]*f2-card[^"]*">(.*?)</article>', d, re.S)
    src = sec = typo = 0
    for c in cards:
        m = re.search(r'<img[^>]*src="([^"]+)"', c)
        if not m:
            typo += 1
        elif '/assets/news/' in m.group(1):
            src += 1
        else:
            sec += 1
    print('front photos: %d source, %d section, %d typographic' % (src, sec, typo))
    return 0


if __name__ == '__main__':
    sys.exit(main())
