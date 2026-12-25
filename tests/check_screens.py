"""Does everything fit, at every phone and computer size, with small and with cyclone-size numbers? Text cut off, sideways scrolling, tap sizes, and (with axe-core) readability."""
import os
from bench import *

FIT = """()=>{const bad=[],seen=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0};
for(const c of document.querySelectorAll('th,td,.dn,.t td span:not(.vh),.tabs button,.views button,.views p,.fd,.when,.mod,#area,.sel,.cap p,.days button,.dh h2,.facts dd,.ml b,.ml span,.scale span,.txt,h1:not(.vh),.sec,#msg')){if(!seen(c)||c.closest('.vh'))continue;
let a={left:1e9,right:-1e9,width:0};const b=c.getBoundingClientRect(),W=document.createTreeWalker(c,4);for(let n;n=W.nextNode();){if(n.parentElement.closest('.vh')||!n.data.trim())continue;const r=document.createRange();r.selectNodeContents(n);for(const q of r.getClientRects())a={left:Math.min(a.left,q.left),right:Math.max(a.right,q.right),width:1}}if(c.tagName==='SELECT'?c.scrollWidth>c.clientWidth+1:(a.width&&(a.left<b.left-1||a.right>b.right+1)))bad.push((c.className||c.tagName)+': '+(c.textContent||'').trim().slice(0,30)+' +'+Math.round(Math.max(b.left-a.left,a.right-b.right)))}
const T=document.querySelector('.top'),k=[...T.querySelectorAll('.lf,.rt')].map(e=>e.getBoundingClientRect());if(k[0].right>k[1].left+1)bad.push('top bar overlaps by '+Math.round(k[0].right-k[1].left));
return{side:document.documentElement.scrollWidth-innerWidth,bad:[...new Set(bad)]}}"""
TAP = """()=>[...document.querySelectorAll('button,select,a[href]')].filter(e=>e.offsetParent&&!e.closest('dd,p')).map(e=>{const r=e.getBoundingClientRect();return[Math.round(Math.min(r.width,r.height)),e.id||e.dataset.do||e.textContent.slice(0,14)]}).sort((a,b)=>a[0]-b[0])[0]"""


def scaled(box):
    def g(j):
        for k, f in box.items():
            for v in j['hourly']:
                if v.endswith(k):
                    j['hourly'][v] = [None if x is None else round(f(x), 2) for x in j['hourly'][v]]
    return g


def every(B, C, label, sizes, areas=AREAS):
    """All screens at all sizes."""
    pg = B.pg; day = '2026-12-26'; worst = []
    for a in areas:
        if B.pg.input_value('#area') != a:
            B.area(a)
        for w, h in sizes:
            pg.set_viewport_size({'width': w, 'height': h}); pg.wait_for_timeout(150)
            for full in (False, True):
                B.do('tab:h')
                if pg.evaluate('()=>SEA.S.full') != full:
                    B.do('full')
                for t in ('h', 'sh', 'sp', 'pw', 'ws', 'fish'):
                    B.do('tab:' + t)
                    for v in ('avg', 'rng', 'one') if t != 'fish' else ('avg',):
                        if t != 'fish':
                            B.do('view:' + v)
                        if v == 'one':
                            L = pg.eval_on_selector_all('#one option:not(:disabled)', 'o=>o.map(x=>x.value)'); pg.select_option('#one', L[(w + ord(t[0])) % len(L)])
                        o = pg.evaluate(FIT); C(not o['bad'] and o['side'] <= 0, label, a, w, 'full' if full else 'short', t, v, o); worst += o['bad'][:1]
                        if v != 'one' and w >= 344:
                            k = pg.evaluate("()=>document.querySelector('.cap p').getBoundingClientRect().height"); C(k < 38, label, a, w, 'the line above the table takes at most two lines', t, v, full, k)
                    if t == 'fish':
                        B.do('tab:h'); B.do('view:avg'); B.do('tab:fish')
            if w < 940:
                for full in (True, False):
                    B.do('tab:h')
                    if pg.evaluate('()=>SEA.S.full') != full:
                        B.do('full')
                    for v in ('avg', 'rng', 'one'):
                        B.do('view:' + v); B.do('day:' + day); o = pg.evaluate(FIT); C(not o['bad'] and o['side'] <= 0, label, a, w, 'day', 'full' if full else 'short', v, o); worst += o['bad'][:1]; pg.go_back(); pg.wait_for_timeout(30)
                B.do('view:avg')
            else:
                B.do('tab:h'); B.do('view:avg')
            for s in ('models', 'help'):
                B.do(s); o = pg.evaluate(FIT); C(not o['bad'] and o['side'] <= 0, label, a, w, s, o); pg.go_back(); pg.wait_for_timeout(30)
    print(f'  {label}: {len(worst)} places too tight', worst[:6], flush=True)


SIZES = [(320, 568), (344, 700), (360, 640), (375, 667), (384, 700), (384, 760), (390, 844), (412, 800), (430, 932), (540, 720), (768, 1024), (1000, 700), (1280, 800), (1920, 1000)]


def main(p):
    C = Tally('Screens')
    B = Bench(**{'originals': F['originals'], 'score': dict(days=90, models=dict.fromkeys(WAVE, .088), avg=.091), 'status': dict(at=F['now'], ok=True, note='everything worked', models={})}); pg = B.open(p, 384, 760); every(B, C, 'normal numbers', SIZES)
    pg.set_viewport_size({'width': 384, 'height': 700}); pg.wait_for_timeout(150); B.do('tab:h'); r = pg.evaluate("()=>{const a=document.querySelector('.g tbody tr:last-child').getBoundingClientRect(),v=document.querySelector('.views').getBoundingClientRect();return[Math.round(a.bottom),Math.round(v.top)]}"); C.say(r[0] <= r[1] + 1, 'all 16 days in view on a 384 x 700 phone', r)
    pg.set_viewport_size({'width': 384, 'height': 760}); pg.wait_for_timeout(150); r = pg.evaluate("()=>{const a=document.querySelector('.g tbody tr:last-child').getBoundingClientRect(),v=document.querySelector('.views').getBoundingClientRect();return[Math.round(a.bottom),Math.round(v.top)]}"); C.say(r[0] <= r[1] + 1, 'and on 384 x 760', r); C(not B.err, 'page errors', B.err[:2]); B.b.close()
    # a cyclone: waves five times as high, long periods, 150 km/h wind
    sea = scaled({'_height': lambda x: x * 5, '_period': lambda x: x * 1.6}); air = scaled({'speed_10m': lambda x: x * 4.5, 'gusts_10m': lambda x: x * 4, 'pressure_msl': lambda x: x - 45, 'precipitation': lambda x: x * 50 + 30})
    B = Bench(); B.fault = {**dict.fromkeys(WAVE, sea), **dict.fromkeys(WIND, air)}; pg = B.open(p, 384, 760); C.say(B.stat().startswith('12 models') and 'left out' not in B.stat(), 'cyclone numbers are kept, not thrown away', max(float(c[0].split()[0]) for r in B.cells() for c in r if c[0] != '–')); every(B, C, 'cyclone numbers', SIZES[:9] + SIZES[-2:], ('sifah',)); B.b.close()
    axe = os.environ.get('AXE')
    for dark in (True, False):
        B = Bench(**{'originals': F['originals'], 'score': dict(days=90, models=dict.fromkeys(WAVE, .088), avg=.091)}); pg = B.open(p, 384, 760, dark=dark); small = []; faults = {}
        for s in (['tab:h'], ['view:rng'], ['view:one'], ['view:avg', 'tab:fish'], ['tab:h', 'day:2026-12-26'], ['view:one'], ['view:avg', 'full'], ['full', 'models'], ['help']):
            [B.do(x) for x in s]; pg.wait_for_timeout(40); small.append(pg.evaluate(TAP))
            if axe:
                pg.evaluate(pathlib.Path(axe).read_text()); r = pg.evaluate("()=>axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}).then(r=>r.violations.map(v=>[v.id,v.nodes.length,v.nodes[0].target.join(' '),(v.nodes[0].any[0]||{}).message||v.help]))")
                for x in r:
                    faults.setdefault(x[0], (s[-1], *x[1:]))
        C.say(min(small)[0] >= 24, f"smallest thing to tap ({'dark' if dark else 'light'})", min(small))
        if axe:
            C.say(not faults, f"axe-core, 9 screens ({'dark' if dark else 'light'})", faults or 'no faults')
        B.b.close()
    return C.end()


if __name__ == '__main__':
    with sync_playwright() as p:
        raise SystemExit(main(p))
