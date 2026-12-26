"""Puts the page together in _site: one file with everything inside, so a phone never gets half of an old version and half of a new one.
Usage: build.py [DATA_FOLDER]"""
import base64, hashlib, json, pathlib, re, shutil, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / '_site'
read = lambda n: (ROOT / n).read_text(encoding='utf-8')
RELEASE = re.compile(r'\d+\.\d+(?:\.\d+)?')


def check_release(page):
    tags = re.findall(r'<meta\b[^>]*\sname="release"[^>]*>', page)
    if not tags:
        sys.exit('index.html: add one <meta name="release" content="2.1"> tag; none found')
    if len(tags) > 1:
        sys.exit(f'index.html: the release tag should appear once; found {len(tags)}')
    m = re.search(r'\bcontent="([^"]*)"', tags[0]); value = m[1] if m else ''
    if not RELEASE.fullmatch(value):
        sys.exit(f'index.html: release should be a number like 2.1 or 2.1.3, not {value!r}')


def main(data=None):
    page, css = read('index.html'), read('style.css')
    check_release(page)
    shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
    js = '\n'.join(read(n) for n in re.findall(r'<script src="([^"]+)"></script>', page))
    assert '</script' not in js and '</style' not in css
    sha = lambda s: "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
    version = hashlib.sha256((page + css + js + read('sw.js') + read('manifest.webmanifest')).encode()).hexdigest()[:10]
    # only this page's own code may run, and it may talk only to this site and the forecast service
    rules = (f"default-src 'none'; script-src {sha(js)}; style-src {sha(css)}; font-src 'self'; img-src 'self' data:; manifest-src 'self'; worker-src 'self'; "
             "connect-src 'self' https://marine-api.open-meteo.com https://api.open-meteo.com; base-uri 'none'; form-action 'none'")
    one = lambda s, a, b: s.replace(a, b) if s.count(a) == 1 else sys.exit(f'expected once: {a}')
    page = one(page, '<meta charset="utf-8">\n', f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{rules}">\n<meta name="version" content="{version}">\n')
    page = one(page, '<link rel="stylesheet" href="style.css">', f'<style>{css}</style>')
    page = re.sub(r'(<script src="[^"]+"></script>\n)+', lambda m: f'<script>{js}</script>\n', page, count=1)
    (OUT / 'index.html').write_text(page, encoding='utf-8')
    (OUT / 'sw.js').write_text(one(read('sw.js'), "'sea-dev'", f"'sea-{version}'"), encoding='utf-8')
    for n in ('manifest.webmanifest', 'icon.png', 'icon-192.png'):
        shutil.copy(ROOT / n, OUT / n)
    shutil.copytree(ROOT / 'fonts', OUT / 'fonts'); (OUT / 'data').mkdir()
    for f in sorted(pathlib.Path(data).glob('*.json')) if data else []:
        json.loads(f.read_text()); shutil.copy(f, OUT / 'data' / f.name)
    print(f'version {version}: page {len(page) / 1e3:.0f} kB, data {[f.name for f in (OUT / "data").iterdir()]}')


if __name__ == '__main__':
    main(*sys.argv[1:])
