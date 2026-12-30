#!/usr/bin/env python3
"""حارس الكوميتات الفاضية (main 30/12 16:49).

صفحة الرفع على GitHub أحيانًا «تنجح» وتعمل كوميت بصفر ملفات: الصفحة تعرض اسم
الملف، الزرار يشتغل، ترجع لصفحة الريبو — والكوميت `total: 0`. المحرر اكتشفها
بالصدفة لما الملف طلع ٤٠٤ من raw.

الفحص: عدد الملفات اللي الكوميت غيّرها فعلًا. صفر = أحمر، والرقم بيطبع دايمًا.

  commit guard: HEAD <sha> changed <N> file(s) · empty commits in the last <M>: <K>

يشتغل على أي شيك أوت فيه الأب (depth 2 يكفي). لو الأب مش موجود بيقول كده
وبيطبع `unknown` بدل ما يعدّي بصمت.
"""
import os
import subprocess
import sys

WINDOW = 30


def git(*args):
    try:
        out = subprocess.run(('git',) + args, capture_output=True, text=True,
                             timeout=60, cwd=os.environ.get('GIT_DIR_ROOT') or None)
        return out.stdout.strip() if out.returncode == 0 else ''
    except Exception:
        return ''


def head_files():
    """عدد الملفات اللي HEAD غيّرها. None = مقدرناش نعرف (الأب مش موجود)."""
    if git('rev-parse', 'HEAD^') == '':
        # الشيك أوت depth 1: نجيب الأب بالشجرة بس، من غير بلوبات (docs ضخم).
        git('fetch', '--depth=2', '--filter=blob:none', '--quiet', 'origin', 'HEAD')
    if git('rev-parse', 'HEAD^') == '':
        return None
    files = git('diff-tree', '--no-commit-id', '--name-only', '-r', 'HEAD')
    return len([x for x in files.splitlines() if x.strip()])


def empty_in_window():
    """عدد الكوميتات الفاضية في آخر WINDOW كوميت (مقارنة شجرة الكوميت بشجرة أبيه)."""
    log = git('log', '-n', str(WINDOW + 1), '--format=%H %T %P')
    if not log:
        return None, 0
    tree, rows = {}, []
    for line in log.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        tree[parts[0]] = parts[1]
        rows.append((parts[0], parts[1], parts[2:]))
    empty = [h for h, t, parents in rows if parents and tree.get(parents[0]) == t]
    return empty, len(rows) - 1


def main():
    head = git('rev-parse', '--short=10', 'HEAD') or 'unknown'
    n = head_files()
    empty, seen = empty_in_window()
    if n is None:
        print('commit guard: HEAD %s changed unknown file(s) · no parent in this checkout '
              '(fetch depth 2+ to measure)' % head)
        print('commit guard: not measured - the checkout is too shallow', file=sys.stderr)
        return 0
    line = 'commit guard: HEAD %s changed %d file(s) · empty commits in the last %d: %d' % (
        head, n, seen or 0, len(empty or []))
    print(line)
    if n == 0:
        print('commit guard: FAIL - the newest commit changed nothing. '
              'A write that reports success but carries 0 files lost its work silently '
              '(main 30/12 16:49).', file=sys.stderr)
        if empty:
            print('commit guard: empty commits in the window: %s'
                  % ' · '.join(h[:10] for h in empty), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
