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


SEAL = '/assets/lib/neutral.jpg'
_CAP_RE = re.compile(r'<span class="(pimg-cap|f2-cap)">([^<]*)</span>')
_CARD_RE = re.compile(r'<span class="(?:f2-card-m|pimg[^"]*)">(?:(?!</span>)[\s\S])*?</span>'
                      r'(<span class="(?:pimg-cap|f2-cap)">[^<]*</span>)?')


def seal_naming(root, max_home=2):
    """الختم مش «صورة تعبيرية» (main 25/12 09:09): اللوجو ليه اسمه في الـalt والكابشن،
    وعلى الرئيسية كارتين بالكتير. بتتنفّذ بعد آخر حارس عشان النتيجة هي اللي تتنشر."""
    alt = cap = dropped = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except OSError:
                continue
            if SEAL not in t:
                continue
            orig = t

            def _alt(m):
                tag = m.group(0)
                if SEAL in tag and 'alt="صورة تعبيرية"' in tag:
                    return tag.replace('alt="صورة تعبيرية"', 'alt="شعار الأسرار"')
                return tag
            t = re.sub(r'<img\b[^>]*>', _alt, t)
            alt += len(re.findall(r'<img[^>]*src="/assets/lib/neutral\.jpg"[^>]*alt="شعار الأسرار"', t)) - \
                len(re.findall(r'<img[^>]*src="/assets/lib/neutral\.jpg"[^>]*alt="شعار الأسرار"', orig))
            pos = 0
            while True:
                i = t.find(SEAL, pos)
                if i < 0:
                    break
                m = _CAP_RE.search(t, i, i + 900)
                if m and 'صورة تعبيرية' in m.group(2):
                    t = t[:m.start()] + '<span class="%s">الأسرار</span>' % m.group(1) + t[m.end():]
                    cap += 1
                    pos = m.end()
                else:
                    pos = i + len(SEAL)
            if os.path.dirname(p).rstrip(os.sep) == root.rstrip(os.sep) and fn == 'index.html':
                seen = [0]

                def _card(m):
                    if SEAL not in m.group(0):
                        return m.group(0)
                    seen[0] += 1
                    if seen[0] <= max_home:
                        return m.group(0)
                    return ''
                before = t
                t = _CARD_RE.sub(_card, t)
                dropped += max(0, seen[0] - max_home) if t != before else 0
            if t != orig:
                try:
                    open(p, 'w', encoding='utf-8').write(t)
                except OSError:
                    pass
    sys.stderr.write('seal naming: %d alt(s) named, %d caption(s) renamed, %d home card(s) made text-only\n'
                     % (alt, cap, dropped))
    return alt, cap, dropped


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
    try:
        seal_naming(root)
    except Exception as exc:  # pragma: no cover
        sys.stderr.write('seal naming failed: %r\n' % (exc,))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'docs'))
