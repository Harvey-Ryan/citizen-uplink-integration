// Toad Uplink pack 14: our own hologram drawing with three.js (MIT, vendor\three). Ships come from .thm files
// (holo-prep.mjs, made from the game's own holo models), the character from the game's own
// pilot models (GLB). The look is the approved Anvil one (holo3d.py render_wire): a see-through glow that is
// brightest where you look along the surface, the model's light wireframe (sharp edges bright, flat ones faint,
// the far side fainter still), a halo, projector scan lines and a top a little fainter, all in the meaning
// colour; only the brightest lines run towards white. Colours mean something: ok mint, amber watch it, red
// danger / help, cyan allies, grey off.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { decodeThm } from './thm.js';

THREE.ColorManagement.enabled = false;

const hex = h => [parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255];
export const COLOURS = { ok: hex('#8fd14f'), green: hex('#8fd14f'), amber: hex('#f2b134'), red: hex('#ff3b30'), cyan: hex('#5aa9ff'),
  grey: hex('#74848f'), soft: hex('#9fb0bd'),
  // (to-do 3: a hurt body part on the ON FOOT figure: hurt1 = minor, hurt2 = moderate or severe; their own keys, so the
  // holograms' one colour never changes them)
  hurt1: hex('#f2b134'), hurt2: hex('#ff3b30'),
  // (to-do 26: your ship's own state, the owner's exception to the one colour: hit / destroyed red, damaged amber,
  // power off / no data grey; their own keys too)
  shipHit: hex('#ff3b30'), shipDamaged: hex('#f2b134'), shipOff: hex('#74848f') };
export const colourOf = s => COLOURS[s] || COLOURS.ok;

// the look's numbers (the approved pictures' WIRE_FLAT, WIRE_HIDDEN; gains for 1-pixel lines)
// body: per surface layer BODY_W x (1 - exp(-(0.25 + rim^2) / 1.1)) = 0.052 face-on .. 0.177 edge-on, layers add up
// (see-through); wire: 0.85 x WIRE_GAIN, flat edges x WIRE_FLAT, hidden ones x WIRE_HIDDEN; outline 0.95
export const LOOK = { base: 0.052, rim: 0.125, edge: 0.0, edgePow: 18, wire: 0.47, flat: 0.22, hidden: 0.06, outline: 0.95,
  bloom: 0.5, bloomR: 0.45, cellPx: 8 };
export function setLook(o) { Object.assign(LOOK, o || {}); }

// ---------------------------------------------------------------- materials
const bodyVert = `
varying vec3 vView;
varying vec3 vNorm;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vView = mv.xyz;
  vNorm = normalMatrix * normal;
  gl_Position = projectionMatrix * mv;
}`;
const bodyFrag = `
uniform vec3 uCol;
uniform float uBase;
uniform float uRim;
uniform float uEdge;
uniform float uEdgePow;
uniform float uFade;
uniform float uLit;
uniform vec3 uLight;
varying vec3 vView;
varying vec3 vNorm;
void main() {
  // (smooth normals where the model has them, else the face's own)
  float l = length(vNorm);
  vec3 n = l > 0.2 ? vNorm / l : normalize(cross(dFdx(vView), dFdy(vView)));
  vec3 v = normalize(-vView);
  float e = 1.0 - abs(dot(n, v));
  // (uLit: a light from above left, so a small ship's shape reads: its top brighter than its sides)
  vec3 nf = dot(n, v) < 0.0 ? -n : n;
  float lum = (uBase + uRim * e * e + uEdge * pow(e, uEdgePow) + uLit * max(0.0, dot(nf, uLight))) * uFade;
  gl_FragColor = vec4(uCol * lum, lum);
}`;
const wireVert = `
attribute float sharp;
uniform float uFlat;
uniform float uPull;
varying float vW;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  mv.xyz += normalize(-mv.xyz) * uPull;
  vW = uFlat + (1.0 - uFlat) * sharp;
  gl_Position = projectionMatrix * mv;
}`;
const wireFrag = `
uniform vec3 uCol;
uniform float uGain;
uniform float uFade;
varying float vW;
void main() {
  float lum = vW * uGain * uFade;
  gl_FragColor = vec4(uCol * lum, lum);
}`;

// solid: only the surface nearest you glows (no layers adding up: a small ship's shape stays readable); lit: the
// light from above left
function bodyMaterial(col, o = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uCol: { value: new THREE.Vector3(...col) }, uBase: { value: LOOK.base }, uRim: { value: LOOK.rim }, uEdge: { value: LOOK.edge },
      uEdgePow: { value: LOOK.edgePow }, uFade: { value: 1 }, uLit: { value: o.lit || 0 }, uLight: { value: new THREE.Vector3(-0.45, 0.8, 0.4).normalize() } },
    vertexShader: bodyVert, fragmentShader: bodyFrag, transparent: true, depthWrite: false, depthTest: !!o.solid, depthFunc: THREE.LessEqualDepth,
    blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
}
function wireMaterial(col, gain, hidden, pull) {
  const m = new THREE.ShaderMaterial({
    uniforms: { uCol: { value: new THREE.Vector3(...col) }, uGain: { value: gain }, uFlat: { value: LOOK.flat }, uPull: { value: pull }, uFade: { value: 1 } },
    vertexShader: wireVert, fragmentShader: wireFrag, transparent: true, depthWrite: false,
    depthFunc: hidden ? THREE.GreaterDepth : THREE.LessEqualDepth, blending: THREE.AdditiveBlending });
  m.userData.gain = gain;
  m.userData.flat = LOOK.flat;
  return m;
}
// a model's wire drawn small: its lines crowd together and would add up to a white blob, so the lines get
// fainter (and the flat ones fainter still) as one wire cell gets smaller than LOOK.cellPx pixels
function setWireScale(obj, cellPx, flatK = 1) {
  const k = Math.max(0.12, Math.min(1, cellPx / LOOK.cellPx));
  obj.traverse(o => {
    const m = o.material;
    if (!m || !m.userData || m.userData.gain === undefined) return;
    m.uniforms.uGain.value = m.userData.gain * k;
    m.uniforms.uFlat.value = m.userData.flat * k * flatK;
  });
}
// the camera at elevation el (radians) as near as it can be with every point inside margin (a share of the
// picture's half-width and half-height), the points' middle in the middle of the picture. region instead of
// margin: the part of the picture the points must fill, in -1..1 from left / bottom ({ x0, x1, y0, y1 }).
// Returns the distance.
const _p = new THREE.Vector3(), _r = new THREE.Vector3(), _u = new THREE.Vector3();
function fitCamera(cam, pts, el, margin = 0.92, region = null) {
  const box = new THREE.Box3().setFromPoints(pts);
  const t = box.getCenter(new THREE.Vector3());
  const dir = new THREE.Vector3(0, Math.sin(el), Math.cos(el));
  const vf = cam.fov * Math.PI / 180;
  const rg = region || { x0: -margin, x1: margin, y0: -margin, y1: margin };
  const cx = (rg.x0 + rg.x1) / 2, cy = (rg.y0 + rg.y1) / 2, hx = (rg.x1 - rg.x0) / 2, hy = (rg.y1 - rg.y0) / 2;
  let d = Math.max(1e-3, box.getSize(new THREE.Vector3()).length() / 2 / Math.tan(vf / 2));
  const place = () => {
    cam.position.copy(t).addScaledVector(dir, d);
    cam.lookAt(t);
    cam.near = d * 0.02;
    cam.far = d * 8;
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);
  };
  for (let it = 0; it < 8; it++) {
    place();
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const q of pts) {
      _p.copy(q).project(cam);
      x0 = Math.min(x0, _p.x); x1 = Math.max(x1, _p.x); y0 = Math.min(y0, _p.y); y1 = Math.max(y1, _p.y);
    }
    const th = Math.tan(vf / 2) * d, tw = th * cam.aspect;
    _r.setFromMatrixColumn(cam.matrixWorld, 0);
    _u.setFromMatrixColumn(cam.matrixWorld, 1);
    t.addScaledVector(_r, ((x0 + x1) / 2 - cx) * tw).addScaledVector(_u, ((y0 + y1) / 2 - cy) * th);
    d *= Math.max(0.5, Math.min(2, Math.max((x1 - x0) / 2 / hx, (y1 - y0) / 2 / hy)));
  }
  place();
  return d;
}
// how many pixels one world unit is at distance d
const pxPerUnit = (cam, d, hPx) => hPx / (2 * d * Math.tan(cam.fov * Math.PI / 360));
const ringPts = (r, y, n = 16) => Array.from({ length: n }, (_, i) => new THREE.Vector3(Math.cos(i / n * Math.PI * 2) * r, y, Math.sin(i / n * Math.PI * 2) * r));
const prepassMaterial = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide });
// the model's shape in its colour, drawn on layer 1 into the outline mask
function maskMaterial(col) { return new THREE.MeshBasicMaterial({ color: new THREE.Color(...col), side: THREE.DoubleSide }); }
function maskOf(geo, col) { const m = new THREE.Mesh(geo, maskMaterial(col)); m.layers.set(1); return m; }
// lines that are not part of a model (pads, rings, the planet): see-through, always drawn
function lineMaterial(col, gain, opts = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uCol: { value: new THREE.Vector3(...col) }, uGain: { value: gain }, uFade: { value: 1 } },
    vertexShader: `attribute float sharp; varying float vW; void main() { vW = sharp; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: wireFrag.replace('uniform float uGain;', 'uniform float uGain;').replace('varying float vW;', 'varying float vW;'),
    transparent: true, depthWrite: false, depthTest: !!opts.depth, blending: THREE.AdditiveBlending });
}
function setColour(obj, col) {
  obj.traverse(o => {
    const u = o.material && o.material.uniforms;
    if (u && u.uCol) u.uCol.value.set(...col);
    else if (o.material && o.material.color && o.layers.mask === 2) o.material.color.setRGB(...col);
  });
}
function setFade(obj, f) {
  obj.traverse(o => { const u = o.material && o.material.uniforms; if (u && u.uFade) u.uFade.value = f; });
}

// ---------------------------------------------------------------- the outline: where the mask ends (like FIND_EDGES on
// the approved pictures' coverage: the line sits on the shape's inner edge, a little soft outside)
const OutlineShader = {
  uniforms: { tDiffuse: { value: null }, tMask: { value: null }, uTexel: { value: new THREE.Vector2(1, 1) }, uGain: { value: 0.95 } },
  vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
uniform sampler2D tDiffuse;
uniform sampler2D tMask;
uniform vec2 uTexel;
uniform float uGain;
varying vec2 vUv;
void main() {
  vec4 base = texture2D(tDiffuse, vUv);
  vec4 c = texture2D(tMask, vUv);
  vec4 mx = c;
  float mn = c.a;
  for (int i = 0; i < 8; i++) {
    float a = float(i) * 0.785398;
    vec4 s = texture2D(tMask, vUv + vec2(cos(a), sin(a)) * uTexel);
    if (s.a > mx.a) mx = s;
    mn = min(mn, s.a);
  }
  float e = clamp((c.a - mn) + 0.35 * (mx.a - c.a), 0.0, 1.0);
  vec3 col = mx.a > 0.001 ? mx.rgb / mx.a : vec3(0.0);
  gl_FragColor = vec4(base.rgb + col * e * uGain, base.a + e * uGain);
}` };

// ---------------------------------------------------------------- the last pass: scan lines, top fade, colour to white
const FinishShader = {
  uniforms: { tDiffuse: { value: null }, uScan: { value: 0.66 }, uTop: { value: 0.85 } },
  vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
uniform sampler2D tDiffuse;
uniform float uScan;
uniform float uTop;
varying vec2 vUv;
void main() {
  vec3 rgb = texture2D(tDiffuse, vUv).rgb;
  float row = mod(floor(gl_FragCoord.y), 3.0);
  rgb *= (row < 0.5 ? uScan : 1.0) * mix(1.0, uTop, vUv.y);
  float m = max(max(rgb.r, rgb.g), rgb.b);
  vec3 c = min(rgb, vec3(1.0));
  float hot = clamp((m - 0.95) * 2.0, 0.0, 1.0);
  c = c + hot * (vec3(1.0) - c);
  float a = clamp(m * 1.3, 0.0, 1.0);
  gl_FragColor = vec4(min(c, vec3(a)), a);
}` };

// ---------------------------------------------------------------- models kept while shown (and a little after)
// every model loaded: how many pictures show it now, and since when none has. One shown nowhere for KEEP_MS, or
// beyond the newest IDLE_MAX of those shown nowhere, is freed: its copies on the graphics card (in every stage),
// then its data. (Without this a stage kept every model it ever showed until it closed.)
const KEEP_MS = 90000, IDLE_MAX = 8, NEW_MS = 20000;
const uses = new Map();   // url -> { n, idle (time), free() }
function keepModel(url, free) { uses.set(url, { n: 0, idle: performance.now(), free }); }
function touchModel(url) { const u = uses.get(url); if (u && !u.n) u.idle = performance.now(); }
function useModel(obj, url) { const u = url && uses.get(url); if (!u) return; u.n++; obj.userData.model = url; }
function letGo(url) { const u = uses.get(url); if (u && --u.n <= 0) { u.n = 0; u.idle = performance.now(); } }
function sweepModels() {
  const now = performance.now();
  const idle = [...uses].filter(([, u]) => !u.n).sort((a, b) => b[1].idle - a[1].idle);
  idle.forEach(([url, u], i) => {
    const age = now - u.idle;
    if (age < KEEP_MS && (i < IDLE_MAX || age < NEW_MS)) return;
    uses.delete(url);
    try { u.free(); } catch (e) { /* ignore */ }
  });
}
setInterval(sweepModels, 15000);
export const modelsHeld = () => ({ models: uses.size, shown: [...uses.values()].filter(u => u.n).length });

// ---------------------------------------------------------------- models
const thmCache = new Map();   // url -> Promise<{ body: BufferGeometry, wire: BufferGeometry, size: Vector3, cell, url }>
export function loadThm(url) {
  if (!thmCache.has(url)) {
    const p = (async () => {
      const res = await fetch(url);
      if (!res.ok) throw new Error('model ' + res.status);
      // (item 26: the file's own bytes kept a moment, so its part table can be checked against them)
      const raw = await res.arrayBuffer();
      const buf = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
      const m = parseThm(buf, await partsOf(url, raw));
      m.url = url;
      return m;
    })();
    p.catch(() => { if (thmCache.get(url) === p) { thmCache.delete(url); uses.delete(url); } });
    thmCache.set(url, p);
    keepModel(url, () => {
      if (thmCache.get(url) === p) thmCache.delete(url);
      p.then(m => { m.body.dispose(); m.wire.dispose(); if (m.split) for (const k of ['hull', 'gear']) { m.split[k].body.dispose(); m.split[k].wire.dispose(); } }, () => {});
    });
  }
  touchModel(url);
  return thmCache.get(url);
}
// item 26 (landing gear): a ship's part table, <model>.parts.json next to its .thm (item 27's tools), used only when
// it was made for this very file (its SHA-256). No table, or another file's = null: the ship draws as before
async function partsOf(url, raw) {
  try {
    if (!/\.thm$/.test(url) || !crypto.subtle) return null;
    const r = await fetch(url.replace(/\.thm$/, '.parts.json'));
    if (!r.ok) return null;
    const t = await r.json();
    if (!t || t.format !== 'thm-parts 1' || !t.thm || typeof t.thm.sha256 !== 'string' || !Array.isArray(t.parts)) return null;
    const h = new Uint8Array(await crypto.subtle.digest('SHA-256', raw));
    let hex = '';
    for (const b of h) hex += b.toString(16).padStart(2, '0');
    return hex === t.thm.sha256.toLowerCase() ? t : null;
  } catch (e) { return null; }
}
const okRun = (r, n) => Array.isArray(r) && r.length === 2 && Number.isInteger(r[0]) && Number.isInteger(r[1]) && r[0] >= 0 && r[1] >= 0 && r[0] + r[1] <= n;
function mergeRuns(rs) {
  rs = rs.filter(r => r[1] > 0).map(r => [r[0], r[1]]).sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const [s, n] of rs) { const l = out[out.length - 1]; if (l && s <= l[0] + l[1]) l[1] = Math.max(l[1], s + n - l[0]); else out.push([s, n]); }
  return out;
}
// the numbers of src inside the runs (inside) or all the others; unit = numbers per triangle / edge
function pickRuns(src, runs, unit, inside) {
  const tot = runs.reduce((s, r) => s + r[1], 0) * unit;
  const out = new src.constructor(inside ? tot : src.length - tot);
  let o = 0, at = 0;
  for (const [s, n] of runs) {
    if (inside) { out.set(src.subarray(s * unit, (s + n) * unit), o); o += n * unit; }
    else { out.set(src.subarray(at * unit, s * unit), o); o += (s - at) * unit; at = s + n; }
  }
  if (!inside) out.set(src.subarray(at * unit), o);
  return out;
}
// the gear parts' triangles and edges (a part marked gear, and everything hanging on it), or null
function gearRuns(table, nt, ne) {
  if (!table || table.tris !== nt || table.edges !== ne) return null;
  const t = [], e = [];
  for (const p of table.parts) {
    if (!p || p.gear !== true) continue;
    const a = p.subTris || p.tris, b = p.subEdges || p.edges;
    if (okRun(a, nt)) t.push(a);
    if (okRun(b, ne)) e.push(b);
  }
  const tr = mergeRuns(t);
  return tr.length ? { t: tr, e: mergeRuns(e) } : null;
}
export function parseThm(buf, table = null) {
  const m = decodeThm(buf);   // (thm.js: plain or packed, the same shapes)
  const lo = m.lo, hi = m.hi;
  const ext = hi.map((h, k) => h - lo[k]);
  const mid = hi.map((h, k) => (h + lo[k]) / 2);
  const deq = (q) => {
    const f = new Float32Array(q.length);
    for (let i = 0; i < q.length; i++) { const k = i % 3; f[i] = lo[k] + q[i] / 65535 * ext[k] - mid[k]; }
    return f;
  };
  const bpos = deq(m.bq);
  const wq = deq(m.wq), widx = m.widx, sharp = m.sharp, we = sharp.length;
  const body = new THREE.BufferGeometry();
  body.setAttribute('position', new THREE.BufferAttribute(bpos, 3));
  body.setIndex(new THREE.BufferAttribute(m.bidx, 1));
  body.computeVertexNormals();
  body.computeBoundingSphere();
  // (the wire one edge at a time: an edge's sharpness on both its ends)
  const wp = new Float32Array(we * 6), ws = new Float32Array(we * 2);
  for (let e = 0; e < we; e++) {
    const a = widx[e * 2] * 3, b = widx[e * 2 + 1] * 3;
    wp[e * 6] = wq[a]; wp[e * 6 + 1] = wq[a + 1]; wp[e * 6 + 2] = wq[a + 2];
    wp[e * 6 + 3] = wq[b]; wp[e * 6 + 4] = wq[b + 1]; wp[e * 6 + 5] = wq[b + 2];
    ws[e * 2] = ws[e * 2 + 1] = sharp[e] / 255;
  }
  const wire = new THREE.BufferGeometry();
  wire.setAttribute('position', new THREE.BufferAttribute(wp, 3));
  wire.setAttribute('sharp', new THREE.BufferAttribute(ws, 1));
  const size = new THREE.Vector3(...ext);
  // (mid: where the model's middle sat in its own file, the game's frame: item 76's seat spots are in that frame)
  const out = { body, wire, size, cell: Math.max(...ext) / 64, mid: new THREE.Vector3(...mid) };
  // (item 26: a ship whose table marks its landing gear: the hull and the gear also as two pictures of their own,
  // sharing the points, so the gear can go up and down; the whole model stays as it was for everything else)
  const runs = gearRuns(table, m.bidx.length / 3, we);
  if (runs) {
    const pos = body.getAttribute('position'), nrm = body.getAttribute('normal');
    const part = inside => {
      const b = new THREE.BufferGeometry();
      b.setAttribute('position', pos);
      b.setAttribute('normal', nrm);
      b.setIndex(new THREE.BufferAttribute(pickRuns(m.bidx, runs.t, 3, inside), 1));
      b.boundingSphere = body.boundingSphere.clone();
      const w = new THREE.BufferGeometry();
      w.setAttribute('position', new THREE.BufferAttribute(pickRuns(wp, runs.e, 6, inside), 3));
      w.setAttribute('sharp', new THREE.BufferAttribute(pickRuns(ws, runs.e, 2, inside), 1));
      return { body: b, wire: w };
    };
    // (how tall the gear is, low to high: how far it rises as it folds away)
    const gi = pickRuns(m.bidx, runs.t, 3, true);
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < gi.length; i++) { const y = bpos[gi[i] * 3 + 1]; if (y < lo) lo = y; if (y > hi) hi = y; }
    out.split = { hull: part(false), gear: part(true), gearH: hi > lo ? hi - lo : 0 };
  }
  return out;
}
// item 26: the landing gear on a hologram. The game's models have it down; up = hidden. Moving (the game's own
// deploying / retracting, ~3 s) = it rises into the hull and fades, or comes back down. Words: the game's own
// (retracted / deploying / deployed / retracting) or the party beat's (up / lowering / down / raising); '' = not
// known = down, as the model is
const GEAR_S = 2.5;
const gearWant = w => (w === 'retracted' || w === 'retracting' || w === 'up' || w === 'raising') ? 0 : 1;
// a ship as a hologram with its gear apart (model.split), or the plain one: { obj, hull, gear, gearH }
function shipObject(model, col, o = {}) {
  if (!model.split) return { obj: holoObject(model, col, o), hull: null, gear: null, gearH: 0 };
  const g = new THREE.Group();
  const hull = holoObject({ ...model, body: model.split.hull.body, wire: model.split.hull.wire }, col, o);
  const gear = holoObject({ ...model, body: model.split.gear.body, wire: model.split.gear.wire }, col, o);
  g.add(hull, gear);
  g.userData.size = model.size.clone();
  return { obj: g, hull, gear, gearH: model.split.gearH };
}
// one step of the gear's motion. r: { gearObj, hullObj, gearH, gear (word), gearK (1 = down) }; now = no motion
function stepGear(r, dt, now = false) {
  const g = r.gearObj;
  if (!g) return;
  const want = gearWant(r.gear);
  if (now || r.gearK === undefined) r.gearK = want;
  else if (r.gearK !== want) r.gearK = want > r.gearK ? Math.min(want, r.gearK + dt / GEAR_S) : Math.max(want, r.gearK - dt / GEAR_S);
  const k = r.gearK;
  g.visible = k > 0.001;
  if (!g.visible) return;
  g.position.y = (1 - k) * r.gearH * 0.55;
  // (as bright as the hull is now (states flicker it); it lights up in the first 40% of the way, so the motion reads;
  // its outline once it is mostly out of the hull)
  let f = 1;
  r.hullObj.traverse(c => { const u = c.material && c.material.uniforms; if (u && u.uFade && f === 1) f = u.uFade.value; });
  const lit = Math.min(1, k / 0.4);
  g.traverse(c => { const u = c.material && c.material.uniforms; if (u && u.uFade) u.uFade.value = f * lit; if (c.layers.mask === 2) c.visible = k > 0.6; });
}

// a model as a hologram: an invisible depth shell (only the nearest surface glows, the wire behind it is faint),
// the glowing body, the wire seen and the wire hidden. o.solid / o.lit: see bodyMaterial (solid: no hidden wire)
export function holoObject(model, col, o = {}) {
  const g = new THREE.Group();
  const pre = new THREE.Mesh(model.body, prepassMaterial);
  pre.renderOrder = 0;
  const body = new THREE.Mesh(model.body, bodyMaterial(col, o));
  body.renderOrder = 1;
  const pull = model.cell * 0.9;
  const seen = new THREE.LineSegments(model.wire, wireMaterial(col, LOOK.wire, false, pull));
  seen.renderOrder = 2;
  g.add(pre, body, seen, maskOf(model.body, col));
  if (!o.solid) {
    const hid = new THREE.LineSegments(model.wire, wireMaterial(col, LOOK.wire * LOOK.hidden, true, pull));
    hid.renderOrder = 2;
    g.add(hid);
  }
  g.userData.size = model.size.clone();
  useModel(g, model.url);
  return g;
}

// ---------------------------------------------------------------- the character (the game's pilot + gear models)
const gltfLoader = new GLTFLoader();
gltfLoader.setMeshoptDecoder(MeshoptDecoder);
const glbCache = new Map();
export function loadGlb(url) {
  if (!glbCache.has(url)) {
    // ('posed:' + a JSON spec = to-do 24's figure in your own kit, bent into the game's own stance: figpose.js)
    const p = url.startsWith('posed:')
      ? import('./figpose.js').then(m => m.posedScene(JSON.parse(url.slice(6)), u => gltfLoader.loadAsync(u).then(g => g.scene))).then(s => { s.userData.url = url; return s; })
      : gltfLoader.loadAsync(url).then(g => { g.scene.userData.url = url; return g.scene; });
    p.catch(() => { if (glbCache.get(url) === p) { glbCache.delete(url); uses.delete(url); } });
    glbCache.set(url, p);
    keepModel(url, () => { if (glbCache.get(url) === p) glbCache.delete(url); p.then(freeScene, () => {}); });
  }
  touchModel(url);
  return glbCache.get(url);
}
// a GLB freed: its parts' copies on the graphics card (and their wires'), in every stage
function freeScene(scene) {
  scene.traverse(o => {
    if (!o.geometry) return;
    const e = edgeCache.get(o.geometry);
    if (e) e.dispose();
    o.geometry.dispose();
  });
}
// a GLB scene as a hologram (each mesh: shell, body, its edges as the wire)
const edgeCache = new WeakMap();
export function holoGlb(scene, col, skip = () => false) {
  const g = new THREE.Group();
  scene.updateMatrixWorld(true);
  scene.traverse(o => {
    if (!o.isMesh || skip(o)) return;
    const geo = o.geometry;
    let edges = edgeCache.get(geo);
    if (!edges) {
      edges = new THREE.EdgesGeometry(geo, 24);
      const n = edges.getAttribute('position').count;
      edges.setAttribute('sharp', new THREE.BufferAttribute(new Float32Array(n).fill(0.75), 1));
      edgeCache.set(geo, edges);
    }
    const holder = new THREE.Group();
    holder.matrixAutoUpdate = false;
    holder.matrix.copy(o.matrixWorld);
    const pre = new THREE.Mesh(geo, prepassMaterial); pre.renderOrder = 0;
    const body = new THREE.Mesh(geo, bodyMaterial(col)); body.renderOrder = 1;
    const seen = new THREE.LineSegments(edges, wireMaterial(col, LOOK.wire * 0.8, false, 0.004)); seen.renderOrder = 2;
    holder.add(pre, body, seen, maskOf(geo, col));
    g.add(holder);
  });
  useModel(g, scene.userData.url);
  return g;
}

// ---------------------------------------------------------------- pads and rings (lines with a 'sharp' weight)
function linesGeo(segs) {
  // segs: [[x1,y1,z1,x2,y2,z2,w], ...]
  const p = new Float32Array(segs.length * 6), w = new Float32Array(segs.length * 2);
  segs.forEach((s, i) => { p.set(s.slice(0, 6), i * 6); w[i * 2] = w[i * 2 + 1] = s[6]; });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(p, 3));
  g.setAttribute('sharp', new THREE.BufferAttribute(w, 1));
  g.userData.own = true;   // (made for one picture: freed with it)
  return g;
}
// a picture's parts taken away for good: their materials (and geometry made only for them) freed, the models
// they showed let go (freed later, when no picture shows them). all: the whole stage closing, so the models' copies
// in it go too (any other stage still showing one makes its copy again by itself)
function drop(obj, all = false) {
  obj.traverse(o => {
    for (const m of [].concat(o.material || [])) if (m !== prepassMaterial && m.dispose) m.dispose();
    if (o.geometry && (all || o.geometry.userData.own)) o.geometry.dispose();
    if (o.userData.model) letGo(o.userData.model);
  });
}
function circleSegs(r, y, n, w, dash = 0, from = 0, to = Math.PI * 2) {
  const out = [];
  for (let i = 0; i < n; i++) {
    if (dash && (i % dash) === dash - 1) continue;
    const a1 = from + (to - from) * i / n, a2 = from + (to - from) * (i + 1) / n;
    out.push([Math.cos(a1) * r, y, Math.sin(a1) * r, Math.cos(a2) * r, y, Math.sin(a2) * r, w]);
  }
  return out;
}
// the projector pad under one ship: a bright ring with ticks, a dashed outer ring that turns, a faint inner
// ring and spokes, and two arcs standing up at the sides (the approved FLIGHT mock's pad, in 3D)
export function makePad(r, col) {
  const g = new THREE.Group();
  const segs = [];
  segs.push(...circleSegs(r, 0, 128, 1.0));
  segs.push(...circleSegs(r * 0.72, 0, 96, 0.35));
  segs.push(...circleSegs(r * 0.36, 0, 64, 0.22));
  for (let i = 0; i < 72; i++) {
    const a = i / 72 * Math.PI * 2, long = i % 6 === 0;
    const r1 = r * (long ? 0.93 : 0.965);
    segs.push([Math.cos(a) * r1, 0, Math.sin(a) * r1, Math.cos(a) * r, 0, Math.sin(a) * r, long ? 0.8 : 0.4]);
  }
  for (let i = 0; i < 12; i++) {
    const a = i / 12 * Math.PI * 2;
    segs.push([Math.cos(a) * r * 0.36, 0, Math.sin(a) * r * 0.36, Math.cos(a) * r * 0.72, 0, Math.sin(a) * r * 0.72, 0.12]);
  }
  const fixed = new THREE.LineSegments(linesGeo(segs), lineMaterial(col, 0.55));
  const outer = new THREE.LineSegments(linesGeo(circleSegs(r * 1.1, 0, 96, 0.7, 4)), lineMaterial(col, 0.5));
  outer.userData.spin = -0.12;
  // the arcs at the sides, standing up (they turn the other way, slowly)
  const arcs = new THREE.Group();
  for (const side of [0, Math.PI]) {
    const s2 = [];
    const n = 24, from = side - 0.55, to = side + 0.55;
    for (let i = 0; i < n; i++) {
      const a1 = from + (to - from) * i / n, a2 = from + (to - from) * (i + 1) / n;
      for (const h of [0.10, 0.26]) s2.push([Math.cos(a1) * r * 1.04, r * h, Math.sin(a1) * r * 1.04, Math.cos(a2) * r * 1.04, r * h, Math.sin(a2) * r * 1.04, 0.5]);
    }
    s2.push([Math.cos(from) * r * 1.04, r * 0.10, Math.sin(from) * r * 1.04, Math.cos(from) * r * 1.04, r * 0.26, Math.sin(from) * r * 1.04, 0.5]);
    s2.push([Math.cos(to) * r * 1.04, r * 0.10, Math.sin(to) * r * 1.04, Math.cos(to) * r * 1.04, r * 0.26, Math.sin(to) * r * 1.04, 0.5]);
    arcs.add(new THREE.LineSegments(linesGeo(s2), lineMaterial(col, 0.45)));
  }
  arcs.userData.spin = 0.07;
  g.add(fixed, outer, arcs);
  return g;
}
// a round pad for a squad on the party map (the approved SOCIAL mock's): a bright rim with ticks, fainter rings
// inside, a faint glow on the floor, and a dashed ring outside that turns (the group's third part)
export function makeRoundPad(r, col) {
  const g = new THREE.Group();
  const segs = [...circleSegs(r, 0, 128, 1.0), ...circleSegs(r * 0.64, 0, 96, 0.42), ...circleSegs(r * 0.3, 0, 64, 0.2)];
  for (let i = 0; i < 64; i++) {
    const a = i / 64 * Math.PI * 2, long = i % 8 === 0;
    const r1 = r * (long ? 0.9 : 0.955);
    segs.push([Math.cos(a) * r1, 0, Math.sin(a) * r1, Math.cos(a) * r, 0, Math.sin(a) * r, long ? 0.7 : 0.3]);
  }
  const floorGeo = new THREE.CircleGeometry(r, 72).rotateX(-Math.PI / 2);
  floorGeo.userData.own = true;
  const floor = new THREE.Mesh(floorGeo, new THREE.MeshBasicMaterial({ color: new THREE.Color(col[0] * 0.05, col[1] * 0.05, col[2] * 0.05),
    transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending }));
  const dash = new THREE.LineSegments(linesGeo(circleSegs(r * 1.07, 0, 120, 0.6, 4)), lineMaterial(col, 0.32));
  dash.userData.spin = -0.08;
  g.add(floor, new THREE.LineSegments(linesGeo(segs), lineMaterial(col, 0.5)), dash);
  return g;
}

// ---------------------------------------------------------------- the stage: one canvas, its renderer and passes
const stages = new Set();
let rafOn = false;
let lowPower = false;
export function setLowPower(on) { lowPower = !!on; }
function loop(t) {
  rafOn = stages.size > 0;
  if (!rafOn) return;
  for (const s of stages) s.tick(t);
  requestAnimationFrame(loop);
}
export class HoloStage {
  constructor(host, opts = {}) {
    this.host = host;
    this.opts = opts;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'holo-canvas';
    host.appendChild(this.canvas);
    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: 'high-performance' });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(opts.fov || 26, 1, 0.05, 5000);
    this.pr = Math.min(window.devicePixelRatio || 1, 1.5);
    this.renderer.setPixelRatio(this.pr);
    const rt = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 });
    this.composer = new EffectComposer(this.renderer, rt);
    // (the scene is drawn into one buffer, smoothed (MSAA) and with depth; the passes after it draw whole pictures
    // into the other, which needs neither: less graphics memory, the same picture. tick hands them out each frame)
    this.sceneRT = this.composer.renderTarget2;
    rt.dispose();
    this.passRT = this.composer.renderTarget1 = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, depthBuffer: false });
    this.composer.setPixelRatio(this.pr);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    // (the models' shapes, for the outline: drawn first each frame from layer 1)
    this.maskRT = new THREE.WebGLRenderTarget(4, 4, { samples: 4 });
    this.outline = new ShaderPass(OutlineShader);
    this.outline.uniforms.tMask.value = this.maskRT.texture;
    this.outline.uniforms.uGain.value = LOOK.outline;
    this.composer.addPass(this.outline);
    this.bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), opts.bloom ?? LOOK.bloom, opts.bloomR ?? LOOK.bloomR, 0.0);
    this.composer.addPass(this.bloom);
    this.finish = new ShaderPass(FinishShader);
    this.composer.addPass(this.finish);
    this.fps = opts.fps || 30;
    this.last = 0;
    this.clock = 0;
    this.visible = true;
    this.dirty = true;
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.io = new IntersectionObserver(es => { this.visible = es.some(e => e.isIntersecting); }, { threshold: 0 });
    this.io.observe(host);
    this.resize();
    stages.add(this);
    if (!rafOn) { rafOn = true; requestAnimationFrame(loop); }
  }
  resize() {
    const w = Math.max(2, this.host.clientWidth), h = Math.max(2, this.host.clientHeight);
    if (w === this.w && h === this.h) return;
    this.w = w; this.h = h;
    this.renderer.setSize(w, h, false);
    this.composer.setSize(w, h);
    this.maskRT.setSize(Math.round(w * this.pr), Math.round(h * this.pr));
    this.outline.uniforms.uTexel.value.set(1 / Math.round(w * this.pr), 1 / Math.round(h * this.pr));
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.fit && this.fit();
    this.dirty = true;
  }
  tick(t) {
    if (!this.visible || document.hidden || this.w < 4) { this.last = t; return; }
    const fps = lowPower ? Math.min(this.fps, 15) : this.fps;
    if (t - this.last < 1000 / fps - 2 && !this.dirty) return;
    const dt = Math.min(0.1, (t - (this.last || t)) / 1000);
    this.last = t;
    this.clock += dt;
    this.animate && this.animate(dt, this.clock);
    const r = this.renderer;
    r.setRenderTarget(this.maskRT);
    r.clear();
    this.camera.layers.set(1);
    r.render(this.scene, this.camera);
    this.camera.layers.set(0);
    r.setRenderTarget(null);
    this.composer.readBuffer = this.sceneRT;   // (RenderPass draws into the read buffer)
    this.composer.writeBuffer = this.passRT;
    this.composer.render();
    this.after && this.after();
    this.dirty = false;
  }
  dispose() {
    this.dead = true;   // (a model still on its way is not put in)
    stages.delete(this);
    this.ro.disconnect();
    this.io.disconnect();
    for (const c of [...this.scene.children]) { this.scene.remove(c); drop(c, true); }
    // (the one shared material let go everywhere too, so nothing shared still points at this stage)
    prepassMaterial.dispose();
    for (const p of this.composer.passes) if (p.dispose) p.dispose();
    this.composer.dispose && this.composer.dispose();
    this.maskRT.dispose();
    this.renderer.dispose();
    try { this.renderer.forceContextLoss(); } catch (e) { /* ignore */ }
    this.canvas.remove();
    if (this.homeBtn) this.homeBtn.remove();   // (to-do 49: the party map's WHOLE PARTY key)
    this.host = null;
  }
}

// to-do 26: your ship's states (toad-uplink.ps1 Get-ShipState makes the word; the page only draws it)
export const SHIP_STATES = new Set(['ok', 'nav', 'spool', 'qt', 'hit', 'dmg', 'dead', 'off', 'nodata']);
// to-do 75: shield sides as the game's 5.0 feed sends them, a plain list of numbers: 1 = one bubble, 2 or 3 = front +
// back, 4 or more = front, back, left, right (the first four count). The game doesn't name them: that order is our best
// reading, to be checked on the first 5.0 recording. A model's nose looks down -Z (SHIP_NOSE -1), its right is +X.
const SHIP_NOSE = -1;
function shieldArcs(vals) {
  const F = SHIP_NOSE < 0 ? -Math.PI / 2 : Math.PI / 2, B = F + Math.PI, R = SHIP_NOSE < 0 ? 0 : Math.PI, L = R + Math.PI;
  const v = vals.slice(0, 4);
  if (v.length === 1) return [{ c: F, span: Math.PI * 2, v: v[0], i: 0 }];
  if (v.length < 4) return [{ c: F, span: Math.PI, v: v[0], i: 0 }, { c: B, span: Math.PI, v: v[1], i: 1 }];
  return [{ c: F, span: Math.PI / 2, v: v[0], i: 0 }, { c: B, span: Math.PI / 2, v: v[1], i: 1 },
    { c: L, span: Math.PI / 2, v: v[2], i: 2 }, { c: R, span: Math.PI / 2, v: v[3], i: 3 }];
}
// (a side's colour: strong green, weak amber, nearly gone or down red)
const shieldCol = p => p >= 60 ? COLOURS.ok : p >= 25 ? COLOURS.amber : COLOURS.red;
const STREAKS = 70;
function shipColour(s) {
  return (s === 'hit' || s === 'dead') ? COLOURS.shipHit : s === 'dmg' ? COLOURS.shipDamaged : (s === 'off' || s === 'nodata') ? COLOURS.shipOff : COLOURS.ok;
}
// one ship on its pad, turning slowly. setShip(url | null, state); null = nothing (the page shows a picture)
export class ShipStage extends HoloStage {
  constructor(host, opts = {}) {
    super(host, opts);
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.spin = opts.spin ?? 0.16;
    this.el = (opts.el ?? 17) * Math.PI / 180;
    this.yaw = opts.yaw ?? -0.65;
    this.url = null;
    this.col = colourOf('ok');
    this.gear = '';   // (item 26: the landing gear's word; gearObj / hullObj / gearH / gearK while a ship with its gear apart shows)
  }
  // item 26: the landing gear, the game's own word ('' = not known = down, as the model is)
  setGear(w) {
    if (w === this.gear) return;
    this.gear = w;
    this.dirty = true;
  }
  async setShip(url, state) {
    // (to-do 26: state may be your ship's state word, SHIP_STATES; anything else = a colour word, as before)
    const ss = SHIP_STATES.has(state) ? state : null;
    const col = ss ? shipColour(ss) : colourOf(state);
    const same = url === this.url;
    this.col = col;
    if (same) { if (ss) this.setState(ss); else { this.setState('ok', col); } this.dirty = true; return true; }
    this.shipState = ss || 'ok';
    if (ss === 'dead') this.breakAt = this.clock;   // (a ship that comes in already destroyed breaks up too)
    this.url = url;
    if (!url) { this.clear(); return false; }
    let model;
    try { model = await loadThm(url); } catch (e) { if (this.url === url && !this.dead) { this.clear(); this.url = null; } return false; }
    if (this.url !== url || this.dead) return false;
    this.clear();
    // (item 26: the hull and its landing gear apart, when the ship's part table marks the gear)
    const so = shipObject(model, this.col);
    const ship = so.obj;
    this.gearObj = so.gear; this.hullObj = so.hull; this.gearH = so.gearH;
    const s = model.size;
    // (the pad just wider than the ship turning on it)
    const rs = Math.hypot(s.x, s.z) / 2;
    const r = Math.max(s.x, s.z) * 0.56;
    const lift = r * 0.05;
    ship.position.y = s.y / 2 + lift;
    this.ship = ship;
    this.padR = r;
    this.cell = model.cell;
    this.pad = makePad(r, this.col);
    this.root.add(this.pad, ship);
    // (what must stay in the picture: the pad's outer ring and arcs, the ship at any turn)
    this.pts = [...ringPts(r * 1.1, 0), ...ringPts(r * 1.04, r * 0.26), ...ringPts(rs, lift), ...ringPts(rs, lift + s.y)];
    this.pad.children.forEach(c => { c.userData.spin0 = c.userData.spin || 0; });
    this.mid = model.mid || null;
    this.fit();
    this.applyState();
    stepGear(this, 0, true);   // (a ship that comes in shows its gear as it is now, no motion)
    this.buildSeats();
    this.dirty = true;
    return true;
  }
  // ------------------------------------------------ item 76: the crew's seats on your ship
  // the game's own seat spots (seat-spots.json: metres, in the frame of the model's own file), each a small ring that
  // turns with the ship: a seat the party leader put someone on glows green with a stem and their name over it (yours:
  // brighter, YOU); an empty seat stays a faint ring. list: [{ p: [x, y, z], names: [...], me }] ([] = none). The rings
  // have their own group (not the ship's), so the ship's state colours never touch them; a spot outside this model's
  // box (another model drawn for the ship) gets no ring
  setSeats(list) {
    const sig = JSON.stringify(list || []);
    if (sig === this.seatSig) return;
    this.seatSig = sig;
    this.seatList = list || [];
    this.buildSeats();
  }
  dropSeats() {
    if (this.seatG) { if (this.seatG.parent) this.seatG.parent.remove(this.seatG); drop(this.seatG); }
    this.seatG = null;
    for (const t of this.seatTags || []) t.el.remove();
    this.seatTags = [];
  }
  buildSeats() {
    this.dropSeats();
    this.dirty = true;
    if (!this.ship || !this.mid || !this.seatList || !this.seatList.length) return;
    const sz = this.ship.userData.size, mid = this.mid;
    const rr = Math.min(2.4, Math.max(0.35, Math.max(sz.x, sz.z) * 0.014)), stem = rr * 2.4;
    const g = new THREE.Group();
    for (const s of this.seatList) {
      if (!Array.isArray(s.p) || s.p.length !== 3) continue;
      const x = s.p[0] - mid.x, y = s.p[1] - mid.y, z = s.p[2] - mid.z;
      if (Math.abs(x) > sz.x / 2 + 1 || Math.abs(y) > sz.y / 2 + 1 || Math.abs(z) > sz.z / 2 + 1) continue;
      const on = !!(s.names && s.names.length);
      const segs = [...circleSegs(rr, 0, 24, 1), ...circleSegs(rr * 0.4, 0, 12, on ? 1 : 0.4)];
      if (on) segs.push([0, 0, 0, 0, stem, 0, 0.9]);
      const m = new THREE.LineSegments(linesGeo(segs), lineMaterial(on ? COLOURS.ok : COLOURS.soft, s.me ? 2.4 : on ? 1.6 : 0.6));
      m.position.set(x, y, z);
      m.frustumCulled = false;
      g.add(m);
      if (on) {
        const el = document.createElement('div');
        el.className = 'seat-tag' + (s.me ? ' me' : '');
        el.textContent = s.names.join(' + ');
        this.host.appendChild(el);
        this.seatTags.push({ el, at: new THREE.Vector3(x, y + stem, z), key: '' });
      }
    }
    this.seatG = g;
    this.root.add(g);
    this.syncSeats();
  }
  syncSeats() {
    if (!this.seatG || !this.ship) return;
    this.seatG.position.copy(this.ship.position);
    this.seatG.rotation.copy(this.ship.rotation);
    this.seatG.visible = this.ship.visible !== false;
  }
  // (each name over its seat's stem, kept inside the picture)
  placeSeatTags() {
    if (!this.seatTags || !this.seatTags.length || !this.seatG) return;
    this.seatG.updateMatrixWorld(true);
    const W = this.w, H = this.h, s = this.ui || 1, hide = this.shipState === 'off' || this.shipState === 'nodata';
    for (const t of this.seatTags) {
      _p.copy(t.at).applyMatrix4(this.seatG.matrixWorld).project(this.camera);
      const w = t.el.offsetWidth, h = t.el.offsetHeight;
      const l = Math.round(Math.max(2 * s, Math.min(W - w - 2 * s, (_p.x + 1) / 2 * W - w / 2)));
      const tp = Math.round(Math.max(2 * s, Math.min(H - h - 2 * s, (1 - _p.y) / 2 * H - h)));
      const key = `${l},${tp},${hide}`;
      if (key === t.key) continue;
      t.key = key;
      t.el.style.transform = `translate(${l}px,${tp}px)`;
      t.el.style.visibility = hide ? 'hidden' : '';
    }
  }
  // ------------------------------------------------ to-do 26: your ship's state, drawn as layers around the hologram
  // (the ship's own drawing never changes: only its colour, how bright it is, and lines added around it)
  setState(s, col) {
    const prev = this.shipState;
    this.shipState = s;
    if (col) this.col = col; else this.col = shipColour(s);
    if (s === 'dead' && prev !== 'dead') this.breakAt = this.clock;
    if (s === prev && !col && this.fxFor === s) return;
    this.applyState();
  }
  dropFx() {
    for (const o of [this.fx, this.streaks]) if (o && o.parent) { o.parent.remove(o); drop(o); }
    this.fx = this.streaks = this.sparks = this.charge = this.shock = null;
    this.fxFor = null;
  }
  applyState() {
    if (!this.ship) return;
    this.dropFx();
    const s = this.shipState || 'ok', ship = this.ship, pad = this.pad, r = this.padR, sz = ship.userData.size;
    setColour(ship, this.col);
    setFade(ship, 1);
    ship.position.x = 0;
    // (the pad is the projector: it stays the holograms' one green; it only dims and stops when the ship is gone or off)
    setColour(pad, COLOURS.ok);
    setFade(pad, s === 'qt' ? 0.3 : (s === 'dead' || s === 'nodata') ? 0.4 : s === 'off' ? 0.5 : 1);
    const still = s === 'dead' || s === 'off' || s === 'nodata';
    pad.children.forEach(c => { c.userData.spin = still && s !== 'nodata' ? 0 : c.userData.spin0 * (s === 'spool' ? 9 : 1); });
    this.fx = new THREE.Group();
    this.root.add(this.fx);
    const ok = COLOURS.ok;
    if (s === 'spool') {   // rings charge up from the pad towards the ship
      this.charge = [0, 1, 2].map(() => { const m = new THREE.LineSegments(linesGeo(circleSegs(r * 0.92, 0, 96, 1)), lineMaterial(ok, 0.9)); this.fx.add(m); return m; });
    }
    if (s === 'qt') {   // light streaks flow past the ship along its length (they turn with it)
      const n = STREAKS, W = Math.min(sz.x, sz.z, sz.y * 2.5);
      const g = linesGeo(Array.from({ length: n }, () => [0, 0, 0, 0, 0, 1, 0]));
      g.userData.st = Array.from({ length: n }, () => ({ a: Math.random() * Math.PI * 2, rr: W * (0.55 + Math.random() * 0.9),
        len: sz.z * (0.25 + Math.random() * 0.55), off: Math.random(), sp: 0.6 + Math.random() * 0.8 }));
      this.streaks = new THREE.LineSegments(g, lineMaterial(COLOURS.soft, 1.4));
      this.streaks.frustumCulled = false;
      ship.add(this.streaks);
    }
    if (s === 'hit') {   // a shock ring runs out over the pad with each flash
      this.shock = new THREE.LineSegments(linesGeo(circleSegs(r, 0.01, 128, 1)), lineMaterial(this.col, 1.2));
      this.fx.add(this.shock);
    }
    if (s === 'dead') {   // sparks drift off the wreck
      const n = 26, L = Math.max(sz.x, sz.z);
      const g = linesGeo(Array.from({ length: n }, () => [0, 0, 0, 0, 0, 0, 0]));
      g.userData.st = Array.from({ length: n }, () => ({ d: new THREE.Vector3(Math.random() - 0.5, Math.random() * 0.6, Math.random() - 0.5).normalize(), o: Math.random(), L }));
      this.sparks = new THREE.LineSegments(g, lineMaterial(this.col, 1.2));
      this.sparks.frustumCulled = false;
      this.fx.add(this.sparks);
    }
    this.fxFor = s;
    this.dirty = true;
  }
  fxTick(dt, t) {
    const s = this.fxFor, ship = this.ship;
    if (!s || !ship) return;
    const sz = ship.userData.size;
    if (s === 'nav') setFade(this.pad.children[0], 0.75 + 0.25 * Math.sin(t * 2.2));
    if (s === 'spool' && this.charge) this.charge.forEach((m, i) => { const p = ((t * 0.7) + i / 3) % 1; m.position.y = p * sz.y * 1.4; m.scale.setScalar(1 - p * 0.35); setFade(m, 1 - p); });
    if (s === 'qt' && this.streaks) {
      const g = this.streaks.geometry, P = g.attributes.position.array, Wt = g.attributes.sharp.array, L = sz.z;
      g.userData.st.forEach((u, i) => {
        const p = (u.off + t * u.sp) % 1, z = (0.5 - p) * L * 2.4, y = Math.sin(u.a) * u.rr * 0.6, x = Math.cos(u.a) * u.rr;
        P.set([x, y, z, x, y, z - u.len], i * 6);
        Wt[i * 2] = Wt[i * 2 + 1] = Math.sin(p * Math.PI) * 0.9;
      });
      g.attributes.position.needsUpdate = g.attributes.sharp.needsUpdate = true;
    }
    if (s === 'hit' && this.shock) {
      const p = (t % 1.1) / 1.1, on = p < 0.12 || (p > 0.3 && p < 0.38);
      setFade(ship, on ? 1.9 : 1);
      this.shock.scale.setScalar(0.6 + p * 0.8); setFade(this.shock, 1 - p);
    }
    if (s === 'dmg') setFade(ship, Math.sin(t * 37) > 0.93 || Math.sin(t * 11.3) > 0.985 ? 0.45 : 1);
    if (s === 'dead' && this.sparks) {
      const k = t - (this.breakAt ?? -9);
      // (first a short break-up: hard flicker and a shake; then the wreck stays dim, flickering now and then)
      if (k < 1.6) { setFade(ship, Math.sin(k * 60) > 0 ? 1.6 : 0.3); this.ship.position.x = Math.sin(k * 90) * sz.x * 0.01; }
      else { setFade(ship, Math.sin(t * 23) > 0.6 ? 0.18 : 0.42); this.ship.position.x = 0; }
      const g = this.sparks.geometry, P = g.attributes.position.array, Wt = g.attributes.sharp.array;
      g.userData.st.forEach((u, i) => {
        const p = (u.o + t * 0.25) % 1, d = u.d, L = u.L, x = d.x * L * 0.7 * p, y = sz.y * 0.6 + d.y * L * 0.5 * p, z = d.z * L * 0.7 * p;
        P.set([x, y, z, x + d.x * L * 0.12, y + d.y * L * 0.12, z + d.z * L * 0.12], i * 6);
        Wt[i * 2] = Wt[i * 2 + 1] = (1 - p) * 0.9;
      });
      g.attributes.position.needsUpdate = g.attributes.sharp.needsUpdate = true;
    }
    if (s === 'off') setFade(ship, 0.5);
    if (s === 'nodata') setFade(ship, 0.22);
  }
  clear() {
    this.dropFx();
    this.dropSeats();
    for (const c of [...this.root.children]) { this.root.remove(c); drop(c); }
    this.ship = null;
    this.mid = null;
    this.pad = null;
    this.pts = null;
    this.padR = 0;
    this.gearObj = this.hullObj = null;
  }
  fit() {
    if (!this.pts) return;
    let d = fitCamera(this.camera, this.pts, this.el, this.opts.margin || 0.94);
    if (this.opts.zoom && this.opts.zoom !== 1) {
      const dir = this.camera.getWorldDirection(new THREE.Vector3());
      const t = this.camera.position.clone().addScaledVector(dir, d);
      d *= this.opts.zoom;
      this.camera.position.copy(t).addScaledVector(dir, -d);
    }
    if (this.ship) setWireScale(this.ship, this.cell * pxPerUnit(this.camera, d, this.h * this.pr));
    this.ui = (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16;
    this.hdgKey = '';
  }
  animate(dt, t) {
    if (this.ship) this.ship.rotation.y = this.yaw + t * this.spin;
    if (this.pad) this.pad.children.forEach(c => { if (c.userData.spin) c.rotation.y += c.userData.spin * dt; });
    this.fxTick(dt, t);
    stepGear(this, dt);   // (item 26: after the state's look, so the gear is as bright as the hull)
    this.syncSeats();   // (item 76)
  }
  // the page's heading label (.hdg next to the stage): just under the pad's front-left edge, where the turning
  // ship never comes (the page's own place for it stays while there is no model)
  after() {
    this.placeSeatTags();   // (item 76)
    const slot = this.host.parentElement, box = slot && slot.parentElement;   // (stage in its page slot, the label next to the slot)
    const lab = box ? box.querySelector(':scope > .hdg') : null;
    if (lab !== this.hdg) { this.hdg = lab; this.hdgKey = ''; }
    if (!lab) return;
    if (!this.ship || !this.padR) { if (lab.style.cssText) lab.style.cssText = ''; this.hdgKey = ''; return; }
    const R = this.padR * 1.1, s = this.ui || 1;
    _p.set(-R * 0.6, 0, R * 0.8).project(this.camera);
    const W = this.w, H = this.h, w = lab.offsetWidth, h = lab.offsetHeight;
    const x = (_p.x + 1) / 2 * W, y = (1 - _p.y) / 2 * H;
    const l = Math.round(Math.max(4 * s, Math.min(W - w - 4 * s, x - w / 2)));
    const t = Math.round(Math.max(4 * s, Math.min(H - h - 2 * s, y + 6 * s)));
    const key = `${l},${t}`;
    if (key === this.hdgKey) return;
    this.hdgKey = key;
    lab.style.cssText = `left:0;top:0;bottom:auto;transform:translate(${l}px,${t}px)`;
  }
}

// which way the character faces: the game's models stand up through a "CryEngine_Z_up" node (-90 degrees about X),
// which leaves their front pointing to -Z, away from the camera (fitCamera puts it on the +Z side). Half a turn on
// the whole figure (body + every piece of gear together) brings the front to you. Keep it here, in one place.
const FIGURE_FORWARD = Math.PI;

// the body parts the game names in its injury notices (head, torso, left / right arm and leg), as the pilot model's
// own meshes. Each piece of the figure (body or gear) is split by part, so a hurt part can take its own colour:
// minor = hurt1 (amber), moderate or severe = hurt2 (red), in the holograms' tone; the drawing itself stays the same
export const BODY_PARTS = ['head', 'torso', 'armL', 'armR', 'legL', 'legR'];
const HURT_COLOUR = { minor: 'hurt1', moderate: 'hurt2', severe: 'hurt2' };
// each part's box (figure space) from the pilot's body meshes; v = its size, so where two boxes meet (shoulder,
// neck, hip) the smaller part (arm, head, leg) wins
function partBoxes(pilot) {
  pilot.updateMatrixWorld(true);
  const out = [], s = new THREE.Vector3();
  BODY_PARTS.forEach((p, i) => {
    let node = null;
    pilot.traverse(o => { if (!node && o.name === 'body_' + p) node = o; });
    // (to-do 24's posed figure leaves out the bare part under a piece of armour: its skeleton part stands in)
    if (!node) pilot.traverse(o => { if (!node && o.name === 'bones_' + p) node = o; });
    if (!node) return;
    const b = new THREE.Box3().setFromObject(node);
    b.getSize(s);
    out.push({ i, b, v: s.x * s.y * s.z });
  });
  return out;
}
function partOf(boxes, q) {
  let best = 1, bd = Infinity, bv = Infinity;   // (nothing to go by: the torso)
  for (const x of boxes) {
    const d = x.b.distanceToPoint(q);
    if (d < bd - 1e-4 || (d <= bd + 1e-4 && x.v < bv)) { bd = d; bv = x.v; best = x.i; }
  }
  return best;
}
// a mesh's triangles sorted by part, one draw group per part (group n = BODY_PARTS[n]; group NO_PART = not the
// body: what's in the hand, a helmet on the hip; never coloured, never picked). fixed = the whole mesh's part
// (a piece under a body_* node), else each triangle by the boxes
const NO_PART = BODY_PARTS.length;
const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3();
function splitTris(geo, mat, boxes, fixed = null, vp = null) {
  const pos = geo.getAttribute('position'), idx = geo.index;
  const n = (idx ? idx.count : pos.count) / 3;
  const lists = [...BODY_PARTS, 'none'].map(() => []);
  for (let t = 0; t < n; t++) {
    const i0 = idx ? idx.getX(t * 3) : t * 3, i1 = idx ? idx.getX(t * 3 + 1) : t * 3 + 1, i2 = idx ? idx.getX(t * 3 + 2) : t * 3 + 2;
    if (fixed !== null) { lists[fixed].push(i0, i1, i2); continue; }
    if (vp) { const p1 = vp.getX(i1); lists[p1 === vp.getX(i2) ? p1 : vp.getX(i0)].push(i0, i1, i2); continue; }
    _a.fromBufferAttribute(pos, i0).add(_b.fromBufferAttribute(pos, i1)).add(_c.fromBufferAttribute(pos, i2)).multiplyScalar(1 / 3).applyMatrix4(mat);
    lists[partOf(boxes, _a)].push(i0, i1, i2);
  }
  const g = new THREE.BufferGeometry();
  for (const k in geo.attributes) g.setAttribute(k, geo.attributes[k]);
  const all = new Uint32Array(n * 3);
  let o = 0;
  lists.forEach((l, i) => { all.set(l, o); g.addGroup(o, l.length, i); o += l.length; });
  g.setIndex(new THREE.BufferAttribute(all, 1));
  g.computeBoundingSphere();
  g.userData.own = true;
  return g;
}
// (a wire's points by place: its parts from the mesh's own points)
const posKey = (pos, i) => Math.round(pos.getX(i) * 1e4) + ',' + Math.round(pos.getY(i) * 1e4) + ',' + Math.round(pos.getZ(i) * 1e4);
function partsByPlace(geo, vp) {
  const pos = geo.getAttribute('position'), m = new Map();
  for (let i = 0; i < pos.count; i++) { const k = posKey(pos, i); if (!m.has(k)) m.set(k, vp.getX(i)); }
  return m;
}
// the same for a wire (line pairs)
function splitSegs(geo, mat, boxes, fixed = null, pmap = null) {
  const pos = geo.getAttribute('position'), sh = geo.getAttribute('sharp');
  const n = pos.count / 2;
  const lists = [...BODY_PARTS, 'none'].map(() => []);
  for (let s = 0; s < n; s++) {
    if (fixed !== null) { lists[fixed].push(s); continue; }
    const pk = pmap && (pmap.get(posKey(pos, s * 2)) ?? pmap.get(posKey(pos, s * 2 + 1)));
    if (pk !== undefined && pk !== null) { lists[pk].push(s); continue; }
    _a.fromBufferAttribute(pos, s * 2).add(_b.fromBufferAttribute(pos, s * 2 + 1)).multiplyScalar(0.5).applyMatrix4(mat);
    lists[partOf(boxes, _a)].push(s);
  }
  const P = new Float32Array(n * 6), W = new Float32Array(n * 2);
  const g = new THREE.BufferGeometry();
  let o = 0;
  lists.forEach((l, i) => {
    g.addGroup(o * 2, l.length * 2, i);
    for (const s of l) {
      for (let k = 0; k < 2; k++) { P.set([pos.getX(s * 2 + k), pos.getY(s * 2 + k), pos.getZ(s * 2 + k)], (o * 2 + k) * 3); W[o * 2 + k] = sh.getX(s * 2 + k); }
      o++;
    }
  });
  g.setAttribute('position', new THREE.BufferAttribute(P, 3));
  g.setAttribute('sharp', new THREE.BufferAttribute(W, 1));
  g.computeBoundingSphere();
  g.userData.own = true;
  return g;
}
// a GLB scene as a hologram like holoGlb, each piece split by body part: one material per part (in BODY_PARTS order)
function figureGlb(scene, col, boxes, skip = () => false) {
  const g = new THREE.Group();
  scene.updateMatrixWorld(true);
  // (to-do 24's posed figure and pilot.glb name their pieces: body_<part> = that part, whole; 'held' = not the body;
  //  'helmet' = the head while it sits on it, not the body when it hangs on the hip hook)
  const head = boxes.find(x => x.i === 0);
  const helmetPart = new Map();
  const fixedOf = o => {
    for (let p = o; p && p !== scene; p = p.parent) {
      const nm = p.name || '';
      if (nm === 'held') return NO_PART;
      if (nm === 'helmet') {
        if (!helmetPart.has(p)) {
          const c = new THREE.Box3().setFromObject(p).getCenter(new THREE.Vector3());
          helmetPart.set(p, head && head.b.distanceToPoint(c) < 0.12 ? 0 : NO_PART);
        }
        return helmetPart.get(p);
      }
      const k = /^body_/.test(nm) ? BODY_PARTS.indexOf(nm.slice(5)) : -1;
      if (k >= 0) return k;
    }
    return null;
  };
  scene.traverse(o => {
    if (!o.isMesh || skip(o)) return;
    const geo = o.geometry;
    let edges = edgeCache.get(geo);
    if (!edges) {
      edges = new THREE.EdgesGeometry(geo, 24);
      edges.setAttribute('sharp', new THREE.BufferAttribute(new Float32Array(edges.getAttribute('position').count).fill(0.75), 1));
      edgeCache.set(geo, edges);
    }
    const holder = new THREE.Group();
    holder.matrixAutoUpdate = false;
    holder.matrix.copy(o.matrixWorld);
    // (a posed figure's armour knows each point's part from its bones: figpose.js freeze)
    const fixed = fixedOf(o), vp = fixed === null ? geo.getAttribute('part') : null;
    const tris = splitTris(geo, o.matrixWorld, boxes, fixed, vp), segs = splitSegs(edges, o.matrixWorld, boxes, fixed, vp ? partsByPlace(geo, vp) : null);
    const groups = [...BODY_PARTS, 'none'];
    const pre = new THREE.Mesh(geo, prepassMaterial); pre.renderOrder = 0;
    const body = new THREE.Mesh(tris, groups.map(() => bodyMaterial(col))); body.renderOrder = 1; body.userData.pick = true;
    const seen = new THREE.LineSegments(segs, groups.map(() => wireMaterial(col, LOOK.wire * 0.8, false, 0.004))); seen.renderOrder = 2;
    const mask = new THREE.Mesh(tris, groups.map(() => maskMaterial(col))); mask.layers.set(1);
    holder.add(pre, body, seen, mask);
    g.add(holder);
  });
  useModel(g, scene.userData.url);
  return g;
}
const _ray = new THREE.Raycaster(), _ndc = new THREE.Vector2();

// the character: the pilot's body parts and the gear on them, swaying gently on a small pad, facing you;
// drag (or swipe) sideways to turn it yourself
export class FigureStage extends HoloStage {
  constructor(host, opts = {}) {
    super(host, Object.assign({ fov: 22 }, opts));
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.spin = opts.spin ?? 0.22;
    this.sig = '';
  }
  // parts: [{ url, hide: [mesh names of the pilot this item covers] }]; body = the pilot's own GLB
  async setFigure(bodyUrl, items, state) {
    const col = colourOf(state);
    const sig = bodyUrl + '|' + items.map(i => i.url).join('|');
    this.col = col;
    if (sig === this.sig) { setColour(this.root, col); this.paint(); return true; }
    this.sig = sig;
    let scenes;
    try { scenes = await Promise.all([loadGlb(bodyUrl), ...items.map(i => loadGlb(i.url).catch(() => null))]); }
    catch (e) { if (sig === this.sig) this.sig = ''; return false; }
    if (sig !== this.sig || this.dead) return false;
    for (const c of [...this.root.children]) { this.root.remove(c); drop(c); }
    const hide = new Set(items.flatMap(i => i.hide || []));
    // (the pilot's body parts only: its bones_* parts are a skeleton drawn for another use)
    const under = (o, test) => { for (let p = o; p; p = p.parent) if (test(p.name || '')) return true; return false; };
    const fig = new THREE.Group();
    const boxes = partBoxes(scenes[0]);
    fig.add(figureGlb(scenes[0], col, boxes, o => under(o, n => n.startsWith('bones_') || hide.has(n))));
    scenes.slice(1).forEach(s => { if (s) fig.add(figureGlb(s, col, boxes)); });
    fig.updateMatrixWorld(true);
    this.picks = [];
    fig.traverse(o => { if (o.userData.pick) this.picks.push(o); });
    // (to-do 24: a posed figure is fitted by its body; what's in the hand may reach out past the card's middle)
    const box = new THREE.Box3();
    if (scenes[0].userData.posed) {
      scenes[0].updateMatrixWorld(true);
      for (const c of scenes[0].children) if (c.name !== 'held') box.expandByObject(c);
    }
    if (box.isEmpty()) box.setFromObject(fig);
    const size = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3());
    fig.position.set(-mid.x, -box.min.y, -mid.z);
    const turn = new THREE.Group();
    turn.add(fig);
    this.fig = turn;
    // (owner 12-07: the figure fills its card: fitted to the body itself, not a full turn; the sway hardly widens it,
    //  and the floor ring sits just outside the feet)
    const r = Math.max(size.x, size.z) * 0.52;
    this.root.add(makePad(r, col), turn);
    this.box = { size, mid };
    const hx = size.x * 0.52, hz = size.z * 0.52;
    this.pts = [...ringPts(r, 0), ...[0, size.y].flatMap(y => [[-hx, -hz], [hx, -hz], [-hx, hz], [hx, hz]].map(([x, z]) => new THREE.Vector3(x, y, z)))];
    this.fit();
    this.paint();
    return true;
  }
  fit() {
    if (!this.pts) return;
    fitCamera(this.camera, this.pts, (this.opts.el ?? 9) * Math.PI / 180, this.opts.margin || 0.95);
  }
  // injuries: { head|torso|armL|armR|legL|legR: 'minor'|'moderate'|'severe' }; a hurt part takes its colour
  setHurt(hurt) {
    const h = hurt || {};
    const key = BODY_PARTS.map(p => h[p] || '').join(',');
    if (key === this.hurtKey) return;
    this.hurtKey = key;
    this.hurt = h;
    this.paint();
  }
  // (hologram status pull, 2026-12-09) the figure's own status: '' = as it is; 'down' = you're down: it pulses slowly
  // (its colour is already red); 'noair' = no helmet where the air isn't safe: the whole figure pulses red.
  // (Dead: pages.js draws it grey, without its hurt colours.) Only its colour and brightness change, never its look.
  setFx(fx) {
    const f = fx === 'down' || fx === 'noair' ? fx : '';
    if (f === (this.fx || '')) return;
    this.fx = f;
    this.paint();
  }
  paint(k = null) {
    if (!this.fig) return;
    const hurt = this.hurt || {};
    let cols = BODY_PARTS.map(p => (hurt[p] ? colourOf(HURT_COLOUR[hurt[p]] || 'hurt2') : this.col || COLOURS.ok));
    cols.push(this.col || COLOURS.ok);   // (NO_PART: never a hurt colour)
    // (a pulse, k 0..1: 'down' dims and brightens, 'noair' turns towards red and back)
    if (this.fx && k !== null) {
      const red = COLOURS.red;
      cols = this.fx === 'down' ? cols.map(c => c.map(v => v * (0.4 + 0.6 * k)))
        : cols.map(c => c.map((v, i) => (v + (red[i] - v) * k) * (0.75 + 0.25 * k)));
    }
    this.fig.traverse(o => {
      if (!Array.isArray(o.material)) return;
      o.material.forEach((m, i) => { if (m.uniforms && m.uniforms.uCol) m.uniforms.uCol.value.set(...cols[i]); else if (m.color) m.color.setRGB(...cols[i]); });
    });
    this.dirty = true;
  }
  // a press that didn't turn the figure: which body part is under it (null = none); opts.onPart(part, event)
  pick(e) {
    if (!this.fig || !this.picks || !this.opts.onPart) return;
    this.opts.onPart(this.partAt(e.clientX, e.clientY), e);
  }
  // which body part is at this point of the screen (null = none)
  partAt(cx, cy) {
    if (!this.fig || !this.picks) return null;
    const r = this.canvas.getBoundingClientRect();
    this.fig.updateMatrixWorld(true);
    // (arms are thin: a press just beside a part counts too, the nearest ring of spots first, up to ~1 rem away)
    const reach = (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) * 1.0;
    for (const d of [0, 0.35, 0.7, 1]) {
      const n = d ? 8 : 1;
      for (let k = 0; k < n; k++) {
        const x = cx + Math.cos(k / n * Math.PI * 2) * d * reach, y = cy + Math.sin(k / n * Math.PI * 2) * d * reach;
        _ndc.set((x - r.left) / r.width * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
        _ray.setFromCamera(_ndc, this.camera);
        // (NO_PART = what's in the hand or on the hip: not a body part, so a press goes through it to what's behind)
        const hit = _ray.intersectObjects(this.picks, false).find(h => h.face && h.face.materialIndex < NO_PART);
        if (hit) return BODY_PARTS[hit.face.materialIndex];
      }
    }
    return null;
  }
  // (owner 2026-12-08) the mouse over the figure, no button down: opts.onHover(part | null, event), at most once a
  // frame; turning the figure, or leaving it, = null
  hoverOn() {
    const c = this.canvas;
    let ev = null, raf = 0, last;
    const run = () => {
      raf = 0;
      if (!ev || !this.opts.onHover) return;
      const part = this.held ? null : this.partAt(ev.clientX, ev.clientY);
      if (part !== last || part) this.opts.onHover(part, ev);
      last = part;
    };
    c.addEventListener('pointermove', e => {
      if (e.pointerType === 'touch') return;
      ev = e;
      if (!raf) raf = requestAnimationFrame(run);
    });
    c.addEventListener('pointerleave', e => {
      if (e.pointerType === 'touch') return;
      ev = null; last = null;
      if (this.opts.onHover) this.opts.onHover(null, e);
    });
  }
  // drag (or swipe) sideways on the figure to turn it; a press that doesn't move stays a click
  grab() {
    const c = this.canvas;
    c.style.cursor = 'grab';
    c.style.touchAction = 'pan-y';   // (a sideways swipe turns it, an up / down swipe still scrolls the page)
    let id = null, x0 = 0, last = 0;
    c.addEventListener('pointerdown', e => {
      if (e.button !== 0 || id !== null) return;
      id = e.pointerId; x0 = last = e.clientX; this.moved = false;
    });
    c.addEventListener('pointermove', e => {
      if (e.pointerId !== id) return;
      if (!this.held && Math.abs(e.clientX - x0) < 4) return;
      if (!this.held) {
        this.held = true; c.setPointerCapture(id); c.style.cursor = 'grabbing';
        this.yaw += this.swayNow || 0; this.sway = 0;   // (the sway stops where it is: no jump under your finger)
      }
      this.moved = true;
      this.yaw += (e.clientX - last) / Math.max(120, this.w) * Math.PI * 2;   // (across the whole stage = one full turn)
      last = e.clientX;
      this.dirty = true;
    });
    const up = e => {
      if (e.pointerId !== id) return;
      id = null;
      if (this.held) { this.held = false; this.idle = 0; c.style.cursor = 'grab'; }
      else if (e.type === 'pointerup') this.pick(e);
    };
    c.addEventListener('pointerup', up);
    c.addEventListener('pointercancel', up);
  }
  animate(dt, t) {
    if (!this.fig) return;
    if (this.yaw === undefined) { this.yaw = 0; this.sway = 1; this.idle = 0; this.grab(); this.hoverOn(); }
    if (!this.held) {
      this.idle += dt;
      // (after letting go: 'back' = after a few seconds it eases back to facing you, 'stay' = it stays where you left it)
      if ((this.opts.letGo ?? 'back') === 'back' && this.idle > 4 && this.yaw) {
        const w = Math.atan2(Math.sin(this.yaw), Math.cos(this.yaw));   // (the short way round)
        this.yaw = Math.abs(w) < 0.002 ? 0 : w * (1 - Math.min(1, dt * 1.6));
      }
      if (this.idle > 1) this.sway = Math.min(1, this.sway + dt * 0.5);
    }
    this.swayNow = Math.sin(t * this.spin) * 0.9 * this.sway;
    this.fig.rotation.y = FIGURE_FORWARD + this.yaw + this.swayNow;
    // (the status pulse: down = slow, about once in 2.6 s; no air = about once a second)
    if (this.fx) this.paint(0.5 - 0.5 * Math.cos(t * Math.PI * 2 / (this.fx === 'down' ? 2.6 : 1.1)));
  }
}

// the party map (the approved SOCIAL mock): each squad on a round projector pad, the pads in a ring floating over the
// planet the party is near (a globe of dots: land brighter than sea, the side towards the sun brighter), the ships on
// the pads as holograms in their meaning colour. tags: the page's HTML name tags, moved here every frame to just above
// their ship (tags that would cover each other move apart, their pointer stretched down to the ship); each squad's
// name under its pad. opts.onPick(ref): a ship pressed.
const PLANET_VERT = `
uniform float uSize;
uniform vec3 uSun;
varying float vW;
float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x) {
  vec3 i = floor(x);
  vec3 f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1.0, 0.0, 0.0)), f.x), mix(hash(i + vec3(0.0, 1.0, 0.0)), hash(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
             mix(mix(hash(i + vec3(0.0, 0.0, 1.0)), hash(i + vec3(1.0, 0.0, 1.0)), f.x), mix(hash(i + vec3(0.0, 1.0, 1.0)), hash(i + vec3(1.0, 1.0, 1.0)), f.x), f.y), f.z);
}
float fbm(vec3 p) {
  float s = 0.0;
  float a = 0.5;
  for (int o = 0; o < 5; o++) { s += a * vnoise(p); p = p * 2.03 + vec3(1.7, 9.2, 3.1); a *= 0.5; }
  return s / 0.97;
}
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  // (land and sea, ice near the poles, a little grain; the side towards the sun brighter; bright dots bigger)
  float land = smoothstep(0.47, 0.57, fbm(position * 2.3 + vec3(4.0, 1.0, 7.0)));
  float ice = smoothstep(0.8, 0.92, abs(position.y));
  float w = mix(0.13, 0.8, max(land, ice * 0.8)) * (0.75 + 0.5 * vnoise(position * 17.0));
  vec3 nw = normalize(mat3(modelMatrix) * position);
  float lit = 0.28 + 0.72 * clamp(dot(nw, uSun) * 0.6 + 0.4, 0.0, 1.0);
  vW = w * lit;
  gl_PointSize = max(1.0, uSize * (0.6 + 0.6 * w) / -mv.z);
  gl_Position = projectionMatrix * mv;
}`;
const PLANET_FRAG = `
uniform vec3 uCol;
uniform float uGain;
uniform float uFade;
varying float vW;
void main() {
  vec2 d = gl_PointCoord - 0.5;
  float r = dot(d, d);
  if (r > 0.25) discard;
  float lum = vW * uGain * uFade * (1.0 - r * 2.4);
  gl_FragColor = vec4(uCol * lum, lum);
}`;

// name tags that would cover each other (or a squad's name) move apart: sideways when that is the shorter way, else
// the higher one up; two squads' names side by side; every tag stays inside the map
function spread(boxes, gap, W, H) {
  const live = boxes.filter(b => b.shown);
  for (let it = 0; it < 24; it++) {
    let moved = false;
    for (let i = 0; i < live.length; i++) {
      for (let j = i + 1; j < live.length; j++) {
        const A = live[i], B = live[j];
        const ox = Math.min(A.l + A.w, B.l + B.w) - Math.max(A.l, B.l) + gap;
        const oy = Math.min(A.t + A.h, B.t + B.h) - Math.max(A.t, B.t) + gap;
        if (ox <= 0 || oy <= 0) continue;
        moved = true;
        const [L, R] = A.l + A.w / 2 <= B.l + B.w / 2 ? [A, B] : [B, A];
        const U = A.t + A.h / 2 <= B.t + B.h / 2 ? A : B;
        // (2026-12-09, the Xeneon's short map: two squads' names side by side; a tag goes up only while the map has
        //  room above it, else sideways)
        if (!A.tag && !B.tag) { L.l -= ox / 2; R.l += ox / 2; continue; }
        if (ox <= oy * 1.5 || !U.tag || U.t - oy < 2) {
          if (L.tag && R.tag) { L.l -= ox / 2; R.l += ox / 2; } else if (L.tag) L.l -= ox; else R.l += ox;
        } else U.t -= oy;
      }
    }
    for (const b of live) { b.l = Math.max(2, Math.min(W - b.w - 2, b.l)); if (b.tag) b.t = Math.max(2, Math.min(H - b.h - 2, b.t)); }
    if (!moved) break;
  }
}

export class PartyStage extends HoloStage {
  constructor(host, opts = {}) {
    super(host, Object.assign({ fov: 24, fps: 30, bloom: 0.26, bloomR: 0.35, wireBoost: 2.4, flatK: 0.25, yaw: 2.4, tilt: 0.3,
      solid: 1, lit: 0.3, scan: 0.86 }, opts));
    // (small ships: finer scan lines would stripe them)
    this.finish.uniforms.uScan.value = this.opts.scan;
    this.el = (opts.el ?? 22) * Math.PI / 180;
    this.ring = new THREE.Group();
    this.scene.add(this.ring);
    this.makePlanet();
    this.anchors = [];   // { obj, el, kind: 'tag' (above a ship) | 'lab' (under a pad), dy | dz, w, h, last }
    this.ships = [];     // { obj (null: no model), cell (one wire cell, world units), len, ref, spot, base, ph }
    this.spins = [];     // the pads' turning rings
    this.padSpots = [];  // { pos, r }
    this.pts = null;     // what must be in the picture
    this.ui = 1;
    // (to-do 49, 2026-12-09: the map moves by hand, mouse or touch. One finger / the left button drags = turn round the
    //  party; two fingers = pinch to zoom and slide; the wheel = zoom; right / middle button drags = slide. Untouched
    //  for 6 s it glides back to the whole party. A press that hardly moves is still a tap on a ship)
    this.view = { az: 0, el: 0, zoom: 1, pan: new THREE.Vector3() };
    this.ptrs = new Map();
    this.touchAt = 0;
    this.canvas.style.touchAction = 'none';
    this.canvas.addEventListener('pointerdown', e => {
      this.ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY, b: e.button });
      this.press = this.ptrs.size === 1 ? { x: e.clientX, y: e.clientY } : null;
      this.dragging = false;
      try { this.canvas.setPointerCapture(e.pointerId); } catch (x) { /* (already gone) */ }
    });
    this.canvas.addEventListener('pointermove', e => {
      const q = this.ptrs.get(e.pointerId);
      if (!q) return;
      const pts0 = [...this.ptrs.values()].map(p => ({ x: p.x, y: p.y }));
      const dx = e.clientX - q.x, dy = e.clientY - q.y;
      q.x = e.clientX; q.y = e.clientY;
      if (!this.dragging) {
        if (this.press && Math.hypot(e.clientX - this.press.x, e.clientY - this.press.y) <= 6 && this.ptrs.size === 1) return;
        this.dragging = true;
      }
      this.touchAt = performance.now();
      if (this.ptrs.size >= 2) {
        const [a, b] = [...this.ptrs.values()], [a0, b0] = pts0;
        const d1 = Math.hypot(a.x - b.x, a.y - b.y), d0 = Math.hypot(a0.x - b0.x, a0.y - b0.y);
        if (d0 > 4) this.zoomBy(d1 / d0);
        this.slide(((a.x + b.x) - (a0.x + b0.x)) / 2, ((a.y + b.y) - (a0.y + b0.y)) / 2);
      } else if (q.b === 1 || q.b === 2) this.slide(dx, dy);
      else this.turn(dx, dy);
    });
    const up = e => {
      const had = this.ptrs.delete(e.pointerId);
      const p = this.press;
      if (this.ptrs.size) { this.press = null; return; }
      this.press = null;
      if (!had || !p || this.dragging || Math.hypot(e.clientX - p.x, e.clientY - p.y) > 6 || !this.opts.onPick || e.type !== 'pointerup') return;
      const rc = this.canvas.getBoundingClientRect();
      const ref = this.pick(e.clientX - rc.left, e.clientY - rc.top);
      if (ref !== undefined) this.opts.onPick(ref);
    };
    this.canvas.addEventListener('pointerup', up);
    this.canvas.addEventListener('pointercancel', up);
    this.canvas.addEventListener('wheel', e => {
      if (!e.deltaY || e.ctrlKey) return;
      this.touchAt = performance.now();
      this.zoomBy(Math.exp(-e.deltaY * 0.0015));
      e.preventDefault();
      e.stopPropagation();   // (not the Xeneon row's sideways slide, app.js)
    }, { passive: false });
    this.canvas.addEventListener('contextmenu', e => e.preventDefault());
    this.homeBtn = document.createElement('button');
    this.homeBtn.className = 'maphome';
    this.homeBtn.type = 'button';
    this.homeBtn.textContent = 'WHOLE PARTY';
    this.homeBtn.hidden = true;
    this.homeBtn.addEventListener('click', () => { this.touchAt = performance.now() - 60000; this.dirty = true; });
    host.appendChild(this.homeBtn);
  }
  // (to-do 49) the hand moves: turn round the party, zoom, slide; the camera follows at once
  turn(dx, dy) {
    const v = this.view, s = this.ui || 1;
    v.az -= dx * 0.006 / s;
    v.el = Math.max(0.06 - this.el, Math.min(1.2 - this.el, v.el + dy * 0.004 / s));
    this.applyView();
  }
  zoomBy(k) {
    this.view.zoom = Math.max(0.6, Math.min(3.5, this.view.zoom * k));
    this.applyView();
  }
  slide(dx, dy) {
    if (!this.base || !this.ppu) return;
    const cam = this.camera, k = 1 / this.ppu;
    _r.setFromMatrixColumn(cam.matrixWorld, 0);
    _u.setFromMatrixColumn(cam.matrixWorld, 1);
    const p = this.view.pan.addScaledVector(_r, -dx * k).addScaledVector(_u, dy * k);
    const lim = this.base.d * 0.6;
    if (p.length() > lim) p.setLength(lim);
    this.applyView();
  }
  // (to-do 49) one squad's pad close up: a press on its name under the pad
  focusPad(i) {
    const sp = this.padSpots[i];
    if (!sp || !this.base) return;
    const th = Math.tan(this.camera.fov * Math.PI / 360);
    // (the pad, its ships and tags about half the map's width, never taller than the map)
    const dWant = Math.max(sp.r * 0.62 / th, sp.r * 2.2 / (th * this.camera.aspect));
    this.view.zoom = Math.max(1, Math.min(3.5, this.base.d / dWant));
    this.view.pan.copy(sp.pos).sub(this.base.t).setY(sp.r * 0.15 + sp.pos.y - this.base.t.y);
    this.touchAt = performance.now();
    this.applyView();
  }
  homeView() { return !this.view.az && !this.view.el && this.view.zoom === 1 && !this.view.pan.lengthSq(); }
  // the camera from fit()'s place (this.base) and the hand's moves (this.view)
  applyView() {
    const b = this.base, v = this.view, cam = this.camera;
    if (!b) return;
    const el = this.el + v.el, az = v.az, d = b.d / v.zoom;
    const t = b.t.clone().add(v.pan);
    cam.position.set(t.x + Math.sin(az) * Math.cos(el) * d, t.y + Math.sin(el) * d, t.z + Math.cos(az) * Math.cos(el) * d);
    cam.lookAt(t);
    cam.near = d * 0.02;
    cam.far = Math.max(d, b.d) * 8;
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);
    const ppu = pxPerUnit(cam, d, this.h * this.pr);
    // (the wire's line width follows the zoom, so the ships keep the same look close up)
    if (!this.wireAt || Math.abs(ppu / this.wireAt - 1) > 0.04) {
      this.wireAt = ppu;
      for (const sp of this.ships) if (sp.obj) setWireScale(sp.obj, sp.cell * ppu * this.opts.wireBoost, this.opts.flatK);
    }
    this.ppu = ppu / this.pr;
    if (this.homeBtn) this.homeBtn.hidden = this.homeView();
    this.dirty = true;
  }
  makePlanet() {
    // (dots in rings of latitude, evenly spread; a planet of radius 1, sized and placed by placePlanet)
    const rows = 200;
    const pos = [];
    for (let i = 1; i < rows; i++) {
      const lat = -Math.PI / 2 + Math.PI * i / rows;
      const n = Math.max(6, Math.round(Math.cos(lat) * rows * 2));
      for (let j = 0; j < n; j++) {
        const lon = (j + (i % 2) * 0.5) / n * Math.PI * 2;
        pos.push(Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon));
      }
    }
    this.dotStep = Math.PI / rows;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
    g.userData.own = true;
    const mat = new THREE.ShaderMaterial({
      uniforms: { uCol: { value: new THREE.Vector3(...COLOURS.ok) }, uGain: { value: 0.62 }, uFade: { value: 1 }, uSize: { value: 2 },
        uSun: { value: new THREE.Vector3(-0.55, 0.7, 0.45).normalize() } },
      vertexShader: PLANET_VERT, fragmentShader: PLANET_FRAG, transparent: true, depthWrite: false, depthFunc: THREE.LessEqualDepth,
      blending: THREE.AdditiveBlending });
    const dots = new THREE.Points(g, mat);
    dots.renderOrder = 1;
    // (an invisible shell a little inside the dots: the planet's far side, and what is behind it, stay hidden)
    const shellGeo = new THREE.SphereGeometry(0.985, 64, 48);
    shellGeo.userData.own = true;
    const shell = new THREE.Mesh(shellGeo, prepassMaterial);
    shell.renderOrder = 0;
    shell.layers.enable(1);
    this.spinG = new THREE.Group();
    this.spinG.add(shell, dots);
    const tilt = new THREE.Group();
    tilt.rotation.set(0.2, 0, 0.32);
    tilt.add(this.spinG);
    this.planet = new THREE.Group();
    this.planet.add(tilt);
    this.planet.visible = false;
    this.scene.add(this.planet);
    this.dotsMat = mat;
  }
  // squads: [{ name, state, el (its name under the pad), members: [{ ref, url (model or null), state, el (name tag),
  // you, sel }] }]. Returns the members whose ship model could not be loaded (the page asks the app for them).
  async setParty(squads) {
    // (item 26: each member's landing gear changes only their ship's gear, never the whole map)
    this.gears = new Map(squads.flatMap(s => s.members.map(m => [m.ref, m.gear || ''])));
    for (const sp of this.ships) if (sp.gearObj) sp.gear = this.gears.get(sp.ref) || '';
    // (to-do 75: their shield sides likewise change only their ship's arcs)
    this.shieldsBy = new Map(squads.flatMap(s => s.members.map(m => [m.ref, Array.isArray(m.shields) ? m.shields : []])));
    for (const sp of this.ships) if (sp.obj) this.setShields(sp);
    // (owner 2026-12-09, third pass of the Xeneon SOCIAL: "the ships look tiny". On the strip, a map about four times
    //  as wide as it is tall, the squads stand side by side in a row instead of a ring, so the ships fill the width)
    const row = !!(this.opts.row ?? document.body.classList.contains('xeneon'));
    const sig = JSON.stringify([row, squads.map(s => [s.name, s.state, s.members.map(m => [m.ref, m.url, m.state, !!m.sel, !!m.you])])]);
    if (sig === this.sig) return [];
    this.sig = sig;
    const models = await Promise.all(squads.flatMap(s => s.members.map(m => m.url ? loadThm(m.url).catch(() => null) : null)));
    if (sig !== this.sig || this.dead) return [];
    const missing = squads.flatMap(s => s.members).filter((m, i) => m.url && !models[i]);
    for (const c of [...this.ring.children]) { this.ring.remove(c); drop(c); }
    this.anchors = [];
    this.ships = [];
    this.spins = [];
    this.padSpots = [];
    const pts = [];
    const n = squads.length;
    // each squad's pad: its ships side by side (in two rows from four up)
    const plans = squads.map(sq => {
      const k = Math.max(1, sq.members.length);
      const rows = k > (row ? 4 : 3) ? 2 : 1, cols = Math.ceil(k / rows);
      const gap = k <= 2 ? 34 : 28;
      // (in the row the pads hug their ships, so the ships get the width)
      return { k, rows, cols, gap, r: row ? Math.max(22, cols * gap / 2 + 2) : Math.max(30, cols * gap / 2 + 6) };
    });
    const rMax = Math.max(row ? 22 : 30, ...plans.map(p => p.r));
    // the squads in a ring seen from the front a little above: the first at the back, the rest round it (two: side
    // by side), far enough apart that no two pads touch; the ring leans towards you (the back squads a little higher)
    let rr = 0;
    if (n === 2) rr = rMax * 1.12;
    else if (n > 2) rr = Math.max(rMax * 1.75, rMax * 1.08 / Math.sin(Math.PI / n));
    // (the row: each pad next to the last, a fifth of the biggest pad apart, the whole row centred)
    const xs = [];
    if (row) {
      let x = 0;
      plans.forEach((p, i) => { if (i) x += plans[i - 1].r + rMax * 0.2 + p.r; xs.push(x); });
      const c = (xs[0] + xs[n - 1]) / 2;
      for (let i = 0; i < n; i++) xs[i] -= c;
    }
    let mi = 0;
    squads.forEach((sq, si) => {
      const p = plans[si];
      const a = n === 2 ? (si ? Math.PI / 2 : -Math.PI / 2) : si / Math.max(1, n) * Math.PI * 2;
      const pos = row ? new THREE.Vector3(xs[si], 0, 0) : new THREE.Vector3(rr * Math.sin(a), rr * 0.16 * Math.cos(a), -rr * Math.cos(a));
      const holder = new THREE.Group();
      holder.position.copy(pos);
      const pad = makeRoundPad(p.r, colourOf(sq.state));
      this.spins.push(pad.children[2]);
      holder.add(pad);
      this.padSpots.push({ pos, r: p.r });
      pts.push(...ringPts(p.r * 1.07, 0, 24).map(q => q.add(pos)));
      const len0 = p.gap * (row ? 1.12 : 1.0);   // (a ship's length on the map, for a ship of about 30 m)
      sq.members.forEach((m, j) => {
        const model = models[mi++];
        const row = Math.floor(j / p.cols), inRow = row === p.rows - 1 ? p.k - row * p.cols : p.cols;
        const x = (j % p.cols - (inRow - 1) / 2) * p.gap;
        const z = p.rows === 2 ? (row - 0.5) * p.gap * 0.85 : 0;
        const spot = new THREE.Group();
        spot.position.set(x, 0, z);
        // (to-do 26: a party member's ship state word, SHIP_STATES, colours and moves their ship like your own;
        // anything else = a colour word, as before)
        const ss = SHIP_STATES.has(m.state) ? m.state : null;
        const mcol = ss ? shipColour(ss) : colourOf(m.state);
        let top = 6, len = len0;
        if (model) {
          const s = model.size, big = Math.max(s.x, s.y, s.z);
          // (bigger ships a little bigger, never more than about twice a small one)
          len = len0 * Math.min(1.3, Math.max(0.72, Math.pow(big / 30, 0.3)));
          const sc = len / big;
          const so = shipObject(model, mcol, { solid: !!this.opts.solid, lit: this.opts.lit });
          const ship = so.obj;
          ship.scale.setScalar(sc);
          ship.position.y = s.y * sc / 2 + 2 + len * 0.09;
          ship.rotation.set(this.opts.tilt, this.opts.yaw, 0);   // (turned a little, its top tipped towards you)
          spot.add(ship);
          const rec = { obj: ship, cell: model.cell * sc, len, ref: m.ref, spot, base: this.opts.yaw, ph: si * 2.1 + j * 1.3, st: ss, y0: ship.position.y,
            gearObj: so.gear, hullObj: so.hull, gearH: so.gearH, gear: m.gear || '' };   // (item 26: landing gear)
          if (ss) this.partyFx(rec, mcol);
          this.setShields(rec);   // (to-do 75)
          stepGear(rec, 0, true);
          this.ships.push(rec);
          top = s.y * sc + 3 + len * 0.18;
        } else {
          spot.add(new THREE.LineSegments(linesGeo(circleSegs(3, 0.3, 32, 0.9)), lineMaterial(mcol, 0.6)));
          this.ships.push({ obj: null, cell: 0, len: 8, ref: m.ref, spot });
        }
        // (a ring under the ship pressed, under you, and under anyone who needs help)
        if (m.sel || m.you || m.state === 'red' || ss === 'hit' || ss === 'dead') {
          spot.add(new THREE.LineSegments(linesGeo(circleSegs(len * 0.5, 0.2, 72, m.sel ? 1 : 0.6)), lineMaterial(mcol, m.sel ? 0.75 : 0.5)));
        }
        holder.add(spot);
        const wp = pos.clone().add(spot.position);
        pts.push(wp.clone().setY(wp.y + top), ...ringPts(len * 0.5, 0, 8).map(q => q.add(wp)));
        if (m.el) this.anchors.push({ obj: spot, el: m.el, kind: 'tag', dy: top });
      });
      if (sq.el) this.anchors.push({ obj: holder, el: sq.el, kind: 'lab', dz: p.r * 1.07 });
      this.ring.add(holder);
    });
    if (!pts.length) pts.push(...ringPts(40, 0, 16));
    this.pts = pts;
    this.fit();
    return missing;
  }
  fit() {
    if (!this.pts) return;
    const s = this.ui = (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16;
    for (const a of this.anchors) { a.w = a.el.offsetWidth; a.h = a.el.offsetHeight; a.last = ''; }
    const H = this.h;
    // (room at the top for the place's name and the name tags, at the bottom for the squads' names and the credit line)
    let top = 110 * s;
    const map = this.host.closest('.map'), hd = map && map.querySelector('.hd');
    if (hd && hd.offsetHeight) top = Math.max(0, hd.getBoundingClientRect().bottom - this.host.getBoundingClientRect().top);
    const tagH = Math.max(0, ...this.anchors.filter(a => a.kind === 'tag').map(a => a.h)) + 12 * s;
    const y1 = Math.max(-0.2, 1 - 2 * (top + tagH) / H);
    const y0 = Math.min(y1 - 0.3, -1 + 2 * 44 * s / H);
    const d = fitCamera(this.camera, this.pts, this.el, 0.9, { x0: -0.95, x1: 0.95, y0, y1 });
    this.placePlanet(d);
    // (to-do 49: where the whole party is seen from; the hand's moves start here)
    this.base = { d, t: this.camera.position.clone().addScaledVector(new THREE.Vector3(0, Math.sin(this.el), Math.cos(this.el)), -d) };
    const ppu = pxPerUnit(this.camera, d, this.h * this.pr);
    // (the ships' wire a little bolder than the big pictures': at this size the outline alone would be too thin)
    for (const sp of this.ships) if (sp.obj) setWireScale(sp.obj, sp.cell * ppu * this.opts.wireBoost, this.opts.flatK);
    this.wireAt = ppu;
    this.ppu = ppu / this.pr;
    if (!this.homeView()) this.applyView();
    this.dirty = true;
  }
  // the planet under the pads: its top edge a little above the nearest pad, wider than the map, never touching a pad
  placePlanet(d) {
    const cam = this.camera;
    const fwd = cam.getWorldDirection(new THREE.Vector3());
    const up = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1);
    const E = cam.position.clone();
    const tanH = Math.tan(cam.fov * Math.PI / 360);
    let mid = 0, low = -0.4;
    if (this.padSpots.length) {
      const c = new THREE.Vector3();
      for (const sp of this.padSpots) c.add(sp.pos);
      mid = c.divideScalar(this.padSpots.length).project(cam).y;
      low = Infinity;
      for (const sp of this.padSpots) low = Math.min(low, _p.set(sp.pos.x, sp.pos.y, sp.pos.z + sp.r).project(cam).y);
    }
    const yh = mid - 0.32 * (mid - low);
    const th = tanH * d, tw = th * cam.aspect;
    const R = 1.08 * Math.min(tw, th * 1.7);
    // (the planet's top edge on the screen at yh: the ray there just touches it, at the pads' distance)
    const rho = fwd.clone().addScaledVector(up, yh * tanH).normalize();
    const nrm = up.clone().negate().addScaledVector(rho, up.dot(rho)).normalize();
    const C = E.clone().addScaledVector(rho, d / rho.dot(fwd)).addScaledVector(nrm, R);
    for (let it = 0; it < 6; it++) {
      let need = 0;
      for (const sp of this.padSpots) for (const q of ringPts(sp.r, 0, 12)) need = Math.max(need, R + 3 - q.add(sp.pos).distanceTo(C));
      if (need <= 0) break;
      C.y -= need * 1.1;
    }
    this.planet.position.copy(C);
    this.planet.scale.setScalar(R);
    this.planet.visible = true;
    this.dotsMat.uniforms.uSize.value = 0.5 * R * this.dotStep * (this.h * this.pr) / (2 * tanH);
  }
  // the ship nearest a press (CSS pixels on the map), or undefined
  pick(x, y) {
    let best, bd = Infinity;
    const v = new THREE.Vector3();
    for (const sp of this.ships) {
      sp.spot.getWorldPosition(v);
      v.y += sp.len * 0.25;
      v.project(this.camera);
      const px = (v.x + 1) / 2 * this.w, py = (1 - v.y) / 2 * this.h;
      const reach = Math.max(18 * this.ui, sp.len * 0.5 * (this.ppu || 1));
      const dd = Math.hypot(px - x, py - y);
      if (dd < reach && dd < bd) { bd = dd; best = sp.ref; }
    }
    return best;
  }
  // to-do 26: a party ship's state, the same looks as your own ship's, smaller (lines in the ship's own units, so
  // they turn and scale with it). Built again whenever the party changes (setParty), so only cheap lines.
  partyFx(rec, col) {
    const s = rec.st, ship = rec.obj, sz = ship.userData.size;
    if (!this.deadAt) this.deadAt = new Map();
    if (s === 'dead') { if (!this.deadAt.has(rec.ref)) this.deadAt.set(rec.ref, this.clock ?? 0); } else this.deadAt.delete(rec.ref);
    const L = Math.max(sz.x, sz.z);
    if (s === 'spool') {   // rings rise from under the ship
      rec.charge = [0, 1].map(() => { const m = new THREE.LineSegments(linesGeo(circleSegs(L * 0.55, 0, 64, 1)), lineMaterial(COLOURS.ok, 0.9)); m.position.y = -sz.y / 2; ship.add(m); return m; });
    }
    if (s === 'qt') {      // light streaks flow past it
      const n = 18, W = Math.min(sz.x, sz.z, sz.y * 2.5);
      const g = linesGeo(Array.from({ length: n }, () => [0, 0, 0, 0, 0, 1, 0]));
      g.userData.st = Array.from({ length: n }, () => ({ a: Math.random() * Math.PI * 2, rr: W * (0.55 + Math.random() * 0.8),
        len: sz.z * (0.3 + Math.random() * 0.5), off: Math.random(), sp: 0.6 + Math.random() * 0.8 }));
      rec.streaks = new THREE.LineSegments(g, lineMaterial(COLOURS.soft, 1.4));
      rec.streaks.frustumCulled = false;
      ship.add(rec.streaks);
    }
    if (s === 'dead') {    // a few sparks drift off the wreck
      const n = 10;
      const g = linesGeo(Array.from({ length: n }, () => [0, 0, 0, 0, 0, 0, 0]));
      g.userData.st = Array.from({ length: n }, () => ({ d: new THREE.Vector3(Math.random() - 0.5, Math.random() * 0.6, Math.random() - 0.5).normalize(), o: Math.random() }));
      rec.sparks = new THREE.LineSegments(g, lineMaterial(col, 1.2));
      rec.sparks.frustumCulled = false;
      ship.add(rec.sparks);
      rec.L = L;
    }
  }
  // to-do 75: a party ship's shield sides as arcs round it (lines in the ship's own units, so they turn with it),
  // each coloured by how strong that side is; a side that went down since the last news flashes. Made again only
  // when the numbers change; a ship with none known has no arcs.
  setShields(rec) {
    const vals = (this.shieldsBy && this.shieldsBy.get(rec.ref)) || [];
    const key = vals.join(',');
    if (rec.sh && rec.sh.key === key) return;
    if (!this.shPrev) { this.shPrev = new Map(); this.shFlash = new Map(); }
    const prev = this.shPrev.get(rec.ref) || [];
    this.shPrev.set(rec.ref, vals);
    const now = performance.now() / 1000;
    // (when each side last went down, kept by member: the map may be made again in between)
    if (!this.shFlash.has(rec.ref)) this.shFlash.set(rec.ref, []);
    const flashAt = this.shFlash.get(rec.ref);
    vals.forEach((v, i) => { if (prev.length === vals.length && prev[i] - v >= 5) flashAt[i] = now; });
    if (rec.sh) { rec.obj.remove(rec.sh.g); drop(rec.sh.g); rec.sh = null; }
    if (!vals.length || !rec.obj) return;
    const sz = rec.obj.userData.size, r = 0.6 * Math.max(sz.x, sz.z);
    const g = new THREE.Group();
    const arcs = shieldArcs(vals).map(a => {
      const gap = a.span < Math.PI * 2 ? 0.14 : 0, from = a.c - a.span / 2 + gap, to = a.c + a.span / 2 - gap;
      const n = Math.max(8, Math.round(64 * a.span / (Math.PI * 2)));
      const segs = [];
      for (const k of [1, 1.035, 1.07]) segs.push(...circleSegs(r * k, 0, n, 1, a.v <= 0 ? 2 : 0, from, to));
      const base = a.v <= 0 ? 0.6 : 0.55 + 0.55 * a.v / 100;   // (a side that is down: dashed red, still easy to see)
      const m = new THREE.LineSegments(linesGeo(segs), lineMaterial(shieldCol(a.v), base));
      g.add(m);
      return { m, i: a.i, v: a.v, base };
    });
    rec.obj.add(g);
    rec.sh = { g, arcs, key, flashAt, low: arcs.reduce((lo, a) => (lo === null || a.v < lo.v ? a : lo), null) };
  }
  shieldTick(rec, t) {
    const now = performance.now() / 1000, sh = rec.sh;
    for (const a of sh.arcs) {
      let gain = a.base;
      const k = now - (sh.flashAt[a.i] ?? -9);
      if (k < 0.9) gain *= 1 + 2.6 * (1 - k / 0.9) * (Math.sin(k * 40) > -0.2 ? 1 : 0.3);   // (a side that just went down)
      else if (rec.st === 'hit' && a === sh.low) gain *= Math.sin(t * 9) > 0 ? 1.9 : 0.8;   // (being hit: the weakest side)
      a.m.material.uniforms.uGain.value = gain;
    }
  }
  partyTick(rec, t) {
    const s = rec.st, ship = rec.obj, sz = ship.userData.size;
    if (s === 'spool' && rec.charge) rec.charge.forEach((m, i) => { const p = ((t * 0.7) + i / 2) % 1; m.position.y = -sz.y / 2 + p * sz.y * 1.3; m.scale.setScalar(1 - p * 0.35); setFade(m, 1 - p); });
    if (s === 'qt' && rec.streaks) {
      const g = rec.streaks.geometry, P = g.attributes.position.array, Wt = g.attributes.sharp.array, L = sz.z;
      g.userData.st.forEach((u, i) => {
        const p = (u.off + t * u.sp) % 1, z = (0.5 - p) * L * 2.4, y = Math.sin(u.a) * u.rr * 0.6, x = Math.cos(u.a) * u.rr;
        P.set([x, y, z, x, y, z - u.len], i * 6);
        Wt[i * 2] = Wt[i * 2 + 1] = Math.sin(p * Math.PI) * 0.9;
      });
      g.attributes.position.needsUpdate = g.attributes.sharp.needsUpdate = true;
    }
    if (s === 'qt') setFade(ship, 0.85);
    if (s === 'hit') { const p = (t % 1.1) / 1.1; setFade(ship, p < 0.12 || (p > 0.3 && p < 0.38) ? 1.9 : 1); }
    if (s === 'dmg') setFade(ship, Math.sin(t * 37 + rec.ph) > 0.93 || Math.sin(t * 11.3 + rec.ph) > 0.985 ? 0.45 : 1);
    if (s === 'dead') {
      const k = t - (this.deadAt.get(rec.ref) ?? -9);
      if (k < 1.6) { setFade(ship, Math.sin(k * 60) > 0 ? 1.6 : 0.3); ship.position.x = Math.sin(k * 90) * sz.x * 0.01 * ship.scale.x; }
      else { setFade(ship, Math.sin(t * 23 + rec.ph) > 0.6 ? 0.18 : 0.42); ship.position.x = 0; }
      if (rec.sparks) {
        const g = rec.sparks.geometry, P = g.attributes.position.array, Wt = g.attributes.sharp.array, L = rec.L;
        g.userData.st.forEach((u, i) => {
          const p = (u.o + t * 0.25) % 1, d = u.d, x = d.x * L * 0.7 * p, y = d.y * L * 0.5 * p, z = d.z * L * 0.7 * p;
          P.set([x, y, z, x + d.x * L * 0.12, y + d.y * L * 0.12, z + d.z * L * 0.12], i * 6);
          Wt[i * 2] = Wt[i * 2 + 1] = (1 - p) * 0.9;
        });
        g.attributes.position.needsUpdate = g.attributes.sharp.needsUpdate = true;
      }
    }
    if (s === 'off') setFade(ship, 0.5);
  }
  animate(dt, t) {
    this.spinG.rotation.y += dt * 0.012;
    // (to-do 49: untouched for 6 s, the map glides back to the whole party)
    if (!this.ptrs.size && this.touchAt && performance.now() - this.touchAt > (window.__mapHomeMs || 6000) && !this.homeView()) {
      const v = this.view, k = Math.min(1, dt * 2.5);
      v.az -= v.az * k; v.el -= v.el * k; v.pan.multiplyScalar(1 - k);
      v.zoom = Math.exp(Math.log(v.zoom) * (1 - k));
      if (Math.abs(v.az) < 0.002 && Math.abs(v.el) < 0.002 && v.pan.length() < 0.05 && Math.abs(v.zoom - 1) < 0.003) {
        v.az = 0; v.el = 0; v.zoom = 1; v.pan.set(0, 0, 0); this.touchAt = 0;
      }
      this.applyView();
    }
    for (const sp of this.ships) if (sp.obj) {
      sp.obj.rotation.y = sp.base + 0.14 * Math.sin(t * 0.32 + sp.ph);
      if (sp.st) this.partyTick(sp, t);
      if (sp.sh) this.shieldTick(sp, t);   // (to-do 75)
      if (sp.gearObj) stepGear(sp, dt);   // (item 26)
    }
    for (const r of this.spins) r.rotation.y += r.userData.spin * dt;
  }
  after() {
    if (!this.anchors.length) return;
    const W = this.w, H = this.h, s = this.ui || 1;
    const boxes = [];
    for (const a of this.anchors) {
      if (!a.w) { a.w = a.el.offsetWidth; a.h = a.el.offsetHeight; }
      a.obj.getWorldPosition(_p);
      if (a.kind === 'tag') _p.y += a.dy; else _p.z += a.dz;
      _p.project(this.camera);
      const x = (_p.x + 1) / 2 * W, y = (1 - _p.y) / 2 * H;
      const shown = _p.z < 1 && x > -20 && x < W + 20 && y > -20 && y < H + 20;
      const tag = a.kind === 'tag';
      boxes.push({ a, tag, shown, ax: x, ay: y, w: a.w, h: a.h, l: x - a.w / 2, t: tag ? y - a.h - 8 * s : y + 6 * s });
    }
    spread(boxes, 4 * s, W, H);
    for (const b of boxes) {
      const a = b.a;
      const l = Math.round(b.l), t = Math.round(b.t);
      let lx = 0, ly = 0;
      if (b.tag) {
        lx = Math.round(Math.max(-b.w / 2 + 6, Math.min(b.w / 2 - 6, b.ax - (b.l + b.w / 2))));
        ly = Math.max(2, Math.round(b.ay - (b.t + b.h)));
      }
      const key = `${l},${t},${lx},${ly},${b.shown}`;
      if (key === a.last) continue;
      a.last = key;
      a.el.style.transform = `translate(${l}px, ${t}px)`;
      if (b.tag) { a.el.style.setProperty('--lx', lx + 'px'); a.el.style.setProperty('--ly', ly + 'px'); }
      a.el.classList.toggle('gone', !b.shown);
    }
  }
}
