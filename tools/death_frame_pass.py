#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيشيل فريم المكتبة من صفحات الموت.

(main 1/1 14:18) الفريم اللي جاي من `/assets/fallback/` فريم قسم: صورة هادية
بتغطي خبر موت. القاعدة بتقول مفيش فريم على خبر موت، لكن الفريمات دي اتكتبت
قبل ما القاعدة تتصلّح، فهي على الصفحة دلوقتي. التمريرة دي بتشيلها.

**متكررة بلا أثر (idempotent):** بتشيل بس الفيجور اللي `src` بتاعه من
`/assets/fallback/` على صفحة `death_word_html()` بيرجّع فيها كلمة. التشغيل
التاني بيلاقي صفر ويشيل صفر — وده اللي بيخليها آمنة في كل بناء.

    python3 tools/death_frame_pass.py docs

بتطبع سطر لكل صفحة اتشالت:

    death frame removed: <slug> (<word>)

وبعدين عدّاد بيقول فحص كام صفحة الأول، وبعدين النتيجة.
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import death_rule as DR  # noqa: E402

FIG = re.compile(r'<figure class="pfig"[\s\S]*?</figure>')
IMG = re.compile(r'<img\b[^>]*src="([^"]+)"')
LIB = '/assets/fallback/'


def main():
    docs = 'docs'
    for a in sys.argv[1:]:
        if not a.startswith('--'):
            docs = a
    root = os.path.join(docs, 'news')
    if not os.path.isdir(root):
        print('death frame pass: no %s - nothing scanned' % root, file=sys.stderr)
        return 1
    t0 = time.time()
    n_pages = n_death = n_hit = n_removed = 0
    removed = []
    for dirpath, _dirs, files in os.walk(root):
        if 'index.html' not in files:
            continue
        pg = os.path.join(dirpath, 'index.html')
        slug = os.path.basename(dirpath)
        try:
            html = open(pg, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        n_pages += 1
        w = DR.death_word_html(html)
        if not w:
            continue
        n_death += 1
        figs = FIG.findall(html)
        if not figs:
            continue
        keep, drop = [], 0
        for f in figs:
            srcs = IMG.findall(f)
            if any(s.startswith(LIB) for s in srcs):
                drop += 1
            else:
                keep.append(f)
        if not drop:
            continue
        n_hit += 1
        out = html
        for f in figs:
            if any(s.startswith(LIB) for s in IMG.findall(f)):
                out = out.replace(f, '', 1)
        try:
            open(pg, 'w', encoding='utf-8').write(out)
            back = open(pg, encoding='utf-8', errors='replace').read()
        except OSError:
            print('death frame pass: %s write failed' % slug, file=sys.stderr)
            continue
        if any(s.startswith(LIB) for f in FIG.findall(back) for s in IMG.findall(f)):
            print('death frame pass: %s still carries a library frame' % slug, file=sys.stderr)
            continue
        n_removed += drop
        removed.append((slug, w))
        print('death frame removed: %s (%s)' % (slug, w), file=sys.stderr)
    print('death frame pass: pages=%d death=%d with_library_frame=%d removed=%d in %.1fs'
          % (n_pages, n_death, n_hit, n_removed, time.time() - t0), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
