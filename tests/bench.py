"""Test bench: a real browser, the page, frozen real answers, and faults on demand."""
import copy, datetime as dt, gzip, json, os, pathlib, re
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
SITE = pathlib.Path(os.environ.get('SEA_SITE', HERE.parent / '_site'))
F = json.loads(gzip.decompress((HERE / 'answers.json.gz').read_bytes()))
MU = dt.timezone(dt.timedelta(hours=4)); NOW = dt.datetime.fromtimestamp(F['now'] / 1000, MU)
MIME = dict(html='text/html', js='text/javascript', css='text/css', png='image/png', woff2='font/woff2', webmanifest='application/manifest+json', json='application/json')
AREAS = ('sifah', 'fahl', 'qurayyat')
WAVE = ['ecmwf_wam', 'ecmwf_wam025', 'ncep_gfswave016', 'ncep_gfswave025', 'gwam', 'meteofrance_wave']
WIND = ['ecmwf_ifs', 'gfs_global', 'icon_global', 'meteofrance_arpege_world', 'ukmo_global_deterministic_10km', 'gem_global']


def nearest(box, model, la, lo):
    return copy.deepcopy(min((v for k, v in box.items() if k.endswith('|' + model)), key=lambda v: (v['latitude'] - la) ** 2 + (v['longitude'] - lo) ** 2))


class Bench:
    def __init__(s, **data):
        s.fault, s.log, s.net, s.lost, s.err, s.held = {}, [], True, [], [], []
        s.data = dict(originals=F['originals']) if not data else data

    def handle(s, route):
        u = route.request.url; p = urlparse(u); hd = {'access-control-allow-origin': '*'}
        if p.hostname == 'sea.test':
            f = p.path.strip('/') or 'index.html'
            if not s.net:
                return route.abort()
            if f.startswith('data/'):
                j = s.data.get(f[5:-5]); return route.fulfill(json=j) if j is not None else route.fulfill(status=404, body='none')
            if not (SITE / f).is_file():
                s.lost.append(f); return route.fulfill(status=404)
            return route.fulfill(path=SITE / f, content_type=MIME.get(f.split('.')[-1], 'text/plain'))
        if not p.hostname.endswith('open-meteo.com'):
            s.lost.append(u); return route.abort()
        s.log.append(u)
        if not s.net:
            return route.abort()
        q = parse_qs(p.query); meta = p.path.endswith('/static/meta.json'); k = 'meta:' + p.path.split('/')[2] if meta else q.get('models', ['sea'])[0]
        f = s.fault.get(k, s.fault.get('meta:*' if meta else '*'))
        if f == 'abort':
            return route.abort()
        if f == 'hang':  # a signal so weak that no answer ever comes
            return s.held.append(route)
        if isinstance(f, int):
            return route.fulfill(status=f, json={'error': True, 'reason': {429: 'Daily API request limit exceeded. Please try again tomorrow.', 400: 'Cannot initialize model'}.get(f, 'server error')}, headers=hd)
        if isinstance(f, str):
            return route.fulfill(status=200, body=f, content_type='text/html', headers=hd)
        if meta:
            j = copy.deepcopy(F['meta'][k[5:]])
        else:
            la, lo = float(q['latitude'][0]), float(q['longitude'][0])
            j = nearest(F['wind'], k, la, lo) if p.hostname.startswith('api.') else nearest(F['waves'], k, la, lo) if k != 'sea' else copy.deepcopy(F['sst'][min(F['sst'], key=lambda a: abs(F['sst'][a]['latitude'] - la))])
        if callable(f):
            r = f(j); j = j if r is None else r
        route.fulfill(json=j, headers=hd)

    def open(s, p, w=384, h=760, dark=True, tz='Asia/Muscat', now=NOW, init=None, path='', engine='chrome', scale=1):
        s.b = p.chromium.launch(channel='chrome', args=['--no-sandbox']) if engine == 'chrome' else getattr(p, engine).launch()
        s.c = s.b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=scale, color_scheme='dark' if dark else 'light', service_workers='block', timezone_id=tz, has_touch=w < 700)
        pg = s.pg = s.c.new_page(); pg.on('pageerror', lambda e: s.err.append(str(e)))
        pg.on('console', lambda m: s.err.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text and 'blocked by CORS' not in m.text and 'NetworkError' not in m.text else None)
        pg.add_init_script('window.FAST=50')
        if init:
            pg.add_init_script(init)
        if now:
            pg.clock.install(time=now)
        s.c.route('**/*', s.handle); pg.goto('https://sea.test/' + path); s.ready(); return pg

    def ready(s):
        for _ in range(1200):
            if s.pg.evaluate('()=>!!window.SEA&&!window.SEA.S.busy'):
                break
            s.pg.wait_for_timeout(50)
        else:
            raise TimeoutError('the page did not finish loading')
        s.pg.wait_for_timeout(60)

    def close(s):  # lets go of the requests that were left hanging, then shuts the browser
        for r in s.held:
            try:
                r.abort()
            except Exception:  # the page gave up on it already
                pass
        s.b.close()

    def area(s, a):
        s.pg.select_option('#area', a); s.pg.wait_for_timeout(40); s.ready()

    def refresh(s):
        s.pg.click('#refresh'); s.pg.wait_for_timeout(40); s.ready()

    def do(s, x):
        assert s.pg.evaluate('x=>{const b=[...document.querySelectorAll("[data-do]")].find(b=>b.dataset.do===x);if(b)b.click();return!!b}', x), 'no button ' + x

    msg = lambda s: s.pg.inner_text('#msg')
    stat = lambda s: s.pg.inner_text('#mod').replace('\n', ' ')
    when = lambda s: s.pg.inner_text('#when')

    def panel(s):
        return s.pg.evaluate("()=>Object.fromEntries(Object.entries(SEA.S.G.st).map(([k,s])=>[k,{use:s.use,why:s.why,notes:s.notes.join('. '),state:s.same?s.same.state:'none'}]))")

    def cells(s, box='.g'):
        return s.pg.eval_on_selector_all(box + ' tbody tr', 'r=>r.map(x=>[...x.cells].slice(1).map(c=>[c.textContent.trim(),c.className]))')

    def counts(s):
        return [int(m[1]) for r in s.cells() for t, _ in r for m in [re.search(r' (\d)(?:,|$)', t)] if m]


class Tally:
    def __init__(s, name):
        s.name, s.n, s.bad, s.ex = name, 0, 0, []

    def __call__(s, ok, *what):
        s.n += 1
        if not ok:
            s.bad += 1; s.ex.append(what)

    def say(s, ok, name, detail=''):
        s(ok, name, detail); print('  ok  ' if ok else ' WRONG', name, '|', str(detail)[:150], flush=True)

    def end(s):
        print(f'{s.name}: {s.n} checked, {s.bad} wrong', flush=True); [print('    ', e) for e in s.ex[:12]]; return s.bad
