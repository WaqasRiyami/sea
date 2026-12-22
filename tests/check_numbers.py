"""Works out every number on every screen a second time, written apart from the page's own code, and compares the two."""
import math, re
import numpy as np, ephem
from bench import *

HR = [1, 4, 7, 10, 13, 16, 19, 22]
DAYS = [(NOW.date() + dt.timedelta(i)).isoformat() for i in range(16)]
STEP = {'h': [0, .5, .75, 1, 1.25, 1.5, 2], 'sh': [0, .25, .5, .75, 1, 1.25, 1.5], 'sp': [0, 4, 5, 6, 7, 9, 11], 'pw': [0, 1, 2, 4, 7, 11, 16], 'ws': [0, 10, 15, 20, 25, 30, 40], 'wg': [0, 10, 15, 20, 25, 30, 40]}
GAP = {'h': .5, 'sh': .5, 'sp': 3, 'pw': 3, 'ws': 12, 'wg': 20}  # the corner shows from this distance between lowest and highest
DP = {'h': 2, 'sh': 2, 'sp': 1, 'pw': 1, 'ws': 0, 'wg': 0, 'wp': 1, 'rain': 1, 'p': 0, 'vis': 0}
LL = {'sifah': (23.43, 58.825), 'fahl': (23.69, 58.51), 'qurayyat': (23.29, 58.96)}
PAIR = dict(ecmwf_wam='ecmwf_ifs', ecmwf_wam025='ecmwf_ifs', ncep_gfswave016='gfs_global', ncep_gfswave025='gfs_global', gwam='icon_global', meteofrance_wave='meteofrance_arpege_world')
FILE = dict(ecmwf_wam='ecmwf_wam', ecmwf_wam025='ecmwf_wam025', ecmwf_ifs='ecmwf_ifs', ukmo_global_deterministic_10km='ukmo_global_deterministic_10km')
A = lambda x: np.array([np.nan if v is None else float(v) for v in x])


def wave(a, m, box=None):
    """What the page should make of one wave model: numbers for the averages, and the model's own published ones."""
    box = box or F['waves']; h = {k: A(v) for k, v in box[f'{a}|{m}']['hourly'].items() if k != 'time'}; t = box[f'{a}|{m}']['hourly']['time']
    if a == 'sifah' and m == 'ncep_gfswave025':  # same NOAA cell as the 16 km point, which keeps NOAA's true blanks
        g = {k: A(v) for k, v in box['sifah|ncep_gfswave016']['hourly'].items() if k != 'time'}; same = abs(g['wave_height'] - h['wave_height']) < .015
        h = {k: np.where(same, g[k], np.nan) if k.startswith(('wind_wave', 'swell', 'secondary', 'tertiary')) else v for k, v in h.items()}
    H = np.where(h['wave_height'] > 0, h['wave_height'], np.nan); P = np.where((h['wave_period'] > 0) & ~np.isnan(H), h['wave_period'], np.nan); D = np.where(np.isnan(H), np.nan, h['wave_direction'])
    sw = [p for p in ('', 'secondary_', 'tertiary_') if p + 'swell_wave_height' in h]; T = P; peak = 'gfs' in m
    with np.errstate(all='ignore'):
        if peak:
            parts = ['wind_wave'] + [p + 'swell_wave' for p in sw]; E = np.nan_to_num(np.array([h[p + '_height'] for p in parts])) ** 2; Q = np.nan_to_num(np.array([h[p + '_period'] for p in parts])); E = np.where(Q > 0, E, 0)
            T = np.where(np.isnan(P), np.nan, np.where(E.sum(0) > .5 * H ** 2, .9 * (E * Q).sum(0) / E.sum(0), .9 * P))
        o = dict(h=H, wp=T, wd=D, pw=.49 * H ** 2 * T); own = dict(h=H, wp=P, wd=D, pw=o['pw'])
        if sw:
            e = np.nan_to_num(np.array([h[p + 'swell_wave_height'] for p in sw])) ** 2; q = np.nan_to_num(np.array([h[p + 'swell_wave_period'] for p in sw])); w = e.sum(0); has = ~np.isnan(h['swell_wave_height']) & ~np.isnan(H)
            o['sh'] = np.where(has, np.sqrt(w), np.nan); o['sp'] = np.where(has & (w > 0), (e * q).sum(0) / w * (.9 if peak else 1), np.nan)
            o['sd'] = np.where(has & (w > 0), np.array([h[p + 'swell_wave_direction'] for p in sw])[e.argmax(0), np.arange(len(w))], np.nan)
            z = has & (h['swell_wave_height'] > 0); own['sh'] = np.where(has, h['swell_wave_height'], np.nan); own['sp'] = np.where(z, h['swell_wave_period'], np.nan); own['sd'] = np.where(z, h['swell_wave_direction'], np.nan)
    return dict(t=t, avg=o, own=own)


def wind(a, m, box=None):
    h = (box or F['wind'])[f'{a}|{m}']['hourly']; n = len(h['time']); g = lambda k: A(h.get(k) or [None] * n)
    r = g('precipitation'); rain = np.array([r[i + 1:i + 4].sum() if i + 4 <= n else np.nan for i in range(n)])
    o = dict(ws=g('wind_speed_10m'), wg=g('wind_gusts_10m'), wdir=g('wind_direction_10m'), p=g('pressure_msl'), rain=rain, vis=g('visibility') / 1000); return dict(t=h['time'], avg=o, own=o)


def at(W, kind, f, d, hr):
    k = f'{d}T{hr:02d}:00'; o = []
    for w in W.values():
        if f in w[kind] and k in w['t']:
            v = w[kind][f][w['t'].index(k)]
            if not np.isnan(v):
                o.append(float(v))
    return o


def near(txt, v, dp):
    if not re.fullmatch(r'[−+-]?[\d.]+', txt):
        return False
    return abs(float(txt.replace('−', '-').replace('+', '')) - v) <= .5 * 10 ** -dp + 1e-6 + 1e-9 * abs(v)


digits = lambda v, dp: 0 if v >= 99.95 else 1 if v >= 9.995 and dp > 1 else dp
utc_of = lambda d, h: dt.datetime.fromisoformat(d).replace(tzinfo=MU) + dt.timedelta(hours=h)
gone = lambda d, h: utc_of(d, h) + dt.timedelta(hours=3) < NOW
shade = lambda f, txt: max(i for i, s in enumerate(STEP[f]) if float(txt) >= s) if re.fullmatch(r'[\d.]+', txt) else '?'  # by the number as printed
PT = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']


def between(m, d, h):
    """Is this hour missing from the owner's own list of forecast hours?"""
    if m not in FILE:
        return False
    run = dt.datetime.fromtimestamp(F['meta'][FILE[m]]['last_run_initialisation_time'], dt.timezone.utc); main = run - dt.timedelta(hours=6 if run.hour in (6, 18) else 0); t = utc_of(d, h)
    reach = 66 if m.startswith('ukmo') and run != main else 144
    if (t - run).total_seconds() <= reach * 3600 or (t - main).total_seconds() <= 144 * 3600:
        return False
    return (t - main).total_seconds() / 3600 % 6 != 0


def check_avg(C, c, f, v, d, h, *w):
    t, cl = c
    if not v:
        C(t == '–', *w, d, h, t, 'none'); return
    m = np.mean(v); x = re.fullmatch(r'([\d.]+) (\d)(, models far apart)?', t); s = max(v) - min(v); wide = len(v) > 1 and s >= GAP[f] - 1e-9
    C(bool(x) and near(x[1], m, digits(m, DP[f])) and int(x[2]) == len(v), *w, d, h, t, round(m, 3), len(v))
    k = cl.split(); C(k[0] == ('o' if gone(d, h) else f'k{shade(f, x[1]) if x else "?"}'), *w, 'shade', d, h, cl, round(m, 3)); C(('x' in k) == wide == bool(x and x[3]), *w, 'mark', d, h, cl, t, wide)


def check_rng(C, c, dp, v, d, h, *w):
    t = c[0]
    if not v:
        C(t == '–', *w, d, h, t, 'none'); return
    x = re.fullmatch(r'([\d.]+)(?:–([\d.]+))? (\d)(, models far apart)?', t)  # one number when lowest and highest print the same
    C(bool(x) and near(x[1], min(v), digits(min(v), dp)) and near(x[2] or x[1], max(v), digits(max(v), dp)) and x[1] != x[2] and int(x[3]) == len(v), *w, d, h, t, min(v), max(v), len(v))


def check_one(C, c, f, v, m, d, h, *w):
    t, cl = c
    if not v:
        C(t == '–', *w, m, d, h, t, 'none'); return
    C(near(t.lstrip('≈'), v[0], digits(v[0], DP[f])), *w, m, d, h, t, v[0]); C(t.startswith('≈') == between(m, d, h), *w, m, 'filled in', d, h, t)
    if f in STEP:
        C(cl.split()[0] == ('o' if gone(d, h) else f"k{shade(f, t.lstrip('≈'))}"), *w, m, 'shade', d, h, cl, v[0])


def check_dir(C, c, v, d, h, *w):
    t, cl = c
    if not v:
        C(t == '–', *w, d, h, t); return
    z = np.exp(1j * np.radians(v)).mean(); m, r = np.degrees(np.angle(z)) % 360, abs(z); ok = {'mixed'} if len(v) > 1 and r < .3 else {PT[int(((m + e) / 22.5 + .5) // 1) % 16] for e in (-.1, 0, .1)}; x = t.split()
    C(x[0] in ok or abs(r - .3) < 1e-3, *w, d, h, t, round(m), round(r, 2)); C(len(v) == 1 or (('x' in cl.split()) == (r < .7)) or abs(r - .7) < 1e-3, *w, 'mark', d, h, cl, round(r, 2))


def day_rows(C, B, X, W, a, d, kind, one=None):
    """The two tables of the day screen."""
    pg = B.pg; T = pg.eval_on_selector_all('.d:not(.bs) tbody tr', 'r=>r.map(x=>[x.cells[0].firstChild.data.trim(),[...x.cells].slice(1).map(c=>[c.textContent.trim(),c.className])])'); G = {n: c for n, c in T}; hrs = HR if len(T[0][1]) == 8 else [4, 7, 10, 13]
    names = {'Wave height': ('h', W), 'Swell': ('sh', W), 'Swell period': ('sp', W), 'Power': ('pw', W), 'Wave period': ('wp', W), 'Waves from': ('wd', W), 'Swell from': ('sd', W), 'Wind': ('ws', X), 'Gusts': ('wg', X), 'Wind from': ('wdir', X), 'Rain': ('rain', X), 'Pressure': ('p', X), 'Visibility': ('vis', X)}
    want = 15 if one is None or one[0] else 8; C(len(T) == want, a, d, kind, 'rows', len(T))
    for n, (f, box) in names.items():
        if n not in G:
            C(one is not None and not one[0] and box is W, a, d, n, 'row missing'); continue
        for c, h in zip(G[n], hrs):
            w = (a, kind, n)
            if one is not None:
                m = one[0] if box is W else one[1]; v = at({m: box[m]}, 'own', f, d, h)
                if f in ('wd', 'sd', 'wdir'):
                    check_dir(C, c, v, d, h, *w, m)
                else:
                    check_one(C, c, f, v, m, d, h, *w)
                continue
            v = at(box, 'avg', f, d, h)
            if f in ('wd', 'sd', 'wdir'):
                check_dir(C, c, v, d, h, *w); C(not v or int(c[0].split()[1].strip(',')) == len(v), *w, 'count', d, h, c, len(v))
            elif kind == 'rng':
                check_rng(C, c, DP[f], v, d, h, *w)
            elif f in STEP:
                check_avg(C, c, f, v, d, h, *w)
            else:
                C((c[0] == '–') if not v else (near(c[0].split()[0], np.mean(v), DP[f]) and int(c[0].split()[1]) == len(v)), *w, d, h, c, v and np.mean(v))
    S = F['sst'][a]['hourly']
    for c, h in zip(G['Sea temp'], hrs):
        k = f'{d}T{h:02d}:00'; v = S['sea_surface_temperature'][S['time'].index(k)] if k in S['time'] else None; C(c[0] == '–' if v is None else near(c[0], v, 1), a, 'sea temp', d, h, c, v)
    for c, h in zip(G['Tide level'], hrs):
        v = tide(a, utc_of(d, h)); C(near(c[0], v, 1), a, 'tide', d, h, c, round(v, 3))


full_day = lambda B: B.pg.evaluate('()=>SEA.S.full')


def beside(C, B, a, d, *models):
    """The table with the agency's own numbers, against the file it came from."""
    T = {r[0]: r[1] for r in B.pg.eval_on_selector_all('.bs tbody tr', 'r=>r.map(x=>[x.cells[0].firstChild.data.trim(),[...x.cells].slice(1).map(c=>c.textContent)])')}; seen, some = 0, False
    for n, f, m in (('Wave height', 'h', models[0]), ('Swell', 'sh', models[0]), ('Swell period', 'sp', models[0]), ('Wind', 'ws', models[1])):
        w = F['originals']['models'][m]['areas'].get(a, {}); want = {}
        for j, t in enumerate(w.get('t', [])):
            x = dt.datetime.fromtimestamp(t * 3600, MU)
            if f in w and x.date().isoformat() == d and w[f][j] is not None and not (f == 'sp' and not w['sh'][j]):
                want[x.hour] = w[f][j]
        c = T.get(n, ['–'] * 8); hrs = HR if len(c) == 8 or n not in T and full_day(B) else [4, 7, 10, 13]; seen += n in T; some |= any(h in want for h in hrs)
        for t, h in zip(c, hrs):
            C((t == '–') if h not in want else near(t, want[h], digits(want[h], DP[f])), a, m, 'own file', n, d, h, t, want.get(h))
    C((seen > 0) == some, a, models, 'own file shown', d, seen)


TIDE = json.loads(re.search(r'const TIDE=(\{.*\});', (HERE.parent / 'tide.js').read_text())[1].replace('speed:', '"speed":').replace('year:', '"year":'))
SHIFT = {'sifah': (4, 1.03), 'fahl': (9, 1.06), 'qurayyat': (0, 1)}


def tide(a, t):
    late, by = SHIFT[a]; t = t - dt.timedelta(minutes=late); t = t.astimezone(dt.timezone.utc); h = (t - dt.datetime(t.year, 1, 1, tzinfo=dt.timezone.utc)).total_seconds() / 3600; r = np.array(TIDE['year'][str(t.year)]).reshape(-1, 2)
    return by * float((r[:, 0] / 1000 * np.cos(np.radians(np.array(TIDE['speed']) * h - r[:, 1]))).sum())


def turns(a, d):
    """High and low waters, found minute by minute."""
    t0 = utc_of(d, 0); v = {i: tide(a, t0 + dt.timedelta(minutes=i)) for i in range(-12, 1453)}; o = {'hi': [], 'lo': []}
    for i in range(-11, 1452):
        near_ = [v[k] for k in range(max(-12, i - 40), min(1452, i + 40) + 1)]
        if v[i] == max(near_) or v[i] == min(near_):
            if -11 < i < 1451 and (v[i] - v[i - 1]) * (v[i + 1] - v[i]) <= 0:
                o['hi' if v[i] == max(near_) else 'lo'].append(i)
    return o


def main(p):
    C = Tally('Numbers'); mins = lambda s: int(s[:2]) * 60 + int(s[3:])
    B = Bench(); pg = B.open(p, 384, 900)
    for a in AREAS:
        B.do('tab:h'); B.do('view:avg'); B.area(a); W = {m: wave(a, m) for m in WAVE if f'{a}|{m}' in F['waves']}; X = {m: wind(a, m) for m in WIND}; n0 = C.n
        for full in (False, True):
            if full:
                B.do('full')
            hrs = HR if full else [4, 7, 10, 13]
            for f in ('h', 'sh', 'sp', 'pw', 'ws'):
                box = X if f == 'ws' else W; B.do('tab:' + f)
                for kind in ('avg', 'rng') if full else ('avg',):
                    B.do('view:' + kind); T = B.cells(); C(len(T) == 16 and all(len(r) == len(hrs) for r in T), a, f, kind, 'table size', len(T))
                    for r, d in zip(T, DAYS):
                        for c, h in zip(r, hrs):
                            v = at(box, 'avg', f, d, h); check_avg(C, c, f, v, d, h, a, f) if kind == 'avg' else check_rng(C, c, DP[f], v, d, h, a, f, 'range')
                if full:
                    B.do('view:one'); L = pg.eval_on_selector_all('#one option', 'o=>o.map(x=>[x.value,x.disabled])'); C([m for m, _ in L] == list(box) and [m for m, no in L if no] == ([m for m in box if m.startswith('ecmwf')] if f in ('sh', 'sp') else []), a, f, 'models offered', L)
                    C(not pg.evaluate("()=>document.querySelector('#one').selectedOptions[0].disabled"), a, f, 'opens on a model that has numbers')
                    for m in [m for m, no in L if not no]:
                        pg.select_option('#one', m); C(pg.input_value('#one') == m, a, f, m, 'picked'); told = 0
                        for r, d in zip(B.cells(), DAYS):
                            if len(r) == 1:  # one line across: where this model ends
                                told += 1; days_ = [q for q in DAYS if any(at({m: box[m]}, 'own', 'ws' if f == 'ws' else 'h', q, h) for h in hrs)]; t = dt.date.fromisoformat(days_[-1])
                                C(r[0][0].endswith(f' ends on {t:%a} {t.day} {t:%b}') and d == next(q for q in DAYS + ['none'] if q > days_[-1]), a, f, m, 'end', d, r); continue
                            for c, h in zip(r, hrs):
                                check_one(C, c, f, at({m: box[m]}, 'own', f, d, h), m, d, h, a, f)
                        C(told <= 1, a, f, m, 'said once', told)
                    B.do('view:avg')
        # the day screens
        B.do('tab:h')
        for i, d in enumerate(DAYS):
            B.do(f'day:{d}'); day_rows(C, B, X, W, a, d, 'avg')
            q = pg.eval_on_selector_all('.facts dd', 'x=>x.map(e=>e.innerText)'); r = turns(a, d)
            for k, txt in (('hi', q[2]), ('lo', q[3])):
                g = [mins(z) for z in txt.split(', ')] if txt != '–' else []; must = [z for z in r[k] if 3 < z < 1437]  # a turn at midnight may be listed on either day
                C(all(any(abs(x - y) <= 5 for y in r[k]) for x in g) and all(any(abs(x - y) <= 5 for x in g) for y in must), a, d, 'tide times', txt, r[k])
            o = ephem.Observer(); o.lat, o.lon = map(str, LL[a]); o.pressure = 0; o.date = ephem.Date(utc_of(d, 0).astimezone(dt.timezone.utc).replace(tzinfo=None)); g = lambda x: (lambda z: z.hour * 60 + z.minute + z.second / 60)(ephem.Date(x + 4 * ephem.hour).datetime())
            o.horizon = '-0:50'; e = [g(o.next_rising(ephem.Sun(), use_center=True)), g(o.next_setting(ephem.Sun(), use_center=True))]; o.horizon = '-6'; e = [g(o.next_rising(ephem.Sun(), use_center=True))] + e; s = [mins(z) for z in [q[0]] + q[1].split(', ')]
            C(all(abs(x - y) <= 1.6 for x, y in zip(s, e)), a, d, 'sun', q[:2], e)
            lit = ephem.Moon(ephem.Date(utc_of(d, 10).astimezone(dt.timezone.utc).replace(tzinfo=None))).phase; x = re.match(r'(\d+)% lit', q[4]); C(not x or abs(int(x[1]) - lit) < 1.6, a, d, 'moon', q[4], round(lit, 1)); C(bool(x) or q[4] in ('New moon', 'Half moon, growing', 'Full moon', 'Half moon, shrinking'), a, d, 'moon name', q[4]); C(not x or q[4].endswith('growing') == (ephem.next_full_moon(o.date) < ephem.next_new_moon(o.date)), a, d, 'growing or shrinking', q[4])
            if i in (1, 5, 9, 15):
                B.do('view:rng'); day_rows(C, B, X, W, a, d, 'rng'); B.do('view:one')
                for m in W:
                    pg.select_option('#one', m); day_rows(C, B, X, W, a, d, 'one', (m, PAIR[m])); beside(C, B, a, d, m, PAIR[m])
                B.do('tab:ws')
                for m in ('ukmo_global_deterministic_10km', 'gem_global'):
                    pg.select_option('#one', m); day_rows(C, B, X, W, a, d, 'one', (None, m))
                B.do('tab:h'); B.do('view:avg')
        pg.go_back(); pg.wait_for_timeout(60); B.do('full')
        # fishing words
        B.do('tab:fish'); T = B.cells()
        for r, d in zip(T, DAYS):
            w = [np.mean(v) for v in (at(X, 'avg', 'ws', d, h) for h in (4, 7, 10, 13)) if v]; o = ephem.Date(d.replace('-', '/') + ' 06:00'); s, mo = ephem.Sun(o), ephem.Moon(o); f = (float(ephem.Ecliptic(mo).lon - ephem.Ecliptic(s).lon) % (2 * math.pi)) / (2 * math.pi); lit = mo.phase / 100
            if len(w) < 4:
                C('No wind' in r[0][0], a, 'fishing', d, r); continue
            c = 1 - min(1, max(0, (np.mean(w) - 6) / 16)); g = [.5 * c + .5 * (.5 + .5 * math.cos(2 * math.pi * (f - .125))), .5 * c + .5 * (1 - lit), .5 * c + .5 * (.5 - .5 * math.cos(4 * math.pi * f))]
            for x, (lo, hi), t in zip([np.mean(g)] + g, [(.507, .725), (.468, .748), (.472, .763), (.461, .756)], r):
                C(t[0] == ('High' if x >= hi else 'Low' if x < lo else 'Medium') or min(abs(x - lo), abs(x - hi)) < .006, a, 'fishing', d, t, round(x, 3))
        print(f'  {a}: {C.n - n0} numbers', flush=True)
    C(not B.err, 'page errors', B.err[:3]); C(not B.lost, 'unknown addresses', B.lost[:3]); B.b.close(); return C.end()


if __name__ == '__main__':
    with sync_playwright() as p:
        raise SystemExit(main(p))
