# -*- coding: utf-8 -*-
"""Extract readable documents from the fondGP Wayback archive into corpus.json."""
import os, re, json, hashlib, html
from collections import defaultdict, Counter
from urllib.parse import urljoin
from bs4 import BeautifulSoup

SRC = r"C:\Users\akuta\fondgp-src"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus.json")

CATS = ['lib', 'mmk_personalia', 'chteniya', 'projects_seminar', 'biblio', 'books', 'news']

NAV_HEAD = re.compile(r'^(Архив|Библиограф|О Г\.П|История ММК|Персоналии|Ссылки|Карта|Новости|Объявления|Книжн|Корзин|Где купить|Журналы|Монографии|Публикации|Тексты|Тематическ|Съезды|Статьи на|Современная|Последние|Архив нового|Готовятся|Список изданных|Проблемные|E-Библиотека|Методологический форум)')

ALLOWED = {'p','h1','h2','h3','h4','h5','h6','ul','ol','li','b','i','em','strong','a','blockquote',
           'table','thead','tbody','tr','td','th','br','hr','sup','sub','center','img','div','span',
           'pre','code','big','small','u','strike','dl','dt','dd','nobr'}


def decode(raw):
    for enc in ('utf-8', 'cp1251'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode('cp1251', 'replace')


def page_meta(soup, fname):
    b = soup.find('base')
    base = (b.get('href') if b else '') or ''
    m = re.match(r'https?://[^/]+/(.*)', base)
    if m:
        path = m.group(1).strip('/')
        src_url = base.rstrip('/')
    else:
        path = re.sub(r'^\d{14}__www\.fondgp\.ru_', '', fname)[:-5].replace('_', '/')
        src_url = 'http://www.fondgp.ru/' + path
    ts = re.match(r'^(\d{14})', fname)
    wayback = f"https://web.archive.org/web/{ts.group(1)}/{src_url}" if ts else ''
    return path, src_url, wayback


def sanitize(story, base_url, path_to_slug, img_map):
    """Clean the story HTML: strip junk, absolutize links, map images, rewrite internal links."""
    # какие якоря реально используются в тексте — только их id сохраняем
    targets = {a.get('href')[1:] for a in story.find_all('a')
               if (a.get('href') or '').startswith('#') and len(a.get('href')) > 1}
    for bad in story.find_all(['script', 'style', 'iframe', 'noscript', 'form', 'input', 'button', 'object', 'embed']):
        bad.decompose()
    dropped_imgs = 0
    used_imgs = []
    for el in story.find_all(True):
        if el.name not in ALLOWED:
            el.unwrap()
            continue
        attrs = {}
        if el.name == 'a':
            href = (el.get('href') or '').strip()
            if href.startswith('mailto:') or href.startswith('#'):
                attrs['href'] = href
            elif href:
                absolute = urljoin(base_url, href)
                mm = re.match(r'https?://(?:www\.)?fondgp\.(?:ru|org)/(.*)', absolute)
                if mm:
                    tgt = mm.group(1).strip('/')
                    attrs['href'] = path_to_slug.get(tgt, absolute)
                    if attrs['href'].startswith('/'):
                        attrs['data-internal'] = '1'
                else:
                    attrs['href'] = absolute
                    attrs['rel'] = 'noopener noreferrer'
                    attrs['target'] = '_blank'
            else:
                attrs['href'] = '#'
        elif el.name == 'img':
            src = (el.get('src') or '').strip()
            local = img_map.get(re.sub(r'\s+', '', src))
            if not local:
                resolved = urljoin(base_url, src) if src else ''
                local = img_map.get(re.sub(r'\s+', '', resolved))
            if not local:
                dropped_imgs += 1
                el.decompose()
                continue
            attrs['src'] = local
            attrs['alt'] = el.get('alt') or ''
            used_imgs.append(local)
        else:
            if el.name == 'td' or el.name == 'th':
                for k in ('colspan', 'rowspan'):
                    if el.get(k):
                        attrs[k] = el.get(k)
        _id = (el.get('id') or '').strip()
        if _id and (_id in targets or _id.startswith('_Toc') or _id.startswith('_ftn')):
            attrs['id'] = _id
        _nm = (el.get('name') or '').strip()
        if el.name == 'a' and _nm and (_nm in targets or _nm.startswith('_Toc') or _nm.startswith('_ftn')):
            attrs['name'] = _nm
        el.attrs = attrs
    # drop empty paragraphs
    for p in story.find_all(['p', 'div', 'span']):
        if not p.get_text(strip=True) and not p.find('img'):
            p.decompose()
    return str(story), dropped_imgs, used_imgs


def detect_section(rec_cat, path):
    p = path
    if 'personalia' in p:
        return 'personalia'
    if p.startswith('gp/biblio') or p.startswith('old/gp/biblio'):
        return 'biblio'
    if p.startswith('books'):
        return 'books'
    if p.startswith('news'):
        return 'news'
    if p.startswith('projects/seminar') or p.startswith('lib/seminars'):
        return 'seminars'
    if p.startswith('lib/int'):
        return 'int'
    if p.startswith('lib/chteniya'):
        return 'chteniya'
    if p.startswith('lib/mmk') or p.startswith('old/mmk'):
        return 'mmk'
    if rec_cat == 'chteniya':
        return 'chteniya'
    return 'other'


def load_recovered():
    import json as _j
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, 'recovered_images.json')
    if not os.path.exists(path):
        return {}
    data = _j.load(open(path, encoding='utf-8'))
    return {u: os.path.join(here, 'recovered_img', v['file'])
            for u, v in data.items() if v}


def main():
    # ---------- image map ----------
    recovered = load_recovered()
    imgdir = os.path.join(SRC, 'images')
    img_files = {}
    for f in os.listdir(imgdir) if os.path.isdir(imgdir) else []:
        # 20071026004411__www.fondgp.ru_lib_int_5_fig12.gif -> lib_int_5_fig12.gif
        key = re.sub(r'^\d{14}__www\.fondgp\.ru_', '', f)
        img_files[key] = f

    def find_img(src):
        src = src.split('?')[0]
        s = re.sub(r'^https?://[^/]+/', '', src).strip('/')
        key = s.replace('/', '_')
        if key in img_files:
            return key
        # last resort: basename match if unique
        base = os.path.basename(s)
        cand = [k for k in img_files if k.endswith('_' + base)]
        if len(cand) == 1:
            return cand[0]
        return None

    raw = []
    for cat in CATS:
        d = os.path.join(SRC, cat)
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith('.html'):
                continue
            txt = decode(open(os.path.join(d, f), 'rb').read())
            soup = BeautifulSoup(txt, 'lxml')
            path, src_url, wayback = page_meta(soup, f)
            box = soup.find('div', class_='text')
            if not box:
                continue
            h1 = box.find('h1')
            title = h1.get_text(' ', strip=True) if h1 else ''
            a = box.find('div', class_='author')
            author = a.get_text(' ', strip=True) if a else ''
            story = box.find('div', class_='story')
            if not story:
                continue
            plain = re.sub(r'\s+', ' ', story.get_text('\n', strip=True)).strip()
            raw.append(dict(cat=cat, file=f, path=path, src_url=src_url, wayback=wayback,
                            title=re.sub(r'\s+', ' ', title).strip(), author=author,
                            chars=len(plain), plain=plain, story_html=str(story)))

    # ---------- dedupe ----------
    # 1. by exact text hash
    byhash = {}
    for r in raw:
        h = hashlib.md5(r['plain'].encode()).hexdigest()
        r['hash'] = h
        if h not in byhash or r['chars'] > byhash[h]['chars']:
            byhash[h] = r
    stage1 = list(byhash.values())

    # 2. by (section, normalized title): keep the fullest version, prefer non-`old/` path
    bytitle = {}
    for r in stage1:
        sec = detect_section(r['cat'], r['path'])
        r['section'] = sec
        key = (sec, re.sub(r'[^0-9a-zA-Zа-яёА-ЯЁ]+', ' ', r['title'].lower()).strip())
        if not key[1]:
            continue
        prev = bytitle.get(key)
        if prev is None:
            bytitle[key] = r
        else:
            best = max([prev, r], key=lambda x: (x['chars'], not x['path'].startswith('old/')))
            best.setdefault('dups', [])
            best['dups'] = sorted(set(best.get('dups', []) + [prev['path'], r['path']]))
            best['dup_urls'] = sorted(set(best.get('dup_urls', []) + [prev['wayback'], r['wayback']]))
            bytitle[key] = best
    stage2 = list(bytitle.values())

    # ---------- filter ----------
    MIN = dict(works=80, int=900, chteniya=90, mmk=700, personalia=200, news=40,
               seminars=120, books=25, biblio=40, other=80)
    kept, dropped = [], []
    for r in stage2:
        lim = MIN.get(r['section'], 800)
        if r['chars'] < lim:
            dropped.append(r)
            continue
        kept.append(r)

    # ---------- slugs ----------
    def translit(s):
        table = {'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'e','ж':'zh','з':'z','и':'i',
                 'й':'y','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r','с':'s','т':'t',
                 'у':'u','ф':'f','х':'kh','ц':'ts','ч':'ch','ш':'sh','щ':'shch','ъ':'','ы':'y',
                 'ь':'','э':'e','ю':'yu','я':'ya','«':'','»':'','—':'-','–':'-'}
        out = []
        for ch in s.lower():
            out.append(table.get(ch, ch if (ch.isalnum() and ch.isascii()) else '-'))
        return re.sub(r'-+', '-', ''.join(out)).strip('-')

    reg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'slug_registry.json')
    registry = json.load(open(reg_path, encoding='utf-8')) if os.path.exists(reg_path) else {}
    used = {}
    for r in kept:
        slug = registry.get(r['path'])
        if not slug or slug in used:
            base = translit(r['title'])[:55].strip('-') or 'doc'
            base = base.lower()
            slug = base
            if slug in used:
                slug = f"{base}-{r['hash'][:4]}"
            if slug in used:
                slug = f"{base}-{r['hash'][:8]}"
            registry[r['path']] = slug
        used[slug] = 1
        r['slug'] = slug
    json.dump(dict(sorted(registry.items())), open(reg_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)

    path_to_slug = {}
    for r in kept:
        path_to_slug[r['path']] = '/r/' + r['slug'] + '.html'

    # ---------- sanitize bodies ----------
    total_dropped_imgs = 0
    img_used = Counter()
    for r in kept:
        soup = BeautifulSoup(r['story_html'], 'lxml')
        body = soup.find('div', class_='story') or soup
        img_map = {}
        for im in body.find_all('img'):
            src = (im.get('src') or '').strip()
            absolute = urljoin(r['src_url'] + '/', src) if src else ''
            key = find_img(src) or find_img(absolute)
            if key:
                img_map[re.sub(r'\s+', '', src)] = '/assets/img/' + img_files[key]
                continue
            rec = (recovered.get(src) or recovered.get(absolute)
                   or recovered.get(absolute.replace('https://', 'http://')))
            if rec:
                img_map[re.sub(r'\s+', '', src)] = '/assets/img/' + os.path.basename(rec)
        clean, dropped_n, imgs = sanitize(body, r['src_url'] + '/', path_to_slug, img_map)
        r['html'] = clean
        r['imgs'] = imgs
        r['recovered'] = {k[13:]: v for k, v in img_map.items() if k.startswith('__recovered__')}
        r['dropped_imgs'] = dropped_n
        total_dropped_imgs += dropped_n
        for i in imgs:
            img_used[i] += 1
        del r['story_html']

    # ---------- markdown ----------
    def to_md(r):
        soup = BeautifulSoup(r['html'], 'lxml')
        lines = [f"# {r['title']}", ""]
        if r['author']:
            lines += [f"*{r['author']}*", ""]
        lines += [f"> Источник: {r['src_url']}",
                  f"> Wayback: {r['wayback']}",
                  f"> Архив Фонда Г.П. Щедровицкого (fondgp.ru), частичная реконструкция", ""]
        for el in soup.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'blockquote'], recursive=True):
            t = el.get_text(' ', strip=True)
            if not t:
                continue
            if el.name.startswith('h'):
                lines += ['#' * min(6, int(el.name[1]) + 1) + ' ' + t, '']
            elif el.name == 'li':
                lines.append('- ' + t)
            elif el.name == 'blockquote':
                lines += ['> ' + t, '']
            else:
                lines += [t, '']
        return '\n'.join(lines).strip() + '\n'

    manifest = []
    for r in kept:
        r['md'] = to_md(r)
        manifest.append({k: r.get(k) for k in
                         ('slug', 'section', 'title', 'author', 'chars', 'src_url', 'wayback',
                          'path', 'dropped_imgs', 'dup_urls')})
        manifest[-1]['imgs'] = r['imgs']

    json.dump(dict(docs=kept, dropped=[dict(title=d['title'], path=d['path'], chars=d['chars'],
                                            section=d['section']) for d in dropped]),
              open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)

    print('raw pages with body:', len(raw))
    print('after text dedupe:', len(stage1), ' after title dedupe:', len(stage2))
    print('kept:', len(kept), ' dropped:', len(dropped))
    print('by section:', Counter(r['section'] for r in kept))
    print('dropped imgs:', total_dropped_imgs, ' used imgs:', len(img_used), 'files', len(img_files))
    print('chars total:', sum(r['chars'] for r in kept))
    for s in sorted(set(r['section'] for r in kept)):
        rs = [r for r in kept if r['section'] == s]
        print(f"  {s}: {len(rs)}")


if __name__ == '__main__':
    main()
