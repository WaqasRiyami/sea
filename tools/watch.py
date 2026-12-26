"""The sea forecast alarm: looks at the live page and the data behind it, and tells the owner through GitHub issues.
At most one alarm issue is open (label sea-alarm, written by github-actions[bot]); it is opened for a new fault,
commented on when the faults change, and closed with "Fixed: ..." when all is well again.
Once a week, on the first check after 08:00 Muscat time (UTC+4) on Saturday, one test message is opened and closed.
partner opens one sea-alarm-partner issue when the alarm itself has stopped and closes it when the alarm runs again.
Usage: watch.py check     look now; if anything looks wrong look again after 2 minutes and speak only about what stayed wrong
       watch.py partner   for the other workflow: is the alarm switched on and running on time? If not, open its issue and exit 1
       watch.py test      open and close one test message now (manual start)
Needs the variables GH_TOKEN, GITHUB_REPOSITORY and SITE; ALARM_TO for an organisation repository."""
import base64, datetime, http.client, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from due import SEA, AIR

EXPECTED = list(SEA) + list(AIR)
BOT = 'github-actions[bot]'
HOUR = 36e5
WAIT = 120                    # seconds between the two looks when something looks wrong
SKEW = 60_000                 # a clock this far ahead is tolerated; further ahead is a broken time
STATUS_OLD, SAME_OLD, SAME_MANY_OLD, SAME_MANY, MADE_OLD, PARTNER_OLD = 9 * HOUR, 48 * HOUR, 18 * HOUR, 4, 30 * HOUR, 26 * HOUR
FAILED = ('failure', 'timed_out', 'startup_failure')  # run conclusions that count as a failed run
MUSCAT = datetime.timezone(datetime.timedelta(hours=4))
TODO = 'Open your Claude chat about the sea forecast and ask to look at this.'
TRUST_NO = 'No. Until this is fixed, do not trust the numbers on the page.'
TRUST_MAYBE = 'The numbers may still be right, but they could be old or unchecked. Look at the time and the mark at the top of the page before you use them.'
TEST_TITLE = 'Sea page: weekly test, the alarm works'
PARTNER_TITLE = 'Sea page: the alarm itself has stopped'
PARTNER_TRUST = 'Can the numbers on the page be trusted? The alarm cannot say while it is not running. A problem with the page could go unnoticed.'
SAFE = re.compile(r"[^A-Za-z0-9 .,;:'()\-/%+?!]")


def clean(text, limit=120):
    """Unknown text (such as a note) made safe for an issue: no mentions, no links, no HTML, no markdown, one short line."""
    s = re.sub(r'(?i)\b(?:https?://|www\.)\S+', ' (link removed) ', str(text))
    s = re.sub(r'<[^>]*>', ' ', s)
    s = SAFE.sub(' ', s.replace('@', ' '))
    s = ' '.join(s.split())
    return s if len(s) <= limit else s[:limit].rstrip() + '...'


def num(x):
    """A real number: not a bool, not NaN or infinity, not text."""
    return type(x) is int or (type(x) is float and math.isfinite(x))


def faults_of(facts, now):
    """The faults found in the facts as (key, text) pairs. The key names the fault, the same in both looks even when the
    robot's note or a count changes; the text is the plain-English fault for the issue. now is in milliseconds."""
    f = []
    page = facts.get('page')
    if page is None:
        f.append((('page',), 'the page does not open'))
    elif 'Muscat sea forecast' not in page:
        f.append((('page-says',), 'the page does not say "Muscat sea forecast"'))
    st = facts.get('status')
    if type(st) is not dict:
        f.append((('status',), 'data/status.json cannot be read'))
    else:
        at = st.get('at')
        if not num(at):
            f.append((('at-broken',), 'the time of the last robot visit is broken'))
        elif at > now + SKEW:
            f.append((('at-future',), 'the time of the last robot visit is in the future'))
        elif now - at > STATUS_OLD:
            f.append((('at-old',), 'the last robot visit was more than 9 hours ago'))
        ok = st.get('ok')
        if ok is False:
            note = clean(st.get('note')) if st.get('note') is not None else ''
            f.append((('visit-bad',), 'the robot visit found a problem' + (': ' + note if note else '')))
        elif ok is not True:
            f.append((('ok-unknown',), 'data/status.json does not say whether the robot visit was fine'))
        models = st.get('models')
        if type(models) is not dict:
            f.append((('models',), 'data/status.json does not list exactly the 12 expected models'))
        else:
            if set(models) != set(EXPECTED):
                f.append((('models',), 'data/status.json does not list exactly the 12 expected models'))
            many = 0
            for m in EXPECTED:
                e = models.get(m)
                if type(e) is not dict:
                    continue
                if e.get('state') == 'bad':  # only the state counts; "off" above 0 with "newer" is normal after a new run
                    f.append((('bad', m), f'{m} does not match its agency\'s file'))
                s = e.get('same_at')
                if s is None:  # absent or null: not a fault yet, see notes()
                    continue
                if not num(s):
                    f.append((('same-broken', m), f'the last time {m} matched its agency\'s file is broken'))
                elif s > now + SKEW:
                    f.append((('same-future', m), f'the last time {m} matched its agency\'s file is in the future'))
                else:
                    age = now - s
                    if age > SAME_OLD:
                        f.append((('same-old', m), f'{m} has not matched its agency\'s file for more than 48 hours'))
                    if age > SAME_MANY_OLD:
                        many += 1
            if many > SAME_MANY:
                f.append((('same-many',), f'more than {SAME_MANY} models have not matched their agencies\' files for more than 18 hours'))
    for name in ('backup', 'originals'):
        j = facts.get(name)
        if type(j) is not dict:
            f.append((('file', name), f'data/{name}.json cannot be read'))
        else:
            made = j.get('made')
            if not num(made):
                f.append((('made-broken', name), f'the made time in data/{name}.json is broken'))
            elif made > now + SKEW:
                f.append((('made-future', name), f'the made time in data/{name}.json is in the future'))
            elif now - made > MADE_OLD:
                f.append((('made-old', name), f'data/{name}.json is more than 30 hours old'))
    runs = facts.get('site_runs')
    if type(runs) is list and len(runs) >= 2 and runs[0] in FAILED and runs[1] in FAILED:
        f.append((('site-runs',), 'the last two runs of the site workflow site.yml failed'))
    return f


def judge(facts, now):
    """The plain-English faults in the facts, as a list; decides only, without fetching or speaking. now is in milliseconds."""
    return [text for _, text in faults_of(facts, now)]


def wrong_numbers(keys):
    """True when any of these fault keys (from faults_of) means the numbers on the page may be wrong or unseen: the page
    did not open or is the wrong page, the robot visit found a problem, or a model differs from its agency's file. Other
    faults only leave the numbers old or unchecked. The robot's note is never searched."""
    return any(k[0] in ('page', 'page-says', 'visit-bad', 'bad') for k in keys)


def notes(facts):
    """What could not be checked: printed, but not faults by themselves."""
    out = []
    st = facts.get('status')
    models = st.get('models') if type(st) is dict else None
    if type(models) is dict:
        for m in EXPECTED:
            if m in models and (type(models[m]) is not dict or models[m].get('same_at') is None):
                out.append(f'cannot tell yet since when {m} is unchecked')
    runs = facts.get('site_runs')
    if runs is None:
        out.append('site.yml: the last runs could not be checked' + (f' ({facts["site_runs_note"]})' if facts.get('site_runs_note') else ''))
    elif type(runs) is not list or len(runs) < 2:
        out.append(f'site.yml: only {len(runs) if type(runs) is list else 0} finished run(s) found, so the last two cannot be compared')
    else:
        out.append(f'site.yml: the last two finished runs ended {runs[0]} and {runs[1]}')
    return out


def now_ms():
    return int(time.time() * 1000)


class Fail(Exception):
    """GitHub refused a request or could not be reached."""


def repo():
    r = os.environ.get('GITHUB_REPOSITORY', '').strip()
    if r.count('/') != 1 or not all(r.split('/')):
        raise Fail('GITHUB_REPOSITORY is not set like owner/name')
    return r


def api():
    return os.environ.get('GITHUB_API_URL', 'https://api.github.com').rstrip('/')


def decode(raw):
    if not raw:
        return None
    try:
        return json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None


def call(method, path, data=None, allow=()):
    """One GitHub REST call; returns (status, parsed answer or None). Raises Fail when GitHub does not answer or refuses."""
    token = os.environ.get('GH_TOKEN', '').strip()
    if not token:
        raise Fail('GH_TOKEN is not set')
    body = None if data is None else json.dumps(data).encode('utf-8')
    req = urllib.request.Request(api() + path, data=body, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
        'Content-Type': 'application/json', 'User-Agent': 'sea-forecast-alarm'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read()
    except (OSError, http.client.HTTPException) as e:
        raise Fail(f'GitHub did not answer {method} {path.split("?")[0]}: {repr(e)[:120]}')
    if code >= 400 and code not in allow:
        j = decode(raw)
        msg = str(j.get('message', ''))[:120] if type(j) is dict else ''
        raise Fail(f'GitHub refused {method} {path.split("?")[0]}: HTTP {code}' + (f' ({msg})' if msg else ''))
    return code, decode(raw)


def need(method, path, data=None):
    code, j = call(method, path, data)
    if j is None and code != 204:
        raise Fail(f'GitHub sent an unreadable answer to {method} {path.split("?")[0]}')
    return j


def bot_issues(label, state='open'):
    """Issues of ours carrying the label: label AND author github-actions[bot]. Others' issues are never trusted or touched.
    Asks for the newest first, so a page holds the newest ones; the answer is sorted by number as before."""
    q = urllib.parse.urlencode({'state': state, 'labels': label, 'sort': 'created', 'direction': 'desc', 'per_page': 100})
    j = need('GET', f'/repos/{repo()}/issues?{q}')
    if type(j) is not list:
        raise Fail('GitHub sent no list of issues')
    out = []
    for x in j:
        if type(x) is not dict or 'pull_request' in x or type(x.get('number')) is not int:
            continue
        u = x.get('user')
        if type(u) is not dict or u.get('login') != BOT:
            continue
        if any(type(l) is dict and l.get('name') == label for l in (x.get('labels') or [])):
            out.append(x)
    return sorted(out, key=lambda x: x['number'])


def target():
    """The GitHub login to assign and mention: the repository owner when that is a person, otherwise ALARM_TO."""
    j = need('GET', f'/repos/{repo()}')
    owner = j.get('owner') if type(j) is dict else None
    if type(owner) is dict and owner.get('type') == 'User' and owner.get('login'):
        login = str(owner['login'])
    else:
        login = os.environ.get('ALARM_TO', '').strip()
        if not login:
            raise Fail('ALARM_TO is not set: an organisation repository has no owner to assign')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', login):
        raise Fail(f'not a valid GitHub login to alert: {login[:40]!r}')
    return login


def ensure_label(name, color, description):
    # 422 usually means the label is already there; if it was refused for another reason, opening the issue will say so
    call('POST', f'/repos/{repo()}/labels', {'name': name, 'color': color, 'description': description}, allow=(422,))


def marker(faults):
    """The fault list kept in the issue body, base64 inside an HTML comment so it is invisible and has no markdown."""
    return '<!-- sea-alarm: ' + base64.b64encode(json.dumps(faults).encode('utf-8')).decode('ascii') + ' -->'


def marked(body):
    """The fault list last written into one of our issue bodies, or None when it cannot be read."""
    if type(body) is not str:
        return None
    m = re.search(r'<!-- sea-alarm: ([A-Za-z0-9+/=]+) -->', body)
    if not m:
        return None
    try:
        x = json.loads(base64.b64decode(m.group(1)).decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None
    return x if type(x) is list and all(type(s) is str for s in x) else None


def title(faults):
    t = 'Sea page: ' + faults[0]
    if len(faults) > 1:
        t += f' (and {len(faults) - 1} more)'
    return t[:256]


def alarm_body(faults, who, changed=False, wrong=False):
    trust = TRUST_NO if wrong else TRUST_MAYBE
    lines = [f'@{who} ' + ('The problem with the sea forecast page has changed.' if changed else 'The sea forecast alarm found a problem on the page.'),
             '', 'What is wrong now:' if changed else 'What is wrong:', *[f'- {x}' for x in faults], '', 'Can the numbers on the page be trusted? ' + trust, '',
             'What to do: ' + TODO, '', marker(faults)]
    return '\n'.join(lines)


def compared(facts):
    """How many of the 12 models were compared with their agency's file at the last robot visit; None when unknown."""
    st = facts.get('status')
    models = st.get('models') if type(st) is dict else None
    if type(models) is not dict:
        return None
    return sum(1 for m in EXPECTED if type(models.get(m)) is dict and models[m].get('state') in ('same', 'bad'))


def test_body(facts, who):
    n = compared(facts)
    said = ('the last visit did not say how many of the 12 models were compared with their agency\'s own file' if n is None
            else f'at the last visit, {n} of the 12 models were compared with their agency\'s own file')
    return f'@{who} This is only a test of the sea forecast alarm: {said}. If this message does not come one Saturday, tell Claude.'


def send_test(facts):
    """Open one test message, assigned and mentioned, then close it."""
    who = target()
    ensure_label('sea-alarm-test', '0e8a16', 'Weekly test of the sea forecast alarm')
    j = need('POST', f'/repos/{repo()}/issues', {'title': TEST_TITLE, 'body': test_body(facts, who), 'labels': ['sea-alarm-test'], 'assignees': [who]})
    n = j.get('number') if type(j) is dict else None
    if type(n) is not int:
        raise Fail('GitHub did not return the new test issue number')
    need('PATCH', f'/repos/{repo()}/issues/{n}', {'state': 'closed'})
    print(f'test message: opened and closed issue #{n}')
    return n


def speak(faults, facts, wrong=False):
    """Say in GitHub issues what judge found: open, stay quiet on a repeat, comment on a change, or say Fixed and close.
    wrong says whether the numbers themselves may be wrong or unseen, for the trust line in the issue text."""
    ours = bot_issues('sea-alarm', 'open')
    cur = ours[0] if ours else None
    if not faults:
        if cur:
            prev = marked(cur.get('body')) or []
            said = 'Fixed: ' + '; '.join(prev) if prev else 'Fixed: the problem with the sea forecast page is gone'
            need('POST', f'/repos/{repo()}/issues/{cur["number"]}/comments', {'body': said})
            need('PATCH', f'/repos/{repo()}/issues/{cur["number"]}', {'state': 'closed'})
            print(f'alarm: issue #{cur["number"]} said Fixed and is closed')
        else:
            print('alarm: nothing to report')
        return
    if not cur:
        who = target()
        ensure_label('sea-alarm', 'b60205', 'The sea forecast alarm found a problem')
        j = need('POST', f'/repos/{repo()}/issues', {'title': title(faults), 'body': alarm_body(faults, who, wrong=wrong), 'labels': ['sea-alarm'], 'assignees': [who]})
        print(f'alarm: opened issue #{j.get("number") if type(j) is dict else "?"}: {title(faults)}')
        return
    if marked(cur.get('body')) == faults:
        print(f'alarm: issue #{cur["number"]} already reports this; staying quiet')
        return
    who = target()
    body = alarm_body(faults, who, changed=True, wrong=wrong)
    need('POST', f'/repos/{repo()}/issues/{cur["number"]}/comments', {'body': body})
    need('PATCH', f'/repos/{repo()}/issues/{cur["number"]}', {'title': title(faults), 'body': body})
    print(f'alarm: issue #{cur["number"]} changed to: {title(faults)}')


def partner_report(reason):
    """One alarm-stopped issue of ours, opened once; while it is open, stay quiet."""
    ours = bot_issues('sea-alarm-partner', 'open')
    if ours:
        print(f'partner: issue #{ours[0]["number"]} already reports the alarm has stopped; staying quiet')
        return
    who = target()
    ensure_label('sea-alarm-partner', '5319e7', 'The sea forecast alarm itself has stopped')
    body = '\n'.join([f'@{who} The sea forecast alarm itself has stopped.', '', 'What is wrong:', f'- {reason}', '', PARTNER_TRUST, '',
                      'What to do: ' + TODO, '', marker([reason])])
    j = need('POST', f'/repos/{repo()}/issues', {'title': PARTNER_TITLE, 'body': body, 'labels': ['sea-alarm-partner'], 'assignees': [who]})
    print(f'partner: opened issue #{j.get("number") if type(j) is dict else "?"}: {PARTNER_TITLE}')


def partner_fixed():
    """The alarm is running again: on any open alarm-stopped issue of ours, one Fixed comment, then close it."""
    for x in bot_issues('sea-alarm-partner', 'open'):
        prev = marked(x.get('body')) or []
        said = 'Fixed: the alarm itself is running again' + (f' (was: {"; ".join(prev)})' if prev else '')
        need('POST', f'/repos/{repo()}/issues/{x["number"]}/comments', {'body': said})
        need('PATCH', f'/repos/{repo()}/issues/{x["number"]}', {'state': 'closed'})
        print(f'partner: issue #{x["number"]} said Fixed and is closed')


def fetch(url, timeout=30):
    """The bytes of a web address, or None when it does not answer with a good answer."""
    try:
        req = urllib.request.Request(url, headers={'Cache-Control': 'no-cache', 'User-Agent': 'sea-forecast-alarm'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read() if r.status == 200 else None
    except (OSError, http.client.HTTPException, ValueError):
        return None


def parsed(raw):
    if raw is None:
        return None
    try:
        return json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None


def site_base():
    s = os.environ.get('SITE', '').strip()
    if not s:
        raise Fail('SITE is not set')
    return s.rstrip('/') + '/'


def run_readings(filename):
    """The conclusions of the newest finished runs of a workflow, newest first; (None, reason) when they cannot be read."""
    try:
        j = need('GET', f'/repos/{repo()}/actions/workflows/{filename}/runs?status=completed&per_page=10')
    except Fail as e:
        return None, str(e)
    runs = j.get('workflow_runs') if type(j) is dict else None
    if type(runs) is not list:
        return None, 'GitHub sent no list of runs'
    done = [r.get('conclusion') for r in runs if type(r) is dict and r.get('status') == 'completed' and r.get('conclusion')]
    return done[:2], None


def gather():
    """Everything the alarm looks at: the page, the three data files on the live site, and the newest runs of site.yml."""
    base = site_base()
    t = now_ms()
    raw = fetch(f'{base}?{t}')
    facts = {'page': raw.decode('utf-8', 'replace') if raw is not None else None}
    for name in ('status', 'backup', 'originals'):
        facts[name] = parsed(fetch(f'{base}data/{name}.json?{t}'))
    facts['site_runs'], facts['site_runs_note'] = run_readings('site.yml')
    return facts


def due_time(now):
    """The Saturday 08:00 Muscat time whose weekly message is due at now (ms); None while it is Saturday before 08:00."""
    local = datetime.datetime.fromtimestamp(now / 1000, MUSCAT)
    due = datetime.datetime.combine(local.date() - datetime.timedelta(days=(local.weekday() - 5) % 7), datetime.time(8), MUSCAT)
    return int(due.timestamp() * 1000) if local >= due else None


def iso_ms(s):
    try:
        d = datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return int(d.timestamp() * 1000)
    except (ValueError, TypeError, OverflowError):
        return None


def weekly(facts, now):
    """Once a week, on the first check after 08:00 Muscat time on Saturday: one test message, then closed. A missed Saturday
    is caught up at the next check. Sent even while a real alarm is open; never twice in the same week."""
    due = due_time(now)
    if due is None:
        return
    sent = [x for x in bot_issues('sea-alarm-test', 'all') if (iso_ms(x.get('created_at')) or 0) >= due]
    if sent:
        for x in sent:
            if x.get('state') == 'open':  # a close that failed earlier
                need('PATCH', f'/repos/{repo()}/issues/{x["number"]}', {'state': 'closed'})
        print('weekly test: already sent this week')
        return
    send_test(facts)


def check():
    facts = gather()
    now = now_ms()
    first = faults_of(facts, now)
    faults = [text for _, text in first]
    wrong = False
    if first:
        print('something looks wrong:', '; '.join(faults), '- looking again in 2 minutes')
        time.sleep(WAIT)
        facts = gather()
        now = now_ms()
        look = faults_of(facts, now)
        again = dict(look)  # matched by key, so a changed note or count keeps the fault; the second look's text is used
        confirmed = [(key, again[key]) for key, _ in first if key in again]
        faults = [text for _, text in confirmed]
        wrong = wrong_numbers([key for key, _ in confirmed])
        print('second look:', '; '.join(text for _, text in look) if look else 'no faults')
    for line in notes(facts):
        print(line)
    print('confirmed faults:', '; '.join(faults) if faults else 'none')
    speak(faults, facts, wrong)
    weekly(facts, now)
    return 0


def partner():
    """For the other workflow: is the alarm switched on and did its last scheduled run finish within 26 hours?
    When it is dead, print why and open (once) the sea-alarm-partner issue, staying quiet while it is open; exit 0 then,
    because the site runs must not fail while the alarm is down. Exit 1 only when the owner cannot be told (Fail).
    When it runs again, say Fixed and close that issue. Never scheduled, or GitHub does not answer: print it and exit 0,
    opening nothing."""
    try:
        wf = need('GET', f'/repos/{repo()}/actions/workflows/watch.yml')
    except Fail as e:
        print('partner: GitHub did not answer, so the alarm cannot be checked now:', e)
        return 0
    state = wf.get('state') if type(wf) is dict else None
    if state is None:
        print('partner: GitHub did not say whether the alarm workflow is switched on')
        return 0
    if state != 'active':
        reason = f'the alarm workflow watch.yml is switched off (state: {state})'
        print('partner:', reason)
        partner_report(reason)
        return 0
    try:
        j = need('GET', f'/repos/{repo()}/actions/workflows/watch.yml/runs?event=schedule&status=completed&per_page=10')
    except Fail as e:
        print('partner: GitHub did not answer about the runs of watch.yml:', e)
        return 0
    runs = j.get('workflow_runs') if type(j) is dict else None
    if type(runs) is not list:
        print('partner: GitHub sent no runs of watch.yml')
        return 0
    done = [r for r in runs if type(r) is dict and r.get('status') == 'completed' and r.get('event') == 'schedule']
    if not done:
        print('partner: there has never been a finished scheduled run of watch.yml')
        return 0
    stamps = []
    for r in done:
        t = iso_ms(r.get('run_started_at'))
        if t is None:
            t = iso_ms(r.get('created_at'))
        if t is not None:
            stamps.append(t)
    if not stamps:
        print('partner: cannot tell when the last scheduled run of watch.yml started')
        return 0
    age_ms = now_ms() - max(stamps)
    age = age_ms / HOUR
    if age_ms > PARTNER_OLD:
        reason = f'the last finished scheduled run of watch.yml started {age:.1f} hours ago, more than 26'
        print('partner:', reason)
        partner_report(reason)
        return 0
    partner_fixed()
    print(f'partner: the alarm is alive; the last finished scheduled run started {max(age, 0):.1f} hours ago')
    return 0


def test_now():
    raw = fetch(f'{site_base()}data/status.json?{now_ms()}')
    send_test({'status': parsed(raw)})
    return 0


def main(argv):
    cmd = argv[0] if argv else 'check'
    try:
        if cmd == 'check':
            return check()
        if cmd == 'partner':
            return partner()
        if cmd == 'test':
            return test_now()
        print(f'unknown command {cmd!r}; use check, partner or test')
        return 2
    except Fail as e:
        print(f'::error::sea alarm: {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
