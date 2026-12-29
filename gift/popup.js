/* Раскладка, полёт карточки, форма и код. Сцена — scene.js, тексты и суммы — texts.js. */
const say = m => { if (parent !== self) parent.postMessage({ hs:m }, '*'); }; // окну на сайте (embed.js): ready — картинки готовы, close — закрыть, done — код получен, off — отправлять некуда, посетителям не показываем; spin — шар крутанули, friend — включили подарок подруге, share — отправили код подруге. Эти три нужны только для счётчика на сайте
// номер: девять цифр без кода страны — чешский; 00 вместо + и код без плюса понимаем; остальное просим проверить. Возвращает { e164, show } или null
const GROUPS = { 420:[3, 3, 3], 421:[3, 3, 3], 380:[2, 3, 2, 2], 34:[3, 3, 3], 48:[3, 3, 3], 7:[3, 3, 2, 2] };
function number(v) {
  v = v.replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]/g, '').replace('(0)', '').trim(); if (!/^\+?[\d\s().\/\-\u2010-\u2015]+$/.test(v)) return null;
  let d = v.replace(/\D/g, ''); if (v[0] !== '+') { if (d.startsWith('00')) d = d.slice(2); else if (/^[1-9]\d{8}$/.test(d)) d = '420' + d; else if (!/^[1-79]\d{10,14}$/.test(d)) return null; }
  if (!/^[1-9]\d{7,14}$/.test(d)) return null; const c = Object.keys(GROUPS).find(c => d.startsWith(c)); if (!c) return { e164:'+' + d, show:'+' + d };
  let i = c.length; const g = GROUPS[c]; if (d.length !== i + g.reduce((a, b) => a + b)) return null; return { e164:'+' + d, show:['+' + c, ...g.map(n => d.slice(i, i += n))].join(' ') };
}
const LANG = TEXTS[QP.get('lang')] ? QP.get('lang') : 'en', L = TEXTS[LANG], MANUAL = QP.has('manual'), WA = !SET.endpoint && !!SET.wa, DEMO = !SET.endpoint && !WA;
// WA: адреса приёма номеров нет и не нужно. Кнопка открывает наш рабочий WhatsApp
// с готовым сообщением, код клиентка получает ответом от клиники. Номер нигде
// не сохраняется: он только подставляется в текст, который она отправляет сама.
const TL = (o => ({ out:o, show:o + 800, go:o + 2300, land:o + 2800, f1:o + 2780, f2:o + 3040, end:o + 3460 }))(scene.out); // show–go: подарок крупно на экране полторы секунды, касание пропускает ожидание
const fm = $('body'), tel = $('phone'), card = $('card'), pop = $('pop'), kod = $('kod'), one = (s, r = document) => r.querySelector(s), two = () => fm.elements.friend.checked, total = () => SET.sum + (two() ? SET.friendSum : 0); // two — включено «подарить и подруге»
document.documentElement.lang = LANG; document.title = L.name;
one('#h1 .a').textContent = L.h; one('#h1 .b').textContent = money(SET.sum); $('lead').innerHTML = L.lead; $('go').textContent = L.btn; $('hint').textContent = L.hint;
$('wish').children[0].textContent = L.wish[0]; $('wish').children[1].textContent = L.wish[1]; one('label.f').textContent = L.phone; if (WA) { const t = one('.two', fm), n = document.createElement('p'); t.hidden = true; n.className = 'refn';
  n.innerHTML = L.refForm.replace('{ref}', money(SET.refSum)); t.after(n); } // предложение про подругу видно до того,
// как человек оставит номер: на экране с кодом оно было бы уже поздно one('.two span').textContent = L.gift; one('.two b').textContent = '+' + money(SET.friendSum);
one('.btn', fm).textContent = L.send; one('.small', fm).innerHTML = WA ? L.waConsent : L.consent; one('.back img').alt = '';
function words() { const t = two() ? L.cardTwo : L.card; one('.ti small').textContent = t[0]; one('.ti em').textContent = t[1].replace('{sum}', money(SET.sum)); one('.terms', fm).textContent = two() ? L.termsTwo : L.terms; } words();

function wishTop(h, w, vh) { // поздравление и карточка стоят по центру высоты как один блок; не помещается — остаётся одна карточка
  const e = $('wish'), b = e.firstElementChild; e.hidden = false; b.style.fontSize = '100px'; b.style.fontSize = Math.min(vh * .095, 100 * w / b.offsetWidth) + 'px'; let g = e.offsetHeight + 16; if (h + g + 40 > vh) { e.hidden = true; g = 0; }
  const y = Math.max(20, (vh - h - g) / 2); e.style.top = y + 'px'; return y + g;
}
const bg = $('bg').getContext('2d'), fx = $('fx').getContext('2d');
function layout() {
  const vw = pop.clientWidth, vh = pop.clientHeight, wide = vw >= 720 && vw / vh >= 1.05, short = vh <= 760; pop.classList.toggle('wide', wide);
  const col = wide ? Math.min(470, vw * .42) : vw - 40, intro = $('intro'), act = $('act'); pop.style.setProperty('--col', col + 'px');
  [...$('h1').children].forEach((e, i) => { e.style.fontSize = '100px'; const w = e.offsetWidth; e.style.fontSize = Math.min(wide ? [vh * .062, vh * .235][i] : short ? [27, 88][i] : vw >= 500 ? [44, 150][i] : [31, 112][i], (wide ? 100 : i ? 72 : 88) * col / w) + 'px'; }); // первая строка тянется на колонку, сумма всегда крупнее
  $('wish').hidden = true; card.style.top = intro.style.top = act.style.top = '';
  if (wide) { const hi = intro.offsetHeight, ha = act.offsetHeight, gap = vh < 600 ? 16 : 30, y = Math.max(24, (vh - hi - ha - gap) / 2); intro.style.top = y + 'px'; act.style.top = y + hi + gap + 'px'; card.style.top = wishTop(card.offsetHeight, card.offsetWidth, vh) + 'px'; }
  const dpr = Math.min(devicePixelRatio || 1, 2); for (const c of [$('bg'), $('fx')]) { c.width = Math.round(vw * dpr); c.height = Math.round(vh * dpr); }
  Object.assign(G, { vw, vh, wide, col, dpr, introB:intro.offsetTop + intro.offsetHeight, actT:act.offsetTop, midX:wide ? 48 + col + (vw - 48 - col) / 2 : vw / 2 }); place(); scene.layout();
  const h = scene.hit; $('hit').style.cssText = `left:${h.x - h.r}px;top:${h.y - h.r}px;width:${2 * h.r}px;height:${2 * h.r}px`;
}
function place() { G.cardTop = card.offsetTop; G.card = [card.offsetLeft, card.offsetTop, card.offsetWidth, card.offsetHeight]; G.th = { x:card.offsetLeft + card.offsetWidth / 2, y:card.offsetTop + $('th').offsetHeight / 2 }; }

let phase = 'intro', T0 = 0, popped = false, landed = false, bump = -1, shown = '', from = null, roll = null;
const sumEl = $('sum').firstElementChild, setSum = n => { const s = money(n); if (s !== shown) sumEl.textContent = shown = s; }; setSum(SET.sum);
const setIntro = o => { G.veil = o; for (const e of [$('intro'), $('act')]) { e.style.opacity = o; e.style.visibility = o < .02 ? 'hidden' : ''; } }; G.veil = 1;
function fold(el, p) { el.style.transform = p >= 1 ? 'none' : `rotateX(${-96 * (1 - back(p))}deg)`; el.style.setProperty('--sh', (.6 * (1 - p)).toFixed(3)); el.style.visibility = p > 0 ? 'visible' : 'hidden'; }
const spot = () => ({ x:G.vw / 2, y:G.vh * .47, s:Math.min(1.5, G.vw * .9 / card.offsetWidth) });
function flight(t) { // вылет из горлышка → крупно на затемнённом фоне → посадка туда, где раскроется форма
  const B = G.th, C = spot(), put = (x, y, s, rz, ry = 0, rx = 0) => { card.classList.toggle('flip', Math.cos(rx * Math.PI / 180) * Math.cos(ry * Math.PI / 180) < 0); $('th').style.transform = `translate(${x - B.x}px,${y - B.y}px) scale(${s}) rotateZ(${rz}deg) rotateY(${ry}deg) rotateX(${rx}deg)`; };
  if (t < TL.show) {
    const p = seg(TL.out, TL.show, t), a = from, w = G.wide, k = eIO(p) * .55 + (1 - (1 - p) ** 2) * .45, u = 1 - k, P1 = { x:a.x + (w ? -.09 : 0) * G.vw, y:a.y - .16 * G.vh }, P2 = { x:C.x + (w ? 60 : 30), y:C.y - G.vh * .14 };
    return put(u ** 3 * a.x + 3 * u * u * k * P1.x + 3 * u * k * k * P2.x + k ** 3 * C.x, u ** 3 * a.y + 3 * u * u * k * P1.y + 3 * u * k * k * P2.y + k ** 3 * C.y, keys([[0, .06], [.22, .28], [.78, C.s * 1.03], [1, C.s]], p), keys([[0, -84], [.4, -30], [1, -4]], p), keys([[0, 50], [.5, -26], [1, 0]], p), -(1 - eO(p)) * 1080);
  }
  const q = eIO(seg(TL.go, TL.land, t)), w = Math.sin((t - TL.show) / 480); if (q >= 1) { $('th').style.transform = 'none'; return; }
  put(lerp(C.x, B.x, q), lerp(C.y + w * 4, B.y, q), lerp(C.s * (1 + .012 * w), 1, q), lerp(-4 + w * .8, 0, q));
}
function direct() {
  if (phase === 'intro') {
    const t = clock - T0, [a, b] = $('h1').children; a.style.opacity = eO(seg(150, 600, t)); const pb = eO(seg(320, 900, t)); b.style.opacity = pb; b.style.transform = `translateY(${.22 * (1 - pb)}em)`;
    for (const [e, d] of [[$('lead'), 620], [$('act'), 420]]) e.style.opacity = eO(seg(d, d + 420, t)); if (t > 1400) { phase = 'idle'; for (const e of [a, b, $('lead')]) e.style.opacity = e.style.transform = ''; }
  } else if (phase === 'spin') {
    const t = clock - T0; setIntro(1 - seg(0, 260, t)); G.cam = eIO(G.wide ? seg(300, 2300, t) : seg(TL.go - 100, TL.land + 150, t));
    $('veil').style.opacity = .66 * seg(TL.out + 150, TL.show, t) * (1 - seg(TL.go, TL.land, t)); pop.classList.toggle('prize', t >= TL.out && t < TL.land); card.classList.toggle('solo', t < TL.go + 170); card.style.setProperty('--lace', (1 - seg(TL.go + 40, TL.go + 400, t)).toFixed(3));
    if (t >= TL.out && !popped) { popped = true; from = scene.from(); card.classList.add('on'); scene.pop(from); }
    if (popped) {
      flight(t); setSum(SET.sum); // подарок всегда один, сумма в полёте не меняется
      if (t >= TL.show - 90 && !landed) { landed = true; bump = clock; scene.prize(spot()); navigator.vibrate?.(14); }
      if (t >= TL.land && S.landT < 0) S.landT = clock;
      fold(fm.children[0], seg(TL.f1, TL.f1 + 380, t)); fold(fm.children[1], seg(TL.f2, TL.f2 + 400, t));
    }
    if (t >= TL.end) settle();
  }
  const wp = phase === 'won' ? 1 : phase === 'spin' ? eO(seg(TL.f1, TL.f1 + 520, clock - T0)) : 0, W = $('wish').style; W.opacity = wp; W.visibility = wp ? 'visible' : 'hidden'; W.transform = wp < 1 ? `translateY(${10 * (1 - wp)}px)` : '';
  if (kodT >= 0) { const t = clock - kodT; if (wishOff) W.opacity = 1 - seg(KS.a, KS.sw - 40, t); else if (kodSw) W.transform = `translateY(${kodDy[1] * (1 - eIO(seg(KS.sw, KS.sw + 460, t)))}px)`; }
  if (roll) { const p = seg(roll.t, roll.t + 520, clock); setSum(p < 1 ? Math.round(lerp(roll.a, roll.b, eO(p)) / 10) * 10 : roll.b); if (p >= 1) roll = null; } // 500 → 1000
  if (bump >= 0) { const p = seg(0, 380, clock - bump); sumEl.style.transform = p < 1 ? `scale(${1 + .2 * Math.sin(p * Math.PI) * (1 - p * .4)}) rotate(${-3 * Math.sin(p * Math.PI)}deg)` : ''; if (p >= 1) bump = -1; }
}
const focus = e => { if (!MANUAL) e.focus({ preventScroll:true }); };
function settle() { phase = 'won'; G.cam = 1; $('veil').style.opacity = 0; pop.classList.remove('prize'); card.classList.remove('solo', 'flip'); card.style.setProperty('--lace', 0); setIntro(0); card.classList.add('on', 'done'); $('th').style.transform = 'none'; $('hit').setAttribute('data-won', ''); for (const f of [...fm.children, ...kod.children]) fold(f, 1); setSum(total()); if (S.landT < 0) S.landT = clock - 5000; focus($('title')); }
let spun = false; // шар крутят один раз за показ, но флаг надёжнее, чем вера в phase
function spin(dir) { if (phase === 'spin' || phase === 'won') return; if (!spun) { spun = true; say('spin'); } if (phase === 'intro') { T0 = -1e4; direct(); } phase = 'spin'; T0 = clock; popped = landed = false; S.dir = dir || 1; if (CALM) settle(); else scene.start(); }

/* ---------- отправка и экран с кодом: форма складывается под карточку, раскрывается код ---------- */
async function getCode(data) { // { code — её код, friend — код для подруги }; показ — образцы без отправки, на сайте — запрос на SET.endpoint
  if (DEMO) return { code:`HS-DEMO-${SET.sum}`, friend:data.friend && `HS-FRIEND-${SET.friendSum}` };
  const r = await fetch(SET.endpoint, { method:'POST', headers:{ 'Content-Type':'application/json' }, body:JSON.stringify(data) }); if (!r.ok) throw new Error(r.status); const j = await r.json(); if (!j.code || data.friend && !j.friend) throw new Error('нет кода'); return j;
}
const KS = { a:120, b:270, sw:490, c:890, d:730, end:1150 }; let kodOn = false, kodT = -1, kodTo = false, kodSw = false, kodDy = [0, 0], wishOff = false, codeBump = -1, message = '';
function kodText(phone, { code, friend }) {
  const s = money(SET.sum), fs = money(SET.friendSum), base = `${SET.site}/${LANG}/prague/`, [a, b] = (friend ? L.sentTwo : L.sent)[+!DEMO].split('{phone}'), o = document.createElement('button'); one('.code small').textContent = L.label[+!DEMO]; $('codeV').textContent = code; $('copy').textContent = L.copy;
  o.type = 'button'; o.className = 'lk'; o.textContent = L.other; o.onclick = () => kodGo(false); one('.small', kod).replaceChildren(a + phone.replace(/ /g, '\u00a0') + b + ' ', o);
  one('ol', kod).hidden = !!friend; $('howTwo').hidden = !friend; $('howTwo').textContent = L.howTwo.replace('{sum}', s); one('ol', kod).replaceChildren(...L.how.map(t => Object.assign(document.createElement('li'), { textContent:t.replace('{sum}', s) }))); one('.terms', kod).textContent = friend ? L.termsTwo : L.terms;
  $('book').href = `${base}booking/`; $('book').textContent = L.book;
  const F = $('friend'); F.hidden = !friend; if (!friend) return; one('b', F).textContent = L.friend[0].replace('{sum}', fs); one('span', F).textContent = L.friend[1]; one('small', F).textContent = DEMO ? L.label[0] : L.friendLabel; $('codeF').textContent = friend;
  const text = L.message.replace('{sum}', fs).replace('{code}', friend) + (DEMO ? ` (${L.label[0].toLowerCase()})` : ''), q = encodeURIComponent; message = text + '\n' + base; $('copyF').textContent = L.copy; // в показе и в сообщении видно, что код ненастоящий
  $('wa').href = `https://wa.me/?text=${q(message)}`; $('tg').href = `https://t.me/share/url?url=${q(base)}&text=${q(text)}`; $('wa').setAttribute('aria-label', L.friend[0].replace('{sum}', fs) + ', WhatsApp'); $('tg').setAttribute('aria-label', L.friend[0].replace('{sum}', fs) + ', Telegram'); // открывают приложение с готовым сообщением, остаётся выбрать, кому
}
/* Код делаем из самого номера: последние шесть цифр. Тогда он у каждой свой,
   выдавать руками ничего не нужно, а главное — по коду сразу видно, чей он:
   администратор ищет эти шесть цифр в базе и находит того, кто привёл.
   Выдуманный код ни на кого не укажет, так что подделать его бессмысленно. */
function myCode(e164) { return 'HS-' + e164.replace(/\D/g, '').slice(-6); }
function waUrl(phone, code) {
  const t = L.waMsg.replace('{sum}', money(SET.sum)).replace('{code}', code).replace('{phone}', phone);
  return `https://wa.me/${SET.wa}?text=${encodeURIComponent(t)}`;
}
function waScreen(phone, code) { // та же карточка, что и под код: код показываем сразу, его не нужно ждать
  const s = money(SET.sum), r = money(SET.refSum), base = `${SET.site}/${LANG}/prague/`, q = encodeURIComponent;
  const o = document.createElement('button');
  one('.code', kod).hidden = false; one('.code small', kod).textContent = L.label[1];
  $('codeV').textContent = code; $('copy').textContent = L.copy; one('ol', kod).hidden = false;
  o.type = 'button'; o.className = 'lk'; o.textContent = L.other; o.onclick = () => kodGo(false);
  const [a, b] = L.waCode.split('{phone}');
  one('.small', kod).replaceChildren(a + phone.replace(/ /g, '\u00a0') + b + ' ', o);
  one('ol', kod).replaceChildren(...L.waHow.map(t => Object.assign(document.createElement('li'),
    { textContent:t.replace('{sum}', s).replace('{ref}', r) })));
  $('howTwo').hidden = false; $('howTwo').textContent = L.refTerms;
  one('.terms', kod).textContent = L.terms;
  /* Кнопка ведёт на запись: WhatsApp уже открылся сам по нажатию «Получить код»,
     и дальше человеку нужно именно записаться — иначе скидкой не воспользуешься. */
  $('book').href = `${base}booking/`; $('book').textContent = L.book;
  /* Блок для подруги — как в исходной сборке: заголовок, код с кнопкой «Скопировать»
     и два мессенджера. Код тот же самый, её собственный: подруга называет его при записи,
     и по нему видно, кто привёл. «Скопировать» кладёт в буфер всё сообщение целиком —
     так его можно вставить и в Viber, и в SMS, и в Instagram. */
  const F = $('friend'); F.hidden = false; one('.code', F).hidden = false;
  one('b', F).textContent = L.friend[0].replace('{sum}', s); one('span', F).textContent = L.friend[1];
  one('small', F).textContent = L.friendLabel; $('codeF').textContent = code; $('copyF').textContent = L.copy;
  const text = L.message.replace('{sum}', s).replace('{code}', code); message = text + '\n' + base;
  $('wa').href = `https://wa.me/?text=${q(message)}`;
  $('tg').href = `https://t.me/share/url?url=${q(base)}&text=${q(text)}`;
  $('wa').setAttribute('aria-label', L.friend[0].replace('{sum}', s) + ', WhatsApp');
  $('tg').setAttribute('aria-label', L.friend[0].replace('{sum}', s) + ', Telegram');
}
function kodFit() { for (const e of [$('codeV'), $('codeF')]) { e.style.fontSize = ''; const w = e.offsetWidth, W = e.parentElement.clientWidth; if (w > W) e.style.fontSize = Math.floor(parseFloat(getComputedStyle(e).fontSize) * W / w * 10) / 10 + 'px'; } } // длинный код уменьшается, а не переносится
function kodSet(on) { const w = $('wish'), y = card.offsetTop, yw = w.offsetTop, hid = w.hidden; kodOn = on; fm.hidden = on; kod.hidden = !on; if (on) kodFit(); if (G.wide) { card.style.top = ''; card.style.top = wishTop(card.offsetHeight, card.offsetWidth, G.vh) + 'px'; } place(); if (on) scene.kod(G.cardTop); return [y - card.offsetTop, hid || w.hidden ? 0 : yw - w.offsetTop]; } // меняет содержимое карточки и ставит её на место; возвращает, где она была
function kodGo(to) { if (phase !== 'won' || kodT >= 0) return; card.classList.add('sw'); card.classList.remove('done'); if (to) { kodSet(true); wishOff = $('wish').hidden; kodSet(false); } else wishOff = false; kodTo = to; kodSw = false; kodT = clock; if (CALM) { kodSet(to); kodEnd(); } }
function kodEnd() { kodT = -1; G.kod = kodOn ? 1 : 0; card.classList.remove('sw'); card.classList.add('done'); card.style.transform = ''; for (const f of [...fm.children, ...kod.children]) fold(f, 1); busy(false); $('scroll').scrollTop = 0; focus(kodOn ? $('codeV') : tel); }
function kodStep() {
  if (codeBump >= 0) { const p = seg(0, 420, clock - codeBump); $('codeV').style.transform = p < 1 ? `scale(${1 + .12 * Math.sin(p * Math.PI) * (1 - p * .4)})` : ''; if (p >= 1) codeBump = -1; }
  if (kodT < 0) return; const t = clock - kodT; if (t >= KS.sw && !kodSw) { kodSw = true; kodDy = kodSet(kodTo); if (kodTo) { codeBump = clock + 260; const r = G.card; burst(r[0] + r[2] * .3, r[1] + $('th').offsetHeight + 50, 26, { v:300 }); } }
  const F = kodSw ? (kodOn ? kod : fm).children : (kodTo ? fm : kod).children, e = eIO(seg(KS.sw, KS.sw + 460, t)); if (kodSw) { fold(F[0], seg(KS.sw, KS.c, t)); fold(F[1], seg(KS.d, KS.end - 20, t)); } else { fold(F[1], 1 - seg(KS.a, KS.a + 200, t)); fold(F[0], 1 - seg(KS.b, KS.sw - 10, t)); }
  card.style.transform = kodSw && e < 1 ? `translateY(${kodDy[0] * (1 - e)}px)` : ''; G.kod = kodSw ? kodOn ? e : 1 - e : kodTo ? 0 : 1; if (t >= KS.end) kodEnd();
}
const busy = on => { const b = one('.btn', fm); b.disabled = on; b.textContent = on ? L.sending : L.send; };
fm.addEventListener('submit', async e => {
  e.preventDefault(); if (kodT >= 0 || one('.btn', fm).disabled) return; const a = number(tel.value), er = $('err'), bad = m => { er.textContent = m; tel.setAttribute('aria-invalid', 'true'); tel.focus(); };
  if (!a) return bad(L.err); tel.value = a.show; er.textContent = ''; tel.removeAttribute('aria-invalid'); busy(true);
  if (WA) { const c = myCode(a.e164); window.open(waUrl(a.show, c), '_blank', 'noopener'); waScreen(a.show, c); kodGo(true); say('done'); return; }
  try { kodText(a.show, await getCode({ phone:a.e164, friend:two(), lang:LANG })); kodGo(true); if (!DEMO) say('done'); } catch (x) { console.warn(x); busy(false); bad(L.fail); }
});
let friendSaid = false;
fm.addEventListener('change', e => {
  if (e.target.name !== 'friend') return; if (two() && !friendSaid) { friendSaid = true; say('friend'); }
  const b = $('sum'), w0 = b.offsetWidth; words(); // золотая часть плавно расширяется под новую сумму
  b.style.cssText = 'transition:none;width:auto;min-width:0'; const now = sumEl.textContent; sumEl.textContent = money(total()); const w1 = Math.max(b.offsetWidth, two() ? 0 : parseFloat(getComputedStyle(b).getPropertyValue('--w')) || 0); sumEl.textContent = now; b.style.cssText = `transition:none;width:${w0}px;min-width:0`; b.offsetWidth; b.style.cssText = `width:${w1}px;min-width:0`;
  if (CALM) setSum(total()); else { roll = { a:parseInt(shown), b:total(), t:clock }; bump = clock; if (two()) burst(G.card[0] + 90, G.th.y, 26, { v:340 }); }
  if (G.wide && phase === 'won') card.style.top = wishTop(card.offsetHeight, card.offsetWidth, G.vh) + 'px'; place();
});
tel.addEventListener('input', () => { $('err').textContent = ''; tel.removeAttribute('aria-invalid'); });
tel.addEventListener('blur', () => { const a = number(tel.value); if (a) tel.value = a.show; }); // видно, какой код страны подставлен
async function copy(text, b) { // без https буфера обмена нет: выделяем и копируем по-старому
  try { await navigator.clipboard.writeText(text); } catch { const t = document.createElement('textarea'); t.value = text; t.style.cssText = 'position:fixed;top:0;left:0;opacity:0'; document.body.append(t); t.select(); document.execCommand('copy'); t.remove(); b.focus({ preventScroll:true }); }
  const was = b.textContent; if (was === L.copied) return; b.textContent = L.copied; setTimeout(() => { b.textContent = was; }, 2200);
}
for (const id of ['wa', 'tg']) $(id).addEventListener('click', () => say('share')); // код ушёл подруге
$('copy').addEventListener('click', e => copy($('codeV').textContent, e.currentTarget));
$('copyF').addEventListener('click', e => copy(message, e.currentTarget)); // для подруги копируется всё сообщение: подойдёт для Viber, SMS, Instagram

/* ---------- управление: кнопка, касание шара, потянуть шар ---------- */
const hit = $('hit'); let d0 = null;
hit.addEventListener('pointerdown', e => { d0 = { x:e.clientX, y:e.clientY, lx:e.clientX, lt:performance.now(), v:0, m:0 }; hit.setPointerCapture(e.pointerId); });
hit.addEventListener('pointermove', e => { if (!d0) return; const n = performance.now(), dt = Math.max(8, n - d0.lt) / 1000; d0.v = lerp(d0.v, (e.clientX - d0.lx) / dt, .4); d0.lx = e.clientX; d0.lt = n; d0.m = Math.max(d0.m, Math.hypot(e.clientX - d0.x, e.clientY - d0.y)); if (!CALM) scene.drag(e.clientX - d0.x); });
const up = () => { if (!d0) return; const d = d0; d0 = null; scene.drop(); if (d.m < 8 || d.m > 40) spin(Math.sign(d.v) || 1); }; hit.addEventListener('pointerup', up); hit.addEventListener('pointercancel', () => { d0 = null; scene.drop(); });
$('go').addEventListener('click', () => spin());
pop.addEventListener('click', () => { const t = clock - T0; if (phase === 'spin' && t > TL.show + 250 && t < TL.go) T0 = clock - TL.go; }); // касание не заставляет ждать
addEventListener('keydown', e => { if (e.key === 'Escape') say('close'); });
addEventListener('resize', () => { if (phase === 'spin' || !innerWidth) return; if (kodT >= 0) { if (!kodSw) kodSet(kodTo); kodEnd(); } layout(); if (kodOn) { kodFit(); scene.kod(G.cardTop); } });

function step(ms) {
  clock += ms; const dt = Math.min(ms, 60) / 1000; direct(); kodStep(); const { vw, vh, dpr } = G; for (const c of [bg, fx]) { c.setTransform(dpr, 0, 0, dpr, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over'; c.clearRect(0, 0, vw, vh); }
  scene.draw(bg, phase === 'spin' ? clock - T0 : phase === 'won' ? 1e6 : -1, dt); drawBits(fx, dt, false); drawBits(bg, dt, true); drawConf(S.landT >= 0 ? bg : fx, dt);
}
let last = 0; const loop = n => { step(Math.min(60, n - last || 16)); last = n; requestAnimationFrame(loop); };
(async () => {
  if (DEMO && parent !== self && !QP.has('test')) return say('off'); // адрес отправки не вписан: образцы кодов видны только при проверке
  // сайт загружает попап заранее, пока окно закрыто и размера у него нет: какие картинки нужны, подсказывает ?k=d|m, раскладка ждёт настоящего размера
  const abc = 'Aač Щї ñ', need = () => innerWidth >= 720 && innerWidth / innerHeight >= 1.05 ? 'd' : 'm', k = innerWidth ? need() : QP.get('k') === 'd' ? 'd' : 'm';
  await Promise.all([document.fonts.load('600 40px "Cormorant Garamond"', abc), document.fonts.load('500 16px Jost', abc), scene.load(k)]); say('ready');
  while (!innerWidth || !innerHeight) await new Promise(r => { addEventListener('resize', r, { once:true }); setTimeout(r, 60); }); if (need() !== k) await scene.load(need());
  layout(); for (const f of fm.children) fold(f, 0); for (let i = 0; i < 90; i++) ball.sim(1 / 60); if (CALM) { ball.th = ball.w = 0; }
  const st = QP.get('state'); if (st || CALM) { T0 = -1e4; direct(); } if (QP.has('friend')) { fm.elements.friend.checked = true; words(); } if (st) settle(); if (st === 'code') { kodText('+420 700 000 000', await getCode({ friend:two() })); kodSet(true); kodEnd(); }
  window.ready = true; if (MANUAL) step(16); else requestAnimationFrame(loop); pop.classList.add('on');
})();
