"""The ECMWF wave chart reader: 12 UTC charts right in all three areas, the 00 UTC chart unchanged, a wrong point refused,
and a damaged, empty, other-run or other-point chart falling back to the fine-grid file without stopping the job. No network."""
import contextlib, importlib, io, json, pathlib, re, shutil, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
import chart
from bench import Tally

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHARTS = ROOT / 'tests/charts'
AREAS = ('sifah', 'fahl', 'qurayyat')
RUN12, RUN00 = 1797940800, 1798156800  # 22 Dec 2026 12 UTC; 25 Dec 2026 00 UTC


def stand_in(name):
    """Windows blocks the eccodes and omfiles libraries on this computer; originals imports them, this test never calls them."""
    try:
        importlib.import_module(name)
    except ImportError:
        sys.modules[name] = types.ModuleType(name)


for name in ('eccodes', 'omfiles'):
    stand_in(name)
import sea
if not shutil.which('node'):
    # no node here to run engine.js: the page's ecmwf_wam points, read from engine.js itself
    js = (ROOT / 'engine.js').read_text()
    sea.page = lambda: dict(AREAS={a: {'w': {'ecmwf_wam': [float(x), float(y)]}} for a, x, y in re.findall(r"(\w+):\{name:[^}]*?w:\{ecmwf_wam:\[([\d.]+),([\d.]+)\]", js)},
                            WAVE=[dict(id='ecmwf_wam', file='ecmwf_wam')], WIND=[])
import originals

PDF = {a: (CHARTS / f'ecmwf_chart_12Z_{a}.pdf').read_bytes() for a in AREAS}
NIGHT = (CHARTS / 'ecmwf_chart_00Z_sifah.pdf').read_bytes()
PTS = originals.points('ecmwf_wam')


def stopped(f, *a):
    """The exception f stopped with, or None when it returned."""
    try:
        f(*a)
    except Exception as e:
        return e


def served(pdfs):
    """A stand-in for the download: the chart service names the PDF for the point asked for, and pdfs holds the bytes."""
    def get(url, rng=None, tries=0, timeout=0, **p):
        if 'opencharts-api' in url:
            a = min(pdfs, key=lambda a: abs(PTS[a][0] - float(p['lat'])) + abs(PTS[a][1] - float(p['lon'])))
            return json.dumps(dict(data=dict(link=dict(href=f'https://charts.test/{a}.pdf')))).encode()
        return pdfs[url.rsplit('/', 1)[1][:-4]]
    return get


def fine(pdfs, run=RUN12, rebuild=None):
    """ecmwf_fine with the downloads and ecmwf_rebuild replaced: (what it returned or raised, what it printed, the rebuild calls)."""
    calls = []

    def fake(mid, r):
        calls.append((mid, r))
        if rebuild is not None:
            raise rebuild
        return ('fine-grid', mid, r)
    real = originals.get, originals.ecmwf_rebuild
    originals.get, originals.ecmwf_rebuild = served(pdfs), fake
    s = io.StringIO()
    try:
        with contextlib.redirect_stdout(s):
            try:
                r = originals.ecmwf_fine('ecmwf_wam', run)
            except Exception as e:
                r = e
    finally:
        originals.get, originals.ecmwf_rebuild = real
    return r, s.getvalue(), calls


def main():
    C = Tally('ECMWF wave chart')
    ref = json.loads((CHARTS / 'ec9_12z.json').read_text())
    C.say(set(ref) == set(AREAS) == set(PTS), 'the three areas and their points', list(PTS))

    # 1. the 12 UTC charts, read directly: the run, the times, and height and period against the service's own numbers
    for a in AREAS:
        run, out = chart.read(PDF[a], *PTS[a])
        rows = ref[a]
        C.say(run == RUN12, f'{a}: the chart is the 22 Dec 12 UTC run', run)
        C.say(sorted(out['height']) == sorted(out['Period']) == sorted(out['Speed']) == [r[0] for r in rows], f'{a}: 40 times every 6 hours, 18 UTC 22 Dec to 12 UTC 1 Jan')
        dh = max(abs(out['height'].get(r[0], 1e9) - r[2]) for r in rows); dp = max(abs(out['Period'].get(r[0], 1e9) - r[4]) for r in rows)
        C.say(dh <= .015, f'{a}: wave height within 0.015 m of the service at every time', round(dh, 4))
        C.say(dp <= .06, f'{a}: wave period within 0.06 s of the service at every time', round(dp, 4))
        C.say(all(0 < v < 30 for v in out['Speed'].values()), f'{a}: wind speed read from its own panel', (round(min(out['Speed'].values()), 2), round(max(out['Speed'].values()), 2)))

    # 2. the 00 UTC chart gives exactly what the unchanged reader gave
    exp = json.loads((CHARTS / 'ecmwf_chart_00Z_sifah.json').read_text())
    run, out = chart.read(NIGHT, *PTS['sifah'])
    C.say(run == exp['run'] == RUN00, '00 UTC chart: the 25 Dec 00 UTC run', run)
    C.say(set(out) == set(exp['out']), '00 UTC chart: the same panels', sorted(out))
    for k in exp['out']:
        old = {int(t): v for t, v in exp['out'][k].items()}; new = out.get(k, {})
        gap = max(abs(new.get(t, 1e9) - v) for t, v in old.items())  # the last digits of the arithmetic differ between Windows and Linux
        C.say(new.keys() == old.keys() and gap < 1e-6, f'00 UTC chart: {k} as the unchanged reader read it, at the same times and within a millionth', gap)

    # 3. a chart of another point is refused
    e = stopped(chart.read, PDF['sifah'], *PTS['fahl'])
    C.say(isinstance(e, AssertionError) and 'another point' in str(e), 'a chart for another point is refused', e)
    e = stopped(chart.read, PDF['sifah'], PTS['sifah'][0] + .1, PTS['sifah'][1])
    C.say(isinstance(e, AssertionError) and 'another point' in str(e), 'a chart for another latitude is refused', e)

    # 4. through ecmwf_fine: the 12 UTC chart is used for the three areas, and the fine-grid file is not asked for
    r, text, calls = fine(PDF)
    rows = r[0] if isinstance(r, tuple) and len(r) == 2 and isinstance(r[0], list) else []
    C.say(isinstance(r, tuple) and len(r) == 2 and r[1] == PTS and calls == [] and text.count('\n') == 1 and 'ECMWF chart used' in text,
          'ecmwf_fine: chart used for 12 UTC, fine-grid file not called', (text.strip(), calls))
    C.say([t for t, _ in rows] == [x[0] for x in ref['sifah']], 'ecmwf_fine: 40 hours every 6 hours, 18 UTC 22 Dec to 12 UTC 1 Jan', len(rows))
    got = {t: q for t, q in rows}
    for j, a in enumerate(PTS):
        dh = max(abs(got[x[0]]['h'][j] - x[2]) if x[0] in got else 1e9 for x in ref[a]); dp = max(abs(got[x[0]]['per'][j] - x[4]) if x[0] in got else 1e9 for x in ref[a])
        C.say(dh <= .015 and dp <= .06, f'ecmwf_fine: {a} wave height and period match the service', (round(dh, 4), round(dp, 4)))

    # 5. a broken, empty, other-run or other-point chart: one line says ecmwf_chart failed and why, then the fine-grid file is used
    bad = b'%PDF-1.4 damaged'; half = PDF['sifah'][:len(PDF['sifah']) // 2]
    why = lambda b: type(stopped(chart.read, b, *PTS['sifah'])).__name__
    for name, pdfs, said in (('an empty PDF', dict.fromkeys(PTS, b''), ('ValueError', 'no chart PDF')),
                             ('a damaged PDF', dict.fromkeys(PTS, bad), (why(bad),)),
                             ('half a PDF', dict.fromkeys(PTS, half), (why(half),)),
                             ('a chart of another run', dict.fromkeys(PTS, NIGHT), ('LookupError', '25 Dec 00Z')),
                             ('a chart for another point', {a: PDF['sifah'] for a in AREAS}, ('AssertionError', 'another point'))):
        r, text, calls = fine(pdfs)
        lines = text.strip().splitlines()
        C.say(r == ('fine-grid', 'ecmwf_wam', RUN12) and calls == [('ecmwf_wam', RUN12)] and len(lines) == 1 and 'ecmwf_chart failed' in lines[0] and all(w in lines[0] for w in said),
              f'{name}: ecmwf_chart fails, one line says why, fine-grid file used', lines or r)

    # 6. Differs from ecmwf_rebuild still gets through after a chart failure
    r, text, calls = fine(dict.fromkeys(PTS, b''), rebuild=originals.Differs('gaps too large'))
    C.say(isinstance(r, originals.Differs) and str(r) == 'gaps too large' and calls == [('ecmwf_wam', RUN12)], 'Differs raised by ecmwf_rebuild is not swallowed', (r, text.strip()))
    return C.end()


if __name__ == '__main__':
    raise SystemExit(main())
