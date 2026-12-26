"""A robot that opens the page like a phone, on the real network, and checks what a person would see.
Usage: visit.py SITE_FOLDER_OR_ADDRESS OUT.json [PICTURE_FOLDER] [PREVIOUS_STATUS.json]"""
import functools, http.server, json, math, os, pathlib, sys, threading, time

LOOK = """()=>{const G=SEA.S.G,o={};for(const[k,s]of Object.entries(G.st))o[k]={use:s.use,why:s.none?'none':s.why,spare:s.notes.some(n=>/own copy/.test(n)),state:s.same?s.same.state:'none',n:(s.same&&s.same.n)||0,off:(s.same&&s.same.off)||0};return o}"""
# the printed averages, worked out again from the raw answers in a second way
CELLS = """()=>{const D=SEA.S.data[SEA.S.area].m,W=SEA.WAVE.map(m=>m.id).filter(k=>SEA.S.G.st[k].use),T=[...document.querySelectorAll('.g tbody tr')],d=SEA.days();let n=0,bad=[];
T.forEach((r,i)=>[4,7,10,13].forEach((h,j)=>{const t=SEA.key(d[i],h),v=W.map(k=>{const q=D[k].raw.hourly;return q.wave_height[q.time.indexOf(t)]}).filter(x=>typeof x==='number'&&x>0),c=r.cells[j+1].textContent.trim();
if(!v.length){if(c!=='–')bad.push([t,c]);return}n++;const a=v.reduce((x,y)=>x+y,0)/v.length,[x,k]=c.replace(',',' ').split(/\\s+/);if(Math.abs(+x-a)>.0051||+k!==v.length)bad.push([t,c,a,v.length])}));return{n,bad}}"""


def serve(folder):
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(s, *a): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=folder)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_port}/'


def ready(pg, limit=120):
    end = time.time() + limit
    while not pg.evaluate('()=>!!window.SEA&&!window.SEA.S.busy'):
        if time.time() > end:
            raise SystemExit('the page did not finish loading within two minutes')
        pg.wait_for_timeout(250)
    pg.wait_for_timeout(200)


def earlier(path):
    """The previous status file, or nothing: a missing or broken one must not stop the visit."""
    try:
        v = json.loads(pathlib.Path(path).read_text()) if path else {}
    except (OSError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def result(models, wrong, info, refused, previous, now):
    """The status a phone sees: faults and notes, how many models were compared, and when each was last the same."""
    wrong, info = list(wrong), list(info)
    bad = [k for k, v in models.items() if v['state'] == 'bad']
    if bad:
        wrong.append('differs from the owner\u2019s file: ' + ', '.join(bad))
    spare = [k for k, v in models.items() if v['spare']]
    if spare:
        info.append(f'{len(spare)} models were checked from the site\u2019s own copy, because the live service did not answer' + (' (daily limit of a shared address)' if 429 in refused else ''))
    of, compared = len(models), sum(v['state'] == 'same' for v in models.values())
    count = f'all {of} models compared' if of and compared == of else f'{compared} of {of} models compared'
    if wrong:
        note = '; '.join(wrong + [count] + info)
    else:
        note = '; '.join([('everything worked' if of and compared == of else 'the page worked') + ', ' + count] + info)
    was = previous.get('models') if isinstance(previous, dict) else None
    was = was if isinstance(was, dict) else {}
    rows = {}
    for k, v in models.items():
        p = was.get(k)
        old = p.get('same_at') if isinstance(p, dict) else None
        kept = isinstance(old, (int, float)) and not isinstance(old, bool) and math.isfinite(old) and old <= now
        rows[k] = {**v, 'same_at': now if v['state'] == 'same' else old if kept else None}
    return dict(at=now, ok=not wrong, note=note, of=of, compared=compared, models=rows)


def main(where, out, pics=None, previous=None):
    from playwright.sync_api import sync_playwright  # only a real visit needs the browser
    url = where if where.startswith('http') else serve(where); wrong, info, models = [], [], {}
    with sync_playwright() as p:
        px = os.environ.get('HTTPS_PROXY')
        b = p.chromium.launch(channel='chrome', args=['--no-sandbox'], proxy={'server': px, 'bypass': '127.0.0.1'} if px else None); c = b.new_context(viewport={'width': 384, 'height': 760}, device_scale_factor=2, has_touch=True, is_mobile=True, color_scheme='dark', timezone_id='Asia/Muscat')
        pg = c.new_page(); err, refused = [], []
        pg.on('pageerror', lambda e: err.append(str(e))); pg.on('response', lambda r: refused.append(r.status) if 'open-meteo' in r.url and r.status >= 400 else None)
        pg.goto(url, wait_until='load', timeout=60000)
        for area, name in (('sifah', 'Al Sifah'), ('fahl', 'Al Fahl'), ('qurayyat', 'Qurayyat')):
            if area != 'sifah':
                pg.select_option('#area', area); pg.wait_for_timeout(150)
            ready(pg)
            L = pg.evaluate(LOOK); q = pg.evaluate(CELLS); rows = pg.locator('.g tbody tr').count()
            if rows != 16 or q['n'] < 50:
                wrong.append(f'{name}: only {q["n"]} of 64 hours have a number')
            if q['bad']:
                wrong.append(f'{name}: {len(q["bad"])} averages do not add up')
            out_ = [k for k, v in L.items() if not v['use'] and v['why'] != 'none']
            if out_:  # one late model is the page doing its job; many at once is a fault
                (wrong if len(out_) > 3 else info).append(f'{name}: {len(out_)} model{"s" * (len(out_) > 1)} left out ({"; ".join(k + ": " + L[k]["why"] for k in out_)[:200]})')
            for k, v in L.items():
                m = models.setdefault(k, dict(state='none', n=0, off=0, spare=False, at=int(time.time() * 1000)))
                m['n'] += v['n']; m['off'] += v['off']; m['spare'] |= v['spare']
                if v['state'] == 'bad' or (v['state'] != 'none' and m['state'] == 'none'):
                    m['state'] = v['state']
            print(f"{name}: {' '.join(pg.inner_text('#mod').split())} | {pg.inner_text('#when')} | {q['n']} averages checked, {len(q['bad'])} wrong | {pg.inner_text('#msg') or 'no notice'}")
        pg.click('.g tbody tr:nth-child(3) button'); pg.wait_for_selector('.days')
        if pg.locator('.pic svg path.cl').count() != 1 or pg.locator('.d tbody tr').count() != 15:
            wrong.append('the day screen is incomplete')
        pg.go_back(); pg.wait_for_selector('.g')
        if pics:
            pg.screenshot(path=f'{pics}/page.png')
        b.close()
    if err:
        wrong.append('the page reported an error: ' + err[0][:120])
    got = result(models, wrong, info, refused, earlier(previous), int(time.time() * 1000))
    pathlib.Path(out).write_text(json.dumps(got, separators=(',', ':')))
    print('RESULT:', 'fine' if got['ok'] else 'NOT FINE', '|', got['note'])
    print('same as the owner:', ', '.join(f"{k} {v['n']}" for k, v in got['models'].items() if v['state'] == 'same'), '| not compared:', ', '.join(k for k, v in got['models'].items() if v['state'] != 'same'))
    return 0 if got['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
