#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""المكتبة كلها بتتولّد من ملف مرجعي واحد (main 29/12 07:50 و07:56).

المصدر الوحيد:  content/frames-index.json   (ملف المكتب) + content/frames-retired.json
المخرجات (بتتكتب كل بناء، وأي تحرير بإيد عليها بيتمسح في البناء اللي بعده):
  assets/fallback/index.json        المكتبة اللي المطابق والحُرّاس بيقروا منها
  assets/fallback/index-extra*.json  فاضية — مفيش مصدر تاني
  content/fallback-map.json          خريطة الأقسام (فريمات neutral بس، لأن البناء بيخدم neutral-<name>.jpg)
  content/frames-by-section.json     جدول القسم بالسلَغ لتمريرات ما بعد البناء (final_frames/front_photos)

كل سطر بيطبع رقمه في كل بناء. الغياب مش معلومة، والصفر معلومة.
"""
import json
import os
import sys

_OUT = os.environ.get('FRAMES_OUT', '/tmp/frames.out')


def _say(msg):
    print(msg)
    try:
        with open(_OUT, 'a', encoding='utf-8') as fh:
            fh.write(msg + '\n')
    except OSError:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'content', 'frames-index.json')
RET = os.path.join(ROOT, 'content', 'frames-retired.json')
FB = os.path.join(ROOT, 'assets', 'fallback')

SEC_SLUG = {
    'مصر': 'misr', 'محافظات': 'misr', 'أحدث الأخبار': 'akhbar', 'عربي': 'arabi',
    'عالمي': 'alami', 'سياسة': 'siyasa', 'اقتصاد': 'iqtisad', 'تكنولوجيا': 'teknologia',
    'رياضة': 'riyada', 'فن': 'fan', 'صحة': 'sihha', 'تعليم': 'taelim',
    'سيارات': 'sayarat', 'تاريخ وجغرافيا': 'tarikh', 'حوادث': 'hawadeth',
}


def _dump(path, doc):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    os.replace(tmp, path)


def _load(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception as exc:  # noqa: BLE001
        print('frames: cannot read %s (%r)' % (os.path.relpath(p, ROOT), exc))
        return None


def _resolve(fn):
    """اسم الملف على الديسك كما هو في المرجع — المولّد مايخترعش أسماء (main 29/12 07:59).
    اللي ملفه مش موجود بيتسقط ويتطبع في سطر MISSING، والديسك يصلّح المرجع."""
    if not fn:
        return ''
    return fn if os.path.exists(os.path.join(FB, fn)) else ''


def main():
    src = _load(SRC)
    if src is None:
        print('frames: NO SOURCE - refusing to generate (the site would keep an old library)')
        return 2
    ret = _load(RET) or {}
    ret_rows = ret.get('retired') or []
    retired = set()
    for x in (ret.get('retired') or []):
        n = str((x or {}).get('frame') or '').strip()
        if n:
            retired.add(n)
            retired.add(n + '.jpg')

    frames = []
    seen = set()
    missing = []
    total_names = 0
    retired_hit = 0
    place_specific = set(str((p or {}).get('frame') or '') for p in (src.get('place_specific') or []))
    for ar, lst in (src.get('sections') or {}).items():
        for f in (lst or []):
            name = str(f.get('frame') or '').strip()
            if not name or name in seen:
                continue
            seen.add(name)
            total_names += 1
            if name in retired or (name + '.jpg') in retired:
                retired_hit += 1
                continue
            fn = _resolve(str(f.get('file') or ''))
            if not fn:
                missing.append(name)
                continue
            frames.append({
                'id': name,
                'file': fn,
                'thumb': fn.rsplit('.', 1)[0] + '-thumb.jpg',
                'kind': 'object',
                'place': f.get('place'),
                'country': f.get('country'),
                'depicts': f.get('depicts'),
                'section_ar': ar,
                'section': SEC_SLUG.get(ar, ''),
                'licence': f.get('licence'),
                'author': f.get('author'),
                'source_file': f.get('source_file'),
                'w': f.get('w'),
                'h': f.get('h'),
                'place_specific': name in place_specific,
                'subjects': [],
                'aliases': [],
            })

    lib = {
        'version': 3,
        'generated': 'from content/frames-index.json',
        'source': 'content/frames-index.json',
        'rule': (src.get('rules') or []),
        'count': len(frames),
        'frames': frames,
    }
    _dump(os.path.join(FB, 'index.json'), lib)

    for x in ('index-extra.json', 'index-extra-2.json', 'index-extra-3.json'):
        _dump(os.path.join(FB, x),
              {'frames': [], 'note': 'generated empty: the only source is content/frames-index.json'})

    # خريطة الأقسام: البناء بيخدم neutral-<name>.jpg بس، فالفريمات التانية بتدخل جدول السلَغ مش الخريطة.
    old = _load(os.path.join(ROOT, 'content', 'fallback-map.json')) or {}
    map_refs = 0
    map_dropped = 0
    sections = {}
    for ar, lst in (src.get('sections') or {}).items():
        keep = []
        for f in (lst or []):
            name = str(f.get('frame') or '').strip()
            if not name or name in retired or (name + '.jpg') in retired:
                continue
            if name in place_specific:
                continue
            fn = _resolve(str(f.get('file') or ''))
            if not fn:
                continue
            if not fn.startswith('neutral-'):
                map_dropped += 1
                continue
            keep.append(fn[len('neutral-'):-4])
        sections[ar] = {'frames': keep}
        map_refs += len(keep)
    fmap = {k: v for k, v in old.items() if k != 'sections'}
    fmap['generated'] = 'from content/frames-index.json'
    fmap['sections'] = sections
    _dump(os.path.join(ROOT, 'content', 'fallback-map.json'), fmap)

    by_sec = {}
    for f in frames:
        if f['place_specific']:
            continue
        slug = f['section'] or ''
        if not slug:
            continue
        by_sec.setdefault(slug, []).append(f['file'])
    _dump(os.path.join(ROOT, 'content', 'frames-by-section.json'),
          {'generated': 'from content/frames-index.json', 'sections': by_sec})

    # قائمة الصور المحايدة اللي خطوة التحميل بتجيبها: من نفس المرجع، عشان فريم متشال
    # مايتنزّلش تاني بعد ما اتشال.
    neutral = []
    for f in frames:
        fn = f['file']
        if not fn.startswith('neutral-'):
            continue
        url = str(f.get('source_file') or '')
        if not url.startswith('http'):
            continue
        neutral.append({'name': fn[len('neutral-'):-4], 'url': url})
    if neutral:
        _dump(os.path.join(ROOT, 'content', 'neutral-images.json'),
              {'generated': 'from content/frames-index.json', 'images': neutral})
    _say('frames neutral: queued %d (list %s)' % (len(neutral), 'written' if neutral else 'kept'))

    # التوزيع يتولّد من المرجع (main 29/12 08:46): أي صف بفريم مش في المرجع بيتشال،
    # وأي صف لسلَغ مالهاش صفحة بيتشال. التوزيع مش المفروض يبقى فيه حاجة مش موجودة.
    try:
        asg_path = os.path.join(ROOT, 'content', 'fallback-assign.json')
        asg = json.load(open(asg_path, encoding='utf-8'))
        items = asg.get('items') or {}
        ok_names = set()
        for f in frames:
            ok_names.add(str(f['id']))
            ok_names.add(str(f['file']))
            ok_names.add(str(f['file'])[:-4] if str(f['file']).endswith('.jpg') else str(f['file']))
        pages = set()
        try:
            pi = json.load(open(os.path.join(ROOT, 'content', 'published-index.json'), encoding='utf-8'))
            pages = set(str(x) for x in (pi.get('slugs') or []))
        except Exception:
            pages = set()
        kept = {}
        dropped_frame = 0
        dropped_page = 0
        for slug, val in items.items():
            v = str(val)
            base = v.rsplit('neutral-', 1)[-1].rsplit('.', 1)[0] if v.startswith('/') else v
            if not (base in ok_names or base + '.jpg' in ok_names
                    or 'neutral-' + base + '.jpg' in ok_names):
                dropped_frame += 1
                continue
            if pages and slug not in pages:
                dropped_page += 1
                continue
            kept[slug] = val
        asg['items'] = kept
        asg['generated_note'] = 'filtered against content/frames-index.json + published-index.json at build time'
        _dump(asg_path, asg)
        _say('frames assign: rows=%d kept=%d dropped_frame=%d dropped_no_page=%d'
             % (len(items), len(kept), dropped_frame, dropped_page))
    except Exception as exc:  # noqa: BLE001
        _say('frames assign: SKIPPED (%r)' % (exc,))

    _say('frames: source=content/frames-index.json total=%d retired=%d place_specific=%d missing=%d'
          % (total_names, len(ret_rows), len(place_specific), len(missing)))
    _say('frames lib: files=%d sections=%d retired_in_source=%d'
          % (len(frames), len(set(f['section_ar'] for f in frames)), retired_hit))
    _say('frames map: sections=%d refs=%d dropped_non_neutral=%d'
          % (len(sections), map_refs, map_dropped))
    _say('frames by section: %d section(s), %d file(s)'
          % (len(by_sec), sum(len(v) for v in by_sec.values())))
    if missing:
        _say('frames MISSING on disk: %d (%s)' % (len(missing), ', '.join(missing[:10])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
