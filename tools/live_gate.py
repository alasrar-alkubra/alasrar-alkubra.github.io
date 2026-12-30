#!/usr/bin/env python3
"""بوابة حداثة لقسم النتايج (main 27/12 00:31).

`content/live.json` مكتوب بإيد أو من الديسك، ومفيش جلب تلقائي. قسم بيوعد بنتايج حية
ومفيهوش مصدر مايتبنيش: لو الفيد أقدم من ٤٨ ساعة، `/live/` وصفحات الماتشات بتتشال،
واللينك بيتشال من التنقل والـsitemap، والرابط بيتحوّل ٣٠١ على قسم الرياضة.
أول ما الفيد يتكتب، القسم يرجع لوحده في أول بناء.
"""
import datetime
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.environ.get('DIST_DIR') or os.path.join(ROOT, 'docs')
LIMIT_H = 48
TARGET = '/section/riyada/'

REDIRECT = ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
            '<title>القسم اتشال مؤقتًا | الأسرار</title>'
            '<link rel="canonical" href="https://alasrar-alkubra.github.io%s">'
            '<meta name="robots" content="noindex">'
            '<meta http-equiv="refresh" content="0; url=%s"></head>'
            '<body><p>قسم النتايج مش منشور حاليًا. <a href="%s">قسم الرياضة</a>.</p></body></html>'
            % (TARGET, TARGET, TARGET))


# (main 30/12 09:29 + 10:21) /match/ مش من قسم النتايج الحية: صفحة المباريات بتتبني من
# content/fixtures.json اللي الديسك بيكتبه يوميًا. ربطها بـlive.json كان بيسقطها مع الفيد
# القديم حتى والمواعيد طازة — البوابة كانت بتقيس مصدر غير اللي الصفحة بتعتمد عليه.
MATCH_ON = False


def fixtures_age_hours():
    try:
        with open(os.path.join(ROOT, 'content/fixtures.json'), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    s = str(d.get('generated_at') or (d.get('coverage') or {}).get('from') or '')
    if not s:
        return None
    try:
        dt = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=2)))
    return (datetime.datetime.now(dt.tzinfo) - dt).total_seconds() / 3600.0


def age_hours():
    with open(os.path.join(ROOT, 'content/live.json'), encoding='utf-8') as f:
        d = json.load(f)
    s = str(d.get('updated') or d.get('generated_at_cairo') or '')
    for fmt in ('%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%dT%H:%M%z'):
        try:
            dt = datetime.datetime.strptime(s, fmt)
            return (datetime.datetime.now(dt.tzinfo) - dt).total_seconds() / 3600.0
        except ValueError:
            continue
    return None


def strip_links():
    n = 0
    for base, _dirs, files in os.walk(DIST):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            with open(p, encoding='utf-8') as f:
                h = f.read()
            # MATCH_ON = صفحة المباريات بتفضل، فاللي بيتشال من اللينكات هو /live/ بس.
            _alt = 'live' if MATCH_ON else 'live|match'
            if not re.search(r'href="/(?:%s)/' % _alt, h):
                continue
            new = re.sub(r'<a [^>]*href="/(?:%s)/[^"]*"[^>]*>[\s\S]*?</a>' % _alt, '', h)
            if new != h:
                with open(p, 'w', encoding='utf-8') as f:
                    f.write(new)
                n += 1
    return n


def strip_sitemap():
    p = os.path.join(DIST, 'sitemap.xml')
    if not os.path.exists(p):
        return 0
    with open(p, encoding='utf-8') as f:
        h = f.read()
    urls = re.findall(r'<url>[\s\S]*?</url>', h)
    keep = [u for u in urls if '/live/' not in u and (MATCH_ON or '/match/' not in u)]
    dropped = len(urls) - len(keep)
    if dropped:
        h = re.sub(r'<url>[\s\S]*?</url>', '', h)
        h = h.replace('</urlset>', ''.join(keep) + '</urlset>')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(h)
    return dropped


def remove_dirs():
    gone = 0
    _names = ('live',) if MATCH_ON else ('live', 'match')
    for name in _names:
        d = os.path.join(DIST, name)
        if not os.path.isdir(d):
            continue
        for sub in os.listdir(d):
            sp = os.path.join(d, sub)
            if os.path.isdir(sp):
                for base, _dd, ff in os.walk(sp, topdown=False):
                    for fn in ff:
                        os.remove(os.path.join(base, fn))
                    os.rmdir(base)
                gone += 1
    for name in _names:
        d = os.path.join(DIST, name)
        if os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
                f.write(REDIRECT)
    return gone


def main():
    global MATCH_ON
    m = fixtures_age_hours()
    MATCH_ON = m is not None and m <= LIMIT_H
    _mtxt = ('ON · fixtures %.1fh old' % m) if MATCH_ON else \
        ('OFF · fixtures %s' % ('unmeasured' if m is None else '%.1fh old' % m))
    a = age_hours()
    if a is None:
        print('live: UNMEASURED - no readable updated in content/live.json · match: %s' % _mtxt,
              file=sys.stderr)
        return 0
    if a <= LIMIT_H:
        print('live: ON · feed %.1fh old (limit %dh) · match: %s' % (a, LIMIT_H, _mtxt))
        return 0
    gone = remove_dirs()
    nav = strip_links()
    sm = strip_sitemap()
    print('live: OFF · feed %.1fh old (limit %dh) · %d page dir(s) removed · %d page(s) had the nav link · %d sitemap url(s) dropped · /live/ 301 → %s · match: %s'
          % (a, LIMIT_H, gone, nav, sm, TARGET, _mtxt))
    return 0


if __name__ == '__main__':
    sys.exit(main())
