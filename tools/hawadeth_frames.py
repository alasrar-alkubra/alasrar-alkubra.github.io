# -*- coding: utf-8 -*-
"""صفر فريم على خبر فيه موت — بالخبر نفسه، مش بالقسم (main 1/1 13:44).

خبر حادث أو وفاة مش بياخد فريم — لا من جدول قسمه، ولا من المجموعة الافتراضية.
الفحص اللي كشف المشكلة: ٤٧ صفحة حوادث شايلة فريم، أغلبها `infra-road-2` و
`infra-bridge-2` و`city-traffic` — صورة طريق أو جسر على خبر وفاة.

(main 1/1 13:44) القاعدة اتغيّرت من القسم للخبر: الحوادث مش كلها موت. سرقة
أو ضبط أو حبس في «حوادث» بياخد فريمه زي أي خبر، والموت بيمنع الفريم في أي قسم.
نفس الكلمات اللي البناء بيحكم بيها (23 كلمة، والعنوان والمقدمة بس)، والكلمتين
اللي بيتلبّسوا بكلمة تانية (موت/توفي) بيتقروا كلمة كاملة.

القاعدة: صفحة فيها موت وفيجيرتها `/assets/fallback/` → الفيجيرة بتتشال،
والعداد بيطبع السطر ومعاه الكلمة اللي شغّلت القاعدة.
"""
import os
import re
import sys

FIG = re.compile(r'<figure class="pfig">[\s\S]*?</figure>')
IMG = re.compile(r'<img\b[^>]*?src="([^"]+)"')
SEC = re.compile(r'class="pmore pmore--sec" href="/section/([a-z]+)/"')
HW = ('hawadeth',)
DEATH = ('قتل', 'مقتل', 'قتيل', 'قتلى', 'جثة', 'جثث', 'جثمان', 'جثامين', 'وفاة',
          'وفيات', 'توفيت', 'مصرع', 'حريق', 'حرائق', 'غرق', 'انتحار', 'ضحايا', 'دموي',
          'صعق', 'مفقود', 'مفقودين', 'فقدنا', 'انتشال')
# موت/توفي كلمة كاملة: «موتوسيكل» و«توفير» مش موت (main 1/1 13:46)
DEATH_RE = re.compile(r'(?<![ء-ي])ال?(?:موت|توفي)(?![ء-ي])')


def page_section(html):
    m = SEC.search(html)
    return m.group(1) if m else ''


def is_death(html):
    """الوفاة من عنوان الخبر أو أول فقرة منه — مش من أي كلمة في الصفحة.

    (تصحيح 28/12 15:34) أول نسخة كانت بتقرا الصفحة كلها، فشالت فريم ٢٥٥ صفحة
    مالهاش علاقة: خبر ترامب وزيلينسكي والبنك المركزي والزمالك، لمجرد إن كلمة
    «وفاة» موجودة في لينك جانبي. العيّنة قالت ٣ من ٢٤ بس عنوانهم فيه وفاة.
    """
    parts = []
    m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', html)
    if m:
        parts.append(m.group(1))
    # أول فقرة من المتن بس — أول نسخة خدت ١٢٠٠ حرف بعد الـdiv فشالت كلام
    # الـaside اللي جنبه (28/12 15:34).
    p = re.search(r'<div class="pbody"[^>]*>[\s\S]{0,200}?<p[^>]*>([\s\S]{0,500}?)</p>', html) or \
        re.search(r'<p[^>]*>([\s\S]{0,500}?)</p>', html)
    if p:
        parts.append(p.group(1))
    text = re.sub(r'<[^>]+>', ' ', ' '.join(parts))
    for _w in DEATH:
        if _w in text:
            return _w
    _m = DEATH_RE.search(text)
    return _m.group(0) if _m else ''


def run(root='.', verbose=False):
    pages = figs = 0
    base = os.path.join(root, 'docs', 'news')
    if not os.path.isdir(base):
        return 0, 0
    for name in sorted(os.listdir(base)):
        p = os.path.join(base, name, 'index.html')
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding='utf-8', errors='replace') as fh:
                html = fh.read()
        except Exception:
            continue
        if 'class="pfig"' not in html:
            continue
        _dw = is_death(html)
        if not _dw:
            continue
        out = html
        n = 0
        for fig in FIG.findall(html):
            mi = IMG.search(fig)
            if not mi or '/assets/fallback/' not in mi.group(1):
                continue
            out = out.replace(fig, '', 1)
            n += 1
        if n and out != html:
            try:
                with open(p, 'w', encoding='utf-8') as fh:
                    fh.write(out)
                pages += 1
                figs += n
                print('death frame removed: %s (%s)' % (name, _dw))
            except Exception as exc:
                print('hawadeth write failed: %s %r' % (p, exc), file=sys.stderr)
    return pages, figs


if __name__ == '__main__':
    _root = sys.argv[1] if len(sys.argv) > 1 else '.'
    p, f = run(_root, verbose='-v' in sys.argv)
    print('hawadeth frames: %d page(s), %d figure(s) removed' % (p, f))
