#!/usr/bin/env python3
"""og:image لازم يشاور على صورة موجودة فعلًا، ويفضّل صورة الصفحة نفسها (main 2/1 14:29).

العيب اللي اتشاف على صفحة حرب: `og:image = /assets/news/yt-Mpp0gLjZ6tU.jpg` وده **مش موجود**،
فالمشاركة على واتساب/فيسبوك بتطلع بلا صورة. وصفحات تانية بتقع على `/assets/og/default.png`
وهي عندها صورة. القاعدة:
  ١) صورة الصفحة نفسها (فيجور `pfig`) لو ملفها موجود على القرص.
  ٢) وإلا الافتراضية.
وممنوع `yt-*`: كادر يوتيوب مش صورة الخبر ومش ملف على القرص.
العدّاد بيطبع اللي عمله: مسح كام صفحة، صلّح كام، وليه.
"""
import glob
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'docs'
ORIGIN = 'https://alasrar-alkubra.github.io'
DEFAULT = '/assets/og/default.png'
OG = re.compile(r'<meta\s+property="og:image"\s+content="([^"]*)"[^>]*>')
TW = re.compile(r'<meta\s+name="twitter:image"\s+content="([^"]*)"[^>]*>')
FIG = re.compile(r'<figure class="pfig"[\s\S]*?</figure>')
IMG = re.compile(r'<img\b[^>]*src="([^"]+)"')


def _path(url):
    """المسار المحلي من قيمة og:image: بلا الأصل، بلا ?v=."""
    p = str(url or '').strip()
    if p.startswith(ORIGIN):
        p = p[len(ORIGIN):]
    p = p.split('?', 1)[0].split('#', 1)[0]
    return p


def _exists(p):
    if not p.startswith('/'):
        return False
    return os.path.exists(os.path.join(ROOT, p.lstrip('/')))


def _page_image(html):
    """صورة الصفحة الحقيقية: أول فيجور pfig، ومش yt-، والملف موجود."""
    m = FIG.search(html)
    if not m:
        return ''
    mi = IMG.search(m.group(0))
    if not mi:
        return ''
    src = mi.group(1)
    if '/assets/news/yt-' in src:
        return ''
    return src if _exists(src) else ''


def main():
    n_pages = n_fixed = n_missing = n_yt = n_noimg = n_default = 0
    examples = []
    for pg in sorted(glob.glob(os.path.join(ROOT, 'news', '*', 'index.html'))):
        try:
            html = open(pg, encoding='utf-8').read()
        except OSError:
            continue
        n_pages += 1
        mo = OG.search(html)
        if not mo:
            n_noimg += 1
            continue
        cur = _path(mo.group(1))
        bad = ''
        if '/assets/news/yt-' in cur:
            bad = 'yt'
        elif cur and not _exists(cur):
            bad = 'missing'
        elif cur == DEFAULT:
            bad = 'default'
        if not bad:
            continue
        want = _page_image(html)
        if not want:
            if bad == 'default':
                n_default += 1
                continue
            want = DEFAULT
        if _path(cur) == want:
            continue
        new_tag = mo.group(0).replace(mo.group(1), ORIGIN + want, 1)
        html = html[:mo.start()] + new_tag + html[mo.end():]
        mt = TW.search(html)
        if mt and _path(mt.group(1)) != want:
            new_tw = mt.group(0).replace(mt.group(1), ORIGIN + want, 1)
            html = html[:mt.start()] + new_tw + html[mt.end():]
        try:
            open(pg, 'w', encoding='utf-8').write(html)
        except OSError:
            continue
        back = open(pg, encoding='utf-8').read()
        mb = OG.search(back)
        if not mb or _path(mb.group(1)) != want:
            continue
        n_fixed += 1
        if bad == 'yt':
            n_yt += 1
        elif bad == 'missing':
            n_missing += 1
        if len(examples) < 3:
            examples.append('%s: %s -> %s' % (os.path.basename(os.path.dirname(pg)), cur, want))
    sys.stderr.write(
        'og:image pass: %d page(s) scanned, %d rewritten (%d were yt-*, %d pointed at a missing file, '
        '%d were the default and the page had a real image), %d left on the default with no usable image%s\n'
        % (n_pages, n_fixed, n_yt, n_missing, n_fixed - n_yt - n_missing, n_default,
           (' e.g. ' + ' | '.join(examples)) if examples else ''))


if __name__ == '__main__':
    main()
