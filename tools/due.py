"""Is there anything to do this hour? Only Python itself is needed, so most starts cost a few seconds.
The folder also holds card.json, the last good report card, put there by card.py, and status.json, the last visit.
A scheduled start less than 45 minutes after the last visit is held back before any network request.
Usage: due.py FOLDER_WITH_WHAT_IS_ON_THE_SITE EVENT PUBLIC_ADDRESS_ON"""
import json, os, pathlib, sys, time, urllib.request

SEA = dict(ecmwf_wam='ecmwf_wam', ecmwf_wam025='ecmwf_wam025', ncep_gfswave016='ncep_gfswave016', ncep_gfswave025='ncep_gfswave025', gwam='dwd_gwam', meteofrance_wave='meteofrance_wave')
AIR = dict(ecmwf_ifs='ecmwf_ifs', gfs_global='ncep_gfs013', icon_global='dwd_icon_global_native', meteofrance_arpege_world='meteofrance_arpege_world025', ukmo_global_deterministic_10km='ukmo_global_deterministic_10km', gem_global='cmc_gem_gdps_15km')


def load(p):
    try:
        v = json.loads(pathlib.Path(p).read_text())
    except (OSError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def when(p, key):
    """Milliseconds from a JSON file; a missing, broken or non-numeric value counts as 0."""
    v = load(p).get(key)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def say(go, score):
    with open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a') as o:
        o.write(f"go={'yes' if go else 'no'}\nscore={'yes' if score else 'no'}\n")


def main(folder, event, on='yes'):
    if event == 'schedule' and on != 'yes':
        print('nothing to do until the public address is switched on'); return say(False, False)
    now, why = time.time() * 1000, []
    last = when(f'{folder}/status.json', 'at')
    if event == 'schedule' and now - 45 * 60_000 < last <= now:  # less than 45 minutes ago: held back, and nobody is asked
        print('nothing to do: the last visit was less than 45 minutes ago'); return say(False, False)
    have, card = load(f'{folder}/originals.json').get('models', {}), when(f'{folder}/card.json', 'made')
    if event != 'schedule':
        why.append(event)
    if now - last > 3 * 36e5:
        why.append('last visit more than 3 hours ago')
    for box, host in ((SEA, 'marine-api'), (AIR, 'api')):
        for m, f in box.items():
            try:
                with urllib.request.urlopen(f'https://{host}.open-meteo.com/data/{f}/static/meta.json', timeout=30) as r:
                    run = json.load(r)['last_run_initialisation_time'] * 1000
            except (OSError, ValueError, KeyError) as e:
                print('no answer about', m, e); continue
            if have.get(m, {}).get('run') != run:
                why.append(f'new run of {m}')
    score = now - card > 6.5 * 864e5
    print('go:' if why else 'nothing new', ', '.join(why), '| report card due' if score else '')
    say(why, score)


if __name__ == '__main__':
    main(*sys.argv[1:])
