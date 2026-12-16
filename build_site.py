# -*- coding: utf-8 -*-
"""Build the static fondGP reading site from corpus.json."""
import os, re, json, shutil, html as H
from collections import defaultdict
from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, 'public')
SRC_IMG = r"C:\Users\akuta\fondgp-src\images"

SECTIONS = [
    dict(key='biblio', name='Публикации Г.П. Щедровицкого',
         note='Статьи и книги основателя Московского методологического кружка — полные тексты и библиография.',
         color='#8B6F47'),
    dict(key='int', name='Статьи на иностранных языках',
         note='Англоязычные работы Г.П. Щедровицкого, В.Я. Дубровского и А.А. Пископпеля.',
         color='#4DB6AC'),
    dict(key='chteniya', name='Чтения памяти Г.П. Щедровицкого',
         note='Доклады, тезисы и стенограммы ежегодных Чтений (1989–2015).',
         color='#E57373'),
    dict(key='mmk', name='Тексты участников ММК',
         note='Работы участников Кружка и материалы о его истории.',
         color='#9575CD'),
    dict(key='seminars', name='Семинары Фонда',
         note='Программы, доклады и протоколы методологических семинаров.',
         color='#D4A017'),
    dict(key='personalia', name='Персоналии ММК',
         note='Биографии участников Московского методологического кружка 1950–1990-х годов.',
         color='#81C784'),
    dict(key='books', name='Книги Фонда',
         note='Издания Фонда и Института развития им. Г.П. Щедровицкого.',
         color='#B8946A'),
    dict(key='news', name='Новости и объявления',
         note='Хроника жизни Фонда: анонсы, события, объявления.',
         color='#8FA3B8'),
]
SMAP = {s['key']: s for s in SECTIONS}

DROP_TITLES = {'ссылки', 'как купить', 'где купить', 'контакты', 'семинары фонда', 'персоналии', 'о чтениях памяти гп',
               'методологический форум', 'архив нового на сайте', 'обновления в разделе «семинары».'}

ROMAN = {'i': 1, 'v': 5, 'x': 10, 'l': 50, 'c': 100}


def roman_val(s):
    s = s.lower()
    if not s or any(ch not in ROMAN for ch in s):
        return None
    total = 0
    for i, ch in enumerate(s):
        v = ROMAN[ch]
        if i + 1 < len(s) and ROMAN[s[i + 1]] > v:
            total -= v
        else:
            total += v
    return total


def link_ratio(doc):
    s = BeautifulSoup(doc['html'], 'lxml')
    total = len(s.get_text(' ', strip=True))
    link = sum(len(a.get_text(' ', strip=True)) for a in s.find_all('a'))
    return link / max(total, 1)


def prep(doc):
    """Assign group, year, display title."""
    t = doc['title'].strip()
    doc['year'] = ''
    m = re.search(r'\b(19[5-9]\d|20[0-2]\d)\b', t)
    if m:
        doc['year'] = m.group(1)
    group = ''
    sec = doc['section']
    if sec == 'chteniya':
        parts = doc['path'].split('/')
        rv = None
        for p in parts[2:]:
            rv = roman_val(p)
            if rv:
                break
        if rv:
            group = f"{rv}"
    elif sec == 'personalia':
        m = re.search(r'/(19[5-9]0)(/|$)', doc['path'])
        if m:
            group = m.group(1)
    doc['group'] = group
    if doc['author']:
        doc['author'] = re.sub(r'\s+', ' ', doc['author']).strip()
    return doc


def sort_key(doc):
    sec = doc['section']
    if sec == 'chteniya':
        return (f"{int(doc['group']):03d}" if doc['group'] else '999', doc['title'].lower())
    if sec == 'personalia':
        return (doc['group'] or '9999', doc['title'].lower())
    return ('0', doc['title'].lower())


def img_dims(path):
    """Width/height for GIF/PNG/JPEG from header bytes (no PIL)."""
    try:
        b = open(path, 'rb').read(32)
    except OSError:
        return None
    if b[:6] in (b'GIF87a', b'GIF89a'):
        return int.from_bytes(b[6:8], 'little'), int.from_bytes(b[8:10], 'little')
    if b[:8] == b'\x89PNG\r\n\x1a\n':
        return int.from_bytes(b[16:20], 'big'), int.from_bytes(b[20:24], 'big')
    if b[:2] == b'\xff\xd8':
        return None
    return None


def strip_spacers(html):
    soup = BeautifulSoup(html, 'lxml')
    removed = 0
    for im in soup.find_all('img'):
        src = (im.get('src') or '').lstrip('/')
        d = img_dims(os.path.join(SRC_IMG, os.path.basename(src)))
        if d and (d[0] <= 2 or d[1] <= 2):
            im.decompose()
            removed += 1
    return str(soup), removed


FIG_ALT_BAD = re.compile(r'^(image\d+|img\d+|рис\.?\s*\d+|picture\d*|untitled.*)$', re.I)


def wrap_figures(html):
    """Wrap article images in <figure>, move meaningful alt text into a caption."""
    soup = BeautifulSoup(html, 'lxml')
    n = 0
    for im in soup.find_all('img'):
        alt = (im.get('alt') or '').strip()
        parent = im.parent
        if parent and parent.name == 'figure':
            continue
        fig = soup.new_tag('figure')
        fig['class'] = 'fig'
        im.replace_with(fig)
        fig.append(im)
        if alt and len(alt) > 3 and not FIG_ALT_BAD.match(alt):
            cap = soup.new_tag('figcaption')
            cap.string = alt
            fig.append(cap)
        n += 1
    return str(soup), n



def localize(page, base=''):
    """Turn root-absolute href/src into relative ones so the site works under a subpath (GitHub Pages)."""
    prefix = base or './'
    return re.sub(r'(href|src)="/(?!/)', lambda m: m.group(1) + '="' + prefix, page)


ESC = lambda s: H.escape(s, quote=True)


def fmt(n):
    return f"{n:,}".replace(',', ' ')


CSS = r"""
:root{--bg:#F9F8F6;--sidebar:#F0EDE9;--hover:#E8E4DF;--card:#FFFFFF;--text:#1A1A1A;--text2:#333;
--muted:#777;--faint:#AAA;--border:#E0DCD7;--borderL:#EDEAE5;--accent:#8B6F47;--accent2:#B8946A;
--radius:8px;--sb:340px;--serif:Georgia,"Times New Roman",serif;
--sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--mono:"SF Mono",Monaco,"Cascadia Code",monospace;}
*{margin:0;padding:0;box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{font-family:var(--sans);background:var(--bg);color:var(--text);line-height:1.62;font-size:16px}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.app{display:flex;min-height:100vh}
/* ---------- sidebar ---------- */
.sidebar{width:var(--sb);min-width:var(--sb);background:var(--sidebar);border-right:1px solid var(--border);
height:100vh;position:sticky;top:0;display:flex;flex-direction:column;flex-shrink:0}
.sb-head{padding:20px 18px 14px;border-bottom:1px solid var(--borderL)}
.brand{display:flex;align-items:baseline;gap:8px;text-decoration:none;color:var(--text)}
.brand .mark{font-family:var(--serif);font-size:22px;color:var(--accent);line-height:1}
.brand .bt{font-family:var(--serif);font-size:17px;font-weight:600;letter-spacing:.01em}
.brand:hover{text-decoration:none}
.sb-sub{font-size:11.5px;color:var(--muted);margin-top:5px;letter-spacing:.02em}
.sb-search{padding:12px 18px 10px}
.sb-search input{width:100%;padding:8px 11px;border:1px solid var(--border);border-radius:var(--radius);
background:var(--card);font-family:var(--sans);font-size:13px;color:var(--text)}
.sb-search input:focus{outline:none;border-color:var(--accent2);box-shadow:0 0 0 3px rgba(139,111,71,.09)}
.sb-nav{overflow-y:auto;flex:1;padding:6px 10px 24px}
.sb-nav::-webkit-scrollbar{width:6px}
.sb-nav::-webkit-scrollbar-thumb{background:var(--border);border-radius:3px}
.sec{margin-bottom:2px}
.sec>summary{display:flex;align-items:center;gap:7px;cursor:pointer;padding:7px 8px;border-radius:6px;
font-size:12.5px;font-weight:600;letter-spacing:.02em;list-style:none;color:var(--text)}
.sec>summary::-webkit-details-marker{display:none}
.sec>summary:hover{background:var(--hover)}
.sec>summary .dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}
.sec>summary .cnt{margin-left:auto;font-weight:400;font-size:11px;color:var(--faint);font-variant-numeric:tabular-nums}
.sec>summary .arw{font-size:9px;color:var(--accent2);transition:transform .18s;width:9px}
.sec[open]>summary .arw{transform:rotate(90deg)}
.sec.active>summary{color:var(--accent)}
.sec.active>summary .cnt{color:var(--accent2)}
.sec-body{padding:2px 0 6px}
.grp{font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--faint);
padding:8px 8px 3px 22px}
.doc{display:block;padding:4px 8px 4px 24px;font-size:12px;color:var(--text2);border-radius:4px;
line-height:1.4;text-decoration:none;overflow-wrap:anywhere}
.doc:hover{background:var(--hover);text-decoration:none}
.doc.on{background:var(--hover);box-shadow:inset 2px 0 0 var(--accent);color:var(--text)}
.doc .yr{color:var(--accent2);font-size:10.5px;margin-right:5px;font-variant-numeric:tabular-nums}
.doc .lg{color:var(--faint);font-size:10px;margin-left:4px}
/* ---------- main ---------- */
.main{flex:1;min-width:0;display:flex;flex-direction:column}
.topbar{display:flex;align-items:center;gap:12px;padding:12px 32px;border-bottom:1px solid var(--borderL);
background:var(--bg);position:sticky;top:0;z-index:5}
.crumb{font-size:12px;color:var(--muted);flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.crumb a{color:var(--muted)}
.crumb span{color:var(--text2)}
.tools{display:flex;gap:6px;align-items:center}
.tool{border:1px solid var(--border);background:var(--card);color:var(--text2);border-radius:6px;
font-size:11px;padding:4px 8px;cursor:pointer;font-family:var(--sans);line-height:1.2}
.tool:hover{border-color:var(--accent2);color:var(--accent)}
.wrap{max-width:820px;width:100%;margin:0 auto;padding:44px 32px 96px}
.wrap.read{max-width:880px}
.paper{background:var(--card);border:1px solid var(--border);border-radius:14px;
padding:40px 46px 46px;box-shadow:0 3px 16px rgba(0,0,0,.04)}
@media (max-width:1100px){.wrap.read{padding-left:24px;padding-right:24px}}
@media (max-width:900px){.paper{padding:22px 18px 28px;border-radius:10px}}
/* landing */
.hero h1{font-family:var(--serif);font-size:33px;line-height:1.15;font-weight:600;letter-spacing:-.01em}
.hero .lede{font-size:17px;color:var(--text2);margin-top:14px;max-width:660px}
.hero .lede em{color:var(--accent);font-style:normal}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:30px 0 8px}
.stat{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:14px 16px}
.stat b{display:block;font-family:var(--serif);font-size:26px;font-weight:600;letter-spacing:-.02em}
.stat span{display:block;font-size:10.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);margin-top:3px}
.note{background:#F4F1EC;border:1px solid var(--border);border-left:3px solid var(--accent2);
border-radius:6px;padding:14px 18px;font-size:13.5px;color:var(--text2);margin:26px 0}
.note b{color:var(--text)}
.note a{text-decoration:underline}
.cards{margin-top:34px;display:grid;grid-template-columns:1fr 1fr;gap:12px}
.card{display:block;background:var(--card);border:1px solid var(--border);border-radius:var(--radius);
padding:16px 18px;text-decoration:none;color:var(--text);transition:border-color .15s,transform .15s}
.card:hover{border-color:var(--accent2);text-decoration:none;transform:translateY(-1px)}
.card h3{font-family:var(--serif);font-size:16px;font-weight:600;display:flex;align-items:center;gap:7px}
.card h3 .dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}
.card p{font-size:12.5px;color:var(--muted);margin-top:6px;line-height:1.5}
.card .n{font-size:11px;color:var(--accent2);margin-top:8px;font-variant-numeric:tabular-nums}
/* list page */
.page-head h1{font-family:var(--serif);font-size:30px;font-weight:600;line-height:1.2}
.page-head p{color:var(--muted);font-size:14px;margin-top:8px;max-width:640px}
.index{margin-top:30px}
.index .grp-h{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);
margin:26px 0 8px;padding-bottom:6px;border-bottom:1px solid var(--borderL)}
.item{padding:11px 0;border-bottom:1px solid var(--borderL)}
.item.with-av{display:flex;gap:12px;align-items:center}
.mini{width:34px;height:34px;flex:0 0 34px;border-radius:50%;overflow:hidden;background:#EFEAE2;
display:flex;align-items:center;justify-content:center;font-family:var(--serif);font-size:13px;color:#8B6F47}
.mini img{width:100%;height:100%;object-fit:cover;object-position:50% 20%;display:block;
filter:grayscale(1) contrast(1.05);opacity:.92}
.item.with-av .it-body{min-width:0}
.item a{font-family:var(--serif);font-size:16.5px;color:var(--text);line-height:1.35}
.item a:hover{color:var(--accent)}
.item .meta{font-size:12px;color:var(--muted);margin-top:3px}
.item .meta .yr{color:var(--accent2)}
/* doc */
.doc-head h1{font-family:var(--serif);font-size:32px;line-height:1.22;font-weight:600;letter-spacing:-.01em}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:16px}
.chip{font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);
border:1px solid var(--border);background:var(--card);border-radius:100px;padding:3px 9px}
.chip.k{color:var(--accent);border-color:rgba(139,111,71,.35)}
.doc-title-row{display:flex;gap:22px;align-items:flex-start}
.avatar{width:104px;height:104px;flex:0 0 104px;border-radius:50%;overflow:hidden;background:#EFEAE2;
display:flex;align-items:center;justify-content:center;box-shadow:0 1px 3px rgba(0,0,0,.10),0 6px 16px rgba(0,0,0,.05)}
.avatar img{width:100%;height:100%;object-fit:cover;object-position:50% 20%;display:block;border-radius:0;margin:0}
.avatar span{font-family:var(--serif);font-size:34px;line-height:1;color:#8B6F47;letter-spacing:.02em}
.doc-title-row h1{margin:0}
.doc-head .auth{font-size:15px;color:var(--accent);margin-top:10px;font-style:italic}
.doc-meta{margin:20px 0 28px;padding:12px 16px;background:#F4F1EC;border:1px solid var(--border);
border-radius:6px;font-size:12px;color:var(--muted);line-height:1.7;overflow-wrap:anywhere}
.doc-meta b{color:var(--text2);font-weight:600}
.doc-meta .src{font-family:var(--mono);font-size:11px}
.doc-meta a{text-decoration:underline}
.article{font-family:var(--serif);font-size:var(--read,17px);line-height:1.78;color:#1c1a18;overflow-wrap:break-word}
.article p{margin:0 0 1.05em}
.article h1,.article h2,.article h3,.article h4,.article h5,.article h6{
font-family:var(--serif);line-height:1.3;margin:1.7em 0 .6em;font-weight:600}
.article h1{font-size:1.4em}.article h2{font-size:1.28em}.article h3{font-size:1.14em}
.article h4,.article h5,.article h6{font-size:1.02em;font-style:italic;font-weight:600}
.article ul,.article ol{margin:0 0 1.05em 1.4em}
.article li{margin:.25em 0}
.article blockquote{margin:1.2em 0;padding:2px 0 2px 18px;border-left:2px solid var(--border);color:#444}
.article img{max-width:100%;height:auto;display:block;margin:0 auto;border-radius:6px;cursor:zoom-in}
.article figure.fig{margin:1.7em 0;text-align:center}
.article figure.fig img{max-height:70vh;width:auto;object-fit:contain;background:#fff;
box-shadow:0 1px 2px rgba(0,0,0,.06),0 6px 18px rgba(0,0,0,.05)}
.article figure.fig figcaption{font-family:var(--sans);font-size:12px;color:var(--muted);
margin-top:8px;line-height:1.5;max-width:70ch;margin-left:auto;margin-right:auto}
.article figure.fig:hover img{box-shadow:0 2px 4px rgba(0,0,0,.08),0 10px 26px rgba(0,0,0,.09)}
/* lightbox */
.lb{position:fixed;inset:0;z-index:120;background:rgba(22,20,18,.92);display:flex;
flex-direction:column;align-items:center;justify-content:center;padding:28px;opacity:0;
pointer-events:none;transition:opacity .18s ease}
.lb.on{opacity:1;pointer-events:auto}
.lb img{max-width:94vw;max-height:84vh;width:auto;height:auto;background:#fff;border-radius:4px;
box-shadow:0 18px 60px rgba(0,0,0,.45)}
.lb-bar{display:flex;gap:14px;align-items:center;margin-top:16px;font-family:var(--sans);font-size:12px}
.lb-bar a,.lb-bar span{color:#E8E2D8;text-decoration:none;border-bottom:1px solid rgba(232,226,216,.35)}
.lb-bar a:hover{color:#fff}
.lb-x{position:absolute;top:18px;right:22px;width:38px;height:38px;border:1px solid rgba(255,255,255,.28);
background:transparent;color:#fff;border-radius:50%;font-size:16px;cursor:pointer;line-height:1}
.lb-x:hover{background:rgba(255,255,255,.12)}
/* focus + motion polish */
a:focus-visible,button:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}
.card,.item a,.doc,.btn,.tool{transition:background-color .15s ease,border-color .15s ease,color .15s ease,box-shadow .15s ease}
.article a{transition:color .12s ease}
.copied{color:var(--accent)!important;border-color:rgba(139,111,71,.45)!important}
.article table{border-collapse:collapse;margin:1.4em 0;font-size:.93em;display:block;overflow-x:auto;max-width:100%}
.article td,.article th{border:1px solid var(--border);padding:6px 9px;vertical-align:top}
.article a{text-decoration:underline;text-decoration-color:rgba(139,111,71,.4)}
.article a[data-wb]::after{content:"↗";font-size:.62em;vertical-align:super;color:var(--accent2);margin-left:1px}
.article sup{font-size:.72em}
.article center{display:block;text-align:center}
.bib{list-style:none;margin:8px 0 0;padding:0}
.bib li{display:grid;grid-template-columns:46px 1fr auto;gap:12px;align-items:baseline;
padding:11px 0;border-bottom:1px solid var(--borderL)}
.bib-num{font-family:var(--mono);font-size:11px;color:var(--faint);text-align:right}
.bib-txt{font-size:14.5px;line-height:1.5;color:var(--text2)}
.bib-link{font-size:12px;white-space:nowrap;text-decoration:underline;color:var(--accent)}
.bib-link.muted{color:var(--muted);text-decoration:underline;text-decoration-style:dotted}
@media (max-width:700px){.bib li{grid-template-columns:30px 1fr}.bib-link{grid-column:2}}
.docnav{display:flex;gap:12px;align-items:center;margin-top:22px;padding-top:16px;border-top:1px solid var(--borderL)}
.doc-foot{margin-top:56px;padding-top:18px;border-top:1px solid var(--border);display:flex;
flex-wrap:wrap;gap:14px;font-size:12px;color:var(--muted);align-items:center}
.btn{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--border);background:var(--card);
border-radius:6px;padding:6px 11px;font-size:12px;color:var(--text2);text-decoration:none}
.btn:hover{border-color:var(--accent2);color:var(--accent);text-decoration:none}
.foot{margin-top:44px;font-size:11.5px;color:var(--faint);line-height:1.7}
.foot a{color:var(--muted);text-decoration:underline}
/* search results */
#results{margin-top:26px}
#results .item a{font-size:16px}
#results .empty{color:var(--muted);font-size:14px;margin-top:20px}
.hl{background:rgba(212,160,23,.22);padding:0 1px;border-radius:2px}
/* mobile */
.burger{display:none}
@media (max-width:900px){
  .sidebar{position:fixed;left:0;top:0;bottom:0;z-index:40;transform:translateX(-100%);
  transition:transform .22s ease;height:100vh;width:min(86vw,360px);min-width:0;box-shadow:0 0 40px rgba(0,0,0,.16)}
  body.nav-open .sidebar{transform:none}
  body.nav-open .scrim{opacity:1;pointer-events:auto}
  .scrim{position:fixed;inset:0;background:rgba(26,26,26,.28);opacity:0;pointer-events:none;
  transition:opacity .2s;z-index:35}
  .burger{display:inline-flex}
  .wrap{padding:26px 18px 80px}
  .wrap.read{max-width:100%}
  .topbar{padding:10px 16px}
  .hero h1{font-size:28px}
  .hero .lede{font-size:15.5px}
  .stats{grid-template-columns:repeat(2,1fr)}
  .cards{grid-template-columns:1fr}
  .doc-head h1{font-size:24px}
  .doc-title-row{gap:14px}
  .avatar{width:72px;height:72px;flex-basis:72px}
  .avatar span{font-size:24px}
  .article{font-size:16.8px}
  .doc{padding:9px 8px 9px 20px;min-height:40px;display:flex;align-items:center;font-size:12.5px}
  .tool{padding:8px 10px;font-size:12px}
  .article figure.fig img{max-height:62vh}
  .lb{padding:12px}
  .lb img{max-width:96vw;max-height:78vh}
  .lb-x{top:10px;right:12px}
  .article table{font-size:.86em}
  .sb-search{padding:10px 14px}
}
@media (max-width:420px){
  .hero h1{font-size:24px}
  .stats{gap:8px}
  .stat b{font-size:21px}
}
"""

JS = r"""
(function(){
  var D = window.FONDDATA || {sections:[],docs:[]};
  var B = document.body.dataset.base || '';   // '', '..' — works on Vercel root and GitHub Pages subpath
  var sb = document.getElementById('sbNav');
  var here = document.body.dataset.doc || '';
  var openKey = 'fondgp-open';
  var open = {};
  try { open = JSON.parse(localStorage.getItem(openKey) || '{}'); } catch(e) { open = {}; }

  function esc(s){ return (s||'').replace(/[&<>"]/g, function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];}); }

  var curSec = '';
  (function(){
    var path = location.pathname;
    if (path.indexOf('/s/') >= 0 || path.indexOf('s/') === 0) curSec = path.split('/s/').pop().replace(/\.html$/, '');
    else if (here) {
      var me = D.docs.filter(function(d){ return d.slug === here; })[0];
      if (me) curSec = me.section;
    }
  })();

  function render(){
    var out = '';
    D.sections.forEach(function(sec){
      var docs = D.docs.filter(function(d){ return d.section === sec.key; });
      if (!docs.length) return;
      var isOpen = open[sec.key] !== undefined ? open[sec.key] : (sec.key === curSec);
      out += '<details class="sec'+(sec.key===curSec?' active':'')+'" data-sec="'+sec.key+'"'+(isOpen?' open':'')+'>' +
        '<summary><span class="dot" style="background:'+sec.color+'"></span>'+esc(sec.name)+
        '<span class="cnt">'+docs.length+'</span><span class="arw">▶</span></summary><div class="sec-body">';
      var g = null;
      docs.forEach(function(d){
        if (d.group && d.group !== g) {
          g = d.group;
          out += '<div class="grp">'+esc(groupLabel(sec.key, g))+'</div>';
        }
        out += '<a class="doc'+(d.slug===here?' on':'')+'" href="'+B+'r/'+d.slug+'.html" data-s="'+
          esc((d.title+' '+(d.author||'')).toLowerCase())+'">'+
          (d.year?'<span class="yr">'+d.year+'</span>':'')+esc(d.title)+'</a>';
      });
      out += '</div></details>';
    });
    sb.innerHTML = out;
    Array.prototype.forEach.call(sb.querySelectorAll('details'), function(el){
      el.addEventListener('toggle', function(){
        open[el.dataset.sec] = el.open;
        try { localStorage.setItem(openKey, JSON.stringify(open)); } catch(e){}
      });
    });
  }
  function groupLabel(sec, g){
    if (sec === 'chteniya') return g + ' Чтения';
    if (sec === 'personalia') return g + '-е годы';
    return g;
  }

  // mobile drawer
  var burger = document.getElementById('burger');
  var scrim = document.getElementById('scrim');
  if (burger) burger.addEventListener('click', function(){ document.body.classList.toggle('nav-open'); });
  if (scrim) scrim.addEventListener('click', function(){ document.body.classList.remove('nav-open'); });
  document.addEventListener('keydown', function(e){ if (e.key === 'Escape') document.body.classList.remove('nav-open'); });

  // reader font size
  var size = parseInt(localStorage.getItem('fondgp-size') || '0', 10);
  function applySize(){ document.documentElement.style.setProperty('--read', (17 + size) + 'px'); }
  applySize();
  var plus = document.getElementById('fzPlus'), minus = document.getElementById('fzMinus');
  if (plus) plus.addEventListener('click', function(){
    size = Math.min(6, size + 1); localStorage.setItem('fondgp-size', size); applySize(); });
  if (minus) minus.addEventListener('click', function(){
    size = Math.max(-3, size - 1); localStorage.setItem('fondgp-size', size); applySize(); });

  // search
  var q = document.getElementById('q');
  var form = document.getElementById('sbSearch');
  if (q) {
    q.value = new URLSearchParams(location.search).get('q') || '';
    var idx = null, loading = false;
    function loadIndex(cb){
      if (idx) return cb();
      if (loading) return;
      loading = true;
      var s = document.createElement('script');
      s.src = B + 'assets/search.js?v=' + (document.body.dataset.build || '');
      s.onload = function(){ idx = window.FONDSEARCH || []; cb(); };
      s.onerror = function(){ idx = []; cb(); };
      document.head.appendChild(s);
    }
    function snippet(text, qq){
      var i = text.toLowerCase().indexOf(qq);
      if (i < 0) return esc(text.slice(0, 180));
      var a = Math.max(0, i - 80), b = Math.min(text.length, i + 140);
      var pre = (a > 0 ? '…' : '') + esc(text.slice(a, i));
      var mid = '<span class="hl">' + esc(text.slice(i, i + qq.length)) + '</span>';
      var post = esc(text.slice(i + qq.length, b)) + (b < text.length ? '…' : '');
      return pre + mid + post;
    }
    function run(){
      var term = q.value.trim().toLowerCase();
      var box = document.getElementById('results');
      if (!box) { if (term) location.href = B + 'search.html?q=' + encodeURIComponent(q.value); return; }
      if (!term) { box.innerHTML = ''; return; }
      loadIndex(function(){
        var hits = [];
        for (var i = 0; i < idx.length && hits.length < 300; i++) {
          var d = idx[i];
          var tl = d.t.toLowerCase(), al = (d.a || '').toLowerCase();
          var pos = -1, score = 0;
          if (tl.indexOf(term) === 0) score = 100;
          else if (tl.indexOf(term) > 0) score = 60;
          else if (al.indexOf(term) >= 0) score = 40;
          else { pos = (d.x || '').toLowerCase().indexOf(term); if (pos >= 0) score = 20; }
          if (score) hits.push({d:d, s:score});
        }
        hits.sort(function(a,b){ return b.s - a.s; });
        if (!hits.length) { box.innerHTML = '<div class="empty">Ничего не найдено по запросу «'+esc(q.value)+'».</div>'; return; }
        var out = '<div class="page-head"><h1>Поиск</h1><p>'+hits.length+
          (hits.length>=300?'+':'')+' результатов по запросу «'+esc(q.value)+'»</p></div><div class="index">';
        hits.forEach(function(h){
          var d = h.d;
          var secName = (D.sections.filter(function(s){return s.key===d.s;})[0]||{}).name || '';
          out += '<div class="item"><a href="'+B+'r/'+d.slug+'.html">'+esc(d.t)+'</a>'+
            '<div class="meta">'+(d.a?esc(d.a)+' · ':'')+esc(secName)+(d.y?' · '+d.y:'')+'</div>'+
            (d.x && h.s<=20 ? '<div class="meta">'+snippet(d.x, term)+'</div>' : '')+'</div>';
        });
        box.innerHTML = out + '</div>';
      });
    }
    var t = null;
    q.addEventListener('input', function(){ clearTimeout(t); t = setTimeout(run, 180); });
    if (form) form.addEventListener('submit', function(e){ e.preventDefault(); run(); });
    if (q.value) run();
  }

  // live filter of the sidebar list (keeps Enter = full-text search page)
  var qi = document.getElementById('q');
  if (qi) {
    var sections = [].slice.call(sb.querySelectorAll('details'));
    qi.addEventListener('input', function(){
      var term = qi.value.trim().toLowerCase();
      var docs = [].slice.call(sb.querySelectorAll('.doc'));
      var grps = [].slice.call(sb.querySelectorAll('.grp'));
      if (!term) {
        docs.forEach(function(d){ d.style.display = ''; });
        grps.forEach(function(g){ g.style.display = ''; });
        return;
      }
      sections.forEach(function(s){ s.open = true; });
      grps.forEach(function(g){ g.style.display = 'none'; });
      docs.forEach(function(d){
        var hit = (d.dataset.s || d.textContent.toLowerCase()).indexOf(term) >= 0;
        d.style.display = hit ? '' : 'none';
      });
    });
  }

  // lightbox for article images
  var lb = document.getElementById('lb'), lbImg = document.getElementById('lbImg'),
      lbOpen = document.getElementById('lbOpen'), lbCap = document.getElementById('lbCap');
  if (lb && lbImg) {
    var lastFocus = null;
    function openLb(src, alt, caption){
      lastFocus = document.activeElement;
      lbImg.style.width = '';
      lbImg.onload = function(){
        var maxW = window.innerWidth * 0.92, maxH = window.innerHeight * 0.84;
        var w = lbImg.naturalWidth || 1, h = lbImg.naturalHeight || 1;
        var sc = Math.min(maxW / w, maxH / h);
        if (sc > 1) sc = Math.min(sc, w < 500 ? 2.6 : 1.35);
        lbImg.style.width = Math.round(w * sc) + 'px';
      };
      lbImg.src = src; lbImg.alt = alt || '';
      lbOpen.href = src;
      lbCap.textContent = caption || '';
      lb.classList.add('on'); lb.setAttribute('aria-hidden','false');
      document.body.style.overflow = 'hidden';
    }
    function closeLb(){
      lb.classList.remove('on'); lb.setAttribute('aria-hidden','true');
      document.body.style.overflow = '';
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    }
    [].slice.call(document.querySelectorAll('.article img')).forEach(function(im){
      function mark(){ if (im.naturalWidth && im.naturalWidth < 80) { im.style.cursor = 'default'; im.dataset.nolb = '1'; } }
      if (im.complete) mark(); else im.addEventListener('load', mark);
    });
    document.addEventListener('click', function(e){
      var im = (e.target.closest ? e.target.closest('.article img') : null);
      if (im && im.dataset.nolb) return;
      if (im) { e.preventDefault();
        var fig = im.closest('figure');
        var cap = fig && fig.querySelector('figcaption');
        openLb(im.currentSrc || im.src, im.alt, cap ? cap.textContent : '');
        return; }
      if (e.target === lb || e.target.id === 'lbClose') closeLb();
    });
    document.addEventListener('keydown', function(e){
      if (e.key === 'Escape' && lb.classList.contains('on')) closeLb(); });
  }

  // copy page link
  var cp = document.getElementById('copyLink');
  if (cp) cp.addEventListener('click', function(){
    var url = location.origin + location.pathname;
    function done(){ cp.textContent = 'Ссылка скопирована'; cp.classList.add('copied');
      setTimeout(function(){ cp.textContent = 'Скопировать ссылку'; cp.classList.remove('copied'); }, 1800); }
    function fallback(){
      var t = document.createElement('textarea'); t.value = url;
      t.style.position = 'fixed'; t.style.opacity = '0';
      document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); done(); } catch(err) { cp.textContent = url; }
      document.body.removeChild(t);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, fallback);
    else fallback();
  });

  render();
})();
"""


NOSCRIPT = ''.join(f'<a class="doc" href="/s/{s["key"]}.html">{s["name"]}</a>' for s in SECTIONS)


SITE = 'https://azamatsafarov.github.io/fondgp-archive'
# Коды подтверждения владения для поисковых консолей (вставляются в <head> каждой страницы)
VERIFY_TAGS = [
    '<meta name="google-site-verification" content="FP458uV-foEaA6diwWaH0WV5c_RrpsQ8xfiNvcbLp6I" />',
]
BUILD_ID = str(int(__import__('time').time()))[-6:]
SITE_NAME = 'Фонд Г.П. Щедровицкого — архив fondgp.ru'


def clean_desc(text, limit=160):
    t = re.sub(r'\s+', ' ', text or '').strip()
    t = re.sub(r'^[«"”\'\-–—\s]+', '', t)
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(' ', 1)[0].rstrip(' ,.;:—-')
    return cut + '…'


VERIFY_HTML = ''.join(t + '\n' for t in VERIFY_TAGS)


def head(title, crumb_html, extra='', doc_slug='', orig_url='', base='',
         desc='', path='/', page_type='website', jsonld=None, noindex=False, image=None, lang='ru'):
    desc = clean_desc(desc) or 'Архив сайта Фонда Г.П. Щедровицкого (fondgp.ru): тексты, персоналии ММК, Чтения, семинары.'
    if len(desc) < 60:
        desc = (desc.rstrip(' .') + '. Архив Фонда Г.П. Щедровицкого, fondgp.ru.')
    canonical = SITE + path
    img = SITE + (image or '/assets/social-card.png')
    ld = ''
    if jsonld:
        for obj in jsonld:
            ld += '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False) + '</script>\n'
    robots = 'noindex,follow' if noindex else 'index,follow,max-image-preview:large,max-snippet:-1'
    # длинные заголовки обрезаем только в <title>/og:title — H1 на странице остаётся полным
    seo_title = title
    if len(seo_title) > 70:
        seo_title = seo_title[:66].rsplit(' ', 1)[0].rstrip(' ,.;:—-') + '…'
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
{VERIFY_HTML}<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ESC(seo_title)}</title>
<meta name="description" content="{ESC(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{ESC(canonical)}">
<meta property="og:site_name" content="{ESC(SITE_NAME)}">
<meta property="og:type" content="{page_type}">
<meta property="og:locale" content="{'ru_RU' if lang == 'ru' else 'en_US'}">
<meta property="og:title" content="{ESC(seo_title)}">
<meta property="og:description" content="{ESC(desc)}">
<meta property="og:url" content="{ESC(canonical)}">
<meta property="og:image" content="{ESC(img)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{ESC(seo_title)}">
<meta name="twitter:description" content="{ESC(desc)}">
<meta name="twitter:image" content="{ESC(img)}">
{ld}<link rel="stylesheet" href="/assets/style.css?v={BUILD_ID}">
{extra}
</head>
<body data-doc="{doc_slug}" data-base="{base}" data-build="{BUILD_ID}">
<div class="app">
<aside class="sidebar" id="sidebar">
  <div class="sb-head">
    <a class="brand" href="/"><span class="mark">Φ</span><div class="bt">Фонд Г.П. Щедровицкого</div></a>
    <div class="sb-sub">Архив сайта fondgp.ru · 1999–2019</div>
  </div>
  <form class="sb-search" id="sbSearch" action="/search.html" method="get">
    <input id="q" name="q" type="search" placeholder="Поиск по текстам…" autocomplete="off" aria-label="Поиск по текстам">
  </form>
  <nav class="sb-nav" id="sbNav"><noscript><div class="sec-body">{NOSCRIPT}<a class="doc" href="/about.html">Об архиве</a></div></noscript></nav>
</aside>
<div class="scrim" id="scrim"></div>
<div class="main">
  <div class="topbar">
    <button class="tool burger" id="burger" aria-label="Разделы">☰</button>
    <div class="crumb">{crumb_html}</div>
    <div class="tools">
      {f'<a class="tool" href="{ESC(orig_url)}" target="_blank" rel="noopener">Оригинал ↗</a>' if orig_url else ''}
      <button class="tool" id="fzMinus" title="Меньше шрифт">A−</button>
      <button class="tool" id="fzPlus" title="Больше шрифт">A+</button>
    </div>
  </div>
"""


def tail(foot=''):
    return f"""  {foot}
</div>
</div>
<div class="lb" id="lb" aria-hidden="true">
  <button class="lb-x" id="lbClose" aria-label="Закрыть">✕</button>
  <img id="lbImg" alt="">
  <div class="lb-bar"><a id="lbOpen" href="#" target="_blank" rel="noopener">Открыть оригинал ↗</a>
  <span id="lbCap"></span></div>
</div>
<script src="/assets/data.js?v={BUILD_ID}"></script>
<script src="/assets/app.js?v={BUILD_ID}"></script>
</body>
</html>
"""


FOOT = """<div class="foot">
Частичный архив сайта <b>fondgp.ru</b> (Фонд развития методологических исследований, 1999–2019),
восстановленный по снимкам Internet Archive. Тексты приведены в том виде, в каком они сохранились
в архиве; часть страниц, иллюстраций и приложений утрачена. Права на тексты принадлежат
Фонду «Институт развития им. Г.П. Щедровицкого» и авторам.
Источник реконструкции: <a href="https://github.com/soviet-methodology/fondGP" target="_blank" rel="noopener">soviet-methodology/fondGP</a>
(CC BY-SA 4.0). Сайт-читалка: <a href="https://github.com/AzamatSafarov/fondgp-archive" target="_blank" rel="noopener">Azamat Safarov</a>.
</div>"""


def build():
    corpus = json.load(open(os.path.join(HERE, 'corpus.json'), encoding='utf-8'))
    ppl_path = os.path.join(HERE, 'people.json')
    PEOPLE = json.load(open(ppl_path, encoding='utf-8')) if os.path.exists(ppl_path) else {}
    docs = []
    skipped = []
    for d in corpus['docs']:
        r = link_ratio(d)
        if r > 0.5 or d['title'].strip().lower() in DROP_TITLES:
            skipped.append(d)
            continue
        d['_lr'] = r
        docs.append(prep(d))
    # links to pages that were dropped as catalogue/index pages go back to the original site
    kept_slugs = {d['slug'] for d in docs}
    src_by_slug = {d['slug']: d['src_url'] for d in corpus['docs']}
    def fix_links(m):
        slug = m.group(1)
        if slug in kept_slugs:
            return m.group(0)
        return src_by_slug.get(slug, m.group(0))
    spacers = 0
    figures = 0
    for d in docs:
        d['html'] = re.sub(r'/r/([a-z0-9\-]+)\.html', fix_links, d['html'])
        # мусорные ссылки на локальные файлы автора документа
        d['html'] = re.sub(r'<a\b[^>]*href="file:[^"]*"[^>]*>(.*?)</a>', r'\1', d['html'], flags=re.S | re.I)
        d['html'] = re.sub(
            r'href="(https?://(?:www\.)?fondgp\.(?:ru|org)/[^"]*)"',
            lambda m: (m.group(0) if 'web.archive.org' in m.group(1) else
                       'href="https://web.archive.org/web/2018/' + m.group(1).replace('&', '&amp;') +
                       '" target="_blank" rel="noopener" title="Страница в Wayback Machine" data-wb="1"'),
            d['html'])
        d['html'], removed = strip_spacers(d['html'])
        spacers += removed
        d['html'], figs = wrap_figures(d['html'])
        figures += figs
    print('spacer images removed:', spacers, ' figures:', figures)

    order = {s['key']: i for i, s in enumerate(SECTIONS)}
    docs.sort(key=lambda d: (order[d['section']],) + sort_key(d))

    # ---- write files ----
    if os.path.isdir(PUB):
        for name in os.listdir(PUB):
            path = os.path.join(PUB, name)
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
    else:
        os.makedirs(PUB)
    for p in ('assets', 'r', 's', 'md'):
        os.makedirs(os.path.join(PUB, p), exist_ok=True)
    os.makedirs(os.path.join(PUB, 'assets', 'img'), exist_ok=True)
    os.makedirs(os.path.join(PUB, 'assets', 'people'), exist_ok=True)
    ppl_src = os.path.join(HERE, 'people_assets')
    if os.path.isdir(ppl_src):
        for f in os.listdir(ppl_src):
            shutil.copy2(os.path.join(ppl_src, f), os.path.join(PUB, 'assets', 'people', f))

    open(os.path.join(PUB, 'assets', 'style.css'), 'w', encoding='utf-8').write(CSS)
    open(os.path.join(PUB, 'assets', 'app.js'), 'w', encoding='utf-8').write(JS)

    # images
    used_imgs = set()
    for d in docs:
        used_imgs.update(os.path.basename(i) for i in d['imgs'])
    copied = 0
    rec_dir = os.path.join(HERE, 'recovered_img')
    for name in sorted(used_imgs):
        src = os.path.join(SRC_IMG, name)
        if not os.path.exists(src):
            src = os.path.join(rec_dir, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(PUB, 'assets', 'img', name))
            copied += 1

    by_sec = defaultdict(list)
    for d in docs:
        by_sec[d['section']].append(d)

    stats = dict(
        docs=len(docs),
        works=len(by_sec['biblio']) + len(by_sec['int']) + len(by_sec['chteniya']) + len(by_sec['mmk']),
        people=len(by_sec['personalia']),
        chars=sum(d['chars'] for d in docs),
        imgs=copied,
    )

    # ---- data.js ----
    data = dict(sections=[{k: s[k] for k in ('key', 'name', 'color')} for s in SECTIONS],
                stats=stats,
                docs=[dict(slug=d['slug'], section=d['section'], title=d['title'],
                           author=d['author'], year=d['year'], group=d['group']) for d in docs])
    open(os.path.join(PUB, 'assets', 'data.js'), 'w', encoding='utf-8').write(
        'window.FONDDATA=' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';')

    # ---- search.js ----
    items = []
    for d in docs:
        txt = BeautifulSoup(d['html'], 'lxml').get_text(' ', strip=True)
        txt = re.sub(r'\s+', ' ', txt)[:12000]
        items.append(dict(slug=d['slug'], t=d['title'], a=d['author'], s=d['section'],
                          y=d['year'], x=txt))
    open(os.path.join(PUB, 'assets', 'search.js'), 'w', encoding='utf-8').write(
        'window.FONDSEARCH=' + json.dumps(items, ensure_ascii=False, separators=(',', ':')) + ';')

    # ---- landing ----
    total_m = stats['chars'] / 1e6
    cards = ''
    for s in SECTIONS:
        n = len(by_sec[s['key']])
        if not n:
            continue
        cards += f"""<a class="card" href="/s/{s['key']}.html">
<h3><span class="dot" style="background:{s['color']}"></span>{ESC(s['name'])}</h3>
<p>{ESC(s['note'])}</p><div class="n">{n} {'документ' if n % 10 == 1 and n % 100 != 11 else 'документов'}</div></a>"""

    crumb = '<a href="/">Фонд Г.П. Щедровицкого</a> · <span>Архив fondgp.ru</span>'
    ld_site = [{
        "@context": "https://schema.org", "@type": "WebSite",
        "name": "Фонд Г.П. Щедровицкого — архив fondgp.ru",
        "alternateName": "Архив Московского методологического кружка",
        "url": SITE + "/", "inLanguage": "ru",
        "description": f"Частичный архив сайта fondgp.ru (1999–2019): {stats['docs']} документов — тексты Г.П. Щедровицкого и участников ММК, персоналии, Чтения, семинары, книги, новости.",
        "publisher": {"@type": "Organization", "name": "Фонд Г.П. Щедровицкого (архив)"},
    }]
    landing = head('Фонд Г.П. Щедровицкого — архив сайта fondgp.ru', crumb,
                   desc=f"Архив сайта fondgp.ru: {stats['docs']} документов — работы Г.П. Щедровицкого, тексты участников Московского методологического кружка, {stats['people']} биографий, материалы Чтений и семинаров.",
                   path='/', jsonld=ld_site) + f"""
<div class="wrap">
<div class="hero">
<h1>Фонд Г.П. Щедровицкого</h1>
<p class="lede">Архив сайта <em>fondgp.ru</em> — интернет-дома Фонда развития методологических
исследований и Московского методологического кружка. Тексты Г.П. Щедровицкого и участников ММК,
материалы Чтений, биографии, книги и хроника Фонда.</p>
</div>
<div class="stats">
  <div class="stat"><b>{stats['docs']}</b><span>документов</span></div>
  <div class="stat"><b>{stats['people']}</b><span>биографий</span></div>
  <div class="stat"><b>{total_m:.1f} млн</b><span>знаков текста</span></div>
  <div class="stat"><b>{stats['imgs']}</b><span>иллюстраций</span></div>
</div>
<div class="note"><b>Что это за архив.</b> Сайт фонда работал с конца 1990-х до 2019 года и был
спасён из Wayback Machine лишь частично: Internet Archive сохранял страницы неравномерно, а
приложенные файлы (doc, pdf, zip) часто не копировались. Здесь собрано то, что уцелело: полные
тексты читаются, у каждой страницы указан исходный адрес и дата снимка. Это не полное собрание
сочинений — часть материалов утрачена безвозвратно. <a href="/about.html">Подробнее об архиве</a>.</div>
<div class="cards">{cards}</div>
{FOOT}
</div>
""" + tail()
    open(os.path.join(PUB, 'index.html'), 'w', encoding='utf-8').write(localize(landing, ''))

    # ---- about ----
    about = head('Об архиве — Фонд Г.П. Щедровицкого',
                 '<a href="/">Фонд Г.П. Щедровицкого</a> · <span>Об архиве</span>',
                 desc='Как устроен архив fondgp.ru: откуда взяты тексты, что утрачено, как проверить цитаты по снимкам Wayback Machine.',
                 path='/about.html', page_type='article',
                 jsonld=[{"@context": "https://schema.org", "@type": "AboutPage",
                          "name": "Об архиве fondgp.ru", "url": SITE + "/about.html", "inLanguage": "ru"}]) + f"""
<div class="wrap">
<div class="page-head"><h1>Об архиве</h1></div>
<div class="article">
<p>Сайт <b>fondgp.ru</b> — интернет-представительство Фонда развития методологических исследований
имени Г.П. Щедровицкого — существовал с конца 1990-х до 2019 года. На нём публиковались работы
Георгия Петровича Щедровицкого и участников Московского методологического кружка, материалы
ежегодных Чтений, биографии методологов, каталог книг Фонда и новости.</p>
<p>После прекращения работы сайта его содержимое сохранилось только в Internet Archive. За двадцать
лет Wayback Machine сделал более семи тысяч снимков, но покрытие неравномерно: одни страницы
копировались десятки раз, другие — ни разу; изображения и присоединённые документы (doc, pdf, zip)
чаще всего не сохранялись. В 2025–2026 годах на уцелевших страницах появился сторонний спам,
из-за которого сайт выглядел «захваченным»; сам Фонд — теперь Институт развития им. Г.П. Щедровицкого —
продолжает работу и проводит Чтения.</p>
<p>Этот сайт — читалка поверх реконструкции архива
(<a href="https://github.com/soviet-methodology/fondGP" target="_blank" rel="noopener">soviet-methodology/fondGP</a>):
654 страницы, восстановленные из снимков, очищенные от навигации и спама. Здесь собрано
{stats['docs']} документов объёмом около {total_m:.1f} млн знаков.</p>
<h3>Что важно знать</h3>
<ul>
<li><b>Полнота.</b> Это частичный архив. Отсутствующие тексты не выдуманы и не дописаны — их просто нет.</li>
<li><b>Происхождение.</b> У каждого документа указан исходный адрес на fondgp.ru, ссылка на снимок
Wayback Machine и дата снимка. Текст приведён в том виде, в каком он сохранился.</li>
<li><b>Иллюстрации.</b> В репозитории сохранилось 122 файла; ещё 124 иллюстрации, которые сайт
отдавал, но архив не сохранил, вытащены из Wayback Machine для этой читалки — всего {stats['imgs']} изображений.
Часть рисунков утрачена безвозвратно: файлы не копировались ни авторами архива, ни Internet Archive.</li>
<li><b>Права.</b> Тексты принадлежат Фонду «Институт развития им. Г.П. Щедровицкого» и авторам.
Реконструкция архива распространяется под лицензией CC BY-SA 4.0.</li>
</ul>
<h3>Как читать</h3>
<p>Разделы слева повторяют структуру исходного сайта: публикации Г.П. Щедровицкого, статьи на
иностранных языках, тексты участников ММК, Чтения, семинары, персоналии, книги и новости.
Поиск идёт по заголовкам и полным текстам. К каждому документу можно скачать Markdown-копию.</p>
</div>
{FOOT}
</div>
""" + tail()
    open(os.path.join(PUB, 'about.html'), 'w', encoding='utf-8').write(localize(about, ''))

    # ---- section pages ----
    for s in SECTIONS:
        ds = by_sec[s['key']]
        if not ds:
            continue
        items_html = ''
        g = None
        for d in ds:
            if d['group'] and d['group'] != g:
                g = d['group']
                label = (f"{g} Чтения" if s['key'] == 'chteniya'
                         else f"{g}-е годы" if s['key'] == 'personalia' else g)
                items_html += f'<div class="grp-h">{ESC(label)}</div>'
            meta = []
            if d['author']:
                meta.append(ESC(d['author']))
            if d['year']:
                meta.append(f'<span class="yr">{d["year"]}</span>')
            meta.append(f"{fmt(d['chars'])} зн.")
            link = (f'<a href="/r/{d["slug"]}.html">{ESC(d["title"])}</a>'
                    f'<div class="meta">{" · ".join(meta)}</div>')
            if s['key'] == 'personalia':
                person = PEOPLE.get(d['title'])
                if person:
                    av = f'<div class="mini"><img src="{person["img"]}" alt="" width="480" height="480"></div>'
                else:
                    parts = d['title'].split()
                    ini = (parts[0][:1] + (parts[1][:1] if len(parts) > 1 else '')).upper()
                    av = f'<div class="mini" aria-hidden="true">{ESC(ini)}</div>'
                items_html += f'<div class="item with-av">{av}<div class="it-body">{link}</div></div>'
            else:
                items_html += f'<div class="item">{link}</div>'
        BIBLIO_LINK = (' <a href="/biblio-gp.html">Полная библиография — 201 публикация →</a>'
                       if s['key'] == 'biblio' else '')
        sec_url = f'/s/{s["key"]}.html'
        page = head(f"{s['name']} — Фонд Г.П. Щедровицкого",
                    f'<a href="/">Фонд Г.П. Щедровицкого</a> · <span>{ESC(s["name"])}</span>', base='../',
                    desc=f"{s['note']} Всего {len(ds)} документов.",
                    path=sec_url, page_type='website',
                    jsonld=[{"@context": "https://schema.org", "@type": "CollectionPage",
                             "name": s['name'], "url": SITE + sec_url, "inLanguage": "ru",
                             "description": s['note'],
                             "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE + "/"}}]) + f"""
<div class="wrap">
<div class="page-head"><h1>{ESC(s['name'])}</h1><p>{ESC(s['note'])} Всего {len(ds)} документов.{BIBLIO_LINK}</p></div>
<div class="index">{items_html}</div>
{FOOT}
</div>
""" + tail()
        open(os.path.join(PUB, 's', f"{s['key']}.html"), 'w', encoding='utf-8').write(localize(page, '../'))

    # ---- search page ----
    sp = head('Поиск — Фонд Г.П. Щедровицкого',
              '<a href="/">Фонд Г.П. Щедровицкого</a> · <span>Поиск</span>',
              desc='Поиск по полным текстам архива fondgp.ru.', path='/search.html', noindex=True) + f"""
<div class="wrap">
<div class="page-head"><h1>Поиск</h1><p>Поиск по заголовкам, авторам и полным текстам архива.</p></div>
<div id="results"></div>
{FOOT}
</div>
""" + tail()
    open(os.path.join(PUB, 'search.html'), 'w', encoding='utf-8').write(localize(sp, ''))

    # ---- document pages ----
    for i, d in enumerate(docs):
        if not d['author'] and d['section'] == 'biblio':
            d['author'] = 'Г.П. Щедровицкий'
        sec = SMAP[d['section']]
        nxt = docs[i + 1] if i + 1 < len(docs) and docs[i + 1]['section'] == d['section'] else None
        prv = docs[i - 1] if i > 0 and docs[i - 1]['section'] == d['section'] else None
        crumb = (f'<a href="/">Фонд Г.П. Щедровицкого</a> · '
                 f'<a href="/s/{sec["key"]}.html">{ESC(sec["name"])}</a> · <span>{ESC(d["title"])}</span>')
        meta_rows = [f'<b>Источник:</b> <span class="src">{ESC(d["src_url"])}</span>']
        if d['wayback']:
            ts = re.search(r'/web/(\d{14})/', d['wayback'])
            date = f" (снимок {ts.group(1)[6:8]}.{ts.group(1)[4:6]}.{ts.group(1)[:4]})" if ts else ''
            meta_rows.append(f'<b>Wayback Machine:</b> <a href="{ESC(d["wayback"])}" target="_blank" rel="noopener">снимок{date}</a>')
        dups = d.get('dup_urls') or []
        if dups:
            meta_rows.append(f'<b>Сохранено снимков страницы:</b> {len(dups) + 1}')
        if d['dropped_imgs']:
            meta_rows.append(f'<b>Не сохранилось иллюстраций:</b> {d["dropped_imgs"]}')
        meta_rows.append(f'<b>Объём:</b> {fmt(d["chars"])} знаков')
        KIND = dict(biblio='текст', int='статья', chteniya='материалы чтений', mmk='текст',
                    seminars='семинар', personalia='биография', books='книга', news='новость')
        chips = f'<span class="chip k">{ESC(KIND.get(d["section"], "текст"))}</span>'
        if d['year']:
            chips += f'<span class="chip">{d["year"]}</span>'
        chips += f'<span class="chip">{ESC(sec["name"])}</span>'
        if d['group'] and d['section'] == 'chteniya':
            chips += f'<span class="chip">{d["group"]} Чтения</span>'
        avatar = ''
        person = PEOPLE.get(d['title']) if d['section'] == 'personalia' else None
        if d['section'] == 'personalia':
            parts = d['title'].split()
            ini = (parts[0][:1] + (parts[1][:1] if len(parts) > 1 else '')).upper()
            if person:
                avatar = (f'<div class="avatar"><img src="{person["img"]}" alt="{ESC(d["title"])}" '
                          f'width="480" height="480"></div>')
                credit = (f'<b>Фотография:</b> {ESC(person["credit"])} · '
                          f'<a href="{ESC(person["page"])}" target="_blank" rel="noopener">'
                          f'{ESC(person["license"])}, Wikimedia Commons</a>')
                meta_rows.append(credit)
            else:
                avatar = f'<div class="avatar" aria-hidden="true"><span>{ESC(ini)}</span></div>'
        nav = ''
        if prv or nxt:
            nav = '<div class="docnav">'
            nav += (f'<a class="btn" href="/r/{prv["slug"]}.html">← {ESC(prv["title"][:60])}</a>'
                    if prv else '<span></span>')
            nav += (f'<a class="btn" href="/r/{nxt["slug"]}.html" style="margin-left:auto;text-align:right">{ESC(nxt["title"][:60])} →</a>'
                    if nxt else '<span></span>')
            nav += '</div>'
        # --- SEO: описание, тип, структурированные данные ---
        TYPE = dict(personalia='Person', books='Book', news='NewsArticle')
        ld_type = TYPE.get(d['section'], 'ScholarlyArticle')
        lang = 'en' if (sum(1 for ch in d['plain'][:400] if ch.isascii() and ch.isalpha()) >
                        sum(1 for ch in d['plain'][:400] if not ch.isascii() and ch.isalpha())) else 'ru'
        desc_src = d['plain'][:400]
        if d['author'] and d['author'] not in desc_src:
            desc_src = d['author'] + '. ' + desc_src
        ts = re.search(r'/web/(\d{14})/', d['wayback'] or '')
        pub = f"{ts.group(1)[:4]}-{ts.group(1)[4:6]}-{ts.group(1)[6:8]}" if ts else None
        person_img = PEOPLE.get(d['title'], {}).get('img') if d['section'] == 'personalia' else None
        if ld_type == 'Person':
            obj = {"@context": "https://schema.org", "@type": "Person", "name": d['title'],
                   "url": SITE + '/r/' + d['slug'] + '.html', "inLanguage": 'ru',
                   "description": clean_desc(desc_src, 300)}
            if person_img:
                obj["image"] = SITE + person_img
        else:
            obj = {"@context": "https://schema.org", "@type": ld_type,
                   "headline": d['title'], "name": d['title'],
                   "url": SITE + '/r/' + d['slug'] + '.html',
                   "inLanguage": lang, "description": clean_desc(desc_src, 300),
                   "isPartOf": {"@type": "CollectionPage", "name": sec['name'],
                                "url": SITE + '/s/' + sec['key'] + '.html'}}
            if d['author']:
                obj["author"] = {"@type": "Person", "name": d['author']}
            if pub:
                obj["datePublished"] = pub
                obj["dateModified"] = pub
            if d['imgs']:
                obj["image"] = SITE + d['imgs'][0]
        crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Архив фонда", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": sec['name'], "item": SITE + '/s/' + sec['key'] + '.html'},
            {"@type": "ListItem", "position": 3, "name": d['title'], "item": SITE + '/r/' + d['slug'] + '.html'}]}
        page = head(d['title'], crumb, doc_slug=d['slug'], orig_url=d['wayback'] or d['src_url'], base='../',
                    desc=desc_src, path='/r/' + d['slug'] + '.html',
                    page_type='article' if ld_type != 'Person' else 'profile',
                    jsonld=[obj, crumbs], image=person_img, lang=lang) + f"""
<div class="wrap read">
<div class="paper">
<div class="doc-head">
<div class="chips">{chips}</div>
<div class="doc-title-row">{avatar}<div class="doc-title-text">
<h1>{ESC(d['title'])}</h1>
{f'<div class="auth">{ESC(d["author"])}</div>' if d['author'] else ''}
</div></div>
</div>
<div class="doc-meta">{'<br>'.join(meta_rows)}</div>
<div class="article">
{d['html']}
</div>
</div>
<div class="doc-foot">
<a class="btn" href="/md/{d['slug']}.md" download>↓ Markdown</a>
<button class="btn" id="copyLink" type="button">Скопировать ссылку</button>
<a class="btn" href="{ESC(d['wayback']) or ESC(d['src_url'])}" target="_blank" rel="noopener">Оригинал в Wayback</a>
<a class="btn" href="/s/{sec['key']}.html">← {ESC(sec['name'])}</a>
</div>
{nav}
{FOOT}
</div>
""" + tail()
        open(os.path.join(PUB, 'r', f"{d['slug']}.html"), 'w', encoding='utf-8').write(localize(page, '../'))
        open(os.path.join(PUB, 'md', f"{d['slug']}.md"), 'w', encoding='utf-8').write(d['md'])

    # ---- 404 ----
    nf = head('Страница не найдена — Фонд Г.П. Щедровицкого',
              '<a href="/">Фонд Г.П. Щедровицкого</a> · <span>404</span>',
              desc='Страница не найдена.', path='/404.html', noindex=True) + """
<div class="wrap read">
<div class="page-head"><h1>Страница не найдена</h1>
<p>Такой страницы в архиве нет — возможно, она не сохранилась в Wayback Machine
или адрес был скопирован с ошибкой.</p></div>
<p style="margin-top:22px"><a class="btn" href="/">← На главную</a>
<a class="btn" href="/search.html" style="margin-left:8px">Поиск по архиву</a></p>
</div>
""" + tail()
    open(os.path.join(PUB, '404.html'), 'w', encoding='utf-8').write(localize(nf, SITE + '/'))

    # ---- каталог библиографии Г.П. Щедровицкого ----
    bib_src = next((d for d in docs if d['path'] == 'gp/biblio/rus'), None)
    bib_count = 0
    if bib_src:
        soup = BeautifulSoup(bib_src['html'], 'lxml')
        entries = []
        for li in soup.find_all('li'):
            txt = re.sub(r'\s+', ' ', li.get_text(' ', strip=True)).strip()
            if not txt:
                continue
            a = li.find('a')
            href = (a.get('href') or '').strip() if a else ''
            if href.startswith('/r/'):
                entries.append((txt, href[1:], 'text'))
            elif href:
                entries.append((txt, href, 'nope'))
            else:
                entries.append((txt, '', 'none'))
        bib_count = len(entries)
        rows = []
        for i, (txt, href, kind) in enumerate(entries, 1):
            if kind == 'text':
                link = f'<a class="bib-link" href="{href}">читать →</a>'
            elif kind == 'nope':
                link = (f'<a class="bib-link muted" href="{ESC(href)}" target="_blank" rel="noopener" '
                        f'data-wb="1">карточка в архиве ↗</a>')
            else:
                link = '<span class="bib-link muted">текст не сохранился</span>'
            rows.append(f'<li><span class="bib-num">{i}</span><span class="bib-txt">{ESC(txt)}</span>{link}</li>')
        have = sum(1 for e in entries if e[2] == 'text')
        bib_html = head('Библиография Г.П. Щедровицкого — 201 публикация',
                        '<a href="/">Фонд Г.П. Щедровицкого</a> · <a href="/s/biblio.html">Публикации</a> · <span>Библиография</span>',
                        desc=f'Полный список публикаций Г.П. Щедровицкого из архива fondgp.ru: {bib_count} названий, {have} с полным текстом.',
                        path='/biblio-gp.html', page_type='article',
                        jsonld=[{"@context": "https://schema.org", "@type": "ItemList",
                                 "name": "Библиография Г.П. Щедровицкого",
                                 "numberOfItems": bib_count, "url": SITE + '/biblio-gp.html'}]) + f"""
<div class="wrap read">
<div class="page-head">
<div class="chips"><span class="chip k">библиография</span><span class="chip">Публикации Г.П. Щедровицкого</span></div>
<h1 style="font-family:var(--serif);font-size:30px;line-height:1.2;margin-bottom:10px">Библиография Г.П. Щедровицкого</h1>
<p>{bib_count} публикаций из раздела «Публикации Г.П. Щедровицкого» на fondgp.ru.
Из них <b>{have}</b> с полным текстом — они открываются в этой читалке. Остальные в архиве
существовали только как библиографические карточки: сам текст на сайте фонда не публиковался
либо не попал в снимки Wayback. Ссылка ведёт на карточку в архив.</p>
</div>
<ol class="bib">
{''.join(rows)}
</ol>
{FOOT}
</div>
""" + tail()
        open(os.path.join(PUB, 'biblio-gp.html'), 'w', encoding='utf-8').write(localize(bib_html, './'))
        print('bibliography page:', bib_count, 'entries,', have, 'with text')

    # ---- sitemap + robots + social card ----
    def iso(doc):
        ts = re.search(r'/web/(\d{14})/', doc.get('wayback') or '')
        return f"{ts.group(1)[:4]}-{ts.group(1)[4:6]}-{ts.group(1)[6:8]}" if ts else ''

    urls = [(SITE + '/', ''), (SITE + '/about.html', '')]
    if os.path.exists(os.path.join(PUB, 'biblio-gp.html')):
        urls.append((SITE + '/biblio-gp.html', ''))
    for sec_key in [x['key'] for x in SECTIONS]:
        if any(d['section'] == sec_key for d in docs):
            urls.append((SITE + f'/s/{sec_key}.html', ''))
    for d in docs:
        urls.append((SITE + f'/r/{d["slug"]}.html', iso(d)))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod in urls:
        sm.append('  <url><loc>%s</loc>%s<changefreq>monthly</changefreq></url>'
                  % (loc.replace('&', '&amp;'), f'<lastmod>{mod}</lastmod>' if mod else ''))
    sm.append('</urlset>')
    open(os.path.join(PUB, 'sitemap.xml'), 'w', encoding='utf-8').write('\n'.join(sm))

    open(os.path.join(PUB, '.nojekyll'), 'w', encoding='utf-8').write('')

    open(os.path.join(PUB, 'robots.txt'), 'w', encoding='utf-8').write(
        'User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' % SITE)

    try:
        from PIL import Image, ImageDraw, ImageFont
        W, H = 1200, 630
        card = Image.new('RGB', (W, H), '#F9F8F6')
        dr = ImageDraw.Draw(card)
        dr.rectangle([0, 0, W, 10], fill='#8B6F47')
        f_phi = ImageFont.truetype('C:/Windows/Fonts/georgia.ttf', 150)
        f_h = ImageFont.truetype('C:/Windows/Fonts/georgia.ttf', 62)
        f_s = ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf', 30)
        dr.text((84, 96), 'Φ', font=f_phi, fill='#8B6F47')
        dr.text((84, 268), 'Фонд Г.П. Щедровицкого', font=f_h, fill='#1A1A1A')
        dr.text((84, 352), 'Архив сайта fondgp.ru · 1999–2019', font=f_s, fill='#5F5A54')
        line2 = (f"{stats['docs']} документов · {stats['people']} биографий · "
                 f"{stats['chars'] / 1e6:.1f} млн знаков".replace('.', ','))
        dr.text((84, 430), line2, font=f_s, fill='#3A3632')
        dr.text((84, 520), 'Тексты ММК, Чтения, семинары, персоналии', font=f_s, fill='#8B6F47')
        card.save(os.path.join(PUB, 'assets', 'social-card.png'), 'PNG')
    except Exception as e:
        print('social card skipped:', e)

    print('sitemap urls:', len(urls))

    # ---- vercel config ----
    open(os.path.join(HERE, 'vercel.json'), 'w', encoding='utf-8').write(json.dumps({
        "framework": None,
        "buildCommand": "",
        "outputDirectory": "public",
        "cleanUrls": False,
        "trailingSlash": False,
        "headers": [
            {"source": "/assets/(.*)", "headers": [{"key": "Cache-Control", "value": "public, max-age=600"}]}
        ]
    }, indent=2, ensure_ascii=False))

    print('docs:', len(docs), 'skipped:', len(skipped))
    print('by section:', {k: len(v) for k, v in by_sec.items()})
    print('stats:', stats)
    print('images copied:', copied, 'of', len(used_imgs))
    print('search.js MB:', round(os.path.getsize(os.path.join(PUB, 'assets', 'search.js')) / 1e6, 2))
    print('skipped titles:', [s['title'][:40] for s in skipped])


if __name__ == '__main__':
    build()
