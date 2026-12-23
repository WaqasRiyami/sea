"""The weekly report card: when it is due, what counts as a card, and that neither the branch nor the site ever goes back to an older one.
A small stand-in for GitHub on this computer: a bare repository and a web server. No network."""
import base64, contextlib, functools, http.server, io, json, os, pathlib, re, subprocess, sys, tempfile, threading, time, urllib.error, zipfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
import card, due
from bench import Tally, WAVE

ROOT = pathlib.Path(__file__).resolve().parent.parent
T0 = 1797956429790; WEEK = 7 * 86400_000
new = lambda made=T0, **k: (json.dumps({**dict(made=made, days=90, used=57, models=dict.fromkeys(WAVE, .09), avg=.091), **k}, indent=1) + '\n').encode()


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
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')  # the settings of this computer do not matter
    C = Tally('Report card'); clock = [T0 + WEEK]; time.time = lambda: clock[0] / 1000; time.sleep = lambda s: None
    # 1. what is a card
    C.say(card.made((ROOT / 'data/score.json').read_bytes()) == T0, 'the card in this version is a good one'); good = new()
    C.say(set(due.SEA) == set(json.loads((ROOT / 'data/score.json').read_bytes())['models']) == set(WAVE), 'the six wave models are the same everywhere')
    wrong = dict(empty=b'', half=good[:90], no_json=b'<html>', list=b'[]', number=b'5', no_text=b'\xff\xfe', too_long=good + b' ' * 5000, twice=good.replace(b'"days"', b'"made": 1,\n "days"'), future=new(T0 + 2 * WEEK), seconds=new(T0 // 1000), text=new('1797956429790'), fraction=new(T0 + .5), yes=new(True),
                 few_days=new(used=19), many_days=new(used=91), other_days=new(days=30), one_model_less=new(models=dict.fromkeys(WAVE[1:], .09)), one_more=new(models=dict.fromkeys(WAVE + ['x'], .09)), empty_value=new(models=dict.fromkeys(WAVE, None)), nan=new(avg=float('nan')), minus=new(avg=-.1), huge=new(avg=1e9), extra=new(note='x'))
    for n, b in wrong.items():
        C(card.made(b) == 0, 'must not count as a card', n)
    C.say(not C.bad, f'{len(wrong)} broken cards are refused')

    # 2. when is it due: strictly more than 6.5 days, and only together with other work
    with tempfile.TemporaryDirectory() as t:
        os.chdir(t); os.mkdir('old'); asked = []; run = {m: dict(run=T0 - T0 % 1000) for m in {**due.SEA, **due.AIR}}

        def answer(url, timeout=0):
            asked.append(url); return io.BytesIO(json.dumps(dict(last_run_initialisation_time=T0 // 1000)).encode())
        real, due.urllib.request.urlopen = due.urllib.request.urlopen, answer; edge = T0 + int(6.5 * 864e5); pathlib.Path('old/originals.json').write_text(json.dumps(dict(models=run)))
        for late, visit, go, score in ((-1, 0, 'no', 'no'), (0, 0, 'no', 'no'), (1, 0, 'no', 'yes'), (-1, 4, 'yes', 'no'), (0, 4, 'yes', 'no'), (1, 4, 'yes', 'yes')):
            clock[0] = edge + late; pathlib.Path('old/status.json').write_text(json.dumps(dict(at=clock[0] - visit * 3600_000))); pathlib.Path('old/card.json').write_bytes(good); r = quiet(due.main, 'old', 'schedule')[2]
            C.say(r == dict(go=go, score=score), f'{late:+d} ms from the limit, last visit {visit} h ago', r)
        os.remove('old/card.json'); C.say(quiet(due.main, 'old', 'schedule')[2]['score'] == 'yes', 'without any card a new one is due'); asked.clear(); quiet(due.main, 'old', 'schedule', 'no'); C.say(not asked, 'address switched off: nobody is asked'); due.urllib.request.urlopen = real; os.chdir(ROOT)

    # 3. the branch and the site
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t); (t / 'site/data').mkdir(parents=True); (t / 'site/index.html').write_text('page'); site = t / 'site/data/score.json'; fail = [0]

        class H(http.server.SimpleHTTPRequestHandler):
            def log_message(s, *a): pass

            def do_GET(s):
                code = fail[0].pop(0) if isinstance(fail[0], list) and fail[0] else fail[0]; s.send_error(code) if code else super().do_GET()  # a list: one fault per question
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(t / 'site'))); threading.Thread(target=srv.serve_forever, daemon=True).start(); os.environ['SITE'] = f'http://127.0.0.1:{srv.server_port}/'; os.environ['no_proxy'] = '127.0.0.1'
        G = lambda *a, **k: subprocess.run(['git', *map(str, a)], capture_output=True, check=True, env={**os.environ, **card.BOT}, **k).stdout.decode().strip()
        A, B, D = new(T0 + 1000), new(T0 + 2000), new(T0 + 3000); clock[0] = T0 + WEEK

        def world(own=good, on_site=good, branch=()):
            """A fresh GitHub and a fresh checkout. branch: the commits of report-card, each a dict of files."""
            os.chdir(ROOT); k = len(list(t.glob('r*'))); r, w = t / f'r{k}', t / f'w{k}'; G('init', '-q', '--bare', '-b', 'main', r); G('init', '-q', '-b', 'main', w); os.chdir(w); os.mkdir('data'); own is not None and pathlib.Path('data/score.json').write_bytes(own); pathlib.Path('page').write_text('x')
            G('add', '.'); G('commit', '-q', '-m', 'page'); G('remote', 'add', 'origin', r); G('push', '-q', 'origin', 'HEAD'); fail[0] = 0; site.unlink(missing_ok=True); on_site is not None and site.write_bytes(on_site); [os.environ.pop(x, None) for x in ('NEW_CARD', 'FRESH', 'GITHUB_RUN_ATTEMPT')]
            for f in branch:
                put(f)
            return r

        def put(files, mode='100644'):
            rows = ''.join(f"{mode} blob {G('hash-object', '-w', '--stdin', input=b)}\t{n}\n" for n, b in sorted(files.items())) if files else ''
            tip = G('ls-remote', 'origin', card.REF).split(); tip and G('fetch', '-q', 'origin', card.REF); G('push', '-q', 'origin', G('commit-tree', G('mktree', input=rows.encode()), *(['-p', tip[0]] if tip else []), '-m', 'x') + ':' + card.REF)

        def branch():
            x = G('ls-remote', 'origin', card.REF).split()
            if not x:
                return []
            G('fetch', '-q', 'origin', card.REF); return [subprocess.run(['git', 'show', f'{c}:score.json'], capture_output=True).stdout for c in G('rev-list', 'FETCH_HEAD').split()]
        S = lambda *b: [{'score.json': x} for x in b]

        def pick(b=None, made_in=None, attempt='1'):
            """b: the card that this run hands on; made_in: the attempt that worked it out, None when an earlier run did."""
            os.environ.update(GITHUB_RUN_ATTEMPT=attempt, FRESH=made_in or '', NEW_CARD=base64.b64encode(b or b'').decode()); pathlib.Path('out').unlink(missing_ok=True); r, text, told = quiet(card.pick, 'out'); return r, pathlib.Path('out').read_bytes() if os.path.exists('out') else None, told

        def save(b=None):
            os.environ.pop('NEW_CARD', None); b is not None and os.environ.update(NEW_CARD=base64.b64encode(b).decode()); return quiet(card.save)
        world(); r = pick(); C.say(r == (0, good, dict(store='yes', seed='yes', trouble='no')), 'no branch yet: starts from the card on the site', r[2]); m = G('ls-remote', 'origin', 'refs/heads/main'); r = save(); C.say(r[0] == 0 and branch() == [good], 'first save keeps every byte'); r = save(); C.say(r[0] == 0 and branch() == [good], 'saving twice changes nothing')
        r = save(A); C.say(r[0] == 0 and branch() == [A, good], 'a new card goes on top'); r = pick(); C.say(r == (0, A, dict(store='yes', seed='no', trouble='no')), 'and is what will be published'); r = save(good); C.say(r[0] == 0 and branch() == [A, good], 'an older card never replaces it', r[1].strip()[-60:]); C.say(G('ls-remote', 'origin', 'refs/heads/main') == m, 'main is not touched')
        world(on_site=A); C.say(pick()[1] == A, 'the site is newer than this version: the site counts'); world(on_site=good, branch=S(good, B)); C.say(pick()[1] == B, 'saved but not yet published: the branch counts'); world(on_site=D, branch=S(B)); r = pick(); C.say(r[1] == D and r[2]['seed'] == 'yes', 'published but never saved: it is saved now'); save(); C.say(branch()[0] == D, 'and stays'); world(on_site=B); r = save(A); C.say(r[0] == 0 and branch() == [B], 'no branch yet, and the new card is older than the one on the site: the newer one is saved')
        world(on_site=None); C.say(pick()[:2] == (0, good), 'nothing on the site yet: this version counts'); world(); fail[0] = 503; r = pick(); C.say(r[0] == 1 and r[2]['seed'] == 'no', 'no branch and no answer from the site: nothing is published', r[2]); r = save(); C.say(r[0] != 0 and not branch(), 'nor saved'); r = save(B); C.say(r[0] == 0 and branch() == [B], 'but a new card may be saved')
        # an older version of the workflow may have published a newer card without saving it: a good branch alone proves nothing
        for code, n in ((503, 'no answer'), (404, 'the whole site is missing')):
            world(on_site=D, branch=S(good, B)); fail[0] = code; r = pick(); C.say(r[0] == 1 and r[2]['seed'] == 'no', f'good but older branch, {n}: nothing is published', r[2])
        world(on_site=D[:60], branch=S(good, B)); C.say(pick()[0] == 1, 'the same for half a card on the site'); world(on_site=D, branch=S(good, B)); C.say(pick()[:2] == (0, D), 'the site answers again: its newer card counts')
        world(on_site=D, branch=S(good, B)); fail[0] = [503, 503, 503]; C.say(pick()[:2] == (0, D), 'an answer at the fourth try is good enough')
        world(on_site=D, branch=S(good, B)); fail[0] = 503; C.say(pick(B, '1')[:2] == (0, B), 'worked out and saved in this very run: surely the newest, published'); C.say(pick(B, '1', '2')[0] == 1, 'the same card in a second attempt: not sure any more'); C.say(pick(B)[0] == 1, 'a card of an earlier run: not sure'); C.say(pick(A, '1')[:2] == (0, B), 'this run was overtaken by a saved newer card: that one'); world(on_site=D, branch=S(good)); fail[0] = 503; C.say(pick(B, '1')[0] == 1, 'worked out in this run but not saved: nothing is published')
        world(own=None, on_site=None); r = pick(); C.say(r[0] == 1 and r[1] is None and r[2] == dict(store='yes', seed='no', trouble='no'), 'no card anywhere: nothing is published, a new one may be made', r[2]); world(own=b'{', on_site=b'{', branch=S(b'{')); r = pick(); C.say(r[0] == 1 and r[1] is None and r[2]['trouble'] == 'yes', 'three broken cards: nothing is published'); r = save(A); C.say(r[0] == 0 and branch()[0] == A and pick(A, '1')[:2] == (0, A), 'a new card heals it'); C.say(pick()[0] == 1, 'a later run cannot be sure while the site shows half a card')
        for n, f in (('half a card', {'score.json': B[:50]}), ('a second file', {'score.json': D, 'run.py': b'x'}), ('a second file behind it', {'score.json': D, 'x.py': b'x'}), ('another name', {'card.json': D}), ('nothing', {})):
            world(on_site=good, branch=[*S(good, A), f]); r = pick(); C.say(r[1] == A and r[0] == 0 and r[2] == dict(store='yes', seed='yes', trouble='yes'), f'branch damaged, {n}: its last good card counts', r[2]); save(); C.say(branch()[0] == A and len(branch()) == 4 and pick()[2]['trouble'] == 'no', '  and is put back on top, history kept')
        world(on_site=good, branch=S(good, A)); put({'score.json': D}, '100755'); C.say(pick()[1] == A, 'a file marked as a program is not read'); world(on_site=B, branch=S(good, B, A)); r = pick(); C.say(r[1] == B and r[2]['trouble'] == 'yes', 'branch older than its own past: the newest counts'); fail[0] = 503; world(on_site=good, branch=[*S(A), {'x': b''}]); fail[0] = 503; C.say(pick()[0] == 1, 'damaged branch and no site: nothing is published')
        r_ = world(on_site=A, branch=S(A)); G('remote', 'set-url', 'origin', t / 'gone'); r = pick(); C.say(r[:2] == (0, A) and r[2] == dict(store='no', seed='no', trouble='yes'), 'branch cannot be read: the card on the site stays, no new one is made', r[2]); C.say(save(B)[0] not in (0, None), 'and saving says that it failed'); G('remote', 'set-url', 'origin', r_)
        for rival, want, n in ((D, [D, A], 'a newer one was faster: it stays'), (good, [B, good, A], 'an older one was faster: ours goes on top'), (B, [B, A], 'the same one was faster: once is enough')):
            world(on_site=A, branch=S(A)); ask, once = card.git, [1]

            def git(*a, **k):
                if a[0] == 'push' and once:
                    once.clear(); put({'score.json': rival})
                return ask(*a, **k)
            card.git = git; r = save(B); card.git = ask; C.say(r[0] == 0 and branch() == want, f'two at the same time, {n}')
        world(on_site=A, branch=S(A)); r = save(b'{"made": 1}'); C.say(r[0] not in (0, None) and branch() == [A], 'a broken new card is refused'); pathlib.Path('n').write_bytes(b'{'); C.say(quiet(card.pack, 'n')[0] not in (0, None) and not quiet(card.pack, 'n')[2], 'and not even handed over'); pathlib.Path('n').write_bytes(B); C.say(base64.b64decode(quiet(card.pack, 'n')[2]['card']) == B, 'a good one arrives byte for byte')
        # a card that was made but not saved, and a try without a result
        def last(tries, best=good, down=False):
            """tries: (hours ago, files or None for a broken file, changes)"""
            L = [{**dict(id=i, name=card.TRY, expired=False, created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - h * 3600)), workflow_run=dict(head_branch='main', repository_id=7, head_repository_id=7)), **k} for i, (h, f, k) in enumerate(tries)]

            def gh(tool, *a, **k):
                if tool == 'git':
                    return real(tool, *a, **k)
                n = a[1].split('/')[-2:]
                if n[1] != 'zip':
                    return None if down else json.dumps(dict(artifacts=L)).encode()
                f = tries[int(n[0])][1]; z = io.BytesIO()
                with zipfile.ZipFile(z, 'w') as q:
                    [q.writestr(x, y) for x, y in (f or {}).items()]
                return b'no zip' if f is None else z.getvalue()
            real, card.ask = card.ask, gh; os.environ['GITHUB_REPOSITORY'] = 'x/y'; pathlib.Path('best').write_bytes(best); r = quiet(card.last, 'best')[2]; card.ask = real; return r
        edge = T0 + int(6.5 * 864e5); clock[0] = edge + 60_000; N = new(edge); hand = dict(skip='yes', card=base64.b64encode(N).decode()); full = {'score.json': N}; none = {'started.txt': b'x'}
        C.say(last([]) == {} and last([], down=True) == {}, 'no earlier try, or nobody can tell: a card is worked out'); C.say(last([(1, full, {})]) == hand, 'a card that nobody saved is used again, without a word to the satellites'); C.say(last([(1, full, {})], best=N) == dict(skip='yes'), 'one that is saved already is not a new one')
        C.say([last([(h, none, {})]) for h in (0, 1, 5.9, 6, 30)] == [dict(skip='yes')] * 3 + [{}] * 2, 'a try without a result: again after 6 hours, not before'); C.say(last([(1, none, {}), (3, full, {})]) == dict(skip='yes'), 'the newest try counts'); C.say(last([(1, {'score.json': N[:50]}, {})]) == last([(1, None, {})]) == dict(skip='yes'), 'half a card or a broken file is a try without a result')
        for n, k in (('another repository', dict(workflow_run=dict(head_branch='main', repository_id=7, head_repository_id=8))), ('another branch', dict(workflow_run=dict(head_branch='x', repository_id=7, head_repository_id=7))), ('unknown origin', dict(workflow_run=None)), ('thrown away already', dict(expired=True)), ('another name', dict(name='robot'))):
            C.say(last([(1, full, k)]) == {}, f'not believed: {n}')
        clock[0] = edge + int(7 * 864e5); C.say(last([(168, full, {})]) == {}, 'an unsaved card that is itself too old is not used'); clock[0] = T0 + WEEK
        srv.shutdown(); srv.server_close(); os.chdir(ROOT)

    # 4. the right to write
    y = (ROOT / '.github/workflows/site.yml').read_text(); j = y.split('\n  save:\n')[1].split('\n  site:\n')[0]; C.say(y.count('contents: write') == 1 and 'contents: write' in j, 'only the job "save" may write'); C.say(all(x not in y.split('\n  look:\n')[1].split('\n  save:\n')[0] for x in ('contents: write', 'pages: write', 'actions: write')), 'the job that asks the satellites may only read'); site_job, look_job = y.split('\n  site:\n')[1], y.split('\n  look:\n')[1].split('\n  save:\n')[0]; C.say('      NEW_CARD: ${{ needs.look.outputs.card }}\n      FRESH: ${{ needs.look.outputs.fresh }}\n    steps:' in site_job and '      fresh: ${{ steps.score.outputs.fresh }}\n' in look_job, 'the job "site" is told which card this run worked out, and in which attempt'); C.say('concurrency:\n  group: site\n  cancel-in-progress: false' in y, 'only one run works at a time'); C.say('pip' not in j and [x.split('uses: ')[1] for x in j.splitlines() if 'uses:' in x] == ['actions/checkout@v7'], 'and it installs nothing'); C.say(not re.search(r'\bgit +(push|commit|add|config|pull)\b', y), 'no step uses git by itself')
    return C.end()


if __name__ == '__main__':
    raise SystemExit(main())
