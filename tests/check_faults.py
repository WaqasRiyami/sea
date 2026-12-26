"""Breaks things on purpose: bad answers, old answers, no answers, tampered numbers. The page must leave out what is wrong, say so, and keep the rest."""
from bench import *


def heights(f):
    def g(j):
        j['hourly']['wave_height'] = [None if x is None else f(i, x) for i, x in enumerate(j['hourly']['wave_height'])]
    return g


def put(**k):
    return lambda j: j['hourly'].update(k)


def old(days, n=178):
    def g(j):
        k = max(0, n - 24 * days)
        for v in j['hourly']:
            if v != 'time':
                j['hourly'][v] = j['hourly'][v][:k] + [None] * (384 - k)
    return g


def times(v, f):
    return lambda j: j['hourly'].update({v: [None if x is None else f(x) for x in j['hourly'][v]]})


def main(p):
    C = Tally('Faults'); g = 'gwam'
    B = Bench(); pg = B.open(p); C.say(B.msg() == '' and B.stat() == '12 models all checked' and B.counts()[0] == 6, 'a normal day', B.stat())

    def wave_(name, fault, n, why=None, notes=None, m=g):
        B.fault = fault if isinstance(fault, dict) else {m: fault}; B.refresh(); P = B.panel()[m]; k = B.counts()[0]
        ok = k == n and (why is None or why in P['why']) and (notes is None or notes in P['notes']) and not B.err and (n == 6 or 'left out' in B.msg())
        C.say(ok, name, f"{k} models | {P['why'] or P['notes'] or 'in use'} | {B.msg()[:60]}{B.err[:1] or ''}"); B.err.clear()
    H = F['waves']['sifah|gwam']['hourly']
    wave_('land point: only zeros', heights(lambda i, x: 0.0), 5, 'no sea at this point')
    wave_('frozen on one value', put(wave_height=[1.2] * 178 + [None] * 206, wave_period=[6.0] * 178 + [None] * 206, swell_wave_height=[1.0] * 178 + [None] * 206), 5, 'stuck on the same values')
    wave_('calm sea: same height for 39 hours, period moving', put(wave_height=[.3] * 39 + H['wave_height'][39:], swell_wave_height=[.2] * 39 + H['swell_wave_height'][39:]), 6)
    wave_('feet instead of metres', lambda j: j['hourly_units'].update(wave_height='ft'), 5, 'unexpected unit')
    wave_('impossible heights', heights(lambda i, x: 99 if i < 40 else x), 5, 'impossible values')
    wave_('negative heights', heights(lambda i, x: -x), 5, 'impossible values')
    wave_('one spike of 60 m', heights(lambda i, x: 60 if i == 20 else x), 6, notes='1 odd value ignored')
    wave_('answer for Dubai', lambda j: j.update(latitude=25.2, longitude=55.2), 5, 'different place')
    wave_('grid moved by 9 km', lambda j: j.update(latitude=j['latitude'] + .08), 6, notes='Point moved 9 km')
    wave_('wrong time zone', lambda j: j.update(utc_offset_seconds=0), 5, 'wrong time zone')
    wave_('hours in the wrong order', lambda j: j['hourly']['time'].reverse(), 5, 'times out of order')
    wave_('half an answer', lambda j: j.update(hourly={k: v[:100] for k, v in j['hourly'].items()}), 5, 'incomplete answer')
    wave_('no values at all', heights(lambda i, x: None), 5, 'sent no wave data')
    wave_('large gaps', heights(lambda i, x: None if i % 5 == 0 else x), 5, 'large gaps')
    wave_('program code instead of numbers', heights(lambda i, x: '<img src=x onerror=alert(1)>'), 5, 'sent no wave data')
    wave_('stopped updating a day ago', old(1), 5, 'Data is too old')
    wave_('stopped three days ago, run record looks fine', old(3), 5, 'Data is too old')
    wave_('run record from May, data fresh', {'meta:dwd_gwam': lambda j: j.update(last_run_initialisation_time=1779753600, last_run_availability_time=1779771836, data_end_time=1780617600)}, 6, notes='Run time not confirmed')
    wave_('no run record', {'meta:dwd_gwam': 404}, 6)
    B.fault = {}; B.refresh()
    wave_('refused, the phone still has its copy', 400, 6, notes='Saved copy from')
    wave_('a web page instead of data', '<html>busy</html>', 6, notes='Saved copy from')
    wave_('its twin is 1 m higher', {'ecmwf_wam025': heights(lambda i, x: x + 1)}, 6, notes='Differs from its twin', m='ecmwf_wam')
    wave_('three models bad at once', {g: heights(lambda i, x: 0.0), 'ecmwf_wam': heights(lambda i, x: 99), 'ncep_gfswave016': lambda j: j.update(utc_offset_seconds=3600)}, 3, 'no sea')
    wave_('swell higher than the sea itself', {'meteofrance_wave': lambda j: j['hourly'].update(swell_wave_height=[None if x is None else x + 3 for x in j['hourly']['wave_height']])}, 5, 'impossible values', m='meteofrance_wave')
    wave_('16 km twin missing: the 25 km swell is left out, its height stays', {'ncep_gfswave016': 500}, 6)

    def wind_(name, fault, n, why=None, notes=None, m='icon_global'):
        B.fault = {m: fault}; B.do('tab:ws'); B.refresh(); P = B.panel()[m]; k = B.counts()[0]; B.do('tab:h')
        C.say(k == n and (why is None or why in P['why']) and (notes is None or notes in P['notes']) and not B.err, 'wind: ' + name, f"{k} models | {P['why'] or P['notes'] or 'in use'}")
    wind_('metres per second instead of km/h', lambda j: j['hourly_units'].update(wind_speed_10m='m/s'), 5, 'unexpected unit')
    wind_('only zeros', times('wind_speed_10m', lambda x: 0), 5, 'only zeros', m='gem_global')
    wind_('400 km/h', times('wind_speed_10m', lambda x: 400), 5, 'impossible values', m='gem_global')
    wind_('pressure in the wrong unit', times('pressure_msl', lambda x: x * 100), 6, notes='pressure ignored', m='ecmwf_ifs')

    # the proof: does the page notice a number that is not the owner's?
    e = 'ecmwf_wam025'; st = lambda m=e: B.panel()[m]['state']  # its run has been out for hours; within 40 minutes of a new run the page waits before it warns
    B.fault = {}; B.refresh(); C.say(all(v['state'] == 'same' for v in B.panel().values()), 'all 12 models get their tick', {k: v['state'] for k, v in B.panel().items()})
    wave_('live numbers 3 cm too high: said in pink', {e: heights(lambda i, x: round(x + .03, 2))}, 6); C.say(st() == 'bad' and 'does not match' in B.msg() and pg.get_attribute('#msg', 'class') == '' and pg.get_attribute('#mod', 'class') == 'mod late', 'the warning is loud', B.msg())
    wave_('one single number changed', {e: heights(lambda i, x: round(x + .1, 2) if i == 28 else x)}, 6); C.say(st() == 'bad', 'one changed number is enough', st())
    wave_('directions turned around', {e: times('wave_direction', lambda x: (x + 180) % 360)}, 6); C.say(st() == 'bad', 'turned directions are noticed', st())
    wave_('a newer run than the last check: no alarm', {g: heights(lambda i, x: round(x + .05, 2)), 'meta:dwd_gwam': lambda j: j.update(last_run_initialisation_time=j['last_run_initialisation_time'] + 43200, last_run_availability_time=j['last_run_availability_time'] + 43200, data_end_time=j['data_end_time'] + 43200)}, 6); C.say(st(g) == 'newer' and B.msg() == '', 'says new run, not checked yet', st(g))
    wave_('run announced ten minutes ago, numbers not there yet: no alarm', {g: heights(lambda i, x: round(x + .05, 2)), 'meta:dwd_gwam': lambda j: j.update(last_run_availability_time=int(NOW.timestamp()) - 600)}, 6); C.say(st(g) == 'newer', 'waits instead of warning', st(g))
    B.b.close()

    # the mark at the top: a tick only when all 12 equal their owners' files, a dash while some are not compared yet, ! when one differs or is left out
    MARK = "()=>{const h=document.querySelector('#mod').innerHTML;return h.includes('M2.5 8.5l')?'tick':h.includes('M4 8h8')?'dash':'!'}"; newer = lambda j: j.update({k: j[k] + 43200 for k in ('last_run_initialisation_time', 'last_run_availability_time', 'data_end_time')})
    up = heights(lambda i, x: round(x + .03, 2)); less = copy.deepcopy(F['originals']); del less['models']['gwam']
    for name, data, fault, mark, text in (('all 12 checked', None, {}, 'tick', '12 models all checked'), ('no owner file at all', dict(score=None), {}, 'dash', '12 models 0 checked'), ('one owner file missing', dict(originals=less), {}, 'dash', '12 models 11 checked'),
                                          ('only one checked', None, {'meta:' + m: newer for m in F['meta'] if m != 'cmc_gem_gdps_15km'}, 'dash', '12 models 1 checked'), ('one differs', None, {e: up}, '!', '12 models 1 differs'), ('two differ', None, {e: up, 'ecmwf_wam': up}, '!', '12 models 2 differ'),
                                          ('one left out', None, {g: heights(lambda i, x: 0.0)}, '!', '12 models 1 left out'), ('one differs while another is not compared', dict(originals=less), {e: up}, '!', '12 models 1 differs')):
        B = Bench(**(data or {})); B.fault = fault; pg = B.open(p); m = pg.evaluate(MARK); C.say((m, B.stat()) == (mark, text) and not B.err, 'mark: ' + name, f'{m} | {B.stat()}'); B.b.close()

    # the site's spare copy
    spare = F['backup']; both = dict(originals=F['originals'], backup=spare); X = {m: 429 for m in WIND}
    B = Bench(**both); B.fault = dict(X); pg = B.open(p); C.say(B.stat() == '12 models all checked' and 'own copy' in B.msg() and pg.get_attribute('#msg', 'class') == 'quiet' and all(B.panel()[m]['state'] == 'same' for m in WIND), 'wind refused: spare copy used, calm note, still equal to the owners', B.msg()); B.do('tab:ws'); C.say(B.counts()[0] == 6, 'wind table is full', B.counts()[:4]); B.b.close()
    B = Bench(**both); B.fault = {'*': 503, 'meta:*': 'abort'}; B.open(p); C.say(B.stat() == '12 models all checked' and 'own copy' in B.msg() and 'waves and' not in B.when(), 'whole service down: everything from the spare copy', B.msg()); B.b.close()
    late = copy.deepcopy(both); late['backup']['made'] -= 20 * 3600 * 1000
    B = Bench(**late); B.fault = dict(X); pg = B.open(p); C.say('out of date' in B.msg() and pg.get_attribute('#msg', 'class') == '', 'spare copy 20 hours old: loud note with its age', B.msg()); B.b.close()
    B = Bench(**late); pg = B.open(p); B.fault = dict(X); pg.clock.fast_forward(3600 * 1000); B.refresh(); C.say('Showing the saved copy from Tue 22 Dec, 20:21' in B.msg() and 'own copy' not in B.msg(), 'the phone\u2019s newer copy wins over an older spare copy', B.msg()); B.b.close()
    B = Bench(originals=F['originals']); B.fault = dict(X); B.open(p); C.say(B.counts()[0] == 6 and '6 wind models left out' in B.msg(), 'wind refused and no spare copy', B.msg()); B.do('tab:fish'); C.say('No wind data' in B.pg.inner_text('.g'), 'fishing says there is no wind data'); B.do('day:' + (NOW.date() + dt.timedelta(1)).isoformat()); C.say('no rating' in B.pg.inner_text('#main') and not B.err, 'day screen without wind', B.err); B.b.close()
    for name, bad in (('empty lists', dict(originals=[], backup=[], score=[], status=[])), ('plain text', dict(originals='x', backup='x', score='x', status='x')), ('numbers', dict(originals=5, backup=5, score=5, status=5)), ('half files', dict(originals={'models': {'gwam': {'run': 1}, 'ecmwf_wam': None}}, backup={'areas': {'sifah': {}}, 'made': 9e15}, score={'models': None}, status={'at': 5}))):
        B = Bench(**bad); B.fault = {'icon_global': 500}; pg = B.open(p); B.do('models'); t = pg.inner_text('#main'); B.b.close(); C.say(not B.err and '11 of 12' in t, f'site files damaged ({name})', B.err[:1] or t[:28].replace('\n', ' '))

    for hrs, ok, say in ((2, True, ''), (2, False, 'found something wrong'), (30, True, 'have not run since')):
        B = Bench(originals=F['originals'], status=dict(at=F['now'] - hrs * 36e5, ok=ok, note='test', models={})); pg = B.open(p); m = B.msg(); C.say((say in m) if say else m == '', f'robot last came {hrs} hours ago, {"all fine" if ok else "found a fault"}', m or 'no notice'); B.b.close()

    # no signal
    B = Bench(); B.fault = {'*': 'abort', 'meta:*': 'abort'}; pg = B.open(p); C.say('Could not reach' in B.msg() and B.when() == 'Not loaded yet' and B.counts() == [], 'first visit without signal', B.msg())
    B.fault = {}; B.refresh(); C.say(B.counts()[0] == 6 and B.msg() == '', 'signal returns', B.stat())
    B.fault = {'*': 'abort', 'meta:*': 'abort'}; B.refresh(); C.say(B.counts()[0] == 6 and 'saved copy from' in B.msg(), 'signal lost again: numbers stay, age is said', B.msg()); B.b.close()
    # a signal so weak that nothing comes back
    B = Bench(); pg = B.open(p); pg.clock.fast_forward(7200 * 1000); B.ready(); had = B.when(); B.fault = {'*': 'hang', 'meta:*': 'hang'}; pg.click('#refresh'); pg.wait_for_timeout(200); C.say(B.msg() == '' and B.counts()[0] == 6, 'weak signal, first seconds: the numbers stay on screen', B.msg() or 'no notice')
    pg.clock.fast_forward(8500); pg.wait_for_timeout(200); m = B.msg(); C.say(m.startswith('Weak signal. Still trying. This is the copy from ') and B.counts()[0] == 6 and pg.evaluate('()=>SEA.S.busy'), 'after 8 seconds it says so', m)
    pg.clock.fast_forward(22000); B.ready(); m = B.msg(); C.say('No connection. This is the saved copy from' in m and B.counts()[0] == 6 and B.when() == had and not B.err, 'after 30 seconds it stops and says how old the copy is', m)
    B.fault = {}; B.refresh(); C.say(B.msg() == '' and B.when() != had, 'the next try works', B.when()); B.close()
    B = Bench(); B.fault = {'*': 'hang', 'meta:*': 'hang'}; B.ready = lambda: None; pg = B.open(p); pg.wait_for_timeout(200); pg.clock.fast_forward(8500); pg.wait_for_timeout(200); m = B.msg(); C.say(m == 'Weak signal. Still trying.', 'first visit with a weak signal', m)
    pg.clock.fast_forward(22000); pg.wait_for_timeout(400); m = B.msg(); C.say('Could not reach the forecast service' in m and not pg.evaluate('()=>SEA.S.busy') and not B.err, 'and after 30 seconds', m); B.close()
    B = Bench(); B.fault = {'meta:*': 404}; B.open(p); C.say(B.counts()[0] == 6 and not B.err, 'no run records at all', B.stat()); B.b.close()
    B = Bench(); B.fault = {m: old(4) for m in WAVE}; B.open(p); C.say(('out of date' in B.msg() or 'left out' in B.msg()) and not B.err, 'all wave models stopped four days ago: warned', B.msg()); B.b.close()
    # storage trouble
    for name, js in (('storage blocked', "Object.defineProperty(window,'localStorage',{get(){throw new Error('blocked')}})"), ('storage full', "Storage.prototype.setItem=()=>{throw new DOMException('full','QuotaExceededError')}"), ('saved copy damaged', "localStorage.setItem('sea3:sifah','{broken');localStorage.setItem('sea3:meta','[1,2');localStorage.setItem('sea3:side','7')"),
                     ('saved copy is nonsense', "localStorage.setItem('sea3:sifah',JSON.stringify({m:{gwam:{t:5,raw:{hourly:{time:'x'}}},sea:{t:9,raw:7}},tried:3}));localStorage.setItem('sea3:meta','{\"dwd_gwam\":{}}');localStorage.setItem('sea3:side','{\"originals\":{\"models\":[]}}')")):
        B = Bench(); B.open(p, init=js); C.say(B.counts()[0] == 6 and not B.err, name, B.err[:1] or B.stat()); B.b.close()
    # the browser's own old copies: every answer is asked for anew
    B = Bench(); pg = B.open(p, init="window.ASKED=[];const f0=window.fetch;window.fetch=(u,o)=>{window.ASKED.push([String(u),(o||{}).cache||'']);return f0(u,o)}"); asked = pg.evaluate('window.ASKED'); B.b.close()
    kept = [u for u, c in asked if c not in ('no-cache', 'no-store')]; runs = [u for u, _ in asked if u.endswith('/static/meta.json')]
    C.say(len(runs) == 12 and len(asked) > 24 and not kept, 'no run record, forecast or site file is taken from the browser\u2019s old copies', (len(asked), len(runs), kept[:2]))
    # impatience
    B = Bench(); pg = B.open(p); [pg.evaluate("a=>{const s=document.querySelector('#area');s.value=a;s.dispatchEvent(new Event('change',{bubbles:true}))}", a) for a in ('fahl', 'qurayyat', 'sifah', 'qurayyat', 'fahl', 'qurayyat')]; pg.wait_for_timeout(300); B.ready(); C.say(B.stat() == '11 models all checked' and pg.input_value('#area') == 'qurayyat', 'six quick changes of area: the last one wins', B.stat())
    pg.evaluate('window.FAST=0'); n = len(B.log); [pg.evaluate("document.querySelector('#refresh').click()") for _ in range(15)]; t = B.when(); C.say(len(B.log) == n and t == 'Already up to date', 'fifteen quick taps on Refresh ask the service nothing', t); C.say(not B.err, 'no page errors', B.err[:2]); B.b.close()
    return C.end()


if __name__ == '__main__':
    with sync_playwright() as p:
        raise SystemExit(main(p))
