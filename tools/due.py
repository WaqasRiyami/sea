"""Is there anything to do this hour? Only Python itself is needed, so most hours cost a few seconds.
Usage: due.py FOLDER_WITH_WHAT_IS_ON_THE_SITE EVENT"""
import json, os, pathlib, sys, time, urllib.request

SEA = dict(ecmwf_wam='ecmwf_wam', ecmwf_wam025='ecmwf_wam025', ncep_gfswave016='ncep_gfswave016', ncep_gfswave025='ncep_gfswave025', gwam='dwd_gwam', meteofrance_wave='meteofrance_wave')
AIR = dict(ecmwf_ifs='ecmwf_ifs', gfs_global='ncep_gfs013', icon_global='dwd_icon_global_native', meteofrance_arpege_world='meteofrance_arpege_world025', ukmo_global_deterministic_10km='ukmo_global_deterministic_10km', gem_global='cmc_gem_gdps_15km')


def load(p):
    try:
        return json.loads(pathlib.Path(p).read_text())
    except (OSError, ValueError):
        return {}


def main(folder, event):
    now, why = time.time() * 1000, []
    have, last, card = load(f'{folder}/originals.json').get('models', {}), load(f'{folder}/status.json').get('at', 0), load('data/score.json').get('made', 0)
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
            if have.get(m, {}).get('run') != run and m != 'meteofrance_arpege_world':  # ARPEGE has no open file to compare with
                why.append(f'new run of {m}')
    score = now - card > 6.5 * 864e5
    print('go:' if why else 'nothing new', ', '.join(why), '| report card due' if score else '')
    with open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a') as o:
        o.write(f"go={'yes' if why else 'no'}\nscore={'yes' if score else 'no'}\n")


if __name__ == '__main__':
    main(*sys.argv[1:])
