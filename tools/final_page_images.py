#!/usr/bin/env python3
"""آخر تمريرة صور قبل النشر: الكابشن من الصورة اللي على الصفحة، وog:image على ملف موجود.

السبب إنها آخر واحدة: في المسار أربع تمريرات بتغيّر صورة الصفحة بعد تمريرة الفريم
(`frames_retire_pass`، own-section frames، death frame pass، واللي بيشيل الصور اللي
مش بتاعة الخبر). أي تمريرة بتشتغل قبلهم بتتكلم عن صورة مش موجودة بعدهم — وده اللي
طلع على اللايف: og:image بيشاور على فريم، والفيجور على فريم تاني (main 2/1 14:51).

القواعد:
  ١) كابشن الفريم = نص `content/frame-captions.json`، مع وسم القسم وكريدت «— الصورة: …».
     فريم مالوش كابشن في الفهرس = النص مايتلمسش.
  ٢) og:image و twitter:image = صورة الصفحة الحقيقية لو ملفها موجود على القرص،
     وإلا `/assets/og/default.png`. ممنوع `yt-*` وممنوع مسار لملف مش موجود.
"""
import glob
import json
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'docs'
ORIGIN = 'https://alasrar-alkubra.github.io'
DEFAULT = '/assets/og/default.png'
FIG = re.compile(r'<figure class="pfig"[\s\S]*?</figure>')
IMG = re.compile(r'<img\b[^>]*src="([^"]+)"')
CAP = re.compile(r'(<figcaption[^>]*>)([\s\S]*?)(</figcaption>)')
CAT = re.compile(r'^\s*(<span class="pfig-cat">[\s\S]*?</span>)')
CREDIT = re.compile(r'(—\s*الصورة:\s*[^<]*)\s*$')
OG = re.compile(r'<meta\s+property="og:image"\s+content="([^"]*)"[^>]*>')
TW = re.compile(r'<meta\s+name="twitter:image"\s+content="([^"]*)"[^>]*>')

_CAPS = None


def _norm(n):
    n = os.path.basename(str(n or '')).strip().lower()
    if n.startswith('neutral-'):
        n = n[len('neutral-'):]
    for ext in ('.jpg', '.jpeg', '.png', '.webp'):
        if n.endswith(ext):
            n = n[:-len(ext)]
            break
    if n.endswith('-thumb'):
        n = n[:-len('-thumb')]
    return n


def _caps():
    global _CAPS
    if _CAPS is None:
        _CAPS = {}
        try:
            with open(os.path.join('content', 'frame-captions.json'), encoding='utf-8') as fh:
                for k, v in (json.load(fh) or {}).items():
                    n = _norm(k)
                    c = re.sub(r'\s+', ' ', str(v or '')).strip()
                    if n and c:
                        _CAPS[n] = c
        except (OSError, ValueError) as exc:
            sys.stderr.write('frame captions unreadable: %r\n' % (exc,))
    return _CAPS


def _path(url):
    p = str(url or '').strip()
    if p.startswith(ORIGIN):
        p = p[len(ORIGIN):]
    return p.split('?', 1)[0].split('#', 1)[0]


def _exists(p):
    return p.startswith('/') and os.path.exists(os.path.join(ROOT, p.lstrip('/')))


def _inner(inner, cap):
    cat = ''
    rest = inner
    m = CAT.match(rest)
    if m:
        cat = m.group(1)
        rest = rest[m.end():]
    credit = ''
    mc = CREDIT.search(rest)
    if mc:
        credit = ' ' + mc.group(1).strip()
    text = cap + credit
    return ('%s %s' % (cat, text)) if cat else text


def main():
    n_pages = n_cap = n_og = n_nocap = n_default = 0
    for pg in sorted(glob.glob(os.path.join(ROOT, 'news', '*', 'index.html'))):
        try:
            html = open(pg, encoding='utf-8').read()
        except OSError:
            continue
        n_pages += 1
        out = html
        # ١) كابشن الفريم
        for m in list(FIG.finditer(out)):
            fig = m.group(0)
            mi = IMG.search(fig)
            if not mi or '/assets/fallback/' not in mi.group(1):
                continue
            cap = _caps().get(_norm(mi.group(1)))
            mc = CAP.search(fig)
            if not cap or not mc:
                if not cap:
                    n_nocap += 1
                continue
            want = _inner(mc.group(2), cap)
            if re.sub(r'\s+', ' ', mc.group(2)).strip() == re.sub(r'\s+', ' ', want).strip():
                continue
            new_fig = fig[:mc.start()] + mc.group(1) + want + mc.group(3) + fig[mc.end():]
            out = out.replace(fig, new_fig, 1)
            n_cap += 1
        # ٢) og:image من الصورة اللي على الصفحة دلوقتي
        mo = OG.search(out)
        if mo:
            cur = _path(mo.group(1))
            bad = ('/assets/news/yt-' in cur) or (cur and not _exists(cur)) or (cur == DEFAULT)
            if bad:
                want = ''
                mf = FIG.search(out)
                if mf:
                    mi = IMG.search(mf.group(0))
                    if mi and '/assets/news/yt-' not in mi.group(1) and _exists(mi.group(1)):
                        want = mi.group(1)
                if want:
                    new_tag = mo.group(0).replace(mo.group(1), ORIGIN + want, 1)
                    out = out[:mo.start()] + new_tag + out[mo.end():]
                    mt = TW.search(out)
                    if mt and _path(mt.group(1)) != want:
                        out = out[:mt.start()] + mt.group(0).replace(mt.group(1), ORIGIN + want, 1) + out[mt.end():]
                    n_og += 1
                elif cur == DEFAULT:
                    n_default += 1
                else:
                    new_tag = mo.group(0).replace(mo.group(1), ORIGIN + DEFAULT, 1)
                    out = out[:mo.start()] + new_tag + out[mo.end():]
                    mt = TW.search(out)
                    if mt and _path(mt.group(1)) != DEFAULT:
                        out = out[:mt.start()] + mt.group(0).replace(mt.group(1), ORIGIN + DEFAULT, 1) + out[mt.end():]
                    n_og += 1
        if out != html:
            try:
                open(pg, 'w', encoding='utf-8').write(out)
            except OSError:
                continue
    sys.stderr.write(
        'final images: %d page(s) · %d frame caption(s) set from the index · '
        '%d og:image/twitter:image rewritten to a real file · %d frame figure(s) with no caption '
        'in the index · %d left on the default with no usable image\n'
        % (n_pages, n_cap, n_og, n_nocap, n_default))


if __name__ == '__main__':
    main()
