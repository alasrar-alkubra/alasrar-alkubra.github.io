#!/usr/bin/env python3
"""يدمج كل ملفات الطبعة المعلّقة في content/editorial.json في تشغيل واحد.

- يبدأ من لا شيء: الطبعة الناتجة هي اتحاد الملفات المعلّقة وحدها، فلا تبقى صفوف قديمة معلّقة.
- الملفات تُقرأ وتُتحقق أولًا؛ الملف الذي يفشل يبقى مكانه ويُسجّل في content/edswap-report.json.
- لا يُحذف إلا ملف دخلت صفوفه في الطبعة فعلًا.
- ترتيب الدمج بزمن التوليد ثم باسم الملف: الأحدث يحل محل الأقدم في الخانة نفسها.
"""
import glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENT = os.path.join(ROOT, 'content')
EDIT = os.path.join(CONTENT, 'editorial.json')
REPORT = os.path.join(CONTENT, 'edswap-report.json')


def read_edition(path):
    d = json.load(open(path, encoding='utf-8'))
    entries = d.get('entries') if isinstance(d, dict) else d
    if not isinstance(entries, list) or not entries:
        raise ValueError('no entries')
    gen = str(d.get('generated_at') or '') if isinstance(d, dict) else ''
    return entries, gen


def main():
    paths = sorted(glob.glob(os.path.join(CONTENT, '*-editorial-new.json')))
    legacy = os.path.join(CONTENT, 'editorial-new.json')
    if os.path.exists(legacy):
        paths.append(legacy)
    if not paths:
        print('no pending edition files')
        return 0

    good, failed = [], []
    for p in paths:
        try:
            entries, gen = read_edition(p)
            good.append((gen, os.path.basename(p), p, entries))
        except Exception as exc:
            failed.append({'file': os.path.basename(p), 'error': str(exc)[:200]})
            print('FAILED %s: %s' % (os.path.basename(p), exc))
    if not good:
        print('nothing applied; %d file(s) left in place' % len(failed))
        json.dump({'applied': [], 'failed': failed, 'entries': None},
                  open(REPORT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        return 0

    good.sort(key=lambda x: (x[0], x[1]))
    rows, pos, gens = [], {}, []
    for gen, name, path, entries in good:
        for row in entries:
            if not isinstance(row, dict):
                continue
            slug = str(row.get('slug') or '').strip()
            if slug and slug in pos:
                rows[pos[slug]] = row
            else:
                if slug:
                    pos[slug] = len(rows)
                rows.append(row)
        if gen:
            gens.append(gen)
        print('queued %s (%d entries)' % (name, len(entries)))

    out = {'generated_at': max(gens) if gens else '', 'entries': rows}
    tmp = EDIT + '.tmp'
    json.dump(out, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, EDIT)
    for gen, name, path, entries in good:
        os.remove(path)
    json.dump({'applied': [g[1] for g in good], 'failed': failed,
               'entries': len(rows), 'generated_at': out['generated_at']},
              open(REPORT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('applied %d file(s), failed %d, entries now %d' % (len(good), len(failed), len(rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
