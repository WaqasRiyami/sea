"""Reads one ECMWF wave chart (Wave ENSgram from ECMWF's open charts): its run and the blue control line's 10 m wind speed,
significant wave height and wave period every 6 hours. Standard library, numpy and pymupdf only. Usage: read(pdf, lat, lon)"""
import datetime as dt, re
import numpy as np, pymupdf

UTC, HOUR, DAY = dt.timezone.utc, 3600, 86400
MONTHS = 'January February March April May June July August September October November December'.split()


def read(pdf, la, lo):
    """(run, out): the run in seconds, and {name: {time: value}} for the panels Speed, height and Period."""
    if not pdf:
        raise ValueError('no chart PDF')
    p = pymupdf.open(stream=pdf, filetype='pdf')[0]
    W = [(w[4], (w[1] + w[3]) / 2, w[0]) for w in p.get_text('words')]; txt = ' '.join(w[0] for w in W); G = p.get_drawings()
    m = re.search(r'(\d{1,2}) (\w+) (\d{4}) (\d\d) UTC', txt); pt = re.search(r'([\d.]+)°N ([\d.]+)°E', txt)
    run = int(dt.datetime(int(m[3]), MONTHS.index(m[2]) + 1, int(m[1]), int(m[4]), tzinfo=UTC).timestamp())
    assert abs(float(pt[1]) - la) < .011 and abs(float(pt[2]) - lo) < .011, ('another point', pt[0])
    flat = [(i[1], i[2]) for g in G for i in g['items'] if i[0] == 'l' and abs(i[1].y - i[2].y) < .02]
    col = {}
    for a, b in flat:  # the dotted line at every midnight gives the time scale
        if .3 < abs(a.x - b.x) < .5:
            x = round((a.x + b.x) / 2, 2); col[x] = col.get(x, 0) + 1
    X = sorted(x for x, n in col.items() if n > .6 * max(col.values())); assert len(X) > 1, X
    mid, step = X[0], (X[-1] - X[0]) / (len(X) - 1)
    first = run + (-run) % DAY  # the first line is the first midnight on or after the run: the run itself at 00 UTC, 12 hours on at 12 UTC
    x0 = mid - (first - run) / DAY * step  # so the left edge of the axis, where the run is, is half a day of pixels before the first line at 12 UTC
    axis = sorted({round(v, 2) for a, b in flat if abs(a.x - b.x) > 100 for v in (min(a.x, b.x), max(a.x, b.x))})
    assert len(axis) == 2 and abs(axis[0] - x0) < .05, ('axis', axis, x0)
    want = int((axis[1] - mid) / step + 1e-6) + 1  # one dotted line at every midnight the axis reaches from the first
    assert len(X) == want and max(abs(np.diff(X) - step)) < .05, (X, want)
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
        out[w] = {first + round((a.x - mid) / step * 24) * HOUR: float(k * a.y + c) for a in q}
    return run, out
