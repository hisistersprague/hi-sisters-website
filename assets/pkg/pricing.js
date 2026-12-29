// Package maths: lines, minute packages for electrolysis, ready bundles, discount by the number of zones.
// Pure functions, no DOM.

// laser sessions for a zone when a course is chosen
export function sessionsFor(zone, course) {
  if (!course || course <= 1 || !zone || !zone.sessions) return 1;
  return Math.min(zone.sessions.max || course, Math.max(zone.sessions.min || 1, course));
}

// cheapest way to buy `minutes` of electrolysis in one area: per minute, or minute packages (plus per-minute remainder)
export function electroPrice(minutes, electro, area) {
  const e = electro || {};
  const ppm = Number((area && e.rates && e.rates[area]) || e.pricePerMinute) || 0;
  const base = minutes * ppm;
  if (!minutes) return { minutes: 0, base: 0, price: 0, packs: [], rest: 0, ppm, area };
  const packs = (e.packages || []).filter(p => p.minutes > 0 && p.price > 0 && (!p.area || !area || p.area === area)).sort((a, b) => a.minutes - b.minutes);
  let best = { minutes, base, price: base, packs: [], rest: minutes, ppm, area };
  // a) one package that covers everything
  for (const p of packs) if (p.minutes >= minutes) { if (ppm === 0 || p.price < best.price) best = { ...best, price: p.price, packs: [p], rest: 0 }; break; }
  // b) the biggest packages first, the rest per minute
  let left = minutes, sum = 0; const used = [];
  for (const p of [...packs].reverse()) while (left >= p.minutes) { left -= p.minutes; sum += p.price; used.push(p); }
  if (used.length && (ppm > 0 || left === 0) && sum + left * ppm <= best.price) best = { ...best, price: sum + left * ppm, packs: used, rest: left };
  return best;
}

// items: [{ key, dir, zoneId, serviceId?, title, price|null, priceFrom?, minutes?, sessions? }]
export function computePackage(items, { rules = [], bundles = [], electro = null, course = 1, zonesById = {} } = {}) {
  const lines = [];
  const electroMin = {};
  for (const it of items) {
    if (it.dir === 'electro') { const a = it.area || ''; electroMin[a] = (electroMin[a] || 0) + (Number(it.minutes) || 0); lines.push({ ...it, kind: 'electro', amount: null }); continue; }
    if (it.dir === 'injection' || it.price == null) { lines.push({ ...it, kind: 'consult', amount: null }); continue; }
    const n = it.dir === 'laser' ? sessionsFor(zonesById[it.zoneId], course) : 1;
    lines.push({ ...it, kind: 'priced', sessions: n, amount: it.price * n });
  }
  const priced = lines.filter(l => l.kind === 'priced');
  const subtotalPriced = priced.reduce((s, l) => s + l.amount, 0);
  const pct = n => rules.filter(r => n >= r.minItems).reduce((m, r) => Math.max(m, r.percent), 0);

  // A: percent on every priced line
  const pA = pct(priced.length);
  const totalA = subtotalPriced - Math.round((subtotalPriced * pA) / 100);
  // B: ready bundles first (largest saving), percent on what is left
  const laserIds = new Set(priced.filter(l => l.dir === 'laser').map(l => l.zoneId));
  const cand = bundles.map(b => {
    if (!b.zones || !b.zones.length || !b.zones.every(z => laserIds.has(z))) return null;
    const ls = b.zones.map(z => priced.find(l => l.dir === 'laser' && l.zoneId === z));
    const n = Math.min(...ls.map(l => l.sessions));
    const full = ls.reduce((s, l) => s + l.amount, 0), price = ls.reduce((s, l) => s + l.price * (l.sessions - n), 0) + b.price * n;
    return full > price ? { bundle: b, save: full - price, zones: b.zones } : null;
  }).filter(Boolean).sort((a, b) => b.save - a.save);
  const taken = new Set(), appliedB = [];
  for (const c of cand) { if (c.zones.some(z => taken.has(z))) continue; c.zones.forEach(z => taken.add(z)); appliedB.push(c); }
  const rest = priced.filter(l => !(l.dir === 'laser' && taken.has(l.zoneId)));
  const restSum = rest.reduce((s, l) => s + l.amount, 0), pB = pct(rest.length);
  const bundleSave = appliedB.reduce((s, c) => s + c.save, 0);
  const totalB = subtotalPriced - bundleSave - Math.round((restSum * pB) / 100);

  const useB = appliedB.length > 0 && totalB < totalA;
  const percent = useB ? pB : pA;
  const percentSave = useB ? Math.round((restSum * pB) / 100) : Math.round((subtotalPriced * pA) / 100);
  const parts = Object.entries(electroMin).filter(([, m]) => m > 0).map(([a, m]) => electroPrice(m, electro, a || null));
  const el = { parts, minutes: parts.reduce((s, p) => s + p.minutes, 0), base: parts.reduce((s, p) => s + p.base, 0), price: parts.reduce((s, p) => s + p.price, 0) };
  const subtotal = subtotalPriced + el.base;
  const total = (useB ? totalB : totalA) + el.price;

  // the next step of the discount, to invite one more zone
  const next = rules.filter(r => r.minItems > priced.length && r.percent > pA).sort((a, b) => a.minItems - b.minItems)[0] || null;
  return {
    lines, count: items.length, pricedCount: priced.length,
    subtotal, percent, percentSave,
    bundles: useB ? appliedB.map(c => ({ id: c.bundle.id, title: c.bundle.title, save: c.save })) : [],
    electro: el, total, saving: subtotal - total,
    next: next ? { need: next.minItems - priced.length, percent: next.percent } : null,
    hasConsult: lines.some(l => l.kind === 'consult'),
  };
}
