"""صفحة /match/ — جدول المباريات من content/fixtures.json (main 30/12 09:29).

الشكل المطلوب:
- عربي RTL، مباريات النهاردة فوق، نتايج امبارح بعدها، وباقي الأسبوع يوم بيوم.
- أعمدة: الوقت / البطولة / المباراة / النتيجة / الملعب / القناة.
- التوقيت بتوقيت القاهرة، وخانة القناة الفاضية تفضل فاضية (ممنوع «لم يُعلن»).
- مفيش صفوف مخترعة: كل حاجة من الملف، ولو الملف مش موجود الصفحة ماتتكتبش.
"""
import datetime
import json
import os

CSS = """<style>
.mwrap{max-width:1000px;margin:0 auto;padding:0 14px}
.mhead{margin:18px 0 6px}
.mhead h1{font-size:26px;margin:0 0 6px}
.mhead p{color:#666;margin:0;font-size:14px}
.mday{margin:22px 0 6px;font-size:18px;font-weight:700;display:flex;align-items:center;gap:8px}
.mday .mdate{font-size:13px;color:#777;font-weight:400}
.mt{width:100%;border-collapse:collapse;font-size:14px;background:#fff;border-radius:10px;overflow:hidden}
.mt thead th{background:#f4f4f6;color:#444;font-weight:600;padding:8px 6px;font-size:13px;text-align:right}
.mt td{padding:9px 6px;border-top:1px solid #eee;vertical-align:middle}
.mt tr:first-child td{border-top:0}
.mt .mtm{font-weight:700;white-space:nowrap;direction:ltr;text-align:right}
.mt .mcmp{color:#555;font-size:13px}
.mt .mmt{font-weight:600}
.mt .msc{font-weight:700;white-space:nowrap;direction:ltr;text-align:center;color:#111}
.mt .msc.live{color:#c0392b}
.mt .mven{color:#666;font-size:13px}
.mt .mch{font-size:13px}
.mt .mst{font-size:12px;color:#888;font-weight:400;display:block}
@media(max-width:640px){.mt .mven{display:none}.mt .mcmp{display:none}}
</style>"""


def _load(ROOT):
    p = os.path.join(ROOT, 'content', 'fixtures.json')
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def _d(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


_AR_DAYS = ('الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد')
_AR_MONTHS = ('يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو',
              'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر')


def _day_label(d):
    return '%s %d %s' % (_AR_DAYS[d.weekday()], d.day, _AR_MONTHS[d.month - 1])


def _esc(s):
    return (str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def _score_cell(m):
    st = str(m.get('status') or '')
    sc = m.get('score') or {}
    h, a = sc.get('home'), sc.get('away')
    if h is None or a is None:
        return '<td class="msc"></td>'
    txt = '%s - %s' % (h, a)
    cls = 'msc live' if st == 'live' else 'msc'
    note = ''
    if st == 'live' and m.get('status_text'):
        note = '<span class="mst">%s</span>' % _esc(m.get('status_text'))
    return '<td class="%s">%s%s</td>' % (cls, txt, note)


def _row(m):
    # خانة القناة الفاضية تفضل فاضية — ممنوع «لم يُعلن» (main 30/12 09:29)
    ch = str(m.get('channel') or '').strip()
    return ('<tr><td class="mtm">%s</td><td class="mcmp">%s</td>'
            '<td class="mmt">%s × %s</td>%s'
            '<td class="mven">%s</td><td class="mch">%s</td></tr>'
            % (_esc(m.get('time_cairo') or ''), _esc(m.get('competition') or ''),
               _esc(m.get('home') or ''), _esc(m.get('away') or ''),
               _score_cell(m), _esc(m.get('venue') or ''), _esc(ch)))


def _table(rows):
    head = ('<table class="mt"><thead><tr><th>الوقت</th><th>البطولة</th><th>المباراة</th>'
            '<th>النتيجة</th><th>الملعب</th><th>القناة</th></tr></thead><tbody>')
    return head + ''.join(_row(m) for m in rows) + '</tbody></table>'


def build_html(matches, now):
    today = now.date()
    yesterday = today - datetime.timedelta(days=1)
    by_day = {}
    for m in matches:
        d = _d(m.get('date') or m.get('kickoff'))
        if d is None:
            continue
        by_day.setdefault(d, []).append(m)
    for d in by_day:
        by_day[d].sort(key=lambda m: (str(m.get('kickoff') or ''), str(m.get('time_cairo') or '')))

    out = ['<div class="mwrap">']
    out.append('<div class="mhead"><h1>جدول المباريات</h1>'
               '<p>مواعيد المباريات ونتايجها بتوقيت القاهرة. القناة الناقلة تظهر لما تكون معلنة، '
               'وسيبناها فاضية لما مش معروفة.</p></div>')

    def section(d, title):
        rows = by_day.get(d) or []
        if not rows:
            return
        out.append('<div class="mday">%s <span class="mdate">%s</span></div>'
                   % (title, _day_label(d)))
        out.append(_table(rows))

    section(today, 'مباريات النهاردة')
    section(yesterday, 'نتايج امبارح')
    for d in sorted(by_day):
        if d in (today, yesterday):
            continue
        if d < yesterday:
            continue
        section(d, _AR_DAYS[d.weekday()])
    out.append('</div>')
    return CSS + ''.join(out)


def write_match(write, R, NOW, ROOT, sections):
    data = _load(ROOT)
    matches = data.get('matches') or []
    body = build_html(matches, NOW)
    # النسخة اللي المتصفح بيقراها بتتكتب من نفس الملف، فمفيش نسختين بيختلفوا
    # (main 30/12 09:29: assets/fixtures.json لازم يفضل متزامن).
    try:
        write('assets/fixtures.json', json.dumps(data, ensure_ascii=False, indent=1))
    except Exception as _exc:
        print('fixtures mirror write failed: %r' % (_exc,), file=__import__('sys').stderr)
    write('match/index.html', R.page(
        'جدول المباريات — مواعيد ونتايج بتوقيت القاهرة',
        'مواعيد المباريات ونتايجها بتوقيت القاهرة: الدوري المصري وبطولات العالم، يوم بيوم.',
        '/match/', body, NOW, sections, 'match'))
    print('match page: %d match(es) from content/fixtures.json' % len(matches), file=__import__('sys').stderr)
