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
from html.parser import HTMLParser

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
    src, sec, typo = _count_cards(d)
    print('front photos: %d source, %d section, %d typographic' % (src, sec, typo))
    return 0


class _Cards(HTMLParser):
    """كروت f2-card بمحلل HTML حقيقي (regex غير جشِع بيبلع كروت في بعضها وبيعدّ أقل)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.cards = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'article':
            self.cards.append({'cls': a.get('class') or '', 'img': []})
            self.stack.append(('article', len(self.cards) - 1))
            return
        if tag == 'img':
            owner = None
            for t, i in reversed(self.stack):
                if t == 'article':
                    owner = i
                    break
            if owner is not None:
                self.cards[owner]['img'].append(a.get('src', ''))
        if tag in ('br', 'img', 'meta', 'link', 'input', 'hr'):
            return
        self.stack.append((tag, None))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def _count_cards(html):
    p = _Cards()
    p.feed(html)
    src = sec = typo = 0
    for c in p.cards:
        if 'f2-card' not in c['cls'].split():
            continue
        if not c['img']:
            typo += 1
        elif any('/assets/news/' in s for s in c['img']):
            src += 1
        else:
            sec += 1
    return src, sec, typo


if __name__ == '__main__':
    sys.exit(main())
