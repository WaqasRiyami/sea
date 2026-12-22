"""After publishing: is the new version really on the public address, with its data?
Usage: after.py ADDRESS SITE_FOLDER"""
import json, pathlib, re, sys, time, urllib.request


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'Cache-Control': 'no-cache'}), timeout=30) as r:
        return r.read().decode()


def main(url, site):
    want = re.search(r'name="version" content="(\w+)"', (pathlib.Path(site) / 'index.html').read_text())[1]; seen = None
    for _ in range(20):
        try:
            seen = re.search(r'name="version" content="(\w+)"', get(url))[1]
            if seen == want:
                sizes = {n: len(json.dumps(json.loads(get(f'{url}data/{n}.json')))) for n in ('originals', 'backup', 'score', 'status')}
                print('live:', url, 'version', seen, sizes); return
        except Exception as e:
            seen = repr(e)[:120]
        time.sleep(15)
    raise SystemExit(f'the public address still shows {seen}, not {want}')


if __name__ == '__main__':
    main(*sys.argv[1:])
