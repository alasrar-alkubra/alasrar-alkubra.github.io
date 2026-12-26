#!/usr/bin/env python3
"""يطبّق مجلة التصحيحات على البناء (main 27/12 00:31).

المجلة `content/corrections-log.json` هي المصدر الوحيد:
- كل سطر فيه بيتطبع في `/corrections/` (append-only، مفيش حذف).
- كل سطر عليه `inject` بيتحط سطر «تصحيح» ظاهر في الصفحة نفسها.
- السطر اللي اتحط ساعة النشر (`inject: false`) بيتأكد بس إن جملته لسه على الصفحة.

بيرجع 0 لو الطباعة تمت. الفحص نفسه في `tools/promises_check.py` (وعد «سجل التصحيحات»).
"""
import datetime
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.environ.get('DIST_DIR') or os.path.join(ROOT, 'docs')
LOG = os.path.join(ROOT, 'content/corrections-log.json')
BODIES = os.path.join(ROOT, 'content/page-bodies.json')
WLOG = os.path.join(ROOT, 'content/window-log.tsv')

AR = '٠١٢٣٤٥٦٧٨٩'
MONTHS = {1: 'يناير', 2: 'فبراير', 3: 'مارس', 4: 'أبريل', 5: 'مايو', 6: 'يونيو',
          7: 'يوليو', 8: 'أغسطس', 9: 'سبتمبر', 10: 'أكتوبر', 11: 'نوفمبر', 12: 'ديسمبر'}


def ar(s):
    return str(s).translate(str.maketrans('0123456789', AR))


def esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def when(iso):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})', str(iso or ''))
    if not m:
        return ''
    y, mo, d, hh, mm = (int(x) for x in m.groups())
    return '%s %s %s، %s:%s' % (ar(d), MONTHS.get(mo, ''), ar(y), ar('%02d' % hh), ar('%02d' % mm))


def _norm(s):
    return re.sub(r'[\s«»"\'\-]+', ' ', str(s or '')).strip()


def load_window_log():
    """سطور الديسك (main 27/12 00:45): المصدر الحقيقي للتعديلات. الأعمدة:
    at kind slug was now reason visible note"""
    rows = []
    if not os.path.exists(WLOG):
        return rows
    with open(WLOG, encoding='utf-8') as f:
        lines = [l.rstrip('\n') for l in f if l.strip()]
    if not lines:
        return rows
    head = [c.strip() for c in lines[0].split('\t')]
    need = ('at', 'kind', 'slug', 'was', 'now', 'reason', 'visible', 'note')
    missing = [c for c in need if c not in head]
    if missing:
        print('corrections: window-log.tsv is missing column(s): %s' % ', '.join(missing), file=sys.stderr)
        return rows
    for ln in lines[1:]:
        cells = ln.split('\t')
        if len(cells) < len(head):
            cells += [''] * (len(head) - len(cells))
        r = dict(zip(head, cells))
        kind = (r.get('kind') or 'content').strip()
        vis = (r.get('visible') or 'no').strip().lower()
        note = (r.get('note') or '').strip()
        rows.append({
            'id': 'wl-%s-%s' % (re.sub(r'\D', '', r.get('at') or '')[:12], (r.get('slug') or '')[:12]),
            'at': (r.get('at') or '').strip(),
            'kind': kind,
            'slug': (r.get('slug') or '').strip(),
            'headline': '',
            'wrong': (r.get('was') or '').strip(),
            'right': (r.get('now') or '').strip(),
            'note': note or ('كان مكتوبًا %s. والصواب %s.' % (r.get('was') or '', r.get('now') or '')),
            'inject': (kind == 'content' and vis != 'yes'),
            'page_marker': note if (kind == 'content' and vis == 'yes') else '',
            'source': 'content/window-log.tsv',
        })
    return rows


def load_rows():
    """المجلة + سطور الديسك، بلا تكرار. سطر الديسك هو الأصل لو الاتنين بيوصفوا نفس التعديل."""
    with open(LOG, encoding='utf-8') as f:
        doc = json.load(f)
    journal = doc.get('rows') or []
    desk = load_window_log()
    seen = [_norm(r.get('wrong'))[:15] for r in desk]
    merged = list(desk)
    for r in journal:
        key = _norm(r.get('wrong'))[:15]
        if key and any(key and (key in s or s in key) for s in seen if s):
            continue
        merged.append(r)
    return merged


# ---------- كشف المحو (main 27/12 00:55) ----------
# الوعد مش «كل تعديل يتسجل» — الوعد «لا حذف صامت ولا تعديل يمحو الأثر». فاللي بيتقاس
# هو المحو: جملة كانت منشورة ومش موجودة في النص الجديد = محو → سطر تصحيح.
_DIAC = re.compile(r'[\u064B-\u0652\u0670\u06D6-\u06ED]')
_SENT = re.compile(r'[.؟!\n]+')


def norm_sent(t):
    t = _DIAC.sub('', str(t or ''))
    t = re.sub(r'[«»"\'\-–—،,؛:()\[\]]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def sentences(text):
    out = []
    for part in _SENT.split(str(text or '')):
        n = norm_sent(part)
        if len(n) >= 20:
            out.append(n)
    return out


def body_text(html):
    m = re.search(r'<div class="pbody">([\s\S]*?)<p class="pnote">', html)
    if not m:
        return ''
    t = re.sub(r'<[^>]+>', ' ', m.group(1))
    return re.sub(r'\s+', ' ', t).strip()


def sent_hashes(text):
    import hashlib
    return sorted(hashlib.sha1(x.encode('utf-8')).hexdigest()[:10] for x in sentences(text))


def page_path(slug):
    return os.path.join(DIST, 'news', slug, 'index.html')


def inject_pages(rows):
    done = already = missing = 0
    for r in rows:
        if r.get('kind') == 'slug':
            continue
        p = page_path(r['slug'])
        if not os.path.exists(p):
            missing += 1
            print('corrections: MISSING page %s' % r['slug'], file=sys.stderr)
            continue
        with open(p, encoding='utf-8') as f:
            h = f.read()
        # main 27/12 00:47: السطر بيتحط بالكود. visible=yes سجل تاريخي للي حصل
        # وقت النشر، مش تعليمات. لو الجملة مش على الصفحة، البناء يحقنها — والحقن
        # عمره ما يفشل عشان البيانات؛ لو فشل يبقى العيب في الكود.
        # كل سطر بيتقاس لوحده: صفحة واحدة ممكن يكون عليها أكتر من تصحيح.
        _txt = str(r.get('note') or '').strip()
        if _txt and _txt in h:
            already += 1
            continue
        block = ('<div class="pcorr"><b>تصحيح %s</b> <span>%s</span></div>'
                 % (esc(when(r['at']).split('،')[0]), esc(r.get('note') or r.get('right') or '')))
        if '</div><p class="pnote">' in h:
            h = h.replace('</div><p class="pnote">', '</div>' + block + '<p class="pnote">', 1)
        elif '</div><div class="pfollow">' in h:
            h = h.replace('</div><div class="pfollow">', '</div>' + block + '<div class="pfollow">', 1)
        else:
            missing += 1
            print('corrections: NO INSERT POINT %s' % r['slug'], file=sys.stderr)
            continue
        with open(p, 'w', encoding='utf-8') as f:
            f.write(h)
        done += 1
    return done, already, missing


def rebuild_log(rows):
    p = os.path.join(DIST, 'corrections', 'index.html')
    if not os.path.exists(p):
        print('corrections: NO /corrections/ page', file=sys.stderr)
        return 0
    with open(p, encoding='utf-8') as f:
        h = f.read()
    # نشيل السطور المولّدة من تشغيلة سابقة (idempotent) وبنسيب سطور pages.json زي ما هي
    h = re.sub(r'<article data-corr="[^"]*">[\s\S]*?</article>', '', h)
    gen = []
    for r in sorted(rows, key=lambda x: str(x.get('at') or ''), reverse=True):
        if not r.get('headline') and r.get('slug'):
            _pp = page_path(r['slug'])
            if os.path.exists(_pp):
                _m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', open(_pp, encoding='utf-8').read())
                if _m:
                    r['headline'] = re.sub(r'<[^>]+>', '', _m.group(1)).strip()
        if r.get('kind') == 'slug':
            tail = ('<code>%s</code> ← <code>%s</code>' % (esc(r.get('right') or ''), esc(r.get('wrong') or '')))
        else:
            tail = ('<a href="/news/%s/">صفحة الخبر</a>' % esc(r['slug'])) if r.get('slug') else ''
        gen.append('<article data-corr="%s"><div class="when">%s</div><h3>%s</h3>'
                   '<p>%s</p><p class="corr-was">كان مكتوبًا: %s</p>%s</article>'
                   % (esc(r.get('id') or ''), esc(when(r.get('at')).split('،')[0]),
                      esc(r.get('headline') or ''), esc(r.get('note') or r.get('right') or ''),
                      esc(r.get('wrong') or ''), tail))
    if '<div class="log">' in h:
        h = h.replace('<div class="log">', '<div class="log">' + ''.join(gen), 1)
    else:
        print('corrections: NO LOG BLOCK', file=sys.stderr)
        return 0
    with open(p, 'w', encoding='utf-8') as f:
        f.write(h)
    return len(gen)


def load_baseline():
    try:
        d = json.load(open(BODIES, encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    bodies = d.get('bodies') or {}
    if bodies and isinstance(next(iter(bodies.values())), str):
        return {}          # نسخة قديمة (بصمة نص كامل) — مفيش جمل بعد
    return bodies


def all_pages():
    out = {}
    nd = os.path.join(DIST, 'news')
    if not os.path.isdir(nd):
        return out
    for slug in os.listdir(nd):
        p = os.path.join(nd, slug, 'index.html')
        if os.path.isfile(p):
            out[slug] = p
    return out


def erasures(pages, base):
    """جملة كانت منشورة ومش موجودة في النص الجديد = محو."""
    out = {}
    for slug, pth in pages.items():
        old = (base.get(slug) or {}).get('s')
        if not old:
            continue
        new = set(sent_hashes(body_text(open(pth, encoding='utf-8').read())))
        if not new:
            continue
        miss = [x for x in old if x not in new]
        if miss:
            out[slug] = len(miss)
    return out


def write_baseline(pages):
    bodies = {}
    for slug, pth in pages.items():
        h = open(pth, encoding='utf-8').read()
        txt = body_text(h)
        if not txt:
            continue
        bodies[slug] = {'n': len(txt), 's': sent_hashes(txt)}
    json.dump({'generated_at': datetime.datetime.now().astimezone().replace(microsecond=0).isoformat(),
               'note': 'جمل كل مادة (بصمة) — أساس كشف المحو. الوعد: لا حذف صامت ولا تعديل يمحو الأثر.',
               'bodies': bodies},
              open(BODIES, 'w', encoding='utf-8'), ensure_ascii=False)
    return len(bodies)


def main():
    rows = load_rows()
    pages = all_pages()
    base = load_baseline()
    gone = erasures(pages, base)
    if gone:
        have = {r.get('id') for r in rows}
        today = datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()
        doc = json.load(open(LOG, encoding='utf-8'))
        added = 0
        for slug, n in sorted(gone.items()):
            _rid = 'auto-%s-%s' % (slug[:24], today[:10])
            if _rid in have:
                continue
            row = {'id': _rid,
                   'at': today,
                   'slug': slug,
                   'headline': '',
                   'wrong': '%d جملة منشورة اتشالت أو اتغيّرت' % n,
                   'right': 'المادة معروضة في صورتها الحالية',
                   'note': ('حُذف من هذه المادة نص كان منشورًا بعد نشرها (%d جملة)، والمادة معروضة '
                            'في صورتها الحالية. التغيير مسجّل هنا بتاريخه.' % n),
                   'inject': True,
                   'visible_on_page_at_publish': False,
                   'source': 'auto: كشف المحو بين بناءين'}
            doc.setdefault('rows', []).append(row)
            rows.append(row)
            added += 1
        if added:
            json.dump(doc, open(LOG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            print('corrections: %d erasure(s) detected, %d row(s) added to the journal' % (len(gone), added))
    done, already, missing = inject_pages(rows)
    inplace = sum(1 for r in rows if not r.get('inject'))
    logged = rebuild_log(rows)
    nb = write_baseline(pages)
    print('corrections: %d row(s) · %d injected · %d already · %d in place at publish · %d logged on /corrections/ · %d erased page(s) · baseline %d · %d problem(s)'
          % (len(rows), done, already, inplace, logged, len(gone), nb, missing))
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
