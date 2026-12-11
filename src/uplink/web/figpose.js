// Toad Uplink (to-do 24): the ON FOOT figure in your own kit, standing the way the game has you stand. The body and
// each worn piece are skinned on the game's male_v7 skeleton; they are bent into one of the game's own stances
// (rig.json, made from the game files), then frozen into plain meshes, so the hologram drawing (holo.js figureGlb)
// stays exactly as it is. The helmet sits on the head, or on the hip hook when it is off; a held gun or tool sits on
// the right hand's weapon bone. Everything is placed the way the game places it: nothing here is guessed.
//   spec = { body: url, pieces: [urls], hide: [body_* parts the armour covers], stance: 'rifle_low' ('' = from what's
//            in the hand), helmet: url|'', helmetAt: 'head'|'hip', held: url|'' or heldCls: the game class in the
//            right hand + gearBase: where models\gear is (gear-models.json finds its model), face: 'toad'|'' }
import * as THREE from 'three';

let rigP = null, mapP = null;
const rig = () => rigP || (rigP = fetch(new URL('./rig.json', import.meta.url)).then(r => r.json()).catch(e => { rigP = null; throw e; }));
const gearMap = () => mapP || (mapP = fetch(new URL('./gear-models.json', import.meta.url)).then(r => r.json()).then(j => j.map || {}).catch(() => { mapP = null; return {}; }));
// a game class -> its hand-held model: its own, else its family's (the class losing its last part, a few times)
export async function heldModel(cls) {
  const map = await gearMap();
  let c = String(cls || '').toLowerCase();
  for (let i = 0; i < 5 && c; i++) {
    if (map[c]) return map[c];
    const n = c.replace(/_[a-z]*[0-9]{1,3}$/, '');
    if (n === c) break;
    c = n;
  }
  return '';
}
// the game's own stance for holding a model (none = empty-handed)
export function stanceFor(model) {
  const m = String(model || '');
  if (!m) return 'unarmed';
  if (/medical_pen/.test(m)) return 'medpen_low';
  if (/multitool|salvage|tractor|mining/.test(m)) return 'multitool_low';
  if (/^gren|_gren_/.test(m)) return 'grenade_low';
  if (/knife|melee|shank|sawtooth|^mspc_/.test(m)) return 'knife_low';
  if (/^[a-z]?(lmg|hmg)_|_lmg_|_hmg_|^bmsl_/.test(m)) return 'heavy_low';
  if (/^[a-z]?pst_|pistol|medical_gun/.test(m)) return 'pistol_low';
  if (/^[a-z]?(rfl|smg|sgn|snp|spc|crb)_|rifle/.test(m)) return 'rifle_low';
  return 'object_right';
}
const M4 = a => new THREE.Matrix4().compose(new THREE.Vector3(a[0], a[1], a[2]), new THREE.Quaternion(a[3], a[4], a[5], a[6]), new THREE.Vector3(1, 1, 1));
const findName = (root, name) => { let f = null; root.traverse(o => { if (!f && o.name === name) f = o; }); return f; };
export const STANCES = () => rig().then(r => Object.keys(r.stances));

// a stance's joints onto a skinned file (joints it does not list keep their bind, as the file has them)
function setPose(root, joints) {
  root.traverse(o => {
    const j = o !== root && joints[o.name];
    if (!j) return;
    o.position.set(j[0], j[1], j[2]);
    o.quaternion.set(j[3], j[4], j[5], j[6]);
  });
  root.updateMatrixWorld(true);
}
// a bone's body part (BODY_PARTS order in holo.js): the first of these on its way up the skeleton; else the torso
const PART_BONES = { Head: 0, Neck: 0, Neck1: 0, Hips: 1, LeftArm: 2, RightArm: 3, LeftUpLeg: 4, RightUpLeg: 5 };
function bonePart(b) { for (let p = b; p; p = p.parent) if (p.name in PART_BONES) return PART_BONES[p.name]; return 1; }
// a skinned mesh's points where its bones are now, as a plain mesh in the same place
function freeze(sm) {
  sm.skeleton.update();
  const src = sm.geometry, n = src.getAttribute('position').count;
  const P = new Float32Array(n * 3), v = new THREE.Vector3();
  for (let i = 0; i < n; i++) { sm.getVertexPosition(i, v); P[i * 3] = v.x; P[i * 3 + 1] = v.y; P[i * 3 + 2] = v.z; }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(P, 3));
  if (src.index) g.setIndex(src.index.clone());
  g.computeBoundingSphere();
  // (item 3: each point's body part, by the bone that moves it most, for the injury colours: holo.js figureGlb)
  const si = src.getAttribute('skinIndex'), sw = src.getAttribute('skinWeight');
  if (si && sw && sm.skeleton) {
    const bp = sm.skeleton.bones.map(bonePart), A = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      let k = 0, w = sw.getX(i);
      if (sw.getY(i) > w) { k = 1; w = sw.getY(i); }
      if (sw.getZ(i) > w) { k = 2; w = sw.getZ(i); }
      if (sw.getW(i) > w) k = 3;
      A[i] = bp[[si.getX(i), si.getY(i), si.getZ(i), si.getW(i)][k]] ?? 1;
    }
    g.setAttribute('part', new THREE.BufferAttribute(A, 1));
  }
  const m = new THREE.Mesh(g);
  m.name = sm.name;
  m.matrixAutoUpdate = false;
  m.matrix.copy(sm.matrixWorld);
  return m;
}
// (the game's bald head hangs on the Head bone alone, neck and all, and its neck ends in a skirt wider than this
// body's neck: that skirt is laid down onto the body's own shoulder line, and the neck bends from the head down to
// the top of the spine, so the head sits on the shoulders in every stance. Read at the bind pose, before setPose)
function headFit(body) {
  let hm = null, torso = null;
  body.traverse(o => {
    if (!o.isSkinnedMesh) return;
    let part = '';
    for (let p = o; p && !part; p = p.parent) if (/^(body|bones)_/.test(p.name || '')) part = p.name;
    if (part === 'body_head' && !hm) hm = o;
    if (part === 'body_torso' && !torso) torso = o;
  });
  const bone = n => findName(body, n);
  const head = bone('Head'), neck = bone('Neck'), neck1 = bone('Neck1'), top = bone('Spine3');
  if (!hm || !torso || !head || !neck || !neck1 || !top) return null;
  // (only a head that is all on the Head bone: a properly skinned one is left as it is)
  const si = hm.geometry.getAttribute('skinIndex'), sw = hm.geometry.getAttribute('skinWeight');
  const hi = hm.skeleton.bones.indexOf(head);
  if (!si || !sw || hi < 0) return null;
  for (let i = 0; i < si.count; i++) if (si.getX(i) !== hi || sw.getX(i) < 0.999) return null;
  body.updateMatrixWorld(true);
  const pos = (m, i, v) => m.getVertexPosition(i, v).applyMatrix4(m.matrixWorld);
  const at = b => new THREE.Vector3().setFromMatrixPosition(b.matrixWorld);
  const mid = at(top), yNeck = at(neck).y, yTop = at(neck1).y - 0.025;
  // the body's half-width above each height (1 cm steps): how far out its shoulders reach from there up
  const v = new THREE.Vector3(), lo = mid.y, steps = Math.ceil((yTop - lo) / 0.01) + 1, W = new Float32Array(steps);
  for (let i = 0, n = torso.geometry.getAttribute('position').count; i < n; i++) {
    pos(torso, i, v);
    const k = Math.floor((v.y - lo) / 0.01);
    if (k >= 0 && k < steps) W[k] = Math.max(W[k], Math.abs(v.x - mid.x));
  }
  for (let k = steps - 2; k >= 0; k--) W[k] = Math.max(W[k], W[k + 1]);
  // the highest height at or below y where the body is as wide as x (the shoulder under that point)
  const down = (x, y) => {
    let k = Math.min(steps - 1, Math.floor((y - lo) / 0.01));
    if (W[k] >= x) return y;
    while (k > 0 && W[k - 1] < x) k--;
    if (k === 0) return lo;
    const a = W[k - 1], b = W[k];   // (a >= x > b: in between)
    return Math.min(y, lo + (k - 1) * 0.01 + 0.01 * (a - x) / (a - b));
  };
  const n = si.count, B = new Float32Array(n * 3), T = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    pos(hm, i, v);
    if (v.y < yTop) v.y = down(Math.abs(v.x - mid.x), v.y);
    B[i * 3] = v.x; B[i * 3 + 1] = v.y; B[i * 3 + 2] = v.z;
    // (how much of the head's turn a point takes: all of it above the jaw, none at the base of the neck)
    T[i] = Math.min(1, Math.max(0, (v.y - yNeck) / (yTop - yNeck)));
  }
  const bindHead = head.matrixWorld.clone().invert(), bindTop = top.matrixWorld.clone().invert();
  // after setPose: the head as a plain mesh where the bones are now
  return { mesh: hm, make() {
    const H = head.matrixWorld.clone().multiply(bindHead), S = top.matrixWorld.clone().multiply(bindTop);
    const P = new Float32Array(n * 3), a = new THREE.Vector3(), b = new THREE.Vector3();
    for (let i = 0; i < n; i++) {
      a.fromArray(B, i * 3); b.copy(a);
      a.applyMatrix4(H); b.applyMatrix4(S);
      a.lerp(b, 1 - T[i]).toArray(P, i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(P, 3));
    if (hm.geometry.index) g.setIndex(hm.geometry.index.clone());
    g.setAttribute('part', new THREE.BufferAttribute(new Uint8Array(n), 1));   // (all of it the head: item 3's colours)
    g.computeBoundingSphere();
    const m = new THREE.Mesh(g);
    m.name = hm.name;
    m.matrixAutoUpdate = false;   // (its points are where they are in the figure: no matrix of its own)
    return m;
  } };
}
// a solid model's meshes at one place, under a group of its own
function placeSolid(scene, at, name) {
  scene.traverse(o => { if (o.name === 'CryEngine_Z_up' && name === 'held') o.quaternion.identity(); });   // (a gun's own turn is cancelled: the bone has it)
  scene.updateMatrixWorld(true);
  const grp = new THREE.Group();
  grp.name = name;
  scene.traverse(o => {
    if (!o.isMesh) return;
    // (a skinned file, like 42 of the helmets: its points only come out right through its skin, so they are read
    // at the file's own bind pose; its plain geometry is in packed units, about 6 times too big)
    let g = o.geometry, w = o.matrixWorld;
    if (o.isSkinnedMesh) { const f = freeze(o); g = f.geometry; g.deleteAttribute('part'); w = f.matrix; }
    const m = new THREE.Mesh(g);
    m.matrixAutoUpdate = false;
    m.matrix.copy(at).multiply(w);
    grp.add(m);
  });
  return grp;
}

// load(url) -> a glTF scene (holo.js's own loader). Returns one group: body_* / bones_* groups as in pilot.glb (so
// item 3's injury colours and the bones skip work), then 'helmet' and 'held'.
export async function posedScene(spec, load) {
  const r = await rig();
  let heldUrl = spec.held || '', stance = spec.stance || '';
  if (!heldUrl && spec.heldCls && spec.gearBase) {
    const hm = await heldModel(spec.heldCls);
    if (hm) heldUrl = spec.gearBase + hm + '.glb';
    if (!stance) stance = stanceFor(hm);
  }
  if (!stance) stance = 'unarmed';
  const joints = r.stances[stance] || r.stances.unarmed || {};
  // (a piece: its url, or { url, hide: the body parts under it }; a part is left out only when its piece came in)
  const pieces = [{ url: spec.body }].concat((spec.pieces || []).map(pc => (typeof pc === 'string' ? { url: pc } : pc))).filter(pc => pc && pc.url);
  const [scenes, helmet, held, toad] = await Promise.all([
    Promise.all(pieces.map(pc => load(pc.url).catch(() => null))),
    spec.helmet ? load(spec.helmet).catch(() => null) : null,
    heldUrl ? load(heldUrl).catch(() => null) : null,
    spec.face === 'toad' ? import('./toadhead.js').then(m => m.toadHead()).catch(() => null) : null]);
  if (!scenes[0]) throw new Error('no posable body yet');   // (the plain figure shows meanwhile)
  // (from here on nothing waits: the shared models are bent and read in one go)
  const hide = new Set(spec.hide || []);
  pieces.forEach((pc, i) => { if (i && scenes[i]) for (const nm of pc.hide || []) hide.add(nm); });
  const out = new THREE.Group();
  out.userData.posed = true;
  let head = null, hook = null, hand = null;
  const fit = toad || hide.has('body_head') ? null : headFit(scenes[0]);
  for (const s of scenes) {
    if (!s) continue;
    setPose(s, joints);
    head = head || findName(s, 'Head');
    hook = hook || findName(s, 'helmethook_attach_override');
    hand = hand || findName(s, 'RightHand');
    s.traverse(o => {
      if (!o.isSkinnedMesh) return;
      let part = '';
      for (let p = o; p && !part; p = p.parent) if (/^(body|bones)_/.test(p.name || '')) part = p.name;
      if (part === 'body_head' && toad) return;   // (a Spacetoad's head goes there instead)
      if (part && s === scenes[0] && hide.has(part)) return;   // (the body under the armour)
      const m = fit && o === fit.mesh ? fit.make() : freeze(o);
      if (!part) { out.add(m); return; }
      let grp = out.children.find(c => c.name === part && c.isGroup);
      if (!grp) { grp = new THREE.Group(); grp.name = part; out.add(grp); }
      grp.add(m);
    });
  }
  // a Spacetoad's head on the Head bone, unless the helmet is on it
  if (toad && head && !(helmet && spec.helmetAt !== 'hip')) {
    const m = toad;
    m.matrixAutoUpdate = false;
    m.matrix.copy(head.matrixWorld).multiply(new THREE.Matrix4().fromArray(r.headBindInv));
    const grp = new THREE.Group();
    grp.name = 'body_head';
    grp.add(m);
    out.add(grp);
  }
  // the helmet: on the head (the game's Head bind undone), or hung on the hip hook
  if (helmet) {
    if (spec.helmetAt === 'hip' && hook) {
      // hung on the hook (the back of the left hip): turned the way the game hangs it, its side against the hook
      // and hanging just below it, so it touches the body instead of floating beside it
      const g = placeSolid(helmet, hook.matrixWorld.clone().multiply(new THREE.Matrix4().fromArray(r.hook.itemToHook)), 'helmet');
      g.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(g), size = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3());
      const hk = new THREE.Vector3().setFromMatrixPosition(hook.matrixWorld);
      const hips = findName(scenes.find(Boolean) || out, 'Hips');
      const axis = hips ? new THREE.Vector3().setFromMatrixPosition(hips.matrixWorld) : new THREE.Vector3();
      const d = new THREE.Vector3(hk.x - axis.x, 0, hk.z - axis.z).normalize();
      const half = (Math.abs(d.x) * size.x + Math.abs(d.z) * size.z) / 2;
      const want = hk.clone().addScaledVector(d, half * 0.85).setY(hk.y - size.y * 0.3);
      const move = new THREE.Matrix4().makeTranslation(want.x - mid.x, want.y - mid.y, want.z - mid.z);
      g.children.forEach(m => m.matrix.premultiply(move));
      if (Math.max(size.x, size.y, size.z) < 0.8) out.add(g);   // (a hood with a cape would hang like a pole: left off)
    } else if (head) out.add(placeSolid(helmet, head.matrixWorld.clone().multiply(new THREE.Matrix4().fromArray(r.headBindInv)), 'helmet'));
  }
  // what is in the right hand: on RightWeaponBone, the stance's own place for it (else its bind)
  if (held && hand) {
    const wb = r.weapon.stances[stance] || r.weapon.bind;
    out.add(placeSolid(held, hand.matrixWorld.clone().multiply(M4(wb)), 'held'));
  }
  if (spec.only) for (const c of [...out.children]) if (c.name !== spec.only) out.remove(c);   // (bench: one part alone, close up)
  out.updateMatrixWorld(true);
  return out;
}
