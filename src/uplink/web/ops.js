// Toad Uplink pack 17 screen (2026-12-08): CALLOUTS under the party map (to-do 8) and the OPS page (to-do 38), in
// the pack 16 look (the mocks the owner OK'd). Our own code. Colours mean something: mint ours / OK, amber watch it
// (MAYBE), cyan allies, grey off (CAN'T, no answer yet).
import { esc, stc, act, chip, tip, arr } from './util.js';
import { frame } from './panels.js';

const SEP = ' · ';
// (a clan tag in front is skipped: [CNT] Jay -> Jay)
const first = s => { const t = String(s || '').trim(), r = t.replace(/^(?:[\[({<][^\])}>]*[\])}>]\s*)+/, ''); return (r || t.replace(/[^\w-]+/g, ' ').trim()).split(/\s+/)[0]; };
// what the page picks by itself (no trip to the app): CALLOUTS' SEND TO, and the op the card shows
export const LOCAL = { coTo: '', opSel: '', socPop: '' };
export function localAct(a, arg) {
  if (a === 'coto') { LOCAL.coTo = String(arg ?? ''); return true; }
  if (a === 'opsel') { LOCAL.opSel = String(arg ?? ''); return true; }
  if (a === 'socpop') { const k = String(arg ?? ''); LOCAL.socPop = LOCAL.socPop === k ? '' : k; return true; }   // (Xeneon SOCIAL, 2026-12-09)
  return false;
}

// ---------------------------------------------------------------- CALLOUTS (SOCIAL, under the party map)
// SEND TO: the one you picked, else the one you sent to last, else the app's pick (your own squad)
function pickTo(m) {
  const ok = k => k && (k.to === 'all' || Number(k.n) > 0);
  const keys = arr(m.keys);
  for (const want of [LOCAL.coTo, m.sent && m.sent.to, m.defTo, 'all']) {
    const k = keys.find(x => x.to === want);
    if (ok(k)) return k.to;
  }
  return 'all';
}
export function callouts(id, m) {
  let body;
  if (m.role === 'member') {
    const got = arr(m.got);
    const rows = got.length ? got.map(g => `<div${tip(g.line)}><span><b>${esc(g.what)}</b>&nbsp; from ${esc(first(g.from))}${SEP}${esc(g.toText)}</span><em>${esc(String(g.ago || '').toUpperCase())}</em></div>`).join('')
      : `<div class="none"><span>No callouts yet. Your leads' calls show up here, and pop up in your game.</span></div>`;
    body = `<div class="got">${rows}</div><div class="note">${esc(m.note || '')}</div>`;
  } else {
    let left, to;
    if (m.role === 'leader') {
      to = pickTo(m);
      left = `<div class="to">${arr(m.keys).map(k => {
        const none = k.to !== 'all' && !(Number(k.n) > 0);
        const t = none ? `Nobody is in squad ${k.to}` : (k.to === 'all' ? `Send to everyone in the party (${k.n})` : `Send to squad ${k.to} only (${k.n})`);
        return `<button class="btn ok${k.to === to ? ' main' : ''}"${act('coto', k.to)}${tip(t)}${none ? ' disabled' : ''}>${esc(k.label)}<small>${esc(k.n)}</small></button>`;
      }).join('')}</div>`;
    } else {
      const lk = m.lock || {};
      to = lk.to || '';
      left = `<div class="lock"${tip('A squad lead sends callouts to their own squad only')}><b>${esc(lk.label || '')}</b><span>${esc(lk.names || 'nobody else in it yet')}</span></div>`;
    }
    const s = m.sent;
    const seen = s ? `<div class="seen"><span><b>${esc(s.what)}</b> ${esc(s.toText)}${SEP}${esc(s.ago)}</span>${(s.seen || s.away) ? `<em>${esc(s.seen || '')}${s.seen && s.away ? SEP : ''}${s.away ? `<i>${esc(s.away)}</i>` : ''}</em>` : ''}</div>`
      : `<div class="seen"><span>Nothing sent yet</span><em class="dim">EACH ONE POPS UP IN THEIR GAME</em></div>`;
    const calls = `<div class="calls">${arr(m.calls).map(c => `<button class="btn ok${s && s.id === c.id ? ' main' : ''}"${act('callout', { what: c.id, to })}${tip(c.tip)}>${esc(c.label)}</button>`).join('')}</div>`;
    body = `<div class="top"><span class="lab">SEND TO</span>${left}${seen}</div>${calls}`;
  }
  return frame(id, m, body, { cls: 'co' });
}

// ---------------------------------------------------------------- OPS: the next 7 days, and the op's card
const ANS = [['going', 'Going', 'green'], ['maybe', 'Maybe', 'amber'], ['cant', "Can't", 'grey']];
function ansTip(o, k, off) {
  if (off) return 'Your answer needs the link to Discord (SETTINGS)';
  if (o.you === k) return 'Your answer: press again to take it back';
  if (k === 'going') return o.post ? 'GOING: you get a pop-up 15 minutes before, and its Discord post says you\'re in' : 'GOING: you get a pop-up 15 minutes before';
  if (k === 'maybe') return 'MAYBE: you show up on its list as a maybe';
  return 'CAN\'T: its host knows not to wait for you';
}
function answers(o, m, big) {
  const off = !m.canAnswer;
  return `<div class="ans${big ? ' big' : ''}">${ANS.map(([k, l, s]) => `<button class="btn ${stc(s)}${o.you === k ? ' main' : ''}"${act('rsvp', { op: o.id, answer: k })}${tip(ansTip(o, k, off))}${off ? ' disabled' : ''}>${esc(l)}</button>`).join('')}</div>`;
}
export function selOp(m) {
  const ops = arr(m.ops);
  if (LOCAL.opSel && ops.some(o => o.id === LOCAL.opSel)) return LOCAL.opSel;
  if (m.selDef && ops.some(o => o.id === m.selDef)) return m.selDef;
  return ops.length ? ops[0].id : '';
}
// (pack 25, owner 2026-12-09: "utilize our posters and quest images and event images ... feel like spacetoads home")
// an op's picture: our Discord event cover of the day or the division's poster, by its id from the Spacetoads
// server. Always sharp, never stretched or blurred (owner 2026-12-09: no "blown up background look"): a wide cover
// fills a banner, a tall poster stands as a poster next to the op's details.
// (2026-12-09 night, owner: "cache the Spacetoads images into the app so that it doesn't have to load up every time
//  you open it"): a poster already saved on this PC comes straight from its file (o.picFile, read by the browser
//  itself, never waiting on the app), and each one is kept decoded while the app is open
const WARM = new Map();
function warm(u) {
  if (!u || WARM.has(u)) return;
  if (WARM.size > 60) WARM.clear();
  const im = new Image(); im.decoding = 'async'; im.src = u; WARM.set(u, im);
}
function opPic(o, picUrl, cls) {
  const u = o && o.pic && picUrl ? (o.picFile || picUrl(o.pic)) : '';
  warm(u);
  return u ? `<div class="${cls} has${o.picTall ? ' tall' : ''}" style="--pic:url('${esc(u)}')"><i></i></div>` : `<div class="${cls}"></div>`;
}
// (owner 2026-12-09: the GOING / MAYBE counts and buttons moved off the rows into THE OP card on the right, and the
//  help line under the list is gone: "too busy". A row is when + picture + title now; press it for its card.)
function opRow(o, m, sel, picUrl) {
  const cls = `orow ${stc(o.kind === 'ally' ? 'cyan' : 'green')}${o.id === sel ? ' sel' : ''}${o.over ? ' over' : ''}`;
  return `<div class="${cls}"${act('opsel', o.id)}${tip('Shows this op\'s card')}><div class="tm"><b class="num">${esc(o.time)}</b><small>${esc(o.started && !o.over ? 'ON NOW' : o.dur)}</small></div>`
    + (picUrl ? opPic(o, picUrl, 'oth') : '') + `<div class="w"><b class="t">${esc(o.title)}</b><div class="mt">${chip(o.chip, o.chipState, o.chipFill)}<span>${esc(o.hostLine)}</span></div></div></div>`;
}
export function opsList(id, m, picUrl) {
  const sel = selOp(m);
  const byId = new Map(arr(m.ops).map(o => [o.id, o]));
  // (a picture column only when an op has a picture: one without gets an empty space, so the titles line up)
  const pu = arr(m.ops).some(o => o.pic) ? picUrl : null;
  let list = '';
  if (m.why) list = `<div class="empty">${esc(m.why)}</div>`;
  else {
    for (const d of arr(m.days)) {
      const ops = arr(d.ids).map(i => byId.get(i)).filter(Boolean);
      list += `<div class="day sub">${esc(d.label)}</div>`;
      list += ops.length ? ops.map(o => opRow(o, m, sel, pu)).join('') : `<div class="orow none"><div class="tm"><b>&ndash;</b></div>${pu ? '<div class="oth"></div>' : ''}<div class="w"><span>No ops</span></div></div>`;
    }
  }
  return frame(id, m, `<div class="list">${list}</div>`, { cls: 'ops' });
}
function names(list, n, word) {
  const l = arr(list);
  const more = Number(n) - l.length;
  return `<div class="names">${l.map(x => `<span class="nm${x.you ? ' you' : ''}">${esc(x.you ? 'You' : x.name)}</span>`).join('')}${more > 0 ? `<span class="nm more">+${more} more</span>` : ''}${!l.length && !(more > 0) ? `<span class="none">Nobody ${word} yet</span>` : ''}</div>`;
}
export function opCard(id, m, picUrl) {
  const sel = selOp(m);
  const o = arr(m.ops).find(x => x.id === sel);
  if (!o) return frame(id, { title: 'THE OP', state: m.why ? 'grey' : 'green' }, `<div class="empty">${esc(m.why ? 'The op you pick shows here.' : 'No ops in the next 7 days yet. Ops our hosts set up (and allies share with us) show up here.')}</div>`, { cls: 'opc' });
  const ally = o.kind === 'ally';
  const kv = [[ally ? 'SHARED BY' : 'HOST', o.host], ['MUSTER POINT', o.where], ['SHIPS', o.ships]].filter(r => r[1]);
  const when = `<div class="when"><b>${esc(o.when)}</b> YOUR TIME${o.long ? SEP + esc(o.long) : ''}${o.starts ? SEP + esc(o.starts) : ''}</div>`;
  const join = (o.soon && o.you === 'going') ? `<div class="join"><div><b>THE OP STARTS SOON</b><span>${esc(o.starts)}. JOIN THE PARTY puts you in the op's party (the first one in starts it).</span></div><button class="btn ok main lg"${act('opjoin', { op: o.id })}${tip(m.canJoin ? 'Join the op\'s party' : 'Joining a party needs Star Citizen running')}${m.canJoin ? '' : ' disabled'}>Join the party</button></div>` : '';
  const asop = o.asop ? `<div class="sec"><span class="lab">ROLES ARE PICKED ON ASOP</span><div class="asop"><div><b>${esc(o.asopLine || 'SIGN UP ON ASOP')}</b><span>Pick your seat or role on ASOP. Your GOING here is for the reminder and the party.</span></div>${o.asop.url ? `<button class="btn ok lg"${act('asop', { op: o.id })}${tip('Opens the op\'s ASOP page in your browser')}>Sign up on ASOP</button>` : ''}</div></div>` : '';
  const soon = `<div class="soon15"><span class="lab">15 MINUTES BEFORE</span><p>If you're GOING: an OP IN 15 MIN pop-up in your game, with JOIN THE PARTY for the op's party (press to join; nobody is pulled in). The first one in starts the party and leads it.</p></div>`;
  const hero = o.pic && picUrl ? opPic(o, picUrl, 'ophero') : '';
  const head = `<h2 class="ttl${ally ? ' cyan' : ''}">${esc(o.title)}</h2>${when}`
    + (kv.length ? `<div class="kv">${kv.map(([k, v]) => `<span>${esc(k)}</span><b>${esc(v)}</b>`).join('')}</div>` : '');
  // (a picture: next to the title and details: a poster always, a wide cover on the Xeneon strip; else above them)
  const body = (hero ? `<div class="ophead${o.picTall ? ' tall' : ''}">${hero}<div class="hd">${head}</div></div>` : head)
    + `<div class="sec ya"><span class="lab">YOUR ANSWER<em><b class="num">${esc(o.going)}</b> GOING${SEP}<b class="num">${esc(o.maybe)}</b> MAYBE</em></span>${answers(o, m, true)}</div>`
    + join + (o.text ? `<p class="tx">${esc(o.text)}</p>` : '')
    + `<div class="sec"><span class="lab">GOING${SEP}${esc(o.going)}</span>${names(o.goingNames, o.going, 'going')}</div>`
    + `<div class="sec"><span class="lab">MAYBE${SEP}${esc(o.maybe)}</span>${names(o.maybeNames, o.maybe, 'maybe')}</div>`
    + asop + soon;
  return frame(id, { title: 'THE OP', sub: '', right: o.chip, state: ally ? 'cyan' : 'green' }, body, { cls: 'opc' });
}

// ---------------------------------------------------------------- SOCIAL's YOUR PARTY bar: the NEXT OP line
export function nextOp(n, canJoin) {
  if (!n) return '';
  const you = n.you === 'going' ? 'YOU\'RE GOING' : n.you === 'maybe' ? 'MAYBE' : n.you === 'cant' ? 'CAN\'T' : 'NO ANSWER YET';
  const ys = n.you === 'going' ? 'ok' : n.you === 'maybe' ? 'amber' : 'grey';
  const join = (n.soon && n.you === 'going') ? `<button class="btn ok main"${act('opjoin', { op: n.id })}${tip(canJoin ? 'Join the op\'s party' : 'Joining a party needs Star Citizen running')}${canJoin ? '' : ' disabled'}>Join the party</button>` : '';
  return `<div class="nop${n.kind === 'ally' ? ' cyan' : ''}"${act('page', 'ops')}${tip('The OPS page: the next 7 days of ops')}><span class="sub">NEXT OP</span><b>${esc(n.title)}</b><span><em class="${ys}">${esc(you)}</em>${SEP}${esc(n.when)}</span></div>${join}`;
}
