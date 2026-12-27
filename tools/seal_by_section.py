import os, re, glob, collections

seal = collections.Counter()
frames = collections.Counter()
tot = collections.Counter()
for p in glob.glob('docs/news/*/index.html'):
    try:
        h = open(p, encoding='utf-8').read()
    except Exception:
        continue
    m = re.search(r'class="pchip"[^>]*>([^<]+)<', h)
    sec = m.group(1).strip() if m else '?'
    imgs = [i for i in re.findall(r'<img[^>]+src="([^"]+)"', h) if 'logo' not in i]
    if not imgs:
        continue
    tot[sec] += 1
    _i0 = imgs[0].split('?')[0]
    if _i0.rstrip('/').endswith('/lib/neutral.jpg'):
        seal[sec] += 1
    elif '/fallback/' in _i0 and 'neutral' in _i0:
        frames[sec] += 1

print('%-14s %6s %7s %7s %6s' % ('section', 'seal', 'frame', 'pages', 'seal%'))
for sec in sorted(tot, key=lambda x: -tot[x]):
    print('%-14s %6d %7d %7d %5.1f%%' % (sec, seal[sec], frames[sec], tot[sec],
                                          100.0 * seal[sec] / max(1, tot[sec])))
T = sum(tot.values()); S = sum(seal.values()); F = sum(frames.values())
print('TOTAL seal %d of %d (%.1f%%) | neutral frames %d (%.1f%%)'
      % (S, T, 100.0 * S / max(1, T), F, 100.0 * F / max(1, T)))
