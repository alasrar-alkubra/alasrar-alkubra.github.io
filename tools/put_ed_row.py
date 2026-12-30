#!/usr/bin/env python3
"""يكتب صف إصدار في content/ed/ من غير أي كوميت فاضي (main 30/12 18:30).

السبب: صفحة الرفع على GitHub بترجع «نجح» وتعمل كوميت بصفر ملفات. الـAPI هنا
بيمشي بشرط: بنقرا الملف وبناخد الـsha بتاعه، وبنكتب بيه. لو الملف اتغيّر في نفس
اللحظة الـAPI بيرفض (409) فبنقرا تاني ونكتب — عمره ما بيكتب محتوى مطابق، وعمره
ما بيعمل كوميت بصفر ملفات.

الشروط اللي بيحققها قبل أي كتابة:
  1. المسار جوّه content/ed/ وبس، وينتهي بـ.json، ومن غير `..`.
  2. الـJSON سليم، وفيه entries، وكل entry فيها body، وبيطبع عدد الفقرات.
  3. لو المحتوى مطابق للموجود: `no change` ومن غير أي كتابة.
  4. الكتابة بـsha الملف الحالي، ومع 409 بنقرا تاني ونكتب (٣ محاولات).
  5. بيطبع الـcommit.sha وعدد ملفات الكوميت، ولو صفر = فشل.

بيتنده من .github/workflows/put-ed-row.yml.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = 'https://api.github.com'
ATTEMPTS = 3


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


def parse_row(text):
    text = (text or '').strip()
    if not text:
        die('الـinput فاضي: لازم يوصل الصف JSON نفسه')
    try:
        row = json.loads(text)
    except ValueError as e:
        die('الـJSON مش سليم: %s' % e)
    if not isinstance(row, dict) or not isinstance(row.get('entries'), list) or not row['entries']:
        die('الـJSON مش صف إصدار: لازم {"entries": [...]} وفيه صف واحد على الأقل')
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
    return row, paras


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
    row, paras = parse_row(os.environ.get('ROW_JSON'))
    print('put-ed-row: path=%s · entries=%d · paragraphs=%d' % (path, len(row['entries']), paras))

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
                print('put-ed-row: no change — الملف فيه نفس المحتوى بالظبط، مش هكتب حاجة')
                return 0
        body = {
            'message': 'ed: %s (put-ed-row)' % row['entries'][0]['headline'][:80],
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
            print('put-ed-row: commit=%s · files=%d' % (commit, len(files)))
            for f in files:
                print('put-ed-row:   %s %s +%d/-%d' % (f.get('filename'), f.get('status'),
                                                      f.get('additions', 0), f.get('deletions', 0)))
            if len(files) == 0:
                die('الكوميت %s بصفر ملفات — ده بالظبط اللي الوركفلو ده موجود يمنعه' % commit)
            print('put-ed-row: OK')
            return 0
        if st in (409, 422):
            print('put-ed-row: الملف اتغيّر في نفس اللحظة (%s)، محاولة %d/%d'
                  % (st, attempt, ATTEMPTS), file=sys.stderr)
            time.sleep(2 * attempt)
            continue
        die('الكتابة فشلت (%s): %s' % (st, j.get('message')))

    die('الملف فضل يتغيّر في كل المحاولات (%d)' % ATTEMPTS)


if __name__ == '__main__':
    raise SystemExit(main())
