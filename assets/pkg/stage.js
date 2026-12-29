// The 3D stage of the package builder: porcelain mannequin, studio light, orbit camera with fly-to, zone glow.
// Everything created here is disposed in dispose().
import * as THREE from 'three';
import { PARTS, partWeight } from './parts.js';

const ASSETS = new URL('./assets/', import.meta.url).href;
const FOV = 28;
const TAN = Math.tan((FOV * Math.PI) / 360);
const ease = t => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const VIEWS = {
  body: { t: [0, 0.885, 0], th: 0.38, ph: 1.5, span: 2.02 },
  face: { t: [0, 1.55, 0], th: 0.32, ph: 1.5, span: 0.66 },
};

async function loadMesh(name) {
  const res = await fetch(ASSETS + name);
  if (!res.ok) throw new Error('figure ' + res.status);
  const buf = await res.arrayBuffer();
  const hl = new DataView(buf).getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl)));
  const n = head.v, box = head.box;
  let off = 4 + hl;
  const p16 = new Uint16Array(buf, off, n * 3); off += (n * 3 + (n % 2 ? 1 : 0)) * 2;
  const n8 = new Int8Array(buf, off, n * 4); off += n * 4;
  // the hair: 16-bit indices, one more byte per vertex (0 at the hairline, 255 inside) and a second place for every vertex, on the full figure
  const idx = head.i16 ? new Uint16Array(buf, off, head.i) : new Uint32Array(buf, off, head.i); off += head.i * (head.i16 ? 2 : 4);
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), ao = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    for (let a = 0; a < 3; a++) {
      pos[i * 3 + a] = box[a] + (p16[i * 3 + a] / 65535) * (box[a + 3] - box[a]);
      nor[i * 3 + a] = n8[i * 4 + a] / 127;
    }
    ao[i] = n8[i * 4 + 3] / 127;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  g.setAttribute('aAO', new THREE.BufferAttribute(ao, 1));
  const glow = new THREE.BufferAttribute(new Float32Array(n * 2), 2);
  glow.setUsage(THREE.DynamicDrawUsage);
  g.setAttribute('aGlow', glow);
  g.setIndex(new THREE.BufferAttribute(idx.slice(), 1));
  g.computeBoundingSphere(); g.computeBoundingBox();
  if (head.rim) { g.userData.rim = Float32Array.from(new Uint8Array(buf, off, n), v => v / 255); off += n; }
  if (head.box2) {
    off += off % 2;
    const q16 = new Uint16Array(buf, off, n * 3), b = head.box2, p2 = new Float32Array(n * 3), g2 = new THREE.BufferGeometry();
    for (let i = 0; i < p2.length; i++) p2[i] = b[i % 3] + (q16[i] / 65535) * (b[(i % 3) + 3] - b[i % 3]);
    g2.setAttribute('position', new THREE.BufferAttribute(p2, 3));
    for (const k of ['normal', 'aAO', 'aGlow']) g2.setAttribute(k, g.attributes[k]); // everything else is shared
    g2.setIndex(g.index); g2.computeBoundingSphere();
    g.userData.onBody = g2;
  }
  return g;
}

function softTexture(stops, size = 256) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const x = c.getContext('2d');
  const g = x.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  stops.forEach(([o, col]) => g.addColorStop(o, col));
  x.fillStyle = g; x.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// a small studio for reflections: night walls, one big warm softbox, a peach strip behind, a cool fill
function studioEnv(renderer) {
  const s = new THREE.Scene();
  const mk = (geo, color, k, pos, look) => {
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k), side: THREE.DoubleSide }));
    m.position.set(...pos); if (look) m.lookAt(...look); s.add(m); return m;
  };
  mk(new THREE.BoxGeometry(12, 12, 12), '#0c1440', 1, [0, 0, 0]).material.side = THREE.BackSide;
  mk(new THREE.PlaneGeometry(5, 4), '#ffe8d0', 4.2, [-3, 4, 4], [0, 1, 0]);       // key softbox
  mk(new THREE.PlaneGeometry(2.2, 5), '#f0bfa0', 5, [4.2, 2, -3.4], [0, 1, 0]);   // peach strip, behind right
  mk(new THREE.PlaneGeometry(1.6, 5), '#e8c98f', 3.2, [-4.4, 2, -3], [0, 1, 0]);  // gold strip, behind left
  mk(new THREE.PlaneGeometry(6, 3), '#ffd9c0', 0.7, [4, 1, 4], [0, 1, 0]);        // warm fill
  mk(new THREE.PlaneGeometry(8, 8), '#27357a', 0.8, [0, -3, 0], [0, 0, 0]);       // floor bounce
  const pm = new THREE.PMREMGenerator(renderer);
  const rt = pm.fromScene(s, 0.035);
  s.traverse(o => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
  pm.dispose();
  return rt;
}

export function webglAvailable() {
  try {
    const c = document.createElement('canvas');
    return !!(window.WebGL2RenderingContext && c.getContext('webgl2')) || !!c.getContext('webgl');
  } catch { return false; }
}

// two figures: the woman (body.bin, bust.bin) and the man (body-m.bin, bust-m.bin); the man is loaded when first asked for
const loadFigure = g => Promise.all([loadMesh(`body${g === 'm' ? '-m' : ''}.bin`), loadMesh(`bust${g === 'm' ? '-m' : ''}.bin`)]);

// The hair (trial 23.12.2026, for both figures since 27.12.2026): hair.bin, the woman's low bun, and hair-m.bin, the man's
// short haircut, a separate mesh over the untouched bust and body (scripts/package-hair.mjs).
// It loads beside the figure and never holds it up. No file, no hair: the screen works without it.
// To compare with the bald figures: #/s/package?hair=0.
const hairAsked = () => new URLSearchParams(location.hash.split('?')[1] || '').get('hair') !== '0';
const loadHair = g => loadMesh(`hair${g === 'm' ? '-m' : ''}.bin`).catch(e => { console.warn('[package] no hair', e.message); return null; });

export async function createStage(host, { reducedMotion = false, onTap, onFrame, onInteract, onHair, figure = 'f' } = {}) {
  let fig = figure === 'm' ? 'm' : 'f';
  // hairs: what has arrived; hairWait: what is on the way
  const withHair = hairAsked(), hairs = {}, hairWait = {};
  const askHair = g => { if (withHair && !hairWait[g]) hairWait[g] = loadHair(g).then(geo => { hairs[g] = geo; }); return hairWait[g]; };
  askHair(fig);
  const cache = { [fig]: loadFigure(fig) };
  const [bodyGeo, bustGeo] = await cache[fig];
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.02;
  renderer.setClearColor(0x000000, 0);
  const canvas = renderer.domElement;
  canvas.className = 'pkg-canvas';
  (host.querySelector('.pkg-bg') || { after: n => host.prepend(n) }).after(canvas);

  const scene = new THREE.Scene();
  const envRT = studioEnv(renderer);
  scene.environment = envRT.texture;
  scene.environmentIntensity = 0.5;
  const camera = new THREE.PerspectiveCamera(FOV, 1, 0.05, 40);

  // ----- light -----
  const key = new THREE.DirectionalLight('#fff0e0', 2.1); key.position.set(-2.6, 2.6, 2.6);
  const fill = new THREE.HemisphereLight('#f3ecff', '#1a1f4e', 0.3);
  const rimR = new THREE.DirectionalLight('#f4b08c', 4.2); rimR.position.set(2.4, 1.6, -3.2);
  const rimL = new THREE.DirectionalLight('#eccb8c', 2.6); rimL.position.set(-3.0, 1.0, -2.8);
  const front = new THREE.DirectionalLight('#ffe0c8', 0.3); front.position.set(1.8, 0.9, 3);
  scene.add(key, fill, rimR, rimL, front);

  // ----- figure material: satin porcelain + zone glow -----
  const uni = {
    uTime: { value: 0 },
    uSel: { value: new THREE.Color('#f0c988') },
    uFoc: { value: new THREE.Color('#ffd9b4') },
    uRim: { value: new THREE.Color('#f3bfa2') },
    uEdge: { value: 1 },
    uDim: { value: 0 },
  };
  const skin = new THREE.MeshPhysicalMaterial({
    color: '#f2ebe3', roughness: 0.42, metalness: 0, clearcoat: 0.32, clearcoatRoughness: 0.42,
    sheen: 0.55, sheenRoughness: 0.5, sheenColor: new THREE.Color('#f2c9b4'),
  });
  // the hair is the same porcelain, a warmer and darker glaze: the same shader, so it dims and glows with the figure
  const lock = withHair && new THREE.MeshPhysicalMaterial({
    color: '#c4bab1', roughness: 0.46, metalness: 0, clearcoat: 0.3, clearcoatRoughness: 0.42,
    sheen: 0.4, sheenRoughness: 0.5, sheenColor: new THREE.Color('#ecd2c4'),
  });
  const porcelain = sh => {
    Object.assign(sh.uniforms, uni);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float aAO;\nattribute vec2 aGlow;\nvarying float vAO;\nvarying vec2 vGlow;\nvarying vec3 vObj;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvAO = aAO; vGlow = aGlow; vObj = position;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform float uTime;\nuniform vec3 uSel;\nuniform vec3 uFoc;\nuniform vec3 uRim;\nuniform float uEdge;\nuniform float uDim;\nvarying float vAO;\nvarying vec2 vGlow;\nvarying vec3 vObj;')
      .replace('#include <color_fragment>', `#include <color_fragment>
        // the Rodin figure (17.12.2026) has sculpted lids and lips: no painted lines any more
        float pkgAO = smoothstep(0.0, 1.0, vAO);
        diffuseColor.rgb *= mix(vec3(0.55, 0.47, 0.56), vec3(1.0), pkgAO);
        // zone look (chosen 17.12.2026): the zone is filled with a warm rose and outlined in gold,
        // the rest of the figure goes into the night while a zone is lit
        float pkgLit = smoothstep(0.35, 0.65, max(vGlow.x, vGlow.y));
        diffuseColor.rgb = mix(diffuseColor.rgb * mix(vec3(1.0), vec3(0.4, 0.42, 0.6), uDim),
                               mix(diffuseColor.rgb, vec3(0.84, 0.47, 0.37), 0.66), pkgLit);`)
      .replace('#include <opaque_fragment>', `
        float pkgFr = pow(1.0 - saturate(dot(normalize(vViewPosition), normal)), 2.6);
        float pkgPulse = 0.5 + 0.5 * sin(uTime * 2.2);
        float sel = vGlow.x, foc = vGlow.y;
        // the gold line follows the 0.5 level of the weight; a flat patch (all one value while the glow fades in) has none
        float fS = fwidth(sel), fF = fwidth(foc);
        float selEdge = (1.0 - smoothstep(0.0, fS * 1.6 + 0.02, abs(sel - 0.5))) * smoothstep(0.0, 0.002, fS);
        float focEdge = (1.0 - smoothstep(0.0, fF * 1.6 + 0.02, abs(foc - 0.5))) * smoothstep(0.0, 0.002, fF);
        vec3 pkgGold = vec3(1.0, 0.7, 0.32);
        outgoingLight *= 1.0 - 0.25 * uDim * (1.0 - pkgLit);
        // the sheen and the reflections would wash the fill out to cream: tint the whole light inside the zone
        outgoingLight *= mix(vec3(1.0), vec3(1.0, 0.72, 0.6), pkgLit * 0.75);
        outgoingLight += uFoc * foc * pkgFr * 0.2 + uRim * pkgFr * 0.3 * pkgAO * (1.0 - 0.7 * uDim * (1.0 - pkgLit));
        // the gold line replaces the light under it, so it stays gold and does not burn out to white
        outgoingLight = mix(outgoingLight, pkgGold * (0.95 + 0.25 * pkgPulse), max(selEdge * 0.8, focEdge));
        #include <opaque_fragment>`);
  };
  skin.onBeforeCompile = porcelain;
  if (lock) lock.onBeforeCompile = porcelain;
  // a soft halo outside the silhouette where a zone glows (cheap stand-in for bloom)
  const halo = new THREE.ShaderMaterial({
    uniforms: uni, transparent: true, depthWrite: false, side: THREE.BackSide, blending: THREE.AdditiveBlending,
    vertexShader: `attribute vec2 aGlow; varying float vG; varying float vF; uniform float uTime;
      void main(){ float g = max(aGlow.x * 0.55, aGlow.y); vG = g; vF = aGlow.y;
        vec3 p = position + normal * (0.011 * g);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`,
    fragmentShader: `uniform vec3 uSel; uniform vec3 uFoc; uniform float uTime; varying float vG; varying float vF;
      void main(){ float a = vG * vG * (0.34 + 0.1 * sin(uTime * 2.2)); gl_FragColor = vec4(mix(uSel, uFoc, vF) * a, a); }`,
  });

  const figures = {};
  for (const [name, geo] of [['body', bodyGeo], ['face', bustGeo]]) {
    const grp = new THREE.Group();
    grp.add(new THREE.Mesh(geo, skin));
    if (name === 'body') grp.add(new THREE.Mesh(geo, halo)); // not on the bust: pushed out, the lids, nostrils and lips poke through the face
    grp.visible = false; scene.add(grp);
    const n = geo.attributes.position.count;
    figures[name] = { grp, geo, mesh: grp.children[0], cur: geo.attributes.aGlow.array, target: new Float32Array(n * 2), busy: false, lit: 0 };
  }

  // the hair sits on the bust and on the full figure; the whole of it is the zone «scalp», its edge is the hairline
  let hair = null, lastGlow = [[], null], disposed = false;
  if (withHair) {
    const mk = () => { const m = new THREE.Mesh(new THREE.BufferGeometry(), lock); m.visible = false; scene.add(m); return m; }; // no halo: pushed out along the carved strands it frays
    hair = { body: mk(), face: mk(), of: null, rim: null, cur: null, target: null, busy: false };
  }
  const hairOn = () => !!hair && !!hair.of && hair.of === fig;
  // puts on the hair of the figure on the stage, or takes it off while that hair is on the way
  function wear() {
    if (!hair || disposed) return;
    const geo = hairs[fig] || null;
    if (geo && hair.of !== fig) {
      hair.of = fig; hair.face.geometry = geo; hair.body.geometry = geo.userData.onBody || geo;
      hair.geo = geo; hair.rim = geo.userData.rim; hair.cur = geo.attributes.aGlow.array; hair.target = new Float32Array(hair.cur.length);
      hair.cur.fill(0); geo.attributes.aGlow.needsUpdate = true; hair.busy = false;
      setGlow(...lastGlow);
    } else if (!geo) askHair(fig)?.then(() => { if (hairs[fig] && hair.of !== fig) { wear(); onHair && onHair(); } });
    hair.face.visible = figures.face.grp.visible && hairOn(); hair.body.visible = figures.body.grp.visible && hairOn();
  }

  // ----- plinth, floor light, contact shadow, bust stand -----
  const deco = new THREE.Group(); scene.add(deco);
  const navy = new THREE.MeshStandardMaterial({ color: '#1a2768', roughness: 0.32, metalness: 0.35 });
  const gold = new THREE.MeshStandardMaterial({ color: '#d9b77e', roughness: 0.3, metalness: 0.75, emissive: '#3a2a12' });
  const plinth = new THREE.Mesh(new THREE.CylinderGeometry(0.44, 0.455, 0.036, 96), navy); plinth.position.y = -0.019;
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.441, 0.0035, 12, 128), gold); ring.rotation.x = Math.PI / 2; ring.position.y = -0.001;
  const texShadow = softTexture([[0, 'rgba(4,7,30,.78)'], [0.45, 'rgba(4,7,30,.36)'], [1, 'rgba(4,7,30,0)']]);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.5), new THREE.MeshBasicMaterial({ map: texShadow, transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2; shadow.position.set(0, 0.0015, 0.02);
  const texPool = softTexture([[0, 'rgba(244,196,160,.34)'], [0.4, 'rgba(120,130,230,.12)'], [1, 'rgba(120,130,230,0)']]);
  const pool = new THREE.Mesh(new THREE.PlaneGeometry(3.4, 3.4), new THREE.MeshBasicMaterial({ map: texPool, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
  pool.rotation.x = -Math.PI / 2; pool.position.y = -0.04;
  const bodyDeco = new THREE.Group(); bodyDeco.add(plinth, ring, shadow, pool); deco.add(bodyDeco);
  const stand = new THREE.Group();
  // the column meets the flat underside of the bust (y 1.35 for the Rodin busts)
  const col = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.05, 0.12, 48), gold);
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.135, 0.02, 64), navy);
  const baseRing = new THREE.Mesh(new THREE.TorusGeometry(0.13, 0.0022, 10, 96), gold); baseRing.rotation.x = Math.PI / 2;
  const placeStand = geo => { const y = geo.boundingBox.min.y; col.position.y = y - 0.061; base.position.y = y - 0.13; baseRing.position.y = y - 0.12; };
  placeStand(bustGeo);
  stand.add(col, base, baseRing); stand.visible = false; deco.add(stand);

  // ----- a little dust in the light -----
  let dust = null, texDust = null;
  if (!reducedMotion) {
    const N = 64, p = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) { const a = Math.random() * 6.283, r = 0.35 + Math.random() * 0.9; p[i * 3] = Math.cos(a) * r; p[i * 3 + 1] = Math.random() * 2; p[i * 3 + 2] = Math.sin(a) * r; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3));
    texDust = softTexture([[0, 'rgba(255,230,205,1)'], [0.4, 'rgba(255,220,190,.35)'], [1, 'rgba(255,220,190,0)']], 64);
    dust = new THREE.Points(g, new THREE.PointsMaterial({ size: 0.016, map: texDust, transparent: true, opacity: 0.42, depthWrite: false, blending: THREE.AdditiveBlending, sizeAttenuation: true }));
    scene.add(dust);
  }

  // ----- camera rig -----
  let mode = 'body', want = fig;
  const cam = { th: VIEWS.body.th, ph: VIEWS.body.ph, span: VIEWS.body.span, t: new THREE.Vector3(...VIEWS.body.t) };
  let tween = null, swapAt = null;
  const inset = { l: 0, t: 0, r: 0, b: 0 }, insetTo = { l: 0, t: 0, r: 0, b: 0 };
  let W = 1, H = 1, lastTouch = performance.now(), focused = false, spin = !reducedMotion;
  const limits = () => (mode === 'face' ? { min: 0.2, max: 0.8 } : { min: 0.42, max: 2.3 });

  function applyCamera() {
    const iw = Math.max(120, W - inset.l - inset.r), ih = Math.max(120, H - inset.t - inset.b);
    // distance that frames `span` metres in the free area (height first, then width for narrow areas)
    // a focused zone gets air around it: it uses 4/5 of the free area, so it never touches the tabs or the card
    const span = cam.span * (1 + 0.24 * zoomPad);
    const need = Math.max(span / ih, (span * (mode === 'face' ? 0.86 : 0.5)) / iw);
    const dist = (need * H) / (2 * TAN);
    const sp = Math.sin(cam.ph);
    camera.position.set(cam.t.x + dist * sp * Math.sin(cam.th), cam.t.y + dist * Math.cos(cam.ph), cam.t.z + dist * sp * Math.cos(cam.th));
    camera.lookAt(cam.t);
    const sx = (inset.l - inset.r) / 2, sy = (inset.t - inset.b) / 2;
    camera.setViewOffset(W, H, -sx, -sy, W, H);
  }
  let zoomPad = 0;
  function fly(to, ms = 1100) {
    const from = { th: cam.th, ph: cam.ph, span: cam.span, t: cam.t.clone() };
    let dth = ((to.th - from.th + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    const target = { th: from.th + dth, ph: to.ph ?? 1.5, span: to.span, t: new THREE.Vector3(...to.t) };
    if (reducedMotion) ms = 1;
    tween = { from, to: target, t0: performance.now(), ms };
  }
  function showMode(m) {
    figures.body.grp.visible = m === 'body'; figures.face.grp.visible = m === 'face';
    wear();
    bodyDeco.visible = m === 'body'; stand.visible = m === 'face'; uni.uEdge.value = m === 'face' ? 0 : 1;
  }
  // ----- glow -----
  // the hair takes the zone «scalp» over from the skin under it; returns how it is lit (0, 1 chosen, 2 in focus)
  function glowHair(sel, foc) {
    const s = sel.includes('scalp') ? 1 : 0, c = foc.includes('scalp') ? 1 : 0, t = hair.target;
    for (let i = 0; i < hair.rim.length; i++) { t[i * 2] = s * hair.rim[i]; t[i * 2 + 1] = c * hair.rim[i]; }
    hair.busy = true;
    return c ? 2 : s;
  }
  function setGlow(selKeys, focKeys) {
    lastGlow = [selKeys, focKeys];
    let fk = Array.isArray(focKeys) ? focKeys : focKeys ? [focKeys] : [], hairLit = 0;
    if (hairOn()) { hairLit = glowHair(selKeys, fk); selKeys = selKeys.filter(k => k !== 'scalp'); fk = fk.filter(k => k !== 'scalp'); }
    for (const [name, f] of Object.entries(figures)) {
      // the bust shows face zones only: the body zones near the neck must not light (and darken) it
      const sk = name === 'face' ? selKeys.filter(k => PARTS[k]?.g === 'face') : selKeys;
      const fks = name === 'face' ? fk.filter(k => PARTS[k]?.g === 'face') : fk;
      let lit = hairLit;
      const pos = f.geo.attributes.position.array, nor = f.geo.attributes.normal.array, n = pos.length / 3, tg = f.target;
      for (let i = 0; i < n; i++) {
        const x = pos[i * 3], y = pos[i * 3 + 1], z = pos[i * 3 + 2], nz = nor[i * 3 + 2];
        let s = 0, c = 0;
        for (let k = 0; k < sk.length && s < 1; k++) { const w = partWeight(sk[k], x, y, z, nz); if (w > s) s = w; }
        for (let k = 0; k < fks.length && c < 1; k++) { const w = partWeight(fks[k], x, y, z, nz); if (w > c) c = w; }
        tg[i * 2] = s; tg[i * 2 + 1] = c;
        if (s > 0.5 || c > 0.5) lit = c > 0.5 ? 2 : Math.max(lit, 1);
      }
      f.lit = lit; f.busy = true;
    }
  }
  function stepGlow(dt) {
    const k = reducedMotion ? 1 : Math.min(1, dt * 9);
    for (const f of hairOn() ? [figures.body, figures.face, hair] : Object.values(figures)) {
      if (!f.busy) continue;
      const c = f.cur, t = f.target; let left = 0;
      for (let i = 0; i < c.length; i++) { const d = t[i] - c[i]; if (d > 0.004 || d < -0.004) { c[i] += d * k; left++; } else c[i] = t[i]; }
      f.geo.attributes.aGlow.needsUpdate = true;
      if (!left) f.busy = false;
    }
  }

  // ----- input: orbit, pinch, tap -----
  const pts = new Map(); let moved = 0, downAt = 0, pinch0 = 0, span0 = 0;
  const touch = () => { lastTouch = performance.now(); onInteract && onInteract(); };
  const onDown = e => {
    canvas.setPointerCapture?.(e.pointerId);
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pts.size === 1) { moved = 0; downAt = performance.now(); }
    if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch0 = Math.hypot(a.x - b.x, a.y - b.y); span0 = cam.span; moved = 99; }
    touch();
  };
  const onMove = e => {
    const p = pts.get(e.pointerId); if (!p) return;
    const dx = e.clientX - p.x, dy = e.clientY - p.y;
    p.x = e.clientX; p.y = e.clientY;
    if (pts.size === 1) {
      moved += Math.abs(dx) + Math.abs(dy);
      if (moved > 8) { tween = null; cam.th -= dx * 0.0085; cam.ph = clamp(cam.ph - dy * 0.005, 1.0, 1.82); }
    } else if (pts.size === 2) {
      const [a, b] = [...pts.values()]; const d = Math.hypot(a.x - b.x, a.y - b.y);
      const l = limits(); tween = null; cam.span = clamp(span0 * (pinch0 / Math.max(20, d)), l.min, l.max);
    }
    touch();
  };
  showMode('body');
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  const onUp = e => {
    const had = pts.delete(e.pointerId);
    if (had && pts.size === 0 && moved <= 8 && performance.now() - downAt < 500) {
      const r = canvas.getBoundingClientRect();
      ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, camera);
      const hit = ray.intersectObject(figures[mode].mesh, false)[0];
      const at = hit ? { x: hit.point.x, y: hit.point.y, z: hit.point.z, nz: hit.face ? hit.face.normal.z : 0 } : null;
      const lockHit = hairOn() && ray.intersectObject(hair[mode], false)[0];
      if (lockHit && (!hit || lockHit.distance < hit.distance)) {
        // on the hair: the scalp, and at the very hairline also the skin zone under the finger
        const edge = !!hit && hit.distance - lockHit.distance < 0.012 && hair.rim[lockHit.face.a] < 0.9;
        onTap && onTap({ ...(at || { x: lockHit.point.x, y: lockHit.point.y, z: lockHit.point.z, nz: 0 }), hair: true, edge });
      } else onTap && onTap(at);
    }
    touch();
  };
  const onWheel = e => { e.preventDefault(); const l = limits(); tween = null; cam.span = clamp(cam.span * Math.exp(e.deltaY * 0.0012), l.min, l.max); touch(); };
  canvas.addEventListener('pointerdown', onDown);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointercancel', onUp);
  canvas.addEventListener('wheel', onWheel, { passive: false });

  // ----- size -----
  const resize = () => {
    const r = host.getBoundingClientRect();
    W = Math.max(2, Math.round(r.width)); H = Math.max(2, Math.round(r.height));
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(W, H, false);
    canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
    camera.aspect = W / H; camera.updateProjectionMatrix();
  };
  const ro = new ResizeObserver(resize); ro.observe(host); resize();

  // ----- loop -----
  let raf = 0, last = performance.now(), running = false;
  const stats = { fps: 0, frames: 0, t0: performance.now() };
  const v3 = new THREE.Vector3(), n3 = new THREE.Vector3();
  const project = (p, n) => {
    v3.set(p[0], p[1], p[2]);
    let facing = 1;
    if (n) { n3.copy(camera.position).sub(v3).normalize(); facing = n3.x * n[0] + n3.y * n[1] + n3.z * n[2]; }
    v3.project(camera);
    return { x: (v3.x * 0.5 + 0.5) * W, y: (-v3.y * 0.5 + 0.5) * H, facing };
  };
  function frame(now) {
    if (!running) return;
    raf = requestAnimationFrame(frame);
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    uni.uTime.value += dt;
    if (tween) {
      const k = clamp((now - tween.t0) / tween.ms, 0, 1), e = ease(k), a = tween.from, b = tween.to;
      cam.th = a.th + (b.th - a.th) * e; cam.ph = a.ph + (b.ph - a.ph) * e;
      cam.span = Math.exp(Math.log(a.span) + (Math.log(b.span) - Math.log(a.span)) * e);
      cam.t.lerpVectors(a.t, b.t, e);
      if (swapAt && k >= 0.5) { showMode(swapAt); swapAt = null; }
      if (k >= 1) tween = null;
    } else if (spin && !focused && pts.size === 0 && now - lastTouch > 6000) {
      cam.th += dt * 0.16;
    }
    const ik = reducedMotion ? 1 : Math.min(1, dt * 6);
    for (const s of ['l', 't', 'r', 'b']) inset[s] += (insetTo[s] - inset[s]) * ik;
    stepGlow(dt);
    // the rest of the figure goes dark while a zone on it is lit: fully for the zone in focus, a little less for the package
    const vis = figures.body.grp.visible ? figures.body : figures.face;
    uni.uDim.value += ((vis.lit === 2 ? 1 : vis.lit === 1 ? 0.8 : 0) - uni.uDim.value) * (reducedMotion ? 1 : Math.min(1, dt * 5));
    zoomPad += ((focused ? 1 : 0) - zoomPad) * ik;
    if (dust) { dust.rotation.y += dt * 0.02; dust.position.y = Math.sin(uni.uTime.value * 0.25) * 0.04; }
    applyCamera();
    camera.updateMatrixWorld();
    renderer.render(scene, camera);
    onFrame && onFrame(project);
    stats.frames++;
    if (now - stats.t0 >= 1000) { stats.fps = Math.round((stats.frames * 1000) / (now - stats.t0)); stats.frames = 0; stats.t0 = now; }
  }
  const start = () => { if (running || disposed) return; running = true; last = performance.now(); raf = requestAnimationFrame(frame); };
  const stop = () => { running = false; cancelAnimationFrame(raf); };
  const onVis = () => (document.hidden ? stop() : start());
  document.addEventListener('visibilitychange', onVis);
  if (!document.hidden) start();

  // nearest vertex of a figure to a point: hotspots sit exactly on the surface
  function snap(m, p) {
    const pos = figures[m].geo.attributes.position.array, nor = figures[m].geo.attributes.normal.array;
    let best = 0, bd = 1e9;
    for (let i = 0; i < pos.length; i += 3) { const d = (pos[i] - p[0]) ** 2 + (pos[i + 1] - p[1]) ** 2 + (pos[i + 2] - p[2]) ** 2; if (d < bd) { bd = d; best = i; } }
    const s = { p: [pos[best], pos[best + 1], pos[best + 2]], n: [nor[best], nor[best + 1], nor[best + 2]] };
    if (hairOn()) { // a point under the hair comes out on top of it
      const h = hair[m].geometry.attributes.position.array; let top = 0;
      for (let i = 0; i < h.length; i += 3) {
        const d = [h[i] - s.p[0], h[i + 1] - s.p[1], h[i + 2] - s.p[2]], t = d[0] * s.n[0] + d[1] * s.n[1] + d[2] * s.n[2];
        if (t > top && t < 0.03 && Math.hypot(d[0] - t * s.n[0], d[1] - t * s.n[1], d[2] - t * s.n[2]) < 0.003) top = t;
      }
      s.p = s.p.map((v, a) => v + s.n[a] * top);
    }
    return s;
  }

  return {
    stats,
    get mode() { return mode; },
    snap,
    weigh: (key, hit) => (hit.hair && key === 'scalp' ? 1 : hit.hair && !hit.edge ? 0 : partWeight(key, hit.x, hit.y, hit.z, hit.nz)),
    setGlow,
    get figure() { return fig; },
    // the woman or the man: the same meshes get the other figure's geometry; the caller lights the zones again
    async setFigure(g) {
      g = g === 'm' ? 'm' : 'f'; want = g;
      if (g === fig) return;
      askHair(g);
      cache[g] = cache[g] || loadFigure(g);
      const [b, f] = await cache[g];
      if (disposed || want !== g) return;
      for (const [name, geo] of [['body', b], ['face', f]]) {
        const it = figures[name];
        it.grp.children.forEach(m => { m.geometry = geo; });
        it.geo = geo; it.cur = geo.attributes.aGlow.array; it.target = new Float32Array(geo.attributes.position.count * 2);
        it.cur.fill(0); geo.attributes.aGlow.needsUpdate = true; it.busy = false; it.lit = 0;
      }
      placeStand(f); fig = g;
      wear();
    },
    setInsets(i) { Object.assign(insetTo, i); },
    setMode(m, instant) {
      if (m === mode && !instant) { fly(VIEWS[m], 900); return; }
      mode = m;
      if (instant || reducedMotion) { showMode(m); Object.assign(cam, { th: VIEWS[m].th, ph: VIEWS[m].ph, span: VIEWS[m].span }); cam.t.set(...VIEWS[m].t); tween = null; return; }
      swapAt = m; fly(VIEWS[m], 1250);
    },
    // fly to a part; with several parts (a zone that covers two) the frame holds them all
    focus(partKey, all) {
      const p = PARTS[partKey]; focused = !!p;
      if (!p) { fly({ ...VIEWS[mode], th: cam.th }, 1000); return; }
      const l = limits();
      let t = p.v.t, span = p.v.span;
      const more = (all || []).map(k => PARTS[k]).filter(q => q && q !== p);
      if (more.length) {
        const ys = [p, ...more].flatMap(q => [q.v.t[1] - q.v.span / 2, q.v.t[1] + q.v.span / 2]);
        const lo = Math.min(...ys), hi = Math.max(...ys);
        t = [0, (lo + hi) / 2, 0]; span = (hi - lo) * 0.86;
      }
      fly({ t, th: p.v.th, ph: p.v.ph ?? 1.5, span: clamp(span, l.min, l.max) }, 1150);
    },
    turn(th) { fly({ t: [cam.t.x, cam.t.y, cam.t.z], th, ph: 1.5, span: cam.span }, 900); },
    get azimuth() { return cam.th; },
    dispose() {
      disposed = true; stop();
      document.removeEventListener('visibilitychange', onVis);
      ro.disconnect();
      canvas.removeEventListener('pointerdown', onDown); canvas.removeEventListener('pointermove', onMove);
      canvas.removeEventListener('pointerup', onUp); canvas.removeEventListener('pointercancel', onUp); canvas.removeEventListener('wheel', onWheel);
      for (const w of Object.values(hairWait)) w.then(() => Object.values(hairs).forEach(g => g && (g.dispose(), g.userData.onBody?.dispose())));
      // the figure not on the stage stays in the cache: dispose it too
      for (const c of Object.values(cache)) c.then(gs => gs.forEach(g => g.dispose()), () => {});
      scene.traverse(o => {
        if (o.geometry) o.geometry.dispose();
        if (o.material) for (const m of Array.isArray(o.material) ? o.material : [o.material]) { if (m.map) m.map.dispose(); m.dispose(); }
      });
      texShadow.dispose(); texPool.dispose(); texDust && texDust.dispose();
      envRT.dispose();
      renderer.dispose();
      renderer.forceContextLoss?.();
      canvas.remove();
    },
  };
}
