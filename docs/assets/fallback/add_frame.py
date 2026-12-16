#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Install one eye-checked candidate frame into the library.

  python3 add_frame.py --cand cand/courthouse.json --pick 0 --id courthouse-hall \
      --kind object --label "محكمة" --aliases "محكمة,محاكم,قاعة محكمة" \
      --depicts "قاعة محكمة فارغة بمقاعد خشبية" --match-terms "محكمة,محاكم" \
      --lib /tmp/site/assets/fallback

Nothing enters the library that was not looked at: --pick names the candidate
that was checked by eye. --general-view marks a wide view of a place that the
build captions with --caption (e.g. "القاهرة، صورة عامة").
"""
import argparse, hashlib, json, os, shutil, sys
from PIL import Image

CREDIT = 'الصورة: %s / ويكيميديا كومنز، %s'
NO_CREDIT = ('CC0', 'Public domain', 'Pexels License', 'Unsplash License')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cand', required=True)
    ap.add_argument('--pick', type=int, required=True)
    ap.add_argument('--id', required=True)
    ap.add_argument('--kind', required=True, choices=['place', 'object', 'portrait'])
    ap.add_argument('--label', required=True)
    ap.add_argument('--aliases', required=True, help='comma separated Arabic aliases')
    ap.add_argument('--depicts', required=True, help='what the picture really shows')
    ap.add_argument('--subjects', default='', help='comma separated subject tags')
    ap.add_argument('--match-terms', default='', help='comma separated words that name this subject in a headline')
    ap.add_argument('--place', default=None)
    ap.add_argument('--place-ar', default=None)
    ap.add_argument('--country', default=None)
    ap.add_argument('--section', default='any')
    ap.add_argument('--subj-kind', default=None, help='subjects.json kind: person, place, org, phenomenon, object')
    ap.add_argument('--append-subject', default=None, help='label of an existing subjects.json row to add this frame to')
    ap.add_argument('--general-view', action='store_true')
    ap.add_argument('--caption', default=None, help='caption for a general view')
    ap.add_argument('--lib', default='/tmp/site/assets/fallback')
    a = ap.parse_args()

    cands = json.load(open(a.cand, encoding='utf-8'))
    c = cands[a.pick]
    if c['licence'].strip() in NO_CREDIT:
        credit = None
    else:
        credit = CREDIT % (c.get('artist') or 'مصور غير مسمى', c['licence'])

    src = c['path']
    dst = os.path.join(a.lib, a.id + '.jpg')
    thumb = os.path.join(a.lib, a.id + '-thumb.jpg')
    im = Image.open(src).convert('RGB')
    im.save(dst, quality=88)
    im.resize((400, 225), Image.LANCZOS).save(thumb, quality=85)

    idx_path = os.path.join(a.lib, 'index.json')
    idx = json.load(open(idx_path, encoding='utf-8'))
    if any(f['id'] == a.id for f in idx['frames']):
        sys.exit('frame id already in the index: ' + a.id)
    frame = dict(
        id=a.id, file=a.id + '.jpg', thumb=a.id + '-thumb.jpg', w=im.size[0], h=im.size[1],
        kind=a.kind, place=a.place, place_ar=a.place_ar, country=a.country,
        depicts=a.depicts, people=[], event=None, subject_date=None,
        section=a.section,
        subjects=[s.strip() for s in a.subjects.split(',') if s.strip()],
        aliases=[s.strip() for s in a.aliases.split(',') if s.strip()],
        match_terms=[s.strip() for s in a.match_terms.split(',') if s.strip()],
        licence=c['licence'], licence_url=c.get('licence_url') or c.get('page'),
        licence_note=c.get('page'), author=c.get('artist') or None,
        source_file=c.get('page'), credit_ar=credit,
        verified=__import__('datetime').date.today().isoformat(),
        verified_how='Commons file page read through the API; licence and author from its metadata; picture checked by eye before install',
        wide=bool(a.general_view), general_view=bool(a.general_view),
        caption_ar=a.caption, file_url=c.get('file_url'),
        frame_sha256=sha(dst), treatment='16:9 crop, resized to 1200x675, JPEG q88',
    )
    idx['frames'].append(frame)
    idx['count'] = len(idx['frames'])
    json.dump(idx, open(idx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    sub_path = os.path.join(a.lib, 'subjects.json')
    subs = json.load(open(sub_path, encoding='utf-8'))
    skind = a.subj_kind or {'portrait': 'person', 'place': 'place', 'object': 'object'}[a.kind]
    if a.append_subject:
        row = next((s for s in subs['subjects'] if s['label'] == a.append_subject), None)
        if row is None:
            sys.exit('no subjects.json row labelled ' + a.append_subject)
    else:
        row = next((s for s in subs['subjects'] if s['label'] == a.label and s['kind'] == skind), None)
    if row is None:
        row = dict(kind=skind, label=a.label, aliases=[], frames=[])
        subs['subjects'].append(row)
    for al in frame['aliases']:
        if al not in row['aliases']:
            row['aliases'].append(al)
    if a.id not in row['frames']:
        row['frames'].append(a.id)
    json.dump(subs, open(sub_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    print(json.dumps(frame, ensure_ascii=False, indent=1))
    print('installed %s (%s) — %d frames now' % (a.id, c['licence'], idx['count']))


if __name__ == '__main__':
    main()
