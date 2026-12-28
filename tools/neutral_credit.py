# -*- coding: utf-8 -*-
"""صفر كريدت ناشر على صورة احتياطية (main 28/12 13:48).

الحالة اللي كشفتها: صورة محايدة من assets/fallback اتحفظت في assets/news باسم السلَغ،
فالكابشن بتاعها بقى «الصورة: البلد» — كريدت مزيّف على جهة مش مصدر الصورة.

القاعدة: أي صورة في صفحة منشورة ملفها مطابق بالبايت لفريم في assets/fallback،
كابشنها «صورة تعبيرية» بس — بيتشال أي كريدت ناشر.
"""
import hashlib
import os
import re
import sys

FIG = re.compile(r'<figure class="pfig">[\s\S]*?</figure>')
IMG = re.compile(r'<img\b[^>]*?src="([^"]+)"')
CAP = re.compile(r'(<figcaption class="pfig-cap">)([\s\S]*?)(</figcaption>)')
CAT = re.compile(r'^\s*<span class="pfig-cat">[^<]*</span>')
CLEAN = 'صورة تعبيرية'


def _md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def frame_hashes(root):
    """بصمات كل فريمات المكتبة على الديسك."""
    out = set()
    d = os.path.join(root, 'assets', 'fallback')
    if not os.path.isdir(d):
        return out
    for name in os.listdir(d):
        if not name.lower().endswith(('.jpg', '.jpeg', '.png')):
            continue
        try:
            out.add(_md5(os.path.join(d, name)))
        except Exception:
            pass
    return out


def fix_caption(fig, want=('صورة تعبيرية',)):
    """كابشن الفيجرة: «صورة تعبيرية» بس، ومن غير كريدت. بيرجع الفيجرة أو None."""
    m = CAP.search(fig)
    if not m:
        return None
    body = m.group(2)
    cat = CAT.match(body)
    keep = cat.group(0) if cat else ''
    new = keep + CLEAN
    if new == body.strip():
        return None
    return fig[:m.start(2)] + new + fig[m.end(2):]


def run(root, verbose=True):
    """يرجع (عدد الصفحات اللي اتغيرت، عدد الفيجات اللي اتغيرت)."""
    hashes = frame_hashes(root)
    if not hashes:
        return 0, 0
    pages = fixed = 0
    for base, dirs, files in os.walk(os.path.join(root, 'docs')):
        if 'index.html' not in files:
            continue
        path = os.path.join(base, 'index.html')
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                html = fh.read()
        except Exception:
            continue
        if 'class="pfig"' not in html:
            continue
        changed = 0
        out = html
        for fig in FIG.findall(html):
            mi = IMG.search(fig)
            if not mi:
                continue
            src = mi.group(1).split('?', 1)[0]
            if src.startswith('http'):
                continue
            local = os.path.join(root, 'docs', src.lstrip('/'))
            if not os.path.isfile(local):
                continue
            try:
                if _md5(local) not in hashes:
                    continue
            except Exception:
                continue
            new_fig = fix_caption(fig)
            if new_fig:
                out = out.replace(fig, new_fig, 1)
                changed += 1
        if changed:
            try:
                with open(path, 'w', encoding='utf-8') as fh:
                    fh.write(out)
                pages += 1
                fixed += changed
                if verbose:
                    print('neutral credit removed: %s (%d figure(s))' % (path, changed))
            except Exception as exc:
                print('neutral credit write failed: %s %r' % (path, exc), file=sys.stderr)
    return pages, fixed


if __name__ == '__main__':
    _root = sys.argv[1] if len(sys.argv) > 1 else '.'
    p, f = run(_root)
    print('neutral credit: %d page(s), %d caption(s)' % (p, f))
