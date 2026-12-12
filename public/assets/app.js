
(function(){
  var D = window.FONDDATA || {sections:[],docs:[]};
  var sb = document.getElementById('sbNav');
  var here = document.body.dataset.doc || '';
  var openKey = 'fondgp-open';
  var open = {};
  try { open = JSON.parse(localStorage.getItem(openKey) || '{}'); } catch(e) { open = {}; }

  function esc(s){ return (s||'').replace(/[&<>"]/g, function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];}); }

  var curSec = '';
  (function(){
    var path = location.pathname;
    if (path.indexOf('/s/') === 0) curSec = path.slice(3).replace(/\.html$/, '');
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
        out += '<a class="doc'+(d.slug===here?' on':'')+'" href="/r/'+d.slug+'.html">'+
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
  function applySize(){ document.documentElement.style.setProperty('--read', (16.5 + size) + 'px'); }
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
      s.src = '/assets/search.js';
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
      if (!box) { if (term) location.href = '/search.html?q=' + encodeURIComponent(q.value); return; }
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
          out += '<div class="item"><a href="/r/'+d.slug+'.html">'+esc(d.t)+'</a>'+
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
  render();
})();
