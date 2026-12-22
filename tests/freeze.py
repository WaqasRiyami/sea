"""Records one moment of real answers for the tests, so that they never need the network. Run by hand when the page asks for something new.
Usage: freeze.py ORIGINALS.json BACKUP.json"""
import gzip, json, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
from sea import *

P = page(); own, spare = (json.loads(pathlib.Path(a).read_text()) for a in sys.argv[1:3]); F = dict(now=now_ms(), waves={}, wind={}, sst={}, meta={}, originals=own, backup=spare)
Q = 'cell_selection={}&timezone=Asia%2FMuscat&forecast_days=16'; keep = ('latitude', 'longitude', 'utc_offset_seconds', 'hourly_units', 'hourly')
for a, A in P['AREAS'].items():
    for m in P['WAVE']:
        if m['id'] in A['w']:
            la, lo = A['w'][m['id']]; j = json.loads(get(f"https://marine-api.open-meteo.com/v1/marine?latitude={la}&longitude={lo}&{Q.format('nearest')}&models={m['id']}&hourly={','.join(m['v']) if isinstance(m['v'], list) else m['v']}")); F['waves'][f"{a}|{m['id']}"] = {k: j[k] for k in keep}
    j = json.loads(get(f"https://marine-api.open-meteo.com/v1/marine?latitude={A['lat']}&longitude={A['lon']}&{Q.format('sea')}&hourly=sea_surface_temperature")); F['sst'][a] = {k: j[k] for k in keep}
    for m in P['WIND']:  # the live service gives 384 hours, the spare copy 408
        b = json.loads(json.dumps(spare['areas'][a][m['id']])); b['hourly'] = {k: v[:384] for k, v in dict(time=spare['time'], **b['hourly']).items()}; F['wind'][f"{a}|{m['id']}"] = b
for m in P['WAVE'] + P['WIND']:
    F['meta'][m['file']] = json.loads(get(f"https://{'marine-api' if 'v' in m else 'api'}.open-meteo.com/data/{m['file']}/static/meta.json"))
out = pathlib.Path(__file__).with_name('answers.json.gz'); out.write_bytes(gzip.compress(json.dumps(F, separators=(',', ':')).encode(), 9, mtime=0)); print(out.stat().st_size // 1000, 'kB', utc(F['now'] / 1000))
