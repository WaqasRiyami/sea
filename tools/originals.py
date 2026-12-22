"""Reads every weather agency's OWN files for the run the page is showing, at the page's own grid points.
The page compares them with its live numbers and shows a tick, or a warning in pink.
Usage: originals.py OUT.json [PREVIOUS.json] [BACKUP.json]"""
import bz2, io, json, math, re, sys, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
import eccodes as ec, numpy as np
from sea import *
import bulk

P = page()
SEA, AIR = {m['id']: m for m in P['WAVE']}, {m['id']: m for m in P['WIND']}


def points(mid):
    k = 'w' if mid in SEA else 'x'
    return {a: v[k][mid] for a, v in P['AREAS'].items() if mid in v[k]}


ONE = threading.Lock()  # the GRIB library takes one caller at a time


def grib(b, pts):
    with ONE:
        return _grib(b, pts)


def _grib(b, pts):
    """All messages in b: (what, level) -> value at each point. Works for regular and Gaussian grids."""
    out, at = {}, 0
    while at < len(b):
        i = b.find(b'GRIB', at)
        if i < 0:
            break
        n = int.from_bytes(b[i + 8:i + 16], 'big')
        h = ec.codes_new_from_message(b[i:i + n]); at = i + n
        g = lambda k: ec.codes_get(h, k)
        key = (g('discipline'), g('parameterCategory'), g('parameterNumber'), g('level'))
        ec.codes_set(h, 'missingValue', 1e20)
        if g('gridType') == 'regular_ll' and g('Ni') * g('Nj') > 1e5:
            v = ec.codes_get_values(h); nx, ny = g('Ni'), g('Nj')
            la0, lo0 = g('latitudeOfFirstGridPointInDegrees'), g('longitudeOfFirstGridPointInDegrees')
            dy, dx = (g('latitudeOfLastGridPointInDegrees') - la0) / (ny - 1), g('iDirectionIncrementInDegrees')
            q = [float(v[round((la - la0) / dy) * nx + round(((lo - lo0) % 360) / dx) % nx]) for la, lo in pts]
        else:
            q = [ec.codes_grib_find_nearest(h, la, lo % 360)[0] for la, lo in pts]
            for z, (la, lo) in zip(q, pts):
                assert abs(z.lat - la) < .01 and abs((z.lon - lo + 180) % 360 - 180) < .01, ('another point', z.lat, z.lon, la, lo)
            q = [z.value for z in q]
        ec.codes_release(h)
        out[key] = [None if abs(x) > 1e19 else float(x) for x in q]
    return out


def many(f, T, n):
    with ThreadPoolExecutor(n) as ex:
        return [x for x in ex.map(f, T) if x]


# ---- NOAA: only the few numbers around Muscat, from NOAA's own small-area service
NOMADS = Slowly(1.6)
WANT = {'h': (10, 0, 3, 1), 'per': (10, 0, 11, 1), 'dir': (10, 0, 10, 1), 'sh': (10, 0, 8, 1), 'sp': (10, 0, 9, 1), 'sd': (10, 0, 7, 1)}


def nomads(script, folder, file, extra, pts):
    NOMADS.wait()
    b = get(f'https://nomads.ncep.noaa.gov/cgi-bin/{script}?dir={folder}&file={file}{extra}&subregion=&toplat=24.2&leftlon=58&rightlon=59.6&bottomlat=22.8', tries=3)
    return grib(b, pts) if b and b[:4] == b'GRIB' else None


def gfs_wave(mid, run):
    r, pts, res = utc(run), points(mid), '0p16' if '016' in mid else '0p25'

    def one(t):
        s = (t - run) // HOUR
        if s > 120 and s % 3:
            return None
        g = nomads('filter_gfswave.pl', f'%2Fgfs.{r:%Y%m%d}%2F{r:%H}%2Fwave%2Fgridded', f'gfswave.t{r:%H}z.global.{res}.f{s:03d}.grib2',
                   ''.join(f'&var_{v}=on' for v in ('HTSGW', 'PERPW', 'DIRPW', 'SWELL', 'SWPER', 'SWDIR')) + '&all_lev=on', list(pts.values()))
        if not g:
            return None
        one_, sw = {k[:3] + (0,): v for k, v in g.items()}, {}
        for k, v in g.items():  # partitions carry their number as the level; totals sit on the surface
            sw[k] = v
        f = lambda n: sw.get(WANT[n]) if n in ('sh', 'sp', 'sd') else one_.get(WANT[n][:3] + (0,))
        q = {n: f(n) for n in WANT}
        if q['h'] is None or q['sh'] is None:
            return None
        q['sh'] = [None if q['h'][i] is None else 0 if x is None else x for i, x in enumerate(q['sh'])]  # NOAA leaves a blank where there is no swell
        return t, q
    return many(one, slots(run + 1, run + 384 * HOUR - 1), 6), pts


def gfs_wind(mid, run):
    r, pts = utc(run), points(mid)

    def one(t):
        s = (t - run) // HOUR
        g = nomads('filter_gfs_sflux.pl', f'%2Fgfs.{r:%Y%m%d}%2F{r:%H}%2Fatmos', f'gfs.t{r:%H}z.sfluxgrbf{s:03d}.grib2', '&var_UGRD=on&var_VGRD=on&lev_10_m_above_ground=on', list(pts.values()))
        return g and (t, uv(g[0, 2, 2, 10], g[0, 2, 3, 10]))
    return many(one, slots(run + 1, run + 240 * HOUR, 3), 5), pts


def uv(u, v):
    return {'ws': [math.hypot(a, b) * 3.6 for a, b in zip(u, v)], 'wdir': [(math.degrees(math.atan2(a, b)) + 180) % 360 for a, b in zip(u, v)]}


# ---- ECMWF 25 km: ECMWF's open data
def ecmwf_open(mid, run):
    pts = points(mid)

    def one(t):
        r0, s = run, (t - run) // HOUR
        if utc(run).hour in (6, 18) and s > 144:  # the short runs stop there; later days come from the run before
            r0, s = run - 6 * HOUR, s + 6
        if s % 3 or (s > 144 and s % 6):
            return None
        r = utc(r0); q = {}
        for host in ('https://storage.googleapis.com/ecmwf-open-data', 'https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com'):
            b = f'{host}/{r:%Y%m%d}/{r:%H}z/ifs/0p25/wave/{r:%Y%m%d%H}0000-{s}h-wave-fc'
            ix = get(b + '.index', tries=2)
            if ix:
                break
        else:
            return None
        L = {j['param']: j for j in map(json.loads, ix.decode().splitlines())}
        for k, p in (('h', 'swh'), ('per', 'mwp'), ('dir', 'mwd')):
            x = get(b + '.grib2', f"{L[p]['_offset']}-{L[p]['_offset'] + L[p]['_length'] - 1}")
            if not x:
                return None
            q[k] = list(grib(x, list(pts.values())).values())[0]
        return t, q
    return many(one, slots(run + 1, run + 360 * HOUR - 1, 0), 6), pts


# ---- ECMWF 9 km: the control run ("all run at ~9km") drawn as real lines in ECMWF's own chart, so it can be read exactly
MONTHS = 'January February March April May June July August September October November December'.split()


def chart(la, lo):
    import pymupdf
    j = json.loads(get('https://charts.ecmwf.int/opencharts-api/v1/products/opencharts_meteogram/', epsgram='classical_wave', lat=la, lon=lo, station_name='check', format='pdf', timeout=90))
    p = pymupdf.open(stream=get(j['data']['link']['href']), filetype='pdf')[0]
    W = [(w[4], (w[1] + w[3]) / 2, w[0]) for w in p.get_text('words')]; txt = ' '.join(w[0] for w in W); G = p.get_drawings()
    m = re.search(r'(\d{1,2}) (\w+) (\d{4}) (\d\d) UTC', txt); pt = re.search(r'([\d.]+)°N ([\d.]+)°E', txt)
    run = int(dt.datetime(int(m[3]), MONTHS.index(m[2]) + 1, int(m[1]), int(m[4]), tzinfo=UTC).timestamp())
    assert abs(float(pt[1]) - la) < .011 and abs(float(pt[2]) - lo) < .011, ('another point', pt[0])
    flat = [(i[1], i[2]) for g in G for i in g['items'] if i[0] == 'l' and abs(i[1].y - i[2].y) < .02]
    col = {}
    for a, b in flat:  # the dotted line at every midnight gives the time scale
        if .3 < abs(a.x - b.x) < .5:
            x = round((a.x + b.x) / 2, 2); col[x] = col.get(x, 0) + 1
    X = sorted(x for x, n in col.items() if n > .6 * max(col.values())); x0, step = X[0], (X[-1] - X[0]) / (len(X) - 1)
    assert len(X) == 11 and max(abs(np.diff(X) - step)) < .05, X
    marks = sorted({round((a.y + b.y) / 2, 2) for a, b in flat if 4 < abs(a.x - b.x) < 8 and abs(max(a.x, b.x) - x0) < .6})
    L = [(min(marks, key=lambda k: abs(k - y)), float(w)) for w, y, x in W if re.fullmatch(r'\d+(\.\d+)?', w) and x0 - 29 < x < x0 - 2 and min(abs(k - y) for k in marks) < 2]
    titles = [(y, w) for w, y, x in W if w in ('Speed', 'height', 'Direction', 'Period')]; out = {}
    for y, w in titles:
        if w == 'Direction':
            continue
        end = min([z for z, _ in titles if z > y + 5] + [600]); lab = sorted((a, v) for a, v in L if y < a < end)
        line = [g for g in G if g.get('color') and [round(c, 2) for c in g['color']] == [0, 0, 1] and len(g['items']) > 10 and y < g['items'][0][1].y < end]
        assert len(lab) > 1 and len(line) == 1, (w, lab, len(line))
        k, c = np.polyfit([a for a, _ in lab], [v for _, v in lab], 1)
        assert max(abs(k * a + c - v) for a, v in lab) < .003 * abs(lab[0][1] - lab[-1][1]) + 1e-6, lab
        q = [line[0]['items'][0][1]] + [i[2] for i in line[0]['items']]
        out[w] = {run + round((a.x - x0) / step * 24) * HOUR: float(k * a.y + c) for a in q}
    return run, out


def ecmwf_chart(mid, run):
    pts, rows = points(mid), {}
    for a, p in pts.items():
        r, c = chart(*p)
        if r != run:
            raise LookupError(f'ECMWF still shows the chart of the {utc(r):%d %b %H}Z run')
        rows[a] = {t: {'h': v, 'per': c['Period'][t]} for t, v in c['height'].items()}
    return [(t, {k: [rows[a][t][k] for a in pts] for k in ('h', 'per')}) for t in sorted(rows['sifah'])], pts


class Differs(Exception):
    pass


def ecmwf_rebuild(mid, run):
    """ECMWF publishes its 9 km model on a 0.1 degree grid. That file can be rebuilt from the service's 9 km values around Muscat;
    when every rebuilt number equals ECMWF's, the 9 km values are ECMWF's own, and those at the page's points are passed on."""
    air = mid == 'ecmwf_ifs'; pts, r = points(mid), utc(run); lat = bulk.latitudes()
    V = [('wind_u_component_10m', '10u', .12), ('wind_v_component_10m', '10v', .12)] if air else [('wave_height', 'swh', .02), ('wave_period', 'mwp', .05)]
    circles = [y for y in range(2 * bulk.N) if 22.9 < lat[y] < 24.1]; F, vt = {}, None
    for v, _, _ in V:
        f, vt = bulk.run_file(MODEL_FILE[mid], run, v)
        for y in circles:
            dx = 360 / bulk.circle(y); a, b = int(57.9 / dx), int(59.8 / dx) + 1; s = bulk.before(y); F[v, y] = (a, dx, np.array(f[0, s + a:s + b, :], float))

    def around(la, lo):
        y = next(y for y in circles if lat[y] >= la > lat[y + 1]); w = (lat[y] - la) / (lat[y] - lat[y + 1])
        for yy, wy in ((y, 1 - w), (y + 1, w)):
            dx = 360 / bulk.circle(yy); x = int(lo / dx + 1e-9); q = lo / dx - x
            yield from ((wy * (1 - q), yy, x), (wy * q, yy, x + 1))

    def one(t):
        s, k = (t - run) // HOUR, vt.index(t); b = f"https://storage.googleapis.com/ecmwf-open-data/{r:%Y%m%d}/{r:%H}z/ifs/0p1/{'oper' if air else 'wave'}/{r:%Y%m%d%H}0000-{s}h-{'oper' if air else 'wave'}-fc-sfc"
        ix = get(b + '.index', tries=2)
        if not ix:
            return None
        L = {j['param']: j for j in map(json.loads, ix.decode().splitlines())}; box = [(round(la, 1), round(lo, 1)) for la in np.arange(23.1, 24, .1) for lo in np.arange(58.2, 59.5, .1)]
        for v, p, tol in V:
            x = get(b + '.grib2', f"{L[p]['_offset']}-{L[p]['_offset'] + L[p]['_length'] - 1}")
            if not x:
                return None
            for (la, lo), own in zip(box, list(grib(x, box).values())[0]):
                q = [(w, F[v, y][2][x_ - F[v, y][0], k]) for w, y, x_ in around(la, lo)]; q = [(w, z) for w, z in q if np.isfinite(z)]
                if own is not None and sum(w for w, _ in q) > .999:  # all four neighbours are sea
                    z = sum(w * z for w, z in q); gaps.append((abs(z - own) / tol, f'{p} at {la},{lo} for {utc(t):%d %b %H}Z: ECMWF {own:.3f}, service {z:.3f}'))
        val = lambda v, a: (lambda c: float(F[v, c[0]][2][c[1] - F[v, c[0]][0], k]))(where[a])
        if air:
            return t, uv([val(V[0][0], a) for a in pts], [val(V[1][0], a) for a in pts])
        return t, {'h': [val('wave_height', a) for a in pts], 'per': [val('wave_period', a) for a in pts]}
    where, gaps = {}, []
    for a, (la, lo) in pts.items():
        y = int(np.argmin(abs(lat - la))); where[a] = (y, round(lo / 360 * bulk.circle(y)))
    rows = many(one, few(run, 143)[:6 if air else 8], 3)
    if len(gaps) < 300:
        raise LookupError(f'only {len(gaps)} fine-grid numbers to compare')
    g = np.array([x for x, _ in gaps]); print(f'    {mid}: {len(g)} numbers of the fine-grid file rebuilt, typical gap {np.median(g) * V[0][2]:.4f}, largest {g.max() * V[0][2]:.4f}, beyond rounding {np.mean(g > 1):.1%}')
    if np.mean(g > 1) > .02 or g.max() > 3:
        raise Differs(max(gaps)[1])
    return rows, pts


def ecmwf_fine(mid, run):
    if mid == 'ecmwf_wam' and utc(run).hour in (0, 12):
        try:
            return ecmwf_chart(mid, run)
        except LookupError as e:
            print('   ', e, '- using the fine-grid file instead')
    return ecmwf_rebuild(mid, run)


# ---- Germany
def gwam(mid, run):
    r, pts = utc(run), points(mid)

    def one(j):
        t, (k, p) = j; s = (t - run) // HOUR
        b = get(f'https://opendata.dwd.de/weather/maritime/wave_models/gwam/grib/{r:%H}/{p}/GWAM_{p.upper()}_{r:%Y%m%d%H}_{s:03d}.grib2.bz2')
        return b and (t, k, list(grib(bz2.decompress(b), list(pts.values())).values())[0])
    V = {'h': 'swh', 'per': 'tm10', 'dir': 'mwd', 'sh': 'shts', 'sp': 'mpts', 'sd': 'mdts'}; got = {}
    for t, k, v in many(one, [(t, v) for t in slots(run + 1, run + 174 * HOUR, 0) for v in V.items()], 6):
        got.setdefault(t, {})[k] = v
    return [(t, q) for t, q in sorted(got.items()) if len(q) == 6], pts


ICON_CELL = {'sifah': 854611, 'fahl': 854789, 'qurayyat': 854620}


def few(run, reach):
    """Up to ten hours for files that can only be had whole: 04:00 and 10:00 on the next days, more hours when the run is short."""
    T = slots(run + 1, run + reach * HOUR); q = [t for t in T if (t - midnight()) % 86400 in (4 * HOUR, 10 * HOUR)]
    return (q if len(q) > 7 else T)[:10]


def icon(mid, run):
    r = utc(run)

    def one(t):
        s = (t - run) // HOUR; o = []
        for v in ('U_10M', 'V_10M'):
            b = get(f'https://opendata.dwd.de/weather/nwp/v1/m/icon/p/{v}/r/{r:%Y-%m-%dT%H}%3A00/s/PT{s:03d}H00M.grib2')
            if not b:
                return None
            h = ec.codes_new_from_message(b); x = ec.codes_get_values(h); ec.codes_release(h); o.append([float(x[i]) for i in ICON_CELL.values()])
        return t, uv(*o)
    return many(one, few(run, 118), 3), {a: points(mid)[a] for a in ICON_CELL}


# ---- Canada and the UK: only the wanted points
def gem(mid, run):
    pts = points(mid)

    def one(t):
        q = {}
        for k, l, f in (('ws', 'GDPS_15km_WindSpeed_10m', 3.6), ('wdir', 'GDPS_15km_WindDir_10m', 1)):
            for la, lo in pts.values():
                b = get('https://geo.weather.gc.ca/geomet', service='WMS', version='1.3.0', request='GetFeatureInfo', layers=l, query_layers=l, crs='EPSG:4326', width=3, height=3, i=1, j=1,
                        bbox=f'{la - .225:.4f},{lo - .225:.4f},{la + .225:.4f},{lo + .225:.4f}', info_format='application/json', time=f'{utc(t):%Y-%m-%dT%H:%M:%SZ}', dim_reference_time=f'{utc(run):%Y-%m-%dT%H:%M:%SZ}')
                x = json.loads(b)['features'][0] if b else None
                if not x or abs(x['geometry']['coordinates'][1] - la) > .01 or abs(x['geometry']['coordinates'][0] - lo) > .01:
                    return None
                q.setdefault(k, []).append(x['properties']['value'] * f)
        return t, q
    return many(one, few(run, 200), 3), pts


class Web(io.RawIOBase):
    """A file on the web, read in small pieces."""
    def __init__(s, url):
        s.u, s.p, s.c, s.B = url, 0, {}, 65536
        r = requests.head(url, timeout=60); r.raise_for_status(); s.n = int(r.headers['content-length'])
    readable = seekable = lambda s: True
    tell = lambda s: s.p

    def seek(s, o, w=0):
        s.p = [0, s.p, s.n][w] + o
        return s.p

    def readinto(s, b):
        n, o = min(len(b), s.n - s.p), b''
        while len(o) < n:
            k = (s.p + len(o)) // s.B
            if k not in s.c:
                s.c[k] = get(s.u, f'{k * s.B}-{min(s.n, (k + 1) * s.B) - 1}')
            q = s.p + len(o) - k * s.B; o += s.c[k][q:q + n - len(o)]
        b[:n] = o; s.p += n
        return n


def ukmo(mid, run):
    import h5py
    pts, r = points(mid), utc(run)

    def one(t):
        s, q = (t - run) // HOUR, {}
        for k, v, n, f in (('ws', 'wind_speed_at_10m', 'wind_speed', 3.6), ('wdir', 'wind_direction_at_10m', 'wind_from_direction', 1)):
            try:
                h = h5py.File(io.BufferedReader(Web(f'https://met-office-atmospheric-model-data.s3.eu-west-2.amazonaws.com/global-deterministic-10km/{r:%Y%m%dT%H%MZ}/{utc(t):%Y%m%dT%H%MZ}-PT{s:04d}H00M-{v}.nc'), 65536), 'r')
            except requests.HTTPError:
                return None
            q[k] = [float(h[n][round((la + 90) / .09375), round((lo + 180) / .140625)]) * f for la, lo in pts.values()]
        return t, q
    return many(one, few(run, 60 if r.hour in (6, 18) else 143), 3), pts


# ---- France: ARPEGE is published in files of some 260 MB. The small label in front of every field says what it is and where the next one starts.
def arpege(mid, run):
    r, pts, T = utc(run), points(mid), few(run, 100)

    def label(b):
        p = 16
        while p < len(b) - 30:
            if b[p + 4] == 4:
                return b[p + 9], b[p + 10], int.from_bytes(b[p + 18:p + 22], 'big'), b[p + 22], int.from_bytes(b[p + 24:p + 28], 'big')
            p += int.from_bytes(b[p:p + 4], 'big')

    def part(q):
        name, a, z = q; want = {(t - run) // HOUR: t for t in T if a <= (t - run) // HOUR <= z}; url = f'https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net/pnt/{r:%Y-%m-%dT%H}:00:00Z/arpege/025/SP1/arpege__025__SP1__{name}__{r:%Y-%m-%dT%H}:00:00Z.grib2'; at, got = 0, {}
        while want and len(got) < 2 * len(want):
            b = get(url, f'{at}-{at + 255}', tries=2)
            if not b or b[:4] != b'GRIB':
                break
            n = int.from_bytes(b[8:16], 'big'); cat, num, step, lev, m = label(b)
            if cat == 2 and num in (0, 1) and (lev, m) == (103, 10) and step in want:  # direction and speed 10 m above the ground
                got[step, num] = list(grib(get(url, f'{at}-{at + n - 1}'), list(pts.values())).values())[0]
            at += n
        return [(want[s], {'ws': [v * 3.6 for v in got[s, 1]], 'wdir': got[s, 0]}) for s in want if (s, 0) in got and (s, 1) in got]
    return [x for q in many(part, [('000H024H', 0, 24), ('025H048H', 25, 48), ('049H072H', 49, 72), ('073H102H', 73, 102)], 4) for x in q], pts


# ---- France (Copernicus Marine): point readings from its map service, which always shows its newest forecast
def mfwam(mid, run):
    pts = points(mid); V = {'h': 'VHM0', 'per': 'VTM10', 'dir': 'VMDR', 'sh': 'VHM0_SW1', 'sp': 'VTM01_SW1', 'sd': 'VMDR_SW1'}
    lay = 'GLOBAL_ANALYSISFORECAST_WAV_001_027/cmems_mod_glo_wav_anfc_0.083deg_PT3H-i_202411/'

    def one(j):
        t, k, a = j; la, lo = (x - 1 / 24 + 1e-4 for x in pts[a]); s = 180 / 2 ** 10; c, r = int((lo + 180) // s), int((90 - la) // s)  # the service names each cell by its corner
        b = get(f'https://wmts.marine.copernicus.eu/teroWmts?SERVICE=WMTS&VERSION=1.0.0&REQUEST=GetFeatureInfo&LAYER={lay}{V[k]}&STYLE=&TILEMATRIXSET=EPSG:4326&TILEMATRIX=10&TILEROW={r}&TILECOL={c}'
                f'&I={int((lo + 180 - c * s) / s * 256)}&J={int((90 - la - r * s) / s * 256)}&INFOFORMAT=application/json&time={utc(t):%Y-%m-%dT%H:%M:%SZ}', tries=3)
        try:
            return t, k, a, json.loads(b)['features'][0]['properties'].get('value')
        except (TypeError, KeyError, IndexError, ValueError):
            return None
    got = {}
    for t, k, a, v in many(one, [(t, k, a) for t in slots(run + 1, run + 240 * HOUR, 0) for k in V for a in pts], 10):
        got.setdefault(t, {}).setdefault(k, {})[a] = v
    return [(t, {k: [q.get(k, {}).get(a) for a in pts] for k in V}) for t, q in sorted(got.items())], pts


MODEL_FILE = {m['id']: m['file'] for m in P['WAVE'] + P['WIND']}
READ = {'ecmwf_wam': ecmwf_fine, 'ecmwf_wam025': ecmwf_open, 'ncep_gfswave016': gfs_wave, 'ncep_gfswave025': gfs_wave, 'gwam': gwam, 'meteofrance_wave': mfwam,
        'ecmwf_ifs': ecmwf_rebuild, 'gfs_global': gfs_wind, 'icon_global': icon, 'meteofrance_arpege_world': arpege, 'gem_global': gem, 'ukmo_global_deterministic_10km': ukmo}
DP = {'h': 3, 'sh': 3, 'per': 2, 'sp': 2, 'dir': 1, 'sd': 1, 'ws': 2, 'wdir': 1}


def shaped(rows, pts):
    rows.sort(key=lambda r: r[0]); out = {}
    for i, a in enumerate(pts):
        out[a] = {'t': [t // HOUR for t, _ in rows], **{k: [None if q[k][i] is None else round(q[k][i], DP[k]) for _, q in rows] for k in rows[0][1]}}
    return out


def agrees(mid, areas, backup):
    """Copernicus shows only its newest forecast. If the service still holds the one before, wait instead of raising a false alarm."""
    n = off = 0
    for a, w in areas.items():
        b = ((backup or {}).get('areas', {}).get(a) or {}).get(mid)
        if not b:
            continue
        ix = {t: i for i, t in enumerate(backup['time'])}
        for j, t in enumerate(w['t']):
            i = ix.get(f'{dt.datetime.fromtimestamp((t + 4) * HOUR, UTC):%Y-%m-%dT%H:00}')
            x, y = (b['hourly']['wave_height'][i] if i is not None else None), w['h'][j]
            if x is not None and y is not None:
                n += 1; off += abs(x - y) > .0151
    return n > 20 and off < .02 * n


def main(out, prev=None, backup=None, only=None):
    load = lambda p: json.loads(pathlib.Path(p).read_text()) if p and pathlib.Path(p).exists() else {}
    old, spare = load(prev).get('models', {}), load(backup); res = {}

    def one(mid):
        m, f, t0, have = SEA.get(mid) or AIR[mid], READ[mid], time.time(), old.get(mid); run = None
        try:
            run = meta(m['file'], mid in SEA)['run']
            if have and have['run'] == run * 1000 and not have.get('differs'):
                res[mid] = have; return f'{utc(run):%d %b %H}Z already read'
            rows, pts = f(mid, run); least = 6 if mid == 'ecmwf_ifs' else 8
            if len(rows) < least:
                raise LookupError(f'only {len(rows)} hours available so far')
            areas = shaped(rows, pts)
            if mid == 'meteofrance_wave' and spare and not agrees(mid, areas, spare):
                raise LookupError('Copernicus shows another run than the service, waiting')
            res[mid] = dict(run=run * 1000, read=now_ms(), areas=areas)
            return f'{utc(run):%d %b %H}Z read, {len(rows)} hours, {sum(v is not None for w in areas.values() for k, q in w.items() if k != "t" for v in q)} numbers, {time.time() - t0:.0f} s'
        except Differs as e:
            res[mid] = dict(run=run * 1000, read=now_ms(), areas={}, differs=str(e))
            return f'DIFFERS {e}'
        except Exception as e:
            if have:
                res[mid] = have
            return f'not now: {e}' if isinstance(e, LookupError) else f'PROBLEM {traceback.format_exc(limit=3)}'

    noaa = [i for i in READ if 'gfs' in i]; want = [i for i in READ if not only or i in only.split(',')]
    with ThreadPoolExecutor(2) as ex:  # NOAA asks for few requests a minute, so it gets a lane of its own
        for lane in [ex.submit(lambda L: [print(f'{i:32s} {one(i)}', flush=True) for i in L if i in want], L) for L in (noaa, [i for i in READ if i not in noaa])]:
            lane.result()
    pathlib.Path(out).write_text(json.dumps(dict(made=now_ms(), models={i: res[i] for i in READ if i in res}), separators=(',', ':')))


if __name__ == '__main__':
    main(*sys.argv[1:])
