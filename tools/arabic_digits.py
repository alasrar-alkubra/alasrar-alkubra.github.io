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


# معرّف الرخصة لازم يفضل لاتيني (main 21/12 12:45): «CC BY-SA 3.0» مش ٣.٠.
# الرخصة نفسها بتلزم كتابة الرقم لاتيني، فالتحويل العام بيكسرها.
LIC = re.compile(r'(CC[ -]BY[ -]SA?)\s*([0-9٠-٩][0-9٠-٩.]*)')
LAT = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
# أي عنصر معلّم بكده مايتحوّلش أصلاً (main 21/12 12:45)
NO_LOC = re.compile(r'<span[^>]*class="[^"]*no-num-localize[^"]*"[^>]*>.*?</span>', re.S | re.I)


# (main 30/12 11:47) التوكن اللاتيني (رقم رحلة، موديل، إصدار، كود) مايتحوّلش: FZ1073
# كان بيطلع FZ١٬٠٧٣ — رقم رحلة تاني خالص. الأرقام العربية للنص العربي بس، والتوكن
# اللاتيني بيتصلّح لاتيني والفاصل الألفي بيتشال منه.
_TOKEN = re.compile(r'[A-Za-z][A-Za-z0-9\u066c\u066b,.:_/+#-]*[A-Za-z0-9]|[A-Za-z]')


def loc_digits(text):
    if not text:
        return text
    out, pos = [], 0
    for m in _TOKEN.finditer(text):
        seg = text[pos:m.start()]
        if seg:
            out.append(seg.translate(TR))
        tok = re.sub(r'(?<=[0-9\u0660-\u0669])[\u066c,](?=[0-9\u0660-\u0669])', '', m.group(0))
        out.append(tok.translate(LAT))
        pos = m.end()
    tail = text[pos:]
    if tail:
        out.append(tail.translate(TR))
    return ''.join(out)


def _convert_text(part):
    """نحوّل النص مع استثناء معرّف الرخصة والتوكنات اللاتينية."""
    out = []
    n = 0
    pos = 0
    for m in LIC.finditer(part):
        seg = part[pos:m.start()]
        if seg:
            conv = loc_digits(seg)
            if conv != seg:
                n += 1
            out.append(conv)
        out.append(m.group(1) + ' ' + m.group(2).translate(LAT))
        pos = m.end()
    tail = part[pos:]
    if tail:
        conv = loc_digits(tail)
        if conv != tail:
            n += 1
        out.append(conv)
    return ''.join(out), n


def convert(html):
    # العناصر المستثناة تُخزَّن مؤقتًا وترجع كما هي
    keep = []

    def _stash(m):
        keep.append(m.group(0))
        return '\x00%d\x00' % (len(keep) - 1)

    html = NO_LOC.sub(_stash, html)
    out = []
    n = 0
    for part in SPLIT.split(html):
        if not part:
            continue
        if part.startswith('<'):
            out.append(part)
            continue
        new, k = _convert_text(part)
        n += k
        out.append(new)
    res = ''.join(out)
    for i, v in enumerate(keep):
        res = res.replace('\x00%d\x00' % i, v)
    return res, n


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
