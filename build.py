try:
    exec(compile(open('17-build.py', encoding='utf-8').read(), '17-build.py', 'exec'))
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
