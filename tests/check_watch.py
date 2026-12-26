"""The sea forecast alarm: what counts as a fault, the two looks, the issues it opens and closes, the weekly test and partner.
A small stand-in web server on 127.0.0.1 plays both the site and GitHub. No network."""
import contextlib, datetime, http.server, io, json, os, pathlib, re, sys, threading, time, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
import watch, due
from bench import Tally

ROOT = pathlib.Path(__file__).resolve().parent.parent
H = 36e5
MU = datetime.timezone(datetime.timedelta(hours=4))
MSG = 'Muscat sea forecast'
PAGE = f'<!DOCTYPE html><html><head><title>{MSG}</title></head><body><h1>{MSG}</h1></body></html>'


def M(day, hour, minute=0, second=0):
    """A time in Muscat in December 2026, in milliseconds."""
    return int(datetime.datetime(2026, 12, day, hour, minute, second, tzinfo=MU).timestamp() * 1000)


NOW = M(26, 7, 41)     # Saturday 07:41 in Muscat: a real check time, before the weekly test is due
SAT = M(26, 10, 41)    # Saturday 10:41 in Muscat: the first real check after 08:00
WEEK = 7 * 86400_000
ALL = {**due.SEA, **due.AIR}
NO = 'No. Until this is fixed, do not trust the numbers on the page.'
MAYBE = 'The numbers may still be right, but they could be old or unchecked. Look at the time and the mark at the top of the page before you use them.'


def main():
    clock = [0]; sleeps = []; hooks = []
    time.time = lambda: clock[0] / 1000
    time.sleep = lambda s: (sleeps.append(s), [h(s) for h in list(hooks)], clock.__setitem__(0, clock[0] + s * 1000))  # never waits 2 real minutes

    def iso(t):
        return datetime.datetime.fromtimestamp(t / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

    S = dict(page=PAGE, files={}, owner={'login': 'WaqasRiyami', 'type': 'User'}, labels=set(), issues=[], next=100,
             wf_state='active', runs={}, rules=[], log=[])

    def refuse(method, pattern, code=500, times=None):
        """Make the next `times` matching requests (forever when None) fail with code."""
        S['rules'].append([method, re.compile(pattern), code, times])

    def run(conclusion='success', event='schedule', status='completed', started=None):
        t = clock[0] if started is None else started
        return dict(conclusion=conclusion, event=event, status=status, created_at=iso(t), run_started_at=iso(t))

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(s, *a): pass

        def reply(s, code, obj=None, raw=None, ctype='application/json'):
            b = raw if raw is not None else (b'' if obj is None else json.dumps(obj).encode('utf-8'))
            s.send_response(code); s.send_header('Content-Type', ctype); s.send_header('Content-Length', str(len(b))); s.end_headers(); s.wfile.write(b)

        def go(s, method):
            u = urllib.parse.urlsplit(s.path); path, q = u.path, urllib.parse.parse_qs(u.query)
            n = int(s.headers.get('Content-Length') or 0); raw = s.rfile.read(n) if n else b''
            body = json.loads(raw) if raw else None
            S['log'].append((method, path, q, body))
            for rule in S['rules']:
                if rule[0] in (method, '*') and rule[1].search(path) and rule[3] != 0:
                    if rule[3] is not None:
                        rule[3] -= 1
                    return s.reply(rule[2], {'message': 'refused by the test'})
            return s.github(method, path, q, body) if path.startswith('/repos/') else s.site(method, path)

        do_GET = lambda s: s.go('GET'); do_POST = lambda s: s.go('POST'); do_PATCH = lambda s: s.go('PATCH')

        def site(s, method, path):
            if method == 'GET' and path == '/':
                return s.reply(503, {'message': 'down'}) if S['page'] is None else s.reply(200, raw=S['page'].encode('utf-8'), ctype='text/html')
            if method == 'GET' and path.startswith('/data/') and path.endswith('.json'):
                v = S['files'].get(path[6:-5])
                if v is None:
                    return s.reply(404, {'message': 'Not Found'})
                return s.reply(200, raw=v.encode('utf-8'), ctype='application/json') if isinstance(v, str) else s.reply(200, v)
            return s.reply(404, {'message': 'Not Found'})

        def github(s, method, path, q, body):
            m = re.match(r'^/repos/([^/]+)/([^/]+)(/.*)?$', path)
            if not m:
                return s.reply(404, {'message': 'Not Found'})
            tail = m.group(3) or ''
            if method == 'GET' and tail == '':
                return s.reply(200, {'owner': S['owner'], 'full_name': f'{m.group(1)}/{m.group(2)}'})
            if method == 'POST' and tail == '/labels':
                if body['name'] in S['labels']:
                    return s.reply(422, {'message': 'Validation Failed'})
                S['labels'].add(body['name']); return s.reply(201, {'name': body['name']})
            if method == 'POST' and tail == '/issues':
                if any(l not in S['labels'] for l in body.get('labels', [])):
                    return s.reply(422, {'message': 'Validation Failed'})
                x = dict(number=S['next'], title=body['title'], body=body.get('body', ''), state='open',
                         labels=[{'name': l} for l in body.get('labels', [])], user={'login': watch.BOT},
                         assignees=[{'login': a} for a in body.get('assignees', [])], created_at=iso(clock[0]), comments=0)
                S['next'] += 1; S['issues'].append(x); return s.reply(201, x)
            if method == 'GET' and tail == '/issues':
                state = (q.get('state') or ['open'])[0]; labels = (q.get('labels') or [''])[0].split(',') if q.get('labels') else []
                out = [x for x in S['issues'] if (state == 'all' or x['state'] == state) and all(any(l['name'] == n for l in x['labels']) for n in labels)]
                out.sort(key=lambda x: (x.get('created_at') or '', x.get('number', 0)), reverse=(q.get('direction') or ['desc'])[0] == 'desc')  # sort=created
                per = int((q.get('per_page') or ['30'])[0]); page = int((q.get('page') or ['1'])[0])
                return s.reply(200, out[(page - 1) * per: page * per])
            mi = re.match(r'^/issues/(\d+)(/comments)?$', tail)
            if mi:
                x = next((i for i in S['issues'] if i['number'] == int(mi.group(1))), None)
                if not x:
                    return s.reply(404, {'message': 'Not Found'})
                if method == 'POST' and mi.group(2):
                    c = dict(id=S['next'], body=body['body'], user={'login': watch.BOT}, created_at=iso(clock[0]))
                    S['next'] += 1; x.setdefault('thread', []).append(c); x['comments'] += 1
                    return s.reply(201, c)
                if method == 'PATCH':
                    for k in ('title', 'body', 'state'):
                        if k in body: x[k] = body[k]
                    if 'assignees' in body:
                        x['assignees'] = [{'login': a} for a in body['assignees']]
                    return s.reply(200, x)
                if method == 'GET' and mi.group(2):
                    return s.reply(200, x.get('thread', []))
            wf = re.match(r'^/actions/workflows/([^/]+)(/runs)?$', tail)
            if wf:
                if not wf.group(2):
                    return s.reply(200, {'id': 1, 'name': wf.group(1), 'state': S['wf_state']})
                rs = list(S['runs'].get(wf.group(1), []))
                if q.get('event'): rs = [r for r in rs if r['event'] == q['event'][0]]
                if q.get('status'): rs = [r for r in rs if r['status'] == q['status'][0]]
                return s.reply(200, {'total_count': len(rs), 'workflow_runs': rs})
            return s.reply(404, {'message': 'Not Found'})

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_port}'
    os.environ.update(SITE=base + '/', GITHUB_API_URL=base, GITHUB_REPOSITORY='WaqasRiyami/sea', GH_TOKEN='test-token', no_proxy='127.0.0.1', NO_PROXY='127.0.0.1')
    os.environ.pop('ALARM_TO', None)

    C = Tally('Alarm'); say = C.say

    def status(now, **over):
        st = dict(at=now - 600_000, ok=True, note='everything worked', models={m: dict(state='same', n=60, off=0, same_at=now - 3600_000) for m in sorted(ALL)})
        st.update(over); return st

    def world(now=NOW):
        clock[0] = now; sleeps.clear(); hooks.clear(); S['log'].clear(); S['issues'].clear(); S['labels'].clear(); S['next'] = 100; S['rules'].clear()
        S['page'] = PAGE; S['owner'] = dict(login='WaqasRiyami', type='User'); S['wf_state'] = 'active'
        S['files'] = dict(status=status(now), backup=dict(made=now - 3600_000), originals=dict(made=now - 3600_000))
        S['runs'] = {'site.yml': [run('success'), run('success')], 'watch.yml': []}

    def refresh():
        now = clock[0]; S['files'].update(status=status(now), backup=dict(made=now - 3600_000), originals=dict(made=now - 3600_000))

    def quiet(*a):
        """watch.main(*a): its exit code and everything it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                r = watch.main(list(a))
            except SystemExit as e:
                r = e.code
        return r, out.getvalue()

    def labelled(name, state=None):
        return [x for x in S['issues'] if any(l['name'] == name for l in x['labels']) and (state is None or x['state'] == state)]
    tests = lambda: labelled('sea-alarm-test')
    partner_issues = lambda: labelled('sea-alarm-partner')

    # 1. judge on its own: each fault, the exact limits, and the notes
    now = SAT

    def facts(**k):
        f = dict(page=PAGE, status=status(now), backup=dict(made=now - 1000), originals=dict(made=now - 1000), site_runs=['success', 'success'])
        f.update(k); return f

    def st(**k):
        s = status(now); s.update(k); return s

    def with_model(m, **k):
        s = status(now); s['models'][m].update(k); return s

    def without(m):
        s = status(now); s['models'].pop(m); return s

    say(watch.judge(facts(), now) == [], 'judge: all well gives no fault')
    f0 = facts(); before = json.dumps(f0, sort_keys=True)
    C(watch.judge(f0, now) == [] and json.dumps(f0, sort_keys=True) == before, 'judge: changes nothing in its facts')
    C(watch.EXPECTED == list(due.SEA) + list(due.AIR) and len(watch.EXPECTED) == 12, 'the 12 models come from due.py')
    C(watch.notes(facts()) == ['site.yml: the last two finished runs ended success and success'], 'notes: site runs are reported when read', watch.notes(facts()))
    C(watch.judge(facts(page=None), now) == ['the page does not open'], 'judge: page does not open')
    C(watch.judge(facts(page='<html><body>Under maintenance</body></html>'), now) == ['the page does not say "Muscat sea forecast"'], 'judge: wrong page')
    for v in (None, [], 'text', 7):
        C(watch.judge(facts(status=v), now) == ['data/status.json cannot be read'], 'judge: status unreadable', repr(v))
    C(watch.judge(facts(status=st(at=now - 9 * H)), now) == [], 'judge: status at exactly 9 hours is fine')
    C(watch.judge(facts(status=st(at=now - 9 * H - 1)), now) == ['the last robot visit was more than 9 hours ago'], 'judge: 1 ms over 9 hours is a fault')
    C(watch.judge(facts(status=st(at=now + watch.SKEW)), now) == [], 'judge: status time slightly ahead is fine')
    C(watch.judge(facts(status=st(at=now + watch.SKEW + 1)), now) == ['the time of the last robot visit is in the future'], 'judge: status time 1 ms beyond the slack is in the future')
    for v in (None, '123', True, float('nan'), float('inf')):
        s = status(now); s.pop('at')
        if v is not None: s['at'] = v
        C(watch.judge(facts(status=s), now) == ['the time of the last robot visit is broken'], 'judge: broken status time', repr(v))
    C(watch.judge(facts(status=st(ok=False, note='the page did not answer')), now) == ['the robot visit found a problem: the page did not answer'], 'judge: ok false includes the note')
    C(watch.judge(facts(status=st(ok=False, note=None)), now) == ['the robot visit found a problem'], 'judge: ok false without a note')
    for v in (None, 'yes', 0, 1):
        s = status(now); s['ok'] = v
        C(watch.judge(facts(status=s), now) == ['data/status.json does not say whether the robot visit was fine'], 'judge: ok missing or not a bool', repr(v))
    C(watch.judge(facts(status=without('gwam')), now) == ['data/status.json does not list exactly the 12 expected models'], 'judge: 11 models')
    s = status(now); s['models']['bonus'] = dict(state='same', n=1, off=0, same_at=now)
    C(watch.judge(facts(status=s), now) == ['data/status.json does not list exactly the 12 expected models'], 'judge: 13 models')
    s = status(now); s['models']['gwam2'] = s['models'].pop('gwam')
    C(watch.judge(facts(status=s), now) == ['data/status.json does not list exactly the 12 expected models'], 'judge: renamed model')
    C(watch.judge(facts(status=with_model('gwam', state='bad')), now) == ["gwam does not match its agency's file"], 'judge: state bad is a fault')
    C(watch.judge(facts(status=with_model('gwam', state='bad', off=0, n=0)), now) == ["gwam does not match its agency's file"], 'judge: only the state counts for bad')
    for state in ('newer', 'none', 'older', 'same'):
        C(watch.judge(facts(status=with_model('gwam', state=state, off=12)), now) == [], f'judge: off above 0 with state {state} is not a fault')
    for v in ('x', True, float('nan'), []):
        C(watch.judge(facts(status=with_model('gwam', same_at=v)), now) == ["the last time gwam matched its agency's file is broken"], 'judge: broken same_at', repr(v))
    C(watch.judge(facts(status=with_model('gwam', same_at=now + watch.SKEW + 1)), now) == ["the last time gwam matched its agency's file is in the future"], 'judge: same_at in the future')
    C(watch.judge(facts(status=with_model('gwam', same_at=now - 48 * H)), now) == [], 'judge: same_at exactly 48 hours old is fine')
    C(watch.judge(facts(status=with_model('gwam', same_at=now - 48 * H - 1)), now) == ["gwam has not matched its agency's file for more than 48 hours"], 'judge: 1 ms over 48 hours is a fault')

    def aged(count, age):
        s = status(now)
        for m in watch.EXPECTED[:count]: s['models'][m]['same_at'] = now - age
        return s

    C(watch.judge(facts(status=aged(4, 18 * H + 1)), now) == [], 'judge: 4 models 1 ms over 18 hours is fine')
    C(watch.judge(facts(status=aged(5, 18 * H + 1)), now) == ["more than 4 models have not matched their agencies' files for more than 18 hours"], 'judge: 5 models over 18 hours is a fault, with fixed wording')
    C(watch.judge(facts(status=aged(12, 18 * H)), now) == [], 'judge: 12 models exactly 18 hours old is fine')
    s = aged(5, 18 * H + 1); s['models'][watch.EXPECTED[4]]['same_at'] = now - 48 * H - 1
    C(watch.judge(facts(status=s), now) == [f"{watch.EXPECTED[4]} has not matched its agency's file for more than 48 hours", "more than 4 models have not matched their agencies' files for more than 18 hours"], 'judge: one over 48 hours and five over 18 hours both appear')
    s = status(now); del s['models']['gwam']['same_at']
    C(watch.judge(facts(status=s), now) == [] and 'cannot tell yet since when gwam is unchecked' in watch.notes(facts(status=s)), 'judge: absent same_at does not alarm and notes it')
    C(watch.judge(facts(status=with_model('gwam', same_at=None)), now) == [] and 'cannot tell yet since when gwam is unchecked' in watch.notes(facts(status=with_model('gwam', same_at=None))), 'judge: null same_at does not alarm and notes it')
    for name in ('backup', 'originals'):
        for v in (None, [], 'text', '{'):
            C(watch.judge(facts(**{name: v}), now) == [f'data/{name}.json cannot be read'], f'judge: {name} unreadable', repr(v))
        C(watch.judge(facts(**{name: dict(made=now - 30 * H)}), now) == [], f'judge: {name} made exactly 30 hours ago is fine')
        C(watch.judge(facts(**{name: dict(made=now - 30 * H - 1)}), now) == [f'data/{name}.json is more than 30 hours old'], f'judge: {name} 1 ms older than 30 hours')
        C(watch.judge(facts(**{name: dict(made=now + watch.SKEW + 1)}), now) == [f'the made time in data/{name}.json is in the future'], f'judge: {name} made in the future')
        for v in (None, 'x', True, float('nan')):
            C(watch.judge(facts(**{name: dict(made=v)}), now) == [f'the made time in data/{name}.json is broken'], f'judge: {name} made broken', repr(v))
    for runs, want in ((['failure', 'failure'], ['the last two runs of the site workflow site.yml failed']), (['failure', 'success'], []), (['success', 'failure'], []),
                       (['failure', 'cancelled'], []), (['cancelled', 'failure'], []), (['timed_out', 'failure'], ['the last two runs of the site workflow site.yml failed']),
                       (['failure'], []), ([], []), (None, [])):
        C(watch.judge(facts(site_runs=runs), now) == want, 'judge: site runs ' + repr(runs), watch.judge(facts(site_runs=runs), now))
    unread = ' '.join(watch.notes(facts(site_runs=None)) + watch.notes(facts(site_runs=['failure'])))
    C('could not be checked' in unread and 'passed' not in unread and 'success' not in unread, 'notes: unread or too few site runs are never reported as passed', unread)
    C(watch.judge(facts(page=None, status=without('gwam'), backup=None, site_runs=['failure', 'failure']), now) ==
      ['the page does not open', 'data/status.json does not list exactly the 12 expected models', 'data/backup.json cannot be read', 'the last two runs of the site workflow site.yml failed'], 'judge: several faults in a fixed order')

    # 2. through the real check and the stand-in web server: all well stays quiet
    world(); r, out = quiet('check')
    C(r == 0 and S['issues'] == [] and sleeps == [] and 'confirmed faults: none' in out, 'all well: quiet, no issue, no wait', out[-120:])
    C(not any(x[0] != 'GET' for x in S['log']) and 'site.yml: the last two finished runs ended success and success' in out, 'all well: read only, and the site runs were read')
    S['runs']['site.yml'] = [run('failure'), run('success')]; r, out = quiet('check')  # one failure alone is not a fault
    C(r == 0 and S['issues'] == [] and sleeps == [], 'one failed site run is not a fault')

    # 3. each fault alone is confirmed after 2 minutes and opens one alarm issue
    def bad_page(): S['page'] = None
    def other_page(): S['page'] = '<html><body>Maintenance</body></html>'
    def no_status(): S['files']['status'] = None
    def broken_status(): S['files']['status'] = '{not json'
    def old_status():
        s = status(NOW); s['at'] = NOW - 9 * H - 1; S['files']['status'] = s
    def bad_ok():
        s = status(NOW); s['ok'] = False; s['note'] = 'the page did not answer'; S['files']['status'] = s
    def missing_model():
        s = status(NOW); s['models'].pop('gwam'); S['files']['status'] = s
    def bad_model():
        s = status(NOW); s['models']['gem_global']['state'] = 'bad'; S['files']['status'] = s
    def stale_same():
        s = status(NOW); s['models']['icon_global']['same_at'] = NOW - 48 * H - 1; S['files']['status'] = s
    def many_same():
        s = status(NOW)
        for m in watch.EXPECTED[:5]: s['models'][m]['same_at'] = NOW - 18 * H - 1
        S['files']['status'] = s
    def old_backup(): S['files']['backup'] = dict(made=NOW - 30 * H - 1)
    def no_originals(): S['files']['originals'] = None
    def site_failed(): S['runs']['site.yml'] = [run('failure'), run('failure')]

    for name, setup, want in [('page down', bad_page, 'the page does not open'), ('wrong page', other_page, 'the page does not say "Muscat sea forecast"'),
                              ('status missing', no_status, 'data/status.json cannot be read'), ('status not JSON', broken_status, 'data/status.json cannot be read'),
                              ('status old', old_status, 'the last robot visit was more than 9 hours ago'), ('visit not ok', bad_ok, 'the robot visit found a problem: the page did not answer'),
                              ('model missing', missing_model, 'data/status.json does not list exactly the 12 expected models'), ('model bad', bad_model, "gem_global does not match its agency's file"),
                              ('same_at old', stale_same, "icon_global has not matched its agency's file for more than 48 hours"),
                              ('many same_at old', many_same, "more than 4 models have not matched their agencies' files for more than 18 hours"),
                              ('backup old', old_backup, 'data/backup.json is more than 30 hours old'), ('originals missing', no_originals, 'data/originals.json cannot be read'),
                              ('site failed twice', site_failed, 'the last two runs of the site workflow site.yml failed')]:
        world(); setup(); r, out = quiet('check')
        mine = [x for x in S['issues'] if x['user']['login'] == watch.BOT]
        trust, other = (NO, MAYBE) if name in ('page down', 'wrong page', 'visit not ok', 'model bad') else (MAYBE, NO)
        C(r == 0 and sleeps == [120] and len(mine) == 1 and mine[0]['title'] == 'Sea page: ' + want and mine[0]['state'] == 'open'
          and [l['name'] for l in mine[0]['labels']] == ['sea-alarm'] and [a['login'] for a in mine[0]['assignees']] == ['WaqasRiyami']
          and '@WaqasRiyami' in mine[0]['body'] and watch.TODO in mine[0]['body'] and trust in mine[0]['body'] and other not in mine[0]['body'] and want in out,
          'fault alone: ' + name, mine[0]['title'] if mine else out[-120:])

    # 4. only the state counts for bad; off above 0 with newer, none or older stays quiet
    world(); s = status(NOW)
    for m in ('ecmwf_wam', 'gwam'): s['models'][m].update(state='newer', off=7)
    s['models']['ncep_gfswave016'].update(state='none', off=0); s['models']['gfs_global'].update(state='older', off=3)
    S['files']['status'] = s
    r, out = quiet('check')
    say(r == 0 and S['issues'] == [] and sleeps == [], 'off above 0 with state newer, none or older: quiet', out[-100:])

    # 5. a network hiccup gone after 2 minutes stays quiet; only faults present both times are spoken
    world(); refuse('GET', r'^/$', 503, 1); r, out = quiet('check')
    C(r == 0 and sleeps == [120] and S['issues'] == [] and 'something looks wrong' in out and 'second look: no faults' in out, 'a hiccup gone after 2 minutes: quiet', out[-140:])
    world(); S['files']['backup'] = dict(made=NOW - 31 * H); refuse('GET', r'^/data/status\.json$', 500, 1); r, out = quiet('check')
    iss = S['issues']
    C(r == 0 and sleeps == [120] and len(iss) == 1 and iss[0]['title'] == 'Sea page: data/backup.json is more than 30 hours old' and 'status.json' not in iss[0]['body'],
      'only the fault present both times is spoken', iss[0]['title'] if iss else out[-160:])
    world(); refuse('GET', r'^/$', 503, None); refuse('GET', r'^/data/backup\.json$', 500, 1); r, out = quiet('check')
    iss = S['issues']
    C(r == 0 and sleeps == [120] and len(iss) == 1 and iss[0]['title'] == 'Sea page: the page does not open' and 'backup' not in iss[0]['body'], 'a fault seen only on the first look is not spoken', iss[0]['title'] if iss else out[-160:])
    world(); refuse('GET', r'/actions/workflows/site\.yml/runs', 500); r, out = quiet('check')
    C(r == 0 and S['issues'] == [] and sleeps == [] and 'could not be checked' in out and 'passed' not in out and 'success' not in out, 'site.yml runs unreadable: said not checked, quiet, never said passed', out[-160:])
    world(); S['runs']['site.yml'] = [run('failure')]; r, out = quiet('check')
    C(r == 0 and S['issues'] == [] and sleeps == [] and 'only 1 finished run(s) found' in out, 'site.yml with one finished failure: not a fault, says only one was found', out[-120:])

    # 6. opening, repeating, changing and closing
    world(); S['files']['status'] = None; r1, _ = quiet('check'); first = S['issues'][0]
    C(r1 == 0 and len(S['issues']) == 1 and sleeps == [120] and first['state'] == 'open' and MAYBE in first['body'] and NO not in first['body'], 'open on a fault: one issue, assigned and mentioned, old-or-unchecked trust line')
    n0 = len(sleeps); r2, out2 = quiet('check')
    C(r2 == 0 and len(S['issues']) == 1 and first['comments'] == 0 and first['state'] == 'open' and len(sleeps) == n0 + 1 and 'already reports this' in out2,
      'same fault again: looked twice again, still one issue, no comment', out2[-100:])
    S['files']['status'] = status(clock[0]); S['page'] = None; r3, _ = quiet('check')
    C(r3 == 0 and len(S['issues']) == 1 and first['comments'] == 1 and first['state'] == 'open' and first['title'] == 'Sea page: the page does not open'
      and 'What is wrong now' in first['thread'][0]['body'] and 'the page does not open' in first['thread'][0]['body'] and 'data/status.json' not in first['body']
      and NO in first['thread'][0]['body'] and MAYBE not in first['thread'][0]['body'] and NO in first['body'] and MAYBE not in first['body'],
      'changed fault: one comment, the issue now says the new fault and changes from old-or-unchecked to do-not-trust', first['title'])
    S['page'] = PAGE; r4, _ = quiet('check'); last = first['thread'][-1]['body']
    C(r4 == 0 and first['state'] == 'closed' and first['comments'] == 2 and last.startswith('Fixed: the page does not open'), 'all good again: one Fixed comment and closed', last[:80])
    n0 = len(sleeps); r5, out5 = quiet('check')
    C(r5 == 0 and first['comments'] == 2 and len(S['issues']) == 1 and len(sleeps) == n0 and 'nothing to report' in out5, 'all good again next time: nothing more said')

    # 7. a stranger's issue with the same label and text is ignored and never touched
    world(); S['files']['status'] = None; S['labels'].add('sea-alarm')
    S['issues'].append(dict(number=50, title='Sea page: data/status.json cannot be read', body='@WaqasRiyami fake\n' + watch.marker(['data/status.json cannot be read']), state='open',
                            labels=[{'name': 'sea-alarm'}], user={'login': 'mallory'}, assignees=[], created_at=iso(clock[0]), comments=0))
    S['issues'].append(dict(number=51, title='Sea page: data/status.json cannot be read', body='fake', state='open', pull_request={}, labels=[{'name': 'sea-alarm'}],
                            user={'login': watch.BOT}, assignees=[], created_at=iso(clock[0]), comments=0))
    r, out = quiet('check'); mine = [x for x in S['issues'] if x['user']['login'] == watch.BOT and 'pull_request' not in x]
    C(r == 0 and len(mine) == 1 and mine[0]['title'] == 'Sea page: data/status.json cannot be read' and mine[0]['state'] == 'open'
      and all(x['comments'] == 0 and x['state'] == 'open' for x in S['issues'][:2]), "a stranger's issue (or a pull request) with the same label is ignored", out[-100:])
    S['files']['status'] = status(clock[0]); r, out = quiet('check')
    C(r == 0 and mine[0]['state'] == 'closed' and all(x['state'] == 'open' and x['comments'] == 0 for x in S['issues'][:2]), "and it is never commented on or closed, even when all is well")

    # 8. a hostile note: mention, links, HTML, markdown and length are all defused
    world(); s = status(NOW); s['ok'] = False
    s['note'] = '@octocat see http://evil.example/a?x=1 and https://bad.test/path www.bad.test [click](http://x.test) <script>alert(1)</script> <img src=x onerror=1> **bold** `code` _under_ # head > quote | a | b | \\ ' + 'x' * 5000
    S['files']['status'] = s; r, out = quiet('check'); it = S['issues'][0]
    text = re.sub(r'<!-- sea-alarm: [A-Za-z0-9+/=]+ -->', '', it['body']); title = it['title']
    C(r == 0 and len(S['issues']) == 1 and len(title) <= 256 and title.startswith('Sea page: the robot visit found a problem: '), 'hostile note: issue opened with a short title', title)
    C(all(x not in title for x in ('@octocat', 'http', 'www.', '<', '>', '[', ']', '*', '`', '_', '#')), 'hostile note: title has no mention, link, HTML or markdown', title)
    C(text.count('@') == 1 and '@WaqasRiyami' in text and all(x not in text for x in ('@octocat', 'http', 'www.', '<', '>', '**', '`', '_under_', '[click]')), 'hostile note: body has only our own mention, no link, HTML or markdown', text[:200])
    C(len(text) < 2000 and 'x' * 121 not in text, 'hostile note: shortened', len(text))
    n = it['comments']; r, out = quiet('check')
    C(r == 0 and it['comments'] == n and len(S['issues']) == 1 and 'already reports this' in out, 'hostile note: the same fault next time is recognised and stays quiet', out[-80:])

    # 9. the weekly test message
    world(M(26, 7, 59, 59)); r, out = quiet('check')
    C(r == 0 and S['issues'] == [] and not any(x[0] == 'POST' for x in S['log']), 'weekly: 07:59:59 on Saturday is before 08:00, nothing sent', out[-80:])
    world(M(26, 8, 0, 1)); r, out = quiet('check')
    C(r == 0 and len(tests()) == 1 and tests()[0]['state'] == 'closed', 'weekly: 08:00:01 on Saturday is after 08:00, sent', out[-80:])
    world(SAT); S['issues'].append(dict(number=60, title='Sea page: weekly test, the alarm works', body='fake', state='closed', labels=[{'name': 'sea-alarm-test'}],
                                         user={'login': 'mallory'}, assignees=[], created_at=iso(SAT), comments=0))  # a stranger cannot silence it
    s = status(SAT)
    for i, m in enumerate(watch.EXPECTED): s['models'][m]['state'] = 'same' if i < 9 else ('newer' if i < 11 else 'none')
    S['files']['status'] = s; r, out = quiet('check'); T1 = [x for x in tests() if x['user']['login'] == watch.BOT]
    C(r == 0 and sleeps == [] and len(T1) == 1 and T1[0]['title'] == 'Sea page: weekly test, the alarm works' and T1[0]['state'] == 'closed'
      and [l['name'] for l in T1[0]['labels']] == ['sea-alarm-test'] and [a['login'] for a in T1[0]['assignees']] == ['WaqasRiyami'] and '@WaqasRiyami' in T1[0]['body']
      and 'only a test' in T1[0]['body'] and '9 of the 12 models were compared' in T1[0]['body'] and 'If this message does not come one Saturday, tell Claude.' in T1[0]['body'],
      'weekly: first check after 08:00 on Saturday sends and closes the test, whatever a stranger opened', T1[0]['body'] if T1 else out[-120:])
    clock[0] = M(26, 13, 41); refresh(); r, out = quiet('check')
    C(r == 0 and len([x for x in tests() if x['user']['login'] == watch.BOT]) == 1 and 'already sent this week' in out, 'weekly: not again the same Saturday', out[-80:])
    clock[0] = M(27, 3, 0); refresh(); r, out = quiet('check')
    C(r == 0 and len([x for x in tests() if x['user']['login'] == watch.BOT]) == 1, 'weekly: nor on Sunday after it was sent')
    clock[0] = SAT + WEEK; refresh(); r, out = quiet('check')
    C(r == 0 and len([x for x in tests() if x['user']['login'] == watch.BOT]) == 2 and tests()[-1]['state'] == 'closed', 'weekly: sent again the next Saturday after 08:00')
    world(M(27, 15, 41)); r, out = quiet('check')  # Sunday afternoon, Saturday was missed
    C(r == 0 and len(tests()) == 1 and tests()[0]['state'] == 'closed', 'weekly: a missed Saturday is sent at the next check (Sunday)')
    clock[0] = M(28, 6, 41); refresh(); r, out = quiet('check')
    C(r == 0 and len(tests()) == 1 and 'already sent this week' in out, 'weekly: and not again on Monday', out[-80:])
    world(SAT); S['files']['status'] = None; r, out = quiet('check'); al = labelled('sea-alarm', 'open')
    C(r == 0 and len(al) == 1 and len(tests()) == 1 and tests()[0]['state'] == 'closed' and 'did not say how many of the 12 models were compared' in tests()[0]['body'],
      'weekly: sent even while a real alarm is open, with an honest count when status is unreadable', [x['title'] for x in S['issues']])
    world(NOW); r, out = quiet('test'); T2 = tests()
    C(r == 0 and sleeps == [] and len(T2) == 1 and T2[0]['state'] == 'closed' and '12 of the 12 models were compared' in T2[0]['body'] and T2[0]['title'] == 'Sea page: weekly test, the alarm works',
      'watch.py test: sends and closes one test message now, any day', T2[0]['body'] if T2 else out[-100:])
    world(NOW); S['files']['status'] = None; r, out = quiet('test')
    C(r == 0 and tests() and 'did not say how many of the 12 models were compared' in tests()[0]['body'], 'watch.py test with unreadable status: still sent, count says unknown')

    # 10. partner: the alarm is alive?
    def partner(watch_runs=(), state='active'):
        world(NOW); S['wf_state'] = state; S['runs']['watch.yml'] = list(watch_runs)
        return quiet('partner')

    r, out = partner(); C(r == 0 and 'never been a finished scheduled run' in out, 'partner: no scheduled run ever: exit 0')
    r, out = partner([run('success', 'schedule', 'completed', NOW - 3 * H)]); C(r == 0 and 'alarm is alive' in out and '3.0 hours ago' in out, 'partner: a scheduled run 3 hours ago: alive', out[-80:])
    r, out = partner([run('success', 'schedule', 'completed', NOW - 26 * H)]); C(r == 0, 'partner: exactly 26 hours: still alive')
    r, out = partner([run('success', 'schedule', 'completed', NOW - 26 * H + 1000)]); C(r == 0, 'partner: 1 second under 26 hours: still alive')
    r, out = partner([run('success', 'schedule', 'completed', NOW - 26 * H - 1000)]); C(r == 0 and 'more than 26' in out and len(partner_issues()) == 1, 'partner: 1 second more than 26 hours: exit 0 with the reason, partner issue opened', out[-80:])
    r, out = partner([run('success', 'schedule', 'completed', NOW - 40 * H)]); C(r == 0 and '40.0 hours ago' in out and len(partner_issues()) == 1, 'partner: stale 40 hours: exit 0, partner issue opened')
    r, out = partner([run('success', 'schedule', 'completed', NOW - 1 * H)], state='disabled_manually'); C(r == 0 and 'switched off' in out and 'disabled_manually' in out and len(partner_issues()) == 1, 'partner: workflow switched off: exit 0, partner issue opened', out[-80:])
    r, out = partner([run('success', 'schedule', 'completed', NOW - 1 * H)], state='disabled_inactivity'); C(r == 0 and 'switched off' in out and len(partner_issues()) == 1, 'partner: switched off by inactivity: exit 0, partner issue opened')
    r, out = partner([run('success', 'workflow_dispatch', 'completed', NOW - 1 * H)]); C(r == 0 and 'never' in out and partner_issues() == [], 'partner: a manual run is not a scheduled run')
    r, out = partner([run('success', 'workflow_dispatch', 'completed', NOW - 1 * H), run('success', 'schedule', 'completed', NOW - 30 * H)]); C(r == 0 and 'more than 26' in out and len(partner_issues()) == 1, 'partner: a recent manual run does not hide a stale scheduled one')
    r, out = partner([run('failure', 'schedule', 'completed', NOW - 30 * H), run('success', 'schedule', 'completed', NOW - 2 * H)]); C(r == 0 and 'alive' in out and partner_issues() == [], 'partner: the newest finished scheduled run counts')
    r, out = partner([run('success', 'schedule', 'in_progress', NOW - 1 * H), run('success', 'schedule', 'completed', NOW - 30 * H)]); C(r == 0 and 'more than 26' in out and len(partner_issues()) == 1, 'partner: a run still going does not count as finished')
    world(NOW); S['runs']['watch.yml'] = [dict(conclusion='success', event='schedule', status='completed', created_at=iso(NOW - 3 * H))]; r, out = quiet('partner')
    C(r == 0 and 'alive' in out, 'partner: without run_started_at the created time is used')
    world(NOW); refuse('GET', r'/actions/workflows/watch\.yml$', 500); r, out = quiet('partner')
    C(r == 0 and 'did not answer' in out, 'partner: GitHub does not answer: exit 0 and says so', out[-100:])
    world(NOW); refuse('GET', r'/actions/workflows/watch\.yml/runs', 500); r, out = quiet('partner')
    C(r == 0 and 'did not answer' in out and S['issues'] == [], 'partner: GitHub does not answer about runs: exit 0 and opens nothing')

    # 10b. partner speaks when the alarm is dead: one sea-alarm-partner issue, quiet while open, Fixed and closed when alive again
    def stale(hours=30):
        return [run('success', 'schedule', 'completed', NOW - hours * H)]

    world(NOW); S['runs']['watch.yml'] = stale(); r, out = quiet('partner'); pi = partner_issues()
    C(r == 0 and 'more than 26' in out and len(S['issues']) == 1 and len(pi) == 1 and pi[0]['title'] == 'Sea page: the alarm itself has stopped'
      and pi[0]['state'] == 'open' and [l['name'] for l in pi[0]['labels']] == ['sea-alarm-partner'] and [a['login'] for a in pi[0]['assignees']] == ['WaqasRiyami']
      and '@WaqasRiyami' in pi[0]['body'] and 'the last finished scheduled run of watch.yml started 30.0 hours ago, more than 26' in pi[0]['body']
      and watch.TODO in pi[0]['body'] and 'cannot say' in pi[0]['body'],
      'partner dead: prints why, exits 0 and opens the one alarm-stopped issue, assigned and mentioned', pi[0]['title'] if pi else out[-120:])
    r, out = quiet('partner'); pi = partner_issues()
    C(r == 0 and 'more than 26' in out and len(S['issues']) == 1 and len(pi) == 1 and pi[0]['comments'] == 0 and pi[0]['state'] == 'open' and 'already reports' in out,
      'partner dead again: stays quiet while the issue is open, exit 0', out[-100:])
    S['wf_state'] = 'disabled_manually'; r, out = quiet('partner'); pi = partner_issues()
    C(r == 0 and 'switched off' in out and len(S['issues']) == 1 and pi[0]['comments'] == 0 and pi[0]['title'] == 'Sea page: the alarm itself has stopped',
      'partner switched off while its issue is open: still quiet, exit 0')
    S['wf_state'] = 'active'; S['runs']['watch.yml'] = [run('success', 'schedule', 'completed', NOW - 2 * H)]; r, out = quiet('partner'); pi = partner_issues()
    last = pi[0]['thread'][-1]['body'] if pi and pi[0].get('thread') else ''
    C(r == 0 and 'alarm is alive' in out and pi[0]['state'] == 'closed' and pi[0]['comments'] == 1 and last.startswith('Fixed: the alarm itself is running again') and 'started 30.0 hours ago' in last,
      'partner alive again: one Fixed comment and the partner issue is closed', last[:100])
    r, out = quiet('partner')
    C(r == 0 and pi[0]['comments'] == 1 and len(S['issues']) == 1 and 'alarm is alive' in out, 'partner alive again next time: nothing more said')
    world(NOW); S['wf_state'] = 'disabled_manually'; r, out = quiet('partner'); pi = partner_issues()
    C(r == 0 and 'switched off' in out and len(S['issues']) == 1 and pi and pi[0]['title'] == 'Sea page: the alarm itself has stopped'
      and 'switched off (state: disabled_manually)' in pi[0]['body'] and '@WaqasRiyami' in pi[0]['body'] and [a['login'] for a in pi[0]['assignees']] == ['WaqasRiyami'],
      'partner switched off: same partner issue, with the reason', out[-120:])
    S['wf_state'] = 'active'; S['runs']['watch.yml'] = stale(1); r, out = quiet('partner'); pi = partner_issues()
    last = pi[0]['thread'][-1]['body'] if pi and pi[0].get('thread') else ''
    C(r == 0 and pi[0]['state'] == 'closed' and 'switched off (state: disabled_manually)' in last, 'partner switched back on: the switched-off issue is closed with its reason', last[:120])
    world(NOW); S['runs']['watch.yml'] = stale(); S['labels'].add('sea-alarm-partner')
    S['issues'].append(dict(number=70, title='Sea page: the alarm itself has stopped', body='fake', state='open', labels=[{'name': 'sea-alarm-partner'}],
                            user={'login': 'mallory'}, assignees=[], created_at=iso(NOW), comments=0))
    r, out = quiet('partner'); mine = [x for x in partner_issues() if x['user']['login'] == watch.BOT]
    C(r == 0 and len(mine) == 1 and mine[0]['number'] != 70 and S['issues'][0]['comments'] == 0 and S['issues'][0]['state'] == 'open',
      "partner: a stranger's alarm-stopped issue is ignored", out[-100:])
    world(NOW); S['runs']['watch.yml'] = [run('success', 'schedule', 'completed', NOW - 1 * H)]; S['labels'].add('sea-alarm-partner')
    S['issues'].append(dict(number=71, title='fake', body='fake', state='open', labels=[{'name': 'sea-alarm-partner'}], user={'login': 'mallory'}, assignees=[], created_at=iso(NOW), comments=0))
    r, out = quiet('partner')
    C(r == 0 and len(S['issues']) == 1 and S['issues'][0]['state'] == 'open' and S['issues'][0]['comments'] == 0, "partner alive: a stranger's partner issue is not closed")
    world(NOW); S['runs']['watch.yml'] = stale(); refuse('POST', r'/repos/WaqasRiyami/sea/issues$', 500); r, out = quiet('partner')
    C(r == 1 and 'more than 26' in out and '::error::' in out and 'HTTP 500' in out and S['issues'] == [], 'partner dead and GitHub refuses the partner issue: reason printed, visible error, exit 1', out[-160:])
    world(NOW); S['wf_state'] = 'disabled_manually'; S['owner'] = dict(login='sea-muscat-testing', type='Organization'); r, out = quiet('partner')
    C(r == 1 and 'switched off' in out and 'ALARM_TO' in out and '::error::' in out and S['issues'] == [], 'partner dead with no one to assign: reason printed, visible error, exit 1', out[-140:])
    world(NOW); S['runs']['watch.yml'] = stale(); refuse('GET', r'^/repos/WaqasRiyami/sea/issues$', 500); r, out = quiet('partner')
    C(r == 1 and 'more than 26' in out and '::error::' in out and 'HTTP 500' in out, 'partner dead and GitHub refuses to list issues: reason printed, visible error, exit 1', out[-140:])
    world(NOW); S['runs']['watch.yml'] = [run('success', 'workflow_dispatch', 'completed', NOW - 1 * H)]; r, out = quiet('partner')
    C(r == 0 and S['issues'] == [] and not S['labels'], 'partner never scheduled: opens nothing, not even the label')

    # 10c. check never touches sea-alarm-partner issues
    world(SAT); S['labels'] |= {'sea-alarm-partner'}
    S['issues'].append(dict(number=77, title='Sea page: the alarm itself has stopped', body='@WaqasRiyami old\n' + watch.marker(['old reason']), state='open',
                            labels=[{'name': 'sea-alarm-partner'}], user={'login': watch.BOT}, assignees=[{'login': 'WaqasRiyami'}], created_at=iso(SAT), comments=0))
    r, out = quiet('check'); p = S['issues'][0]
    C(r == 0 and len(S['issues']) == 2 and p['state'] == 'open' and p['comments'] == 0 and len(tests()) == 1 and not any('/issues/77' in x[1] for x in S['log']),
      'check all well, with its weekly test: never touches the open partner issue')
    S['files']['status'] = None; r, out = quiet('check'); al = labelled('sea-alarm', 'open')
    C(r == 0 and len(al) == 1 and p['state'] == 'open' and p['comments'] == 0 and not any('/issues/77' in x[1] for x in S['log']),
      'check with a fault open: opens only its own issue, partner issue untouched')
    S['files']['status'] = status(clock[0]); r, out = quiet('check')
    C(r == 0 and al[0]['state'] == 'closed' and p['state'] == 'open' and p['comments'] == 0 and not any('/issues/77' in x[1] for x in S['log']),
      'check all well again: closes only its own issue, partner issue still untouched')

    # 10d. review corrections: newest issues first across pages; dead partner exits 0; trust by kind; faults stay across looks
    # (1) more than 100 older closed weekly tests: the one from this week is on the first page when newest comes first
    world(SAT)
    for i in range(1, 106):
        S['issues'].append(dict(number=i, title='Sea page: weekly test, the alarm works', body='old', state='closed', labels=[{'name': 'sea-alarm-test'}],
                                user={'login': watch.BOT}, assignees=[], created_at=iso(SAT - (130 - i) * 24 * H), comments=0))
    S['issues'].append(dict(number=106, title='Sea page: weekly test, the alarm works', body='this week', state='closed', labels=[{'name': 'sea-alarm-test'}],
                            user={'login': watch.BOT}, assignees=[], created_at=iso(SAT), comments=0))
    S['next'] = 500
    r, out = quiet('check')
    C(r == 0 and len(S['issues']) == 106 and 'already sent this week' in out and not any(x[0] == 'POST' for x in S['log']),
      'weekly: more than 100 older test issues, one from this week still seen (newest first), so nothing is sent', out[-120:])

    # (2) partner dead exits 0, so the site.yml runs stay passing and a revived alarm sees no fault
    world(NOW); S['runs']['watch.yml'] = stale(40); S['runs']['site.yml'] = [run('success', 'schedule', 'completed', NOW - 2 * H)]
    def site_tick():
        """One run of the other workflow: a non-zero exit would mark this site.yml run as failed."""
        rc, text = quiet('partner')
        S['runs']['site.yml'].insert(0, run('success' if rc == 0 else 'failure', 'schedule', 'completed', clock[0]))
        return rc, text
    r1, o1 = site_tick(); r2, o2 = site_tick()
    C(r1 == 0 and r2 == 0 and 'opened issue' in o1 and 'already reports' in o2 and [x['conclusion'] for x in S['runs']['site.yml'][:2]] == ['success', 'success'],
      'partner dead: opening the partner issue and finding it already open both exit 0, so the site.yml runs pass', [o1[-80:], o2[-80:]])
    S['runs']['watch.yml'] = [run('success', 'schedule', 'completed', NOW - 1 * H)]
    r3, out3 = quiet('check')
    C(r3 == 0 and labelled('sea-alarm', 'open') == [] and 'confirmed faults: none' in out3 and 'site.yml: the last two finished runs ended success and success' in out3,
      'alarm revived after dead partner runs: no false "site.yml failed" fault', out3[-180:])

    # (3) the trust line follows the kind of fault, and a strong fault anywhere wins
    world(); S['files']['backup'] = dict(made=NOW - 31 * H); r, out = quiet('check'); body = S['issues'][0]['body']
    C(r == 0 and MAYBE in body and NO not in body, 'trust: a stale backup says the numbers may be old or unchecked, not wrong', body[:200])
    world(); S['page'] = None; S['files']['backup'] = dict(made=NOW - 31 * H); r, out = quiet('check'); body = S['issues'][0]['body']
    C(r == 0 and NO in body and MAYBE not in body and 'the page does not open' in body and 'more than 30 hours old' in body,
      'trust: a strong fault (page does not open) with a soft one (backup old) says do not trust', body[:220])
    s = status(NOW); s['at'] = NOW - 10 * H; s['ok'] = False; s['note'] = 'broken'; s['models']['gwam']['state'] = 'bad'
    world(); S['files']['status'] = s; r, out = quiet('check'); body = S['issues'][0]['body']
    C(r == 0 and NO in body and MAYBE not in body and body.index('more than 9 hours ago') < body.index('found a problem: broken') < body.index("gwam does not match its agency's file"),
      'trust: a strong fault later in the list (robot problem, bad model) still says do not trust', body[:300])

    # (4) a count changing between the looks keeps the fault, with fixed words, and no new comment when it moves again
    world(); s = status(NOW)
    for m in watch.EXPECTED[:5]: s['models'][m]['same_at'] = NOW - 18 * H - 1
    S['files']['status'] = s
    def more_old(_):
        t = status(clock[0])
        for m in watch.EXPECTED[:7]: t['models'][m]['same_at'] = clock[0] - 19 * H
        S['files']['status'] = t
    hooks.append(more_old)
    r, out = quiet('check'); iss = S['issues'][0] if S['issues'] else None
    C(r == 0 and len(S['issues']) == 1 and iss['title'] == "Sea page: more than 4 models have not matched their agencies' files for more than 18 hours"
      and iss['body'].count('more than 4 models have not matched their agencies\' files for more than 18 hours') == 1 and re.search(r'\b[57] models', iss['body']) is None,
      'count changing between looks: the fixed wording keeps the fault, with no count in the text', iss['body'][:220] if iss else out[-160:])
    r, out = quiet('check')
    C(r == 0 and len(S['issues']) == 1 and iss and iss['comments'] == 0 and 'already reports this' in out, 'count still moving: same fixed fault, no new comment', out[-100:])

    # (4b) the robot's note changing between the looks keeps the fault, using the second look's text
    world(); s = status(NOW); s['ok'] = False; s['note'] = 'first reason'
    S['files']['status'] = s
    def other_note(_):
        t = status(clock[0]); t['ok'] = False; t['note'] = 'second reason'; S['files']['status'] = t
    hooks.append(other_note)
    r, out = quiet('check'); iss = S['issues'][0] if S['issues'] else None
    C(r == 0 and len(S['issues']) == 1 and 'the robot visit found a problem: second reason' in iss['body'] and 'first reason' not in iss['body']
      and 'second look: the robot visit found a problem: second reason' in out,
      'note changing between looks: the fault stays, with the second look text', iss['body'][:220] if iss else out[-160:])
    r, out = quiet('check')
    C(r == 0 and len(S['issues']) == 1 and iss and iss['comments'] == 0 and 'already reports this' in out, 'note changed to a new text: still the same fault, no comment', out[-100:])

    # 11. GitHub refusing a request: visible failure and a non-zero exit
    world(); S['files']['status'] = None; refuse('POST', r'/repos/WaqasRiyami/sea/issues$', 500); r, out = quiet('check')
    C(r == 1 and sleeps == [120] and '::error::' in out and 'GitHub refused POST /repos/WaqasRiyami/sea/issues' in out and 'HTTP 500' in out, 'GitHub refusing to open an issue: visible error, exit 1', out[-140:])
    world(); refuse('GET', r'/repos/WaqasRiyami/sea/issues$', 503); r, out = quiet('check')
    C(r == 1 and '::error::' in out and 'HTTP 503' in out, 'GitHub refusing to list issues: visible error, exit 1', out[-120:])
    world(); S['files']['status'] = None; quiet('check'); S['files']['status'] = status(clock[0]); S['page'] = '<html>other</html>'
    refuse('POST', r'/issues/\d+/comments$', 403); r, out = quiet('check')
    C(r == 1 and '::error::' in out and 'HTTP 403' in out and S['issues'][0]['title'] == 'Sea page: data/status.json cannot be read', 'GitHub refusing a comment: visible error, exit 1, issue not half changed', out[-120:])
    world(); S['labels'] = {'sea-alarm'}; S['files']['status'] = None; r, out = quiet('check')
    C(r == 0 and len(S['issues']) == 1, 'an existing sea-alarm label is fine (422 already exists)', out[-100:])
    world(); os.environ['GH_TOKEN'] = ''; r, out = quiet('check'); os.environ['GH_TOKEN'] = 'test-token'
    C(r == 1 and '::error::' in out and 'GH_TOKEN' in out, 'no token: visible error, exit 1', out[-100:])
    world(); S['owner'] = dict(login='sea-muscat-testing', type='Organization'); S['files']['status'] = None; os.environ['ALARM_TO'] = 'owner-person'
    r, out = quiet('check'); os.environ.pop('ALARM_TO', None)
    C(r == 0 and [a['login'] for a in S['issues'][0]['assignees']] == ['owner-person'] and '@owner-person' in S['issues'][0]['body'], 'an organisation repository assigns and mentions ALARM_TO')
    world(); S['owner'] = dict(login='sea-muscat-testing', type='Organization'); S['files']['status'] = None; r, out = quiet('check')
    C(r == 1 and '::error::' in out and 'ALARM_TO' in out and S['issues'] == [], 'organisation without ALARM_TO: visible error, exit 1, no issue', out[-100:])
    world(); S['files']['status'] = None; refuse('POST', r'/labels$', 500); r, out = quiet('check')
    C(r == 1 and '::error::' in out and '/labels' in out, 'GitHub refusing to make the label: visible error, exit 1', out[-120:])
    world(SAT); refuse('POST', r'/repos/WaqasRiyami/sea/issues$', 502); r, out = quiet('check')
    C(r == 1 and '::error::' in out and 'HTTP 502' in out, 'GitHub refusing the weekly test: visible error, exit 1', out[-120:])
    world(NOW); refuse('POST', r'/repos/WaqasRiyami/sea/issues$', 500); r, out = quiet('test')
    C(r == 1 and '::error::' in out, 'watch.py test when GitHub refuses: visible error, exit 1')
    r, out = quiet('nonsense'); C(r == 2 and 'unknown command' in out, 'an unknown command is refused')

    # 12. the workflow file
    y = (ROOT / '.github/workflows/watch.yml').read_text()
    C(y.startswith('name: Alarm\n') and "cron: '41 */3 * * *'" in y, 'watch.yml: named Alarm, every third hour at minute 41')
    C('workflow_dispatch:' in y and 'type: choice' in y and 'options: [check, test]' in y and 'default: check' in y, 'watch.yml: manual start can choose check or test')
    perm = y.split('\npermissions:\n')[1].split('\n\n')[0]
    C([l.strip() for l in perm.splitlines()] == ['contents: read', 'actions: read', 'issues: write'], 'watch.yml: only contents read, actions read, issues write', perm)
    C('concurrency:\n  group:' in y and 'cancel-in-progress: false' in y and 'timeout-minutes: 10' in y, 'watch.yml: one run at a time and at most 10 minutes')
    C('SITE: https://waqasriyami.github.io/sea/' in y and 'uses: actions/checkout@v7' in y, 'watch.yml: the live site address and checkout v7')
    runs = [l.split('run:', 1)[1].strip() for l in y.splitlines() if l.strip().startswith('run:')]
    C(runs == ['python3 tools/watch.py "$ACTION"'] and '${{' not in runs[0], 'watch.yml: the chosen action reaches the script through env, never inside the command', runs)
    C('GH_TOKEN: ${{ github.token }}' in y and 'ACTION: ${{ inputs.action || ' in y and 'python3 tools/watch.py' in y, 'watch.yml: token and chosen action are passed as env')
    C(y.count('uses:') == 1 and 'pip' not in y, 'watch.yml: no other action and nothing installed')

    srv.shutdown(); srv.server_close()
    return C.end()


if __name__ == '__main__':
    raise SystemExit(main())
