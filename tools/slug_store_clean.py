#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بينضّف مخزن السلَغ من مفاتيح «نوع صفحة» والتحويلات اللي اتولدت منها.

(main 1/1 15:00) المفتاح كان بيشيل الـquery كلها، فبقى فيه مفتاحين بيعرّفوا نوع
صفحة مش خبر: `u:youtube.com/watch` و`u:youm7.com/tags/index`. كل خبر جاي من
اللينكين دول اتقفل على سلَغ أول خبر وصل، وبقى تحويلة ليه: ٦ على صفحة تذاكر
الأتوبيسات و١٩ على kalfn-basy-c889.

التمريرة دي بتعمل حاجتين، وبس:
  ١) بتشيل من `stories` أي مفتاح شكله نوع صفحة (watch / tags/index / index /
     article / story / post / video) — من غير أي بارامتر. الخبر بلا مفتاح
     بياخد سلَغه لوحده في البناء الجاي.
  ٢) بتشيل صفوف التحويل اللي بتشاور على سلَغ كان مقفول على مفتاح زي ده، وبسمّي
     كل صف بيتشال: `<old> -> <target>`.

**متكررة:** التشغيل التاني بيلاقي صفر ويكتب صفر. وبتطبع اللي فحصته قبل النتيجة.
الإصلاح الجذري في `_slug_key` نفسه (17-build.py) — دي التمريرة اللي بتنضّف
اللي اتولد قبل الإصلاح.

    python3 tools/slug_store_clean.py
"""
import json
import os
import re
import sys

PATH = os.path.join('content', 'slugs.json')
GENERIC = re.compile(r'^u:[^/]+/(watch|tags/index|index|article|articles|story|stories|'
                     r'post|posts|video|v|home|amp)$', re.I)


def main():
    try:
        with open(PATH, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError) as exc:
        print('slug store clean: cannot read %s (%r) - nothing touched' % (PATH, exc), file=sys.stderr)
        return 0
    stories = d.get('stories') or {}
    reds = d.get('redirects') or {}
    print('slug store clean: stories=%d redirects=%d' % (len(stories), len(reds)), file=sys.stderr)

    bad_keys = sorted(k for k in stories if GENERIC.match(k))
    if not bad_keys:
        print('slug store clean: 0 page-type key(s), 0 redirect(s) removed', file=sys.stderr)
        return 0
    bad_slugs = {}
    for k in bad_keys:
        ent = stories.get(k)
        slug = str((ent or {}).get('slug') or '') if isinstance(ent, dict) else ''
        bad_slugs[slug] = k
        print('slug store clean: key %s -> %s (removed)' % (k, slug or '?'), file=sys.stderr)
        del stories[k]

    removed = 0
    for old in sorted(reds):
        tgt = str(reds.get(old) or '')
        if tgt in bad_slugs:
            print('slug store clean: redirect %s -> %s (removed)' % (old, tgt), file=sys.stderr)
            del reds[old]
            removed += 1
    if not removed and len(stories) == len(d.get('stories') or {}):
        print('slug store clean: nothing changed', file=sys.stderr)
        return 0
    d['stories'] = stories
    d['redirects'] = reds
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, PATH)
    print('slug store clean: %d page-type key(s), %d redirect(s) removed, stories now %d'
          % (len(bad_keys), removed, len(stories)), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
