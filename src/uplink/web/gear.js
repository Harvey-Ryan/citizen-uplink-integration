// CHARACTER's kit as one line per item (WEARING, CARRYING, SPARES); a click on a line opens that item's card:
// its picture, what it is, who makes it, its numbers and the parts on it (owner, 2026-12-07: "a line for each
// armor piece ... if i click the item it gives me extended details in a pop up")
import { esc, stc, arr } from './util.js';

const SEP = ' · ';
const items = new Map();          // line key -> item, from the last drawn kit
let picUrlNow = null;
let card = null, openKey = null, anchor = null;

// (a short word for each number on an item's line, so the card reads as a list of facts)
const WORDS = [[/damage reduction/i, 'PROTECTION'], [/°C/, 'TEMPERATURE'], [/storage/i, 'STORAGE'], [/rounds|shots|charges/i, 'AMMO'],
  [/rpm/i, 'FIRE RATE'], [/range/i, 'RANGE'], [/battery/i, 'POWER'], [/for all cores|cores?\b/i, 'FITS'], [/heal|health/i, 'HEALS']];
const wordOf = s => (WORDS.find(([rx]) => rx.test(s)) || [0, ''])[1];

function line(it, key) {
  items.set(key, it);
  const q = Number(it.qty) > 1 ? ` ×${it.qty}` : '';
  const st = it.state && it.state !== 'green' ? ' ' + stc(it.state) : '';
  return `<button type="button" class="gl${st}" data-gi="${key}"><span class="gn">${esc(it.name)}${esc(q)}</span><i class="ga">›</i></button>`;
}
function sect(title, list, pre) {
  list = arr(list);
  const n = list.reduce((a, it) => a + (Number(it.qty) > 1 ? Number(it.qty) : 1), 0);
  return list.length ? `<div class="gsec"><div class="gh"><span>${title}</span><i>${n}</i></div>${list.map((it, i) => line(it, pre + i)).join('')}</div>` : '';
}
// the three lists for person(); keeps the items for the card
export function gearLines(k, picUrl) {
  items.clear();
  picUrlNow = picUrl || null;
  const html = sect('WEARING', k.wear, 'w') + sect('CARRYING', k.carry, 'c') + sect('SPARES', k.spares, 's');
  if (openKey) { if (items.has(openKey)) queueMicrotask(draw); else close(); }
  return html;
}

function ensure() {
  if (card) return;
  card = document.createElement('div');
  card.className = 'gearcard';
  card.hidden = true;
  document.body.appendChild(card);
  card.addEventListener('click', e => { if (e.target.closest('.gc-x')) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  window.addEventListener('resize', close);
}
function close() { openKey = null; anchor = null; if (card) card.hidden = true; document.querySelectorAll('.gl.on').forEach(b => b.classList.remove('on')); }

function draw() {
  const it = items.get(openKey);
  if (!it || !card) { close(); return; }
  const pic = it.pic && picUrlNow ? `<div class="gc-pic" style="background-image:url('${esc(picUrlNow(it.pic))}')"></div>` : '';
  const what = [it.slot, it.l1].filter(Boolean).join(SEP);
  const rows = String(it.line && it.line !== it.l1 ? it.line : '').split(SEP).map(s => s.trim()).filter(Boolean)
    .map(s => `<div class="gc-r"><span>${esc(wordOf(s))}</span><b>${esc(s)}</b></div>`).join('');
  const parts = arr(it.parts).map(p => `<div class="gc-r"><span>${esc(p.slot || '')}</span><b>${esc(p.name || '')}</b></div>`).join('');
  const qty = Number(it.qty) > 1 ? `<div class="gc-r"><span>HOW MANY</span><b>${esc(it.qty)}</b></div>` : '';
  const warn = it.state === 'amber' || it.state === 'red' ? `<div class="gc-w">${esc(it.line || '')}</div>` : '';
  card.dataset.col = it.state === 'red' ? 'red' : it.state === 'amber' ? 'amber' : '';
  card.innerHTML = `<button type="button" class="gc-x" aria-label="Close">✕</button>${pic}
    <div class="gc-nm">${esc(it.name)}</div>${what ? `<div class="gc-wh">${esc(what)}</div>` : ''}${warn}
    ${it.maker ? `<div class="gc-k">MADE BY</div><div class="gc-tx">${esc(it.maker)}</div>` : ''}
    ${rows || qty ? `<div class="gc-k">NUMBERS</div>${rows}${qty}` : ''}
    ${parts ? `<div class="gc-k">ON IT</div>${parts}` : ''}`;
  card.hidden = false;
  place();
}
function place() {
  if (!anchor || !document.body.contains(anchor)) { const b = document.querySelector(`.gl[data-gi="${openKey}"]`); if (b) anchor = b; }
  if (!anchor) return;
  const r = anchor.getBoundingClientRect(), w = card.offsetWidth, h = card.offsetHeight;
  const gap = 8, vw = innerWidth, vh = innerHeight;
  // beside the CHARACTER card (so the figure stays in view): its left side, else its right, else over the figure
  const pr = (anchor.closest('.chr') || anchor).getBoundingClientRect();
  let x = pr.left - w - gap;
  if (x < 4) x = pr.right + gap;
  if (x + w > vw - 4) x = Math.max(4, r.left - w - gap);
  const y = Math.max(4, Math.min(r.top + r.height / 2 - h / 2, vh - h - 4));
  card.style.left = x + 'px'; card.style.top = y + 'px';
  document.querySelectorAll('.gl.on').forEach(b => b.classList.remove('on'));
  anchor.classList.add('on');
}
document.addEventListener('click', e => {
  const b = e.target.closest('.gl[data-gi]');
  if (!b) { if (card && !card.hidden && !e.target.closest('.gearcard')) close(); return; }
  ensure();
  if (openKey === b.dataset.gi && !card.hidden) { close(); return; }
  openKey = b.dataset.gi; anchor = b;
  draw();
});
