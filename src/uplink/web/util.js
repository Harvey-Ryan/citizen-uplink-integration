// Toad Uplink pack 14 screen: small helpers shared by the pages (our own code).
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
// a state word from the app -> the class that gives its colour (ok mint, amber, red, cyan, grey)
// a list from the app (PowerShell writes an empty list as {} or nothing, and a one-item list as the item itself)
export const arr = x => Array.isArray(x) ? x : (x === null || x === undefined || x === '' || (typeof x === 'object' && !Object.keys(x).length)) ? [] : [x];
export const stc = s => ({ green: 'ok', ok: 'ok', amber: 'amber', yellow: 'amber', red: 'red', cyan: 'cyan', grey: 'grey', gray: 'grey' })[s] || 'ok';
// what a press does: data-act (+ data-arg as JSON); the app gets { act, arg }
export const act = (a, arg) => ` data-act="${esc(a)}"` + (arg === undefined || arg === null ? '' : ` data-arg="${esc(JSON.stringify(arg))}"`);
export function setHTML(el, html) { if (el && el.__h !== html) { el.__h = html; el.innerHTML = html; } return el; }
export function setClass(el, cls) { if (el && el.__c !== cls) { el.__c = cls; el.className = cls; } return el; }
export const frac = f => (f === null || f === undefined || f === '' || isNaN(f)) ? null : Math.max(0, Math.min(1, Number(f)));
const pc = f => ((frac(f) ?? 0) * 100).toFixed(1) + '%';
export const seg = (f, cls = '') => `<div class="seg ${cls}"><i style="--v:${pc(f)}"></i></div>`;
export const thin = (f, st) => `<div class="thin ${st ? stc(st) : ''}"><i style="--v:${pc(f)}"></i></div>`;
export const chip = (text, st, fill, flash) => text ? `<span class="chip ${stc(st)}${fill ? ' fill' : ''}${flash ? ' flash' : ''}">${esc(text)}</span>` : '';
export const dot = st => `<i class="dot ${stc(st)}${st === 'grey' ? ' off' : ''}"></i>`;
export const tip = t => t ? ` title="${esc(t)}"` : '';
export function btn(text, a, arg, o = {}) {
  return `<button class="btn ${o.cls || ''} ${stc(o.st || 'green')}"${act(a, arg)}${tip(o.tip)}${o.off ? ' disabled' : ''}>${esc(text)}</button>`;
}
export const ph = (title, sub, right) => `<header class="ph"><b>${esc(title)}</b>${sub ? `<span>${esc(sub)}</span>` : ''}${right ? `<em>${esc(right)}</em>` : ''}</header>`;
// the worst of some states (for a frame: red over amber over cyan over ok over grey)
const RANK = { red: 4, amber: 3, yellow: 3, cyan: 2, green: 1, ok: 1, grey: 0 };
export function worst(...sts) { let w = 'grey', r = -1; for (const s of sts.flat()) { const k = RANK[s] ?? 1; if (k > r) { r = k; w = s || 'green'; } } return w; }

// line icons, 24 x 24, drawn in the colour of what they sit in (our own)
const I = {
  sos: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M5.6 5.6l3.6 3.6M14.8 14.8l3.6 3.6M18.4 5.6l-3.6 3.6M9.2 14.8l-3.6 3.6"/>',
  onmyway: '<path d="M4 12h13M12 6l6 6-6 6"/>',
  medic: '<path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6z"/>',
  backup: '<path d="M12 3l8 3v6c0 5-3.4 8-8 9-4.6-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  fuel: '<path d="M12 3c3 4.2 6 7.6 6 11a6 6 0 0 1-12 0c0-3.4 3-6.8 6-11z"/>',
  mining: '<path d="M5 20l8.5-8.5"/><path d="M8.5 6.5C12 4 17 4 20 7c-3-.8-6.3-.2-8.5 2.2"/><path d="M9 6c-1.5 2-1.8 4.2-1 6.5"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-.9.9-.9 1.6"/><path d="M12 17h.01"/>',
  kind: '<path d="M4 4h7l9 9-7 7-9-9z"/><circle cx="8" cy="8" r="1.4"/>',
  name: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4.5-6 8-6s7 2 8 6"/>',
  stream: '<circle cx="12" cy="12" r="2"/><path d="M8 8a6 6 0 0 0 0 8M16 8a6 6 0 0 1 0 8M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
  apply: '<path d="M12 3v12M7 10l5 5 5-5M4 20h16"/>',
  tab: '<path d="M3 7h7l2 2h9v11H3z"/>',
  readme: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 12h7M9 16h7"/>',
  live: '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  radio: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M7 8l10-5"/><circle cx="15" cy="14" r="3"/><path d="M6 13h3M6 16h3"/>',
  demo: '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l5.5 3.5-5.5 3.5z"/>',
  social: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.5-5.5 6.5-5.5s5.7 2 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.8c1.8.8 3 2.6 3.5 5.2"/>',
  seen: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  invites: '<rect x="3" y="5" width="18" height="14" rx="1"/><path d="M3 7l9 6 9-6"/>',
  update: '<path d="M20 11a8 8 0 0 0-14.3-4.9L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.9L20 16"/><path d="M20 20v-4h-4"/>',
  tray: '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M9 8l6 4M15 8l-6 4"/><path d="M3 20h18"/><circle cx="17.5" cy="20" r="1"/>',   // (to-do 28: X REALLY QUITS)
  heart: '<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20z"/>',   // (to-do 44: SUPPORT THE ORG)
  mfd: '<rect x="3" y="4" width="8" height="7"/><rect x="13" y="4" width="8" height="7"/><rect x="3" y="13" width="8" height="7"/><rect x="13" y="13" width="8" height="7"/>',   // (to-do 2: MFD CONTROLS)
  dot: '<circle cx="12" cy="12" r="4"/>',
};
export const icon = n => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[n] || I.dot}</svg>`;