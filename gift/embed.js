/* Праздничный попап Hi Sisters: окно, крестик и кнопка-шар на сайте. Одна строка перед </body> на страницах Праги:
   <script src="/gift/embed.js" data-path="/prague/" data-live defer></script>
   data-live   показывать всем. Без него попап виден только по ссылке с ?gift=test: так его проверяют на сайте до запуска
   data-test   показывать всем как проверку, с образцами кодов (для страницы показа)
   data-path   показывать только на страницах, в адресе которых есть этот кусок
   data-delay  через сколько мс открыть окно само, по умолчанию 1200; -1 — не открывать, только кнопка
   data-days   сколько дней не открывать само ещё раз тому, кто уже видел, по умолчанию 7; 0 — открывать всегда
   data-lang   язык; без него берётся из <html lang>
   Открыть своей кнопкой: HSGift.open(). */
(() => {
  const me = document.currentScript, D = me.dataset, base = new URL('.', me.src).href, SUM = '500\u00a0Kč'; // сумма на кнопке; в самом попапе суммы — в texts.js
  if (D.path && !location.pathname.includes(D.path) || window.HSGift) return;
  const test = 'test' in D || /[?&]gift=test\b/.test(location.search); if (!test && !('live' in D)) return console.info('Hi Sisters gift: выключен. Посмотреть — ?gift=test в адресе, включить для всех — data-live, см. INSTALL.txt');
  const W = { en:['Open your holiday gift', 'Close', 'Holiday gift from Hi Sisters'], cs:['Otevřít sváteční dárek', 'Zavřít', 'Sváteční dárek od Hi Sisters'], ru:['Открыть праздничный подарок', 'Закрыть', 'Праздничный подарок от Hi Sisters'],
    uk:['Відкрити святковий подарунок', 'Закрити', 'Святковий подарунок від Hi Sisters'], es:['Abrir tu regalo de Navidad', 'Cerrar', 'Regalo de Navidad de Hi Sisters'] };
  const l0 = (D.lang || document.documentElement.lang || 'en').slice(0, 2).toLowerCase(), lang = W[l0] ? l0 : 'en', [tOpen, tClose, tName] = W[lang];
  const delay = D.delay ? +D.delay : 1200, days = test ? 0 : D.days ? +D.days : 7, KEY = 'hs-gift', mem = { get() { try { return +localStorage.getItem(KEY) || 0; } catch { return 0; } }, set(d) { if (days) try { localStorage.setItem(KEY, Date.now() + d * 864e5); } catch {} } }; // до какого числа не открывать само
  const host = document.createElement('div'), R = host.attachShadow({ mode:'open' }); // стили сайта и попапа не мешают друг другу
  R.innerHTML = `<style>
*{box-sizing:border-box}button{font:inherit;color:inherit;border:0;background:none;padding:0;cursor:pointer;-webkit-tap-highlight-color:transparent}
dialog{position:fixed;inset:0;margin:auto;width:calc(100vw - 16px);height:calc(100vh - 16px);height:calc(100dvh - 16px);max-width:none;max-height:none;padding:0;border:0;border-radius:14px;overflow:hidden;background:#faf6ef;outline:none;box-shadow:0 30px 90px #05032480;overscroll-behavior:contain}
dialog::backdrop{background:rgb(10 7 56/.72)}
dialog[open]{transform-origin:50% -30%;animation:hang 1.5s both}dialog[open]::backdrop{animation:fade .5s both}
@keyframes hang{0%{transform:translateY(-115vh) rotate(-7deg);animation-timing-function:cubic-bezier(.3,.6,.4,1)}42%{transform:rotate(3.2deg);animation-timing-function:ease-in-out}62%{transform:rotate(-1.9deg);animation-timing-function:ease-in-out}80%{transform:rotate(.9deg);animation-timing-function:ease-in-out}100%{transform:none}}
@keyframes fade{from{opacity:0}}@keyframes come{from{opacity:0;transform:translateY(-14px) rotate(-9deg)}60%{transform:rotate(4deg)}}
iframe{display:block;width:100%;height:100%;border:0}
.x{position:absolute;top:8px;right:8px;z-index:1;width:44px;height:44px;border-radius:50%;background:#faf6efe0;color:#130b56;display:grid;place-items:center;box-shadow:0 2px 12px #0a073833}.x:hover{background:#fff}
.b{position:fixed;z-index:61;right:clamp(12px,2.2vw,26px);bottom:calc(var(--cart,0px) + clamp(18px,3vw,32px) + 60px);width:84px;text-align:center;filter:drop-shadow(0 8px 16px #0a073866);transform-origin:50% 0;animation:come .8s both}.b[hidden]{display:none}
.b img{display:block;width:84px;height:auto;transform-origin:50% 0;transition:transform .5s cubic-bezier(.3,1.8,.5,1)}.b:hover img{transform:rotate(6deg)}
.b span{position:relative;display:inline-block;margin-top:-19px;padding:4px 11px 5px;border-radius:99px;background:linear-gradient(118deg,#d6b57d,#f3e3bd 50%,#d6b57d);color:#0a0738;font:500 16px/1.15 Jost,system-ui,sans-serif;white-space:nowrap}
@media (max-width:720px){.b{bottom:calc(var(--cart,0px) + 128px + env(safe-area-inset-bottom))}}
@media (max-width:639px){.b{--cart:0px!important}.b,.b img{width:70px}.b span{margin-top:-16px;font-size:15px;padding:3px 9px 4px}}
.x:focus-visible,.b:focus-visible{outline:3px solid #d6b57d;outline-offset:2px}.b:focus-visible{border-radius:14px}
@media (min-width:640px) and (min-height:501px){dialog{width:min(100vw - 48px,560px);height:min(100vh - 48px,900px)}}
@media (min-width:900px) and (min-height:501px) and (min-aspect-ratio:1/1){dialog{width:min(100vw - 64px,1040px);height:min(100vh - 64px,680px)}}
@media (prefers-reduced-motion:reduce){dialog[open]{animation:fade .5s both}.b{animation:fade .5s both}.b img{transition:none}.b:hover img{transform:none}}
</style>
<dialog tabindex="-1" autofocus aria-label="${tName}"><button type="button" class="x" aria-label="${tClose}"><svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M2 2l14 14M16 2L2 16"/></svg></button><iframe title="${tName}" allow="clipboard-write"></iframe></dialog>
<button type="button" class="b" aria-label="${tOpen}, ${SUM}" hidden><img src="${base}img/knopka.webp" width="84" height="108" alt=""><span aria-hidden="true">${SUM}</span></button>`;
  // Счётчик. На сайте стоит GA4 через gtag; если его нет — кладём в dataLayer, если нет и его — молчим.
  // В режиме проверки (?gift=test, data-test) ничего не отправляем, чтобы свои же показы не попали в статистику.
  const track = (n, p) => { if (test) return console.info('Hi Sisters gift:', n, p || {});
    try { if (typeof window.gtag === 'function') window.gtag('event', n, p || {});
      else (window.dataLayer = window.dataLayer || []).push(Object.assign({ event:n }, p)); } catch {} };
  let got = false; // дошёл ли человек до кода — нужно, чтобы отличить уход с кодом от ухода без
  const d = R.querySelector('dialog'), f = R.querySelector('iframe'), b = R.querySelector('.b'), root = document.documentElement; let ready, wait = new Promise(r => { ready = r; }), was = '';
  const fill = () => { if (!f.src) f.src = `${base}popup.html?lang=${lang}&k=${innerWidth >= 900 && innerHeight >= 501 && innerWidth >= innerHeight ? 'd' : 'm'}${test ? '&test=1' : ''}`; }; // картинки грузятся, пока окно ещё закрыто
  function open(how) { fill(); if (d.open) return; track('gift_open', { method:how || 'api' }); b.hidden = true; was = root.style.overflow; root.style.overflow = 'hidden'; d.showModal(); d.focus(); mem.set(days); } // фокус на само окно, иначе вокруг крестика сразу светится рамка
  d.addEventListener('close', () => { root.style.overflow = was; b.hidden = false; track('gift_close', { got_code:got ? 1 : 0 }); });
  d.addEventListener('click', e => { if (e.target === d || e.target.closest('.x')) d.close(); }); b.addEventListener('click', () => open('button')); // мимо окна или крестик; Esc на самом окне обрабатывает браузер
  addEventListener('message', e => { if (e.source !== f.contentWindow || !e.data) return; if (e.data.hs === 'ready') ready(); if (e.data.hs === 'close') d.close(); if (e.data.hs === 'done') { got = true; mem.set(90); track('gift_code'); } if (e.data.hs === 'spin') track('gift_spin'); if (e.data.hs === 'friend') track('gift_friend'); if (e.data.hs === 'share') track('gift_share'); if (e.data.hs === 'off') { d.close(); d.showModal = () => {}; host.remove(); console.warn('Hi Sisters gift: в texts.js не вписан endpoint, попап не показан'); } });
  if (document.querySelector('.cart-fab')) b.style.setProperty('--cart', '62px'); // шар стоит над кнопками сайта: «Записаться», «Наверх», а в косметике ещё и над корзиной
  document.body.append(host); window.HSGift = { open, close:() => d.close() };
  if (delay < 0 || days && mem.get() > Date.now()) { b.hidden = false; return; }
  const sleep = ms => new Promise(r => setTimeout(r, ms)), go = () => { fill(); Promise.all([sleep(delay), Promise.race([wait, sleep(6000)])]).then(() => open('auto')); }; // открывается, когда картинки готовы; слишком медленно — всё равно открывается
  if (document.readyState === 'complete') go(); else addEventListener('load', go);
})();
