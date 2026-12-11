// Toad Uplink: injuries on the ON FOOT figure (to-do 3 + 24). The helper reads the game's own injury notices
// ("Minor Injury Detected - Left arm - Tier 3 Treatment Required") into person.injuries; here: the colour of each
// hurt part (FigureStage.setHurt) and the card a tap on a body part opens. Our own code and words.
// What each injury does and how to fix it: the game's medical rules (Star Citizen wiki "Medical", 4.x, checked
// 2026-12-07; minor = Tier 3, moderate = Tier 2, severe = Tier 1 treatment, as the game's own notices say).
import { esc } from './util.js';

export const PART_NAMES = { head: 'HEAD', torso: 'CHEST', armL: 'LEFT ARM', armR: 'RIGHT ARM', legL: 'LEFT LEG', legR: 'RIGHT LEG' };
const SEV = { minor: { word: 'MINOR INJURY', tier: 3, col: 'amber', n: 1 }, moderate: { word: 'MODERATE INJURY', tier: 2, col: 'red', n: 2 },
  severe: { word: 'SEVERE INJURY', tier: 1, col: 'red', n: 3 } };
const KIND = { head: 'head', torso: 'torso', armL: 'arm', armR: 'arm', legL: 'leg', legR: 'leg' };
// what it does to you, by part and how bad
const DOES = {
  head: ['Blurry vision, muffled hearing, slower to shake off a stun.', 'Blurry vision and muffled hearing, worse than minor.', 'Vision and hearing worse still, and you limp.'],
  torso: ['Less stamina, wheezing.', 'Less stamina, and you cough up blood.', 'Stamina worse still, and you limp.'],
  arm: ['More weapon sway, weaker punches.', 'More sway, and you can\'t throw things.', 'That hand can\'t hold anything, and you limp.'],
  leg: ['You move slower.', 'You move slower and limp.', 'You\'re stuck lying down: no standing or crouching.'] };
// how to fix it, by the treatment tier the game asks for
const FIX = {
  3: 'Lie in a med bed of Tier 3 or better (any Tier 3, 2 or 1 bed, or a hospital).',
  2: 'A Tier 2 or Tier 1 med bed, or a hospital. A Tier 3 bed only steadies you so you can get there.',
  1: 'A Tier 1 med bed or a hospital. Any other bed only steadies you so you can get there.' };
// what eases it until then (only eases: the bed is the fix)
const EASE = {
  head: 'A CorticoPen (Sterogen) clears your vision and hearing for a while.',
  torso: 'A CorticoPen (Sterogen) brings your stamina back for a while.',
  arm: 'An AdrenaPen (Demexatrine) steadies your aim for a while.',
  leg: 'An OpioPen (Roxaphen) helps you move for a while.' };

// the worst injury on each part: { armL: 'minor', ... } (for FigureStage.setHurt)
export function hurtMap(injuries) {
  const m = {};
  for (const i of injuries || []) {
    if (!i || !PART_NAMES[i.part] || !SEV[i.sev]) continue;
    if (!m[i.part] || SEV[i.sev].n > SEV[m[i.part]].n) m[i.part] = i.sev;
  }
  return m;
}
const hhmm = at => { const d = new Date(at); return isNaN(d) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); };

// (owner 2026-12-08: "remove this section [the WEARING / CARRYING / SPARES list] and make it so that you can see the
// item and details when you hover over the body part they are placed on") Each piece of kit belongs to the body part
// it sits on; the card for a part shows that part's kit (no pictures: what it is, who makes it, its numbers, what's
// fitted on it) and the part's injury. A mouse: the card follows the part under the pointer and goes when the
// pointer leaves the figure (it stays while the pointer is on the card). A finger: a tap opens it and keeps it open
// (a tap on the same part, off the figure, its X or Esc closes it).
const WHERE = { HELMET: ['head'], HAT: ['head'], EYEWEAR: ['head'],
  CORE: ['torso'], BACKPACK: ['torso'], UNDERSUIT: ['torso'], JACKET: ['torso'], SHIRT: ['torso'], PRIMARY: ['torso'], SECONDARY: ['torso'], CARRIED: ['torso'],
  ARMS: ['armL', 'armR'], GLOVES: ['armL', 'armR'], 'IN HAND': ['armR'], 'LEFT HAND': ['armL'],
  LEGS: ['legL', 'legR'], PANTS: ['legL', 'legR'], SHOES: ['legL', 'legR'], SIDEARM: ['legR'], 'UTILITY 1': ['legR'], 'UTILITY 2': ['legL'], 'ON YOUR BELT': ['legL'] };
// where on the part it sits, in words (the slot's own word when it says more than the part's name)
const SPOT = { PRIMARY: 'ON YOUR BACK', SECONDARY: 'ON YOUR BACK', CARRIED: 'CARRIED', SIDEARM: 'SIDEARM HOLSTER', 'UTILITY 1': 'ON YOUR HIP', 'UTILITY 2': 'ON YOUR HIP' };
const SEP = ' · ';
const WORDS = [[/damage reduction/i, 'PROTECTION'], [/°C/, 'TEMPERATURE'], [/storage/i, 'STORAGE'], [/rounds|shots|charges/i, 'AMMO'],
  [/rpm/i, 'FIRE RATE'], [/range/i, 'RANGE'], [/battery/i, 'POWER'], [/for all cores|cores?\b/i, 'FITS'], [/heal|health/i, 'HEALS']];
const wordOf = s => (WORDS.find(([rx]) => rx.test(s)) || [0, ''])[1];
const list = v => (Array.isArray(v) ? v : v ? [v] : []);
// the kit on one part: [items], and the spares (they ride in the backpack and the core: the chest's card)
export function kitOn(kit, part) {
  const k = kit || {};
  const out = [...list(k.wear), ...list(k.carry)].filter(it => it && (WHERE[it.slot] || []).includes(part))
    .filter(it => !(it.state === 'grey' && !Number(it.qty)));   // (an empty armour place: nothing there)
  return { items: out, spares: part === 'torso' ? list(k.spares) : [] };
}

export class HurtCard {
  constructor(host) {
    this.host = host;
    this.el = null;
    this.part = null;
    this.pinned = false;
    this.injuries = [];
    this.kit = null;
    this.picUrl = null;
    this.y = null;
    this.onKey = e => { if (e.key === 'Escape') this.close(); };
    this.onSize = () => this.place();
    this.onDoc = e => { if (this.pinned && this.el && !this.el.contains(e.target) && !this.host.contains(e.target)) this.close(); };
    // (the figure off the screen: another page, the window hidden) = the card goes too
    this.io = new IntersectionObserver(es => { if (!es.some(x => x.isIntersecting)) this.close(); }, { threshold: 0 });
    this.io.observe(host);
  }
  update(injuries, kit, picUrl) {
    this.injuries = injuries || [];
    if (kit !== undefined) this.kit = kit;
    if (picUrl) this.picUrl = picUrl;
    if (this.el) { if (!this.host.isConnected) this.close(); else this.draw(); }
  }
  // a tap (or a click) on the figure: that part's card, kept open
  tap(part, e) {
    if (!part || (part === this.part && this.pinned)) { this.close(); return; }
    this.part = part; this.pinned = true;
    if (e) this.y = e.clientY;
    this.draw();
  }
  // the mouse over the figure: the part under it (null = off the figure: the card goes, unless it's kept open)
  hover(part, e) {
    clearTimeout(this.goT);
    if (this.pinned) return;
    if (!part) { this.goT = setTimeout(() => { if (!this.pinned && !this.overCard) this.close(); }, 250); return; }
    if (e) this.y = e.clientY;
    if (part === this.part && this.el) { this.place(); return; }
    this.part = part;
    this.draw();
  }
  close() {
    clearTimeout(this.goT);
    if (this.el) { this.el.remove(); this.el = null; }
    this.part = null; this.pinned = false; this.overCard = false;
    document.removeEventListener('keydown', this.onKey);
    document.removeEventListener('pointerdown', this.onDoc, true);
    window.removeEventListener('resize', this.onSize);
  }
  itemHTML(it, spot) {
    // (owner 2026-12-08: no pictures in the card, the words only)
    const q = Number(it.qty) > 1 ? ` ×${it.qty}` : '';
    const what = [spot, it.l1].filter(Boolean).filter((s, i, a) => a.findIndex(x => x.toLowerCase() === s.toLowerCase()) === i).join(SEP);
    const rows = String(it.line && it.line !== it.l1 ? it.line : '').split(SEP).map(s => s.trim()).filter(Boolean)
      .map(s => `<div class="pk-r"><span>${esc(wordOf(s))}</span><b>${esc(s)}</b></div>`).join('');
    const parts = list(it.parts).map(p => `<div class="pk-r"><span>${esc(p.slot || '')}</span><b>${esc(p.name || '')}</b></div>`).join('');
    const st = it.state === 'amber' || it.state === 'red' ? ` ${it.state}` : '';
    return `<div class="pk-it${st}"><div class="pk-top"><div class="pk-hd"><div class="pk-nm">${esc(it.name)}${esc(q)}</div>`
      + `${what ? `<div class="pk-wh">${esc(what)}</div>` : ''}${it.maker ? `<div class="pk-mk">${esc(it.maker)}</div>` : ''}</div></div>`
      + `${st && it.line ? `<div class="pk-w">${esc(it.line)}</div>` : ''}${rows}${parts ? `<div class="pk-k">ON IT</div>${parts}` : ''}</div>`;
  }
  draw() {
    const p = this.part;
    if (!p) return;
    const inj = this.injuries.filter(i => i && i.part === p && SEV[i.sev]);
    const worst = inj.reduce((a, i) => (!a || SEV[i.sev].n > SEV[a.sev].n ? i : a), null);
    let html = `<button class="hc-x" type="button" aria-label="Close">✕</button><div class="hc-part">${esc(PART_NAMES[p])}</div>`;
    let col = 'ok';
    if (!worst) html += '<div class="hc-ok">No injury</div>';
    else {
      const s = SEV[worst.sev], k = KIND[p];
      col = s.col;
      html += `<div class="hc-sev">${s.word} · TIER ${s.tier}</div>
        <div class="hc-k">WHAT IT DOES</div><div class="hc-txt">${esc(DOES[k][s.n - 1])}</div>
        <div class="hc-k">FIX IT</div><div class="hc-txt">${esc(FIX[s.tier])}</div>
        <div class="hc-k">UNTIL THEN</div><div class="hc-txt">${esc(EASE[k])} Pens and the ParaMed only ease it, they don't heal it, and each raises your drug level.</div>`;
      const t = hhmm(worst.at);
      if (t) html += `<div class="hc-ft">From the game's own notice, ${esc(t)}</div>`;
    }
    const on = kitOn(this.kit, p);
    if (this.kit && this.kit.known && this.kit.any) {
      html += `<div class="hc-k pk-sec">ON THIS ${p === 'torso' ? 'CHEST' : p === 'head' ? 'HEAD' : /^arm/.test(p) ? 'ARM' : 'LEG'}</div>`;
      html += on.items.length ? on.items.map(it => this.itemHTML(it, SPOT[it.slot] || it.slot)).join('') : '<div class="hc-txt pk-none">Nothing here.</div>';
      if (on.spares.length) {
        html += `<div class="hc-k pk-sec">SPARES IN YOUR PACK</div>` + on.spares.map(it => `<div class="pk-sp${it.state === 'amber' || it.state === 'red' ? ' ' + it.state : ''}"><b>${esc(it.name)}</b>${Number(it.qty) > 1 ? `<i>×${esc(it.qty)}</i>` : ''}${it.l1 ? `<small>${esc(it.l1)}</small>` : ''}</div>`).join('');
      }
    }
    if (!this.el) {
      this.el = document.createElement('div');
      this.el.className = 'hurtcard pcard';
      this.el.addEventListener('click', e => { if (e.target.closest('.hc-x')) this.close(); });
      this.el.addEventListener('pointerenter', () => { this.overCard = true; clearTimeout(this.goT); });
      this.el.addEventListener('pointerleave', () => { this.overCard = false; if (!this.pinned) this.goT = setTimeout(() => { if (!this.pinned && !this.overCard) this.close(); }, 250); });
      document.body.appendChild(this.el);
      document.addEventListener('keydown', this.onKey);
      document.addEventListener('pointerdown', this.onDoc, true);
      window.addEventListener('resize', this.onSize);
    }
    this.el.dataset.col = col;
    this.el.classList.toggle('pin', this.pinned);
    this.el.innerHTML = html;
    this.place();
  }
  // beside the CHARACTER panel, so the figure stays in view: its left side, else its right, else over the figure;
  // level with the pointer (or the tap), kept on the screen
  place() {
    const panel = this.host.closest('.panel');
    if (!panel || !this.el) { this.close(); return; }
    const pr = panel.getBoundingClientRect(), hr = this.host.getBoundingClientRect();
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    const gap = 0.4 * rem, vw = innerWidth, vh = innerHeight;
    const w = this.el.offsetWidth, h = Math.min(this.el.offsetHeight, vh - 8);
    let x = pr.left - w - gap;
    if (x < 4) x = pr.right + gap;
    if (x + w > vw - 4) x = Math.max(4, Math.min(hr.right - w, vw - w - 4));
    const yc = this.y ?? (hr.top + hr.height / 2);
    const y = Math.max(4, Math.min(yc - h / 3, vh - h - 4));
    this.el.style.left = x + 'px';
    this.el.style.top = y + 'px';
  }
}