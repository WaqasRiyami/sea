"""The version line at the very bottom of Models and Help: the release number from the page itself, and the code of the build that is running."""
import contextlib, importlib.util, io, pathlib, re, shutil, tempfile
import bench
from bench import *

ROOT = HERE.parent
FILES = ('style.css', 'app.js', 'engine.js', 'tide.js', 'sw.js', 'manifest.webmanifest', 'icon.png', 'icon-192.png')
REL = re.compile(r'<meta name="release" content="([^"]*)">')
REL_TAG = re.compile(r'<meta name="release" content="[^"]*">')
VER = re.compile(r'<meta name="version" content="(\w+)">')
TEXT = r"""s=>{const e=document.querySelector(s);if(!e)return null;const t=x=>x.textContent.replace(/\s+/g,' ').trim();
const v=e.cloneNode(true);v.querySelectorAll('.vh').forEach(x=>x.remove());
const a=e.cloneNode(true);a.querySelectorAll('[aria-hidden="true"]').forEach(x=>x.remove());
return{vis:t(v),ax:t(a)}}"""
MEASURE = r"""()=>{const e=document.querySelector('.ver');if(!e)return null;const r=e.getBoundingClientRect(),cs=getComputedStyle(e);
let lo=1e9,hi=-1e9;const T=document.createTreeWalker(e,4);for(let n;n=T.nextNode();){if(n.parentElement.closest('.vh')||!n.data.trim())continue;const g=document.createRange();g.selectNodeContents(n);for(const q of g.getClientRects()){lo=Math.min(lo,q.left);hi=Math.max(hi,q.right)}}
return{side:document.documentElement.scrollWidth-innerWidth,left:r.left,right:r.right,lo,hi,sw:e.scrollWidth,cw:e.clientWidth,color:cs.color,size:parseFloat(cs.fontSize),family:cs.fontFamily,links:e.querySelectorAll('a,button,select,input,textarea,[role="button"],[data-do],[tabindex]').length,last:e===e.closest('.page').lastElementChild,below:e.previousElementSibling?e.getBoundingClientRect().top-e.previousElementSibling.getBoundingClientRect().bottom:99}}"""
SOFT = r"""()=>{const p=document.createElement('span');p.style.color='var(--soft)';document.body.appendChild(p);const c=getComputedStyle(p).color;p.remove();return c}"""


def build(html):
    """Runs tools/build.py on a copy of the page: gives back (exit code, message, built page)."""
    with tempfile.TemporaryDirectory() as d:
        T = pathlib.Path(d)
        for n in FILES:
            shutil.copy(ROOT / n, T / n)
        shutil.copytree(ROOT / 'fonts', T / 'fonts')
        (T / 'index.html').write_text(html, encoding='utf-8')
        spec = importlib.util.spec_from_file_location('sea_build', ROOT / 'tools' / 'build.py')
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        mod.ROOT, mod.OUT = T, T / '_site'
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                mod.main()
            return 0, '', (T / '_site' / 'index.html').read_text(encoding='utf-8')
        except SystemExit as e:
            return (1 if e.code else 0), (e.code if isinstance(e.code, str) else ''), ''


@contextlib.contextmanager
def served_from(folder, index=None):
    """Points the browser at a copy of a folder, with index.html replaced if given; puts the normal site back after."""
    d = pathlib.Path(tempfile.mkdtemp()); old = bench.SITE
    try:
        for p in pathlib.Path(folder).iterdir():
            if p.is_file():
                shutil.copy(p, d / p.name)
            elif p.name == 'fonts':
                shutil.copytree(p, d / 'fonts')
        if index is not None:
            (d / 'index.html').write_text(index, encoding='utf-8')
        bench.SITE = d
        yield d
    finally:
        bench.SITE = old; shutil.rmtree(d, ignore_errors=True)


def main(p):
    C = Tally('Version')
    src = (ROOT / 'index.html').read_text(encoding='utf-8')
    built = (SITE / 'index.html').read_text(encoding='utf-8')
    tags, codes = REL.findall(src), VER.findall(built)
    C.say(len(tags) == 1 and len(REL.findall(built)) == 1, 'one release tag, in the page and in the build', tags)
    C.say(len(codes) == 1 and re.fullmatch(r'[0-9a-f]{10}', codes[0]) is not None and f'<meta name="version" content="{codes[0]}">' in built, 'the build keeps the old version tag, with a 10-character code', codes)
    rel = tags[0] if len(tags) == 1 else ''
    ver = codes[0] if codes else ''

    B = Bench(); pg = B.open(p, 384, 760)
    C.say(pg.locator('.ver').count() == 0, 'no version line on the main table', '')
    for t in ('sh', 'sp', 'pw', 'ws', 'fish'):
        B.do('tab:' + t); C.say(pg.locator('.ver').count() == 0, f'no version line on the {t} tab', '')
    B.do('tab:h'); B.do('day:2026-12-26'); pg.wait_for_timeout(40)
    C.say(pg.locator('.ver').count() == 0 and pg.locator('.dh').count() == 1, 'no version line on a day', '')
    B.do('back'); pg.wait_for_timeout(60)
    B.do('models'); pg.wait_for_timeout(60)
    got = pg.evaluate(TEXT, '.ver'); m = pg.evaluate(MEASURE) or {}
    C.say(pg.locator('.ver').count() == 1 and got == {'vis': f'Version {rel} · {ver}', 'ax': f'Version {rel}, code {ver}'}, 'Models shows the release and the built code', got)
    C.say(m.get('last') is True and m.get('below', -1) >= -1, 'Models: the line is the very last thing', {k: m.get(k) for k in ('last', 'below')})
    B.do('help'); pg.wait_for_timeout(60)
    got2 = pg.evaluate(TEXT, '.ver'); m2 = pg.evaluate(MEASURE) or {}
    C.say(pg.locator('.ver').count() == 1 and got2 == got, 'Help shows the same release and code', got2)
    C.say(m2.get('last') is True and m2.get('below', -1) >= -1, 'Help: the line is the very last thing', {k: m2.get(k) for k in ('last', 'below')})
    C.say(not B.err, 'no page errors on Models and Help', B.err[:2])
    B.b.close()

    with served_from(ROOT):  # no build: the page as it sits in the repository
        B = Bench(); pg = B.open(p, 384, 760)
        C.say(pg.locator('.ver').count() == 0, 'unbuilt: no version line on the main table', '')
        B.do('models'); pg.wait_for_timeout(60)
        got = pg.evaluate(TEXT, '.ver'); raw = pg.inner_text('.ver') if pg.locator('.ver').count() else ''
        C.say(got == {'vis': f'Version {rel} · not built', 'ax': f'Version {rel}, not built'}, 'unbuilt: says Version {rel} · not built', got)
        C.say('null' not in raw.lower() and 'undefined' not in raw.lower(), 'unbuilt: never says null or undefined', raw)
        B.do('help'); pg.wait_for_timeout(60)
        C.say(pg.evaluate(TEXT, '.ver') == got, 'unbuilt: same on Help', pg.evaluate(TEXT, '.ver'))
        C.say(not B.err, 'unbuilt: the page runs without errors', B.err[:2])
        B.b.close()

    older = re.sub(r'(<meta name="release" content=")[^"]*(")', r'\g<1>9.9\g<2>', built, count=1)
    older = VER.sub('<meta name="version" content="0123456789">', older, count=1)
    with served_from(SITE, older):  # a saved page from another build
        B = Bench(); pg = B.open(p, 384, 760); B.do('models'); pg.wait_for_timeout(60)
        got = pg.evaluate(TEXT, '.ver')
        C.say(got == {'vis': 'Version 9.9 · 0123456789', 'ax': 'Version 9.9, code 0123456789'}, 'an older saved page names its own version, not another build', got)
        B.b.close()
    with served_from(SITE, VER.sub('', built, count=1)):  # built page whose code tag went missing
        B = Bench(); pg = B.open(p, 384, 760); B.do('models'); pg.wait_for_timeout(60)
        got = pg.evaluate(TEXT, '.ver')
        C.say(got == {'vis': f'Version {rel} · not built', 'ax': f'Version {rel}, not built'}, 'no code tag in the page: not built, never null', got)
        B.b.close()
    with served_from(SITE, REL_TAG.sub('', built, count=1)):  # even a page with no release tag keeps working
        B = Bench(); pg = B.open(p, 384, 760); B.do('models'); pg.wait_for_timeout(60)
        C.say(pg.locator('.ver').count() == 0 and 'Models' in pg.inner_text('main h1') and 'null' not in pg.inner_text('#main').lower() and not B.err, 'no release tag in the page: still works, shows no null', pg.locator('.ver').count())
        B.b.close()
    evil = re.sub(r'(<meta name="release" content=")[^"]*(")', lambda m: m[1] + '2.1&lt;b&gt;x&lt;/b&gt;' + m[2], built, count=1)
    evil = VER.sub('<meta name="version" content="c&lt;i&gt;y&lt;/i&gt;">', evil, count=1)
    with served_from(SITE, evil):  # tags written into the meta content must stay text
        B = Bench(); pg = B.open(p, 384, 760); B.do('models'); pg.wait_for_timeout(60)
        got = pg.evaluate(TEXT, '.ver')
        C.say(got == {'vis': 'Version 2.1<b>x</b> · c<i>y</i>', 'ax': 'Version 2.1<b>x</b>, code c<i>y</i>'} and pg.locator('.ver b, .ver i').count() == 0 and not B.err, 'markup in the tags is shown as text, not made into elements', got)
        B.b.close()

    tag = REL_TAG.search(src); tag_html = tag.group(0) if tag else ''
    C.say(src.count(tag_html) == 1, 'the page has one release tag to break', tag_html)
    def broke(name, html, hint):
        code, msg, out = build(html)
        C.say(code != 0 and 'release' in msg.lower() and hint(msg), name, (code, msg[:120]))
    broke('build stops when the release tag is missing', src.replace(tag_html, '', 1), lambda m: 'none' in m.lower())
    broke('build stops when the release tag appears twice', src.replace(tag_html, tag_html + '\n' + tag_html, 1), lambda m: 'once' in m.lower() and '2' in m)
    for bad in ('2', '2.1.3.4', '2.1 beta', 'v2.1', '', '2..1'):
        broke(f'build stops on release {bad!r}', src.replace(tag_html, f'<meta name="release" content="{bad}">', 1), lambda m, b=bad: 'like' in m and '2.1' in m and (not b or b in m))

    def rel_page(v): return src.replace(tag_html, f'<meta name="release" content="{v}">', 1)
    codes = {}
    for v in ('2.1', '2.2', '2.1.3'):
        code, msg, out = build(rel_page(v)); mm = VER.search(out or '')
        codes[v] = mm[1] if mm else ''
        C.say(code == 0 and bool(mm) and re.fullmatch(r'[0-9a-f]{10}', mm[1]) is not None and f'<meta name="release" content="{v}">' in out, f'release {v} builds and keeps its tag', (code, msg[:80], codes[v]))
    C.say(codes.get('2.1') == ver, 'the same release gives the same code as the built site', (codes.get('2.1'), ver))
    C.say(all(codes.values()) and len(set(codes.values())) == 3, 'a different release number gives a different code', codes)

    colours = {}
    for dark in (True, False):
        theme = 'dark' if dark else 'light'
        B = Bench(); pg = B.open(p, 320, 568, dark=dark)
        C.say(pg.locator('.ver').count() == 0, f'{theme} 320: no version line on the main table', '')
        for scr in ('models', 'help'):
            B.do(scr); pg.wait_for_timeout(60)
            got = pg.evaluate(TEXT, '.ver'); m = pg.evaluate(MEASURE)
            C.say(got == {'vis': f'Version {rel} · {ver}', 'ax': f'Version {rel}, code {ver}'}, f'{theme} 320: {scr} shows the version', got)
            if not m:
                C.say(False, f'{theme} 320: {scr} version line can be measured', 'no .ver'); continue
            soft = pg.evaluate(SOFT); colours[dark] = m['color']
            fits = lambda q: q['side'] <= 0 and q['left'] >= -.5 and q['right'] <= 320.5 and q['lo'] >= -.5 and q['hi'] <= 320.5 and q['sw'] <= q['cw'] + 1
            brief = lambda q: {k: round(v, 1) if isinstance(v, (int, float)) else v for k, v in q.items() if k in ('side', 'left', 'right', 'lo', 'hi', 'sw', 'cw', 'size', 'color', 'links', 'last', 'below')}
            C.say(fits(m), f'{theme} 320: {scr} fits without sideways scrolling', brief(m))
            C.say(m['color'] == soft and m['family'] == pg.evaluate("()=>getComputedStyle(document.body).fontFamily") and 12 <= m['size'] <= 14 and m['links'] == 0, f'{theme} 320: {scr} small quiet text, no link or button', (m['color'], m['size'], m['links']))
            C.say(m['last'] is True and m['below'] >= -1, f'{theme} 320: {scr} line is the very last thing', (m['last'], round(m['below'], 1)))
            pg.evaluate("()=>{const e=document.querySelector('.ver');e.style.fontSize=(parseFloat(getComputedStyle(e).fontSize)*2)+'px'}")
            pg.wait_for_timeout(40); e = pg.evaluate(MEASURE)
            C.say(bool(e) and fits(e) and e['size'] >= 2 * m['size'] - .1, f'{theme} 320: {scr} fits with letters twice as big', brief(e or {}))
        C.say(not B.err, f'{theme} 320: no page errors', B.err[:2])
        B.b.close()
    C.say(len(colours) == 2 and colours[True] != colours[False], 'light and dark each use their own quiet colour', colours)
    return C.end()


if __name__ == '__main__':
    with sync_playwright() as p:
        raise SystemExit(main(p))
