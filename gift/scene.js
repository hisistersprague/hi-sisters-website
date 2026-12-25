/* Сцена попапа: зимнее утро, шар с кронами → вечереет → в шаре загорается ночная Прага с логотипом. Всё рисуется в canvas, картинки собирает tools/build.py. */
const $ = id => document.getElementById(id);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), lerp = (a, b, t) => a + (b - a) * t, TAU = Math.PI * 2;
const seg = (a, b, t) => clamp((t - a) / (b - a)), eO = t => 1 - (1 - t) ** 3, eIO = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2, back = t => 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2;
const keys = (ks, t) => { for (let i = 1; i < ks.length; i++) if (t <= ks[i][0]) { const [a, x] = ks[i - 1], [b, y] = ks[i], u = seg(a, b, t); return lerp(x, y, u * u * (3 - 2 * u)); } return ks.at(-1)[1]; };
const rng = s => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const rnd = rng(24122026), QP = new URLSearchParams(location.search), CALM = matchMedia('(prefers-reduced-motion: reduce)').matches;
let clock = 0; const G = { cam:0, kod:0 }, S = { landT:-1, dir:1 }; // G — размеры и места, S — ход показа
const LAG = 950; // мс от нажатия до того, как в шаре начинает проступать Прага; остальное считается от этой точки
const GOLD = '255,214,140', LIGHT = '255,240,206', VIOLET = '118,104,255', NIGHT = '10,7,56', CREAM = '250,246,239';

const load = src => new Promise(r => { const i = new Image(); i.onload = () => i.decode().then(() => r(i), () => r(i)); i.onerror = () => { console.error('нет картинки', src); r(i); }; i.src = `img/${src}.webp`; });
const keep = i => { const o = document.createElement('canvas'); o.width = i.naturalWidth || 1; o.height = i.naturalHeight || 1; o.getContext('2d').drawImage(i, 0, 0); return o; }; // холст, а не картинка: иначе рывок при первом показе
const fade = (c, x0, y0, x1, y1, st) => { const g = c.createLinearGradient(x0, y0, x1, y1); for (const [o, col] of st) g.addColorStop(o, col); return g; };
const glow = (c, x, y, r, col, a) => { if (a < .004 || r < 1) return; const g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, `rgba(${col},${a})`); g.addColorStop(.35, `rgba(${col},${a * .42})`); g.addColorStop(1, `rgba(${col},0)`); c.fillStyle = g; c.fillRect(x - r, y - r, 2 * r, 2 * r); };
function beam(col) { // мягкий луч: узкий у начала, к концу шире и прозрачнее
  const o = document.createElement('canvas'), W = o.width = 128, H = o.height = 384, x = o.getContext('2d'), d = x.createImageData(W, H), [r, g, b] = col.split(',').map(Number), n = Array.from({ length:40 }, () => rnd());
  for (let j = 0; j < H; j++) { const v = j / H, w = .05 + .95 * v; for (let i = 0; i < W; i++) { const u = Math.abs((i - 63.5) / 64) / w, q = ((i - 63.5) / 64 / w + 1) * 12, k = Math.floor(q), f = q - k, s = u < 1 ? lerp(n[(k + 40) % 40], n[(k + 41) % 40], f * f * (3 - 2 * f)) : 0, p = (j * W + i) * 4; d.data[p] = r; d.data[p + 1] = g; d.data[p + 2] = b; d.data[p + 3] = u < 1 ? 255 * (1 - u * u) ** 2 * (1 - v) ** 1.15 * (.72 + .28 * s) : 0; } }
  x.putImageData(d, 0, 0); return o;
}
function ray(c, s, x, y, deg, len, w, al) { if (al < .004) return; c.save(); c.translate(x, y); c.rotate(deg * Math.PI / 180); c.globalAlpha = Math.min(1, al); c.drawImage(s, -w / 2, 0, w, len); c.restore(); } // 0° — вниз

/* ---------- искры и летящие кроны на экране «подарок» ---------- */
const bits = [], conf = [];
function burst(x, y, n, o = {}) { if (CALM) return; const { v = 420, spread = TAU, dir = -Math.PI / 2, life = 1.2, col = [255, 220, 140], g = 520, size = 1.8 } = o; for (let i = 0; i < n; i++) { const a = dir + (rnd() - .5) * spread, s = v * (.25 + rnd()); bits.push({ x, y, vx:Math.cos(a) * s, vy:Math.sin(a) * s, t:0, life:life * (.5 + rnd() * .8), col, g, s:size * (.5 + rnd()) }); } }
function drawBits(c, dt, under) {
  c.save(); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round';
  for (let i = bits.length - 1; i >= 0; i--) { const b = bits[i]; if (under !== (S.landT >= 0 && b.t > .3)) continue; b.t += dt; if (b.t > b.life) { bits.splice(i, 1); continue; } b.vy += b.g * dt; b.vx *= 1 - 1.8 * dt; b.vy *= 1 - 1.4 * dt; b.x += b.vx * dt; b.y += b.vy * dt;
    c.strokeStyle = `rgba(${b.col},${Math.min(1, (b.life - b.t) * 2.6)})`; c.lineWidth = b.s; c.beginPath(); c.moveTo(b.x, b.y); c.lineTo(b.x - b.vx * .022, b.y - b.vy * .022); c.stroke(); }
  c.restore();
}
function confetti(o, n) { if (CALM) return; for (let i = 0; i < n; i++) { const a = rnd() * TAU, s = 180 + rnd() * 620; conf.push({ x:o.x + (rnd() - .5) * 120, y:o.y, vx:Math.cos(a) * s * (G.wide ? 1.3 : .9), vy:Math.sin(a) * s - 140, a:rnd() * 6, w:(rnd() - .5) * 7, f:rnd() * 6, fw:3 + rnd() * 6, s:.6 + rnd() * .8, k:[0, 0, 1, null, 2, null][i % 6], col:['#D6B57D', '#FAF6EF', '#E8C6B0', '#8f84ff'][i % 4] }); } }
function drawConf(c, dt) { for (let i = conf.length - 1; i >= 0; i--) { const p = conf[i]; p.vx *= 1 - 2 * dt; p.vy += (150 - p.vy) * 2 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.a += p.w * dt; p.f += p.fw * dt; if (p.y > G.vh + 40) { conf.splice(i, 1); continue; } c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.scale(p.s, p.s * (.12 + .88 * Math.abs(Math.cos(p.f)))); if (p.k != null) c.drawImage(ball.sheet, p.k * 320, 0, 320, 320, -30, -30, 60, 60); else { c.fillStyle = p.col; c.fillRect(-2.5, -5.5, 5, 11); } c.restore(); } }

/* ---------- фон: утро и та же сцена ночью ---------- */
const fon = {
  at:{ m:[.5, .56], d:[.735, .55] }, flakes:(() => { const r = rng(21); return Array.from({ length:54 }, () => ({ x:r(), y:r(), z:r(), s:r() * 6 })); })(), // at — точка картинки под центром шара
  async load(k) { this.k = k; [this.day, this.night, this.la, this.lb] = (await Promise.all([`day-${k}`, `night-${k}`, `svet-${k}-a`, `svet-${k}-b`].map(load))).map(keep); },
  draw(c, n, sw, hit, boost) { // n — насколько наступила ночь, sw — качание шара: фон чуть смещается навстречу, отсюда глубина
    const { vw, vh, wide } = G, i = this.day, s = Math.max(vw / i.width, vh / i.height) * 1.05, w = i.width * s, h = i.height * s, [ax, ay] = this.at[this.k], x = clamp(hit.x - ax * w + clamp(-sw * 60, -1, 1) * vw * .02, vw - w, 0), y = clamp(hit.y - ay * h, vh - h, 0), T = CALM ? 3 : clock / 1000;
    c.save(); if (n < 1) c.drawImage(i, x, y, w, h); if (n > 0) { c.globalAlpha = n; c.drawImage(this.night, x, y, w, h); }
    c.globalCompositeOperation = 'lighter'; const on = n * n * (1 + boost); c.globalAlpha = clamp(on * (.4 + .4 * Math.sin(T * 1.7))); c.drawImage(this.la, x, y, w, h); c.globalAlpha = clamp(on * (.4 + .4 * Math.sin(T * 1.25 + 2.4))); c.drawImage(this.lb, x, y, w, h);
    c.globalCompositeOperation = 'source-over'; for (const f of this.flakes) { const v = .035 + .06 * f.z, X = (f.x + Math.sin(T * .5 + f.s) * .025) * vw, Y = ((f.y + T * v) % 1.06 - .03) * vh, r = (wide ? 1 : .85) * (.8 + 2.6 * f.z * f.z); if (n < 1) { c.globalAlpha = (1 - n) * (.3 + .3 * f.z); c.fillStyle = f.s > 3 ? '#dcb98a' : '#fff'; c.beginPath(); c.arc(X, Y, f.s > 3 ? r * .6 : r, 0, TAU); c.fill(); } if (n > 0) { c.globalAlpha = n * (.18 + .42 * f.z); c.fillStyle = '#fff'; c.beginPath(); c.arc(X, Y, r, 0, TAU); c.fill(); } } // утром в воздухе золотая пыль и снег, ночью только снег
    c.restore();
  },
};

/* ---------- шар на ленте и кроны ---------- */
const BALL = { w:1270, h:3360, cx:.49969, cy:.78199, r:.48449 }; // место круга в картинке, печатает tools/build.py
const ball = {
  T:[], om:.5, E:0, Et:0, th:-.1, w:0, acc:0, drag:null,
  async load(k) {
    [this.full, this.img, this.glass, this.sheet] = (await Promise.all([`ball-kc-${k}`, `ball-${k}`, `blik-${k}`, 'kc'].map(load))).map(keep);
    for (let i = 0; i < 46; i++) { const a = rnd() * TAU, r = Math.sqrt(rnd()) * .6, fl = i < 11, k = [0, 2, 0, 3, 1, 0, 2, 0, 3, 0, 1, 0][i % 12]; this.T.push({ x:Math.cos(a) * r, z:Math.sin(a) * r, y:fl ? rnd() * .8 - .66 : .6, vx:0, vy:0, vz:0, fl, y0:rnd() * .74 - .66, al:fl ? 1 : 0, s:(k < 2 ? .34 : .36) + rnd() * .1, k, ax:rnd() * 6, ay:rnd() * 6, az:rnd() * 6, wx:rnd() - .5, wy:rnd() - .5, wz:rnd() - .5, ph:rnd() * 6, f:.6 + rnd() * .8 }); }
  },
  layout() {
    const { vw, vh, wide, introB, actT, midX, cardTop } = G;
    if (wide) { this.R = Math.min(vh * .365, (vw - 48 - G.col) * .43); this.x = midX; this.y = Math.min(vh * .585, vh - this.R * 1.1); this.wy = 0; }
    else { const f = actT - introB - 14; this.R = clamp(f / 2.46, vw * .25, vw * .45); this.x = vw / 2; this.y = Math.min(actT - this.R - 6, introB + 8 + 1.46 * this.R + Math.max(0, f - 2.46 * this.R) * .65); /* 1.46 R — от центра до верха колечка: оно не заходит на текст */ this.wy = Math.min(0, Math.max(cardTop - this.R * .62, this.R * .9) - this.y); }
    this.Lp = 2.95 * this.R; return { x:this.x, y:this.y, r:this.R };
  },
  kick(k) { this.w += k * S.dir; this.Et = 1; for (const p of this.T) if (!p.fl) { const a = rnd() * TAU, r = Math.sqrt(rnd()) * .62; p.x = Math.cos(a) * r; p.z = Math.sin(a) * r; p.y = .5; p.vy = -2.2 - rnd() * 2.6; p.al = .2; } },
  sim(dt) { // маятник и вихрь внутри шара
    this.E += (this.Et - this.E) * (1 - Math.exp(-dt * (this.Et > this.E ? 9 : 2.6))); const tg = this.drag ?? 0, k = this.drag != null ? 60 : 6.4, d = this.drag != null ? 9 : .95; this.acc = -k * (this.th - tg) - d * this.w; this.w += this.acc * dt; this.th += this.w * dt; this.om += ((this.Et ? 7 : .5) * S.dir - this.om) * dt * 2.4;
    const E = this.E, sl = clamp(-this.acc * 1.1, -9, 9), t = clock / 1000;
    for (const p of this.T) { const q = p.x * p.x + p.z * p.z, n = Math.sin(t * p.f * 2.1 + p.ph), m = Math.cos(t * p.f * 1.7 + p.ph * 2), kd = lerp(2.2, 4.4, E); p.vx += ((-this.om * p.z + n * (.1 + E * .9) - p.vx) * kd + sl * .55) * dt; p.vz += (this.om * p.x + m * (.1 + E * .9) - p.vz) * kd * dt; p.vy += (E * (-3.6 * (1 - 2.1 * q) + n * 1.2) - p.vy) * kd * dt;
      if (p.fl) p.vy += ((p.y0 + n * .07 - p.y) * 5 * (1 - E) + 1.6 * E) * dt; else p.vy += 2.9 * dt; if (!p.fl && p.y > .4 && E < .35) p.al = Math.max(0, p.al - dt * 3.2); else p.al = Math.min(1, p.al + dt * 7);
      p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; const r = Math.hypot(p.x, p.y, p.z); if (r > .82) { const nx = p.x / r, ny = p.y / r, nz = p.z / r, vn = p.vx * nx + p.vy * ny + p.vz * nz; p.x = nx * .82; p.y = ny * .82; p.z = nz * .82; if (vn > 0) { p.vx -= 1.45 * vn * nx; p.vy -= 1.45 * vn * ny; p.vz -= 1.45 * vn * nz; } }
      const v = (.5 + Math.hypot(p.vx, p.vy, p.vz) * 2.3) * dt; p.ax += p.wx * v * 3; p.ay += p.wy * v * 3; p.az += p.wz * v * 1.7; }
  },
  crowns(c, lit) { const r = this.R; for (const p of [...this.T].sort((a, b) => a.z - b.z)) { if (p.al < .02) continue; const P = 1 / (1 - p.z * .26), A = 1.05 * Math.sin(p.ax), B = .95 * Math.sin(p.ay), sx = Math.sin(A), cx = Math.cos(A), sy = Math.sin(B), cy = Math.cos(B), sz = Math.sin(p.az), cz = Math.cos(p.az), w = p.s * 1.1 * r * P / 320; c.save(); c.globalAlpha = p.al * clamp((.62 + .5 * (p.z + .82) / 1.64) * lit); c.transform((cz * cy - sz * sx * sy) * w, (sz * cy + cz * sx * sy) * w, -sz * cx * w, cz * cx * w, p.x * P * r, p.y * P * r); c.drawImage(this.sheet, p.k * 320, 0, 320, 320, -160, -160, 320, 320); c.restore(); } },
  pos() { return { x:this.x, y:this.y + this.wy * G.cam }; },
  neck() { const l = this.Lp - 1.2 * this.R; return { x:this.x - Math.sin(this.th) * l, y:this.y + this.wy * G.cam - this.Lp + Math.cos(this.th) * l }; },
  tilt() { return this.th + this.E * .006 * Math.sin(clock * .041); },
  at(x = 0, y = 0) { const a = this.tilt(), l = this.Lp + y, s = Math.sin(a), k = Math.cos(a); return { x:this.x + x * k - l * s, y:this.y + this.wy * G.cam - this.Lp + x * s + l * k, a }; }, // точка шара на экране с учётом качания
  draw(c, pile, inside, ga) {
    const { R, Lp } = this, w = R / BALL.r, h = w * BALL.h / BALL.w, p = this.pos(), x = -BALL.cx * w, y = Lp - BALL.cy * h, D = 1.02 * R;
    c.save(); c.translate(p.x, p.y - Lp); c.rotate(this.tilt()); c.drawImage(this.img, x, y, w, h); if (pile > 0) { c.globalAlpha = pile; c.drawImage(this.full, x, y, w, h); c.globalAlpha = 1; } // пустое стекло, поверх него горка крон
    c.translate(0, Lp); c.save(); c.beginPath(); c.arc(0, 0, R * .985, 0, TAU); c.clip(); inside(c, R); c.restore(); c.globalAlpha = ga; c.drawImage(this.glass, -D, -D, 2 * D, 2 * D); c.restore();
  },
};

/* ---------- ход показа ---------- */
const scene = {
  out:LAG + 1700, // когда подарок вылетает из горлышка
  async load(k) { [this.city, this.logo] = (await Promise.all([`praha-${k}`, 'logo', ball.load(k), fon.load(k)].map(s => typeof s === 'string' ? load(s) : s))).slice(0, 2).map(keep); this.ba = beam(GOLD); this.bb = beam(VIOLET); const r = rng(5); this.snow = Array.from({ length:60 }, () => ({ x:r() * 2 - 1, y:r() * 2 - 1, z:r(), s:r() * 6 })); },
  layout() { this.hit = ball.layout(); },
  start() { ball.kick(.3); }, drag(dx) { ball.drag = clamp(-dx / ball.Lp, -.3, .3); }, drop() { ball.drag = null; },
  from() { ball.Et = 0; ball.w -= .09 * S.dir; return ball.neck(); }, pop(p) { burst(p.x, p.y, 80, { v:680, spread:2.2, size:2.1 }); }, prize(o) { burst(o.x, o.y, 60, { v:620 }); confetti(o, 42); },
  kod(top) { const r = this.hit.r, R = G.wide ? r : clamp(top / 2.05, r * .6, r); this.K2 = { R, y:G.wide ? this.hit.y : Math.max(top - R * .62, R * .9) }; }, // экран с кодом выше формы: на телефоне шар меньше и поднимается
  draw(c, t, dt) {
    if (t < 0 && ball.drag == null && !CALM) ball.w += .05 * Math.sin(clock / 395) * dt; // в покое шар чуть покачивается
    if (t > LAG + 150 && ball.Et > .12 && t < 1e5) ball.Et = .12;
    const at = (a, b) => t < 0 ? 0 : seg(LAG + a, LAG + b, t), hop = (a, k) => { const u = t - LAG - a; return u > 0 && u < 900 ? k * Math.exp(-u / 150) * Math.sin(u / 52) : 0; }, kd = this.K2 && G.kod ? G.kod : 0;
    ball.R = kd ? lerp(this.hit.r, this.K2.R, kd) : this.hit.r; ball.Lp = 2.95 * ball.R; ball.y = this.hit.y + (kd ? lerp(0, this.K2.y - this.hit.y - ball.wy * G.cam, kd) : 0) + ball.R * (hop(700, .035) - hop(1700, -.075)); // толчок от вспышки и отдача, когда вылетел подарок
    for (let h = dt; h > 0; h -= 1 / 90) ball.sim(Math.min(h, 1 / 90));
    const { vw, vh, wide } = G, R = ball.R, p = ball.at(), pulse = CALM ? .5 : .5 + .5 * Math.sin(clock / 620);
    const night = t < 0 ? 0 : eIO(seg(180, LAG - 60, t)), pile = t < 0 ? 1 : 1 - eIO(seg(120, 620, t)), dim = eIO(at(-480, -20)), show = eIO(at(0, 220)), sp = keys([[0, 0], [.3, .95], [.52, .4], [1, 1]], at(200, 460)), scr = keys([[0, 0], [.28, .8], [.55, .25], [1, 1]], at(480, 700)), open = eO(at(700, 1000)), rise = at(1310, 1700), out = eO(at(740, 1250)) * (1 - .72 * at(2300, 3300)), flash = at(690, 760) * (1 - at(760, 1450)) ** 1.5, blow = at(1700, 1730) * (1 - at(1730, 2050));
    fon.draw(c, night, p.a, this.hit, .5 * flash);
    if (night < 1) { c.globalAlpha = 1 - night; if (wide) { c.fillStyle = fade(c, 0, 0, vw * .6, 0, [[0, `rgba(${CREAM},.55)`], [.7, `rgba(${CREAM},.4)`], [1, `rgba(${CREAM},0)`]]); c.fillRect(0, 0, vw, vh); } c.globalAlpha = 1; }
    c.save(); c.translate(p.x, p.y + R * .08); glow(c, 0, R * .1, R * 1.45, '60,42,30', .3 * (1 - night)); c.restore(); // мягкая тень утром отделяет шар от веток
    c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.globalCompositeOperation = 'lighter'; // весь свет качается вместе с шаром
    glow(c, 0, 0, R * 1.8, VIOLET, (.1 + .1 * open) * night + .3 * flash); glow(c, 0, R * .15, R * 1.75, '255,190,104', (.1 + .16 * sp * show + (.2 + .05 * pulse) * open) * night + .4 * flash);
    if (out > .01) { const L = Math.hypot(vw, vh) * 1.15 * out, T = CALM ? 0 : clock; for (const [i, [a, w, o]] of [[108, .8, .5], [124, 1, .8], [140, .8, .8], [155, 1.2, 1], [172, .9, .9], [189, 1.2, 1], [206, .9, .9], [222, 1.1, 1], [237, .8, .8], [254, 1, .5]].entries()) for (const [k, al] of [[1, .5], [.36, .55]]) ray(c, i % 3 === 1 ? this.bb : this.ba, 0, 0, a + .8 * Math.sin(T / 1300 + i * 1.7), L * (.8 + .2 * w), L * .3 * w * k * (1 + .5 * flash), (al + .35 * flash + .2 * blow) * o * out * (.88 + .12 * Math.sin(T / 420 + i * 2.3))); }
    c.restore();
    ball.draw(c, pile, c => {
      c.globalCompositeOperation = 'lighter'; glow(c, 0, R * .62, R * .85, '255,190,104', (.2 + .07 * pulse) * (1 - dim)); c.globalCompositeOperation = 'source-over';
      if (show > 0) { // ночная Прага: сначала свет над замком, потом логотип, потом весь город
        const s = R * (2.3 - .1 * eO(at(300, 3000)) + .03 * flash), dx = clamp(-ball.th * .3, -.07, .07) * R, y0 = -s / 2 + .11 * R; c.globalAlpha = show; c.drawImage(this.city, -s / 2 + dx, y0, s, s); c.globalAlpha = 1;
        c.globalCompositeOperation = 'lighter'; glow(c, dx + .02 * R, .1 * R, R * .75, '255,184,92', ((.22 + .05 * pulse) * open + .55 * flash) * show); c.globalCompositeOperation = 'source-over';
      }
      if (dim < 1) ball.crowns(c, 1 - dim); // кроны гаснут вместе со светом
      if (dim > 0 && open < 1) { const r = .5, d = .94 * dim * (1 - open) * (1 - .4 * scr), g = c.createRadialGradient(0, .08 * R, r * R * (.4 + .6 * open), 0, .08 * R, r * R * (1.5 + open)); g.addColorStop(0, `rgba(${NIGHT},${d * (1 - sp * show)})`); g.addColorStop(1, `rgba(${NIGHT},${d})`); c.fillStyle = g; c.fillRect(-R, -R, 2 * R, 2 * R); }
      if (show > 0) {
        const T = CALM ? 3 : clock / 1000, sw = clamp(Math.abs(ball.w) * 1.6), g = c.createRadialGradient(0, 0, R * .7, 0, 0, R); g.addColorStop(0, `rgba(${NIGHT},0)`); g.addColorStop(.7, `rgba(${NIGHT},${.34 * show})`); g.addColorStop(1, `rgba(${NIGHT},${.82 * show})`); c.fillStyle = g; c.fillRect(-R, -R, 2 * R, 2 * R); // к стеклу темнее
        c.fillStyle = '#fff'; for (const f of this.snow) { const X = f.x + Math.sin(T * .7 + f.s) * (.05 + .25 * sw), Y = (f.y + 1 + T * (.05 + .07 * f.z)) % 2 - 1; if (X * X + Y * Y > .9) continue; c.globalAlpha = open * (.25 + .5 * f.z); c.beginPath(); c.arc(X * R, Y * R, R * (.004 + .008 * f.z), 0, TAU); c.fill(); } c.globalAlpha = 1; // снег в шаре, от качания кружится
        if (scr > 0) { const w = R * 1.02, h = w * this.logo.height / this.logo.width, lx = (clamp(-ball.th * .14, -.04, .04) - .045) * R; /* чуть левее, чтобы блик на стекле не закрывал конец слова */ c.globalCompositeOperation = 'lighter'; glow(c, lx, -.4 * R, R * .62, '255,196,112', .16 * scr + .5 * flash); c.globalCompositeOperation = 'source-over'; c.globalAlpha = scr; c.drawImage(this.logo, lx - w / 2, -.4 * R - h / 2, w, h); c.globalCompositeOperation = 'lighter'; c.globalAlpha = scr * (.18 + .5 * flash); c.drawImage(this.logo, lx - w / 2, -.4 * R - h / 2, w, h); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over'; }
      }
      if (rise > 0 && rise < 1) { const y = lerp(.4, -1.14, rise * rise * (1.6 - .6 * rise)) * R, a = Math.min(1, rise * 5); c.globalCompositeOperation = 'lighter'; glow(c, 0, y, R * .5, GOLD, .5 * a); glow(c, 0, y, R * .16, LIGHT, .85 * a); c.fillStyle = fade(c, 0, y, 0, y + R * .8, [[0, `rgba(${GOLD},${.34 * a})`], [1, `rgba(${GOLD},0)`]]); c.beginPath(); c.moveTo(-.035 * R, y); c.lineTo(.035 * R, y); c.lineTo(.008 * R, y + R * .8 * rise); c.lineTo(-.008 * R, y + R * .8 * rise); c.fill(); c.globalCompositeOperation = 'source-over'; } // золотой свет поднимается к горлышку, оттуда вылетит подарок
    }, 1 - .12 * dim - .1 * show - .2 * scr);
    if (out > .01) { const n = ball.at(0, -1.18 * R), e = at(1500, 1700) * (1 - at(1700, 1760)); c.save(); c.globalCompositeOperation = 'lighter'; glow(c, n.x, n.y, R * .6, GOLD, .18 * out); glow(c, p.x, p.y, R * 2, LIGHT, .26 * flash); glow(c, n.x, n.y - .1 * R, R * .5, GOLD, .7 * e); if (blow > 0) { const m = ball.neck(); glow(c, m.x, m.y, R * 1.3, LIGHT, .8 * blow); } c.restore(); }
    if (night < 1 && !wide) { c.globalAlpha = (1 - night) * G.veil; c.fillStyle = fade(c, 0, 0, 0, G.introB + 14, [[0, `rgba(${CREAM},.92)`], [.75, `rgba(${CREAM},.84)`], [1, `rgba(${CREAM},0)`]]); c.fillRect(0, 0, vw, G.introB + 14); c.fillStyle = fade(c, 0, G.actT - 26, 0, vh, [[0, `rgba(${CREAM},0)`], [.5, `rgba(${CREAM},.6)`], [.75, `rgba(${CREAM},.94)`], [1, `rgba(${CREAM},.96)`]]); c.fillRect(0, G.actT - 26, vw, vh); c.globalAlpha = 1; } // на телефоне лента и ветки под текстом тают в светлой дымке
  },
};
