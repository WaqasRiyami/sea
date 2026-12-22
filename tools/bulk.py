"""Reads single points straight from the forecast service's own bulk files (openmeteo.s3.amazonaws.com), a few kilobytes at a time."""
import functools, json
import numpy as np, omfiles
from sea import *

S3 = 'https://openmeteo.s3.amazonaws.com/'


class Web:
    """The three calls omfiles needs to read a file on the web."""
    def size(s, path):
        import requests
        r = requests.head(path, timeout=60); r.raise_for_status()
        return int(r.headers['content-length'])

    def info(s, path):
        return {'size': s.size(path), 'name': path}

    def cat_file(s, path, start=None, end=None, **_):
        b = get(path, f'{start}-{end - 1}')
        if b is None:
            raise IOError(path)
        return b


WEB = Web()


@functools.lru_cache(None)
def reader(path):
    return omfiles.OmFileReader.from_fsspec(WEB, S3 + path)


# the 9 km ECMWF grid: 2560 circles of latitude, fewer points towards the poles
N = 1280
circle = lambda y: 20 + 4 * (y if y < N else 2 * N - 1 - y)
before = lambda y: 2 * y * (y + 9) if y <= N else 2 * N * (N + 9) + sum(circle(i) for i in range(N, y))


@functools.lru_cache(None)
def latitudes():
    n = 2 * N; x = np.cos(np.pi * (np.arange(1, N + 1) - .25) / (n + .5))
    for _ in range(6):
        a, b = np.ones_like(x), x.copy()
        for j in range(2, n + 1):
            a, b = b, ((2 * j - 1) * x * b - (j - 1) * a) / j
        x -= b * (x * x - 1) / (n * (x * b - a))
    la = np.degrees(np.arcsin(x))
    return np.r_[la, -la[::-1]]


def ecmwf_cell(la, lo):
    y = int(np.argmin(abs(latitudes() - la))); x = round((lo % 360) / 360 * circle(y)) % circle(y)
    assert abs(latitudes()[y] - la) < .01 and abs(x * 360 / circle(y) - lo) < .01, ('no such point', la, lo)
    return (0, before(y) + x)


# first latitude and longitude and the spacing of every regular grid; half = the service names each cell by its corner
GRID = {'ecmwf_wam025': (-90, -180, .25, .25), 'ncep_gfswave016': (-15, -180, 1 / 6, 1 / 6), 'ncep_gfswave025': (-90, -180, .25, .25), 'dwd_gwam': (-85.25, -180, .25, .25),
        'meteofrance_wave': (-80 + 1 / 24, -180 + 1 / 24, 1 / 12, 1 / 12), 'ncep_gfs013': (-.11714935 * 1535 / 2, -180, .11714935, 360 / 3072), 'ncep_gfs025': (-90, -180, .25, .25),
        'meteofrance_arpege_world025': (-90, -180, .25, .25), 'ukmo_global_deterministic_10km': (-90, -180, .09375, .140625), 'cmc_gem_gdps_15km': (-90, -180, .15, .15)}
ICON = {'sifah': 854611, 'fahl': 854789, 'qurayyat': 854620}


def cell(domain, area, la, lo):
    if domain in ('ecmwf_wam', 'ecmwf_ifs'):
        return ecmwf_cell(la, lo)
    if domain == 'dwd_icon_global_native':
        return (0, ICON[area])
    a, b, dy, dx = GRID[domain]; y, x = round((la - a) / dy), round((lo - b) / dx)
    assert abs(a + y * dy - la) < .006 and abs(b + x * dx - lo) < .006, ('no such point', domain, la, lo, a + y * dy, b + x * dx)
    return (y, x)


@functools.lru_cache(None)
def spare_meta(domain):
    return json.loads(get(f'{S3}data/{domain}/static/meta.json'))


def series(domain, var, c, t0, t1):
    """Values between two moments (seconds) in the file's own time steps: (times, values)."""
    m = spare_meta(domain); L, s = m['chunk_time_length'], m['temporal_resolution_seconds']; a, b = t0 // s, -(-t1 // s) + 1
    out = np.full(b - a, np.nan)
    for k in range(a // L, (b - 1) // L + 1):
        try:
            r = reader(f'data/{domain}/{var}/chunk_{k}.om')
        except Exception:
            continue
        i0, i1 = max(a, k * L), min(b, (k + 1) * L); out[i0 - a:i1 - a] = np.array(r[c[0], c[1], slice(i0 - k * L, i1 - k * L)], float).ravel()
    return np.arange(a, b) * s, out


def run_file(domain, run, var):
    """One run on its own: a reader and the moments it holds."""
    p = f'data_run/{domain}/{utc(run):%Y/%m/%d/%H%MZ}/'; m = json.loads(get(S3 + p + 'meta.json') or b'null')
    if not m:
        raise LookupError(f'no separate file of this run for {domain}')
    return reader(p + var + '.om'), [int(dt.datetime.fromisoformat(x.replace('Z', '')).replace(tzinfo=UTC).timestamp()) for x in m['valid_times']]
