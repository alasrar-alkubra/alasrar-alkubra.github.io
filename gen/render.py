"""طبقة العرض: توليد صفحات HTML ثابتة، بلا أي مكتبة واجهة."""
import html, datetime
from data import ar, clock, day, rel, iso, YT_URL

e = html.escape

SITE = {
    'name': 'الأسرار الكبرى',
    'agency': 'وكالة الأسرار الكبرى للأنباء',
    'base': 'https://alasrar-alkubra.surge.sh',
    'desc': 'وكالة أنباء عربية مستقلة: موجز أخبار على مدار اليوم، كل مادة بمصدرها ووقتها.',
}

NAV = [('misr', 'مصر'), ('arabi', 'عربي'), ('alami', 'عالمي'), ('iqtisad', 'اقتصاد'),
       ('siyasa', 'سياسة'), ('riyada', 'رياضة'), ('teknologia', 'تكنولوجيا'),
       ('sihha', 'صحة'), ('tarikh', 'تاريخ وجغرافيا')]

SECNAME = dict(NAV)
FOOT = [('/about/', 'عن الوكالة'), ('/standards/', 'المعايير التحريرية'),
        ('/corrections/', 'التصحيحات'), ('/contact/', 'تواصل'), ('/feed.xml', 'RSS')]


def head(title, desc, path, now, jsonld='', og_type='website', og_image='/assets/og.png', noindex=False):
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
<meta name="theme-color" content="#0b0b0c">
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
<link rel="icon" href="/assets/icon.png" sizes="180x180">
<link rel="apple-touch-icon" href="/assets/icon.png">
<link rel="preload" href="/assets/fonts/plex400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/kufi700.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css">
{jsonld}
</head>
<body>
<a class="sr" href="#main">تجاوز إلى المحتوى</a>
<header class="mast">
  <div class="wrap mast-in">
    <a class="brand" href="/">
      <img src="/assets/logo.png" alt="{e(SITE['name'])}" width="38" height="38">
      <span class="brand-txt"><span class="brand-name">{e(SITE['name'])}</span><span class="brand-sub">وكالة أنباء</span></span>
    </a>
    <div class="mast-meta"><span class="lbl">آخر تحديث</span> <span class="now">{clock(now)}</span><br><span class="lbl">{day(now)} بتوقيت القاهرة</span></div>
  </div>
</header>
'''


def nav(active, sections):
    out = ['<nav class="secs" aria-label="الأقسام"><div class="wrap secs-in">']
    out.append('<a class="live" href="/urgent/"%s>عاجل</a>' % (' aria-current="page"' if active == 'urgent' else ''))
    for slug, name in NAV:
        if slug not in sections:
            continue
        cur = ' aria-current="page"' if active == slug else ''
        out.append(f'<a href="/section/{slug}/"{cur}>{e(name)}</a>')
    out.append('</div></nav>')
    return ''.join(out)


def foot(now):
    links = ''.join(f'<a href="{h}">{e(t)}</a>' for h, t in FOOT)
    return f'''<footer class="site"><div class="wrap">
<div class="fgrid">
  <div class="fbrand"><img src="/assets/logo.png" alt="" width="26" height="26"><b>{e(SITE['agency'])}</b></div>
  <nav aria-label="روابط">{links}</nav>
</div>
<div class="fine">{e(SITE['agency'])} — أخبار بمصدرها ووقتها. تُبنى هذه الصفحة آليًا من مصادرها، ووقت آخر تحديث مذكور أعلى الصفحة. كل مادة تحمل رابط مصدرها الأصلي، والحقوق لأصحابها. <span dir="ltr">© {ar(now.year)}</span></div>
</div></footer>
<script src="/assets/app.js" defer></script>
</body></html>'''


def meta_line(it, now, fresh=False):
    hot = (now - it['dt']) < datetime.timedelta(minutes=90)
    bits = [f'<time datetime="{iso(it["dt"])}">{clock(it["dt"])}</time>']
    if it['kind'] == 'video':
        bits.append('<span class="chip video">فيديو</span>')
    if hot:
        bits.append('<span class="chip live">عاجل</span>')
    bits.append(f'<span class="src">{e(it["source_name"])}</span>')
    bits.append(f'<span class="dot">·</span><span>{rel(it["dt"], now)}</span>')
    bits.append(f'<span class="dot">·</span><span>{e(SECNAME[it["section"]])}</span>')
    return '<div class="meta">' + ''.join(bits) + '</div>'


def item_li(it, now, fresh=False):
    cls = ' class="fresh"' if fresh else ''
    s = f'<li{cls}>{meta_line(it, now, fresh)}<h2><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h2>'
    if it.get('standfirst'):
        s += f'<p class="s">{e(it["standfirst"])}</p>'
    return s + '</li>'


def video_figure(it):
    vid = it['video_id']
    return f'''<figure class="figure">
<a class="thumb" href="https://www.youtube.com/watch?v={vid}" data-yt="{vid}" aria-label="تشغيل فيديو: {e(it['headline'])}">
<img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="" width="480" height="270" loading="lazy" referrerpolicy="no-referrer">
<span class="play"><span>▶</span></span>
</a>
<figcaption>فيديو من قناة {e(SITE['name'])} على يوتيوب. المدة قصيرة، والمشاهد التوضيحية مذكورة في الوصف.</figcaption>
</figure>'''


def lead_block(it, now):
    body = meta_line(it, now, fresh=True)
    if it['kind'] == 'video':
        body += video_figure(it)
    body += f'<h1><a href="/news/{it["slug"]}/">{e(it["headline"])}</a></h1>'
    if it.get('standfirst'):
        body += f'<p>{e(it["standfirst"])}</p>'
    return f'<section class="lead" aria-label="الخبر الأول">{body}</section>'


def urgent_strip(items, now):
    if not items:
        return ''
    rows = ''.join(f'<li><time datetime="{iso(i["dt"])}">{clock(i["dt"])}</time><a href="/news/{i["slug"]}/">{e(i["headline"])}</a></li>' for i in items)
    return f'''<section class="urgent" aria-label="عاجل"><div class="urgent-head"><span class="tag">عاجل</span><a class="more" href="/urgent/" style="margin:0;border:0;font-size:12px">كل العاجل</a></div>
<ul class="urgent-list">{rows}</ul></section>'''


def aside(sections, counts, now, extra=''):
    lis = ''.join(f'<li><a href="/section/{s}/">{e(n)}</a><span>{ar(counts[s])}</span></li>' for s, n in NAV if s in sections)
    return f'''<aside class="aside" aria-label="أقسام وروابط">
<h2>الأقسام</h2><ul>{lis}</ul>
<div class="box"><p>وكالة أنباء عربية: كل مادة بمصدرها ووقتها، والأرقام بسنتها. الفيديو إضافة، والنص هو الأصل.</p><a href="/about/">عن الوكالة</a></div>
<h2>الالتزام</h2><ul>
<li><a href="/standards/">المعايير التحريرية</a></li>
<li><a href="/corrections/">سجل التصحيحات</a></li>
<li><a href="/contact/">أرسل تصحيحًا</a></li>
</ul>{extra}</aside>'''


def page(title, desc, path, body, now, sections, active, jsonld='', og_type='website', og_image='/assets/og.png', noindex=False):
    return (head(title, desc, path, now, jsonld, og_type, og_image, noindex)
            + nav(active, sections) + '<main id="main" class="wrap">' + body + '</main>' + foot(now))
