#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حقيقة الـnoindex: صفحة واحدة، رد واحد (main 29/12 21:35).

القاعدة اللي بيطبقها:
  - ستَب تحويل (meta-refresh)  → noindex دايماً، مهما قال page-status.
  - صفحة متكررة (سعر يومي)     → noindex دايماً. قايمتها في content/repeat-pages.json.
  - صفحة بدون <h1>             → مش خبر: مابنلمسهاش، وبنبلّغ عنها.
  - خبر (h1 + canonical على نفسه) و`published` → **noindex يتشال**، يتفهرس.

ليه التمريرة دي بتشتغل **قبل** البناء: خريطة الموقع بتستثني صفحات الـnoindex،
فلو شلنا الـnoindex بعد ما الخريطة اتكتبت، الصفحة تفضل بره الخريطة بناء كامل.

وبتصلّح `content/page-status.json` كمان: الستَب مايقولش عن نفسه «منشور»،
والصفحة المتكررة تتعلم `repeated` مش `published`.
"""
import os
import sys
import json
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
PSP = os.path.join(ROOT, 'content', 'page-status.json')
REPP = os.path.join(ROOT, 'content', 'repeat-pages.json')
NEWS = os.path.join(ROOT, DOCS, 'news')
STUB_RE = re.compile(r'http-equiv=["\']refresh', re.I)
NOIDX_RE = re.compile(r'(<meta\s+name=["\']robots["\']\s+content=["\'])[^"\']*noindex[^"\']*(["\'])', re.I)
CANON_RE = re.compile(r'<link[^>]+rel=["\']canonical["\'][^>]*>', re.I)
H1_RE = re.compile(r'<h1[^>]*>')
GOOD = 'index,follow,max-image-preview:large'


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def main():
    ps = load_json(PSP, {})
    pages = (ps or {}).get('pages') or {}
    rep = load_json(REPP, {})
    repeated = set((rep or {}).get('slugs') or [])

    stripped = kept_rep = kept_noh1 = stubs = 0
    ps_changed = 0
    stuck = []
    if not os.path.isdir(NEWS):
        print('noindex pass: FAIL: no news dir at %s' % NEWS)
        return 1
    for slug in sorted(os.listdir(NEWS)):
        fp = os.path.join(NEWS, slug, 'index.html')
        if not os.path.isfile(fp):
            continue
        try:
            with open(fp, encoding='utf-8', errors='replace') as fh:
                b = fh.read()
        except OSError:
            continue
        is_stub = bool(STUB_RE.search(b))
        has_noidx = 'noindex' in b.lower()
        has_h1 = bool(H1_RE.search(b))
        st = pages.get(slug)
        st = st.get('status') if isinstance(st, dict) else st
        if is_stub:
            stubs += 1
            if not has_noidx:
                stuck.append('%s (stub without noindex)' % slug)
            if st != 'redirect':
                pages[slug] = 'redirect'
                ps_changed += 1
            continue
        if slug in repeated:
            kept_rep += 1
            if not has_noidx:
                stuck.append('%s (repeated without noindex)' % slug)
            if st != 'repeated':
                pages[slug] = 'repeated'
                ps_changed += 1
            continue
        if not has_h1:
            kept_noh1 += 1
            continue
        if not has_noidx:
            continue
        if not CANON_RE.search(b):
            kept_noh1 += 1
            continue
        nb = NOIDX_RE.sub(lambda m: m.group(1) + GOOD + m.group(2), b, count=1)
        if nb == b:
            kept_noh1 += 1
            continue
        try:
            with open(fp, 'w', encoding='utf-8') as fh:
                fh.write(nb)
        except OSError:
            stuck.append('%s (unwritable)' % slug)
            continue
        stripped += 1
        if st != 'published':
            pages[slug] = 'published'
            ps_changed += 1

    if ps_changed:
        try:
            ps['pages'] = pages
            with open(PSP, 'w', encoding='utf-8') as fh:
                json.dump(ps, fh, ensure_ascii=False)
        except OSError as exc:
            print('noindex pass: FAIL: page-status unwritable (%s)' % (type(exc).__name__,))
            return 1

    line = ('noindex pass: %d stripped · %d kept (repeated) · %d kept (no h1 or no canonical)'
            ' · %d stub(s) · %d page-status change(s)'
            % (stripped, kept_rep, kept_noh1, stubs, ps_changed))
    print(line)
    # التمريرة بتشتغل قبل البناء، وbuild-notes بيتكتب من الأول بعد البناء — فالسطر
    # بيتحفظ في ملف جانبى وخطوة بعد البناء بتنقله. لو كتبناه في build-notes هنا بيتمسح.
    try:
        with open(os.path.join(ROOT, 'content', 'noindex-pass.txt'), 'w', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError:
        pass
    if stuck:
        print('noindex pass: FAIL: %s' % ' · '.join(stuck[:10]))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
