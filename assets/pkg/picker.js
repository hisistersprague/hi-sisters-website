/* Подбор пакета на 3D-фигуре. Данные приходят из build.py в window.HS_PKG —
   цены берутся из нашего прайса, поэтому разъехаться с прайсом они не могут.
   Движок фигуры (stage.js) и раскладка подписей (atlas.js) переносены с планшета. */

const D = window.HS_PKG;
const T = D.ui;
const host = document.getElementById('pk-stage');
const root = document.getElementById('pk');

let stage = null;          // сцена, пока не загружена — null
let dir = 'laser';         // направление
let sex = 'f';             // фигура: f женская, m мужская
let view = 'front';        // front | back | face | list
let picked = new Set();    // выбранные зоны, по id
let hover = null;
let atlas = null;          // { anchors, place, pointFor, viewOf }
let project = null;        // сцена отдаёт её каждый кадр: точка модели → пиксели
let drawn = [];            // подписи, уже разложенные по колонкам

const money = (n) => n.toLocaleString(D.loc).replace(/\u00A0/g, '\u202F') + '\u202F' + D.cur;
// правило клиники: женское лицо лазером не делаем — только электроэпиляция.
// Строка прайса остаётся, но выбрать её как лазерную зону нельзя.
const elOnly = (z) => dir === 'laser' && !!z.elOnly;
let note = '';            // короткое пояснение под переключателями

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/* ---------- какие зоны показываем сейчас ---------- */

function zonesAll() {
  const s = D.sets[dir];
  if (!s) return [];
  return (s[sex] || []);
}
function zonesIn(v) {
  if (!atlas) return [];
  return zonesAll().filter((z) => atlas.viewOf(z) === v);
}

/* ---------- счёт ---------- */

// комплекс показываем только тот, все зоны которого есть у этой фигуры
function myBundles() {
  const ids = new Set(zonesAll().map((z) => z.id));
  return (D.bundles || []).filter((b) => b.zones.every((q) => ids.has(q)));
}

function chosen() {
  const by = {};
  zonesAll().forEach((z) => { by[z.id] = z; });
  return [...picked].map((id) => by[id]).filter(Boolean);
}

function totals() {
  const list = chosen();
  const sum = list.reduce((s, z) => s + (z.price || 0), 0);
  // готовый комплекс дешевле набора — если выбранное совпало с ним, считаем по комплексу
  let bundle = null;
  for (const b of myBundles()) {
    if (b.zones.length === list.length && b.zones.every((id) => picked.has(id))) { bundle = b; break; }
  }
  return { list, sum, bundle, pay: bundle ? bundle.now : sum };
}

/* ---------- подписи вокруг фигуры ---------- */

function layout() {
  const old = host.querySelector('.pk-labels');
  if (old) old.remove();
  drawn = [];
  if (!stage || !project || view === 'list') return;

  const zs = zonesIn(view);
  if (!zs.length) return;

  const wrap = document.createElement('div');
  wrap.className = 'pk-labels';
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'pk-lines');
  wrap.appendChild(svg);

  const items = atlas.anchors(zs, view).map((a) => {
    const z = zs.find((q) => q.id === a.id);
    const el = document.createElement('button');
    el.type = 'button';
    el.className = 'pk-label' + (picked.has(z.id) ? ' is-on' : '');
    el.dataset.id = z.id;
    el.innerHTML = '<span class="pk-l-name">' + esc(z.title) + '</span>' +
      (elOnly(z) ? '<span class="pk-l-price pk-l-el">' + esc(T.elOnlyTag || '') + '</span>'
        : z.price ? '<span class="pk-l-price">' + money(z.price) + '</span>' : '') +
      '<span class="pk-l-add" aria-hidden="true"></span>';
    el.setAttribute('aria-pressed', picked.has(z.id) ? 'true' : 'false');
    wrap.appendChild(el);
    return { id: z.id, a, el, want: 0, h: 0 };
  });

  host.appendChild(wrap);

  const H = host.clientHeight;
  // высоту кнопки знаем только после вставки, а желаемую высоту даёт проекция точки
  items.forEach((it) => {
    it.h = it.el.offsetHeight;
    const p = project([it.a.x > 0.012 ? it.a.x : 0, it.a.y, it.a.z]);
    it.want = p ? p.y : H / 2;
  });

  const pad = 8;
  if (!atlas.place(items, { left: [pad, H - pad], right: [pad, H - pad] })) wrap.classList.add('is-tight');

  items.forEach((it) => {
    it.el.classList.add(it.side === 'L' ? 'on-left' : 'on-right');
    it.el.style.top = it.top + 'px';
    it.path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    it.dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    it.dot.setAttribute('r', '3.5');
    svg.appendChild(it.path);
    svg.appendChild(it.dot);
  });
  drawn = items;
  wires();
}

/* Линии от подписей к точкам на коже. Пересчитываются каждый кадр, пока
   фигура поворачивается: сами кнопки при этом стоят на месте. */
function wires() {
  if (!project || !drawn.length) return;
  const W = host.clientWidth, pad = 8;
  for (const it of drawn) {
    const pt = atlas.pointFor(it.a, it.side, view);
    const p = project(pt, null);
    const on = picked.has(it.id);
    if (!p || p.x < -40 || p.x > W + 40) { it.path.setAttribute('d', ''); it.dot.setAttribute('r', '0'); continue; }
    const left = it.side === 'L';
    const x1 = left ? it.el.offsetWidth + pad : W - it.el.offsetWidth - pad;
    const y1 = it.top + it.h / 2;
    const mx = (x1 + p.x) / 2;
    it.path.setAttribute('d', 'M' + x1 + ' ' + y1 + ' C' + mx + ' ' + y1 + ' ' + mx + ' ' + p.y + ' ' + p.x + ' ' + p.y);
    it.path.setAttribute('class', 'pk-line' + (on ? ' is-on' : ''));
    it.dot.setAttribute('cx', p.x); it.dot.setAttribute('cy', p.y); it.dot.setAttribute('r', '3.5');
    it.dot.setAttribute('class', 'pk-dot' + (on ? ' is-on' : ''));
  }
}

/* ---------- правая колонка ---------- */

function rail() {
  const box = document.getElementById('pk-rail');
  const { list, sum, bundle, pay } = totals();
  let h = '<h2 class="pk-r-h">' + esc(T.yourPackage) + '</h2>';

  if (!list.length) {
    h += '<p class="pk-r-empty">' + esc(T.emptyHint) + '</p>';
  } else {
    h += '<ul class="pk-r-list">' + list.map((z) =>
      '<li><button type="button" class="pk-r-del" data-del="' + esc(z.id) + '" aria-label="' + esc(T.remove) + '"></button>' +
      '<span class="pk-r-n">' + esc(z.title) + '</span>' +
      (z.price ? '<b>' + money(z.price) + '</b>' : '') + '</li>').join('') + '</ul>';

    if (bundle) {
      h += '<p class="pk-r-sum"><span>' + esc(T.asBundle) + '</span>' +
        '<b>' + money(bundle.now) + '</b> <s>' + money(bundle.was) + '</s></p>';
    } else if (dir === 'laser') {
      h += '<p class="pk-r-sum"><span>' + esc(T.perSession) + '</span><b>' + money(sum) + '</b></p>';
    }
    if (dir === 'laser') h += '<p class="pk-r-note">' + esc(D.course) + '</p>';
    if (dir === 'electro') h += electroHint(list);
    h += '<p class="pk-r-note pk-r-calc">' + esc(T.exactAtConsult) + '</p>';
    h += '<a class="btn btn-gold pk-r-go" href="' + esc(bookHref(list, pay, bundle)) + '" target="_blank" rel="noopener">' + esc(T.book) + '</a>';
  }

  // готовые комплексы
  const bl = myBundles();
  if (bl.length && dir === 'laser') {
    h += '<h3 class="pk-r-h2">' + esc(T.readyMade) + '</h3><ul class="pk-r-bundles">' +
      bl.map((b) => '<li><button type="button" data-bundle="' + esc(b.id) + '">' +
        '<span class="pk-b-n">' + esc(b.title) + '</span>' +
        '<span class="pk-b-p"><b>' + money(b.now) + '</b> <s>' + money(b.was) + '</s></span></button></li>').join('') + '</ul>';
  }
  box.innerHTML = h;
}

function electroHint(list) {
  const e = D.sets.electro || {};
  const face = list.some((z) => z.area === 'face');
  const packs = (e.packages || []).filter((p) => p.area === (face ? 'face' : 'body'));
  if (!packs.length) return '';
  return '<p class="pk-r-note">' + esc(T.electroByTime) + '</p><ul class="pk-r-time">' +
    packs.map((p) => '<li><span>' + p.minutes + '\u202F' + esc(T.min) + '</span><b>' + money(p.price) + '</b></li>').join('') + '</ul>';
}

function bookHref(list, pay, bundle) {
  const names = list.map((z) => z.title).join(', ');
  const txt = T.waText
    .replace('{zones}', names)
    .replace('{sum}', money(pay))
    .replace('{what}', bundle ? bundle.title : names);
  return 'https://wa.me/' + D.phone + '?text=' + encodeURIComponent(txt);
}

/* ---------- список (без 3D) ---------- */

function listView() {
  const box = document.getElementById('pk-list');
  // список рисуем всегда: на телефоне подписи вокруг фигуры не помещаются,
  // и он там единственный способ выбрать зону. Видимостью управляет CSS.
  box.hidden = false;
  const zs = zonesAll();
  box.innerHTML = '<ul class="pk-flat">' + zs.map((z) =>
    '<li><button type="button" class="pk-f' + (picked.has(z.id) ? ' is-on' : '') + '" data-id="' + esc(z.id) + '">' +
    '<span>' + esc(z.title) + '</span>' +
    (elOnly(z) ? '<i class="pk-f-el">' + esc(T.elOnlyTag || '') + '</i>'
      : z.price ? '<b>' + money(z.price) + '</b>' : '') + '</button></li>').join('') + '</ul>';
}

/* ---------- отрисовка ---------- */

function paint() {
  root.dataset.view = view;
  root.dataset.dir = dir;
  root.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.mode === view ? 'true' : 'false'));
  root.querySelectorAll('[data-sex]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.sex === sex ? 'true' : 'false'));
  root.querySelectorAll('[data-dir]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.dir === dir ? 'true' : 'false'));
  if (stage && view !== 'list') {
    const parts = chosen().map((z) => z.part).filter(Boolean);
    stage.setGlow(parts, hover ? [hover] : []);
  }
  const nb = document.getElementById('pk-note');
  if (nb) { nb.textContent = note; nb.hidden = !note; }
  layout();
  rail();
  listView();
}

/* ---------- события ---------- */

function toggle(id) {
  const z = zonesAll().find((q) => q.id === id);
  if (z && elOnly(z)) {        // не считаем лицо лазером — переводим на электро
    dir = 'electro'; picked = new Set([id]); note = T.elOnlyNote || '';
    paint();
    return;
  }
  note = '';
  if (picked.has(id)) picked.delete(id); else picked.add(id);
  paint();
}

root.addEventListener('click', (e) => {
  const lab = e.target.closest('.pk-label, .pk-f');
  if (lab) { toggle(lab.dataset.id); return; }
  const del = e.target.closest('[data-del]');
  if (del) { picked.delete(del.dataset.del); paint(); return; }
  const bun = e.target.closest('[data-bundle]');
  if (bun) {
    const b = myBundles().find((q) => q.id === bun.dataset.bundle);
    if (b) { picked = new Set(b.zones); paint(); }
    return;
  }
  const m = e.target.closest('[data-mode]');
  if (m) { setView(m.dataset.mode); return; }
  const s = e.target.closest('[data-sex]');
  if (s) { setSex(s.dataset.sex); return; }
  const d = e.target.closest('[data-dir]');
  if (d) { setDir(d.dataset.dir); return; }
});

function setView(v) {
  view = v;
  if (stage && v !== 'list') stage.setMode(v === 'face' ? 'face' : v);
  paint();
}
async function setSex(s) {
  if (s === sex) return;
  sex = s;
  picked = new Set(); note = '';                 // зоны у женщин и мужчин разные — набор не переносится
  if (stage) await stage.setFigure(s);
  paint();
}
function setDir(d) {
  if (d === dir) return;
  dir = d; picked = new Set(); note = '';
  if (!D.sets[d]) { root.dataset.flat = '1'; } else { delete root.dataset.flat; }
  paint();
}

/* ---------- запуск ---------- */

async function boot() {
  const [st, at] = await Promise.all([
    import('/assets/pkg/stage.js'),
    import('/assets/pkg/atlas.js'),
  ]);
  atlas = at;
  if (!st.webglAvailable()) { root.dataset.view = 'list'; view = 'list'; paint(); return; }
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  stage = await st.createStage(host, {
    figure: sex,
    reducedMotion: reduced,
    onTap: (part) => {
      const z = zonesAll().find((q) => q.part === part);
      if (z) toggle(z.id);
    },
    // первый кадр даёт проекцию — только тогда подписи можно разложить
    onFrame: (p) => { const first = !project; project = p; if (first) layout(); else wires(); },
  });
  host.classList.add('is-ready');
  paint();
  let t;
  addEventListener('resize', () => { clearTimeout(t); t = setTimeout(layout, 180); });
}

// фигуру грузим только когда до неё долистали: 5,6 МБ не должны висеть на каждом заходе
const io = new IntersectionObserver((es) => {
  if (es.some((e) => e.isIntersecting)) { io.disconnect(); boot().catch(() => { view = 'list'; paint(); }); }
}, { rootMargin: '400px' });
io.observe(host);
paint();
