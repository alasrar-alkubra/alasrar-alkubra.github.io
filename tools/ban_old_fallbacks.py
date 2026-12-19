#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حماية دائمة (main 19/12 18:13، 18:44، 19:08): صور البدائل مؤسسية بس،
ومفيش ملف بيتكرر أكتر من مرتين على الصفحة الواحدة.
المجموعات في content/fallback-sets.json — مصدر واحد للموقع وللحماية."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SETS_FILE = os.path.join(ROOT, 'content', 'fallback-sets.json')
DEFAULT = ['giza-street.jpg', 'parliament-of-egypt.jpg', 'city-traffic.jpg',
           'nile-cairo.jpg', 'belgrade-city.jpg']


def load_sets():
    try:
        doc = json.load(open(SETS_FILE, encoding='utf-8'))
        secs = {k: [str(x) for x in v if x] for k, v in (doc.get('sections') or {}).items()}
        dflt = [str(x) for x in (doc.get('default') or DEFAULT) if x]
        return secs, dflt
    except Exception as exc:
        sys.stderr.write('fallback guard: sets file unreadable (%r)\n' % (exc,))
        return {}, DEFAULT


def clean(html, sec, sets, default, union):
    used = {}
    # القسم بيتغيّر مع الصفحة: على الرئيسية البلوكات ورا بعضها وكل بلوك له لينك قسم،
    # فبنمشي على النص بالترتيب وكل كارت ياخد من مجموعة قسمه هو (main 19/12 19:55).
    marks = [(m.start(), m.group(1)) for m in re.finditer(r'/section/([a-z-]+)/', html)]

    def sec_at(pos):
        cur = sec
        for p, s in marks:
            if p <= pos:
                cur = s
            else:
                break
        return cur or 'akhbar'

    def rep(m):
        name = m.group(1)
        first = sets.get(sec_at(m.start())) or default
        pool = list(first) + [f for f in union if f not in first]
        if name in first and used.get(name, 0) < 2:
            used[name] = used.get(name, 0) + 1
            return m.group(0)
        pick = None
        for f in pool:
            if used.get(f, 0) < 2:
                pick = f
                break
        if pick is None:
            best, bestn = pool[0], 10 ** 6
            for f in pool:
                n = used.get(f, 0)
                if n < bestn:
                    best, bestn = f, n
            pick = best
        used[pick] = used.get(pick, 0) + 1
        return m.group(0).replace(name, pick)

    html = re.sub(r"/assets/fallback/([^\"'\s>)]+)", rep, html)
    html = re.sub(r'(<img\b[^>]*?src="/assets/fallback/[^"]*"[^>]*?)alt="[^"]*"',
                  r'\1alt="صورة تعبيرية"', html)
    return html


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
