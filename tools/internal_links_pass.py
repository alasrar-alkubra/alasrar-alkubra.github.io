#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بلوكين روابط داخلية في كل صفحة خبر (main 29/12 20:37).

المصدر: content/internal-links.csv — صفوف page_url,section,block,rank,target_url
جاهزة من وكيل الفهرسة. مفيش حساب هنا: بنقرا ونبني.

القواعد:
  - «ذات صلة» و«أحدث في القسم»، ٥ روابط لكل بلوك بالترتيب من rank.
  - مفيش تكرار، مفيش رابط للصفحة نفسها.
  - هدف مش موجود على القرص = بيتشال (مفيش رابط ميت).
  - بلوك من غير ولا رابط = مايظهرش خالص.
  - التمريرة idempotent: لو البلوك موجود، مش بتتضاف تاني.

(main 29/12 21:51) الملف الثابت مش حل: بننشر ١٥–٢٥ صفحة في اليوم، فالـCSV بيبقى
قديم بعد ساعة. فأي صفحة مش في الـCSV بتحسب بلوكاتها بنفسها من الصفحات اللي على
الديسك: نفس القسم، الأقرب بالتاريخ (٥)، وأحدث ٥ في القسم بعد استبعادهم.
"""
import os, sys, csv, html, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
CSV = os.path.join(ROOT, 'content', 'internal-links.csv')
BASE = 'https://alasrar-alkubra.github.io'
BLOCKS = ('ذات صلة', 'أحدث في القسم')
MARK = 'class="pinl"'
STYLE = ('<style>.pinl{margin:26px 0 6px}.pinl h2{font-size:1.05rem;margin:0 0 10px;'
         'padding-inline-start:10px;border-inline-start:3px solid #b8860b}'
         '.pinl ul{list-style:none;margin:0;padding:0}'
         '.pinl li{padding:7px 0;border-bottom:1px solid rgba(0,0,0,.07)}'
         '.pinl li:last-child{border-bottom:0}'
         '.pinl a{text-decoration:none;font-size:.95rem;line-height:1.6}</style>')


def load():
    per = {}
    with open(CSV, encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            page = (r.get('page_url') or '').strip()
            blk = (r.get('block') or '').strip()
            tgt = (r.get('target_url') or '').strip()
            if not page or not tgt or blk not in BLOCKS:
                continue
            try:
                rank = int(r.get('rank') or 0)
            except ValueError:
                rank = 0
            per.setdefault(page, {}).setdefault(blk, []).append((rank, tgt))
    for page in per:
        for blk in per[page]:
            per[page][blk].sort()
    return per


def path_of(url):
    p = url.replace(BASE, '', 1).strip('/')
    return p


def exists(p):
    return os.path.isfile(os.path.join(ROOT, DOCS, p, 'index.html'))


def build_block(title, targets, page_path, used=None):
    items = []
    seen = used if used is not None else set()
    for _r, t in targets:
        tp = path_of(t)
        if not tp or tp == page_path or tp in seen:
            continue
        if not exists(tp):
            continue
        seen.add(tp)
        # العنوان من الصفحة الهدف نفسها (h1) — مفيش عناوين مخترعة
        try:
            b = open(os.path.join(ROOT, DOCS, tp, 'index.html'), encoding='utf-8', errors='replace').read()
            m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', b)
            name = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else ''
        except OSError:
            name = ''
        if not name:
            name = tp.split('/')[-1]
        items.append('<li><a href="/%s/">%s</a></li>' % (tp, html.escape(name)))
        if len(items) >= 5:
            break
    if not items:
        return ''
    return ('<section class="pinl"><h2>%s</h2><ul>%s</ul></section>'
            % (html.escape(title), ''.join(items)))


DATE_RE = re.compile(r'"datePublished"\s*:\s*"([^"]+)"')
SEC_LINK = re.compile(r'<a[^>]+href="/section/([a-z0-9\-]+)/"')
STUB_RE = re.compile(r'http-equiv=["\']refresh', re.I)


def scan_pages():
    """كل صفحة خبر على الديسك: (قسمها، تاريخها) — الستَب والـnoindex بره."""
    out = {}
    news = os.path.join(ROOT, DOCS, 'news')
    if not os.path.isdir(news):
        return out
    for slug in sorted(os.listdir(news)):
        fp = os.path.join(news, slug, 'index.html')
        if not os.path.isfile(fp):
            continue
        try:
            with open(fp, encoding='utf-8', errors='replace') as fh:
                b = fh.read()
        except OSError:
            continue
        if STUB_RE.search(b) or 'content="noindex' in b or '</article>' not in b:
            continue
        dm = DATE_RE.search(b)
        sm = SEC_LINK.search(b)
        out[slug] = (sm.group(1) if sm else '', dm.group(1) if dm else '')
    return out


def compute_targets(slug, facts):
    """بلوكات صفحة مش في الـCSV: نفس القسم، الأقرب بالتاريخ، وأحدث ٥ بعده."""
    sec, when = facts.get(slug) or ('', '')
    if not sec:
        return {}
    pool = [(d, s) for s, (sc, d) in facts.items() if sc == sec and s != slug and d]
    if not pool:
        return {}
    pool.sort(reverse=True)
    near = sorted(pool, key=lambda x: abs(_gap(x[0], when)))[:5]
    near_slugs = {s for _d, s in near}
    newest = [s for _d, s in pool if s not in near_slugs][:5]
    out = {}
    if near:
        out['ذات صلة'] = [(i + 1, '/news/%s/' % s) for i, (_d, s) in enumerate(near)]
    if newest:
        out['أحدث في القسم'] = [(i + 1, '/news/%s/' % s) for i, s in enumerate(newest)]
    return out


def _gap(a, b):
    """فرق تقريبي بالأيام بين تاريخين ISO — للترتيب بس، مش حساب وقت."""
    def num(x):
        d = re.sub(r'\D', '', str(x or ''))[:8]
        return int(d) if len(d) == 8 else 0
    return num(a) - num(b)


def main():
    per = load()
    pages = 0
    inserted = 0
    links = 0
    nofile = []
    noarticle = []
    readerr = []
    emptyblock = []
    done = 0
    for page_url, blocks in per.items():
        p = path_of(page_url)
        if not p:
            emptyblock.append(page_url)
            continue
        fp = os.path.join(ROOT, DOCS, p, 'index.html')
        if not os.path.isfile(fp):
            nofile.append(p)
            continue
        try:
            body = open(fp, encoding='utf-8', errors='replace').read()
        except OSError:
            readerr.append(p)
            continue
        if MARK in body:
            done += 1
            continue
        pos = body.find('</article>')
        if pos < 0:
            noarticle.append(p)
            continue
        html_blocks = []
        page_links = 0
        used = set()
        for title in BLOCKS:
            b = build_block(title, blocks.get(title) or [], p, used)
            if b:
                html_blocks.append(b)
                page_links += b.count('<li>')
        if not html_blocks:
            emptyblock.append(p)
            continue
        pos += len('</article>')
        body = body[:pos] + STYLE + ''.join(html_blocks) + body[pos:]
        open(fp, 'w', encoding='utf-8').write(body)
        pages += 1
        inserted += len(html_blocks)
        links += page_links
    # (main 29/12 21:51) الصفحات اللي مش في الـCSV (اتنشرت بعده) بتحسب بلوكاتها بنفسها.
    facts = scan_pages()
    in_csv = {path_of(u) for u in per}
    computed = 0
    for slug in sorted(facts):
        p = 'news/' + slug
        if p in in_csv:
            continue
        fp = os.path.join(ROOT, DOCS, p, 'index.html')
        try:
            body = open(fp, encoding='utf-8', errors='replace').read()
        except OSError:
            readerr.append(p)
            continue
        if MARK in body:
            continue
        pos = body.find('</article>')
        if pos < 0:
            noarticle.append(p)
            continue
        targets = compute_targets(slug, facts)
        html_blocks = []
        page_links = 0
        used = set()
        for title in BLOCKS:
            b = build_block(title, targets.get(title) or [], p, used)
            if b:
                html_blocks.append(b)
                page_links += b.count('<li>')
        if not html_blocks:
            continue
        pos += len('</article>')
        body = body[:pos] + STYLE + ''.join(html_blocks) + body[pos:]
        open(fp, 'w', encoding='utf-8').write(body)
        pages += 1
        computed += 1
        inserted += len(html_blocks)
        links += page_links
    line = ('internal links: %d page(s) · %d block(s) · %d link(s) · %d page(s) in the csv without a file'
            ' · %d with no </article> · %d read error(s) · %d already done · %d with empty blocks'
            ' · %d computed (not in the csv)'
            % (pages, inserted, links, len(nofile), len(noarticle), len(readerr), done, len(emptyblock), computed))
    print(line)
    if nofile:
        print('internal links: no file for %s' % ' · '.join(nofile[:10]))
    if noarticle:
        print('internal links: no </article> for %s' % ' · '.join(noarticle[:10]))
    if readerr:
        print('internal links: read error for %s' % ' · '.join(readerr[:10]))
    if emptyblock:
        print('internal links: empty blocks for %s' % ' · '.join(emptyblock[:10]))
    try:
        with open(os.path.join(ROOT, 'content', 'build-notes.txt'), 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
            if noarticle:
                fh.write('internal links: no </article> for %s\n' % ' · '.join(noarticle[:10]))
            if readerr:
                fh.write('internal links: read error for %s\n' % ' · '.join(readerr[:10]))
            if emptyblock:
                fh.write('internal links: empty blocks for %s\n' % ' · '.join(emptyblock[:10]))
    except OSError:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
