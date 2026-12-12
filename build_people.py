# -*- coding: utf-8 -*-
"""Curated portrait set for MMK personalia pages (Wikimedia Commons, free licences only)."""
import json, os, re, html
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'people_src')
OUT = os.path.join(HERE, 'people_assets')
MAP = os.path.join(HERE, 'people.json')

# personalia title -> Commons file name
PEOPLE = {
    'Базаров Тахир Юсупович': 'Тахир Юсупович Базаров.JPG',
    'Генисаретский Олег Игоревич': 'Genisaretsky01.jpg',
    'Громыко Юрий Вячеславович': 'Gromyko Yu V.JPG',
    'Раппапорт Александр Гербертович': 'Rappaport Alexander Gerbertovich 1.JPG',
    'Волков Андрей Евгеньевич': 'Andrey Yevgenyevich Volkov.jpg',
    'Пископпель Анатолий Альфредович': 'Портрет-3.jpg',
    'Рац Марк Владимирович': 'Марк Рац в 2019 году.jpg',
    'Реус Андрей Георгиевич': 'Andrey Reus (2008-08-12) 04.jpg',
    'Шайхутдинов Рифат Габдулхакович': 'Рифат Шайхутдинов.jpg',
    'Куликов Дмитрий Евгеньевич': 'Dmitry Kulikov.jpg',
}


def slug(name):
    table = {'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'e','ж':'zh','з':'z','и':'i','й':'y',
             'к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r','с':'s','т':'t','у':'u','ф':'f',
             'х':'kh','ц':'ts','ч':'ch','ш':'sh','щ':'shch','ъ':'','ы':'y','ь':'','э':'e','ю':'yu','я':'ya'}
    out = ''.join(table.get(c, c if c.isascii() and c.isalnum() else '-') for c in name.lower())
    return re.sub(r'-+', '-', out).strip('-')


def clean(v):
    v = re.sub(r'<[^>]+>', '', v or '')
    v = html.unescape(v)
    v = re.sub(r'\s+', ' ', v).strip()
    return v[:90]


TOP_FOCUS = {'Genisaretsky01.jpg': 0.0, 'Gromyko Yu V.JPG': 0.18, 'Марк Рац в 2019 году.jpg': 0.15}


def square(img, focus=0.22):
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = int((h - side) * focus)          # faces sit above centre
    return img.crop((left, top, left + side, top + side)).resize((480, 480), Image.Resampling.LANCZOS)


def main():
    info = json.load(open(os.path.join(HERE, 'people_sources.json'), encoding='utf-8'))
    os.makedirs(OUT, exist_ok=True)
    out = {}
    for title, fname in PEOPLE.items():
        src = os.path.join(SRC, fname.replace(' ', '_'))
        if not os.path.exists(src):
            print('missing file', fname); continue
        meta = info.get(fname)
        if not meta:
            print('no meta', fname); continue
        im = Image.open(src)
        if im.mode in ('RGBA', 'P', 'LA'):
            im = im.convert('RGB')
        dst_name = slug(title.split()[0]) + '-' + slug(title.split()[1])[:12] + '.jpg'
        square(im, TOP_FOCUS.get(fname, 0.22)).save(os.path.join(OUT, dst_name), 'JPEG', quality=88, optimize=True)
        out[title] = dict(img='/assets/people/' + dst_name,
                          credit=clean(meta.get('artist_clean') or '') or 'Wikimedia Commons',
                          license=clean(meta.get('lic')),
                          license_url=meta.get('licurl') or '',
                          page=meta.get('page') or '')
        print(title, '->', dst_name, meta.get('lic'))
    json.dump(out, open(MAP, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('total portraits:', len(out))


if __name__ == '__main__':
    main()
