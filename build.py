import json
import re
from datetime import datetime
from pathlib import Path

root = Path('docs')
required = ('index.html', 'live/index.html', 'prices/index.html', '404.html')
for name in required:
    page = (root / name).read_text(encoding='utf-8')
    if len(page.strip()) < 128 or re.search(r'^<{7}|^>{7}', page, re.MULTILINE):
        raise SystemExit(f'Blank or conflicted page: {name}')
version = json.loads((root / 'wire-version.json').read_text(encoding='utf-8'))
state = json.loads((root / 'wire-state.json').read_text(encoding='utf-8'))
if state.get('state') != 'ok' or not version.get('hash') or any(
    version.get(k) != state.get(k) for k in ('built_at', 'hash', 'items')
):
    raise SystemExit('Invalid or mismatched wire snapshot')
if datetime.fromisoformat(version['built_at']).tzinfo is None:
    raise SystemExit('Wire build timestamp has no timezone')
index = json.loads((root / 'assets/search-index.json').read_text(encoding='utf-8'))
if not isinstance(index, list) or not index:
    raise SystemExit('The published search index is missing or empty')
count = 0
for record in index:
    url = record.get('u', '')
    if not re.fullmatch(r"/news/[A-Za-z0-9_'\-]+/", url):
        raise SystemExit(f'Unexpected article path in the published index: {url!r}')
    path = root / url.strip('/') / 'index.html'
    if not path.is_file() or path.stat().st_size < 128:
        raise SystemExit(f'Published article missing from docs: {url}')
    count += 1
print(f'Validated {count} indexed article paths, version {version["built_at"]}. No files generated.')
