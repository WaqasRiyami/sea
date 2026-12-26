"""The background check: when a scheduled start is held back, and what the last visit tells a phone.
No browser and no network: the rules are called directly and the requests are answered by a stand-in."""
import contextlib, inspect, io, json, os, pathlib, re, subprocess, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
import due, visit
from bench import Tally, WAVE, WIND

ROOT = pathlib.Path(__file__).resolve().parent.parent
T0 = 1797956429790; DAY = 86400_000; MINUTE = 60_000
ALL = WAVE + WIND


def quiet(f, *a):
    """What it returned or how it stopped, what it printed, what it handed to the next step."""
    out = pathlib.Path('told'); out.write_text(''); os.environ['GITHUB_OUTPUT'] = str(out.resolve()); s = io.StringIO()
    with contextlib.redirect_stdout(s):
        try:
            r = f(*a)
        except SystemExit as e:
            r = e.code
    return r, s.getvalue() + str(r), dict(x.split('=', 1) for x in out.read_text().splitlines())


def main():
    C = Tally('Background check'); clock = [T0]
    # 1. the brake: a scheduled start less than 45 minutes after the last visit does nothing and asks nobody
    with tempfile.TemporaryDirectory() as t:
        here = os.getcwd(); os.chdir(t); os.mkdir('old'); asked = []; real_time = time.time
        try:
            pathlib.Path('old/originals.json').write_text(json.dumps(dict(models=dict.fromkeys(ALL, dict(run=0)))))
            pathlib.Path('old/card.json').write_text(json.dumps(dict(made=T0 - 8 * DAY)))

            def answer(url, timeout=0):
                asked.append(url); return io.BytesIO(json.dumps(dict(last_run_initialisation_time=T0 // 1000)).encode())
            real_urlopen, due.urllib.request.urlopen = due.urllib.request.urlopen, answer
            clock[0] = T0; time.time = lambda: clock[0] / 1000; now = time.time() * 1000; asks = len(due.SEA) + len(due.AIR)

            def check(name, event, status, go, score, n, text=''):
                p = pathlib.Path('old/status.json')
                if status is None:
                    p.unlink(missing_ok=True)
                else:
                    p.write_bytes(status if isinstance(status, bytes) else json.dumps(status).encode())
                asked.clear(); r, out, told = quiet(due.main, 'old', event)
                C.say(told == dict(go=go, score=score) and len(asked) == n and text in out, name, f'{told} asked {len(asked)}')

            check('1 ms before 45 minutes: held back, nothing asked', 'schedule', dict(at=now - 45 * MINUTE + 1), 'no', 'no', 0, 'nothing to do')
            check('exactly 45 minutes after the last visit: runs', 'schedule', dict(at=now - 45 * MINUTE), 'yes', 'yes', asks)
            check('1 ms after 45 minutes: runs', 'schedule', dict(at=now - 45 * MINUTE - 1), 'yes', 'yes', asks)
            check('last visit in the future: runs', 'schedule', dict(at=now + MINUTE), 'yes', 'yes', asks)
            check('no status file yet: runs', 'schedule', None, 'yes', 'yes', asks)
            check('broken status file: runs', 'schedule', b'{"at":', 'yes', 'yes', asks)
            check('status file that is not a JSON object: runs', 'schedule', b'[1]', 'yes', 'yes', asks)
            check('a status time that is not a number: runs', 'schedule', dict(at='yesterday'), 'yes', 'yes', asks)
            check('true instead of a status time: runs', 'schedule', dict(at=True), 'yes', 'yes', asks)
            check('a push with the last visit just now: never held back', 'push', dict(at=now), 'yes', 'yes', asks)
            check('a manual start with the last visit just now: never held back', 'workflow_dispatch', dict(at=now), 'yes', 'yes', asks)
            check('a due report card still waits when held back', 'schedule', dict(at=now - MINUTE), 'no', 'no', 0, 'nothing to do')
        finally:
            due.urllib.request.urlopen = real_urlopen; time.time = real_time; os.chdir(here)

    # 2. what visit.py writes: the note, the counts, and when each model was last the same
    now = T0 + 5 * DAY

    def models(states=None, spare=()):
        return {k: dict(state=(states or {}).get(k, 'same'), n=96, off=0, spare=k in spare, at=now - 1000) for k in ALL}

    r = visit.result(models(), [], [], [], {}, now)
    full = {k: dict(state='same', n=96, off=0, spare=False, at=now - 1000, same_at=now) for k in ALL}
    C.say(r == dict(at=now, ok=True, note='everything worked, all 12 models compared', of=12, compared=12, models=full),
          'nothing wrong, all 12 compared: everything worked, all 12 models compared', r['note'])
    r = visit.result(models({'gwam': 'none'}), [], [], [], {}, now)
    C.say(r['ok'] is True and r['note'] == 'the page worked, 11 of 12 models compared' and (r['of'], r['compared']) == (12, 11),
          'nothing wrong, 11 compared: the page worked, 11 of 12 models compared', r['note'])
    C.say(r['models']['gwam'] == dict(state='none', n=96, off=0, spare=False, at=now - 1000, same_at=None),
          'every present field of an unchecked model is kept, and same_at is null', r['models']['gwam'])
    r = visit.result(models({'gwam': 'bad'}), ['Al Sifah: 2 averages do not add up'], [], [], {}, now)
    C.say(r['ok'] is False and r['note'] == 'Al Sifah: 2 averages do not add up; differs from the owner\u2019s file: gwam; 11 of 12 models compared',
          'a fault keeps its text and the count follows it', r['note'])
    r = visit.result(models(), ['Al Sifah: 64 of 64 hours are missing'], [], [], {}, now)
    C.say(r['ok'] is False and r['note'] == 'Al Sifah: 64 of 64 hours are missing; all 12 models compared',
          'a fault with every model compared still shows the count', r['note'])
    extra = 'Al Fahl: 1 model left out (gwam: no answer)'
    r = visit.result(models({'gwam': 'none'}, spare=('ecmwf_wam',)), [], [extra], [429], {}, now)
    C.say(r['note'] == 'the page worked, 11 of 12 models compared; ' + extra + '; 1 models were checked from the site\u2019s own copy, because the live service did not answer (daily limit of a shared address)',
          'present notes are kept; a spare copy and the daily limit follow the count', r['note'])
    r = visit.result(models({'gwam': 'none'}, spare=('ecmwf_wam',)), [], [], [503], {}, now)
    C.say(r['note'].endswith('did not answer') and 'daily limit' not in r['note'], 'a spare copy without a 429 does not name the daily limit', r['note'])
    r = visit.result(models(spare=('ecmwf_wam',)), [], [extra], [], {}, now)
    C.say(r['ok'] is True and r['note'] == 'everything worked, all 12 models compared; ' + extra + '; 1 models were checked from the site\u2019s own copy, because the live service did not answer',
          'all compared with a note kept: everything worked, all 12 models compared, then the note', r['note'])
    r = visit.result(models({'gwam': 'bad'}, spare=('ecmwf_wam',)), ['Al Sifah: 2 averages do not add up'], [extra], [], {}, now)
    C.say(r['note'] == 'Al Sifah: 2 averages do not add up; differs from the owner\u2019s file: gwam; 11 of 12 models compared; ' + extra + '; 1 models were checked from the site\u2019s own copy, because the live service did not answer',
          'a fault, the bad model, the count and every note all stay in order', r['note'])

    # same_at: now when the model is same in this visit; otherwise the previous time if it is a real past time; else null
    T = now - 3 * 3600_000
    r = visit.result(models({'gwam': 'none', 'ecmwf_wam': 'bad'}), [], [], [], {'models': {'gwam': dict(same_at=T), 'ecmwf_wam': dict(same_at=T), 'ncep_gfswave016': dict(same_at=T)}}, now)
    C.say(r['models']['gwam']['same_at'] == T, 'not compared this time: same_at carried over from the previous file')
    C.say(r['models']['ecmwf_wam']['same_at'] == T, 'differs this time: same_at stays when it was last the same')
    C.say(r['models']['ncep_gfswave016']['same_at'] == now, 'same this time: same_at is now, not the older time', r['models']['ncep_gfswave016']['same_at'])
    C.say((r['of'], r['compared']) == (12, 10), 'two models not same this visit: 10 of 12 compared', (r['of'], r['compared']))
    r = visit.result(models({'gwam': 'none'}), [], [], [], {'models': {'gwam': dict(same_at=now)}}, now)
    C.say(r['models']['gwam']['same_at'] == now, 'a previous time equal to now is not in the future: kept')
    for label, prev in (('no previous file', {}), ('previous file without that model', {'models': {'ecmwf_wam': dict(same_at=T)}}),
                        ('previous models that are not a list of models', {'models': []}), ('previous model that is not an object', {'models': {'gwam': 5}}),
                        ('previous file that is not an object', []), ('previous file without models', {'at': T}),
                        ('value that is not a number', {'models': {'gwam': dict(same_at='yesterday')}}),
                        ('true instead of a number', {'models': {'gwam': dict(same_at=True)}}),
                        ('NaN', {'models': {'gwam': dict(same_at=float('nan'))}}),
                        ('a time in the future', {'models': {'gwam': dict(same_at=now + 1)}})):
        r = visit.result(models({'gwam': 'none'}), [], [], [], prev, now)
        C.say(r['models']['gwam']['same_at'] is None, 'same_at counts as missing: ' + label, r['models']['gwam']['same_at'])
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        C.say(visit.earlier(t / 'missing.json') == {}, 'no previous status file: nothing carried over')
        (t / 'broken.json').write_bytes(b'{"models":')
        C.say(visit.earlier(t / 'broken.json') == {}, 'broken previous status file: nothing carried over')
        (t / 'list.json').write_bytes(b'[]')
        C.say(visit.earlier(t / 'list.json') == {}, 'previous status file that is not an object: nothing carried over')
        (t / 'good.json').write_text(json.dumps(dict(models={'gwam': dict(same_at=T)})))
        C.say(visit.earlier(t / 'good.json')['models']['gwam']['same_at'] == T, 'a good previous status file is read')
        C.say(visit.earlier(None) == {}, 'no previous status file named: nothing carried over')
    p = list(inspect.signature(visit.main).parameters.values())
    C.say(len(p) == 4 and p[3].name == 'previous' and p[3].default is None, 'visit.py takes the previous status file as an optional fourth argument', [x.name for x in p])
    code = 'import sys; sys.path.insert(0, %r); import visit; print("playwright" in sys.modules)' % str(ROOT / 'tools')
    o = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    C.say(o.returncode == 0 and o.stdout.strip() == 'False', 'importing visit.py brings in no browser', (o.stdout.strip(), o.stderr[-100:]))

    # 3. the workflow: four minutes, the new test steps, the previous status handed to the robot, and the alarm check
    y = (ROOT / '.github/workflows/site.yml').read_text(encoding='utf-8')
    try:
        import yaml
    except ImportError:
        yaml = None
    wf, schedule = None, None
    if yaml:
        try:
            wf = yaml.safe_load(y); on = wf.get('on', wf.get(True)) if isinstance(wf, dict) else None
            schedule = [x.get('cron') for x in (on or {}).get('schedule', [])]
            C.say(isinstance(wf, dict) and isinstance(on, dict) and isinstance(wf.get('jobs'), dict), 'site.yml loads as YAML')
        except Exception as e:
            C.say(False, 'site.yml loads as YAML', repr(e))
    else:
        m = re.search(r"^\s*-\s*cron:\s*['\"]?([^'\"#\n]+)", y, re.M); schedule = [m[1].strip()] if m else []
        C.say('\njobs:\n' in '\n' + y and '\n  test:\n' in y and '\n  site:\n' in y, 'site.yml looks like a workflow (no YAML package: checked as text)')
    C.say(schedule == ['7,22,37,52 * * * *'], 'the schedule runs at minutes 7, 22, 37 and 52 of every hour', schedule)
    cron = next((l for l in y.splitlines() if 'cron:' in l), '')
    C.say('GitHub skips' in cron, 'the schedule says in a comment that GitHub skips many starts', cron.strip()[:110])
    test_job, site_job = y.split('\n  test:\n', 1)[1].split('\n  look:\n', 1)[0], y.split('\n  site:\n', 1)[1]
    for cmd, name in (('python tests/check_chart.py', "The agency's chart, midnight and noon"), ('python tests/check_background.py', 'When the background check runs and what it says'), ('python tests/check_watch.py', 'The alarm rules')):
        C.say(name in test_job and 'run: ' + cmd in test_job, f'the test job runs {cmd}')
    C.say('for f in originals backup status; do' in site_job, 'the site job fetches status.json from the live site')
    C.say('python tools/visit.py _site new/status.json new old/status.json' in site_job, 'the previous status is passed to visit.py as the fourth argument')
    if wf:
        steps = wf['jobs']['site']['steps']; a = steps[-1]; perms = wf['jobs']['site'].get('permissions', {})
        C.say(a.get('name') == 'Is the alarm still running' and a.get('if') == '${{ !cancelled() }}' and a.get('env', {}).get('GH_TOKEN') == '${{ github.token }}' and a.get('run') == 'python3 tools/watch.py partner' and perms.get('actions') == 'read',
              'the last step of the job "site" checks the alarm, even after a failure', a)
        C.say(perms.get('issues') == 'write' and all((v.get('permissions') or {}).get('issues') != 'write' for name, v in wf['jobs'].items() if name != 'site') and (wf.get('permissions') or {}).get('issues') != 'write',
              'only the job "site" may open an issue, so the alarm can say it has stopped', perms)
    else:
        alarm = r"- name: Is the alarm still running\n        if: \$\{\{ !cancelled\(\) \}\}\n        env:\n          GH_TOKEN: \$\{\{ github\.token \}\}\n        run: python3 tools/watch\.py partner$"
        C.say(bool(re.search(alarm, site_job.rstrip())) and 'actions: read' in site_job.split('    steps:')[0],
              'the last step of the job "site" checks the alarm, even after a failure')
        others = y.split('\n  site:\n')[0]
        C.say('issues: write' in site_job.split('    steps:')[0] and 'issues: write' not in others,
              'only the job "site" may open an issue, so the alarm can say it has stopped')
    return C.end()


if __name__ == '__main__':
    raise SystemExit(main())
