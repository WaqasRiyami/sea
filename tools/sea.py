"""Shared helpers: the page's own list of areas, models and grid points, and polite downloading."""
import datetime as dt, json, pathlib, subprocess, threading, time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
UTC = dt.timezone.utc
HOUR = 3600
SLOTS = (1, 4, 7, 10, 13, 16, 19, 22)  # Muscat hours the page can show


def page():
    """Areas, models and points exactly as the page uses them, read from engine.js itself."""
    js = ("const fs=require('fs'),vm=require('vm'),c=vm.createContext({});"
          f"vm.runInContext(fs.readFileSync({json.dumps(str(ROOT / 'engine.js'))},'utf8')+';globalThis.out=JSON.stringify({{AREAS,WAVE,WIND}})',c);"
          "console.log(c.out)")
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)


_local = threading.local()


def get(url, rng=None, tries=4, timeout=60, **params):
    """Bytes of a file, or of a part of it. None when the owner says there is no such file."""
    if not hasattr(_local, 's'):
        _local.s = requests.Session()
        _local.s.headers['User-Agent'] = 'muscat-sea-forecast (github.com/WaqasRiyami/sea)'
    for i in range(tries):
        try:
            r = _local.s.get(url, params=params or None, timeout=timeout, headers={'Range': f'bytes={rng}'} if rng else None)
            if r.status_code in (200, 206):
                return r.content
            if r.status_code in (400, 403, 404):
                return None
        except requests.RequestException:
            pass
        time.sleep(1.5 * 2 ** i)
    return None


class Slowly:
    """At most n requests a second, for services that ask for it."""
    def __init__(self, n):
        self.gap, self.next, self.lock = 1 / n, 0, threading.Lock()

    def wait(self):
        with self.lock:
            t = max(time.monotonic(), self.next)
            self.next = t + self.gap
        time.sleep(max(0, t - time.monotonic()))


def meta(file, sea=True):
    """Which run the forecast service is handing out now."""
    b = get(f"https://{'marine-api' if sea else 'api'}.open-meteo.com/data/{file}/static/meta.json")
    j = json.loads(b)
    return dict(run=j['last_run_initialisation_time'], got=j['last_run_availability_time'], end=j['data_end_time'],
                every=j['update_interval_seconds'], chunk=j['chunk_time_length'], step=j['temporal_resolution_seconds'])


def midnight(now=None):
    """Start of today in Muscat, in seconds."""
    n = int(now or time.time()) + 4 * HOUR
    return n - n % 86400 - 4 * HOUR


def slots(first, last, days_full=7):
    """The hours the page shows between two moments: all eight a day for the first week, then 04, 07, 10 and 13."""
    a = midnight()
    return [t for d in range(16) for h in SLOTS if d < days_full or h in (4, 7, 10, 13)
            for t in [a + d * 86400 + h * HOUR] if first <= t <= last]


utc = lambda s: dt.datetime.fromtimestamp(s, UTC)
now_ms = lambda: int(time.time() * 1000)
