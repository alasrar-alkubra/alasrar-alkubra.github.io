#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فهرس البحث = الصفحات المنشورة اللي على الديسك، مش ناتج الجولة (main 29/12 21:34).

المشكلة اللي الملف ده بيقفلها: `assets/search-index.json` كان بيتكتب من الصفحات
اللي الباني كتبها في البناء ده. النتيجة:
  - ٦٣ ستَب تحويل (meta-refresh) كانت في البحث، والبحث بيوصل القارئ لصفحة تحويل.
  - صفحات منشورة وعندها ملف على الديسك كانت بتسقط من البحث لمجرد إن الباني مايعيدهاش.
  - القسم كان بيتاخد من صف الطبعة، فمدخل زي `mhmd-mnyr` طلع بـ`n` فاضي.

القواعد (main 29/12 21:35):
  - أي ملف فيه meta-refresh = ستَب، مالوش مكان في البحث، مهما قال page-status.
  - أي صفحة بتقول لجوجل noindex = مالهاش مكان في البحث. رد واحد للاتنين.
  - أي سلَغ `published` وعنده صفحة على الديسك = في البحث.
  - العنوان والقسم من الصفحة نفسها، مش من صف.

بعد التمريرة، سطر واحد في build-notes. والحارس بيفشل لو فضل ستَب أو noindex في
الفهرس، أو لو صفحة `published` على الديسك مش في الفهرس.
"""
import os
import sys
import json
import re
import html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
IDXP = os.path.join(ROOT, DOCS, 'assets', 'search-index.json')
PSP = os.path.join(ROOT, 'content', 'page-status.json')
STUB_RE = re.compile(r'http-equiv=["\']refresh', re.I)
NOIDX = 'content="noindex'
H1_RE = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>')
SEC_RE = re.compile(r'<a[^>]+href="/section/([a-z0-9\-]+)/"[^>]*>([\s\S]{0,40}?)</a>')
DATE_RE = re.compile(r'"datePublished"\s*:\s*"([^"]+)"')
AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def ar_digits(s):
    return str(s).translate(AR_DIGITS)


def clock_ar(iso):
    """وقت عربي زي اللي الموقع بيطبعه: ١٢ ساعة + ص/م."""
    m = re.search(r'T(\d{2}):(\d{2})', str(iso or ''))
    if not m:
        return ''
    h, mi = int(m.group(1)), int(m.group(2))
    half = 'ص' if h < 12 else 'م'
    h12 = h % 12 or 12
    return '%s:%s %s' % (ar_digits(h12), ar_digits('%02d' % mi), half)


_CACHE = {}


def facts(slug):
    """حقائق الصفحة من ملفها نفسه: (موجودة، ستَب، noindex، عنوان، قسم، وقت)."""
    if slug in _CACHE:
        return _CACHE[slug]
    fp = os.path.join(ROOT, DOCS, 'news', slug, 'index.html')
    if not os.path.isfile(fp):
        _CACHE[slug] = (False, False, False, '', '', '')
        return _CACHE[slug]
    try:
        with open(fp, encoding='utf-8', errors='replace') as fh:
            b = fh.read()
    except OSError:
        _CACHE[slug] = (False, False, False, '', '', '')
        return _CACHE[slug]
    stub = bool(STUB_RE.search(b))
    noidx = NOIDX in b
    m = H1_RE.search(b)
    title = ''
    if m:
        title = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1))).strip()
        title = html.unescape(title)
    sec = ''
    sm = SEC_RE.search(b)
    if sm:
        sec = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', sm.group(2))).strip()
        sec = html.unescape(sec)
    dm = DATE_RE.search(b)
    when = clock_ar(dm.group(1)) if dm else ''
    _CACHE[slug] = (True, stub, noidx, title, sec, when)
    return _CACHE[slug]


def slug_of(entry):
    u = str((entry or {}).get('u') or '')
    return u[6:].strip('/') if u.startswith('/news/') else ''


def main():
    try:
        with open(IDXP, encoding='utf-8') as fh:
            idx = json.load(fh)
        if not isinstance(idx, list):
            idx = []
    except (OSError, ValueError) as exc:
        print('search index: FAIL: unreadable (%s)' % (type(exc).__name__,))
        return 1
    try:
        with open(PSP, encoding='utf-8') as fh:
            pages = (json.load(fh) or {}).get('pages') or {}
    except (OSError, ValueError):
        pages = {}

    keep = []
    seen = set()
    no_page = stub = noindex = 0
    filled_sec = filled_title = 0
    for r in idx:
        s = slug_of(r)
        if not s:
            continue
        ex, is_stub, is_noidx, title, sec, when = facts(s)
        if not ex:
            no_page += 1
            continue
        if is_stub:
            stub += 1
            continue
        if is_noidx:
            noindex += 1
            continue
        if not r.get('t') and title:
            r['t'] = title
            filled_title += 1
        if not r.get('n') and sec:
            r['n'] = sec
            filled_sec += 1
        if not r.get('d') and when:
            r['d'] = when
        keep.append(r)
        seen.add(s)

    added = 0
    for s in sorted(pages):
        st = pages.get(s)
        st = st.get('status') if isinstance(st, dict) else st
        if st != 'published' or s in seen:
            continue
        ex, is_stub, is_noidx, title, sec, when = facts(s)
        if not ex or is_stub or is_noidx or not title:
            continue
        keep.append({'t': title, 'u': '/news/%s/' % s, 'd': when, 'n': sec})
        seen.add(s)
        added += 1

    try:
        with open(IDXP, 'w', encoding='utf-8') as fh:
            json.dump(keep, fh, ensure_ascii=False)
    except OSError as exc:
        print('search index: FAIL: unwritable (%s)' % (type(exc).__name__,))
        return 1

    # الحارس: بعد الكتابة، مفيش ستَب ولا noindex في الفهرس، وكل published على الديسك موجود
    left_stub = left_noi = left_missing = 0
    have = {slug_of(r) for r in keep}
    for r in keep:
        ex, is_stub, is_noidx, _t, _s, _w = facts(slug_of(r))
        if is_stub:
            left_stub += 1
        if is_noidx:
            left_noi += 1
    for s in pages:
        st = pages.get(s)
        st = st.get('status') if isinstance(st, dict) else st
        if st != 'published' or s in have:
            continue
        ex, is_stub, is_noidx, title, _s, _w = facts(s)
        if ex and not is_stub and not is_noidx and title:
            left_missing += 1

    line = ('search index: %d entr(ies) · %d dropped (no page) · %d dropped (redirect stub)'
            ' · %d dropped (noindex) · %d added from disk · %d title filled · %d section filled'
            ' · %d stub left · %d noindex left · %d published missing'
            % (len(keep), no_page, stub, noindex, added, filled_title, filled_sec,
               left_stub, left_noi, left_missing))
    print(line)
    try:
        with open(os.path.join(ROOT, 'content', 'build-notes.txt'), 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError:
        pass
    if left_stub or left_noi or left_missing:
        print('search index: FAIL: %d stub, %d noindex, %d published missing'
              % (left_stub, left_noi, left_missing))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
