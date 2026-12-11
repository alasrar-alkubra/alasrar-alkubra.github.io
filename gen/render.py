"""طبقة العرض: توليد صفحات HTML ثابتة، بلا أي مكتبة واجهة."""
import html, datetime
from data import ar, clock, day, rel, iso, YT_URL

e = html.escape

SITE = {
    'name': 'الأسرار الكبرى',
    'agency': 'وكالة الأسرار الكبرى للأنباء',
    'base': 'https://alasrar-alkubra.surge.sh',
    'desc': 'وكالة أنباء عربية مستقلة: موجز أخبار على مدار اليوم، كل مادة بمصدرها ووقتها.',
    'lockup': False,
}

NAV = [('misr', 'مصر'), ('mohafazat', 'محافظات'), ('hawadeth', 'حوادث'), ('fan', 'فن'),
       ('arabi', 'عربي'), ('alami', 'عالمي'), ('iqtisad', 'اقتصاد'),
       ('siyasa', 'سياسة'), ('riyada', 'رياضة'), ('teknologia', 'تكنولوجيا'),
       ('sihha', 'صحة'), ('tarikh', 'تاريخ وجغرافيا'), ('akhbar', 'أحدث الأخبار')]

SECNAME = dict(NAV)
FOOT = [('/about/', 'عن الوكالة'), ('/standards/', 'المعايير التحريرية'),
        ('/corrections/', 'التصحيحات'), ('/contact/', 'تواصل'), ('/feed.xml', 'RSS')]


def head(title, desc, path, now, jsonld='', og_type='website', og_image='/assets/og-final.png', noindex=False):
    url = SITE['base'] + path
    return f'''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="{'noindex,follow' if noindex else 'index,follow,max-image-preview:large'}">
<meta name="theme-color" content="#101a24">
<meta name="google-site-verification" content="0hkgHW2U-4UDAMydFBv7EQY33fE8A_V983Rgm9ou1M4">
<link rel="icon" href="/assets/13-favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/assets/14-favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/assets/15-favicon-16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/assets/17-apple-touch-icon.png">
<link rel="manifest" href="/assets/manifest.webmanifest">
<meta name="application-name" content="{e(SITE['agency'])}">
<meta name="apple-mobile-web-app-title" content="{e(SITE['name'])}">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{e(SITE['agency'])}">
<meta property="og:locale" content="ar_EG">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE['base']}{og_image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{SITE['base']}{og_image}">
<link rel="alternate" type="application/rss+xml" title="{e(SITE['agency'])}" href="{SITE['base']}/feed.xml">
<link rel="preload" href="/assets/fonts/plex400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/kufi700.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css">
{jsonld}
</head>
<body>
<a class="sr" href="#main">تجاوز إلى المحتوى</a>
<header class="mast{" lockup" if SITE.get("lockup") else ""}">
  <div class="wrap mast-in">
    <a class="brand" href="/">
      <img src="/assets/11-wordmark.svg" alt="{e(SITE['agency'])}" height="80" width="240">
      <span class="brand-txt"><span class="brand-name">{e(SITE['name'])}</span></span>
    </a>
    <div class="mast-tag">كل خبر بمصدره ووقته</div>
    <div class="mast-meta"><span class="lbl">آخر خبر</span> <span class="now">{clock(SITE.get('newest', now))}</span><span class="dot">·</span><span class="lbl">تحديث الصفحة {clock(SITE.get('last_change', now))}</span><span class="dot">·</span>{day(now)}</div>
  </div>
  <div class="wrap"><div class="mast-rule"></div></div>
</header>
'''


def nav(active, sections):
    out = ['<nav class="secs" aria-label="الأقسام"><div class="wrap secs-in">']
    out.append('<a class="live" href="/urgent/"%s>عاجل</a>' % (' aria-current="page"' if active == 'urgent' else ''))
    for slug, name in NAV:
        cur = ' aria-current="page"' if active == slug else ''
        out.append(f'<a href="/section/{slug}/"{cur}>{e(name)}</a>')
    out.append('</div></nav>')
    return ''.join(out)


def foot(now):
    links = ''.join(f'<a href="{h}">{e(t)}</a>' for h, t in FOOT)
    return f'''<footer class="site"><div class="wrap">
<div class="fgrid">
  <div class="fbrand"><img src="/assets/11-wordmark.svg" alt="" height="24" width="68"><b>{e(SITE['agency'])}</b></div>
  <nav aria-label="روابط">{links}</nav>
</div>
<div class="fine">{e(SITE['agency'])} — أخبار بمصدرها ووقتها. تُبنى هذه الصفحة آليًا من مصادرها، ووقت آخر تحديث مذكور أعلى الصفحة. كل مادة تحمل رابط مصدرها الأصلي، والحقوق لأصحابها. <span dir="ltr">© {ar(now.year)}</span></div>
</div></footer>
<script src="/assets/app.js" defer></script>
</body></html>'''


def meta_line(it, now, fresh=False):
    age = now - it['dt']
    bits = [f'<time datetime="{iso(it["dt"])}">{clock(it["dt"])}</time>']
    if it['kind'] == 'video':
        bits.append('<span class="chip video">فيديو</span>')
    srcs = it.get('src_all') or [{'name': it['source_name'], 'url': it['source_url']}]
    if len(srcs) > 1:
        bits.append('<span class="src">المصادر: ' + '، '.join(e(x['name']) for x in srcs[:3]) + '</span>')
    else:
        bits.append(f'<span class="src">{e(it["source_name"])}</span>')
    if age < datetime.timedelta(hours=1):
        bits.append(f'<span class="dot">·</span><span>{rel(it["dt"], now)}</span>')
    bits.append(f'<span class="dot">·</span><span>{e(SECNAME[it["section"]])}</span>')
    bits = [b for b in bits if b and b.strip() and 'dot' not in b or b.strip() == '']
    # لا فواصل معلّقة: نقطة لا يتبعها شيء تُحذف
    while bits and 'dot' in bits[-1]:
        bits.pop()
    clean = []
    for b in bits:
        if 'dot' in b and (not clean or 'dot' in clean[-1]):
            continue
        clean.append(b)
    return '<div class="meta">' + ''.join(clean) + '</div>'


def item_li(it, now, fresh=False):
    """صف خبري على طريقة البوابات: صورة مصغّرة، وسم القسم، عنوان سطرين، والوقت."""
    sec = SECNAME[it['section']]
    thumb = (f'<span class="row-thumb tile tile-{it["section"]}"><span>{e(sec)}</span></span>')
    if it.get('image'):
        thumb = (f'<span class="row-thumb"><img src="{e(it["image"])}" alt="" loading="lazy" '
                 f'width="208" height="156" referrerpolicy="no-referrer"></span>')
    elif it['kind'] == 'video' and it.get('video_id'):
        thumb = (f'<span class="row-thumb"><img src="https://i.ytimg.com/vi/{it["video_id"]}/hqdefault.jpg" '
                 f'alt="" loading="lazy" width="200" height="112" referrerpolicy="no-referrer"></span>')
    fresh_chip = ''
    pill = '' if it['section'] == 'akhbar' else f'<span class="pill">{e(sec)}</span>'
    return (f'<li class="row"><a href="/news/{it["slug"]}/">{thumb}'
            f'<span class="row-txt">{pill}{fresh_chip}'
            f'<h2>{e(it["headline"])}</h2>'
            f'<time datetime="{iso(it["dt"])}">{clock(it["dt"])} · {e(it["source_name"])}</time></span></a></li>')


def video_figure(it):
    vid = it['video_id']
    return f'''<figure class="figure">
<a class="thumb" href="https://www.youtube.com/watch?v={vid}" data-yt="{vid}" aria-label="تشغيل فيديو: {e(it['headline'])}">
<img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="" width="480" height="270" loading="lazy" referrerpolicy="no-referrer">
<span class="play"><span>▶</span></span>
</a>
<figcaption>فيديو من قناة {e(SITE['name'])} على يوتيوب. المدة قصيرة، والمشاهد التوضيحية مذكورة في الوصف.</figcaption>
</figure>'''


def lead_block(it, now, fresh=True):
    body = meta_line(it, now, fresh)
    if it.get('image'):
        body += (f'<figure class="lead-fig"><img src="{e(it["image"])}" alt="" width="800" height="450" '
                 f'loading="eager" referrerpolicy="no-referrer">'
                 f'<figcaption>الصورة: <a href="{e(it["source_url"])}" rel="nofollow noopener" target="_blank">{e(it["source_name"])}</a></figcaption></figure>')
    elif it['kind'] == 'video':
        body += video_figure(it)
    body += f'<h1><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h1>'
    if it.get('standfirst'):
        body += f'<p>{e(it["standfirst"])}</p>'
    return f'<section class="lead" aria-label="الخبر الأول">{body}</section>'


def tier2(items, now):
    if not items:
        return ''
    lis = ''.join(f'<li>{meta_line(i, now)}<h2><a href="/news/{i["slug"]}/">{e(i["headline"])}</a></h2>'
                  + (f'<p>{e(i["standfirst"])}</p>' if i.get('standfirst') else '') + '</li>' for i in items)
    return f'<ul class="tier2">{lis}</ul>'


def video_block(it, now):
    if not it:
        return ''
    return (f'<section class="vblock" aria-label="فيديو">'
            + video_figure(it)
            + meta_line(it, now)
            + f'<h2><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h2>'
            + (f'<p>{e(it["standfirst"])}</p>' if it.get('standfirst') else '')
            + '</section>')


def urgent_strip(items, now):
    if not items:
        return ''
    rows = ''.join(f'<a href="/news/{i["slug"]}/"><time>{clock(i["dt"])}</time>{e(i["headline"])}</a><span class="tk-sep">•</span>' for i in items)
    return (f'<div class="ticker" aria-label="عاجل"><span class="tag">عاجل</span>'
            f'<div class="tk-track">{rows}<a class="tk-all" href="/urgent/">كل العاجل</a></div></div>')


def hero(items, now):
    """شريط الخبر الأول: خمس مواد بصورها، وسم القسم، ونقاط أسفل الشريط."""
    if not items:
        return ''
    slides = []
    for n, it in enumerate(items):
        if it.get('image'):
            media = (f'<img src="{e(it["image"])}" alt="" width="800" height="450" loading="{"eager" if n == 0 else "lazy"}" '
                     f'referrerpolicy="no-referrer">')
        elif it['kind'] == 'video' and it.get('video_id'):
            media = (f'<img src="https://i.ytimg.com/vi/{it["video_id"]}/hqdefault.jpg" alt="" width="800" height="450" '
                     f'loading="lazy" referrerpolicy="no-referrer">')
        else:
            media = f'<span class="hero-tile tile-{it["section"]}">{e(SECNAME[it["section"]])}</span>'
        chip = '' if it['section'] == 'akhbar' else f'<span class="chip hero-chip">{e(SECNAME[it["section"]])}</span>'
        slides.append(f'<article class="hero-slide"><a class="hero-media" href="/news/{it["slug"]}/">{media}{chip}</a>'
                      f'<h2><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h2>'
                      f'<div class="hero-meta"><time datetime="{iso(it["dt"])}">{clock(it["dt"])}</time>'
                      f'<span>·</span><a href="{e(it["source_url"])}" rel="nofollow noopener" target="_blank">{e(it["source_name"])}</a></div></article>')
    on = ' class="on"'
    dots = ''.join(
        '<button type="button" data-i="%d" aria-label="الشريحة %s"%s></button>' % (n, ar(n + 1), on if n == 0 else '')
        for n in range(len(items)))
    return (f'<section class="hero" aria-label="أهم الأخبار"><div class="hero-track" data-hero>{"".join(slides)}</div>'
            f'<div class="hero-dots">{dots}</div></section>')


def grid(items, now):
    if not items:
        return ''
    out = []
    for i in items:
        thumb = (f'<span class="cell-thumb tile tile-{i["section"]}"><span>{e(SECNAME[i["section"]])}</span></span>')
        top = ''
        if i.get('image'):
            thumb = (f'<span class="cell-thumb"><img src="{e(i["image"])}" alt="" loading="lazy" '
                     f'width="480" height="270" referrerpolicy="no-referrer"></span>')
            top = '' if i['section'] == 'akhbar' else f'<span class="chip sec">{e(SECNAME[i["section"]])}</span>'
        elif i['kind'] == 'video' and i.get('video_id'):
            thumb = (f'<span class="cell-thumb"><img src="https://i.ytimg.com/vi/{i["video_id"]}/hqdefault.jpg" '
                     f'alt="" loading="lazy" width="480" height="270" referrerpolicy="no-referrer"></span>')
            # الصورة لا تحمل اسم القسم، فنضيف وسمًا واحدًا فقط
            top = f'<span class="chip sec">{e(SECNAME[i["section"]])}</span>'
        out.append(f'<li><a class="cell" href="/news/{i["slug"]}/">{thumb}'
                   f'<span class="cell-body"><span class="cell-top">{top}'
                   f'<time datetime="{iso(i["dt"])}">{clock(i["dt"])}</time></span>'
                   f'<span class="cell-h">{e(i["headline"])}</span>'
                   + (f'<span class="cell-s">{e(i["standfirst"])}</span>' if i.get('standfirst') else '')
                   + '</span></a></li>')
    return f'<ul class="grid">{"".join(out)}</ul>'


def mobile_videos(items, limit=3):
    vids = [i for i in items if i['kind'] == 'video'][:limit]
    if not vids:
        return ''
    cards = ''.join(
        f'<li><a href="/news/{i["slug"]}/"><img src="https://i.ytimg.com/vi/{i["video_id"]}/hqdefault.jpg" alt="" '
        f'loading="lazy" width="480" height="270" referrerpolicy="no-referrer"><span class="vh">{e(i["headline"])}</span>'
        f'<time datetime="{iso(i["dt"])}">{clock(i["dt"])} · {e(SECNAME[i["section"]])}</time></a></li>' for i in vids)
    return f'<section class="mvids"><h2>أحدث الفيديوهات</h2><ul class="vids">{cards}</ul></section>'


def mostwatched(items, limit=5):
    vids = [i for i in items if i['kind'] == 'video' and i.get('views')]
    vids.sort(key=lambda i: i['views'], reverse=True)
    if not vids:
        return ''
    lis = ''.join(f'<li><a href="/news/{i["slug"]}/">{e(i["headline"][:70])}</a><span>{ar(i["views"])}</span></li>' for i in vids[:limit])
    return f'<h2>الأكثر مشاهدة على القناة</h2><ul class="mostviewed">{lis}</ul>'


def latest_videos(items, limit=3):
    vids = [i for i in items if i['kind'] == 'video'][:limit]
    if not vids:
        return ''
    cards = ''.join(
        f'<li><a href="/news/{i["slug"]}/"><img src="https://i.ytimg.com/vi/{i["video_id"]}/hqdefault.jpg" alt="" '
        f'loading="lazy" width="480" height="270" referrerpolicy="no-referrer"><span class="vh">{e(i["headline"])}</span>'
        f'<time datetime="{iso(i["dt"])}">{clock(i["dt"])} · {e(SECNAME[i["section"]])}</time></a></li>' for i in vids)
    return f'<h2>أحدث الفيديوهات</h2><ul class="vids">{cards}</ul>'


def aside(sections, counts, now, most='', vids=''):
    lis = ''.join(f'<li><a href="/section/{s}/">{e(n)}</a><span>{ar(counts[s])}</span></li>' for s, n in NAV if s in sections)
    return f'''<aside class="aside" aria-label="أقسام وروابط">
<h2>الأقسام</h2><ul>{lis}</ul>
<div class="box"><p>وكالة أنباء عربية: كل مادة بمصدرها ووقتها، والأرقام بسنتها. الفيديو إضافة، والنص هو الأصل.</p><a href="/about/">عن الوكالة</a></div>
{most}{vids}<h2>الالتزام</h2><ul>
<li><a href="/standards/">المعايير التحريرية</a></li>
<li><a href="/corrections/">سجل التصحيحات</a></li>
<li><a href="/contact/">أرسل تصحيحًا</a></li>
</ul></aside>'''


def page(title, desc, path, body, now, sections, active, jsonld='', og_type='website', og_image='/assets/og-final.png', noindex=False):
    return (head(title, desc, path, now, jsonld, og_type, og_image, noindex)
            + nav(active, sections) + '<main id="main" class="wrap">' + body + '</main>' + foot(now))
