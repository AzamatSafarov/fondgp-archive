# -*- coding: utf-8 -*-
"""Recover illustrations that fondgp.ru served but the repository did not save.

Pulls each missing image from the Wayback Machine and stores it under recovered_img/.
Progress is kept in recovered_images.json so the run can be resumed.
"""
import json, os, re, sys, time, hashlib
from urllib.parse import urlparse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'recovered_images.json')
OUT = os.path.join(HERE, 'recovered_img')
MISSING = r"C:\Users\akuta\.hermes\cache\scratch\missing_imgs.json"
UA = {'User-Agent': 'fondgp-archive-recovery/1.0 (preservation of fondgp.ru; contact: akutagavasora777@gmail.com)'}
STAMPS = ['2018id_', '2013id_', '2010id_', '2020id_', '2008id_']


def is_recoverable(url):
    host = urlparse(url).netloc
    return ('fondgp' in host or host == '') and 'mc.yandex' not in url


def fetch(url):
    for st in STAMPS:
        try:
            req = urllib.request.Request('https://web.archive.org/web/' + st + '/' + url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read()
                ctype = r.headers.get('Content-Type', '')
                if len(data) > 200 and ('image' in ctype or url.lower().endswith(('.gif', '.jpg', '.jpeg', '.png'))):
                    return data, ctype
        except Exception:
            continue
        time.sleep(0.3)
    return None, None


def main():
    missing = json.load(open(MISSING, encoding='utf-8'))
    todo = [u for u in missing if is_recoverable(u)]
    done = json.load(open(STATE, encoding='utf-8')) if os.path.exists(STATE) else {}
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    n = 0
    for url in todo:
        if url in done:
            continue
        if time.time() - t0 > 240:
            break
        data, ctype = fetch(url)
        if not data:
            done[url] = None
        else:
            ext = os.path.splitext(urlparse(url).path)[1].lower() or '.img'
            if ext not in ('.gif', '.jpg', '.jpeg', '.png'):
                ext = '.png' if 'png' in (ctype or '') else '.jpg'
            name = hashlib.md5(url.encode()).hexdigest()[:12] + ext
            open(os.path.join(OUT, name), 'wb').write(data)
            done[url] = dict(file=name, bytes=len(data))
        n += 1
        json.dump(done, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        time.sleep(0.2)
    ok = sum(1 for v in done.values() if v)
    print(f'attempted {n}; total {len(done)}/{len(todo)}; recovered {ok}')


if __name__ == '__main__':
    main()
