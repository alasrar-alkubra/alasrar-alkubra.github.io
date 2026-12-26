#!/usr/bin/env python3
"""كل صورة تُقدَّم من الموقع (main 27/12 00:32).

الوعد في /privacy/: «الفيديو لا يُحمَّل إلا بعد ضغطتك على زر التشغيل». وكانت صور
يوتيوب المصغّرة بتتحمّل من i.ytimg.com قبل أي دوسة — يعني IP القارئ يوصل لجوجل
وهو لسه ماداسش. التمريرة دي بتنزّل المصغّرات عندنا، بتستبدل src وog:image بمسار
محلي، وبعدها بتفشل لو فيه أي <img src> على نطاق خارجي.
"""
import hashlib
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.environ.get('DIST_DIR') or os.path.join(ROOT, 'docs')
YT = re.compile(r'https://i\.ytimg\.com/vi/([A-Za-z0-9_-]{6,})/[A-Za-z0-9_]+\.jpg(?:\?[^"\'\s>]*)?')
EXT_IMG = re.compile(r'<img\b[^>]*?\bsrc="(https?://[^"]+)"')
UA = {'User-Agent': 'Mozilla/5.0 (compatible; alasrar-build/1.0)'}


def fetch(yt_id, dest):
    url = 'https://i.ytimg.com/vi/%s/hqdefault.jpg' % yt_id
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read()
    if len(data) < 2000:
        raise ValueError('thumb too small (%d bytes)' % len(data))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, 'wb') as f:
        f.write(data)
    return len(data)


def main():
    pages = []
    for base, _dirs, files in os.walk(DIST):
        for fn in files:
            if fn.endswith('.html'):
                pages.append(os.path.join(base, fn))
    pages.sort()
    ids = {}
    touched = 0
    for p in pages:
        with open(p, encoding='utf-8') as f:
            h = f.read()
        if 'i.ytimg.com' not in h:
            continue
        new = YT.sub(lambda m: '/assets/video/%s.jpg' % m.group(1), h)
        if new != h:
            with open(p, 'w', encoding='utf-8') as f:
                f.write(new)
            touched += 1
        for m in YT.finditer(h):
            ids.setdefault(m.group(1), 0)
            ids[m.group(1)] += 1
    have = miss = 0
    for yt_id in sorted(ids):
        dest = os.path.join(DIST, 'assets', 'video', '%s.jpg' % yt_id)
        src_copy = os.path.join(ROOT, 'assets', 'video', '%s.jpg' % yt_id)
        if os.path.exists(dest) and os.path.getsize(dest) > 2000:
            have += 1
        elif os.path.exists(src_copy) and os.path.getsize(src_copy) > 2000:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(src_copy, 'rb') as f, open(dest, 'wb') as g:
                g.write(f.read())
            have += 1
        else:
            try:
                fetch(yt_id, dest)
                os.makedirs(os.path.dirname(src_copy), exist_ok=True)
                with open(dest, 'rb') as f, open(src_copy, 'wb') as g:
                    g.write(f.read())
                have += 1
            except Exception as exc:
                miss += 1
                print('localize: FAILED %s (%r)' % (yt_id, exc), file=sys.stderr)
    bad = []
    for p in pages:
        with open(p, encoding='utf-8') as f:
            h = f.read()
        for m in EXT_IMG.finditer(h):
            host = re.sub(r'^https?://([^/]+).*$', r'\1', m.group(1))
            bad.append((os.path.relpath(p, DIST), host))
    print('external img: %d thumb(s) local · %d rewritten page(s) · %d page(s) still loading from outside'
          % (have, touched, len(bad)))
    for rel, host in bad[:20]:
        print('  external <img> %s ← %s' % (rel, host))
    if miss or bad:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
