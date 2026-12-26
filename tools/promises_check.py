#!/usr/bin/env python3
"""فحص الوعود (main 27/12 00:32 — البند «لا وعد بلا فحص» في /standards/).

`content/promises.json` هو السجل. كل وعد له فحص بيقدر يفشل. الفحص الفاشل بيوقف البناء
(`on_fail: fail`) أو بينزّل الوعد لصيغته الصادقة (`degrade`). والبناء بيطبع سطر واحد
كل مرة، حتى لو الأصفار أصفار:

    promises: N checked · M failed · K degraded
"""
import datetime
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.environ.get('DIST_DIR') or os.path.join(ROOT, 'docs')
REG = os.path.join(ROOT, 'content/promises.json')
BODIES = os.path.join(ROOT, 'content/page-bodies.json')

EXT_IMG = re.compile(r'<img\b[^>]*?\bsrc="(https?://[^"]+)"')
SERVICES = ['api.open-meteo.com', 'api.gold-api.com', 'open.er-api.com']


def read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read()
    except OSError:
        return ''


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def age_h(iso):
    s = str(iso or '').strip()
    if not s:
        return None
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds() / 3600.0


def body_hash(html):
    m = re.search(r'<div class="pbody">([\s\S]*?)<p class="pnote">', html)
    chunk = m.group(1) if m else ''
    text = re.sub(r'<[^>]+>', ' ', chunk)
    return hashlib.sha1(re.sub(r'\s+', ' ', text).strip().encode('utf-8')).hexdigest()


def news_pages():
    out = {}
    nd = os.path.join(DIST, 'news')
    if not os.path.isdir(nd):
        return out
    for slug in os.listdir(nd):
        p = os.path.join(nd, slug, 'index.html')
        if os.path.isfile(p):
            out[slug] = p
    return out


# كل فحص بيرجع (bad_list, note, degraded) — bad فاضية = الوعد سليم
def check_corrections(p, journal, pages):
    rows = journal.get('rows') or []
    bad = []
    for r in rows:
        slug = r.get('slug')
        pth = pages.get(slug)
        if not pth:
            bad.append('%s: page missing' % slug)
            continue
        h = read(pth)
        if r.get('inject'):
            if 'class="pcorr"' not in h:
                bad.append('%s: no visible correction line' % slug)
        else:
            marker = str(r.get('page_marker') or '')
            if marker and marker not in h:
                bad.append('%s: the line published with the fix is gone' % slug)
    corr_page = read(os.path.join(DIST, 'corrections', 'index.html'))
    for r in rows:
        if ('data-corr="%s"' % r.get('id')) not in corr_page:
            bad.append('%s: not in /corrections/' % r.get('slug'))
    base = load_json(BODIES).get('bodies') or {}
    silent = []
    new_base = {}
    for slug, pth in pages.items():
        h = read(pth)
        if '<p class="pnote">' not in h:
            continue
        bh = body_hash(h)
        new_base[slug] = bh
        old = base.get(slug)
        if old and old != bh and not any(r.get('slug') == slug for r in rows):
            silent.append(slug)
    if base and silent:
        bad.append('%d page(s) edited with no correction line: %s'
                   % (len(silent), ', '.join(sorted(silent)[:8])))
    if not bad and new_base:
        with open(BODIES, 'w', encoding='utf-8') as f:
            json.dump({'generated_at': datetime.datetime.now().astimezone().replace(microsecond=0).isoformat(),
                       'note': 'بصمة نص كل مادة — أساس كشف التعديل الصامت',
                       'bodies': new_base}, f, ensure_ascii=False)
        return [], 'baseline: %d page(s)' % len(new_base), False
    return bad, '', False


def check_privacy(p, pages):
    n = 0
    hosts = {}
    for base, _d, files in os.walk(DIST):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            for m in EXT_IMG.finditer(read(os.path.join(base, fn))):
                n += 1
                host = re.sub(r'^https?://([^/]+).*$', r'\1', m.group(1))
                hosts[host] = hosts.get(host, 0) + 1
    bad = []
    if n:
        bad.append('%d <img> from outside: %s' % (n, ', '.join('%s×%d' % kv for kv in sorted(hosts.items()))))
    priv = read(os.path.join(DIST, 'privacy', 'index.html'))
    missing = [s for s in SERVICES if s not in priv]
    if missing:
        bad.append('/privacy/ does not name: %s' % ', '.join(missing))
    return bad, '%d external <img>' % n, False


def check_live(p, pages):
    params = p.get('params') or {}
    limit = float(params.get('remove_from_nav_after_hours') or 48)
    a = age_h(load_json(os.path.join(ROOT, 'content/live.json')).get('updated'))
    if a is None:
        return ['live.json has no readable updated'], '', True
    live_dir = os.path.join(DIST, 'live')
    subs = [d for d in os.listdir(live_dir) if os.path.isdir(os.path.join(live_dir, d))] if os.path.isdir(live_dir) else []
    nav = 0
    for base, _d, files in os.walk(DIST):
        for fn in files:
            if fn.endswith('.html') and 'href="/live/"' in read(os.path.join(base, fn)):
                nav += 1
    if a > limit:
        bad = []
        if subs:
            bad.append('%d match page(s) still built' % len(subs))
        if nav:
            bad.append('nav still links /live/ on %d page(s)' % nav)
        if 'http-equiv="refresh"' not in read(os.path.join(live_dir, 'index.html')):
            bad.append('/live/ has no redirect')
        return bad, 'feed %.1fh old · section removed, 301 to /section/riyada/' % a, True
    if not subs:
        return ['feed is fresh (%.1fh) but the section was not built' % a], '', False
    return [], 'feed %.1fh old · section live' % a, False


def check_most_read(p, pages):
    params = p.get('params') or {}
    a = age_h(load_json(os.path.join(ROOT, 'content/editorial.json')).get('generated_at'))
    if a is None:
        return [], 'غير مقيس', True
    hard = float(params.get('report_after_hours') or 60)
    soft = float(params.get('max_age_hours') or 48)
    if a > hard:
        return [], 'curated list %.0fh old (report after %.0fh) — needs a fresh pick' % (a, hard), True
    if a > soft:
        return [], 'curated list %.0fh old (max %.0fh)' % (a, soft), True
    return [], 'curated list %.0fh old' % a, False


def check_prices(p, pages):
    params = p.get('params') or {}
    d = load_json(os.path.join(ROOT, 'content/prices-build.json'))
    a = age_h(d.get('ts') or d.get('generated_at'))
    if a is None:
        return [], 'غير مقيس', True
    lim = float(params.get('max_age_minutes') or 60) / 60.0
    if a > lim:
        return [], 'source %.1fh old (max %.1fh) — degrade to last known + its time' % (a, lim), True
    return [], 'source %.0fm old' % (a * 60), False


def check_prayer_weather(p, pages):
    home = read(os.path.join(DIST, 'index.html'))
    if 'تقدير' in home:
        return [], 'weather shown as «تقدير» (no live source) — honest banner', True
    if 'الطقس' in home:
        return [], 'weather block present', False
    return ['home has no weather block'], '', False


def check_standards(p, pages):
    h = read(os.path.join(DIST, 'standards', 'index.html'))
    rules = re.findall(r'<h2[^>]*>', h)
    bad = []
    if len(rules) < 10:
        bad.append('%d rule heading(s), expected 10' % len(rules))
    if 'لا وعد بلا فحص' not in h:
        bad.append('rule «لا وعد بلا فحص» is not on the page')
    if 'يدوي' not in h:
        bad.append('manual rules are not marked «يدوي: مين وإمتى»')
    return bad, '%d rule(s)' % len(rules), False


CHECKS = {
    'corrections-log': check_corrections,
    'privacy-no-external-hosts': check_privacy,
    'live-scores': check_live,
    'most-read': check_most_read,
    'prices-freshness': check_prices,
    'prayer-weather': check_prayer_weather,
    'standards-rules': check_standards,
}


def main():
    reg = load_json(REG)
    promises = reg.get('promises') or []
    try:
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import corrections_apply as _CA
        journal = {'rows': _CA.load_rows()}
    except Exception as _ce:
        print('corrections rows: SKIPPED merge (%r)' % (_ce,), file=sys.stderr)
        journal = load_json(os.path.join(ROOT, 'content/corrections-log.json'))
    pages = news_pages()
    failed = degraded = checked = 0
    for p in promises:
        pid = p.get('id')
        checked += 1
        fn = CHECKS.get(pid)
        if not fn:
            print('promise %s: FAIL — no check registered (a promise without a check is removed from the page)' % pid)
            failed += 1
            continue
        try:
            bad, note, deg = (fn(p, journal, pages) if pid == 'corrections-log' else fn(p, pages))
        except Exception as exc:
            bad, note, deg = ['check crashed: %r' % (exc,)], '', False
        if bad:
            if p.get('on_fail') == 'fail':
                failed += 1
                print('promise %s: FAIL — %s' % (pid, ' · '.join(bad)))
            else:
                degraded += 1
                print('promise %s: DEGRADED — %s' % (pid, ' · '.join(bad)))
        elif deg:
            degraded += 1
            print('promise %s: DEGRADED — %s' % (pid, note))
        else:
            print('promise %s: ok%s' % (pid, (' — ' + note) if note else ''))
    print('promises: %d checked · %d failed · %d degraded' % (checked, failed, degraded))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
