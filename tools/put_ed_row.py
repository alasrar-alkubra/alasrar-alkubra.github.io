#!/usr/bin/env python3
"""يكتب صف إصدار أو صف تحديث في content/ed/ من غير أي كوميت فاضي (main 30/12 18:30).

السبب: صفحة الرفع على GitHub بترجع «نجح» وتعمل كوميت بصفر ملفات. الـAPI هنا
بيمشي بشرط: بنقرا الملف وبناخد الـsha بتاعه، وبنكتب بيه. لو الملف اتغيّر في نفس
اللحظة الـAPI بيرفض (409) فبنقرا تاني ونكتب — عمره ما بيكتب محتوى مطابق، وعمره
ما بيعمل كوميت بصفر ملفات.

بيتقبل شكلين:
  A) صف إصدار:  {"generated_at": "...", "entries": [ {section, slug, headline, body[], ...} ]}
  B) صف تحديث:  {"generated_at": "...", "updates": [ {slug, new_fact} ]}
     (ب) لازم اسم الملف يبدأ بـ desk- لأن البناء ما بيقراش updates من غيره
     (main 30/12 19:30).

الشروط اللي بيحققها قبل أي كتابة:
  1. المسار جوّه content/ed/ وبس، وينتهي بـ.json، ومن غير `..`.
  2. الـJSON سليم وبالشكل الصح، وبيطبع عدّاداته (entries/فقرات، أو updates).
  3. لو المحتوى مطابق للموجود: `no change` ومن غير أي كتابة.
  4. الكتابة بـsha الملف الحالي، ومع 409 بنقرا تاني ونكتب (٣ محاولات).
  5. بيطبع الـcommit.sha وعدد ملفات الكوميت، ولو صفر = فشل.
  6. للـupdates: السلَغ لازم يكون له صفحة منشورة، والـnew_fact فقرة كاملة،
     والـgenerated_at أحدث من وقت الصفحة.

بيتنده من .github/workflows/put-ed-row.yml.
"""
import base64
import datetime as dtm
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = 'https://api.github.com'
ATTEMPTS = 3
MIN_WORDS = 6
MIN_CHARS = 40


def api(method, url, token, body=None):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, method=method, data=data)
    req.add_header('Authorization', 'Bearer ' + token)
    req.add_header('Accept', 'application/vnd.github+json')
    req.add_header('X-GitHub-Api-Version', '2022-11-28')
    try:
        with urllib.request.urlopen(req, timeout=30) as f:
            raw = f.read().decode('utf-8')
            return f.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', 'replace')
        try:
            return e.code, json.loads(raw or '{}')
        except ValueError:
            return e.code, {'message': raw[:300]}
    except Exception as e:  # شبكة، مهلة، غيره
        return 0, {'message': str(e)}


def die(msg, code=1):
    print('put-ed-row: FAIL - ' + msg, file=sys.stderr)
    raise SystemExit(code)


def note(msg):
    print('put-ed-row: ' + msg)


def check_path(path):
    p = (path or '').strip()
    if not p.startswith('content/ed/'):
        die('المسار لازم يبدأ بـ content/ed/ — الوارد: %r' % p)
    if not p.endswith('.json'):
        die('المسار لازم ينتهي بـ .json — الوارد: %r' % p)
    if '..' in p.split('/') or p.startswith('/') or '//' in p or '\\' in p:
        die('المسار فيه مقاطع ممنوعة — الوارد: %r' % p)
    return p


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def iso(value, what):
    s = str(value or '').strip()
    if not s:
        die('%s فاضي — لازم وقت ISO' % what)
    try:
        return dtm.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        die('%s مش وقت ISO: %r' % (what, s))


def parse_payload(text):
    """يرجّع (payload, kind, numbers). kind = 'entries' أو 'updates'."""
    text = (text or '').strip()
    if not text:
        die('الـinput فاضي: لازم يوصل الصف JSON نفسه')
    try:
        row = json.loads(text)
    except ValueError as e:
        die('الـJSON مش سليم: %s' % e)
    if not isinstance(row, dict):
        die('الـJSON لازم يكون كائن {}')

    if isinstance(row.get('entries'), list) and row['entries']:
        paras = 0
        for i, e in enumerate(row['entries']):
            if not isinstance(e, dict):
                die('entries[%d] مش كائن' % i)
            for k in ('section', 'slug', 'headline'):
                if not isinstance(e.get(k), str) or not e[k].strip():
                    die('entries[%d] ناقصه %s' % (i, k))
            body = e.get('body')
            if not isinstance(body, list) or not body:
                die('entries[%d] ناقصه body (لستة فقرات)' % i)
            for j, para in enumerate(body):
                if not isinstance(para, str) or not para.strip():
                    die('entries[%d].body[%d] مش فقرة نصية' % (i, j))
            paras += len(body)
        return row, 'entries', 'entries=%d · paragraphs=%d' % (len(row['entries']), paras)

    if isinstance(row.get('updates'), list) and row['updates']:
        iso(row.get('generated_at'), 'generated_at')
        for i, u in enumerate(row['updates']):
            if not isinstance(u, dict):
                die('updates[%d] مش كائن' % i)
            slug = u.get('slug')
            fact = u.get('new_fact')
            if not isinstance(slug, str) or not slug.strip():
                die('updates[%d] ناقصه slug' % i)
            if '/' in slug or ' ' in slug.strip():
                die('updates[%d] السلَغ مش سلَغ: %r' % (i, slug))
            if not isinstance(fact, str) or not fact.strip():
                die('updates[%d] ناقصه new_fact' % i)
            words = len([w for w in re.split(r'\s+', fact.strip()) if w])
            if words < MIN_WORDS or len(fact.strip()) < MIN_CHARS:
                die('updates[%d] new_fact مش فقرة كاملة (%d كلمة · %d حرف، والحد الأدنى %d كلمة · %d حرف)'
                    % (i, words, len(fact.strip()), MIN_WORDS, MIN_CHARS))
        return row, 'updates', 'updates=%d' % len(row['updates'])

    die('الـJSON مش صف معروف: لازم {"entries": [...]} أو {"updates": [...]}')


def page_time(slug):
    """أحدث وقت على صفحة الخبر المنشورة (docs/news/<slug>/index.html). None = مقدرناش نقراه."""
    path = os.path.join('docs', 'news', slug, 'index.html')
    if not os.path.exists(path):
        return False, None
    try:
        h = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return True, None
    times = []
    for m in re.finditer(r'<time\b([^>]*)>', h):
        attrs = m.group(1)
        if 'jsclock' in attrs:
            continue
        dm = re.search(r'datetime="([^"]+)"', attrs)
        if not dm:
            continue
        try:
            times.append(dtm.datetime.fromisoformat(dm.group(1).replace('Z', '+00:00')))
        except ValueError:
            continue
    return True, (max(times) if times else None)


def check_updates(row, path):
    """شروط صف التحديث: اسم desk-، صفحة منشورة للسلَغ، والوقت أحدث من الصفحة."""
    base = os.path.basename(path)
    if not base.startswith('desk-'):
        die('ملف التحديثات لازم يبدأ اسمه بـ desk- (البناء ما بيقراش updates من غيره) — الوارد: %r' % base)
    gen = dtm.datetime.fromisoformat(str(row['generated_at']).replace('Z', '+00:00'))
    for i, u in enumerate(row['updates']):
        slug = u['slug'].strip()
        exists, ptime = page_time(slug)
        if not exists:
            die('updates[%d]: مفيش صفحة منشورة للسلَغ %r (docs/news/%s/index.html) — التحديث بيتطبّق على صفحة موجودة'
                % (i, slug, slug))
        if ptime is None:
            note('updates[%d]: وقت الصفحة مش مقروء — «أحدث من الصفحة» not measured' % i)
            continue
        if gen <= ptime:
            die('updates[%d]: generated_at (%s) مش أحدث من وقت الصفحة (%s) — البناء هيتخطاه'
                % (i, gen.isoformat(), ptime.isoformat()))
        note('updates[%d]: الصفحة %s · وقتها %s · التحديث %s' % (i, slug, ptime.isoformat(), gen.isoformat()))


def get_current(repo, path, token):
    st, j = api('GET', '%s/repos/%s/contents/%s?ref=main' % (API, repo, path), token)
    if st == 404:
        return None, None
    if st != 200:
        die('قراءة الملف الحالي فشلت (%s): %s' % (st, j.get('message')))
    try:
        content = base64.b64decode(j.get('content') or '').decode('utf-8')
    except Exception as e:
        die('مقدرتش أفكّ محتوى الملف الحالي: %s' % e)
    return content, j.get('sha')


def main():
    token = os.environ.get('GH_TOKEN') or ''
    repo = os.environ.get('GH_REPO') or ''
    if not token or not repo:
        die('GH_TOKEN/GH_REPO مش موجودين')
    path = check_path(os.environ.get('ROW_PATH'))
    row, kind, numbers = parse_payload(os.environ.get('ROW_JSON'))
    note('path=%s · kind=%s · %s' % (path, kind, numbers))
    if kind == 'updates':
        check_updates(row, path)

    payload = json.dumps(row, ensure_ascii=False, indent=2) + '\n'
    want = canonical(row)

    for attempt in range(1, ATTEMPTS + 1):
        current, sha = get_current(repo, path, token)
        if current is not None:
            try:
                have = canonical(json.loads(current))
            except ValueError:
                have = None
            if have == want:
                note('no change — الملف فيه نفس المحتوى بالظبط، مش هكتب حاجة')
                return 0
        if kind == 'updates':
            message = 'ed: تحديث %s (put-ed-row)' % row['updates'][0]['slug'][:60]
        else:
            message = 'ed: %s (put-ed-row)' % row['entries'][0]['headline'][:80]
        body = {
            'message': message,
            'content': base64.b64encode(payload.encode('utf-8')).decode('ascii'),
            'branch': 'main',
        }
        if sha:
            body['sha'] = sha
        st, j = api('PUT', '%s/repos/%s/contents/%s' % (API, repo, path), token, body)
        if st in (200, 201):
            commit = (j.get('commit') or {}).get('sha') or ''
            if not commit:
                die('الكتابة رجعت من غير commit.sha')
            st2, j2 = api('GET', '%s/repos/%s/commits/%s' % (API, repo, commit), token)
            files = j2.get('files') or []
            note('commit=%s · files=%d' % (commit, len(files)))
            for f in files:
                note('  %s %s +%d/-%d' % (f.get('filename'), f.get('status'),
                                          f.get('additions', 0), f.get('deletions', 0)))
            if len(files) == 0:
                die('الكوميت %s بصفر ملفات — ده بالظبط اللي الوركفلو ده موجود يمنعه' % commit)
            if kind == 'updates':
                note('الملف اتكتب. التطبيق على الصفحة بيحصل في البناء اللي بعده، '
                     'وbuild-notes بيقول «desk updates applied» و«desk update not shown».')
            note('OK')
            return 0
        if st in (409, 422):
            note('الملف اتغيّر في نفس اللحظة (%s)، محاولة %d/%d' % (st, attempt, ATTEMPTS))
            time.sleep(2 * attempt)
            continue
        die('الكتابة فشلت (%s): %s' % (st, j.get('message')))

    die('الملف فضل يتغيّر في كل المحاولات (%d)' % ATTEMPTS)


if __name__ == '__main__':
    raise SystemExit(main())
