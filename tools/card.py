"""Keeps the weekly report card. main takes changes only by pull request, so the card lives in a branch of its own, report-card.
That branch holds one file, score.json. It is read as data, never checked out and never run. Every save is an ordinary push on top of the last one.
Usage: card.py pick OUT.json    the newest trustworthy card; ends with an error when publishing it could put an older card on the site
       card.py last CARD.json   was a newer card than this one made by an earlier run and never saved, or was one tried just now?
       card.py pack CARD.json   tests a new card and hands it to the job that may save
       card.py save             saves the new card (variable NEW_CARD, from pack) or, without one, the newest trustworthy card
Needs git and the variable SITE. Only Python itself, because "save" runs with the right to write."""
import base64, datetime as dt, http.client, io, json, os, pathlib, subprocess, sys, time, urllib.error, urllib.request, zipfile
from due import SEA

REF, FILE, OWN, MOST = 'refs/heads/report-card', 'score.json', 'data/score.json', 4096
TRY, PAUSE = 'report-card-try', 6 * 36e5  # after a try without a result the satellites are left alone for 6 hours
BOT = {f'GIT_{a}_{b}': v for a in ('AUTHOR', 'COMMITTER') for b, v in (('NAME', 'github-actions[bot]'), ('EMAIL', '41898282+github-actions[bot]@users.noreply.github.com'))}


def ask(tool, *a, data=None):
    """What git or gh says, or None when it failed."""
    try:
        r = subprocess.run([tool, *a], input=data, capture_output=True, timeout=120, env={**os.environ, **BOT})
    except subprocess.TimeoutExpired:
        print(tool, a[0], 'took too long'); return None
    if r.returncode:
        print(tool, a[0], 'failed:', r.stderr.decode(errors='replace').strip()[-300:])
    return None if r.returncode else r.stdout


git = lambda *a, **k: ask('git', *a, **k)


def made(b):
    """When this card was made, or 0 when it is not a complete and possible card."""
    def once(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError('a name twice')
        return dict(pairs)
    try:
        j = json.loads(b.decode(), object_pairs_hook=once) if len(b) <= MOST else {}
        miss = [*j['models'].values(), j['avg']]
        good = (set(j) == {'made', 'days', 'used', 'models', 'avg'} and set(j['models']) == set(SEA) and all(type(x) in (int, float) and 0 <= x < 20 for x in miss)
                and type(j['made']) is int and 1.7e12 < j['made'] <= time.time() * 1000 + 6e5 and type(j['days']) is int and j['days'] == 90 and type(j['used']) is int and 20 <= j['used'] <= 90)
        return j['made'] if good else 0
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return 0


def kept():
    """The branch: ok, absent, damaged or unreadable; its newest commit; its good cards, newest commit first."""
    for i in range(3):
        time.sleep(5 * i); r = git('ls-remote', 'origin', REF)
        if r is not None and not r.strip():
            return 'absent', None, []
        if r and git('fetch', '-q', '--depth=30', 'origin', REF) is not None:
            break
    else:
        return 'unreadable', None, []
    log = git('rev-list', 'FETCH_HEAD').decode().split(); cards = []
    for c in log:
        t = git('ls-tree', c).decode().splitlines(); b = b''
        if len(t) == 1 and t[0].startswith('100644 blob ') and t[0].endswith('\t' + FILE):
            o = t[0].split()[2]; b = git('cat-file', 'blob', o) if int(git('cat-file', '-s', o)) <= MOST else b''
        cards.append(b if made(b) else None)
    return 'ok' if cards[0] else 'damaged', log[0], [b for b in cards if b]


def live():
    """The card on the site now: ok, absent when the site answers but has none, or unknown when there was no usable answer."""
    def get(path):
        with urllib.request.urlopen(urllib.request.Request(f"{os.environ['SITE']}{path}?{int(time.time())}", headers={'Cache-Control': 'no-cache'}), timeout=30) as r:
            return r.read(MOST + 1)
    for i in range(4):
        time.sleep(10 * i)
        try:
            try:
                b = get(f'data/{FILE}')
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                get(''); return 'absent', b''  # the page is there, so the card is really missing
            if made(b):
                return 'ok', b
            print('the card on the site is not complete')
        except (OSError, http.client.HTTPException) as e:
            print('no answer from the site', repr(e)[:120])
    return 'unknown', b''


def best(cards, seen, there):
    """The newest good card of the branch, the site and this version of the page. At the same age the first one wins."""
    own = pathlib.Path(OWN); return max([*cards, there, own.read_bytes() if own.exists() else b''], key=made)


def tell(**k):
    with open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a') as o:
        o.write(''.join(f'{a}={b}\n' for a, b in k.items()))


yes = lambda x: 'yes' if x else 'no'
name = lambda b: f"{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(made(b) / 1000))} UTC" if made(b) else 'none'


def fresh(top):
    """Is the saved card of this age, or an older one, a card that this very run worked out? Then nothing on the site can be newer, because only one run works at a time.
    Another attempt of the same run does not count: other runs may have published in between."""
    new = made(base64.b64decode(os.environ.get('NEW_CARD', ''))); return new and new <= top and os.environ.get('FRESH') == os.environ.get('GITHUB_RUN_ATTEMPT', '1')


def pick(out):
    state, tip, cards = kept(); seen, there = live(); b = best(cards, seen, there)
    # a good branch alone proves nothing: an older version of this workflow publishes cards without saving them. The site itself must answer, or the card must be new
    top = made(cards[0]) if state == 'ok' else 0; safe = made(b) and (seen != 'unknown' or fresh(top))
    back = state == 'ok' and top < max(map(made, cards)); trouble = state in ('damaged', 'unreadable') or back
    tell(store=yes(state != 'unreadable'), seed=yes(safe and state != 'unreadable' and made(b) > top), trouble=yes(trouble))
    if made(b):
        pathlib.Path(out).write_bytes(b)
    print(f'report card: {name(b)} | branch {state}, {name(cards[0]) if cards else "none"} | site {seen}, {name(there)}')
    if trouble:
        print(f"::warning::The branch report-card is {'older than its own past' if back else state}.")
    if not safe:
        print('::error::No report card that is surely the newest. The page on the site stays as it is.')
    return 0 if safe else 1


def last(best_card):
    """Looks at the newest try that a run of main left behind, so that nothing is asked of the satellites twice."""
    a = ask('gh', 'api', f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/artifacts?name={TRY}&per_page=100"); tries = []
    for x in json.loads(a)['artifacts'] if a else []:
        w = x.get('workflow_run') or {}
        if x['name'] == TRY and not x['expired'] and w.get('head_branch') == 'main' and w.get('repository_id') and w.get('head_repository_id') == w['repository_id']:  # never from a copy of the repository
            tries.append((x['created_at'], x['id']))
    if not tries:
        print('no earlier try'); return
    at, i = max(tries); age = time.time() - dt.datetime.fromisoformat(at).timestamp(); z = ask('gh', 'api', f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/artifacts/{i}/zip"); b = b''
    try:
        with zipfile.ZipFile(io.BytesIO(z or b'')) as q:
            b = q.read(FILE) if FILE in q.namelist() and q.getinfo(FILE).file_size <= MOST else b''
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:
        print('the earlier try cannot be read', repr(e)[:80])
    old = pathlib.Path(best_card); old = made(old.read_bytes()) if old.exists() else 0
    if made(b) > old and time.time() * 1000 - made(b) <= 6.5 * 864e5:
        print(f'the card of {name(b)} was made but not saved: it is used now'); tell(skip='yes', card=base64.b64encode(b).decode())
    elif 0 <= age * 1000 < PAUSE:
        print(f'::warning::A report card was tried {age / 3600:.1f} hours ago without a result. Next try after 6 hours.'); tell(skip='yes')
    else:
        print(f'last try {age / 3600:.0f} hours ago')


def pack(new):
    b = pathlib.Path(new).read_bytes()
    if not made(b):
        raise SystemExit('::warning::The new report card is not complete. The older one stays.')
    tell(card=base64.b64encode(b).decode(), fresh=os.environ.get('GITHUB_RUN_ATTEMPT', '1'))


def save():
    new = base64.b64decode(os.environ.get('NEW_CARD', '')); seen, there = live()
    if new and not made(new):
        raise SystemExit('::error::The new report card is not complete. Nothing saved.')
    for i in range(4):  # each round reads what is there now, whatever the last push said
        time.sleep(5 * i); state, tip, cards = kept(); b = best(cards, seen, there)
        if state == 'unreadable':
            continue
        if made(new) > made(b):
            b = new
        elif not made(b) or state != 'ok' and seen == 'unknown':
            raise SystemExit('::error::No report card that is surely the newest. Nothing saved.')
        if state == 'ok' and made(cards[0]) >= made(b):
            print(f'saved: {name(cards[0])}, commit {tip}' + (' | a newer card was there already' if new and cards[0] != new else '')); return 0
        o = git('hash-object', '-w', '--stdin', data=b); t = o and git('mktree', data=f'100644 blob {o.decode().strip()}\t{FILE}\n'.encode())
        c = t and git('commit-tree', t.decode().strip(), *(['-p', tip] if tip else []), '-m', f'Report card of {name(b)}')
        if c:
            git('push', '-q', 'origin', f'{c.decode().strip()}:{REF}')  # never forced: refused when somebody else was faster
    raise SystemExit('::error::The report card could not be saved. The site keeps the last saved one.')


if __name__ == '__main__':
    sys.exit(dict(pick=pick, last=last, pack=pack, save=save)[sys.argv[1]](*sys.argv[2:]))
