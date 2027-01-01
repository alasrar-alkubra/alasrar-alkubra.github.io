#!/usr/bin/env python3
"""يفكّ ملفات الحِمل في content/payloads/*.json إلى مساراتها ثم يحذفها.
- {"files": [{"path": ..., "b64": ..., "part": 1, "of": 2}]}: ملف كامل أو مقسّم.
- {"merge_frames": [ ... ]}: دمج إطارات في assets/fallback/index.json بالمعرّف."""
import base64, glob, json, os, sys
INDEX = os.path.join('assets', 'fallback', 'index.json')

def merge_frames(entries):
    if not os.path.exists(INDEX):
        print('merge_frames: index.json missing'); return 0
    base = json.load(open(INDEX, encoding='utf-8'))
    rows = base.get('frames') if isinstance(base, dict) else base
    if not isinstance(rows, list):
        print('merge_frames: unexpected shape'); return 0
    key = lambda r: (r.get('id') or r.get('file'))
    pos = {key(r): i for i, r in enumerate(rows)}
    n = 0
    for r in (entries or []):
        k = key(r)
        if not k: continue
        if k in pos:
            if rows[pos[k]] != r:
                rows[pos[k]] = r; n += 1
        else:
            rows.append(r); pos[k] = len(rows) - 1; n += 1
    if n:
        json.dump(base, open(INDEX, 'w', encoding='utf-8'), ensure_ascii=False)
        print('merge_frames: %d entries, index now %d frames' % (n, len(rows)))
    else:
        print('merge_frames: nothing to change (%d frames)' % len(rows))
    return n

CARDS = os.path.join('content', 'source-photos.json')


def merge_cards(entries):
    """{"merge_cards": [...]} — كل صف بيتدمج في cards.<slug> (image/file/thumb/caption/note).
    بيتعامل بالسلَغ، مش بيدوّر على صورة في صفحة. بيرجع عدد الصفوف، أو -1 لو الملف مش مقروء
    (ساعتها الحِمل ما يتمسحش عشان ما يضيعش)."""
    if not os.path.exists(CARDS):
        print('merge_cards: source-photos.json missing'); return -1
    try:
        base = json.load(open(CARDS, encoding='utf-8'))
    except Exception as exc:
        print('merge_cards: unreadable (%s)' % exc); return -1
    cards = base.get('cards') if isinstance(base, dict) else None
    if not isinstance(cards, dict):
        print('merge_cards: unexpected shape'); return -1
    n = 0
    for row in (entries or []):
        if not isinstance(row, dict):
            print('merge_cards: non-dict row skipped'); continue
        slug = str(row.get('slug') or '').strip()
        if not slug:
            print('merge_cards: row without slug skipped'); continue
        rec = dict(cards.get(slug) or {})
        image = str(row.get('image') or '').strip()
        if image:
            rec['image'] = image
            if not str(rec.get('thumb') or '').strip():
                rec['thumb'] = image
        for k in ('file', 'thumb', 'caption', 'note'):
            v = str(row.get(k) or '').strip()
            if v:
                rec[k] = v
        if not str(rec.get('file') or '').strip():
            rec['file'] = slug + '.jpg'
        if image and not image.startswith('/'):
            print('merge_cards: %s image is not a site path (%s)' % (slug, image[:70]))
        cards[slug] = rec
        n += 1
        print('merge_cards: %s -> %s' % (slug, str(rec.get('image') or '')[:70]))
    if n:
        base['cards'] = cards
        json.dump(base, open(CARDS, 'w', encoding='utf-8'), ensure_ascii=False)
        print('merge_cards: %d card(s) merged, source-photos.json now %d' % (n, len(cards)))
    else:
        print('merge_cards: nothing to change (%d cards)' % len(cards))
    return n


def main(argv):
    paths = argv or sorted(glob.glob('content/payloads/*.json'))
    groups, merges, card_merges = {}, [], []
    for p in paths:
        if not os.path.exists(p): continue
        try: d = json.load(open(p, encoding='utf-8'))
        except Exception as exc:
            print('payload unreadable: %s (%s)' % (p, exc)); continue
        if isinstance(d, dict) and isinstance(d.get('merge_frames'), list):
            merges.append((p, d['merge_frames']))
        if isinstance(d, dict) and isinstance(d.get('merge_cards'), list):
            card_merges.append((p, d['merge_cards']))
        for item in (d.get('files') or []):
            path = str(item.get('path') or '').strip(); b64 = str(item.get('b64') or '').strip()
            if not path or not b64:
                print('skip (missing path or data)'); continue
            if path.startswith('/') or '..' in path.split('/'):
                print('refuse %s' % path); continue
            part = int(item.get('part') or 1); of = int(item.get('of') or 1)
            groups.setdefault(path, {})[part] = b64
            groups[path].setdefault('_of', of)
    written = 0
    for path, parts in groups.items():
        of = parts.pop('_of', 1); have = sorted(parts)
        if len(have) != of or have != list(range(1, of + 1)):
            print('waiting for parts of %s: %d of %d' % (path, len(have), of)); continue
        blob = base64.b64decode(''.join(parts[i] for i in have))
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        open(path, 'wb').write(blob)
        print('wrote %s %d bytes' % (path, len(blob))); written += 1
    for p, entries in merges:
        merge_frames(entries); os.remove(p); print('consumed %s' % p)
    for p, entries in card_merges:
        if merge_cards(entries) < 0:
            print('kept %s (merge_cards could not read the cards file)' % p)
        else:
            os.remove(p); print('consumed %s' % p)
    print('files written: %d' % written)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
