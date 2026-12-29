// The names beside the figure, as in an anatomical atlas: two columns of buttons left and right of it, a thin line from each
// to its point on the skin. Pure geometry, no DOM: which side a name stands on, how high, and where its point is.
import { PARTS } from './parts.js';

export const GAP = 10; // between two names, px: the smallest gap between touch targets

export const viewOf = (z) => { const p = PARTS[z.part]; return !p ? null : Math.abs(p.v.th) > 3 ? 'back' : p.g === 'face' ? 'face' : 'front'; };

const OWN = { scalp: { a: [0, 1.735, 0.1] } }; // the crown is not seen from the front: its point stands on the hair above the forehead

/** The point of every zone: several zones on one part stand a little lower one after another. Top of the figure first. */
export function anchors(zones, view) {
  const seen = {};
  return zones.map((z) => {
    const p = OWN[z.part] || PARTS[z.part], k = seen[z.part] = (seen[z.part] ?? -1) + 1;
    return { id: z.id, x: Math.abs(p.a[0]), y: p.a[1] - k * (view === 'face' ? 0.018 : 0.085), z: p.a[2] };
  }).sort((a, b) => b.y - a.y);
}

/** Tops of one column: every name as near to the height of its point as the others allow (isotonic regression). */
export function stack(items, lo, hi) {
  let off = 0;
  const blocks = [];
  for (const it of items) {
    let b = { sum: it.want - it.h / 2 - off, n: 1 };
    while (blocks.length && blocks.at(-1).sum / blocks.at(-1).n > b.sum / b.n) { const a = blocks.pop(); b = { sum: a.sum + b.sum, n: a.n + b.n }; }
    blocks.push(b);
    it.off = off; off += it.h + GAP;
  }
  const max = Math.max(lo, hi - (off - GAP));
  let i = 0;
  for (const b of blocks) for (let k = 0; k < b.n; k++, i++) items[i].top = Math.round(Math.min(max, Math.max(lo, b.sum / b.n)) + items[i].off);
}
const tall = (l) => l.reduce((s, i) => s + i.h + GAP, -GAP);
// how far the names are from their points; two points close together on one arm or leg are better on different sides
const miss = (l) => l.reduce((s, i, k) => s + Math.abs(i.top + i.h / 2 - i.want) + (k && i.want - l[k - 1].want < 26 ? 70 : 0), 0);

/**
 * Which name goes left and which right. `box` = { left: [top, bottom], right: [top, bottom] }, px.
 * Names alternate from the top; then single names change sides while that brings the names nearer to their points.
 * Returns false when they do not all fit.
 */
export function place(items, box) {
  const L = [], R = [];
  const room = { L: box.left[1] - box.left[0], R: box.right[1] - box.right[0] };
  const set = (side) => { const l = side === 'L' ? L : R; l.sort((a, b) => a.want - b.want || a.i - b.i); const [lo, hi] = side === 'L' ? box.left : box.right; stack(l, lo, hi); };
  const cost = () => { set('L'); set('R'); return miss(L) + miss(R) + 1e4 * (Math.max(0, tall(L) - room.L) + Math.max(0, tall(R) - room.R)); };
  items.forEach((it, i) => { it.i = i; (i % 2 ? L : R).push(it); });
  let best = cost();
  for (let round = 0; round < 6; round++) {
    let moved = false;
    for (const it of items) {
      const from = L.includes(it) ? L : R, to = from === L ? R : L;
      from.splice(from.indexOf(it), 1); to.push(it);
      const c = cost();
      if (c < best - 1) { best = c; moved = true; } else { to.splice(to.indexOf(it), 1); from.push(it); }
    }
    if (!moved) break;
  }
  cost();
  L.forEach((i) => { i.side = 'L'; }); R.forEach((i) => { i.side = 'R'; });
  return tall(L) <= room.L + 1 && tall(R) <= room.R + 1;
}

/** The point on the skin for a name on this side: a part that exists twice uses the nearer arm or leg. */
export function pointFor(a, side, view) {
  const right = side === 'R', sign = (view === 'back') === right ? -1 : 1; // from behind the left and the right change places
  return [a.x > 0.012 ? a.x * sign : 0, a.y, a.z]; // the body is the same on both sides
}
