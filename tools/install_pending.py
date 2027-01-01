#!/usr/bin/env python3
"""يطبّق كل حِمل معلّق في content/payloads/ في تشغيل واحد.

- حِمل {"files": [...]}: يكتب الملفات (كاملة أو مقسّمة بـ part/of).
- حِمل {"merge_frames": [...]}: يدمج إطارات في assets/fallback/index.json.
- حِمل {"delete": [...]}: يحذف مسارات تحت content/payloads فقط (للتشذيب).
- لا يُحذف حِمل إلا إذا كُتبت كل ملفاته أو كانت مطابقة أصلًا.
- لا يُستبدل ملف بمحتوى حِمل أقدم منه في تاريخ الالتزامات.
- الحِمل الفاشل يبقى مكانه، والتقرير في content/install-report.json.
"""
import base64, glob, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAYLOADS = os.path.join(ROOT, 'content', 'payloads')
REPORT = os.path.join(ROOT, 'content', 'install-report.json')
STATE = os.path.join(ROOT, 'content', 'payload-state.json')
STALE_AFTER = 3   # حِمل فشل ٣ تشغيلات متتالية يتعلَّم «بايت» ويتوقف عن إعادة المحاولة
# (main 1/1 09:27) أي حِمل بيلمس ملف البناء يتوقف بعد أول فشل: نجاحه الغلط = تعطيل الموقع،
# ورفضه = صفر خسارة. اتطبّق على 17-build.py وrefresh.yml وأي ملف تحت .github/workflows/.
BUILD_FILES = ('17-build.py', '.github/workflows/')


def touches_build(d):
    try:
        for it in ((d or {}).get('files') or []):
            t = str((it or {}).get('path') or '').strip()
            if t in BUILD_FILES or t.startswith('.github/workflows/') or t.endswith('/refresh.yml'):
                return t
    except Exception:
        return ''
    return ''
INDEX = os.path.join(ROOT, 'assets', 'fallback', 'index.json')
CARDS = os.path.join(ROOT, 'content', 'source-photos.json')

# (main 31/12 12:26) الأجزاء كانت بتتجمّع جوّه الحمل الواحد بس، فحمل مقسوم على
# كذا كوميت كان بيقول «1 من 3» للأبد ويتعلّم بايت. دلوقتي بنلمّ أجزاء كل الحملات
# لنفس الهدف الأول، وبعدين نطبّق.
GLOBAL_PARTS = {}


def ctime(relpath):
    try:
        out = subprocess.run(['git', 'log', '-1', '--format=%ct', '--', relpath],
                             cwd=ROOT, capture_output=True, text=True, timeout=30)
        v = out.stdout.strip()
        return int(v) if v else None
    except Exception:
        return None


def merge_frames(entries):
    if not os.path.exists(INDEX):
        raise ValueError('index.json missing')
    base = json.load(open(INDEX, encoding='utf-8'))
    rows = base.get('frames') if isinstance(base, dict) else base
    if not isinstance(rows, list):
        raise ValueError('unexpected index shape')
    key = lambda r: (r.get('id') or r.get('file'))
    pos = {key(r): i for i, r in enumerate(rows)}
    n = 0
    for r in (entries or []):
        k = key(r)
        if not k:
            continue
        if k in pos:
            if rows[pos[k]] != r:
                rows[pos[k]] = r
                n += 1
        else:
            rows.append(r)
            pos[k] = len(rows) - 1
            n += 1
    if n:
        json.dump(base, open(INDEX, 'w', encoding='utf-8'), ensure_ascii=False)
    return n


def decode_files(files, gen=''):
    groups = {}
    for item in files:
        target = str(item.get('path') or '').strip()
        b64 = str(item.get('b64') or '').strip()
        if not target or not b64:
            raise ValueError('file entry missing path or data')
        if target.startswith('/') or '..' in target.split('/'):
            raise ValueError('refuse path %s' % target)
        part = int(item.get('part') or 1)
        of = int(item.get('of') or 1)
        g = groups.setdefault(target, {'of': of, 'parts': {}})
        g['parts'][part] = b64
    blobs = {}
    for target, g in groups.items():
        gp = GLOBAL_PARTS.get((target, gen)) or {}
        for _k, _v in (gp.get('parts') or {}).items():
            g['parts'].setdefault(_k, _v)
        of = max(int(g['of'] or 1), int(gp.get('of') or 1))
        have = sorted(g['parts'])
        if have != list(range(1, of + 1)):
            raise ValueError('waiting for parts of %s: %d of %d' % (target, len(have), of))
        blobs[target] = base64.b64decode(''.join(g['parts'][i] for i in have))
    return blobs


def is_shallow():
    """الشيك أوت depth=1 (install-files.yml)، وgit log -1 -- path بيرجع كوميت HEAD نفسه
    لكل ملف، فحارس «الحمل أقدم من الهدف» بيرفض أي استبدال لملف موجود — يعني صور الديسك
    عمرها ما بتوصل. الحماية الحقيقية هي مقارنة المحتوى فوق؛ الحارس الزمني يشتغل بس على
    تاريخ كامل."""
    try:
        out = subprocess.run(['git', 'rev-parse', '--is-shallow-repository'],
                             cwd=ROOT, capture_output=True, text=True, timeout=15)
        return out.stdout.strip() == 'true'
    except Exception:
        return False


def _gen_of(path, d):
    """الجيل: أجزاء الحمل الواحد بتتجمّع مع بعضها بس. خلط أجزاء من نسختين
    عمل ملف مركّب في بناء 12:32 (main 31/12 12:33) — الحارس ده يمنعه."""
    g = str((d or {}).get('gen') or '').strip()
    if g:
        return g
    return os.path.basename(path).rsplit('-p', 1)[0]


def merge_cards(entries):
    """حِمل {"merge_cards": [...]} (main 1/1 09:05): كل صف بيتدمج في cards.<slug>
    (image/file/thumb/caption/note). بيتعامل بالسلَغ، مش بيدوّر على صورة في صفحة.
    بيرجع عدد الصفوف، أو -1 لو الملف مش مقروء (ساعتها الحِمل يفضل ويتعاد)."""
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
            # (main 1/1 10:30) file=null مقصود: لما الكارت فريم محايد، وجود file بيخلّي
            # البناء يدوّر على assets/news/<slug>.jpg ويتخطى صورة الكارت. المفتاح
            # اللي جاي صريح بالقيمة null بيتشال من الكارت، مش بيتساب زي ما هو.
            if k in row and row.get(k) is None:
                rec.pop(k, None)
                continue
            v = str(row.get(k) or '').strip()
            if v:
                rec[k] = v
        if not str(rec.get('file') or '').strip() and not image.startswith('/assets/fallback/'):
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


def apply_payload(path):
    d = json.load(open(path, encoding='utf-8'))
    if not isinstance(d, dict):
        raise ValueError('payload is not an object')
    files = d.get('files') or []
    frames = d.get('merge_frames')

    cards = d.get('merge_cards')
    if not files and frames is None and cards is None:
        raise ValueError('payload has neither files nor merge_frames nor merge_cards')
    blobs = decode_files(files, _gen_of(path, d))
    ptime = ctime(os.path.relpath(path, ROOT))
    _shallow = is_shallow()
    written, already, stale = [], [], []
    for target, blob in blobs.items():
        dest = os.path.join(ROOT, target)
        if os.path.exists(dest) and open(dest, 'rb').read() == blob:
            already.append(target)
            continue
        ttime = ctime(target)
        # (main 31/12 12:22) في شيك أوت depth=1 كل ملف بيرجع وقت HEAD نفسه،
        # فـ«يساوي» معناه «مش معروف مين الأقدم» مش «الهدف أحدث». الحارس ما يرفضش
        # غير لما الهدف أحدث فعلاً — وإلا كل حمل على ملف موجود بيترفض للأبد.
        if (not _shallow) and ttime is not None and ptime is not None and ttime > ptime:
            stale.append(target)
            continue
        os.makedirs(os.path.dirname(dest) or '.', exist_ok=True)
        open(dest, 'wb').write(blob)
        written.append(target)
    if stale:
        raise ValueError('older payload refused for: %s' % ', '.join(stale))
    merged = 0
    if frames is not None:
        merged = merge_frames(frames)
    cm = 0
    if cards is not None:
        cm = merge_cards(cards)
        if cm < 0:
            raise ValueError('merge_cards could not read content/source-photos.json')
    # (main 1/1) حِمل واحد يقدر يمسح ويدمج مع بعض: الحِمل بيتمسح بعد التطبيق،
    # فمرحلة المسح اللي بعدها مش هتلاقيه — عشان كده المسح بيحصل هنا.
    if d.get('delete'):
        pruned = prune(d['delete'])
        print('pruned %d inside the payload' % len(pruned))
    return written, already, merged, cm


def move_files(entries):
    """نقل ملفات أُploaded بأسماء مرقّمة إلى أسمائها: from -> to تحت assets/fallback فقط."""
    done = []
    for e in entries or []:
        a = str((e or {}).get('from') or '').strip()
        b = str((e or {}).get('to') or '').strip()
        for p in (a, b):
            if not p.startswith('assets/fallback/') or '..' in p.split('/'):
                raise ValueError('refuse move path %s' % p)
        fa, fb = os.path.join(ROOT, a), os.path.join(ROOT, b)
        if not os.path.exists(fa):
            raise ValueError('missing source %s' % a)
        os.makedirs(os.path.dirname(fb) or '.', exist_ok=True)
        os.replace(fa, fb)
        done.append((a, b))
    return done


def prune(paths):
    done = []
    for p in paths or []:
        rel = str(p or '').strip()
        _ok = ((rel.startswith('content/payloads/') and rel.endswith('.json'))
               or (rel.startswith('assets/fallback/') and rel.endswith(('.jpg', '.json'))))
        if not _ok or '..' in rel.split('/'):
            raise ValueError('refuse delete %s' % rel)
        full = os.path.join(ROOT, rel)
        if os.path.exists(full):
            os.remove(full)
            done.append(rel)
    return done


def load_state():
    try:
        d = json.load(open(STATE, encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def main():
    paths = sorted(glob.glob(os.path.join(PAYLOADS, '*.json')))
    applied, skipped, failed, pruned = [], [], [], []
    pstate = load_state()
    stale_now = []
    for p in paths:
        try:
            _d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        for _it in (_d.get('files') or []):
            _t = str(_it.get('path') or '').strip()
            _b = str(_it.get('b64') or '').strip()
            if not _t or not _b:
                continue
            _key = (_t, _gen_of(p, _d))
            _g = GLOBAL_PARTS.setdefault(_key, {'of': 1, 'parts': {}})
            _g['of'] = max(int(_g['of'] or 1), int(_it.get('of') or 1))
            _g['parts'][int(_it.get('part') or 1)] = _b
    for p in paths:
        name = os.path.basename(p)
        if (pstate.get(name) or {}).get('stale'):
            # main 24/12 07:59: التخطي التلقائي لازم يصرخ. الرقم اللي بيخبّي مشكلة أسوأ من مفيش رقم.
            _sn = {'payload': name, 'fails': pstate[name].get('fails', 0),
                   'since': pstate[name].get('stale_since') or 'unknown',
                   'error': pstate[name].get('last_error', '')}
            stale_now.append(_sn)
            print('SKIPPED STALE %s: fails=%d, stale since %s - بيتخطى لحد ما حد يشيله بإيده'
                  % (name, _sn['fails'], _sn['since']))
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
            if (isinstance(d, dict) and d.get('delete') and not d.get('files')
                    and d.get('merge_frames') is None and d.get('merge_cards') is None):
                continue
            written, already, merged, cm = apply_payload(p)
        except Exception as exc:
            _e = str(exc)[:200]
            _n = int((pstate.get(name) or {}).get('fails', 0)) + 1
            _bt = touches_build(d)
            pstate[name] = {'fails': _n, 'last_error': _e, 'stale': _n >= STALE_AFTER or bool(_bt)}
            if _bt:
                pstate[name]['build_target'] = _bt
            if pstate[name]['stale']:
                pstate[name]['stale_since'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
            failed.append({'payload': name, 'error': _e, 'fails': _n,
                           'stale': pstate[name]['stale']})
            print('FAILED %s (%d/%d): %s' % (name, _n, STALE_AFTER, exc))
            if pstate[name]['stale']:
                if _bt:
                    print('STALE %s: بيلمس ملف بناء (%s) — اترفض بعد أول فشل، مش هيتعاد'
                          % (name, _bt))
                else:
                    print('STALE %s: توقف عن إعادة المحاولة بعد %d فشل، والملف باقٍ مكانه' % (name, _n))
            continue
        pstate.pop(name, None)
        os.remove(p)
        applied.append({'payload': name, 'files': written, 'already': already, 'frames': merged,
                        'cards': cm})
        print('applied %s (%d written, %d already, %d frames, %d cards)'
              % (name, len(written), len(already), merged, cm))

    for p in paths:
        name = os.path.basename(p)
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
            if not (isinstance(d, dict) and d.get('delete')):
                continue
            done = prune(d.get('delete'))
        except Exception as exc:
            failed.append({'payload': name, 'error': str(exc)[:200]})
            print('FAILED %s: %s' % (name, exc))
            continue
        os.remove(p)
        pruned.extend(done)
        print('pruned %d via %s' % (len(done), name))
    for p in paths:
        name = os.path.basename(p)
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
            if not (isinstance(d, dict) and d.get('move')):
                continue
            moved = move_files(d.get('move'))
        except Exception as exc:
            failed.append({'payload': name, 'error': str(exc)[:200]})
            print('FAILED %s: %s' % (name, exc))
            continue
        os.remove(p)
        pruned.extend(['%s -> %s' % ab for ab in moved])
        print('moved %d via %s' % (len(moved), name))
    left = sorted(os.path.basename(x) for x in glob.glob(os.path.join(PAYLOADS, '*.json')))
    stale_all = sorted(n for n, v in pstate.items() if (v or {}).get('stale'))
    json.dump({'applied': applied, 'failed': failed, 'pruned': pruned, 'pending_after': left,
               'stale': stale_all, 'stale_skipped': stale_now},
              open(REPORT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(pstate, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('applied %d, failed %d, pruned %d, pending after %d, stale %d'
          % (len(applied), len(failed), len(pruned), len(left), len(stale_all)))
    for _s in stale_now:
        print(' STALE payload skipped: %s (fails=%d, since %s)' % (_s['payload'], _s['fails'], _s['since']))
    for n in stale_all:
        print(' STALE payload waiting for a decision:', n)
    for n in left:
        print(' pending:', n)
    return 0


if __name__ == '__main__':
    sys.exit(main())
