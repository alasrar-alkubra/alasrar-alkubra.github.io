#!/usr/bin/env python3
"""مسار داخلي مكتوب كنص في المتن يبقى لينك حقيقي (main 30/12 12:56).

المحرر بيشير لصفحة تانية بمسار نسبي مكتوب كنص: /news/<slug>/ أو /section/<name>/،
لأن أداة الفحص عنده بتمنع http:// و www. في المتن. التمريرة دي بتحوّل التوكن ده
لـ<a href> حقيقي، والنص الظاهر = عنوان الصفحة المستهدفة لو اتلاقى، وإلا المسار زي ما هو.

القواعد:
- بس المسارات الداخلية اللي بتبدأ بـ/news/ أو /section/، وكمان الـURL الكامل
  بالدومين بتاعنا (github.io أو pages.dev) — الرابط الظاهر في المتن بيبان وحش
  للقارئ (main 30/12 13:06). أي دومين تاني بيفضل نص زي ما هو.
- لو الهدف مش موجود على الديسك (أو صفحة تحويل) مفيش لينك: لينك بيوصل ٤٠٤ أسوأ من نص.
- idempotent: النص اللي جوّه <a> مش بيتلمس، فتشغيلها مرتين مش بيكرر.
- السطر بيطبع دايمًا: `body internal links: N turned into links, M skipped (not found)`.
"""
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'docs'
NOTES = 'content/build-notes.txt'

# توكن مسار داخلي: /news/<slug>/ أو /section/<name>/ — حروف لاتينية وأرقام وشرطات.
PATH_RE = re.compile(
    r'(?<![\w/.\-])'
    # الرابط الكامل بالدومين بتاعنا (main 30/12 13:06) — أي دومين تاني بيفضل نص.
    r'(?:https?://(?:alasrar-alkubra\.github\.io|alasrar-alkubra\.pages\.dev))?'
    r'(/(?:news|section)/[A-Za-z0-9][A-Za-z0-9\-]*/)'
    # لاحقة الرابط (utm وغيره) بتتشال مع الاستبدال: النص الظاهر عنوان الصفحة.
    r'(?:\?[^\s<>"\u0600-\u06FF]*)?')

PBODY_RE = re.compile(r'(<div class="pbody">)(.*?)(</div>)', re.S)
TAG_RE = re.compile(r'<[^>]+>')


def target_title(rel):
    """عنوان الصفحة المستهدفة من <h1> بتاعتها. None = الهدف مش موجود أو صفحة تحويل."""
    page = os.path.join(ROOT, rel.strip('/'), 'index.html')
    if not os.path.isfile(page):
        return None
    try:
        with open(page, encoding='utf-8') as fh:
            html = fh.read()
    except OSError:
        return None
    head = html[:4000].lower()
    if 'http-equiv="refresh"' in head:
        return None  # ستَب تحويل، مش صفحة
    m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
    if not m:
        return None
    title = re.sub(r'\s+', ' ', TAG_RE.sub('', m.group(1))).strip()
    return title or None


def linkify_block(block, here, seen, counts):
    """يحوّل المسارات في النصوص بس — مش في الوسوم ولا جوّه <a> موجود."""
    parts = re.split(r'(<[^>]+>)', block)
    inside_a = 0
    out = []
    for part in parts:
        if not part:
            continue
        if part.startswith('<'):
            low = part.lower()
            if low.startswith('<a ') or low.startswith('<a>'):
                inside_a += 1
            elif low.startswith('</a'):
                inside_a = max(0, inside_a - 1)
            out.append(part)
            continue
        if inside_a:
            out.append(part)
            continue

        def repl(m):
            rel = m.group(1)
            if rel == here:
                return m.group(0)  # لينك لنفس الصفحة، مفيش فايدة
            if rel in seen:
                title = seen[rel]
            else:
                title = target_title(rel)
                seen[rel] = title
            if not title:
                counts['skipped'] += 1
                return m.group(0)
            counts['turned'] += 1
            return '<a href="%s">%s</a>' % (rel, title)

        out.append(PATH_RE.sub(repl, part))
    return ''.join(out)


def main():
    counts = {'turned': 0, 'skipped': 0}
    seen = {}
    news_dir = os.path.join(ROOT, 'news')
    pages = 0
    changed = 0
    if os.path.isdir(news_dir):
        for slug in sorted(os.listdir(news_dir)):
            page = os.path.join(news_dir, slug, 'index.html')
            if not os.path.isfile(page):
                continue
            try:
                with open(page, encoding='utf-8') as fh:
                    html = fh.read()
            except OSError:
                continue
            if '/news/' not in html and '/section/' not in html:
                continue
            pages += 1
            before = (counts['turned'], counts['skipped'])
            here = '/news/%s/' % slug

            def block_repl(m):
                return m.group(1) + linkify_block(m.group(2), here, seen, counts) + m.group(3)

            new = PBODY_RE.sub(block_repl, html)
            if new != html:
                tmp = page + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as fh:
                    fh.write(new)
                os.replace(tmp, page)
                changed += 1
            if (counts['turned'], counts['skipped']) == before:
                continue

    line = ('body internal links: %d turned into links, %d skipped (not found)'
            % (counts['turned'], counts['skipped']))
    print(line)
    print('body internal links: %d page(s) scanned, %d rewritten' % (pages, changed),
          file=sys.stderr)
    try:
        os.makedirs(os.path.dirname(NOTES) or '.', exist_ok=True)
        with open(NOTES, 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError as exc:
        print('body internal links: could not write build-notes (%r)' % (exc,), file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
