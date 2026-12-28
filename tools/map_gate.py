# -*- coding: utf-8 -*-
"""بوابة خريطة الفريمات (main 28/12 13:07، معدّلة 14:03).

القاعدة اللي بتحكم: الأخبار أولًا، والصور بعدها. صورة تعبيرية مش سبب يمنع خبر
من النشر. فالبوابة مش حبل شنق:

- مرجع في content/fallback-map.json مالوش ملف على الديسك → البناء بيكمّل،
  والصفحة اللي كانت هتاخده تطلع بلا فريم (build 17-build.py بيتخطى أي فريم
  ملفه مش موجود أصلًا)، والبابوطة بتطبع سطر لكل واحد:
      map MISSING: neutral-x.jpg (رياضة)
- البناء بيفشل **بس** لو الناقص ٥ أو أكتر في نفس البناء — ده عطل بنيوي
  (رفع فشل أو الخريطة اتلغبطت) مش صورة واحدة.

السطر اللي بيطبع كل بناء:
      map refs: 228/228 on disk
      map refs: 224/228 on disk — 4 missing (under the 5 limit, build continues)
"""
import json
import os
import sys

MAP = os.path.join('content', 'fallback-map.json')
DIR = os.path.join('assets', 'fallback')
LIMIT = 5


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
            missing.append((name, sec))
    total = len(refs)
    ok = total - len(missing)
    for name, sec in missing:
        print('map MISSING: %s (%s)' % (name, sec))
    if not missing:
        print('map refs: %d/%d on disk' % (ok, total))
        return 0
    if len(missing) >= LIMIT:
        print('map refs: %d/%d on disk — %d missing, at or over the %d limit: failing the build'
              % (ok, total, len(missing), LIMIT))
        return 1
    print('map refs: %d/%d on disk — %d missing (under the %d limit, build continues)'
          % (ok, total, len(missing), LIMIT))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '.'))
