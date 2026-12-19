#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""صور المصادر: يجلب صورة كل خبر من مقاله الأصلي، ويحفظها محليًا، ويسجّل مصدرها.

قرار أشرف (١٢ ديسمبر، مثبّت في الذاكرة): «عايز صور حقيقية للاخبار مش اى صوره وخلاص»،
و«خده بدون دفع» عن صور الوكالات، ووافق على سطر كريدت صغير تحت الصورة.

قواعد الديسك (١٩ ديسمبر، /workspace/source-photo-rules.md):
- العرض ≥ ١٢٠٠ والارتفاع ≥ ٦٧٥ قبل أي قص. ممنوع أي تكبير.
- الملف النهائي ١٢٠٠×٦٧٥، جودة ٧٠، ≤ ١٨٠ ك.ب.
- og:image الأول؛ ولو أصغر من ١٢٠٠ ندوّر على أكبر صورة في المتن؛ ولو لسه صغيرة نرفض.
- الكريدت ظاهر: «الصورة: <المصدر>»، ولو الوكالة معروفة في رابط الصورة نكتبها هي.
- كل صورة ليها سطر في content/photo-sources.json وdocs/photo-source.log، وإلا مش موجودة.
- مصدر بيمنع إعادة الاستخدام (robots: noimageindex، أو ٤٠١/٤٠٣) بيتخطّى.

الاستخدام:
    python3 tools/fetch_source_images.py            # أحدث ٢٠ خبر بلا صورة مصدر
    python3 tools/fetch_source_images.py --limit 40
"""
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

try:
    from PIL import Image
except Exception:  # pragma: no cover - البناء بيقول لو Pillow مش موجود
    Image = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIRE = os.path.join(ROOT, 'docs', 'wire-state.json')
NEWS_DIR = os.path.join(ROOT, 'assets', 'news')
CARDS = os.path.join(ROOT, 'content', 'source-photos.json')
PROV = os.path.join(ROOT, 'content', 'photo-sources.json')
LOG = os.path.join(ROOT, 'docs', 'photo-source.log')

MIN_W, MIN_H = 1200, 675
OUT_W, OUT_H = 1200, 675
MAX_BYTES = 180 * 1024
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/122.0 Safari/537.36')

# وكالات بتتكرر في روابط الصور: الكريدت بيقولها هي، مش الموقع الناقل
AGENCIES = (
    ('gettyimages', 'Getty Images'), ('reuters', 'رويترز'), ('apimages', 'أ ب'),
    ('afp.com', 'فرانس برس'), ('shutterstock', 'Shutterstock'), ('alamy', 'Alamy'),
    ('anadolu', 'الأناضول'), ('epa.eu', 'إ.ب.أ'),
)


def get(url, timeout=10):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'ar,en;q=0.8'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def page_image_candidates(html, base):
    """og:image ثم twitter:image ثم أكبر صور المتن."""
    out = []
    for pat in (r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
                r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)'):
        for m in re.finditer(pat, html, re.I):
            out.append(m.group(1))
    for m in re.finditer(r'<img[^>]+(?:data-src|data-lazy-src|src)=["\']([^"\']+\.(?:jpe?g|png|webp)[^"\']*)', html, re.I):
        out.append(m.group(1))
    seen, clean = set(), []
    for u in out:
        u = u.strip().replace('&amp;', '&')
        if u.startswith('//'):
            u = 'https:' + u
        elif u.startswith('/'):
            u = urllib.parse.urljoin(base, u)
        if not u.startswith('http') or u in seen:
            continue
        seen.add(u)
        clean.append(u)
    return clean


def blocked(html):
    if re.search(r'<meta[^>]+name=["\']robots["\'][^>]+content=["\'][^"\']*noimageindex', html, re.I):
        return 'robots noimageindex'
    return ''


SITES = {
    'cairo24.com': 'القاهرة ٢٤', 'aawsat.com': 'الشرق الأوسط', 'elbalad.news': 'البلد',
    'youm7.com': 'اليوم السابع', 'masrawy.com': 'مصراوي', 'alarabiya.net': 'العربية',
    'skynewsarabia.com': 'سكاي نيوز عربية', 'bbc.com': 'بي بي سي', 'bbc.co.uk': 'بي بي سي',
    'cnn.com': 'سي إن إن', 'aljazeera.net': 'الجزيرة', 'reuters.com': 'رويترز',
    'apnews.com': 'أ ب', 'alarab.com': 'العرب', 'alghad.com': 'الغد', 'addustour.com': 'الدستور',
    'assabeel.net': 'السبيل', 'petra.gov.jo': 'بترا', 'spa.gov.sa': 'واس', 'wam.ae': 'وام',
    'middleeasteye.net': 'ميدل إيست آي', 'theguardian.com': 'الغارديان', 'nytimes.com': 'نيويورك تايمز',
}


def credit_for(img_url, page_url):
    low = img_url.lower()
    for key, name in AGENCIES:
        if key in low:
            return name
    host = urllib.parse.urlparse(page_url).netloc.lower().replace('www.', '')
    if host in SITES:
        return SITES[host]
    for key, name in SITES.items():
        if host.endswith('.' + key):
            return name
    return host


def prepare(data):
    """يقصّ لـ١٦:٩ ويحفظ ١٢٠٠×٦٧٥ ≤ ١٨٠ ك.ب. يرجّع (bytes, w, h) أو (None, w, h)."""
    if Image is None:
        return None, 0, 0
    im = Image.open(io.BytesIO(data))
    w, h = im.size
    if w < MIN_W or h < MIN_H:
        return None, w, h
    im = im.convert('RGB')
    target = OUT_W / OUT_H
    src = w / h
    if src > target:
        nw = int(h * target)
        left = (w - nw) // 2
        im = im.crop((left, 0, left + nw, h))
    elif src < target:
        nh = int(w / target)
        top = (h - nh) // 3
        im = im.crop((0, top, w, top + nh))
    im = im.resize((OUT_W, OUT_H), Image.LANCZOS)
    for q in (70, 62, 55):
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=q, optimize=True, progressive=True)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue(), w, h
    return None, w, h


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return default


def save_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def main():
    limit = 20
    for i, a in enumerate(sys.argv):
        if a == '--limit' and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])
    if Image is None:
        print('no Pillow; source images skipped')
        return 0
    wire = load_json(WIRE, {})
    rows = wire.get('wire') or []
    if not rows:
        print('no wire-state rows; nothing to fetch')
        return 0
    cards = load_json(CARDS, {'note': '', 'cards': {}})
    cards.setdefault('cards', {})
    prov = load_json(PROV, {'note': 'source photos: one line per story, owner decision 12 Dec', 'photos': {}})
    prov.setdefault('photos', {})
    os.makedirs(NEWS_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    done = tried = 0
    log_lines = []
    for row in rows:
        if done >= limit:
            break
        slug = str(row.get('slug') or '').strip()
        url = str(row.get('url') or '').strip()
        if not slug or not url.startswith('http'):
            continue
        if slug in cards['cards'] and os.path.exists(os.path.join(NEWS_DIR, slug + '.jpg')):
            continue
        tried += 1
        reason = ''
        picked = None
        try:
            status, raw = get(url)
            html = raw.decode('utf-8', 'replace')
            reason = blocked(html)
            if reason:
                raise ValueError(reason)
            for cand in page_image_candidates(html, url)[:6]:
                try:
                    st, data = get(cand, timeout=12)
                except Exception:
                    continue
                out, w, h = prepare(data)
                if out:
                    picked = (cand, out, w, h)
                    break
                reason = 'too small: %dx%d' % (w, h)
        except Exception as exc:
            reason = reason or str(exc)[:80]
        if not picked:
            log_lines.append('%s | %s | - | - | - | - | rejected: %s' % (slug, url, reason or 'no image'))
            continue
        cand, out, w, h = picked
        with open(os.path.join(NEWS_DIR, slug + '.jpg'), 'wb') as fh:
            fh.write(out)
        rel = '/assets/news/' + slug + '.jpg'
        credit = 'الصورة: ' + credit_for(cand, url)
        cards['cards'][slug] = {'image': rel, 'thumb': rel, 'file': slug + '.jpg',
                                'credit': credit, 'note': 'source photo, 19 Dec'}
        prov['photos'][slug] = {'page': url, 'image': cand, 'fetched': __import__('datetime').date.today().isoformat(),
                                'resolution': '%dx%d' % (w, h), 'credit': credit}
        log_lines.append('%s | %s | %s | %s | %s | %dx%d | %s' % (
            slug, url, cand, credit_for(cand, url), prov['photos'][slug]['fetched'], w, h, credit))
        done += 1
    save_json(CARDS, cards)
    save_json(PROV, prov)
    with open(LOG, 'a', encoding='utf-8') as fh:
        for line in log_lines:
            fh.write(line + '\n')
    print('source photos: %d fetched, %d tried' % (done, tried))
    return 0


if __name__ == '__main__':
    sys.exit(main())
