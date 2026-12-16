#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Harvest candidate frames from Wikimedia Commons for one subject.

  python3 harvest.py --query "courthouse building" --tag courthouse --max 10

Writes candidates to cand/<tag>-<n>.jpg and cand/<tag>.json with licence metadata.
Only PD / CC0 / CC BY* / CC BY-SA* are kept. Nothing is added to the library:
a human checks every picture by eye, then add_frame.py installs it.
"""
import argparse, json, os, re, sys, urllib.parse, urllib.request
from PIL import Image

UA = 'AlasrarPhotoDesk/1.0 (photo licensing pass; contact solimanashraf86@gmail.com)'
API = 'https://commons.wikimedia.org/w/api.php'
OK = re.compile(r'^(public domain|pd|cc0|cc by(?:-sa)?[ -]?\d\.\d|cc by(?:-sa)?$)', re.I)

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def search(q, limit):
    params = dict(action='query', format='json', generator='search',
                  gsrsearch='filetype:bitmap ' + q, gsrlimit=str(limit), gsrnamespace='6',
                  prop='imageinfo', iiprop='url|extmetadata|size', iiurlwidth='1600')
    data = json.loads(get(API + '?' + urllib.parse.urlencode(params)))
    return list((data.get('query') or {}).get('pages', {}).values())

def meta(ii):
    m = ii.get('extmetadata') or {}
    def g(k):
        v = (m.get(k) or {}).get('value')
        return re.sub('<[^>]+>', '', v).strip() if isinstance(v, str) else v
    return dict(licence=g('LicenseShortName') or '', licence_url=g('LicenseUrl') or '',
                artist=g('Artist') or '', credit=g('Credit') or '', usage=g('UsageTerms') or '',
                date=g('DateTimeOriginal') or '', desc=g('ImageDescription') or '')

def crop16(im, w=1200):
    h = int(w * 9 / 16)
    sw, sh = im.size
    if sw / sh > 16 / 9:
        nw = int(sh * 16 / 9); im = im.crop(((sw - nw) // 2, 0, (sw + nw) // 2, sh))
    else:
        nh = int(sw * 9 / 16); im = im.crop((0, (sh - nh) // 2, sw, (sh + nh) // 2))
    return im.convert('RGB').resize((w, h), Image.LANCZOS)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--query', required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--max', type=int, default=10)
    a = ap.parse_args()
    pages = search(a.query, a.max)
    out = []
    for i, p in enumerate(pages):
        ii = (p.get('imageinfo') or [{}])[0]
        md = meta(ii)
        title = p.get('title', '')
        if not OK.match(md['licence'] or ''):
            print('skip licence %-22s %s' % (md['licence'], title[:70])); continue
        if not ii.get('thumburl'):
            continue
        try:
            raw = get(ii['thumburl'])
        except Exception as e:
            print('dl fail', title[:60], e); continue
        path = '/tmp/photos/cand/%s-%d.jpg' % (a.tag, i)
        open(path + '.raw', 'wb').write(raw)
        try:
            crop16(Image.open(path + '.raw')).save(path, quality=90)
        except Exception as e:
            print('img fail', title[:60], e); continue
        os.remove(path + '.raw')
        out.append(dict(path=path, title=title, page='https://commons.wikimedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_')),
                        file_url=ii.get('url'), **md))
        print('KEEP %-18s %-14s %s' % (os.path.basename(path), md['licence'], title[:64]))
    json.dump(out, open('/tmp/photos/cand/%s.json' % a.tag, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('--- %d candidates for %s' % (len(out), a.tag))

if __name__ == '__main__':
    main()
