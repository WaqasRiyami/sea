"""At sea: the page must open with no signal, and with very weak signal, after one visit with a connection."""
import functools, http.server, threading, time
from bench import *


def main(p):
    C = Tally('Offline'); wait = {'s': 0}

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(s, *a): pass

        def do_GET(s):
            time.sleep(wait['s']); super().do_GET()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(SITE))); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_port}/'
    b = p.chromium.launch(channel='chrome', args=['--no-sandbox', '--no-proxy-server']); c = b.new_context(viewport={'width': 384, 'height': 760}, timezone_id='Asia/Muscat', color_scheme='dark'); B = Bench(); c.route('**/*open-meteo.com/**', B.handle); pg = B.pg = c.new_page()
    pg.on('pageerror', lambda e: B.err.append(str(e))); pg.add_init_script('window.FAST=50'); pg.clock.install(time=NOW)
    pg.goto(url); B.ready()
    for _ in range(100):
        k = pg.evaluate("()=>caches.keys().then(a=>a.length?caches.open(a[0]).then(c=>c.keys()).then(r=>[a[0],r.map(x=>new URL(x.url).pathname)]):null)")
        if k and len(k[1]) >= 7:
            break
        time.sleep(.1)
    C.say(k and k[0] != 'sea-dev' and '/' in k[1] and sum('fonts' in x for x in k[1]) == 4, 'one visit keeps the page and its letters on the phone', k)
    pg.reload(); B.ready(); n = B.counts()[:4]
    wait['s'] = 12; B.net = False; t = time.time(); pg.reload(wait_until='commit'); pg.wait_for_selector('.g', timeout=20000); t = time.time() - t; B.ready(); C.say(t < 6 and B.counts()[:4] == n, 'very weak signal: opens within seconds', f'{t:.1f} s'); wait['s'] = 0
    srv.shutdown(); srv.server_close(); t = time.time(); pg.goto(url + '#2026-12-26'); pg.reload(); B.ready(); C.say(pg.inner_text('.dh h2') == 'Sat 26 Dec' and 'saved copy from' in B.msg(), 'no signal at all: opens on the asked day, says how old it is', B.msg())
    C.say(pg.evaluate("()=>document.fonts.ready.then(()=>[...document.fonts].filter(f=>f.status==='loaded').length)") >= 3, 'letters look the same offline'); q = pg.inner_text('.facts'); C.say(re.search(r'High tide, about\s+\d\d:\d\d', q), 'tide works offline', q.replace('\n', ' ')[:110]); C.say(not B.err, 'no page errors', B.err[:2]); b.close()
    return C.end()


if __name__ == '__main__':
    with sync_playwright() as p:
        raise SystemExit(main(p))
