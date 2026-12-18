# الصفحة الأولى الجديدة (main 18 Dec 20:35): تُركَّب في طبقة العرض قبل تنفيذ البناء.
import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'gen'))
try:
    import render as _R
    import front as _F
    _F.install(_R)
except Exception as _exc:
    _sys.stderr.write('front page install skipped: %r\n' % (_exc,))

# قسم واحد لكل خبر (main 18/12 21:30): صفّان لخبر واحد في قسمين كانا يضعانه في
# القسمين معًا. آخر صف تحريري هو صاحب القسم، والقسم الآخر يسقط ويُسجَّل في اللوج.
# الرقعة تُطبَّق على نصّ 17-build.py وقت التشغيل، ولا توقف البناء لو تغيّر مكانها.
_DEDUP_OLD = ("    sections = {}\n"
              "    for it in shown:\n"
              "        sections.setdefault(it['section'], []).append(it)\n")
_DEDUP_NEW = ("    sections = {}\n"
              "    _last_by_slug = {}\n"
              "    for _n, it in enumerate(shown):\n"
              "        _last_by_slug[it.get('slug') or ''] = _n\n"
              "    _dup_skipped = []\n"
              "    for _n, it in enumerate(shown):\n"
              "        if _last_by_slug.get(it.get('slug') or '') != _n:\n"
              "            _dup_skipped.append('%s (%s)' % (it.get('slug'), it.get('section')))\n"
              "            continue\n"
              "        sections.setdefault(it['section'], []).append(it)\n"
              "    if _dup_skipped:\n"
              "        print('one section per story: skipped %d duplicate row(s): %s'\n"
              "              % (len(_dup_skipped), ', '.join(_dup_skipped)), file=sys.stderr)\n"
              "    globals()['_DEDUP_SKIPPED'] = _dup_skipped\n")
_src = open('17-build.py', encoding='utf-8').read()
# كارت بلا صورة كان يخرج من كل قوائم الواجهة (main 18/12 22:18): الصف الجديد ياخد
# صورة عامة قبل فلتر «صورة حقيقية»، بدل ما يختفي من قسمه ومن الرئيسية.
_FILL_OLD = "    _nophoto = [it.get('slug') or '' for it in items if not _real_photo(it)]\n"
_FILL_NEW = ("    _gused = set()\n"
             "    _filled = 0\n"
             "    for _it in items + older:\n"
             "        if _real_photo(_it):\n"
             "            continue\n"
             "        try:\n"
             "            _gf = generic_photo(_gused, _it)\n"
             "        except Exception:\n"
             "            _gf = None\n"
             "        if not _gf:\n"
             "            continue\n"
             "        _gused.add(_gf['id'])\n"
             "        _it['image'] = '/assets/fallback/' + os.path.basename(_gf['file'])\n"
             "        _it['img_local'] = True\n"
             "        _it['img_illustrative'] = False\n"
             "        _it['img_caption'] = _it.get('img_caption') or 'صورة تعبيرية'\n"
             "        _filled += 1\n"
             "    if _filled:\n"
             "        print('cards without a photo given a generic one: %d' % _filled, file=sys.stderr)\n"
             + _FILL_OLD)
if _FILL_OLD in _src:
    _src = _src.replace(_FILL_OLD, _FILL_NEW, 1)
    _FILL_APPLIED = True
    _sys.stderr.write('generic-photo patch: applied\n')
else:
    _FILL_APPLIED = False
    _sys.stderr.write('generic-photo patch: anchor missing, skipped\n')
_PATCH_APPLIED = _DEDUP_OLD in _src
if _DEDUP_OLD in _src:
    _src = _src.replace(_DEDUP_OLD, _DEDUP_NEW, 1)
    _sys.stderr.write('one-section patch: applied\n')
else:
    _sys.stderr.write('one-section patch: anchor missing, skipped\n')
try:
    exec(compile(_src, '17-build.py', 'exec'))
finally:
    import os as _os
    # فهرس خرائط في مسار إضافي (main 18/12 20:44): جوجل مش قادر يجيب /sitemap.xml من
    # Search Console، فمسار جديد بيكسر الحلقة. /sitemap.xml نفسه مايتغيّرش.
    _BASE = 'https://alasrar-alkubra.github.io'
    if _os.path.isdir('docs'):
        with open(_os.path.join('docs', 'sitemap_index.xml'), 'w', encoding='utf-8') as _f:
            _f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                     '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                     '  <sitemap>\n'
                     '    <loc>' + _BASE + '/sitemap.xml</loc>\n'
                     '  </sitemap>\n'
                     '</sitemapindex>\n')
        _r = _os.path.join('docs', 'robots.txt')
        if _os.path.exists(_r):
            _t = open(_r, encoding='utf-8').read()
            if 'sitemap_index.xml' not in _t:
                _line = 'Sitemap: ' + _BASE + '/sitemap_index.xml\n'
                _t = _t.replace('\nSitemap:', '\n' + _line + 'Sitemap:')
                open(_r, 'w', encoding='utf-8').write(_t)
    # حالة الرقعة: تُكتب بعد البناء (تنظيف docs في أوله يمحو أي ملف قبله)
    try:
        import json as _j3, os as _o3
        _g3 = globals()
        if _o3.path.isdir('docs'):
            _st3 = {'one_section': {'applied': bool(_g3.get('_PATCH_APPLIED')),
                                    'skipped': _g3.get('_DEDUP_SKIPPED') or []},
                    'generic_photo': {'applied': bool(_g3.get('_FILL_APPLIED'))}}
            _j3.dump(_st3, open(_o3.path.join('docs', 'patch-state.json'), 'w', encoding='utf-8'),
                     ensure_ascii=False)
    except Exception as _pe3:
        _sys.stderr.write('patch state not written: %r\n' % (_pe3,))
