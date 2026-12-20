const TREE_W = 1600, TREE_H = 1100;
const DEFAULT_LAYOUT = {
  root: {x: 800, y: 920},
  bindy: {x: 320, y: 560},
  praca: {x: 800, y: 500},
  system: {x: 1280, y: 560},
  text: {x: 180, y: 280},
  inst: {x: 420, y: 220},
  stats: {x: 640, y: 230},
  kb: {x: 920, y: 250},
  ai: {x: 820, y: 90},
  wear: {x: 1050, y: 90},
  admin: {x: 1180, y: 260},
  set: {x: 1420, y: 320},
};
const BRANCHES = [
  {id:'bindy', label:'Bindy', children:[
    {id:'text', label:'Bindy pisane', sub:'skróty + spacja', icon:'bolt'},
    {id:'inst', label:'Bindy Instant', sub:'numpad / F / mysz', icon:'zap'},
  ]},
  {id:'praca', label:'Praca', children:[
    {id:'stats', label:'Statystyki', sub:'raporty i cele', icon:'chart'},
    {id:'kb', label:'Baza wiedzy', sub:'notatki dla AI', icon:'book'},
    {id:'ai', label:'Asystent AI', sub:'regulamin i kary', icon:'spark', from:'kb'},
    {id:'wear', label:'Ubrania rządowe', sub:'dozwolone w agencjach', icon:'shirt', from:'kb'},
  ]},
  {id:'system', label:'System', children:[
    {id:'admin', label:'Admin Panel', sub:'wsparcie', icon:'shield'},
    {id:'set', label:'Ustawienia', sub:'motyw, AI i HUD', icon:'gear'},
  ]},
];
const PAGES = BRANCHES.flatMap(b => b.children.map(c => ({...c, branch:b.id})));

const ICONS = {
  bolt: '<path d="M13 2 4 14h6l-1 8 10-13h-6z"/>',
  zap:  '<path d="M6 2h12l-4 7h5L8 22l2-9H6z"/>',
  chart:'<path d="M4 12h4v8H4zM10 4h4v16h-4zM16 9h4v11h-4z"/>',
  spark:'<path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8z"/>',
  shirt:'<path d="M8 3 3 6l2 4 3-1v12h8V9l3 1 2-4-5-3a4 4 0 0 1-8 0z"/>',
  book: '<path d="M3 4h8v16H3zM13 4h8v16h-8z"/>',
  shield:'<path d="M12 2 4 5v6c0 5 3.5 9 8 11 4.5-2 8-6 8-11V5z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4" stroke="currentColor" fill="none" stroke-width="2"/>',
  hud:  '<rect x="3" y="4" width="18" height="14" rx="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M7 9h6M7 13h4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  palette:'<path d="M12 3a9 9 0 0 0 0 18 1.5 1.5 0 0 0 1.5-1.5c0-.4-.15-.75-.4-1.02-.24-.26-.38-.6-.38-.98a1.5 1.5 0 0 1 1.5-1.5H16a5 5 0 0 0 5-5c0-4.42-4.03-8-9-8z"/>',
  chev: '<path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
};

let T, per = 1, S, page = 'home', cur = 0, timer, BG = '';
let layout = {...DEFAULT_LAYOUT};
let cam = {x: 0, y: 0, scale: 1};
let drag = null;
let pathEls = {};
let vineNew = true;
let openAcc = {act: false, ai: false, hud: false, admin: false, uid: false, theme: false, upd: false};
let aiChat = [];
let aiPendingImg = '';

const $ = id => document.getElementById(id);
const esc = s => String(s||'').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const arr = p => ({text:S.binds, inst:S.instant, kb:S.kb, stats:S.counters}[p || page]);
const name = b => page=='stats' ? b.name : page=='text' ? b.p+b.c : page=='inst' ? b.k : b.title || 'Bez tytułu';
const sub = b => {
  if(page=='stats') return `${log(b).length} łącznie, dziś ${count(b,0,0)}`;
  if(page=='kb') return b.text;
  const first = (b.t&&b.t[0])||'';
  return (b.seq && b.t && b.t.length > 1) ? `[${b.t.length} kroki] ${first}` : first;
};

function svgIcon(name){
  return `<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">${ICONS[name]||''}</svg>`;
}

function softCurve(x1,y1,x2,y2){
  const dx = x2 - x1, dy = y2 - y1;
  const dist = Math.hypot(dx, dy) || 1;
  const bend = Math.min(120, dist * 0.35);
  const c1x = x1 + dx * 0.15;
  const c1y = y1 - bend * (dy < 0 ? 1 : 0.4);
  const c2x = x2 - dx * 0.15;
  const c2y = y2 + bend * (dy < 0 ? 0.35 : 0.15);
  return `M ${x1} ${y1} C ${c1x} ${c1y}, ${c2x} ${c2y}, ${x2} ${y2}`;
}

function applyCam(){
  const vp = $('viewport');
  if(!vp) return;
  vp.style.transform = `translate(${cam.x}px, ${cam.y}px) scale(${cam.scale})`;
}

function centerCam(){
  const home = $('home');
  if(!home) return;
  const r = home.getBoundingClientRect();
  cam.scale = Math.min(1, Math.min(r.width / TREE_W, r.height / TREE_H) * 0.92);
  cam.x = (r.width - TREE_W * cam.scale) / 2;
  cam.y = (r.height - TREE_H * cam.scale) / 2;
  applyCam();
}

function posOf(id){
  return layout[id] || DEFAULT_LAYOUT[id] || {x:800,y:500};
}

function redrawLinks(){
  const root = posOf('root');
  const fork = {x: root.x, y: root.y - 140};
  if(pathEls.trunk){
    pathEls.trunk.setAttribute('d', softCurve(root.x, root.y, fork.x, fork.y));
  }
  BRANCHES.forEach(br => {
    const j = posOf(br.id);
    if(pathEls['to_'+br.id]){
      pathEls['to_'+br.id].setAttribute('d', softCurve(fork.x, fork.y, j.x, j.y));
    }
    br.children.forEach(ch => {
      const p = posOf(ch.id);
      const s0 = ch.from ? posOf(ch.from) : j;
      if(pathEls['leaf_'+ch.id]){
        pathEls['leaf_'+ch.id].setAttribute('d', softCurve(s0.x, s0.y, p.x, p.y));
      }
    });
  });
}

function placeEl(el, id){
  const p = posOf(id);
  el.style.left = p.x + 'px';
  el.style.top = p.y + 'px';
}

function persistLayout(){
  if(!S) return;
  S.treeLayout = {...layout};
  try{ pywebview.api.save(S); }catch(e){}
}

function resetTreeLayout(){
  layout = {...DEFAULT_LAYOUT};
  persistLayout();
  buildTree(false);
  centerCam();
}

function settlePath(pth){
  pth.addEventListener('animationend', () => {
    pth.style.animation = 'none';
    pth.style.strokeDasharray = 'none';
    pth.style.strokeDashoffset = '0';
  });
}

function buildTree(animate=true){
  const tree = $('tree');
  tree.querySelectorAll('.node,.junction,.branch-label').forEach(e => e.remove());
  const svg = $('lines');
  svg.setAttribute('viewBox', `0 0 ${TREE_W} ${TREE_H}`);
  svg.innerHTML = '';
  pathEls = {};

  if(S && S.treeLayout){
    layout = {...DEFAULT_LAYOUT, ...S.treeLayout};
  }
  if(layout.wear && layout.wear.x === 810 && layout.wear.y === 80) layout.wear = {...DEFAULT_LAYOUT.wear};

  const root = posOf('root');
  const fork = {x: root.x, y: root.y - 140};

  const trunk = document.createElementNS('http://www.w3.org/2000/svg','path');
  trunk.setAttribute('class','trunk');
  trunk.setAttribute('d', softCurve(root.x, root.y, fork.x, fork.y));
  if(animate) trunk.style.animationDelay = '0.05s';
  else { trunk.style.strokeDashoffset = '0'; trunk.style.animation = 'none'; trunk.style.strokeDasharray = 'none'; }
  settlePath(trunk);
  svg.appendChild(trunk);
  pathEls.trunk = trunk;

  const center = $('center');
  placeEl(center, 'root');
  center.onpointerdown = (e) => startDrag(e, 'root', center);
  if(!center.dataset.rdy){
    center.dataset.rdy = '1';
    center.addEventListener('animationend', (e) => { if(e.animationName === 'rootIn') center.classList.add('ready'); });
  }

  BRANCHES.forEach((br, bi) => {
    const delayB = 0.12 + bi * 0.1;
    const j = posOf(br.id);

    const toJ = document.createElementNS('http://www.w3.org/2000/svg','path');
    toJ.setAttribute('d', softCurve(fork.x, fork.y, j.x, j.y));
    if(animate) toJ.style.animationDelay = delayB + 's';
    else { toJ.style.strokeDashoffset='0'; toJ.style.animation='none'; toJ.style.strokeDasharray='none'; }
    settlePath(toJ);
    svg.appendChild(toJ);
    pathEls['to_'+br.id] = toJ;

    const jun = document.createElement('div');
    jun.className = 'junction';
    jun.dataset.id = br.id;
    placeEl(jun, br.id);
    if(animate) jun.style.animationDelay = (delayB+0.2)+'s, '+(delayB+0.55)+'s';
    else { jun.style.opacity=1; jun.style.animation='none'; }
    jun.onpointerdown = (e) => startDrag(e, br.id, jun);
    jun.addEventListener('animationend', (e) => { if(e.animationName === 'dotIn') jun.classList.add('ready'); });
    tree.appendChild(jun);

    const lab = document.createElement('div');
    lab.className = 'branch-label';
    lab.dataset.for = br.id;
    lab.textContent = br.label;
    placeEl(lab, br.id);
    if(animate) lab.style.animationDelay = (delayB+0.25)+'s';
    else { lab.style.opacity=1; lab.style.animation='none'; }
    tree.appendChild(lab);

    br.children.forEach((ch, ci) => {
      const delay = delayB + 0.18 + ci * 0.08;
      const p = posOf(ch.id);
      const s0 = ch.from ? posOf(ch.from) : j;

      const path = document.createElementNS('http://www.w3.org/2000/svg','path');
      path.setAttribute('d', softCurve(s0.x, s0.y, p.x, p.y));
      if(animate) path.style.animationDelay = delay + 's';
      else { path.style.strokeDashoffset='0'; path.style.animation='none'; path.style.strokeDasharray='none'; }
      settlePath(path);
      svg.appendChild(path);
      pathEls['leaf_'+ch.id] = path;

      const el = document.createElement('div');
      el.className = 'node';
      el.dataset.id = ch.id;
      placeEl(el, ch.id);
      if(animate) el.style.animationDelay = delay + 's';
      else { el.style.opacity=1; el.style.animation='none'; }
      el.innerHTML = `<div class="ico">${svgIcon(ch.icon)}</div><div><b>${ch.label}</b><small>${ch.sub}</small></div>`;
      el.onpointerdown = (e) => startDrag(e, ch.id, el);
      el.addEventListener('animationend', (e) => { if(e.animationName === 'nodeIn') el.classList.add('ready'); });
      el.ondblclick = (e) => { e.stopPropagation(); go(ch.id); };
      el.addEventListener('pointerup', (e) => {
        if(drag && drag.id === ch.id && !drag.moved) go(ch.id);
      });
      tree.appendChild(el);
    });
  });
}

let gl = null;

function dragScaleOf(el){
  if(el.classList.contains('junction')) return 1.6;
  if(el.id === 'center') return 1.04;
  return 1.07;
}

function glideStep(){
  const g = gl;
  if(!g) return;
  const k = g.released ? 0.2 : 0.34;
  const nx = g.cx + (g.tx - g.cx) * k;
  const ny = g.cy + (g.ty - g.cy) * k;
  const vx = nx - g.cx;
  g.cx = nx; g.cy = ny;
  layout[g.id] = {x: nx, y: ny};
  placeEl(g.el, g.id);
  if(g.lab) placeEl(g.lab, g.id);
  redrawLinks();
  if(!g.released){
    g.tilt += (Math.max(-8, Math.min(8, vx * 0.7)) - g.tilt) * 0.22;
    g.el.style.transform = `translate(-50%,-50%) scale(${g.sc}) rotate(${g.tilt.toFixed(2)}deg)`;
  }
  if(g.released && Math.abs(g.tx - g.cx) < 0.3 && Math.abs(g.ty - g.cy) < 0.3){
    layout[g.id] = {x: g.tx, y: g.ty};
    placeEl(g.el, g.id);
    if(g.lab) placeEl(g.lab, g.id);
    redrawLinks();
    gl = null;
    if(g.moved) persistLayout();
    return;
  }
  g.raf = requestAnimationFrame(glideStep);
}

function finishGlide(){
  if(!gl) return;
  cancelAnimationFrame(gl.raf);
  const g = gl;
  gl = null;
  layout[g.id] = {x: g.tx, y: g.ty};
  placeEl(g.el, g.id);
  if(g.lab) placeEl(g.lab, g.id);
  g.el.style.transform = '';
  redrawLinks();
  if(g.moved) persistLayout();
}

function startDrag(e, id, el){
  if(e.button !== 0) return;
  e.stopPropagation();
  e.preventDefault();
  el.setPointerCapture?.(e.pointerId);
  finishGlide();
  el.classList.add('ready');
  const p = posOf(id);
  drag = {
    type: 'node', id, el,
    startX: e.clientX, startY: e.clientY,
    origX: p.x, origY: p.y,
    moved: false,
  };
  gl = {
    id, el, lab: document.querySelector(`.branch-label[data-for="${id}"]`),
    cx: p.x, cy: p.y, tx: p.x, ty: p.y,
    tilt: 0, sc: dragScaleOf(el), released: false, moved: false, raf: 0,
  };
  el.classList.add('dragging');
  el.style.transform = `translate(-50%,-50%) scale(${gl.sc})`;
  $('home').classList.add('dragging-node');
  gl.raf = requestAnimationFrame(glideStep);
}

function onPointerMove(e){
  if(!drag) return;
  if(drag.type === 'pan'){
    cam.x = drag.origX + (e.clientX - drag.startX);
    cam.y = drag.origY + (e.clientY - drag.startY);
    applyCam();
    return;
  }
  if(drag.type === 'node'){
    const dx = (e.clientX - drag.startX) / cam.scale;
    const dy = (e.clientY - drag.startY) / cam.scale;
    if(Math.abs(dx)+Math.abs(dy) > 4) drag.moved = true;
    if(drag.moved && gl){
      gl.moved = true;
      gl.tx = Math.max(40, Math.min(TREE_W - 40, drag.origX + dx));
      gl.ty = Math.max(40, Math.min(TREE_H - 40, drag.origY + dy));
    }
  }
}

function onPointerUp(e){
  if(!drag) return;
  if(drag.type === 'node'){
    drag.el.classList.remove('dragging');
    $('home').classList.remove('dragging-node');
    if(gl){
      gl.released = true;
      gl.el.style.transform = '';
    }
  }
  if(drag.type === 'pan'){
    $('home').classList.remove('panning');
  }
  drag = null;
}

function initTreeInteractions(){
  const home = $('home');
  home.addEventListener('pointerdown', (e) => {
    if(e.button !== 0) return;
    if(e.target.closest('.node, .junction, #center, button')) return;
    drag = {
      type: 'pan',
      startX: e.clientX, startY: e.clientY,
      origX: cam.x, origY: cam.y,
    };
    home.classList.add('panning');
  });
  window.addEventListener('pointermove', onPointerMove);
  window.addEventListener('pointerup', onPointerUp);
  home.addEventListener('wheel', (e) => {
    e.preventDefault();
    const prev = cam.scale;
    const next = Math.min(1.8, Math.max(0.35, cam.scale * (e.deltaY < 0 ? 1.08 : 0.92)));
    const rect = home.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    cam.x = mx - (mx - cam.x) * (next / prev);
    cam.y = my - (my - cam.y) * (next / prev);
    cam.scale = next;
    applyCam();
  }, {passive:false});
  home.addEventListener('dblclick', (e) => {
    if(e.target.closest('.node, .junction, #center, button')) return;
    centerCam();
  });
}

function updateStatus(){
  const el = $('bind-state');
  if(!el||!S) return;
  el.innerHTML = S.on
    ? 'Bindy: <span class="on">ON</span>'
    : 'Bindy: <span class="off">OFF</span>';
}

async function toggleBinds(){
  S.on = !S.on;
  await save();
  updateStatus();
}

/* ===== MODULARNY EDYTOR NAKŁADEK ===== */
let SCR = {vx:0, vy:0, w:1920, h:1080}, pvDrag = null, liveT = 0, livePending = null;
let screenEditActive = false;

const WIDGET_META = [
  {key:'w_today',  label:'Reporty + cel',     w:350, h:46},
  {key:'w_time',   label:'Czas pracy',        w:122, h:46},
  {key:'w_ai',     label:'Asystent AI (przycisk w grze)', w:156, h:46},
  {key:'w_left',   label:'Pozostało do celu', w:235, h:44},
  {key:'w_prog',   label:'Pasek postępu',     w:265, h:42},
  {key:'w_status', label:'Status bindów',     w:142, h:42},
  {key:'w_total',  label:'Łącznie reportów',  w:154, h:42},
  {key:'w_uid',    label:'Łapacz UID',        w:290, h:98},
  {key:'notify',   label:'Powiadomienie +1',  w:340, h:68},
];

function live(patch){
  livePending = Object.assign(livePending || {}, patch);
  if(liveT) return;
  liveT = setTimeout(() => {
    const p = livePending; livePending = null; liveT = 0;
    try{ pywebview.api.hud_live(p); }catch(e){}
  }, 40);
}

function liveWidget(wkey, patch){
  S.hudcfg.widgets[wkey] = Object.assign(S.hudcfg.widgets[wkey] || {}, patch);
  live({widgets: {[wkey]: S.hudcfg.widgets[wkey]}});
  renderPreview();
}

function hc(k, v){ S.hudcfg[k] = v; live({[k]: v}); renderPreview(); }

async function toggleScreenEdit(){
  screenEditActive = !screenEditActive;
  await pywebview.api.hud_edit(screenEditActive);
  const btn = $('btn-screen-edit');
  if(btn){
    btn.textContent = screenEditActive ? '✓ Zakończ przesuwanie na ekranie' : 'Przesuwaj bezpośrednio na ekranie';
    btn.classList.toggle('pink', screenEditActive);
  }
  
  if(!screenEditActive){
    const fresh = await pywebview.api.widget_commit();
    S.hudcfg.widgets = fresh;
    renderPreview();
    save();
  }
}

async function resetPos(){
  const r = await pywebview.api.hud_reset_pos();
  S.hudcfg.widgets = r;
  renderPreview();
  if(page==='set') settings();
}

function renderPreview(){
  const pv = $('pv'); if(!pv || !S) return;
  pv.style.aspectRatio = SCR.w + ' / ' + SCR.h;
  const c = S.hudcfg, f = pv.clientWidth / SCR.w;
  const vx = SCR.vx || 0, vy = SCR.vy || 0;

  const mainC = (S.counters && (S.counters.find(x => x.id === 'rep') || S.counters[0])) || {id: 'rep'};
  const logs = (T && T.log && T.log[mainC.id]) || [];
  const todayDone = logs.filter(ts => ago(ts) === 0).length;
  const totalDone = logs.length;
  const goalVal = Math.max(1, S.goal || 30);
  const leftVal = Math.max(0, goalVal - todayDone);
  const pctVal = Math.min(100, Math.round((todayDone / goalVal) * 100));
  const leftWord = leftVal === 1
    ? 'został jeszcze 1 report'
    : ((leftVal % 10 >= 2 && leftVal % 10 <= 4 && (leftVal % 100 < 12 || leftVal % 100 > 14))
        ? `zostały jeszcze ${leftVal} reporty`
        : `zostało jeszcze ${leftVal} reportów`);

  pv.innerHTML = WIDGET_META.map(it => {
    const wc = (c.widgets && c.widgets[it.key]) || {on:true, x:24, y:24, scale:100};
    if(!wc.on) return '';
    const k = (wc.scale || 100) / 100;
    const x = Math.max(0, Math.min(SCR.w - it.w*k, (wc.x || 0) - vx));
    const y = Math.max(0, Math.min(SCR.h - it.h*k, (wc.y || 0) - vy));
    const isNotif = it.key === 'notify';
    const acc = isNotif ? c.nacc : c.acc;
    const bg = isNotif ? c.nbg : c.bg;
    const rad = (it.key === 'w_uid' ? 22 : it.h / 2) * (c.radius ?? 100) / 100;
    const borderCol = acc;
    const soft = `color-mix(in srgb,${acc} 50%,white)`;

    let inner = '', fill = '', justify = 'center';
    if(it.key === 'w_today'){
      inner = `<b style="color:#fff;font-size:14px">Reporty</b><b style="color:${soft};font-size:14px">${todayDone}</b><span style="color:${soft};font-size:12px;font-weight:500">${leftVal > 0 ? leftWord : 'cel osiągnięty!'}</span>`;
    } else if(it.key === 'w_ai'){
      inner = `<span style="width:24px;height:24px;border-radius:50%;background:${acc};display:grid;place-items:center;font-size:11px;font-weight:700">AI</span><b style="color:#fff;font-size:13.5px">Asystent AI</b>`;
    } else if(it.key === 'w_left'){
      inner = `<span style="color:${soft}">${leftVal > 0 ? leftWord : 'Cel zrobiony!'}</span>`;
    } else if(it.key === 'w_prog'){
      justify = 'space-between';
      fill = `<div class="pvfill" style="width:${pctVal}%;background:linear-gradient(90deg,color-mix(in srgb,${acc} 22%,transparent),color-mix(in srgb,${acc} 55%,transparent));border-right:3px solid ${acc}"></div>`;
      inner = `<small>Cel: ${todayDone}/${goalVal}</small><b>${pctVal}%</b>`;
    } else if(it.key === 'w_status'){
      inner = `<span style="width:8px;height:8px;border-radius:50%;background:${S.on?'#43d9a3':'#ff6b5e'}"></span><span>Bindy ${S.on?'ON':'OFF'}</span>`;
    } else if(it.key === 'w_uid'){
      const row = (l,v,h) => `<div style="background:rgba(255,255,255,.07);border-radius:10px;height:${h}px;display:flex;align-items:center;gap:12px;padding:0 12px"><small style="color:${acc};font-weight:700">${l}</small><b>${v}</b></div>`;
      inner = `<div style="width:100%;display:flex;flex-direction:column;gap:4px;margin:0 -4px"><small style="color:${acc};font-weight:700">● ŁAPACZ UID</small>${row('UID','139843',33)}${row('NICK','Aniela Mannelli',24)}</div>`;
    } else if(it.key === 'w_total'){
      inner = `<small>Łącznie:</small><b>${totalDone}</b>`;
    } else if(it.key === 'w_time'){
      const sec = (T && T.seconds) || 0;
      const hh = String(Math.floor(sec/3600)).padStart(2,'0');
      const mm = String(Math.floor((sec%3600)/60)).padStart(2,'0');
      const ss = String(sec%60).padStart(2,'0');
      inner = `<b style="color:#fff;font-size:15px;letter-spacing:.5px">${hh}:${mm}:${ss}</b>`;
    } else if(it.key === 'notify'){
      justify = 'flex-start';
      inner = `<div class="pvnum" style="background:${acc};min-width:46px;height:46px;border-radius:23px">+1</div><div style="line-height:1.25;overflow:hidden"><div>${esc(c.ntext||'Dostałeś report!')}</div><small>Dziś: ${todayDone} / ${goalVal}</small></div>`;
    }

    return `<div class="pvi" data-k="${it.key}" title="${it.label}" style="left:${x*f}px;top:${y*f}px;width:${it.w*k*f}px;height:${it.h*k*f}px">
      <div class="pvbox" style="width:${it.w}px;height:${it.h}px;justify-content:${justify};transform:scale(${k*f});background:linear-gradient(180deg, rgba(255,255,255,.06) 0%, rgba(255,255,255,0) 48%), linear-gradient(90deg, color-mix(in srgb,${acc} 12%, ${bg}), ${bg});box-shadow:inset 0 0 0 1.25px ${borderCol}, 0 6px 18px rgba(0,0,0,.45), 0 0 14px color-mix(in srgb,${acc} 22%, transparent);border-radius:${rad}px;opacity:${Math.max(.35, (c.opacity||235)/255)}">${fill}${inner}</div>
    </div>`;
  }).join('');

  pv.querySelectorAll('.pvi').forEach(el => el.onpointerdown = e => pvDown(e, el));
}

function pvDown(e, el){
  if(e.button !== 0) return;
  e.preventDefault();
  const it = WIDGET_META.find(i => i.key === el.dataset.k);
  const wc = S.hudcfg.widgets[it.key];
  const k = (wc.scale || 100) / 100, f = $('pv').clientWidth / SCR.w;
  const vx = SCR.vx || 0, vy = SCR.vy || 0;
  const ox = Math.max(0, Math.min(SCR.w - it.w*k, (wc.x || 0) - vx));
  const oy = Math.max(0, Math.min(SCR.h - it.h*k, (wc.y || 0) - vy));
  pvDrag = {it, el, k, f, sx:e.clientX, sy:e.clientY, ox, oy};
  el.classList.add('drag');
  el.setPointerCapture(e.pointerId);
  el.onpointermove = pvMove;
  el.onpointerup = el.onpointercancel = pvUp;
}

function pvMove(e){
  const d = pvDrag; if(!d) return;
  const w = d.it.w*d.k, h = d.it.h*d.k;
  const vx = SCR.vx || 0, vy = SCR.vy || 0;
  const x = Math.round(Math.max(0, Math.min(SCR.w - w, d.ox + (e.clientX - d.sx)/d.f)));
  const y = Math.round(Math.max(0, Math.min(SCR.h - h, d.oy + (e.clientY - d.sy)/d.f)));
  d.el.style.left = x*d.f + 'px';
  d.el.style.top = y*d.f + 'px';
  S.hudcfg.widgets[d.it.key].x = x + vx;
  S.hudcfg.widgets[d.it.key].y = y + vy;
  live({widgets: {[d.it.key]: {x: x + vx, y: y + vy}}});
}

function pvUp(){
  if(!pvDrag) return;
  pvDrag.el.classList.remove('drag');
  pvDrag = null;
  save();
}

addEventListener('resize', () => { if(page==='set') renderPreview(); });

async function goHome(){
  if($('vines')) $('vines').innerHTML = '';
  screenEditActive = false;
  pywebview.api.hud_edit(false);
  page = 'home';
  $('home').classList.remove('hidden');
  $('app').classList.remove('show');
  try{ pywebview.api.panel_view(false,0); }catch(e){}
  updateStatus();
  requestAnimationFrame(() => { redrawLinks(); applyCam(); });
}

async function go(p){
  if(p !== 'set'){
    screenEditActive = false;
    pywebview.api.hud_edit(false);
  }
  if(p === 'set' && page !== 'set') Object.keys(openAcc).forEach(k => openAcc[k] = false);
  page = p; cur = 0; $('q').value = ''; vineNew = true; editing = false; gQuery = ''; gFilter = 'all';
 
  $('home').classList.add('hidden');
  $('app').classList.add('show');
  T = await pywebview.api.stats();
  await showPanel(p==='admin');
  draw();
}

async function save(){
  navMini();
  if(S.uid){ const u = await pywebview.api.uid_cfg(); Object.assign(S.uid, {dx:u.dx||0, dy:u.dy||0, r:u.r||170}); }
  await pywebview.api.save(S);
  $('toast').classList.add('show');
  clearTimeout(timer);
  timer = setTimeout(() => $('toast').classList.remove('show'), 1100);
  updateStatus();
}

function navMini(){
  $('nav-mini').innerHTML = PAGES.filter(p => p.id !== 'wear').map(p =>
    `<div class="nav-mini ${(p.id===page || (p.id==='kb' && page==='wear'))?'sel':''}" onclick="go('${p.id}')">${p.label}</div>`
  ).join('');
  const curP = PAGES.find(x => x.id===page);
  $('top-title').textContent = curP ? curP.label : '';
}

function list(){
  if(['set','admin','wear','ai'].includes(page)) return;
  const q = ($('q').value||'').toLowerCase();
  const top = $('list').scrollTop;
  $('list').innerHTML = arr().map((b,i) => {
    const hay = (name(b)+' '+(page==='kb'?b.text:(b.t||[]).join(' '))).toLowerCase();
    if(!hay.includes(q)) return '';
    const seqBadge = (b.seq && b.t && b.t.length > 1) ? `<span class="badge-seq">SEQ</span>` : '';
    return `<div class="item ${i===cur?'sel':''}" onclick="cur=${i};draw()">
      <div class="ico2">${esc((name(b).replace(/^\W+/,'')[0]||'?').toUpperCase())}</div>
      <div style="min-width:0;flex:1"><b>${esc(name(b))}${seqBadge}</b><small>${esc(sub(b))}</small></div></div>`;
  }).join('');
  $('list').scrollTop = top;
  vinesLater();
}

/* ===== ŻYWE PNĄCZA: jedna gałąź na panel, wyrasta od dołu i oplata elementy ===== */
let vineT0 = 0, vineRaf = 0, vineSig = '', vineKey = '';
const vineSeen = new Set();
const viewKey = () => page + (isGrid() ? ':siatka' : ':edycja');
function vines(restart){
  let svg = $('vines');
  if(!svg){
    document.body.insertAdjacentHTML('beforeend', '<svg id="vines" aria-hidden="true"></svg>');
    svg = $('vines');
  }
  if(!document.body.classList.contains('vines') || !$('app').classList.contains('show')){ svg.innerHTML = ''; vineSig = ''; return; }
  const sig = viewKey() + S.theme.acc + [...document.querySelectorAll('#side,#side button,#q,#list .item,#main,#main>.card,#main>.acc-card>.acc-head,.gtitle,.gc.sel,.gnew')]
    .map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round).join(); }).join('|');
  if(sig === vineSig && svg.childElementCount) return;
  vineSig = sig;
  // wzrost tylko przy pierwszym wejściu w dany widok, potem liany stoją
  if(!vineSeen.has(viewKey())){ vineSeen.add(viewKey()); vineT0 = performance.now(); }
  else if(viewKey() !== vineKey) vineT0 = -1e6;
  vineKey = viewKey();
  const past = (performance.now() - vineT0) / 1000;
  svg.classList.toggle('still', past > 4);
  const NS = 'http://www.w3.org/2000/svg';
  svg.innerHTML = '';

  // gałązka rysowana z opóźnieniem + listki w miejscach, do których właśnie dorosła
  function grow(g, d, width, delay, dur, leaves){
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', d); p.setAttribute('pathLength', '1'); p.setAttribute('class', 'v');
    p.style.cssText = `stroke-width:${width};animation-delay:${delay - past}s;animation-duration:${dur}s`;
    g.appendChild(p);
    const len = p.getTotalLength();
    (leaves || []).forEach(([at, side, size]) => {
      const a = p.getPointAtLength(len * at), b = p.getPointAtLength(Math.min(len, len * at + 3));
      const ang = Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI + side * 45 + 40;
      const w = document.createElementNS(NS, 'g');
      w.setAttribute('transform', `translate(${a.x} ${a.y}) rotate(${ang}) scale(${size})`);
      w.innerHTML = `<g class="lf" style="animation-delay:${delay + dur * at - past}s"><path d="M0 0 C1 -9 7 -13 15 -13 C14 -5 9 0 0 0Z"/></g>`;
      g.appendChild(w);
    });
  }

  function vine(box, targets, x, start){
    let R = box.getBoundingClientRect();
    if(box.id === 'side'){ const top = $('head').getBoundingClientRect().bottom + 4; R = {left:R.left, top, width:R.width, height:R.bottom - top, bottom:R.bottom}; }
    if(!R.width || !R.height) return;
    const id = 'vc-' + box.id;
    const g = document.createElementNS(NS, 'g');
    g.setAttribute('clip-path', `url(#${id})`);
    svg.insertAdjacentHTML('beforeend', `<clipPath id="${id}"><rect x="${R.left}" y="${R.top}" width="${R.width}" height="${R.height}"/></clipPath>`);
    svg.appendChild(g);
    const rects = targets.map(el => { const r = el.getBoundingClientRect(); return {el, left:r.left, top:r.top, bottom:r.bottom, width:r.width, height:r.height}; })
      .filter(r => {
        if(!r.el.classList.contains('item')) return r.height && r.bottom > R.top && r.top < R.bottom;
        const l = $('list').getBoundingClientRect(), mid = r.top + r.height / 2;
        r.cut = r.top - 2 < l.top || r.bottom + 2 > l.bottom;
        return mid > l.top + 4 && mid < l.bottom - 4;
      })
      .sort((a, b) => b.top - a.top);
    const X = R.left + x;
    const rnd = n => { const v = Math.sin(n * 127.1 + x) * 43758.5453; return v - Math.floor(v); };
    // nieregularna, wijąca się nić między dwoma punktami pnia
    const wind = (y0, y1, amp, seed) => {
      const n = Math.max(1, Math.round((y0 - y1) / 34));
      let d = `M${X} ${y0}`, a = y0;
      for(let k = 0; k < n; k++){
        const e = y0 + (y1 - y0) * (k + 1) / n, side = (k + seed) % 2 ? 1 : -1;
        const w = side * amp * (.45 + rnd(seed * 7 + k));
        const ex = k === n - 1 ? X : X + (rnd(seed + k * 3) - .5) * amp * .8;
        d += ` C${X + w} ${a - (a - e) * (.2 + rnd(k + seed) * .25)} ${X + w * .6} ${e + (a - e) * .25} ${ex} ${e}`;
        a = e;
      }
      return d;
    };
    let py = R.bottom + 6, t = start;
    rects.forEach((r, i) => {
      const y = r.top + r.height / 2, h = py - y, seed = i * 5 + 2;
      const dur = Math.max(.15, h / 380), w = Math.max(2, 4 - i * .2);
      grow(g, wind(py, y, 5, seed), w, t, dur, [[.3 + rnd(seed) * .2, -1, .5 + rnd(i) * .35]]);
      grow(g, wind(py, y, 9, seed + 1), w * .36, t + .08, dur, h > 50 ? [[.6, 1, .45]] : []);
      // boczny wąs odstający od pnia
      if(h > 40){
        const my = y + h * (.35 + rnd(seed + 4) * .3);
        grow(g, `M${X} ${my} c-4 -3 -9 -3 -10 -9 c-1 -5 5 -7 6 -2`, 1, t + dur * .6, .4, [[.45, -1, .45]]);
      }
      t += dur;
      const L = r.left - .5, T = r.top - .5, B = r.bottom + .5, W = r.width;
      const k = Math.max(4, Math.min(parseFloat(getComputedStyle(r.el).borderTopLeftRadius) || 12, r.height / 2));
      // łodyga: lekko wygięta, styka się ze ścianką bloczka
      grow(g, `M${X} ${y + 14} C${X + 4} ${y - 2} ${X + (L - X) * .55} ${y + 7} ${L} ${y}`, 2.1, t - .1, .3);
      const full = !r.cut && (!r.el.classList.contains('item') || r.el.classList.contains('sel'));
      // pędy idą dokładnie po krawędzi (z zaokrągleniem) bloczka
      const down = full ? Math.min(W * .34, 100) : 0, up = full ? Math.min(W * .18, 55) : 0;
      const lower = `M${L} ${y} L${L} ${B - k} A${k} ${k} 0 0 0 ${L + k} ${B}` + (full ? ` L${L + k + down} ${B} c8 0 10 -8 4 -9 c-4 0 -5 4 -1 5` : '');
      const upper = `M${L} ${y} L${L} ${T + k} A${k} ${k} 0 0 1 ${L + k} ${T}` + (full ? ` L${L + k + up} ${T} c7 0 8 7 2 8` : '');
      if(!r.cut){
        grow(g, lower, 1.7, t + .15, full ? .7 : .3, full ? [[.5, 1, .6], [.75, -1, .45]] : [[.9, 1, .4]]);
        grow(g, upper, 1.3, t + .15, full ? .55 : .25, full ? [[.7, -1, .55]] : []);
      }
      py = y;
    });
    grow(g, `M${X} ${py} c-7 -10 6 -16 1 -27 c-3 -8 5 -12 9 -7`, 1.5, t, .45, [[.4, -1, .6], [.75, 1, .4]]);
  }

  if(document.body.classList.contains('gridview')){
    const M = $('main').getBoundingClientRect();
    svg.innerHTML = `<clipPath id="vc-grid"><rect x="${M.left}" y="${M.top}" width="${M.width}" height="${M.height}"/></clipPath>`;
    const g = document.createElementNS(NS, 'g');
    g.setAttribute('clip-path', 'url(#vc-grid)'); svg.appendChild(g);
    // liana w rogu: (x,y) to róg, sx/sy kierunek do wnętrza elementu
    const corner = (x, y, sx, sy, a, b, t) => {
      const P = (u, v) => `${x + sx * u} ${y + sy * v}`;
      grow(g, `M${P(a,0)} C${P(a*.65,-7)} ${P(a*.35,6)} ${P(16,0)} Q${P(0,0)} ${P(0,16)} C${P(-6,b*.35)} ${P(7,b*.65)} ${P(0,b)}`,
        2, t, 1.1, [[.08,1,.8],[.24,-1,.9],[.4,1,.7],[.62,-1,.9],[.78,1,.8],[.94,-1,.7]]);
      grow(g, `M${P(a*.8,-2)} C${P(a*.55,9)} ${P(a*.3,-10)} ${P(8,5)} C${P(-8,18)} ${P(9,b*.5)} ${P(-3,b*.8)}`,
        1, t + .2, 1, [[.15,-1,.55],[.55,1,.5]]);
    };
    const around = (el, t, a, b) => {
      const r = el.getBoundingClientRect();
      corner(r.left, r.top, 1, 1, a, b, t);
      corner(r.right, r.bottom, -1, -1, a, b, t + .25);
    };
    const title = $('main').querySelector('.gtitle'), sel = $('main').querySelector('.gc.sel'), add = $('main').querySelector('.gnew');
    if(title) around(title, 0, 90, 34);
    if(sel) around(sel, .3, 120, 110);
    if(add) around(add, .6, 100, 90);
    return;
  }
  if(getComputedStyle($('side')).display !== 'none'){
    vine($('side'), [...$('side').querySelectorAll('button.pink,#q,#list .item')].filter(e => e.offsetHeight), 18, 0);
  }
  const card = $('main').querySelector(':scope>.card,:scope>.acc-card');
  // pień tuż przy kartach, niezależnie od szerokości okna
  const tx = card ? Math.max(9, card.getBoundingClientRect().left - $('main').getBoundingClientRect().left - 34) : 9;
  vine($('main'), [...$('main').querySelectorAll(':scope>.card,:scope>.acc-card>.acc-head')], tx, .35);
}
function vinesLater(){
  cancelAnimationFrame(vineRaf);
  vineRaf = requestAnimationFrame(() => vines(false));
}
addEventListener('scroll', vinesLater, true);
addEventListener('resize', vinesLater);
addEventListener('click', () => {
  const end = performance.now() + 600;
  (function follow(){ vines(false); if(performance.now() < end) requestAnimationFrame(follow); })();
});

/* ===== WIDOK KART ===== */
let editing = false, gFilter = 'all', gQuery = '', gRows = false;
const isGrid = () => (page==='text' || page==='inst') && !editing;
const GFILTERS = [['all','Wszystkie',()=>true],
  ['rnd','Losowe',b=>!b.seq && (b.t||[]).length>1],
  ['seq','Sekwencyjne',b=>!!b.seq],
  ['one','Szybkie skróty',b=>(b.t||[]).length<2]];
function gridCards(){
  const test = GFILTERS.find(f=>f[0]===gFilter)[2], q = gQuery.toLowerCase();
  return arr().map((b,i) => {
    if(!test(b) || !(name(b)+' '+(b.t||[]).join(' ')).toLowerCase().includes(q)) return '';
    const n = (b.t||[]).length, many = n>1;
    const word = n===1 ? 'wariant' : (n%10>=2 && n%10<=4 && (n%100<12 || n%100>14)) ? 'warianty' : 'wariantów';
    const title = name(b) || 'Brak klawisza';
    return `<div class="gc ${i===cur?'sel':''}" onclick="gEdit(${i})">
      <div class="ghead"><div class="gav">${esc((title.replace(/^\W+/,'')[0]||'?').toUpperCase())}</div>
        <div style="min-width:0"><b>${esc(title)}</b><small>${page==='text'?'W grze: skrót + spacja':'W grze: jeden klawisz'}</small>
        <span class="pill">Tryb: ${b.seq?'Sekwencja':many?'Losuj jeden wariant':'Pojedynczy tekst'}</span></div></div>
      <div class="gtext"><span>Wariant #1:</span> ${esc((b.t||[])[0]||'—')}</div>
      <div class="gfoot"><span class="pill">${n} ${word}</span>
        <button title="Edytuj">✎</button>
        <button title="Usuń" onclick="event.stopPropagation();gDel(${i})">🗑</button></div></div>`;
  }).join('') + `<div class="gc gnew" onclick="gAdd()">+ Dodaj nowy bind</div>`;
}
function gridRefresh(){ $('ggrid').innerHTML = gridCards(); vinesLater(); }
function gridView(){
  const label = (PAGES.find(x=>x.id===page)||{}).label || '';
  $('main').innerHTML = `<div class="gbar"><h1 class="gtitle">${label}</h1>
      <input placeholder="Szukaj…" value="${esc(gQuery)}" oninput="gQuery=this.value;gridRefresh()">
      <button class="pink" onclick="gAdd()">+ Dodaj bind</button>
      <label class="btn">Importuj txt<input type="file" accept=".txt" hidden onchange="imp(this)"></label>
      <button onclick="exportBinds()">Eksportuj</button></div>
    <div class="seg">${GFILTERS.map(([id,l])=>`<button class="${gFilter===id?'on':''}" onclick="gFilter='${id}';draw(true)">${l}${id==='all'?' ('+arr().length+')':''}</button>`).join('')}</div>
    <div class="seg"><button class="${gRows?'':'on'}" onclick="gRows=false;draw(true)">▦ Siatka</button><button class="${gRows?'on':''}" onclick="gRows=true;draw(true)">☰ Lista</button></div>
    <div id="ggrid" class="ggrid ${gRows?'rows':''}">${gridCards()}</div>`;
}
function gEdit(i){ cur = i; editing = true; vineNew = true; draw(); }
function gAdd(){ editing = true; vineNew = true; add(); }
function gDel(i){ if(confirm('Usunąć ten bind?')){ cur = i; del(); } }

function draw(quiet){
  if($('vines') && viewKey() !== vineKey){ $('vines').innerHTML = ''; vineSig = ''; }
  // po wyrysowaniu treści (i animacji wejścia) przelicz pnącza
  setTimeout(() => { vines(vineNew); vineNew = false; }, 320);
  navMini();
  const showSide = !['set','admin','wear','ai','text','inst'].includes(page);
  document.body.classList.toggle('gridview', isGrid());
  $('side').style.display = showSide ? 'grid' : 'none';
  $('main').style.gridColumn = showSide ? '' : '1 / -1';
  $('wearbtn').style.display = page==='kb' ? '' : 'none';
  $('aibtn').style.display = page==='kb' ? '' : 'none';
  $('kbimp').style.display = page==='kb' ? '' : 'none';
  $('kbexp').style.display = page==='kb' ? '' : 'none';
  $('head').textContent = (PAGES.find(x=>x.id===page)||{}).label || '';
  list();

  const m = $('main');
  m.classList.remove('enter');
  if(!quiet){ void m.offsetWidth; m.classList.add('enter'); }

  if(page==='set') return settings();
  if(page==='admin') return admin();
  if(page==='wear') return wearPage();
  if(page==='ai') return aiPage();
  if(isGrid()) return gridView();

  const b = arr()[cur];
  if(page==='stats' && b) return stats(b);
  if(!b){ m.innerHTML = '<p>Pusto. Kliknij „+ Dodaj”.</p>'; return; }

  let h = (page==='text'||page==='inst' ? `<button class="gback" onclick="editing=false;vineNew=true;draw()">← Wszystkie bindy</button>` : '') + `<div class="ehead"><div><h4>${$('head').textContent.toUpperCase()}</h4><h1 id="title">${esc(name(b))}</h1></div><button onclick="del()">Usuń</button></div>`;
  if(page==='text') h += `<p>W grze: skrót + spacja.</p><div class="card row">
    <div style="width:110px"><label>Prefiks</label><input value="${esc(b.p)}" oninput="set('p',this.value.replace(/\\s/g,''))"></div>
    <div style="flex:1"><label>Polecenie</label><input value="${esc(b.c)}" oninput="set('c',this.value.replace(/\\s/g,''))"></div></div>` + steps(b);
  if(page==='inst') h += `<p>Kliknij pole i wciśnij klawisz.</p><h4>KLAWISZ</h4><div class="card"><label>Wyzwalacz</label>
    <button id="key" onclick="capture()">${b.k || 'Ustaw klawisz'}</button>
    <p><label>Dowolny klawisz lub przycisk myszy (oprócz T, F5, F6). Litery nie działają przy otwartym czacie.</label></p>
    <label><input type="checkbox" ${b.enter?'checked':''} onchange="set('enter',this.checked)"> Wyślij od razu (Enter)</label></div>` + steps(b);
  if(page==='kb') h += `<div class="card"><label>Tytuł</label><input value="${esc(b.title)}" oninput="set('title',this.value)">
    <p><label>Treść (automatycznie przekazywana jako wiedza dla Asystenta AI)</label><textarea rows="14" oninput="set('text',this.value)">${esc(b.text)}</textarea></p></div>`;
  m.innerHTML = h;
}

/* ===== STRONA ASYSTENTA AI (TEKST + ZDJĘCIA) ===== */
function renderAiPendingImg(){
  const bar = $('ai-attach-bar');
  const prev = $('ai-att-prev');
  if(!bar || !prev) return;
  if(aiPendingImg){
    prev.src = aiPendingImg;
    bar.classList.add('show');
  } else {
    prev.src = '';
    bar.classList.remove('show');
  }
}

function clearAiPendingImg(){
  aiPendingImg = '';
  const inp = $('ai-file-inp');
  if(inp) inp.value = '';
  renderAiPendingImg();
}

function onAiFilePick(el){
  const f = el.files && el.files[0];
  if(!f) return;
  const r = new FileReader();
  r.onload = () => { aiPendingImg = r.result; renderAiPendingImg(); };
  r.readAsDataURL(f);
}

function renderAiChat(){
  const feed = $('ai-feed');
  if(!feed) return;
  if(!aiChat.length){
    feed.innerHTML = `<div style="margin:auto;text-align:center;color:var(--mute);max-width:460px">
      <div style="font-size:28px;margin-bottom:6px;color:var(--acc)">✦</div>
      <b>Asystent AI Majestic RP</b>
      <p style="font-size:12.5px">Zadaj pytanie o sytuację z gry, wklej zrzut ekranu (<b>Ctrl+V</b>) lub wybierz zdjęcie. Wszystko, co wpiszesz w zakładce <b>Baza wiedzy</b>, jest automatycznie brane pod uwagę.</p>
    </div>`;
    return;
  }
  feed.innerHTML = aiChat.map(m => {
    const imgTag = m.img ? `<img class="att-img" src="${m.img}" alt="Załącznik">` : '';
    if(m.role === 'user') return `<div class="msg user">${imgTag}${esc(m.text)}</div>`;
    const cmdsHtml = (m.commands && m.commands.length)
      ? `<div class="msg-cmds">${m.commands.map(c => `
          <div class="cmd-pill">
            <code>${esc(c)}</code>
            <button class="btn-sm" onclick="copyAiCmd(this, ${JSON.stringify(c)})">Kopiuj</button>
            <button class="btn-sm pink" onclick="pywebview.api.ai_paste_game(${JSON.stringify(c)})">Wklej do gry</button>
          </div>`).join('')}</div>`
      : '';
    return `<div class="msg bot ${m.err?'err':''}">${imgTag}${esc(m.text)}${cmdsHtml}</div>`;
  }).join('');
  feed.scrollTop = feed.scrollHeight;
}

async function copyAiCmd(btn, cmd){
  await pywebview.api.uid_copy(cmd);
  const old = btn.textContent;
  btn.textContent = '✓ Skopiowano';
  setTimeout(() => btn.textContent = old, 1200);
}

async function sendAiMsg(){
  const inp = $('ai-inp');
  const btn = $('ai-send');
  const txt = ((inp && inp.value) || '').trim();
  const imgToSend = aiPendingImg;
  if((!txt && !imgToSend) || (btn && btn.disabled)) return;
  if(inp) inp.value = '';
  clearAiPendingImg();
  aiChat.push({role:'user', text: txt || '(Załączone zdjęcie)', img: imgToSend});
  renderAiChat();
  if(btn){ btn.disabled = true; btn.textContent = 'Myślę…'; }
  try{
    const res = await pywebview.api.ai_ask(txt, imgToSend);
    if(res.ok){
      aiChat.push({role:'bot', text:res.text, commands:res.commands||[]});
    } else {
      aiChat.push({role:'bot', text:res.error, err:true});
    }
  } finally {
    if(btn){ btn.disabled = false; btn.textContent = 'Wyślij'; }
    renderAiChat();
  }
}

function aiPage(){
  const kbCount = (S.kb || []).filter(x => (x.text||'').trim()).length;
  $('main').innerHTML = `
    <div class="ai-wrap">
      <div class="row" style="justify-content:space-between">
        <div>
          <button class="btn-sm" onclick="go('kb')" style="margin-bottom:6px">← Baza wiedzy</button>
          <h4 style="margin:0">BAZA WIEDZY · ASYSTENT AI</h4>
          <h1 style="margin:2px 0 0">Czat regulaminowy</h1>
        </div>
        <div class="row">
          <small style="color:var(--mute)">Notatki w Bazie wiedzy: <b style="color:var(--text)">${kbCount}</b></small>
          <button class="btn-sm" onclick="go('kb')">Edytuj Bazę wiedzy</button>
          <button class="btn-sm" onclick="pywebview.api.open_ai_popup()">Otwórz okno nad grą</button>
          <button class="btn-sm" onclick="aiChat=[];renderAiChat()">Wyczyść czat</button>
        </div>
      </div>
      <div class="ai-feed" id="ai-feed"></div>
      <div class="ai-attach-bar ${aiPendingImg?'show':''}" id="ai-attach-bar">
        <img id="ai-att-prev" src="${aiPendingImg||''}">
        <span style="flex:1;font-size:12.5px">Załączone zdjęcie zostanie wysłane razem z pytaniem</span>
        <button class="btn-sm" onclick="clearAiPendingImg()">Usuń zdjęcie</button>
      </div>
      <div class="ai-bar">
        <input id="ai-inp" placeholder="Np. Gracz wylogował się podczas kajdanek, ile jaila? (możesz też wkleić zdjęcie Ctrl+V)" onkeydown="if(event.key==='Enter')sendAiMsg()">
        <label class="btn" style="padding:10px 14px" title="Dodaj zdjęcie">📷<input id="ai-file-inp" type="file" accept="image/*" hidden onchange="onAiFilePick(this)"></label>
        <button class="pink" id="ai-send" onclick="sendAiMsg()">Wyślij</button>
      </div>
    </div>
  `;
  renderAiChat();
  pywebview.api.has_ai_key().then(has => {
    if(!has && !aiChat.length){
      aiChat.push({
        role:'bot',
        err:true,
        text:'Nie ustawiono jeszcze klucza API Gemini. Wejdź w Ustawienia -> Asystent AI (Gemini API) i wklej klucz z Google AI Studio.'
      });
      renderAiChat();
    }
  });
}

document.addEventListener('paste', e => {
  if(page !== 'ai') return;
  const items = (e.clipboardData && e.clipboardData.items) || [];
  for(const it of items){
    if(it.type && it.type.startsWith('image/')){
      const f = it.getAsFile();
      if(f){
        const r = new FileReader();
        r.onload = () => { aiPendingImg = r.result; renderAiPendingImg(); };
        r.readAsDataURL(f);
        e.preventDefault();
        break;
      }
    }
  }
});

function moveStep(idx, dir){
  const listArr = arr()[cur].t;
  const target = idx + dir;
  if(target < 0 || target >= listArr.length) return;
  [listArr[idx], listArr[target]] = [listArr[target], listArr[idx]];
  save();
  draw();
}

function steps(b){
  const isSeq = !!b.seq;
  const delayVal = b.delay ?? 700;
  const modeCard = `
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <label>Tryb działania wielu kroków</label>
          <select style="margin-top:4px;min-width:240px" onchange="arr()[cur].seq=(this.value==='seq');save();draw()">
            <option value="rand" ${!isSeq?'selected':''}>Losuj jeden wariant</option>
            <option value="seq" ${isSeq?'selected':''}>Wyślij po kolei (sekwencja kroków)</option>
          </select>
        </div>
        ${isSeq ? `
        <div style="width:190px">
          <label>Opóźnienie między krokami (ms)</label>
          <input type="number" min="100" max="10000" step="50" style="margin-top:4px" value="${delayVal}" onchange="arr()[cur].delay=Math.max(100,+this.value||700);save()">
        </div>` : ''}
      </div>
      <p style="margin:8px 0 0"><small style="color:var(--mute)">
        ${isSeq
          ? 'Wszystkie kroki zostaną wysłane jeden po drugim (każdy automatycznie otworzy czat i wyśle Enter).'
          : 'Przy kilku wpisach program wylosuje i wyśle tylko jeden z nich.'}
      </small></p>
    </div>`;

  const itemsHtml = b.t.map((t,i) => `<div class="card"><div class="row" style="justify-content:space-between;margin-bottom:8px">
    <span style="font-size:12px;color:var(--mute);font-weight:600">${isSeq ? `Krok ${i+1}` : `Wariant #${i+1}`}</span>
    <div class="row" style="gap:6px">
      ${i > 0 ? `<button class="btn-sm" title="Przesuń wyżej" onclick="moveStep(${i},-1)">↑</button>` : ''}
      ${i < b.t.length - 1 ? `<button class="btn-sm" title="Przesuń niżej" onclick="moveStep(${i},1)">↓</button>` : ''}
      ${b.t.length > 1 ? `<button class="btn-sm" title="Usuń krok" onclick="arr()[cur].t.splice(${i},1);save();draw()">✕</button>` : ''}
    </div></div>
    <textarea rows="2" placeholder="${isSeq ? 'Wpisz komendę lub tekst dla tego kroku…' : 'Wpisz tekst odpowiedzi…'}" oninput="arr()[cur].t[${i}]=this.value.replace(/\\n/g,' ');list();save()">${esc(t)}</textarea></div>`).join('');

  return `<h4>KROKI / WARIANTY</h4>` + modeCard + itemsHtml
    + `<button class="pink" onclick="arr()[cur].t.push('');save();draw()">+ Dodaj krok</button>`;
}

let grabbing = false;
async function grabKey(btn){
  if(grabbing) return '';
  grabbing = true; btn.textContent = 'Naciśnij dowolny klawisz… (Esc anuluje)';
  const k = await pywebview.api.grab_key();
  grabbing = false; return k;
}
async function capture(){
  const bind = S.instant[cur], k = await grabKey($('key'));
  if(k && S.instant.some(b => b!==bind && b.k===k)) alert('Ten klawisz jest już zajęty.');
  else if(k){ bind.k=k; save(); }
  draw();
}
async function grabUid(btn){
  const k = await grabKey(btn);
  if(k){ S.uid.key=k; save(); }
  btn.textContent = S.uid.key;
}

const log = c => (T && T.log[c.id]) || [];
const ago = t => { const a=new Date(), d=new Date(t*1000); a.setHours(0,0,0,0); d.setHours(0,0,0,0); return Math.round((a-d)/864e5); };
const count = (c,from,to) => log(c).filter(t => ago(t)>=from && ago(t)<=to).length;
const tile = (title,big,note) => `<div class="card" style="flex:1"><label>${title}</label><h1 style="margin:6px 0;font-size:26px">${big}</h1><label>${note}</label></div>`;
const pct = (a,b) => b ? `<span style="color:${a<b?'var(--bad)':'var(--good)'}">${a<b?'':'+'}${Math.round((a-b)/b*100)}%</span>` : '';
const bar = (v,max) => `<div class="track"><i style="width:${max?Math.min(100,v/max*100):0}%"></i></div>`;
const chart = (vals,labels) => `<div class="chart">${vals.map((v,i)=>`<div title="${labels[i]}: ${v}"><i style="height:${v/Math.max(1,...vals)*100}%"></i><small>${labels[i]}</small></div>`).join('')}</div>`;
const act = async (id,what,ts) => { T = await pywebview.api.change(id,what,ts||0); draw(true); };

function stats(c){
  const now = count(c,0,per-1), prev = count(c,per,2*per-1), list = log(c).filter(t => ago(t)<per);
  const hours = Array(24).fill(0), week = Array(7).fill(0);
  list.forEach(t => { const d=new Date(t*1000); hours[d.getHours()]++; week[(d.getDay()+6)%7]++; });
  const days = new Set(log(c).map(ago)); let streak=0; while(days.has(streak)) streak++;
  const sum = (a,b) => hours.slice(a,b).reduce((x,y)=>x+y,0);
  const parts = [['Noc 22–04',sum(22,24)+sum(0,4)],['Rano 04–10',sum(4,10)],['Dzień 10–16',sum(10,16)],['Wieczór 16–22',sum(16,22)]];
  const id = `'${c.id}'`;
  const top = Object.entries(T.use||{}).sort((a,b)=>b[1]-a[1]).slice(0,5);
  $('main').innerHTML = `<input style="font-size:24px;font-weight:700" value="${esc(c.name)}" onchange="S.counters[cur].name=this.value;save();draw(true)">
  <div class="card"><b>Bindy zaliczające +1</b><p>${c.binds.map((x,i)=>`<button onclick="S.counters[cur].binds.splice(${i},1);save();draw(true)">${esc(x)} ✕</button>`).join(' ')}</p>
  <input placeholder="Skrót (.zm / Numpad3) + Enter" onkeydown="if(event.key=='Enter'&&this.value.trim()){S.counters[cur].binds.push(this.value.trim());save();draw(true)}"></div>
  <p>${[[1,'Dzień'],[7,'Tydzień'],[30,'Miesiąc']].map(([n,l])=>`<button class="${per==n?'pink':''}" onclick="per=${n};draw()">${l}</button>`).join(' ')}</p>
  <div class="row">${tile('W okresie', now, pct(now,prev)+' poprzednio: '+prev)}${tile('Razem', log(c).length, 'od początku')}${tile('Średnio / dzień', (now/per).toFixed(1), 'Seria '+streak+' dni')}</div>
  <div class="card"><b>Rozkład godzin</b>${chart(hours, hours.map((_,i)=>i))}</div>
  <div class="card"><b>Pory dnia</b>${parts.map(([l,v])=>`<p>${l}: <b>${v}</b></p>${bar(v,now)}`).join('')}</div>
  <div class="card"><b>Dni tygodnia</b>${chart(week,['Pn','Wt','Śr','Cz','Pt','So','Nd'])}</div>
  <p><button onclick="act(${id},'add')">+1</button> <button onclick="act(${id},'sub')">−1</button>
  <button onclick="act(${id},'today')">Wyczyść dziś</button>
  <button onclick="confirm('Wyzerować historię?')&&act(${id},'all')">Wyzeruj</button>
  <button onclick="confirm('Usunąć licznik?')&&del()">Usuń licznik</button></p>
  <div class="card"><b>Najczęściej używane</b>${top.map(([k,v])=>`<p>${esc(k)} <label>× ${v}</label></p>${bar(v,top[0][1])}`).join('')||'<p><label>Brak danych.</label></p>'}</div>
  <div class="card"><b>Historia</b>${list.slice(-30).reverse().map(t=>`<p class="row" style="justify-content:space-between">${new Date(t*1000).toLocaleString('pl-PL')}<button onclick="act(${id},'del',${t})">✕</button></p>`).join('')||'<p><label>Brak wpisów.</label></p>'}</div>`;
}

const DEF = {acc:'#e8b454', bg:'#0e0a16', panel:'#1b1228', dim:40, op:75};
const PRESETS = {
  'Złote liany': ['#e8b454','#0e0a16','#1b1228'],
  Gałęzie:      ['#bcaef5','#09090e','#15141c'],
  Royal:        ['#e8b84a','#0a0612','#191028'],
  Night:        ['#8b5cf6','#05040d','#110e22'],
  Aurora:       ['#34f5c5','#050d14','#0c1b27'],
  Sakura:       ['#ff8fc7','#140a12','#261420'],
  Lawa:         ['#ff5a1f','#0d0504','#1f0d09'],
  Lód:          ['#67e8f9','#050b12','#0d1a27'],
  Toksyk:       ['#a3e635','#080c04','#141c0c'],
  Wino:         ['#e11d63','#10040a','#220b16'],
  Malina:       ['#ff2d6a','#07060c','#14121c'],
  Cyberpunk:    ['#ff2a85','#080510','#140d24'],
  Fiolet:       ['#9b7bff','#0b0a12','#16141f'],
  Ametyst:      ['#c084fc','#0c0714','#181026'],
  Ocean:        ['#22b8cf','#07131a','#0f222c'],
  Błękit:       ['#3b82f6','#070d19','#0e182b'],
  Turkus:       ['#14b8a6','#061413','#0d2422'],
  Las:          ['#37c871','#08120c','#122119'],
  Szmaragd:     ['#10b981','#06130e','#0e221a'],
  Złoto:        ['#e8a317','#0f0c07','#1e1910'],
  Bursztyn:     ['#f97316','#120a05','#22130b'],
  Krew:         ['#ef4444','#110606','#210d0d'],
  Róż:          ['#f472b6','#12080e','#22101b'],
  Mięta:        ['#2dd4bf','#071413','#102422'],
  Grafit:       ['#94a3b8','#090b0e','#14181f'],
  Śnieg:        ['#e2e8f0','#0a0b0e','#16181e'],
};

function paintHud(acc, bg){
  const p = {acc, bg, nacc:acc, nbg:bg};
  Object.assign(S.hudcfg, p); live(p); renderPreview();
}
function syncHud(){ S.hudcfg.sync = true; paintHud(S.theme.acc, S.theme.panel); }

function theme(){
  const t = S.theme || DEF;
  const r = document.documentElement.style;
  r.setProperty('--acc', t.acc);
  r.setProperty('--bg', t.bg);
  r.setProperty('--panel-solid', t.panel);
  r.setProperty('--panel', BG ? `color-mix(in srgb, ${t.panel} ${t.op ?? 75}%, transparent)` : t.panel);
  r.setProperty('--line', `color-mix(in srgb, ${t.acc} 22%, color-mix(in srgb, ${t.panel} 70%, #ffffff 15%))`);
  document.body.classList.toggle('hasbg', !!BG);
  document.body.classList.toggle('vines', t.vines !== false);
  vinesLater();
  document.body.classList.toggle('silver', t.acc.toLowerCase() === '#bcaef5');
  $('bg').style.backgroundImage = BG ? `linear-gradient(rgba(0,0,0,${(t.dim||40)/100}),rgba(0,0,0,${(t.dim||40)/100})),url("${BG}")` : '';
}
function preset(n){ const [acc,bg,panel]=PRESETS[n]; Object.assign(S.theme,{acc,bg,panel}); theme(); syncHud(); save(); draw(true); }
function upload(el){
  const f = el.files[0]; if(!f) return;
  if(f.size>15e6) return alert('Maks. 15 MB');
  const r = new FileReader();
  r.onload = () => { BG=r.result; pywebview.api.set_bg(BG); theme(); };
  r.readAsDataURL(f);
}

function toggleAcc(id){
  openAcc[id] = !openAcc[id];
  const card = $('acc-' + id);
  if(card){
    card.classList.toggle('open', openAcc[id]);
    if(id === 'hud' && !openAcc[id] && screenEditActive) toggleScreenEdit();
    if(id === 'hud' && openAcc[id]){
      setTimeout(() => renderPreview(), 380);
    }
  }
}

function accSection(id, iconKey, title, subtitle, innerHtml){
  const isOpen = !!openAcc[id];
  return `
  <div class="acc-card ${isOpen?'open':''}" id="acc-${id}">
    <div class="acc-head" onclick="toggleAcc('${id}')">
      <div class="acc-ico">${svgIcon(iconKey)}</div>
      <div class="acc-title">
        <b>${title}</b>
        <small>${subtitle}</small>
      </div>
      <div class="acc-chev">${svgIcon('chev')}</div>
    </div>
    <div class="acc-body">
      <div class="acc-inner">
        <div class="acc-pad">
          ${innerHtml}
        </div>
      </div>
    </div>
  </div>`;
}

function uidSection(){
  const c = S.uid = Object.assign({on:true, key:'MouseX1', auto:'none', tess:''}, S.uid || {});
  pywebview.api.uid_status().then(v => { if($('uid-st')) $('uid-st').textContent = v; });
  pywebview.api.uid_history().then(items => { if($('uid-hist')) $('uid-hist').innerHTML =
    items.map(h => `<div class="w-row"><span>${esc(h.nick)} <label>${esc(h.time)}</label></span>
      <span class="row"><button class="btn-sm" data-v="${esc(h.uid)}" onclick="pywebview.api.uid_copy(this.dataset.v)">UID ${esc(h.uid)}</button>
      <button class="btn-sm" data-v="${esc(h.nick)}" onclick="pywebview.api.uid_copy(this.dataset.v)">Nick</button></span></div>`).join('')
    || '<label>Brak skanów.</label>'; });
  const opt = (v,l,cur) => `<option value="${v}" ${v===cur?'selected':''}>${l}</option>`;
  return `<p class="row" style="justify-content:space-between"><span>Łapacz włączony</span><input type="checkbox" ${c.on?'checked':''} onchange="S.uid.on=this.checked;save()"></p>
    <p><label>Status: <b id="uid-st">…</b></label></p>
    <p><label>Klawisz (przytrzymaj, wyceluj, puść)</label><button style="display:block;width:100%;margin-top:6px;border-style:dashed;font-weight:700" onclick="grabUid(this)">${esc(c.key)}</button></p>
    <p><label>Kopiuj automatycznie po pewnym odczycie</label><select onchange="S.uid.auto=this.value;save()">${opt('none','Nie, wybieram sam',c.auto)}${opt('uid','UID',c.auto)}${opt('nick','Nick',c.auto)}</select></p>
    <p><button class="pink" onclick="pywebview.api.uid_edit()">Ustaw pole na ekranie</button></p>
    <p><label>Ścieżka do tesseract.exe (tylko gdy nie wykrywa)</label><input value="${esc(c.tess)}" onchange="S.uid.tess=this.value.trim();save()"></p>
    <div class="sub-sep">Ostatnie skany</div><div id="uid-hist"></div>`;
}

async function saveAiKeyUi(){
  const inp = $('ai-key-inp');
  const st = $('ai-key-st');
  const val = (inp.value || '').trim();
  if(!val) return alert('Wklej klucz API z Google AI Studio.');
  await pywebview.api.set_ai_key(val);
  inp.value = '';
  st.innerHTML = '<span style="color:var(--good)">✓ Klucz zapisany i zaszyfrowany</span>';
}

/* ===== AKTUALIZACJE ===== */
let UPD = null, updBusy = false;

function updHtml(){
  let status = 'Kliknij „Sprawdź”, aby poszukać nowej wersji.';
  if(updBusy) status = 'Proszę czekać…';
  else if(UPD && UPD.installed) status = `<span style="color:var(--good)">✓ Zainstalowano ${esc(UPD.installed)}. Restartuję…</span>`;
  else if(UPD && UPD.error) status = `<span style="color:var(--bad)">${esc(UPD.error)}</span>`;
  else if(UPD && UPD.newer) status = `Dostępna wersja <b>${esc(UPD.latest)}</b>`;
  else if(UPD) status = '<span style="color:var(--good)">✓ Masz najnowszą wersję</span>';
  const off = updBusy || (UPD && UPD.installed) ? 'disabled' : '';
  return `<p>${UPD ? 'Twoja wersja: <b>' + esc(UPD.current) + '</b><br>' : ''}${status}</p>
    ${UPD && UPD.newer && UPD.notes ? `<p style="white-space:pre-wrap;color:var(--mute)">${esc(UPD.notes)}</p>` : ''}
    <p class="row"><button ${off} onclick="checkUpdate()">Sprawdź</button>
    ${UPD && UPD.newer ? `<button class="pink" ${off} onclick="installUpdate()">Zainstaluj i uruchom ponownie</button>` : ''}</p>`;
}

function updRender(){
  if($('upd-box')) $('upd-box').innerHTML = updHtml();
  $('upd-pill').style.display = UPD && UPD.newer && !UPD.installed ? '' : 'none';
}

async function checkUpdate(){
  if(updBusy) return;
  updBusy = true; updRender();
  try{ UPD = await pywebview.api.update_check(); }
  finally{ updBusy = false; updRender(); }
}

async function installUpdate(){
  if(updBusy) return;
  updBusy = true; updRender();
  try{
    const r = await pywebview.api.update_install();
    if(r.ok) UPD.installed = r.tag; else UPD.error = r.error;
  }
  finally{ updBusy = false; updRender(); }
}

async function openUpdates(){
  await go('set');
  openAcc.upd = true;
  settings();
  setTimeout(() => $('acc-upd').scrollIntoView({behavior:'smooth'}), 100);
}

function settings(){
  pywebview.api.get_email().then(v => { if($('em')) $('em').value=v; });
  pywebview.api.has_ai_key().then(has => {
    if($('ai-key-st')) $('ai-key-st').innerHTML = has
      ? '<span style="color:var(--good)">✓ Klucz API jest zapisany</span>'
      : '<span style="color:var(--bad)">Brak klucza API</span>';
  });
  const t = S.theme || DEF;
  const aiCfg = S.ai = Object.assign({model:'gemini-3.8-flash', prompt:''}, S.ai || {});
  if (!aiCfg.model || aiCfg.model.startsWith('gemini-2.')) {
    aiCfg.model = 'gemini-3.8-flash';
  }
  const sw = (k,l) => `<p class="row" style="justify-content:space-between"><span>${l}</span><input type="checkbox" ${S[k]?'checked':''} onchange="S.${k}=this.checked;save()"></p>`;
  const color = (k,l) => `<div class="color-pick-card"><input type="color" value="${t[k]}" oninput="S.theme.${k}=this.value;this.nextElementSibling.querySelector('small').textContent=this.value.toUpperCase();theme();syncHud()" onchange="save()"><div><b>${l}</b><small>${t[k].toUpperCase()}</small></div></div>`;
  const range = (k,l,min,max) => `<p><label style="display:flex;justify-content:space-between"><span>${l}</span><b style="color:var(--text)">${t[k]}%</b></label><input type="range" min="${min}" max="${max}" value="${t[k]}" oninput="S.theme.${k}=+this.value;this.previousElementSibling.querySelector('b').textContent=this.value+'%';theme()" onchange="save()"></p>`;
  const hr = (k,l,a,b,unit='') => `<p><label style="display:flex;justify-content:space-between"><span>${l}</span><b style="color:var(--text)">${S.hudcfg[k]}${unit}</b></label><input type="range" min="${a}" max="${b}" value="${S.hudcfg[k]}" oninput="this.previousElementSibling.querySelector('b').textContent=this.value+'${unit}';hc('${k}',+this.value)" onchange="save()"></p>`;

  const widgetsRows = WIDGET_META.map(it => {
    const wc = (S.hudcfg.widgets && S.hudcfg.widgets[it.key]) || {on:true, x:24, y:24, scale:100};
    return `<div class="w-row">
      <div class="row" style="gap:8px;min-width:165px">
        <input type="checkbox" ${wc.on?'checked':''} onchange="liveWidget('${it.key}',{on:this.checked});save()">
        <b>${it.label}</b>
      </div>
      <div class="row" style="gap:8px;flex:1;justify-content:flex-end">
        <label style="white-space:nowrap">Skala: <b>${wc.scale||100}%</b></label>
        <input type="range" style="width:120px" min="60" max="180" value="${wc.scale||100}" oninput="this.previousElementSibling.querySelector('b').textContent=this.value+'%';liveWidget('${it.key}',{scale:+this.value})" onchange="save()">
      </div>
    </div>`;
  }).join('');

  const actInner = sw('on','Aktywność bindów (F6)') + sw('gameOnly','Tylko w grze');

  const aiInner = `
    <p><label>Status klucza API: <b id="ai-key-st">…</b></label></p>
    <p><label>Klucz API Gemini (Google AI Studio)</label>
      <input id="ai-key-inp" type="password" placeholder="AIzaSy… (zapisywany szyfrowanym plikiem DPAPI)">
    </p>
    <p class="row">
      <button class="pink" onclick="saveAiKeyUi()">Zapisz klucz API</button>
      <button onclick="pywebview.api.clear_ai_key().then(()=>settings())">Usuń klucz</button>
      <button onclick="go('ai')">Otwórz czat AI →</button>
    </p>
    <p><label>Model Gemini</label>
      <select onchange="S.ai.model=this.value;save()">
        <option value="gemini-3.8-flash" ${aiCfg.model==='gemini-3.8-flash'?'selected':''}>gemini-3.8-flash (domyślny, szybki)</option>
        <option value="gemini-3.5-flash-lite" ${aiCfg.model==='gemini-3.5-flash-lite'?'selected':''}>gemini-3.5-flash-lite (lekki, błyskawiczny)</option>
      </select>
    </p>
    <p><label>Instrukcja systemowa dla asystenta (łączona z Twoją Bazą wiedzy)</label>
      <textarea rows="4" oninput="S.ai.prompt=this.value" onchange="save()">${esc(aiCfg.prompt)}</textarea>
    </p>`;

  const hudInner = `
    ${sw('hud','Pokaż nakładkę na ekranie')}
    <p><label>Dzienny cel reportów</label><input type="number" min="1" value="${S.goal}" onchange="S.goal=Math.max(1,+this.value||30);save();renderPreview()"></p>
    <div class="sub-sep">Podgląd na żywo — przeciągnij widżety myszką</div>
    <div id="pv"></div>
    <p class="row" style="margin-top:10px">
      <button class="${screenEditActive?'pink':''}" id="btn-screen-edit" onclick="toggleScreenEdit()">${screenEditActive?'✓ Zakończ przesuwanie na ekranie':'Przesuwaj bezpośrednio na ekranie'}</button>
      <button onclick="resetPos()">Resetuj pozycje i skalę</button>
    </p>
    <div class="sub-sep">Widżety nakładki (włączanie i skala)</div>
    ${widgetsRows}
    <div class="sub-sep">Wygląd nakładki</div>
    ${hr('opacity','Przezroczystość',50,255,'')}
    ${hr('radius','Zaokrąglenie',0,100,'%')}
    <div class="row">
      <div class="color-pick-card"><input type="color" value="${S.hudcfg.acc}" oninput="hc('acc',this.value);this.nextElementSibling.querySelector('small').textContent=this.value.toUpperCase()" onchange="save()"><div><b>Akcent HUD</b><small>${S.hudcfg.acc.toUpperCase()}</small></div></div>
      <div class="color-pick-card"><input type="color" value="${S.hudcfg.bg}" oninput="hc('bg',this.value);this.nextElementSibling.querySelector('small').textContent=this.value.toUpperCase()" onchange="save()"><div><b>Tło HUD</b><small>${S.hudcfg.bg.toUpperCase()}</small></div></div>
    </div>
    <div class="sub-sep">Powiadomienie o nowym raporcie</div>
    <p class="row" style="justify-content:space-between"><span>Pokaż powiadomienie</span><input type="checkbox" ${S.hudcfg.notify?'checked':''} onchange="hc('notify',this.checked);save()"></p>
    <p class="row" style="justify-content:space-between"><span>Dźwięk powiadomienia</span><input type="checkbox" ${S.hudcfg.nsound?'checked':''} onchange="hc('nsound',this.checked);save()"></p>
    ${hr('ntime','Czas wyświetlania',1,10,'s')}
    <p><label>Tekst powiadomienia</label><input value="${esc(S.hudcfg.ntext)}" oninput="hc('ntext',this.value)" onchange="save()"></p>
    <div class="row">
      <div class="color-pick-card"><input type="color" value="${S.hudcfg.nacc}" oninput="hc('nacc',this.value);this.nextElementSibling.querySelector('small').textContent=this.value.toUpperCase()" onchange="save()"><div><b>Akcent powiadomienia</b><small>${S.hudcfg.nacc.toUpperCase()}</small></div></div>
      <div class="color-pick-card"><input type="color" value="${S.hudcfg.nbg}" oninput="hc('nbg',this.value);this.nextElementSibling.querySelector('small').textContent=this.value.toUpperCase()" onchange="save()"><div><b>Tło powiadomienia</b><small>${S.hudcfg.nbg.toUpperCase()}</small></div></div>
    </div>
    <p style="margin-top:10px"><button class="pink" onclick="pywebview.api.notify_test()">Testuj powiadomienie</button></p>`;

  const adminInner = `
    <p><label>Adres URL</label><input value="${esc(S.panel)}" onchange="S.panel=this.value.trim();save()"></p>
    <p><label>Tryb otwierania</label><select onchange="S.panelMode=this.value;pywebview.api.panel_reset();save()">
      <option value="inside" ${S.panelMode==='inside'?'selected':''}>W oknie bindera</option>
      <option value="window" ${S.panelMode==='window'?'selected':''}>Osobne okno</option></select></p>
    <p><label>E-mail</label><input id="em" autocomplete="username"></p>
    <p><label>Hasło (zostaw puste, by nie zmieniać)</label><input id="pw" type="password" autocomplete="current-password"></p>
    <p class="row"><button class="pink" onclick="setLogin()">Zapisz logowanie</button><button onclick="pywebview.api.clear_login()">Wyczyść</button><button onclick="pywebview.api.panel_reset()">Resetuj panel</button></p>`;

  const swatches = Object.entries(PRESETS).map(([n, [ac, bgc, pnl]]) => {
    const active = t.acc.toLowerCase() === ac.toLowerCase() && t.bg.toLowerCase() === bgc.toLowerCase();
    return `<button class="swatch ${active?'active':''}" style="background:linear-gradient(135deg, ${pnl}, ${bgc});border-color:${active?ac:'color-mix(in srgb, '+ac+' 32%, transparent)'}" onclick="preset('${n}')">
      <span class="swatch-dot" style="background:${ac};color:${ac}"></span>
      <span>${n}</span>
    </button>`;
  }).join('');

  const themeInner = `
    <div class="sub-sep">Gałęzie i liście</div>
    <p><label><input type="checkbox" ${t.vines !== false ? 'checked' : ''} onchange="S.theme.vines=this.checked;theme();save()"> Pokazuj animowane gałęzie (w kolorze motywu)</label></p>
    <label>Gotowe palety motywów</label>
    <div class="swatch-grid">${swatches}</div>
    <div class="sub-sep">Własne kolory</div>
    <div class="row">${color('acc','Akcent')}${color('bg','Tło')}${color('panel','Karty')}</div>
    <div class="sub-sep">Tło i przezroczystość</div>
    <p class="row"><label class="btn">Wybierz obraz<input type="file" accept="image/*" hidden onchange="upload(this)"></label>
      <button onclick="BG='';pywebview.api.set_bg('');theme()">Usuń tło</button></p>
    ${range('dim','Przyciemnienie tła',0,90)}${range('op','Przezroczystość kart',20,100)}
    <p><button onclick="Object.assign(S.theme,DEF);BG='';pywebview.api.set_bg('');theme();syncHud();save();draw()">Przywróć domyślne</button></p>`;

  $('main').innerHTML = `<h4>USTAWIENIA</h4><h1>Ustawienia</h1>` +
    accSection('act', 'bolt', 'Aktywność', 'Włączanie bindów oraz tryb pracy wyłącznie w grze', actInner) +
    accSection('ai', 'spark', 'Asystent AI (Gemini API)', 'Klucz API, wybór modelu i instrukcja systemowa z Bazą wiedzy', aiInner) +
    accSection('hud', 'hud', 'Nakładka (HUD) i powiadomienia', 'Podgląd na żywo, pozycje widżetów, kolory i alerty', hudInner) +
    accSection('admin', 'shield', 'Panel admina', 'Adres URL, tryb okna oraz szyfrowane logowanie DPAPI', adminInner) +
    accSection('uid', 'zap', 'Łapacz UID', 'Rozpoznawanie UID i nicku gracza, skróty oraz historia skanów', uidSection()) +
    accSection('theme', 'palette', 'Motyw i wygląd', 'Gotowe palety, własne kolory, tapeta i przezroczystość', themeInner) +
    accSection('upd', 'gear', 'Aktualizacje', 'Sprawdzanie i instalacja nowych wersji z GitHuba', `<div id="upd-box">${updHtml()}</div>`);

  pywebview.api.screen_info().then(s => { SCR = s; renderPreview(); });
  if(!UPD) checkUpdate();
}

function setLogin(){
  const em = $('em').value.trim(), pw = $('pw').value;
  if(!em) return alert('Podaj e-mail.');
  if(!pw && !confirm('Zapisać sam e-mail bez hasła?')) return;
  pywebview.api.set_login(em, pw);
  $('pw').value = '';
  $('toast').textContent = '✓ Zapisano logowanie';
  $('toast').classList.add('show');
  clearTimeout(timer);
  timer = setTimeout(() => { $('toast').classList.remove('show'); $('toast').textContent = '✓ Zapisano'; }, 1200);
}

function add(){
  const a = arr();
  const item = page==='text' ? {p:'.', c:'nowy', t:[''], seq:false, delay:700}
    : page==='inst' ? {k:'', t:[''], enter:true, seq:false, delay:700}
    : page==='stats' ? {id:'c_'+Date.now(), name:'Nowy licznik', binds:[]}
    : {title:'Nowa notatka', text:''};
  a.push(item); cur = a.length-1; save(); draw();
}

function del(){ arr().splice(cur,1); cur=Math.max(0,cur-1); save(); draw(); }

function set(k,v){
  arr()[cur][k]=v;
  if(k==='p'||k==='c'||k==='title') $('title').textContent = name(arr()[cur]);
  list(); save();
}

function imp(el){
  const f = el.files[0]; if(!f) return;
  const r = new FileReader();
  r.onload = () => {
    let n=0;
    for(const line of r.result.split(/\r?\n/)){
      const m = line.match(/^\s*([.!/#])?([a-zA-Z0-9_-]+)\s*=\s*(.+)$/);
      if(!m) continue;
      const [,p='.',c,t] = m, texts = t.split('|').map(s=>s.trim()).filter(Boolean);
      if(!texts.length) continue;
      const b = S.binds.find(x => x.p===p && x.c===c);
      if(b) b.t = [...new Set([...b.t, ...texts])];
      else S.binds.push({p,c,t:texts,seq:false,delay:700});
      n++;
    }
    save(); draw(); alert(`Zaimportowano ${n} pozycji.`);
  };
  r.readAsText(f); el.value='';
}

function toastMsg(text, ms){
  $('toast').textContent = text;
  $('toast').classList.add('show');
  clearTimeout(timer);
  timer = setTimeout(() => { $('toast').classList.remove('show'); $('toast').textContent = '✓ Zapisano'; }, ms || 1500);
}

async function kbExport(){
  const r = await pywebview.api.kb_export();
  if(r.ok) toastMsg('✓ Wyeksportowano notatek: ' + r.count);
  else if(r.error) alert('Nie udało się wyeksportować: ' + r.error);
}

async function kbImport(){
  const r = await pywebview.api.kb_import();
  if(r.cancelled) return;
  if(!r.ok){ alert('Nie udało się zaimportować: ' + r.error); return; }
  S.kb = (await pywebview.api.load()).kb;
  cur = Math.max(0, Math.min(cur, S.kb.length - 1));
  draw();
  let msg = `Dodano notatek: ${r.added} (z ${r.total} w pliku).`;
  if(r.skipped) msg += `\nPominięto takie same: ${r.skipped}.`;
  if(r.renamed) msg += `\nZ tym samym tytułem, ale inną treścią: ${r.renamed} (dopisano „(import)” do tytułu).`;
  alert(msg);
}

async function exportBinds(){
  const ok = await pywebview.api.export_binds();
  if(ok){
    $('toast').textContent = '✓ Wyeksportowano do pliku';
    $('toast').classList.add('show');
    clearTimeout(timer);
    timer = setTimeout(() => { $('toast').classList.remove('show'); $('toast').textContent = '✓ Zapisano'; }, 1200);
  }
}

async function showPanel(on){
  try{
    if(on){
      if(S.panelMode==='inside') await pywebview.api.open_panel();
      else { await pywebview.api.open_panel(); await pywebview.api.panel_view(false,0); return; }
    }
    await pywebview.api.panel_view(on, on ? $('top').getBoundingClientRect().bottom : 0);
  }catch(e){}
}

/* ===== UBRANIA RZĄDOWE (Majestic Wiki) ===== */
const W_CATS = [
  ['all','Wszystko'],['top','Góra'],['legs','Dół'],['undershirt','Podkoszulki'],['shoes','Obuwie'],
  ['watch','Zegarki'],['mask','Maski'],['decal','Naszywki'],['accessory','Akcesoria'],
  ['head','Nakrycie głowy'],['bag','Plecaki'],['glasses','Okulary'],['ear','Uszy'],['gloves','Rękawice'],['hair','Fryzury'],
];
const W_NAMES = Object.fromEntries(W_CATS);
const W_CDN = 'https://wiki.gta5majestic.com/images/clothesImages/';
let wData = null, wGen = 'm', wCat = 'all', wQuery = '', wDraft = '', wPoll = 0, wItem = null;
const wImgCache = new Map(), wPending = new Map();
let wObs = null;

function wThumb(h){ return h ? `${W_CDN}${h}.webp` : ''; }
function wCmd(it, tex){
  const g = it.g === 'm' ? 'male' : 'female';
  return `/clothes ${g} ${it.c} ${it.i}${tex ? ' ' + tex : ''}`;
}
function wCopy(txt, btn){
  pywebview.api.uid_copy(txt);
  const old = btn.textContent;
  btn.textContent = '✓ Skopiowano';
  setTimeout(() => { if(btn.isConnected) btn.textContent = old; }, 1100);
}
function wImgTag(h){
  if(!h || wImgCache.get(h) === 0) return '<small>brak podglądu</small>';
  const c = wImgCache.get(h);
  return `<img data-h="${h}" alt="" ${c ? `src="${c}"` : ''}>`;
}
function wFetchImg(h){
  if(wImgCache.has(h)) return Promise.resolve(wImgCache.get(h) || '');
  if(wPending.has(h)) return wPending.get(h);
  const p = pywebview.api.clothes_img(h)
    .then(s => { wImgCache.set(h, s || 0); wPending.delete(h); return s || ''; })
    .catch(() => { wPending.delete(h); return ''; });
  wPending.set(h, p);
  return p;
}
function wLoadImgs(){
  const root = $('wear-root'); if(!root) return;
  if(wObs) wObs.disconnect();
  wObs = new IntersectionObserver(es => es.forEach(e => {
    if(!e.isIntersecting) return;
    const img = e.target; wObs.unobserve(img);
    wFetchImg(img.dataset.h).then(src => {
      if(!img.isConnected) return;
      if(src) img.src = src; else img.parentNode.innerHTML = '<small>brak podglądu</small>';
    });
  }), {rootMargin:'300px'});
  root.querySelectorAll('img[data-h]').forEach(img => { if(!img.getAttribute('src')) wObs.observe(img); });
}
function wSearch(){
  wQuery = wDraft.trim(); wItem = null; renderWear();
  const i = $('wq'); if(i){ i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
}
function wClear(){ wDraft = ''; wSearch(); }
function wOpen(idx){ wItem = wFiltered()[idx] || null; renderWear(); }
function wClose(){ wItem = null; renderWear(); }

function wFiltered(){
  if(!wData || !Array.isArray(wData.items)) return [];
  const q = wQuery.trim().toLowerCase();
  return wData.items.filter(it =>
    it.g === wGen &&
    (wCat === 'all' || it.c === wCat) &&
    (!q || it.n.toLowerCase().includes(q) || String(it.i) === q || wCmd(it).toLowerCase().includes(q))
  );
}

function wearPage(){
  $('main').innerHTML = `<div id="wear-root"></div>`;
  renderWear();
  pywebview.api.clothes_get().then(d => { wData = d; renderWear(); });
  pollClothes();
}

function renderWear(){
  const root = $('wear-root'); if(!root) return;
  const items = wData && wData.items || [];
  const st = (wData && wData._st) || {running:false, msg:'', error:''};
  const list = items.length ? wFiltered() : [];
  const upd = wData && wData.updated ? new Date(wData.updated * 1000).toLocaleString('pl-PL') : 'brak';
  const count = c => items.filter(it => it.g === wGen && (c === 'all' || it.c === c)).length;

  const modal = wItem ? `<div class="wmodal" onclick="if(event.target===this)wClose()">
    <div class="wbox">
      <div class="row" style="justify-content:space-between;align-items:flex-start">
        <div><h3 style="margin:0">${esc(wItem.n)}</h3>
          <small style="color:var(--mute)">${W_NAMES[wItem.c]||wItem.c} · ${wItem.g==='m'?'Mężczyzna':'Kobieta'} · ID ${wItem.i}</small></div>
        <button class="btn-sm" onclick="wClose()">✕</button>
      </div>
      <div class="wimg" style="width:200px;height:200px;margin:12px auto 0">${wImgTag(wItem.t)}</div>
      <div class="row" style="margin:12px 0">
        <code style="flex:1;padding:8px 12px;border-radius:10px;background:var(--bg)">${esc(wCmd(wItem))}</code>
        <button class="pink btn-sm" onclick="wCopy(${JSON.stringify(wCmd(wItem))},this)">Kopiuj komendę</button>
      </div>
      ${(wItem.v && wItem.v.length > 1) ? `<label>Warianty tekstur (${wItem.v.length})</label>
        <div class="wvars" style="margin-top:8px">${wItem.v.map(([tex, vname, hash]) => {
          const cmd = wCmd(wItem, tex);
          return `<div class="wv card" style="padding:8px;margin:0">
            <div class="wimg">${wImgTag(hash)}</div>
            <b style="font-size:11.5px">${esc(vname || ('Tekstura ' + tex))}</b>
            <small>ID: ${tex}</small>
            <button class="btn-sm" onclick="wCopy(${JSON.stringify(cmd)},this)">${esc(cmd)}</button>
          </div>`;
        }).join('')}</div>` : ''}
    </div></div>` : '';

  root.innerHTML = `
    <button class="btn-sm" onclick="go('kb')" style="margin-bottom:8px">← Baza wiedzy</button>
    <h4>BAZA WIEDZY</h4>
    <h1 style="margin-top:0">Ubrania rządowe</h1>
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div><b>Dozwolone w strukturach rządowych</b><br>
          <small style="color:var(--mute)">${items.length ? `${items.length} pozycji · aktualizacja: ${upd}` : 'Brak pobranej listy'}</small></div>
        <button class="pink" ${st.running?'disabled':''} onclick="refreshClothes()">${st.running?'Pobieranie…':'Aktualizuj z Wiki'}</button>
      </div>
      ${st.msg ? `<p style="margin:8px 0 0;color:var(--mute);font-size:12.5px">${esc(st.msg)}${st.total?` (${st.done}/${st.total})`:''}</p>` : ''}
      ${st.error ? `<p style="margin:8px 0 0;color:var(--bad);font-size:12.5px">${esc(st.error)}</p>` : ''}
    </div>
    <div class="row" style="margin-bottom:10px">
      <button class="wchip ${wGen==='m'?'sel':''}" onclick="wGen='m';wItem=null;renderWear()">Mężczyzna</button>
      <button class="wchip ${wGen==='f'?'sel':''}" onclick="wGen='f';wItem=null;renderWear()">Kobieta</button>
      <input id="wq" style="flex:1;min-width:200px" placeholder="Wpisz i naciśnij Enter…" value="${esc(wDraft)}" oninput="wDraft=this.value" onkeydown="if(event.key==='Enter')wSearch()">
      <button class="pink btn-sm" onclick="wSearch()">Szukaj</button>
      ${wQuery ? `<button class="btn-sm" onclick="wClear()">✕ ${esc(wQuery)}</button>` : ''}
    </div>
    <div class="row" style="gap:6px">${W_CATS.filter(([id]) => id === 'all' || wCat === id || count(id) > 0).map(([id, lbl]) =>
      `<button class="wchip ${wCat===id?'sel':''}" onclick="wCat='${id}';renderWear()">${lbl}<small>${count(id)}</small></button>`
    ).join('')}</div>
    ${!items.length
      ? `<div class="card"><p>Lista nie została jeszcze pobrana. Kliknij <b>„Aktualizuj z Wiki”</b>, aby pobrać dozwolone ubrania z Majestic Wiki.</p></div>`
      : !list.length
        ? `<div class="card"><p>${wQuery ? `Brak wyników dla „${esc(wQuery)}”.` : 'Brak ubrań pasujących do filtrów.'}</p></div>`
        : `<div class="wgrid">${list.map((it, idx) => {
            const cmd = wCmd(it);
            const vars = (it.v && it.v.length > 1) ? ` · ${it.v.length} tekst.` : '';
            return `<div class="wcard" onclick="wOpen(${idx})">
              <div class="wimg">${wImgTag(it.t)}</div>
              <b>${esc(it.n)}</b>
              <small>${W_NAMES[it.c]||it.c} · #${it.i}${vars}</small>
              <button class="btn-sm" onclick="event.stopPropagation();wCopy(${JSON.stringify(cmd)},this)">${esc(cmd)}</button>
            </div>`;
          }).join('')}</div>`}
    ${modal}`;
  wLoadImgs();
}

async function refreshClothes(){
  await pywebview.api.clothes_refresh();
  pollClothes(true);
}

async function pollClothes(force){
  clearTimeout(wPoll);
  const st = await pywebview.api.clothes_status();
  if(!wData) wData = {items:[]};
  const was = !!(wData._st && wData._st.running);
  wData._st = st;
  if(st.running || was || force){
    if(was && !st.running && !st.error) wData = Object.assign(await pywebview.api.clothes_get(), {_st:st});
    if(page === 'wear') renderWear();
  }
  if(st.running && page === 'wear') wPoll = setTimeout(() => pollClothes(), 400);
}

addEventListener('pywebviewready', async () => {
  S = await pywebview.api.load();
  BG = await pywebview.api.get_bg();
  T = await pywebview.api.stats();
  if(!S.treeLayout) S.treeLayout = {...DEFAULT_LAYOUT};
  if(!S.theme.goldOnce){
    Object.assign(S.theme, {acc:DEF.acc, bg:DEF.bg, panel:DEF.panel, silverOnce:true, goldOnce:true});
    pywebview.api.save(S);
  }
  theme();
  updateStatus();
  buildTree(true);
  initTreeInteractions();
  centerCam();
  setTimeout(() => { $('splash').classList.add('out'); setTimeout(() => $('splash').remove(), 650); }, 2300);
  checkUpdate();
});
