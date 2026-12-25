#!/usr/bin/env python3
"""سقف الختم كخطوة أخيرة بعد الحارس (main 25/12 02:13).

`build.py` بيطبّق السقف في الآخر، لكن `refresh.yml` بيشغّل بعده
`tools/ban_old_fallbacks.py` اللي بيبدّل فريمات من برّه جدول القسم — والتبديل ده
بيرجّع ختم على كارت بعد ما السقف عدّى. الخطوة دي بتطبّق نفس الدالة على صفحات
الأقسام بعد آخر حارس، فالنتيجة النهائية هي اللي بتتنشر.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import re


def _load_cap():
    try:
        from gen import front as _F  # noqa: F401
        return getattr(_F, '_cap_seals', None)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('seal cap: cannot import gen.front (%r)\n' % (exc,))
        return None


def main(root):
    cap = _load_cap()
    if not cap:
        sys.stderr.write('seal cap: _cap_seals missing, nothing applied\n')
        return 0
    pages = 0
    trimmed = 0
    for r, _d, files in os.walk(os.path.join(root, 'section')):
        if 'index.html' not in files:
            continue
        p = os.path.join(r, 'index.html')
        sec = os.path.basename(r.rstrip('/'))
        if sec.isdigit():
            sec = os.path.basename(os.path.dirname(r.rstrip('/')))
        try:
            t = open(p, encoding='utf-8').read()
        except OSError:
            continue
        pages += 1
        try:
            t2 = cap(t, sec)
        except Exception as exc:
            sys.stderr.write('seal cap: %s failed (%r)\n' % (p, exc))
            continue
        if t2 != t:
            try:
                open(p, 'w', encoding='utf-8').write(t2)
                trimmed += 1
            except OSError:
                pass
    arts = 0
    over = 0
    for r, _d, files in os.walk(os.path.join(root, 'section')):
        if 'index.html' not in files:
            continue
        p = os.path.join(r, 'index.html')
        try:
            t = open(p, encoding='utf-8').read()
        except OSError:
            continue
        blocks = re.findall(r'<article\b.*?</article>', t, re.S)
        if not blocks:
            continue
        arts += 1
        seals = sum(1 for b in blocks if '<img src="/assets/lib/neutral.jpg"' in b)
        allowed = max(1, len(blocks) // 8)
        if seals > allowed:
            over += 1
            sys.stderr.write('seal cap: %s still %d seals over a cap of %d\n' % (p, seals, allowed))
    sys.stderr.write('seal cap: %d page(s) scanned, %d trimmed, %d still over the cap\n'
                     % (pages, trimmed, over))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'docs'))
