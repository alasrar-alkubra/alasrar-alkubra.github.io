# -*- coding: utf-8 -*-
"""بوابة خريطة الفريمات (main 28/12 13:07): أي مرجع في content/fallback-map.json
مالوش ملف على الديسك = البناء يبان فاشل، مش يتخطى.

المرجع في الخريطة اسم من غير امتداد؛ الملف على الديسك assets/fallback/neutral-<name>.jpg
(أو الاسم زي ما هو لو بيبدأ بـ neutral-). البوابة بتطبع السطر بنفسها كل بناء:
  map refs: 228/228 on disk
ولو فيه ناقص:
  map refs: 226/228 on disk — MISSING: a, b  وترجع بكود خروج 1.
"""
import json
import os
import sys

MAP = os.path.join('content', 'fallback-map.json')
DIR = os.path.join('assets', 'fallback')


def filename(ref):
    n = str(ref or '').strip()
    if not n:
        return ''
    if not n.lower().endswith(('.jpg', '.jpeg', '.png')):
        n += '.jpg'
    if not n.startswith('neutral-'):
        n = 'neutral-' + n
    return n


def main(root='.'):
    path = os.path.join(root, MAP)
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except Exception as exc:
        print('map refs: map unreadable (%r)' % (exc,))
        return 1
    refs = []
    for sec, val in (data.get('sections') or {}).items():
        for ref in ((val or {}).get('frames') or []):
            refs.append((sec, ref))
    if not refs:
        print('map refs: 0 refs in the map')
        return 1
    missing = []
    for sec, ref in refs:
        name = filename(ref)
        if not os.path.isfile(os.path.join(root, DIR, name)):
            missing.append('%s (%s)' % (name, sec))
    total = len(refs)
    ok = total - len(missing)
    if missing:
        print('map refs: %d/%d on disk — MISSING: %s' % (ok, total, ', '.join(missing[:40])))
        return 1
    print('map refs: %d/%d on disk' % (ok, total))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '.'))
