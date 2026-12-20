#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حماية دائمة (main 19/12 18:13، 18:44، 19:08 — و20/12 03:08):
صور البدائل مؤسسية بس، ومفيش كارتين متجاورين بنفس الصورة، وسقف التكرار ٢ لما مجموعة
القسم تكفي، و٤ لما ما تكفيش. المجموعات في content/fallback-sets.json — مصدر واحد
للموقع وللحماية."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SETS_FILE = os.path.join(ROOT, 'content', 'fallback-sets.json')
DEFAULT = ['giza-street.jpg', 'parliament-of-egypt.jpg', 'city-traffic.jpg',
           'nile-cairo.jpg', 'belgrade-city.jpg']

# سقفان: ضيّق لما المجموعة تكفي الكروت، وواسع لما ما تكفيش (main 20/12 03:08)
CAP_TIGHT = 2
CAP_WIDE = 4


def load_sets():
    try:
        doc = json.load(open(SETS_FILE, encoding='utf-8'))
        secs = {k: [str(x) for x in v if x] for k, v in (doc.get('sections') or {}).items()}
        dflt = [str(x) for x in (doc.get('default') or DEFAULT) if x]
        return secs, dflt
    except Exception as exc:
        sys.stderr.write('fallback guard: sets file unreadable (%r)\n' % (exc,))
        return {}, DEFAULT


def _segments(html):
    """الصفحة الرئيسية بلوكات لكل قسم: نقسم عند pblock، وكل بلوك ياخد قسمه من أول لينك قسم جواه.
    من غير كده أول قايمة أقسام في القائمة (nav) كانت بتخلي كل الكروت تاخد قسم واحد."""
    parts = re.split(r'(?=<div class="pblock")', html)
    if len(parts) == 1:
        return [(html, None)]
    out = []
    for i, p in enumerate(parts):
        m = re.search(r'/section/([a-z-]+)/', p)
        sec = m.group(1) if m else None
        if i == 0:
            # أول جزء = الهيدر والواجهة والسايدبار: مالهوش قسم، يبقى «أخبار»
            sec = 'akhbar'
        out.append((p, sec))
    return out


IMG_RE = re.compile(r'<img\b[^>]*src="/assets/fallback/([^"]+)"[^>]*>', re.I)


class Picker(object):
    """موزّع صور القسم: مؤشر بيلف على مجموعة القسم بالترتيب، وما يكررش آخر صورة،
    وما يتجاوزش السقف. العدّاد على مستوى الصفحة، والمؤشر على مستوى القسم."""

    def __init__(self, pool, used):
        self.pool = list(pool)
        self.used = used
        self.pos = 0
        self.last = None

    def take(self):
        n = len(self.pool)
        if not n:
            return None
        for cap in (CAP_TIGHT, CAP_WIDE):
            for k in range(n):
                cand = self.pool[(self.pos + k) % n]
                if cand == self.last:
                    continue
                if self.used.get(cand, 0) < cap:
                    self.pos = (self.pos + k + 1) % n
                    self.last = cand
                    self.used[cand] = self.used.get(cand, 0) + 1
                    return cand
        # كل الصور استُنفدت: الكارت يتنشر بلا صورة (main 19/12 20:14)
        return None


def _clean_part(html, sec, sets, default, union, used, pickers):
    first = sets.get(sec) or default
    # ممنوع سحب صورة من مجموعة قسم تاني (main 19/12 20:40):
    # صورة مصرية على خبر صيني أسوأ من كارت بلا صورة. بعد ما مجموعة القسم تخلص،
    # بنكمل بالمجموعة المحايدة بس، وبعد كده الكارت يفضل بلا صورة.
    pool = list(first) + [f for f in default if f not in first]
    key = sec or '_'
    if key not in pickers:
        pickers[key] = Picker(pool, used)
    picker = pickers[key]
    picker.pool = pool

    def img(m):
        block = m.group(0)
        pick = picker.take()
        if pick is None:
            # مفيش صورة من غير تكرار: الكارت يتنشر بلا صورة (main 19/12 20:14)
            return '\x00'
        block = block.replace(m.group(1), pick)
        block = re.sub(r'(<img\b[^>]*?)alt="[^"]*"', r'\1alt="صورة تعبيرية"', block, count=1)
        return block

    # 1) مسارات الـonerror الأول (مالهاش عدّاد) — قبل الصور عشان ما تلمسش src اتعدّ
    def _one(m):
        name = m.group(1)
        return m.group(0) if name in first else m.group(0).replace(name, first[0])
    html = re.sub(r"/assets/fallback/([^\"'\s>)]+)", _one, html)
    # 2) صور الكروت: توزيع بالدور، ممنوع التكرار المتجاور، وبعد استنفاد المجموعة الكارت بلا صورة
    html = IMG_RE.sub(img, html)
    html = re.sub(r'\x00(?:\s*<span class="pimg-cap">.*?</span>)?(?:\s*<figcaption[^>]*>.*?</figcaption>)?', '', html, flags=re.S)
    return html


def clean(html, sec, sets, default, union):
    # العدّاد على مستوى الصفحة كلها، مش البلوك (main 19/12 20:14)
    used = {}
    pickers = {}
    out = []
    for part, psec in _segments(html):
        out.append(_clean_part(part, psec or sec, sets, default, union, used, pickers))
    return ''.join(out)


def main(root='docs'):
    sets, default = load_sets()
    union = []
    for _v in sets.values():
        for _f in _v:
            if _f not in union:
                union.append(_f)
    if not union:
        union = list(default)
    changed = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            rel = os.path.relpath(p, root).replace(os.sep, '/').split('/')
            sec = rel[1] if len(rel) > 2 and rel[0] == 'section' else ''
            try:
                t = open(p, encoding='utf-8').read()
            except Exception:
                continue
            if '/assets/fallback/' not in t:
                continue
            t2 = clean(t, sec, sets, default, union)
            if t2 != t:
                open(p, 'w', encoding='utf-8').write(t2)
                changed += 1
    sys.stderr.write('fallback guard: %d page(s) cleaned\n' % changed)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'docs'))
