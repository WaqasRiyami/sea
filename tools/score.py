"""The report card: how far each wave model was from waves measured by satellites off Muscat over the last 90 days.
Usage: score.py OUT.json"""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from sea import *
import bulk

DAYS = 90
SPOTS = [(24.5, 58.5), (24.5, 59.0), (24.5, 59.5), (25.0, 58.5), (25.0, 59.0), (25.0, 59.5), (24.25, 59.0)]  # inside the 2 degree satellite cell
SAT = 'WAVE_GLO_PHY_SWH_L4_NRT_014_003/cmems_obs-wave_glo_phy-swh_nrt_multi-l4-2deg_P1D-m_202411/'


def satellite(what, day):
    s = 180 / 2 ** 6; la, lo = 24.3, 59.0; c, r = int((lo + 180) // s), int((90 - la) // s)
    b = get(f'https://wmts.marine.copernicus.eu/teroWmts?SERVICE=WMTS&VERSION=1.0.0&REQUEST=GetFeatureInfo&LAYER={SAT}{what}&STYLE=&TILEMATRIXSET=EPSG:4326&TILEMATRIX=6&TILEROW={r}&TILECOL={c}'
            f'&I={int((lo + 180 - c * s) / s * 256)}&J={int((90 - la - r * s) / s * 256)}&INFOFORMAT=application/json&time={utc(day):%Y-%m-%dT00:00:00Z}', tries=3)
    try:
        return json.loads(b)['features'][0]['properties'].get('value')
    except (TypeError, KeyError, IndexError, ValueError):
        return None


def spot(domain, la, lo):
    if domain == 'ecmwf_wam':
        y = int(np.argmin(abs(bulk.latitudes() - la))); return (0, bulk.before(y) + round(lo / 360 * bulk.circle(y)))
    a, b, dy, dx = bulk.GRID[domain]; return (round((la - a) / dy), round((lo - b) / dx))


def main(out):
    t0 = int(time.time()) // 86400 * 86400; D = [t0 - (k + 2) * 86400 for k in range(DAYS)][::-1]; P = page()
    with ThreadPoolExecutor(8) as ex:
        m, n = list(ex.map(lambda d: satellite('VAVH_DAILY_MEAN', d), D)), list(ex.map(lambda d: satellite('VAVH_DAILY_NBR', d), D))
        J = [(w, p) for w in P['WAVE'] for p in SPOTS]

        def one(j):
            t, v = bulk.series(j[0]['file'], 'wave_height', spot(j[0]['file'], *j[1]), D[0], D[-1] + 86400 - HOUR); v = np.where(v > 0, v, np.nan)
            return [np.nanmean(v[(t >= d) & (t < d + 86400)]) if np.isfinite(v[(t >= d) & (t < d + 86400)]).sum() > 5 else np.nan for d in D]
        R = list(ex.map(one, J))
    X = {w['id']: np.nanmean([r for (a, _), r in zip(J, R) if a is w], axis=0) for w in P['WAVE']}
    ok = [i for i in range(DAYS) if m[i] is not None and (n[i] or 0) >= 15 and all(np.isfinite(x[i]) for x in X.values())]
    if len(ok) < 20:
        raise SystemExit(f'only {len(ok)} days with satellite passes and all six models, keeping the older report card')
    o = np.array([m[i] for i in ok]); miss = {k: round(float(np.mean(abs(x[ok] - o))), 3) for k, x in X.items()}; avg = round(float(np.mean(abs(np.mean([x[ok] for x in X.values()], axis=0) - o))), 3)
    pathlib.Path(out).write_text(json.dumps(dict(made=now_ms(), days=DAYS, used=len(ok), models=miss, avg=avg), indent=1) + '\n')
    print(f'{len(ok)} days used, satellites measured {o.mean():.2f} m on average | average of six {avg:.3f} m |', miss)


if __name__ == '__main__':
    main(*sys.argv[1:])
