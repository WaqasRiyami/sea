"""Other days, other clocks: New Year, leap day, midnight, a phone with the wrong time, days without signal, the kingfish closure."""
from bench import *

BASE = dt.datetime.combine(NOW.date(), dt.time(), MU)


def served(day):
    """The frozen answers, as if the service's first day were another one."""
    t0 = dt.datetime.fromisoformat(day); k = int((t0.replace(tzinfo=MU) - BASE).total_seconds()); T = [(t0 + dt.timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M') for i in range(384)]
    return {'*': lambda j: j['hourly'].update(time=T), 'meta:*': lambda j: j.update({x: j[x] + k for x in ('last_run_initialisation_time', 'last_run_availability_time', 'data_end_time')})}


def main(p):
    C = Tally('Dates'); M = lambda *a: dt.datetime(*a, tzinfo=MU)

    def go(day, now, tz='Asia/Muscat', **k):
        B = Bench(); B.fault = served(day); return B, B.open(p, tz=tz, now=now, **k)
    names = lambda pg: pg.eval_on_selector_all('.g tbody th', 'a=>a.map(x=>x.innerText)'); dim = lambda pg: [c[1].split()[0] == 'o' for c in pg.eval_on_selector_all('.g tbody tr:first-child td', 'a=>a.map(x=>[x.textContent,x.className])')]
    B, pg = go('2026-12-22', M(2026, 12, 22, 17, 40)); L = names(pg); C.say(L[0] == 'Today' and L[9:11] == ['Thu 31 Dec', 'Fri 1 Jan'] and L[15] == 'Wed 6 Jan', 'over New Year', L[9:11])
    wk = pg.eval_on_selector_all('.g tbody th.w', 'a=>a.map(x=>x.innerText.slice(0,3))'); C.say(set(wk) == {'Fri', 'Sat'}, 'weekend is Friday and Saturday', wk); C.say(dim(pg) == [True] * 4, '17:40: today\u2019s 04 to 13 are dimmed', dim(pg)); B.b.close()
    B, pg = go('2028-02-24', M(2028, 2, 24, 9, 0)); L = names(pg); C.say(L[5:7] == ['Tue 29 Feb', 'Wed 1 Mar'], 'leap day 2028', L[4:7]); C.say(dim(pg) == [True, False, False, False], '09:00: only 04 is dimmed', dim(pg)); B.b.close()
    for tz in ('America/Los_Angeles', 'Asia/Tokyo', 'Pacific/Kiritimati', 'UTC'):
        B, pg = go('2026-12-22', M(2026, 12, 22, 1, 30), tz=tz); C.say(names(pg)[0] == 'Today' and names(pg)[1] == 'Wed 23 Dec' and B.when() == 'Refreshed Tue 22 Dec, 01:30', f'phone set to {tz}: still Muscat time', B.when()); B.b.close()
    B, pg = go('2026-12-22', M(2026, 12, 22, 23, 50)); a = names(pg)[1]; B.fault = served('2026-12-23'); pg.clock.fast_forward(15 * 60 * 1000); pg.wait_for_timeout(300); B.ready(); C.say(a == 'Wed 23 Dec' and names(pg)[1] == 'Thu 24 Dec', 'after midnight the days move on by themselves', [a, names(pg)[1]]); B.b.close()
    B, pg = go('2026-12-22', M(2026, 12, 22, 9, 58)); pg.clock.fast_forward(6 * 60 * 1000); pg.wait_for_timeout(100); C.say(dim(pg) == [True, True, False, False], 'a passed hour dims without a refresh', dim(pg)); B.b.close()
    for now, t in ((M(2026, 12, 25, 10, 0), '3 days fast'), (M(2026, 12, 20, 10, 0), '2 days slow')):
        B, pg = go('2026-12-22', now); C.say(names(pg)[1] == 'Wed 23 Dec' and 'date looks wrong' in B.msg(), f'phone clock {t}: uses the service\u2019s date and says so', B.msg()[:70]); B.b.close()
    for hrs, loud in ((3, False), (30, True), (24 * 5, True), (24 * 20, True)):
        B, pg = go('2026-12-22', M(2026, 12, 22, 17, 0)); B.net = False; pg.clock.fast_forward(int(hrs * 3600 * 1000)); pg.wait_for_timeout(300); B.ready(); m, n = B.msg(), B.counts()
        ok = ('saved copy from Tue 22 Dec, 17:00' in m and ('out of date' in m) == loud and n[0] == 6) if hrs < 100 else ('out of date' in m if hrs < 400 else n == []); C.say(ok, f'no signal for {hrs} hours', f'{n[:2]} {m}'); B.b.close()
    for d, say, shut in (('2026-08-14', 'out of season', 0), ('2026-08-15', 'closed by law', 1), ('2026-10-15', 'closed by law', 1), ('2026-10-16', 'in season', 0), ('2026-12-22', 'in season', 0)):
        B, pg = go(d, M(*map(int, d.split('-')), 9, 0)); B.do('tab:fish'); t = pg.inner_text('#views'); c = B.cells()[0][2][0]; C.say(f'kingfish {say}' in t and (c == 'Closed') == bool(shut), f'kingfish on {d}', f"{t.split('kingfish')[1][:34]} | {c}"); B.b.close()
    B, pg = go('2032-02-26', M(2032, 2, 26, 9, 0)); B.do('day:2032-02-29'); t = pg.inner_text('.facts'); C.say(not B.err and re.search(r'High tide, about\s+\d\d:\d\d', t), 'tide table still there on 29 February 2032', t.replace('\n', ' ')[:110]); B.b.close()
    # a link to one day, and the phone's back button
    B, pg = go('2026-12-22', M(2026, 12, 22, 17, 40), path='#2026-12-26'); C.say(pg.inner_text('.dh h2') == 'Sat 26 Dec', 'a link straight to a day', pg.inner_text('.dh h2')); pg.click('#back'); pg.wait_for_timeout(80); C.say(pg.locator('.g').count() == 1, 'its back arrow leads to the table'); B.b.close()
    B, pg = go('2026-12-22', M(2026, 12, 22, 17, 40)); pg.click('.g tbody tr:nth-child(5) td:nth-child(3)'); pg.wait_for_timeout(60); a = pg.inner_text('.dh h2'); pg.click('[aria-label="Day after"]'); pg.click('[aria-label="Day after"]'); b = pg.inner_text('.dh h2'); B.do('models'); B.do('help'); h = pg.inner_text('h1'); pg.go_back(); pg.wait_for_timeout(80); c = pg.inner_text('.dh h2'); pg.go_back(); pg.wait_for_timeout(80)
    C.say([a, b, h, c] == ['Sat 26 Dec', 'Mon 28 Dec', 'What the numbers mean', 'Mon 28 Dec'] and pg.locator('.g').count() == 1 and not B.err, 'back button: help, day, table', [a, b, h, c]); B.b.close()
    return C.end()


if __name__ == '__main__':
    with sync_playwright() as p:
        raise SystemExit(main(p))
