#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نظام أرقام واحد في نص الصفحات (main 19/12 15:14 و16:31).

التحويل في 17-build.py كان بيتم قبل ما كلام الديسك يترّكب، فالعنوان الظاهر كان
بيرجّع الأرقام الغربية. الخطوة دي بتشتغل على HTML النهائي: بتحوّل الأرقام في
النصوص الظاهرة بس — مش جوه الوسوم، ومش جوه script/style.
"""
import os
import re
import sys

TR = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
SKIP = re.compile(r'<(script|style|pre|code)\b[^>]*>.*?</\1\s*>', re.S | re.I)
TAG = re.compile(r'<[^>]*>')
SPLIT = re.compile(r'(<(?:script|style|pre|code)\b[^>]*>.*?</(?:script|style|pre|code)\s*>|<[^>]*>)', re.S | re.I)


def convert(html):
    out = []
    n = 0
    for part in SPLIT.split(html):
        if not part:
            continue
        if part.startswith('<'):
            out.append(part)
            continue
        new = part.translate(TR)
        if new != part:
            n += 1
        out.append(new)
    return ''.join(out), n


def main(argv):
    root = argv[1] if len(argv) > 1 else 'docs'
    changed = 0
    touched = 0
    for base, _dirs, files in os.walk(root):
        for f in files:
            if not f.endswith('.html'):
                continue
            p = os.path.join(base, f)
            try:
                html = open(p, encoding='utf-8').read()
            except Exception as exc:
                print('skip %s (%s)' % (p, exc), file=sys.stderr)
                continue
            new, n = convert(html)
            if new != html:
                open(p, 'w', encoding='utf-8').write(new)
                touched += 1
                changed += n
    print('arabic digits: %d text nodes in %d files' % (changed, touched))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
