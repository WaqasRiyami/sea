"""Makes the site's own spare copy of all 12 models for the three areas, for when the live service does not answer a phone.
It holds the same numbers in the same shape as the live answers, so the page tests and shows them in the same way.
Usage: backup.py OUT.json"""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from sea import *
import bulk

P = page()
UNIT = {'height': 'm', 'period': 's', 'direction': '°'}
AIR = {'wind_speed_10m': ('km/h', 1), 'wind_gusts_10m': ('km/h', 1), 'wind_direction_10m': ('°', 0), 'pressure_msl': ('hPa', 1), 'precipitation': ('mm', 2), 'visibility': ('m', 0)}
SPEED = ('ukmo_global_deterministic_10km', 'cmc_gem_gdps_15km')  # these store speed and direction, the others two wind components


def hourly(t, v, T, turn=False):
    """Values at the full hours T from values at t: as they are, or filled in between when the model gives every 3 hours."""
    if turn:
        a = np.radians(v); s, c = hourly(t, np.sin(a), T), hourly(t, np.cos(a), T)
        return np.degrees(np.arctan2(s, c)) % 360
    if t[1] - t[0] == HOUR:
        return v[np.searchsorted(t, T)]
    i = np.clip(np.searchsorted(t, T, 'right') - 1, 0, len(t) - 2); w = (T - t[i]) / (t[i + 1] - t[i])
    return np.where(w == 0, v[i], v[i] * (1 - w) + v[i + 1] * w)


def wave(m, area, p, T):
    c = bulk.cell(m['file'], area, *p); V = ','.join(m['v'] if isinstance(m['v'], list) else [m['v']]).split(','); o = {}
    for v in V:
        t, x = bulk.series(m['file'], v, c, T[0], T[-1]); k = v.rsplit('_', 1)[1]
        if v.startswith(('swell', 'secondary', 'tertiary', 'wind_wave')) and k != 'height':  # nothing to turn or time where there is no such wave
            x = np.where(np.isfinite(x), x, np.nan)
        if m['id'] == 'meteofrance_wave' and k == 'direction':  # stored as where the waves go; the live service and every other model say where they come from
            x = (x + 180) % 360
        o[v] = [None if not np.isfinite(q) else round(float(q), 2 if k != 'direction' else 0) for q in hourly(t, x, T, k == 'direction')]
    return o, {v: UNIT[v.rsplit('_', 1)[1]] for v in V}


def sea_cell(domain, la, lo):
    """The closest grid point that is sea, as the live service picks it."""
    a, b, dy, dx = bulk.GRID[domain]; y, x = round((la - a) / dy), round((lo - b) / dx); h = np.array(bulk.reader(f'data/{domain}/static/HSURF.om')[y - 1:y + 2, x - 1:x + 2], float)
    if h[1, 1] <= -999:
        return y, x
    C = [(np.hypot((a + (y - 1 + i) * dy - la) * 111, (b + (x - 1 + j) * dx - lo) * 111), y - 1 + i, x - 1 + j) for i in range(3) for j in range(3) if h[i, j] <= -999]
    return min(C)[1:] if C else (y, x)


def wind(m, area, p, T):
    d = m['file']; c = bulk.cell(d, area, *p); g = lambda v, dom=d, at=c: hourly(*bulk.series(dom, v, at, T[0], T[-1]), T); o = {}
    if d in SPEED:
        o['wind_speed_10m'], o['wind_direction_10m'] = g('wind_speed_10m') * 3.6, g('wind_direction_10m')
    else:
        u, v = g('wind_u_component_10m'), g('wind_v_component_10m'); o['wind_speed_10m'], o['wind_direction_10m'] = np.hypot(u, v) * 3.6, (np.degrees(np.arctan2(u, v)) + 180) % 360
    d2, c2 = (d, c) if d != 'ncep_gfs013' else ('ncep_gfs025', sea_cell('ncep_gfs025', *p))  # NOAA keeps gusts, pressure and visibility on its 25 km grid
    o['wind_gusts_10m'] = g('wind_gusts_10m', d2, c2) * 3.6
    o['pressure_msl'] = g('pressure_msl', d2, c2)
    if np.nanmedian(o['pressure_msl']) > 5000:
        o['pressure_msl'] = o['pressure_msl'] / 100
    o['precipitation'] = g('precipitation')
    if m['id'] in ('ecmwf_ifs', 'gfs_global', 'ukmo_global_deterministic_10km'):
        o['visibility'] = g('visibility', d2, c2)
    return {v: [None if not np.isfinite(q) else round(float(q), AIR[v][1]) for q in x] for v, x in o.items()}, {v: AIR[v][0] for v in o}


def main(out):
    t0 = time.time(); a = midnight(); T = np.arange(a, a + 17 * 86400, HOUR); areas, runs = {}, {}
    for m in P['WAVE'] + P['WIND']:
        j = bulk.spare_meta(m['file']); runs[m['file']] = dict(run=j['last_run_initialisation_time'] * 1000, got=j['last_run_availability_time'] * 1000, end=j['data_end_time'] * 1000, every=j['update_interval_seconds'] * 1000)

    def one(j):
        area, m = j; w = 'v' in m; p = P['AREAS'][area]['w' if w else 'x'].get(m['id'])
        if not p:
            return
        try:
            h, u = (wave if w else wind)(m, area, p, T)
            if sum(x is not None for x in h['wave_height' if w else 'wind_speed_10m']) < 24:
                raise ValueError('hardly any numbers')
            return area, m['id'], dict(latitude=p[0], longitude=p[1], utc_offset_seconds=14400, hourly_units=u, hourly=h)
        except Exception as e:
            print('  left out:', area, m['id'], repr(e)[:160], flush=True)
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, [(x, m) for m in P['WAVE'] + P['WIND'] for x in P['AREAS']]):
            if r:
                areas.setdefault(r[0], {})[r[1]] = r[2]
    n = sum(map(len, areas.values()))
    if n < 20:
        raise SystemExit(f'only {n} of 35 model points could be read, keeping the older copy')
    time_ = [f'{dt.datetime.fromtimestamp(t + 4 * HOUR, UTC):%Y-%m-%dT%H:%M}' for t in T.tolist()]
    pathlib.Path(out).write_text(json.dumps(dict(made=now_ms(), time=time_, runs=runs, areas=areas), separators=(',', ':')))
    print(f'spare copy: {n} of 35 model points, {pathlib.Path(out).stat().st_size / 1e3:.0f} kB, {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main(*sys.argv[1:])
