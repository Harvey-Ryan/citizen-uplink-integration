// Toad Uplink pack 14 screen: the pages (which panel goes where, as the app's own page trees) and the 3D pictures
// on them. Our own code.
import { ShipStage, FigureStage, PartyStage, modelsHeld } from './holo.js';
import * as P from './panels.js';
import * as O from './ops.js';   // pack 17: CALLOUTS and the OPS page
import { HurtCard, hurtMap } from './hurt.js';
import { VitIcons } from './vitfx.js';
import * as C from './crew.js';   // item 36: toads in one ship = one ship with its crew + the crew card
import { esc, stc, act, setHTML, btn, tip, arr } from './util.js';

const rem = px => `${+(px / 16).toFixed(4)}rem`;
import { powerCols, tiles } from './mfdctl.js';
// (owner 2026-12-09: the MFD tab's screens look like the game's own MFDs)
import { gameMfd, gamePower, gameRows } from './mfdgame.js';   // to-do 2 + 5: FLIGHT's CONTROLS and POWER you can press
import { runTweens } from './flightnum.js';   // (owner 2026-12-09: flight numbers glide between readings)
const L = (id, o = {}) => Object.assign({ leaf: true, id }, o);
const B = (dir, kids, o = {}) => Object.assign({ dir, kids }, o);
// (the app's $PageTrees: fix = at least that many pixels, or share of the room if more, never over 60%; wt = the rest by weight)
export const TREES = {
  onfoot: B('row', [L('personal', { fix: 320, share: 0.29 }),
                    B('col', [L('vitals', { wt: 1.05, cols: 5 }), L('events', { wt: 1.95 })]),
                    L('person', { fix: 300, share: 0.25 })]),
  ship: B('row', [L('vehicle', { fix: 400, share: 0.35 }),
                  // (to-do 2 + 5, owner 2026-12-08: POWER smaller, as pip columns beside CONTROLS' tiles)
                  // (owner 2026-12-08: HYDROGEN FUEL a round dial beside VELOCITY, like a car's; CONTROLS and POWER
                  //  get the height its long bar took, so the pips have room)
                  // (owner 2026-12-09: the instruments "a bit larger to fill the space better": their row a bigger share)
                  // (owner 2026-12-09 ~13:55: the round gauges scrapped for numbers, speed, boost, g-force and hydrogen the
                  //  biggest: VELOCITY holds speed, boost and g-force; HYDROGEN FUEL its own card; ALTITUDE, HEADING and
                  //  VERTICAL SPEED smaller in one column at the right)
                  B('col', [B('row', [L('velocity', { wt: 2 }), L('fuelbar', { fix: 270, share: 0.16 }), L('flight', { cols: 1, fix: 300, share: 0.19 })], { wt: 2.5 }),
                            B('row', [L('controls', { cols: 3 }), L('power', { fix: 460, share: 0.42 })], { wt: 1.75 })])]),
  // (GROUND, the web screen: CONTROLS a short strip over a wide POWER, as on FLIGHT, SOCIAL on the right)
  ground: B('row', [L('vehicle', { fix: 360, share: 0.27 }),
                    B('col', [L('drive', { wt: 1.4, cols: 4 }),
                              B('row', [B('col', [L('controls', { fix: 138, share: 0.2 }), L('power', { wt: 2.5 })], { wt: 2.2 }),
                                        L('social', { fix: 380, share: 0.3 })], { wt: 3.6 })])]),
  // (owner 2026-12-09: the flight instruments "a bit larger to fill the space better": their row 250 px, or 30% of a taller window)
  // (owner 2026-12-09 ~13:55: the dials scrapped: the row is plain numbers now, as the reference's, so it needs less)
  mfd: B('col', [L('mfdbar', { fix: 150, share: 0.17, cols: 9 }), B('row', [L('mfd1'), L('mfd2'), L('mfd3'), L('mfd4')])]),
};
export const LIVE = ['onfoot', 'ship', 'ground', 'mfd'];
const BARE = new Set(['vitals', 'flight', 'fuelbar']);
const NAMES = { ship: 'Ship', you: 'You', contracts: 'Contracts', social: 'Social', calls: 'Help calls', latest: 'Latest pop-ups', person: 'Character',
  personal: 'Personal systems', vitals: 'Vitals', events: 'Event log', vehicle: 'Your ship', flight: 'Flight', drive: 'Drive', velocity: 'Velocity',
  fuelbar: 'Hydrogen fuel', power: 'Power', controls: 'Controls', mfdbar: 'Flight', drawer: 'Contracts', partybar: 'Your party', beacons: 'Help calls', speedfuel: 'Speed and fuel',
  asks: 'Asks for you', friends: 'Friends online', crew: 'Crew board', say: 'Say to your party', stage: 'Party map', squads: 'Squads', status: 'Status',
  callouts: 'Callouts', ops: 'Ops', opcard: 'The op', partyinfo: 'Your party', sqbars: 'Squad health' };
export const nameOf = id => (NAMES[id] || id).toUpperCase();
// (to-do 2: DIAGNOSTICS added; new windows start on POWER, CONFIGURATION, DIAGNOSTICS, WEAPONS)
const MFD_ALL = ['self', 'power', 'config', 'weapons', 'diag'];
const MFD_DEFAULT = ['power', 'config', 'diag', 'weapons'];
export const mfdScreen = (ui, slot) => { const l = (ui.mfd && ui.mfd.slots) || MFD_DEFAULT; return MFD_ALL.includes(l[slot]) ? l[slot] : MFD_DEFAULT[slot]; };

// (to-do 14, owner 2026-12-08: the XENEON EDGE strip. Its words are 2.5x the size (app.js scaleRoot), so a page can't
//  hold its panels the normal way: there every page is ONE row of full-height panels, in the normal page's order, that
//  slides sideways under a finger (or the mouse wheel). Nothing is left out. w = the panel's width in rem; NUM = a
//  panel of number tiles: all its tiles in ONE row (two rows don't fit the strip's height), each tile the same width
//  (xeneon.css), so the panel is as wide as its tiles.)
const SP = (id, w, o = {}) => Object.assign({ id, w }, o);
const NUM = id => SP(id, 'auto', { cols: 99 });
// (owner 2026-12-09, after SOCIAL's blades: "Use the blades for any other tabs that it would make sense for to free up
//  screen space". The rule on every strip page: what you glance at while doing that page's thing stays on screen and
//  fills the width (no sliding sideways for it); what you press for waits in a BLADE at the right, next to CONTRACTS',
//  and slides its card out over the page. BL = a blade: its name up the side, what it holds. COCKPIT's own CONTRACTS
//  panel is left out here: CONTRACTS' blade is the same list.)
const BL = (id, w, name, t, o = {}) => SP(id, w, Object.assign({ bl: [name, t] }, o));
const STRIP = {
  // (owner 2026-12-09, the cockpit reworked as the reference in-ship screen: on the strip the speed card (speed, boost,
  //  g-force, hydrogen) and the flight numbers stay in sight; the ship row, YOU and SOCIAL wait in blades)
  cockpit: () => [SP('speedfuel', 40), NUM('flight'), BL('ship', 'auto', 'Ship', 'Hull, shields, quantum fuel and where you are', { cols: 99 }),
    BL('you', 'auto', 'You', 'Your health, oxygen and the rest', { cols: 99 }), BL('social', 26, 'Social', 'Your party, help calls and friends at a glance')],
  ship: () => [SP('vehicle', 60), SP('speedfuel', 40),BL('flight', 'auto', 'Flight', 'Speed, altitude, heading, g-load and the rest', { cols: 99 }),
    BL('you', 'auto', 'You', 'Your health, oxygen and the rest', { cols: 99 }),
    BL('controls', 36, 'Controls', 'Your ship\'s controls, to press', { cols: 3 }), BL('power', 46, 'Power', 'Power to each system, as pips to press')],
  // (owner 2026-12-09: "show the character hologram predominantly", laid out like the reference on-foot screen: the
  //  character first and biggest, the full height, its status icons down its left and health, heart and armor in a
  //  column at its right (xeneon.css .xchr); the suit tiles fill the rest. PERSONAL SYSTEMS (the health ring, heart
  //  line, drug level, your help call) waits in the YOU blade, the Log in its own.)
  onfoot: () => [SP('person', 34, { fix: true, cls: 'xchr' }), SP('vitals', 'auto', { cols: 5 }), BL('events', 34, 'Log', 'What happened, newest first'),
    BL('personal', 30, 'You', 'Your health ring, heart line, drug level and your help call', { ic: 'you' })],
  ground: () => [SP('vehicle', 50), SP('drive', 'auto', { cols: 4 }), BL('controls', 24, 'Controls', 'Your vehicle\'s controls, to press'), BL('power', 46, 'Power', 'Power to each system, as pips to press'),
    BL('social', 26, 'Social', 'Your party, help calls and friends at a glance')],
  // (MFD, owner 2026-12-09: "the way you've done them looks terrible". All four screens side by side, each one a
  //  cockpit screen of its own: the warning lights for that screen on top, its page, and a picker at the bottom
  //  (< NAME >) to change it. The flight numbers wait in a blade.)
  mfd: () => [SP('mfd1', 20), SP('mfd2', 20), SP('mfd3', 20), SP('mfd4', 20),
    BL('mfdbar', 'auto', 'Flight', 'Speed, altitude, heading, g-load and the rest', { cols: 99, ic: 'flight' })],
  social: ctx => [SP('partybar', 74), SP('squads', 52), SP('stage', 44), ...(ctx.m.callouts && ctx.m.callouts.on ? [SP('callouts', 60)] : []),
    SP('beacons', 28), ...(ctx.m.asks && ctx.m.asks.on ? [SP('asks', 28)] : []), SP('friends', 28, { cls: 'grow' }), SP('crew', 28), ...(ctx.m.say && ctx.m.say.on ? [SP('say', 28)] : [])],
  ops: () => [SP('ops', 44), SP('opcard', 40)],
  settings: ctx => [...arr(ctx.ui.settings).filter(g => arr(g.tiles).length).map(g => SP('set-' + g.id, arr(g.tiles).length * 10 + 1, { group: g })), BL('latest', 36, 'Pop-ups', 'The latest pop-ups')],
};
// (SETTINGS' groups are too many tiles for one screen: they still slide sideways, and keep their widths)
const SLIDE = new Set(['settings']);
// a strip page's blades: its own, plus HELP CALLS on every page (owner 2026-12-09: "Help calls should be a blade that
// appears on every tab, not its own tab anymore"): the open calls with ON MY WAY and the HELP keys (what your calls ask
// for), red while a call waits. The bar across the top that showed calls is not on the strip any more, so every page
// gets the strip's full height (app.js stripsHTML); shortest name first
const hiddenOf = (page, ui) => new Set(LIVE.includes(page) ? arr(ui.hidden) : []);
function stripBladeList(page, ctx, hidden) {
  const out = STRIP[page](ctx).filter(l => l.bl && !hidden.has(l.id));
  if (!hidden.has('calls')) out.push(BL('calls', 74, 'Help calls', 'Open help calls with ON MY WAY, and the HELP keys: what your calls ask for', { also: ['keys-help'] }));
  return out.sort((a, b) => a.bl[0].length - b.bl[0].length);
}
const GEN_ICON = (() => {
  const s = d => `<svg class="ri" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  return {
    you: s('<circle cx="12" cy="7.5" r="3.5"/><path d="M5 20c0-3.9 3.1-6.5 7-6.5s7 2.6 7 6.5"/>'),
    social: s('<circle cx="8.5" cy="8.5" r="3"/><circle cx="16.5" cy="9.5" r="2.5"/><path d="M3 19c0-3.2 2.5-5.3 5.5-5.3s5.5 2.1 5.5 5.3"/><path d="M15 13.8c3.2-.4 6 1.4 6 4.7"/>'),
    flight: s('<path d="M4.5 17a8 8 0 1 1 15 0"/><path d="M12 13l4-4.5"/><circle cx="12" cy="13" r="1.3"/>'),
    controls: s('<rect x="3.5" y="5" width="17" height="5.5" rx="2.75"/><circle cx="15.5" cy="7.75" r="1.6"/><rect x="3.5" y="13.5" width="17" height="5.5" rx="2.75"/><circle cx="8.5" cy="16.25" r="1.6"/>'),
    power: s('<path d="M13 3L6 13.5h5.5L10.5 21 18 10.5h-5.5z"/>'),
    events: s('<path d="M8 6.5h12M8 12h12M8 17.5h12"/><path d="M4 6.5h.5M4 12h.5M4 17.5h.5"/>'),
    person: s('<circle cx="12" cy="5" r="2.4"/><path d="M12 8v7M8 10.5h8M12 15l-3 6M12 15l3 6"/>'),
    calls: s('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.4"/><path d="M6.4 6.4l3.2 3.2M17.6 6.4l-3.2 3.2M6.4 17.6l3.2-3.2M17.6 17.6l-3.2-3.2"/>'),
    latest: s('<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5h4"/>'),
    mfd: s('<rect x="3.5" y="4.5" width="17" height="13" rx="1"/><path d="M7 21h10M12 17.5V21M7 9h4M7 12.5h7"/>'),
    ship: s('<path d="M12 3l3 7 6 3-6 2-3 6-3-6-6-2 6-3z"/><circle cx="12" cy="12.5" r="1.4"/>'),
  };
})();
function pageBlades(page, ctx) {
  const list = stripBladeList(page, ctx, hiddenOf(page, ctx.ui));
  const cl = arr(ctx.m.calls && ctx.m.calls.calls), unans = cl.filter(c => !c.answered).length;
  return list.map(b => {
    const key = page + ':' + b.id, on = O.LOCAL.socPop === key;
    let num = '', cls = '', t = b.bl[1];
    if (b.id === 'calls' && cl.length) { num = String(cl.length).padStart(2, '0'); if (unans) cls = ' red'; t += ` (${cl.length} open)`; }
    if (on) t = 'Close ' + b.bl[0].toUpperCase();
    return `<button class="sbl${on ? ' on' : ''}${num ? ' has' : ''}${cls}"${act('socpop', key)}${tip(t)}>${GEN_ICON[b.ic || b.id] || ''}<span class="rn">${on ? '&#10005;' : esc(num)}</span><span class="rt">${esc(b.bl[0])}</span></button>`;
  }).join('');
}
// (owner 2026-12-09: "closely make" the other companion app's Xeneon SOCIAL; second pass the same night, from its
//  picture: "get us close to this look, leaving the space in the middle for the party ships". No sliding row here.
//  PARTY (who's in, the party tools, GAME PARTY) is a column down the right, the full height. Left of it: the party
//  bar (the code, HAVE A CODE?) across the top; under it SQUADS (each member's health and fuel bars) on the left and
//  the PARTY MAP in the middle, with a row of keys under the map: CALLOUTS, HELP CALL, ASKS, FRIENDS, CREW, SAY, each
//  with how many are waiting. A key opens its panel as a card over the right of the map (CALLOUTS, wider, over SQUADS
//  and the map); the key, lit with an X, shuts it again. NEXT OP sits under SQUADS. Our own code.)
// (third pass, owner the same night: "the ships look tiny ... there's simply too much information on the screen. Make
//  objective decisions for what should be visible". What stays: what you glance at while flying = each squad's health
//  and fuel (SQUADS, left), where the party is and its ships (the PARTY MAP, the middle, the full height, the squads
//  side by side), and the keys (right, two across, a finger-and-a-half tall, each with what's waiting under its name).
//  What waits for a tap: the party code, HAVE A CODE?, the party tools and the member list (the PARTY key, or a tap on
//  a ship, opens them as one card over SQUADS and the map); the panels of the other keys as before; NEXT OP is a key
//  (to the OPS page; JOIN OP when its party is up). Nothing is gone: only out of sight until you press for it.)
// (fourth pass, owner the same night: "make the social cards into blades on this tab the way the contracts come out
//  from the side ... like Xbox 360's original UI". The keys are BLADES now: thin upright strips at the right, next to
//  CONTRACTS' own, each with its name up the side and what's waiting on top (05 friends online; PARTY: 9/12, or in amber
//  how many ask to join). A blade pressed slides its card out over the map from the right; pressed again (lit, with
//  an X), it shuts. Five blades, so they take less room than the keys did: ASKS is in PARTY's card (under the code),
//  SAY in CALLOUTS' card (without callouts SAY is a blade of its own), NEXT OP on the map's heading line.)
const SOC_BLADES = { party: ['Party', 'Your party: its code, joining with a code, who asks to join, its tools, who is in'],
  callouts: ['Callouts', 'Callouts to your squad or the party, and saying something to your party'], say: ['Say', 'Say something to your party'],
  calls: ['Help calls', 'Open help calls with ON MY WAY, and the HELP keys: what your calls ask for'], friends: ['Friends', 'Your friends online'], crew: ['Crew', 'The crew board'] };
// (each blade's own small drawing on top, as CONTRACTS' clipboard; our own lines)
const BL_ICON = (() => {
  const s = d => `<svg class="ri" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  return {
    party: s('<circle cx="12" cy="8" r="3"/><path d="M6.5 19c0-3 2.5-5 5.5-5s5.5 2 5.5 5"/><circle cx="4.8" cy="10" r="2.1"/><path d="M1.5 18c0-2.1 1.4-3.5 3.3-3.5"/><circle cx="19.2" cy="10" r="2.1"/><path d="M22.5 18c0-2.1-1.4-3.5-3.3-3.5"/>'),
    callouts: s('<path d="M4 10v4h3l8 4V6l-8 4z"/><path d="M18.2 9.3a3.6 3.6 0 0 1 0 5.4"/><path d="M8 14.2l1.1 4.8h2.4l-1-4"/>'),
    say: s('<path d="M4 5.5h16v10h-9l-4.5 3.5v-3.5H4z"/><path d="M8 10.5h8"/>'),
    calls: s('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.4"/><path d="M6.4 6.4l3.2 3.2M17.6 6.4l-3.2 3.2M6.4 17.6l3.2-3.2M17.6 17.6l-3.2-3.2"/>'),
    friends: s('<circle cx="9.5" cy="8" r="3.2"/><path d="M3.5 19.5c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="M19 8v6M16 11h6"/>'),
    crew: s('<rect x="3.5" y="4.5" width="17" height="12.5" rx="1"/><path d="M7 9h10M7 12.8h6M9 17l-1.5 3.5M15 17l1.5 3.5"/>'),
  };
})();
function socBladeList(m, hidden) {
  const out = [];
  if (!(hidden.has('partybar') && hidden.has('squads'))) out.push('party');
  const co = !!(m.callouts && m.callouts.on) && !hidden.has('callouts'), say = !!(m.say && m.say.on) && !hidden.has('say');
  if (co) out.push('callouts'); else if (say) out.push('say');
  if (!(hidden.has('calls') && hidden.has('beacons'))) out.push('calls');
  for (const id of ['friends', 'crew']) if (!hidden.has(id)) out.push(id);
  // (owner 2026-12-09: shortest name first, longest last; CONTRACTS' blade, the longest, stays at the far end)
  return out.sort((a, b) => SOC_BLADES[a][0].length - SOC_BLADES[b][0].length);
}
// what a blade's card holds: its columns, each a list of panels (PARTY: the party bar with ASKS under it | the members)
function bladeCard(id, m, hidden) {
  const on = x => !hidden.has(x);
  if (id === 'party') {
    const asks = !!(m.asks && m.asks.on) && on('asks') && !!(arr(m.asks.asks).length || m.asks.asked);
    return [[...(on('partybar') ? ['partybar'] : []), ...(asks ? ['asks'] : [])], on('squads') ? ['squads'] : []].filter(c => c.length);
  }
  if (id === 'callouts') return [['callouts', ...(m.say && m.say.on && on('say') ? ['say'] : [])]];
  if (id === 'calls') return [[on('beacons') ? 'beacons' : 'calls'], ['keys-help']];   // (SOCIAL's HELP CALLS panel lists the open calls itself)
  return [[id]];
}
// (the blades are a leaf of their own, so a new count changes only them, never the map)
function socKeys(ctx) {
  const m = ctx.m, list = socBladeList(m, new Set(arr(ctx.ui.hidden)));
  const open = list.includes(O.LOCAL.socPop) ? O.LOCAL.socPop : '';
  const pa = (m.partybar || {}).party;
  const asks = (m.asks && m.asks.on) ? arr(m.asks.asks).length : 0;
  const n = { friends: arr(m.friends && m.friends.friends).length, crew: arr(m.crew && m.crew.lfg).length };
  return list.map(id => {
    let num = '', cls = '', t = SOC_BLADES[id][1];
    if (id === 'party') {
      if (asks) { num = String(asks).padStart(2, '0'); cls = ' amber'; t += ` (${asks} asking to join)`; }
      else if (pa) num = `${pa.count}/${pa.max}`;
    } else if (id === 'calls') {
      const cl = arr(m.calls && m.calls.calls);
      if (cl.length) { num = String(cl.length).padStart(2, '0'); if (cl.some(c => !c.answered)) cls = ' red'; t += ` (${cl.length} open)`; }
    } else if (id === 'crew' && m.crew && m.crew.gasks) {   // (item 61: someone asked to join your group: amber, how many)
      num = String(m.crew.gasks).padStart(2, '0'); cls = ' amber'; t += ` (${m.crew.gasks} waiting for your OK)`;
    } else if (id === 'crew' && m.crew && m.crew.gs) {   // (item 61: the Discord posts and the app's groups together)
      const g = arr(m.crew.groups).length + n.crew;
      if (g) { num = String(g).padStart(2, '0'); t += ` (${n.crew} posts, ${arr(m.crew.groups).length} groups)`; }
    } else if (n[id]) { num = String(n[id]).padStart(2, '0'); t += ` (${n[id]} ${id === 'friends' ? 'online' : 'posts'})`; }
    const on = id === open;
    if (on) t = 'Close ' + SOC_BLADES[id][0].toUpperCase();
    return `<button class="sbl${on ? ' on' : ''}${num ? ' has' : ''}${cls}"${act('socpop', id)}${tip(t)}>${BL_ICON[id] || ''}<span class="rn">${on ? '&#10005;' : esc(num)}</span><span class="rt">${esc(SOC_BLADES[id][0])}</span></button>`;
  }).join('');
}
function socialStrip(ctx, hidden, edit, leaves) {
  const m = ctx.m;
  const list = socBladeList(m, hidden);
  const open = list.includes(O.LOCAL.socPop) ? O.LOCAL.socPop : '';
  const parts = ['sqbars', 'stage'].filter(id => !hidden.has(id));
  for (const id of parts) leaves.push({ id });
  leaves.push({ id: 'sockeys' });
  let pop = '';
  if (open) {
    // (the card: its columns side by side (PARTY: 26rem for the code, the rest for the members); in a column the last
    //  panel takes the height that's left)
    const cols = bladeCard(open, m, hidden);
    pop = `<div class="socpop pop-${esc(open)}">` + cols.map((c, ci) => {
      for (const id of c) leaves.push({ id });
      const inner = c.map((id, k) => leafHTML(id, k === c.length - 1 ? 'flex:1 1 0' : 'flex:0 0 auto', edit, id === 'squads' ? 'xs-r' : id === 'partybar' ? 'xs-top' : '')).join('');
      const fw = { 'keys-help': 30 }[c[0]];
      return `<div class="bcol" style="${fw ? `flex:0 0 ${fw}rem` : open === 'party' && ci === 0 ? 'flex:0 0 26rem' : 'flex:1 1 0'}">${inner}</div>`;
    }).join('') + '</div>';
  }  const has = id => parts.includes(id);
  return `<div class="pg xsoc${edit ? ' edit' : ''}"><div class="xs-row${has('sqbars') ? '' : ' nol'}">`
    + `${has('sqbars') ? leafHTML('sqbars', '', edit, 'xs-l') : ''}${has('stage') ? leafHTML('stage', '', edit, 'xs-m') : ''}`
    + `<div class="xs-keys" data-leaf="sockeys"><div class="lc"></div></div>${pop}</div></div>`;
}
function stripHTML(page, ctx, hidden, edit, leaves) {
  const rec = l => Object.assign({ id: l.id }, l.cols ? { cols: l.cols } : {}, l.group ? { group: l.group } : {});
  const list = STRIP[page](ctx).filter(l => !l.bl && !hidden.has(l.id));
  const bl = stripBladeList(page, ctx, hidden);
  for (const l of list) leaves.push(rec(l));
  if (!list.length && !bl.length) return `<div class="pg"><div class="empty">Every panel on this page is hidden: SHOW them again from the strip at the top.</div></div>`;
  leaves.push({ id: 'blades', page });
  // (on screen: the page's own panels share the width by their sizes; number tiles as wide as they can be)
  const slide = SLIDE.has(page), nt = id => arr(ctx.m[id] && ctx.m[id].gauges).length || 4;
  const main = list.map(l => leafHTML(l.id, slide ? (l.w === 'auto' ? 'flex:0 0 auto' : `flex:0 0 ${l.w}rem`) : l.fix ? `flex:0 0 ${l.w}rem` : `flex:1 1 ${l.w === 'auto' ? nt(l.id) * 10.5 : l.w}rem`, edit,
    ((l.w === 'auto' ? 'num ' : '') + (l.cls || '')).trim())).join('');
  // (an open blade: its card over the right of the page, against the blades, as wide as it needs)
  const open = bl.find(b => O.LOCAL.socPop === page + ':' + b.id);
  let pop = '';
  if (open) {
    leaves.push(rec(open));
    // (HELP CALLS: the calls, and the HELP keys next to them)
    for (const id of arr(open.also)) leaves.push({ id });
    pop = `<div class="socpop xbpop pg xrow pop-${esc(open.id)}" style="width:${open.w === 'auto' ? 'max-content' : open.w + 'rem'}">${leafHTML(open.id, 'flex:1 1 0', edit, open.w === 'auto' ? 'num' : '')}`
      + arr(open.also).map(id => leafHTML(id, 'flex:0 0 30rem', edit, '')).join('') + '</div>';
  }
  return `<div class="pg xbl${edit ? ' edit' : ''}"><div class="xb-row"><div class="pg xrow xbm${slide ? ' slide' : ''}">${main}</div>`
    + `<div class="xs-keys" data-leaf="blades"><div class="lc"></div></div>${pop}</div></div>`;
}

// ---------------------------------------------------------------- the skeleton of a page (only changes with the page, wide/standard, hidden panels, edit mode)
function nodeOn(n, hidden) { return n.leaf ? !hidden.has(n.id) : n.kids.some(k => nodeOn(k, hidden)); }
function flexOf(n, alone) {
  let s;
  if (n.fix && !alone) s = `flex:0 0 min(max(${rem(n.fix)}, ${((n.share || 0) * 100).toFixed(1)}%), 60%)`;
  else s = `flex:${n.wt || n.fix || 1} 1 0`;
  if (n.minH) s += `;min-height:${rem(n.minH)}`;
  return s;
}
function leafHTML(id, style, edit, cls = '') {
  // (owner 2026-12-08: POP OUT next to HIDE = this one card in a window of its own)
  const hide = edit ? `<div class="cardbtns"><button class="btn sm popbtn"${act('cardpop', id)}${tip('Open this card in a window of its own')}>POP OUT</button>`
    + `<button class="btn sm amber hidebtn"${act('hide', id)}${tip('Hide this panel (SHOW it again from the strip at the top)')}>HIDE</button></div>` : '';
  return `<div class="leaf ${cls}" data-leaf="${esc(id)}" style="${style}">${hide}<div class="lc"></div></div>`;
}
function treeHTML(n, hidden, edit, out, alone) {
  if (n.leaf) { out.push({ id: n.id, cols: n.cols || 4 }); return leafHTML(n.id, flexOf(n, alone), edit); }
  const kids = n.kids.filter(k => nodeOn(k, hidden));
  if (!kids.length) return '';
  // (when only fixed-width panels are left, e.g. the middle ones hidden, they share the room by their widths)
  const free = kids.length === 1 || kids.every(k => k.fix);
  return `<div class="br ${n.dir}" style="${flexOf(n, alone)}">${kids.map(k => treeHTML(k, hidden, edit, out, free)).join('')}</div>`;
}
// (a card window: where that card sits in its page's tree, for its columns)
function findLeaf(n, id) { if (!n) return null; if (n.leaf) return n.id === id ? n : null; for (const k of n.kids) { const f = findLeaf(k, id); if (f) return f; } return null; }
// (a card window's name: the card's, an MFD screen's own)
export const cardName = ui => { const c = String(ui.card || ''); return /^mfd\d$/.test(c) ? 'MFD ' + c.slice(3) + ' · ' + P.screenName(mfdScreen(ui, +c.slice(3) - 1)) : nameOf(c); };
// (owner 2026-12-09, after the FLIGHT numbers: "completely rework the cockpit screen based on decoded details from
//  the reference". As the reference in-ship screen is laid out, in our own code and colours: the ship card down the
//  left (hologram, name, gear, decoys, noise, your health and the rest); across the top the flight group, the same as
//  FLIGHT's: VELOCITY (speed big in its arc, BOOST and G-FORCE beside it), HYDROGEN FUEL big, ALTITUDE / HEADING /
//  VERTICAL SPEED in a column; under it a slim row of plain numbers (hull, shields, quantum fuel, where you are); at the
//  bottom CONTRACTS and SOCIAL, where its status, log and party sit. No dials; no keys to press (the Stream Deck's).)
const SHIP_FLY = /^(SPEED|VELOCITY|HYDROGEN|HYDROGEN FUEL|G-FORCE|G-LOAD|BOOST)$/i;
function cockpitTree(wide) {
  const top = B('row', [L('velocity', { wt: 2 }), L('fuelbar', { fix: 250, share: 0.15 }), L('flight', { cols: 1, fix: 290, share: 0.19 })], { wt: 2.4 });
  if (wide) return B('row', [L('vehicle', { fix: 400, share: 0.22 }), B('col', [top, L('ship', { fix: 128, share: 0.13, cols: 4 })]), L('contracts', { fix: 500 }), L('social', { fix: 420 })]);
  return B('row', [L('vehicle', { fix: 470, share: 0.3 }),
    B('col', [top, L('ship', { fix: 128, share: 0.12, cols: 4 }), B('row', [L('contracts'), L('social', { fix: 420, share: 0.4 })], { wt: 1.35, minH: 220 })])]);
}
export function skeleton(page, ctx) {
  const { ui } = ctx;
  const hidden = new Set(LIVE.includes(page) ? arr(ui.hidden) : []);
  // (to-do 4b: while the CONTRACTS column is open, COCKPIT's own CONTRACTS panel makes way, so it isn't there twice)
  if (ui.drawer) hidden.add('contracts');
  const edit = !!ui.edit && LIVE.includes(page);
  const leaves = [];
  let html;
  // (pack 17: OPS only while the server sends an ops calendar; else SOCIAL)
  if (page === 'ops' && !(ctx.m.ops && ctx.m.ops.on)) page = 'social';
  // (the strip has no HELP CALLS page: it's a blade on every page; a page left on it shows COCKPIT)
  if (ctx.strip && page === 'calls') page = 'cockpit';
  // (a card window: only that card, filling the window)
  if (ui.card && TREES[page]) {
    const lf = findLeaf(TREES[page], ui.card);
    leaves.push({ id: ui.card, cols: (lf && lf.cols) || 4 });
    return { html: `<div class="pg cardwin">${leafHTML(ui.card, 'flex:1 1 0', false)}</div>`, leaves };
  }
  if (ctx.strip && page === 'social') {
    html = socialStrip(ctx, hidden, edit, leaves);
  } else if (ctx.strip && STRIP[page]) {
    html = stripHTML(page, ctx, hidden, edit, leaves);
  } else if (page === 'link') {
    leaves.push({ id: 'link' });
    html = `<div class="pg link">${leafHTML('link', '', false)}</div>`;
  } else if (TREES[page]) {
    const t = treeHTML(TREES[page], hidden, edit, leaves, true);
    html = `<div class="pg${edit ? ' edit' : ''}">${t || `<div class="empty">Every panel on this page is hidden: SHOW them again from the strip at the top.</div>`}</div>`;
  } else if (page === 'cockpit') {
    html = `<div class="pg">${treeHTML(cockpitTree(ctx.wide), hidden, false, leaves, true)}</div>`;
  } else if (page === 'social') {
    const right = ['beacons', ...(ctx.m.asks && ctx.m.asks.on ? ['asks'] : []), 'friends', 'crew', ...(ctx.m.say && ctx.m.say.on ? ['say'] : [])];
    leaves.push({ id: 'partybar' }, { id: 'squads' }, { id: 'stage' }, ...right.map(id => ({ id })));
    // (pack 17, to-do 8: CALLOUTS under the party map, with a server that has squad leads)
    const co = !!(ctx.m.callouts && ctx.m.callouts.on);
    if (co) leaves.push({ id: 'callouts' });
    const mid = co ? `<div class="br col" style="flex:1 1 0">${leafHTML('stage', 'flex:1 1 0', false)}${leafHTML('callouts', 'flex:0 0 auto', false)}</div>` : leafHTML('stage', 'flex:1 1 0', false);
    html = `<div class="pg"><div class="br col" style="flex:1 1 0">${leafHTML('partybar', `flex:0 0 ${rem(64)}`, false)}
      <div class="br row" style="flex:1 1 0">${leafHTML('squads', `flex:0 0 clamp(${rem(300)}, 20.5%, ${rem(360)})`, false)}${mid}
      <div class="rcol" style="flex:0 0 clamp(${rem(320)}, 22.5%, ${rem(380)})">${right.map(id => leafHTML(id, '', false, id === 'friends' ? 'grow' : '')).join('')}</div></div></div></div>`;
  } else if (page === 'ops') {
    // (pack 17, to-do 38: the 7-day list on the left, the picked op's card on the right)
    leaves.push({ id: 'ops' }, { id: 'opcard' });
    html = `<div class="pg"><div class="br row" style="flex:1 1 0">${leafHTML('ops', 'flex:1.08 1 0', false)}${leafHTML('opcard', 'flex:1 1 0', false)}</div></div>`;
  } else if (page === 'calls') {
    const t = B('col', [B('row', [L('calls'), L('keys-help', { fix: 436 })], { wt: 300, minH: 260 }), L('latest', { wt: 290 })]);
    html = `<div class="pg">${treeHTML(t, hidden, false, leaves, true)}</div>`;
  } else if (page === 'settings') {
    const groups = arr(ui.settings).filter(g => arr(g.tiles).length);
    groups.forEach(g => leaves.push({ id: 'set-' + g.id, group: g }));
    // (a group's width: 150 per tile + the 10 between tiles + its frame, so a group that can't fit moves to the next row
    //  instead of scrolling; to-do 40's GO BACK makes THIS APP 7 tiles)
    leaves.push({ id: 'latest' });
    html = `<div class="pg set"><div class="br col" style="flex:1 1 0"><div class="setg">${groups.map(g => leafHTML('set-' + g.id, `flex:${arr(g.tiles).length} 1 ${rem(arr(g.tiles).length * 160 + 16)};height:${rem(142)}`, false)).join('')}</div>
      ${leafHTML('latest', `flex:1 1 0;min-height:${rem(120)}`, false)}</div></div>`;
  } else {
    html = `<div class="pg"><div class="empty">Nothing to show here.</div></div>`;
  }
  // the CONTRACTS column (to-do 4b, owner 2026-12-08): open = a column at the right that the page makes room for;
  //  shut = a thin rail with the number of active contracts (press it to open; the column's > key shuts it)
  if (page !== 'settings' && page !== 'link') {
    if (ui.drawer) {
      leaves.push({ id: 'drawer' });
      html += `<div class="drw open">${leafHTML('drawer', 'flex:1 1 auto', false)}</div>`;
    } else {
      const ct = arr(ui.tabs).find(t => t.key === 'contracts');
      const n = (ct && ct.n) || arr(ctx.m.contracts && ctx.m.contracts.rows).filter(r => r.state === 'green').length;
      html += `<button class="drw rail${n ? ' has' : ''}"${act('page', 'contracts')}${tip('Open CONTRACTS')}>${CT_ICON}`
        + `<span class="rn">${n ? esc(String(n).padStart(2, '0')) : ''}</span><span class="rt">CONTRACTS</span></button>`;
    }
  }
  return { html, leaves };
}

// ---------------------------------------------------------------- one panel's HTML
function panelHTML(lf, ctx) {
  const { m, ui } = ctx;
  const id = lf.id;
  if (id === 'link') return linkHTML(ui.linkPage || {});
  if (/^mfd\d$/.test(id)) { const slot = +id.slice(3) - 1; const scr = mfdScreen(ui, slot); return P.frame(id, { state: 'green' }, gameMfd(slot, scr, m['scr-' + (scr === 'diag' ? 'power' : scr)], ui, { chips: m.bar && m.bar.chips }), { cls: 'gm', noHead: true }); }
  if (id === 'keys-help') return P.keys(id, ui.keys || {});
  if (lf.group) return P.setGroup(id, lf.group);
  if (id === 'sockeys') return socKeys(ctx);   // (the Xeneon SOCIAL's keys under the map)
  if (id === 'blades') return pageBlades(lf.page, ctx);   // (every other strip page's blades)
  if (id === 'speedfuel') return P.speedFuel(id, m.velocity || { title: 'VELOCITY', state: 'grey' }, m.fuelbar, m.flight);   // (the strip's FLIGHT: speed, boost, g-force and fuel on one card)
  const md = m[id === 'drawer' ? 'contracts' : id === 'opcard' ? 'ops' : id === 'partyinfo' ? 'partybar' : id === 'sqbars' ? 'squads' : id];
  if (!md && id === 'partybar') return P.frame(id, { state: 'grey' }, '<div class="pbar"><div class="who"><span class="sub">YOUR PARTY</span><b>WAITING FOR THE APP</b></div></div>', { noHead: true, cls: 'pbr' });
  if (!md) return P.frame(id, { title: nameOf(id), state: 'grey' }, '<div class="empty">Waiting for the app...</div>');
  switch (id) {
    case 'vitals': case 'flight': case 'you': case 'ship': case 'drive': case 'mfdbar':
      // (the big window's FLIGHT: G-FORCE is on the VELOCITY card, so not twice, unless VELOCITY is hidden)
      // (COCKPIT: G-FORCE is on its VELOCITY card too (the strip's speed card), and its ship row leaves out what the
      //  flight group shows big; that row is numbers, never dials)
      if (ctx.page === 'cockpit' && !ui.card && (id === 'flight' || id === 'ship')) {
        // (a reading the game doesn't send says so in one word, not three lines of the same sentence; on the strip
        //  VERTICAL SPEED is VERTICAL, as on the MFD row, so its name fits)
        const cg = arr(md.gauges).map(g => {
          const L = String(g.label || '').toUpperCase().trim(), none = g.value === null || g.value === undefined || String(g.value) === '' || String(g.value) === '—';
          if (id === 'ship' && none && (g.state || '') === 'grey') return { ...g, value: L === 'WHERE' ? 'WAITING' : 'NOT SENT', unit: '', sub: '', note: '' };
          if (ctx.strip && L === 'VERTICAL SPEED') return { ...g, label: 'VERTICAL', sub: '' };
          return g;
        });
        // (the ship row's colour from the tiles it shows: a red G-FORCE is on the speed card, not here)
        let cst = md.state;
        if (id === 'ship') {
          const sts = cg.filter(g => !SHIP_FLY.test(String(g.label || '').trim())).map(g => g.state || 'green');
          cst = sts.includes('red') ? 'red' : sts.includes('amber') ? 'amber' : sts.some(s => s !== 'grey') ? 'green' : 'grey';
        }
        return P.gauges(id, { ...md, gauges: cg, state: cst }, lf.cols, { bare: BARE.has(id), skip: id === 'flight' ? /^G-(FORCE|LOAD)$/i : SHIP_FLY, nodial: id === 'ship' });
      }
      return P.gauges(id, md, lf.cols, { bare: BARE.has(id), skip: id === 'flight' && !ctx.strip && ctx.page === 'ship' && !hiddenOf('ship', ui).has('velocity') && !ui.card ? /^G-(FORCE|LOAD)$/i : null });
    case 'fuelbar': return P.fuelDial(id, md);   // (owner 2026-12-09: a big % over a fat cell bar)
    case 'velocity': return P.velocity(id, md, m.flight);
    case 'vehicle': return P.vehicle(id, md);
    // (pack 21, owner 2026-12-08: every ship and vehicle control presses its key on MFD, FLIGHT and GROUND)
    case 'controls': return (ui.page === 'ship' || ui.page === 'ground') ? P.frame(id, { ...md, sub: '' }, gameRows(md.cells, ui.mfdctl || {}), { cls: 'cel' }) : P.cells(id, md);
    case 'power': return (ui.page === 'ship' || ui.page === 'ground') ? P.frame(id, { ...md, sub: '', right: '' }, gamePower(md, ui.mfdctl || {}), { cls: 'cel' }) : P.cells(id, md);
    case 'personal': return P.personal(id, md, ui);
    case 'events': return P.log(id, md);
    case 'person': return P.person(id, md, { ...ui, picUrl: ctx.picUrl });
    case 'status': return P.rowsPanel(id, md);
    case 'contracts': return P.list(id, md);
    case 'drawer': return P.list(id, md, { cls: 'drawer' }).replace('</header>', `<button class="btn sm shut"${act('page', 'contracts')}${tip('Close CONTRACTS')} style="margin-left:auto">&rsaquo;</button></header>`);
    case 'social': return P.social(id, md);
    case 'calls': return P.calls(id, md);
    case 'latest': return P.latest(id, md, ui);
    case 'partybar': return P.partybar(id, md, O.nextOp(md.nextOp, md.canJoin), ctx.strip ? 'top' : '');
    case 'partyinfo': return P.partybar(id, md, O.nextOp(md.nextOp, md.canJoin), 'info');   // (the Xeneon SOCIAL's left column)
    case 'sqbars': return P.sqBars(id, md);   // (the Xeneon SOCIAL's left column; NEXT OP is a key there since the third pass)
    case 'squads': return P.squads(id, md, selRef(ctx), ctx.strip ? { strip: true, leadName: (m.partybar || {}).leadName } : {});
    case 'stage': { const pb = m.partybar || {}; return P.stage(id, md, ui, ctx.strip ? O.nextOp(pb.nextOp, pb.canJoin) : ''); }   // (the Xeneon SOCIAL: NEXT OP on the map's heading line)
    case 'beacons': return P.beacons(id, md);
    case 'asks': return P.asks(id, md);
    case 'friends': return P.friends(id, md);
    case 'crew': return P.crew(id, md);
    case 'say': return P.say(id, md);
    case 'callouts': return O.callouts(id, md);
    case 'ops': return O.opsList(id, md, ctx.picUrl);     // (pack 25: our covers and posters on the ops)
    case 'opcard': return O.opCard(id, md, ctx.picUrl);
  }
  return P.frame(id, md, '');
}
const selRef = ctx => ctx.ui.selRef ?? (ctx.m.squads && ctx.m.squads.selRef) ?? (ctx.m.stage && ctx.m.stage.selRef) ?? '';
function linkHTML(lp) {
  // (linked: what the help call does now, and DONE)
  if (lp.done) {
    const done = `<h1>${esc(lp.title || 'LINKED!')}</h1><div class="state">${esc(lp.state || '')}</div><div class="btns">${btn(lp.back || 'Done', 'btn', 'BBack', { cls: 'main lg' })}</div>`;
    return P.frame('link', { state: 'green' }, done, { noHead: true, cls: 'done' });
  }
  const steps = lp.steps || ['In the Spacetoads Discord, type /link and press Enter. Toadcasso shows you a code that only you can see.',
    'Copy the code. It shows up below by itself (or type it in), then press Link.'];
  const body = `<h1>${esc(lp.title || 'LINK TO THE SPACETOADS DISCORD')}</h1><ol>${steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>
    <div class="cr"><div data-keep="linkcode"></div>${btn(lp.go || 'Link', 'btn', 'BDoLink', { cls: 'main lg', off: lp.busy, tip: 'Link this app to your Discord name' })}</div>
    <div class="state ${stc(lp.stateState || 'grey')}">${esc(lp.state || 'Waiting for your code...')}</div>
    ${lp.what ? `<div class="what">${esc(lp.what)}</div>` : ''}<div class="btns">${btn(lp.back || 'Back', 'btn', 'BBack', { cls: 'lg' })}</div>`;
  return P.frame('link', { state: 'green' }, body, { noHead: true });
}

// ---------------------------------------------------------------- kept elements: moved, never re-made (3D pictures, boxes being typed in)
const KEEP = new Map();
export function kept(name, make) { let e = KEEP.get(name); if (!e) { e = make(); KEEP.set(name, e); } return e; }
const HOLO = new Map();   // name -> { host, stage, ... }
function holo(name) {
  let h = HOLO.get(name);
  if (!h) {
    const host = document.createElement('div');
    host.className = 'holo';
    h = { name, host, stage: null };
    HOLO.set(name, h);
  }
  return h;
}

// ---------------------------------------------------------------- draw the page
let lastPage = '';
// a small clipboard (our own drawing) for the CONTRACTS rail
const CT_ICON = '<svg class="ri" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M9 4h6v3H9z"/><path d="M7 5.5H5v15h14v-15h-2"/><path d="M8.5 11h7M8.5 14.5h7M8.5 18h4"/></svg>';
export function renderPage(root, ctx) {
  const page = ctx.page;
  const sk = skeleton(page, ctx);
  setHTML(root, sk.html);
  for (const lf of sk.leaves) {
    const el = root.querySelector(`[data-leaf="${lf.id}"] > .lc`);
    if (!el) continue;
    const before = el.__h;
    setHTML(el, panelHTML(lf, ctx));
    if (el.__h !== before) attach(el, ctx);
    // (the Xeneon SOCIAL's PARTY card, opened by a ship pressed on the map: that member's row in sight)
    if (el.__h !== before && lf.id === 'squads' && ctx.strip) { const s = el.querySelector('.mrow.sel'); if (s) s.scrollIntoView({ block: 'nearest' }); }
  }
  // the 3D pictures: fed every time (they skip what didn't change)
  feedHolos(ctx);
  // (2026-12-09, owner: "THERE IS SOME ARTIFACTING OR JITTERING ON THE FLIGHT TAB HOLOGRAM": the ship card is drawn
  //  anew whenever its words change (about once a second), and its new heading label showed for a frame where the CSS
  //  puts it, ~50 px off, until the stage's next picture moved it under the pad. Now it is placed before the screen
  //  shows it.)
  for (const h of HOLO.values()) if (h.name === 'vehicle' && h.stage && h.stage.after && h.host.isConnected) h.stage.after();
  // (owner 2026-12-09: the flight numbers glide from what is on screen to the new reading)
  runTweens(root);
  if (page !== lastPage) { lastPage = page; root.scrollTop = 0; }
}
// after new HTML: put the kept parts back in their places
function attach(el, ctx) {
  for (const slot of el.querySelectorAll('[data-holo]')) {
    const h = holo(slot.dataset.holo);
    slot.appendChild(h.host);
    if (!h.stage) makeStage(h, ctx);
  }
  for (const slot of el.querySelectorAll('[data-keep]')) {
    const e = KEEP.get(slot.dataset.keep) || (ctx.makeKeep && ctx.makeKeep(slot.dataset.keep));
    if (e && e.sync) e.sync(slot.dataset);   // (item 61: a box that takes new text from the page, the group note)
    if (e) slot.replaceWith(e);
  }
}
function makeStage(h, ctx) {
  try {
    if (h.name === 'vehicle') h.stage = new ShipStage(h.host, { fps: 30, margin: 0.94, zoom: 0.9, el: 20 });
    else if (h.name === 'person') {
      // (to-do 3: a tap on a body part = its card; owner 2026-12-08: the mouse over a body part shows it too, with the
      //  kit on that part: hurt.js)
      h.card = new HurtCard(h.host);
      h.lastHurt = '';
      // (2026-12-09: a status card kept open stays alone: pointing at the figure doesn't put a body part's over it)
      h.stage = new FigureStage(h.host, { fps: 30, onPart: (part, e) => h.card.tap(part, e),
        onHover: (part, e) => { if (part && h.vit && h.vit.card.pinned) return; h.card.hover(part, e); } });
    }
    else if (h.name === 'party') {
      // (the Xeneon SOCIAL, third pass: a ship pressed there also opens PARTY's card, where that member's tools are)
      const onPick = ref => { if (document.body.classList.contains('xeneon') && O.LOCAL.socPop !== 'party') O.LOCAL.socPop = 'party'; ctx.send('sel', ref); };
      h.stage = new PartyStage(h.host, Object.assign({ fps: 30, onPick }, window.__partyOpts));
      h.tags = document.createElement('div');
      h.tags.className = 'tags';
      h.host.appendChild(h.tags);
      // (likewise a name tag pressed: before the page's own handler sends 'sel')
      h.tags.addEventListener('click', e => { if (document.body.classList.contains('xeneon') && e.target.closest && e.target.closest('.mtag')) O.LOCAL.socPop = 'party'; }, true);
      h.tagEls = new Map();
      h.labEls = new Map();
      // item 36: double-click / double-tap a ship (or its tag) = its crew card
      h.crew = new C.CrewCard(h.host);
      h.units = [];
      // (the seat table comes once; when it's here the tags are drawn again with their crew lines)
      track(C.loadSeats()).then(() => { if (h.stage && h.lastFeed) feedParty(h, h.lastFeed[0], h.lastFeed[1]); });
      track(C.loadStations()).then(() => { if (h.stage && h.lastFeed) feedParty(h, h.lastFeed[0], h.lastFeed[1]); });   // (item 76)
      C.onDouble(h.host, e => {
        if (!h.stage) return;
        const tg = e.target.closest && e.target.closest('.mtag');
        let ref;
        if (tg) { try { ref = JSON.parse(tg.dataset.arg || 'null'); } catch (x) { ref = undefined; } }
        else { const rc = h.stage.canvas.getBoundingClientRect(); ref = h.stage.pick(e.clientX - rc.left, e.clientY - rc.top); }
        const hit = h.units.find(x => x.u.members.some(m => m.ref === ref));
        if (hit) h.crew.open(hit.u, hit.squad);
      });
    }
  } catch (e) {
    // (no WebGL: the page still works, without its 3D pictures)
    console.error('3D picture failed: ' + (e && e.message));
    h.failed = true;
  }
}
// (how many 3D models are still loading: the app waits for none before it takes a picture)
let inFlight = 0;
const track = p => { inFlight++; return Promise.resolve(p).finally(() => { inFlight--; }); };
export const busyHolos = () => inFlight;
const want = new Map();   // model key -> asked the app for it (time)
function needModel(ctx, key) {
  const t = want.get(key) || 0;
  if (Date.now() - t < 60000) return;
  want.set(key, Date.now());
  ctx.send('model', key);
}
let arrivals = 0;   // (to-do 24: models come in -> the posed figure is made again with them)
export function modelArrived(key) { want.delete(key); arrivals++; for (const h of HOLO.values()) { h.poseOff = 0; if (h.stage) { h.stage.sig = ''; h.lastShip = ''; h.lastFig = ''; } } }
// (a 3D picture off the page for a while, or the whole screen hidden that long, is taken down: its memory and the
// graphics card's back. feedHolos makes it again when its page shows; its models are usually still loaded)
const REST_MS = 30000;
function restHolos() {
  const now = Date.now();
  for (const h of HOLO.values()) {
    if (!h.stage) continue;
    if (h.host.isConnected && !document.hidden) { h.offAt = 0; continue; }
    if (!h.offAt) { h.offAt = now; continue; }
    if (now - h.offAt < (window.__restMs || REST_MS)) continue;   // (__restMs: the tests' shorter wait)
    try { h.stage.dispose(); } catch (e) { console.error('3D picture: ' + (e && e.message)); }
    h.stage = null;
    h.offAt = 0;
    h.lastShip = '';
    h.lastFig = '';
    if (h.flat) { h.flat.remove(); h.flat = null; }
    if (h.tags) { h.tags.remove(); h.tags = null; h.tagEls = null; h.labEls = null; }
    if (h.crew) { h.crew.dispose(); h.crew = null; h.units = []; }
    if (h.vit) { h.vit.dispose(); h.vit = null; }
  }
}
setInterval(restHolos, 5000);
// (for the tests: which 3D pictures are up, how many models are loaded and shown; the pictures themselves)
window.__holos = () => Object.assign({ stages: [...HOLO.values()].filter(h => h.stage).map(h => h.name) }, modelsHeld());
window.__holoMap = HOLO;
function feedHolos(ctx) {
  const { m } = ctx;
  for (const h of HOLO.values()) {
    if (!h.host.isConnected) continue;
    if (!h.stage && !h.failed && !document.hidden) makeStage(h, ctx);
    if (!h.stage) continue;
    if (h.name === 'vehicle') feedShip(h, ctx, m.vehicle || {});
    else if (h.name === 'person') feedFigure(h, ctx, m.person || {});
    else if (h.name === 'party') feedParty(h, ctx, m.stage || {});
  }
}
function feedShip(h, ctx, v) {
  // (to-do 26: a destroyed ship, or the last one while the feed is gone, stays on the pad: holdShip)
  const key = v.on === false && !v.holdShip ? '' : (v.shipKey || '');
  const url = key ? ctx.modelUrl('ship', key) : null;
  const st = v.shipState || v.holoState || 'ok';
  // (item 26: the landing gear: retracted / deploying / deployed / retracting, '' = not known; the stage animates it)
  if (h.stage.setGear) h.stage.setGear(v.gear || '');
  // (item 76: the crew's seats on your ship, with who the party leader put where; the table comes once)
  if (h.stage.setSeats) {
    const s0 = h.stage;
    if (!h.spAsked) { h.spAsked = true; track(Promise.all([C.loadSeatSpots(), C.loadStations()])).then(() => { if (h.stage === s0) feedShip(h, ctx, v); }); }
    h.stage.setSeats(key ? C.seatDots(key, arr((ctx.m && ctx.m.stage || {}).members)) : []);
  }
  const sig = `${url}|${st}`;
  if (sig === h.lastShip) return;
  h.lastShip = sig;
  const s = h.stage;
  track(s.setShip(url, st)).then(ok => {
    if (h.stage !== s) return;   // (taken down while it loaded)
    if (!h.flat) { h.flat = document.createElement('img'); h.flat.className = 'flat'; h.flat.alt = ''; h.host.appendChild(h.flat); }
    const pic = !ok && v.shipPic && ctx.picUrl ? ctx.picUrl(v.shipPic) : '';
    h.flat.style.display = pic ? '' : 'none';
    if (pic && h.flat.getAttribute('src') !== pic) h.flat.src = pic;
    if (!ok && url && s.url === null) needModel(ctx, 'ship:' + key);
  });
}
function feedFigure(h, ctx, p) {
  // (a better model of a piece you wear is on the Spacetoads server: asked for while the figure is on screen;
  // meanwhile the app's best one here shows)
  for (const f of arr(p._fig)) if (f && f.want) needModel(ctx, 'item:' + f.want);
  // (to-do 24: your kit in the game's own stance, a Spacetoad's head, the helmet on the head or the hip, what's in
  // your hand; until its body file is here (or with an older app) the plain figure as before)
  const posed = ctx.posedFigure && Date.now() >= (h.poseOff || 0) ? ctx.posedFigure(p, arrivals) : '';
  const url = posed || ctx.modelUrl('pilot', '');
  const items = posed ? [] : (ctx.figureItems ? ctx.figureItems(p) : []);
  // (hologram status pull 2026-12-09: dead = the figure grey)
  const dead = p.fx === 'dead';
  const st = dead ? 'grey' : p.down ? 'red' : 'ok';
  const sig = `${url}|${items.map(i => i.url).join(',')}|${st}`;
  const s = h.stage;
  // (2026-12-09: only a new figure is loaded again; its colours, status and icons below follow every update)
  if (sig !== h.lastFig) {
    h.lastFig = sig;
    const plain = () => {
      const u = ctx.modelUrl('pilot', ''), it = ctx.figureItems ? ctx.figureItems(p) : [];
      h.lastFig = `${u}|${it.map(i => i.url).join(',')}|${st}`;
      return track(s.setFigure(u, it, st)).then(ok => { if (h.stage === s && !ok && s.sig === '') needModel(ctx, 'pilot'); });
    };
    if (!posed) { plain(); }
    else {
      // (no posable body here yet: the plain figure at once, and the posed one tried again in a minute or when a model
      // comes in; the app asks the Spacetoads server for what was missing)
      track(s.setFigure(url, items, st)).then(ok => { if (h.stage === s && !ok && h.lastFig === sig) { h.poseOff = Date.now() + 60000; plain(); } });
    }
  }
  // (to-do 3: each hurt part in its colour; the card, if open, follows. Dead: no hurt colours, all grey)
  s.setHurt(dead ? {} : hurtMap(p.injuries));
  const hk = `${JSON.stringify(p.injuries || [])}|${p.kitSig || ''}`;
  if (h.card && hk !== h.lastHurt) { h.lastHurt = hk; h.card.update(p.injuries, p._kit || null, ctx.picUrl); }
  // (hologram status pull 2026-12-09: the figure pulses when you're down or have no helmet where the air isn't safe;
  //  the game's own status icons beside it, each with its card: vitfx.js)
  if (s.setFx) s.setFx(p.fx || '');
  if (!h.vit) h.vit = new VitIcons(h.host, () => h.card);
  h.vit.update(p.vit);
}
function feedParty(h, ctx, sm) {
  h.lastFeed = [ctx, sm];
  const pl = sm.place || {};
  const keys = pl.keys || {};
  const sel = selRef(ctx);
  // the squads at the map's place: each one's members there, in the order of SQUADS
  const groups = new Map();
  for (const mb of arr(sm.members)) {
    if (mb.gone || !(mb.ref in keys) || keys[mb.ref] !== pl.key) continue;
    const g = mb.sq || '';
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(mb);
  }
  const order = [...groups.keys()].sort((a, b) => (a === '' ? 1 : 0) - (b === '' ? 1 : 0) || a.localeCompare(b));
  const seenT = new Set(), seenL = new Set();
  const units = [];   // (item 36: every ship on the map, for the crew card)
  const squads = order.map(g => {
    const ms = groups.get(g);
    const name = g ? `SQUAD ${g}` : 'NO SQUAD';
    const rank = { red: 4, amber: 3, cyan: 1, green: 1, ok: 1, grey: 0 };
    let st = 'grey';
    for (const mb of ms) if ((rank[mb.state] ?? 1) > (rank[st] ?? 0)) st = mb.state;
    let lab = h.labEls.get(name);
    if (!lab) {
      lab = document.createElement('div'); h.labEls.set(name, lab); h.tags.appendChild(lab);
      // (to-do 49: a squad's name pressed = that squad close up; the map glides back by itself, or WHOLE PARTY)
      lab.addEventListener('click', () => { const i = (h.sqNames || []).indexOf(name); if (h.stage && i >= 0 && h.stage.focusPad) h.stage.focusPad(i); });
    }
    lab.className = `sqlab ${stc(st)}`;
    lab.textContent = name;
    seenL.add(name);
    // item 36: toads whose apps say they sit in the same very ship = one ship (its pilot's) with one tag
    const members = C.crewUnits(ms).map(u => {
      const mb = u.lead;
      units.push({ u, squad: name });
      let el = h.tagEls.get(u.key);
      if (!el) { el = document.createElement('div'); h.tagEls.set(u.key, el); h.tags.appendChild(el); }
      // (to-do 26: a ship state from their helper gives the hologram its look and the tag its colour)
      const ss = mb.stale ? '' : (mb.shipState || '');
      // (pack 17: no news from them for 30 s = grey, tag and ship)
      const hs = mb.stale ? 'grey' : (mb.holoState || mb.state || 'green');
      const usel = u.members.some(m => m.ref === sel);
      const cls = `mtag ${stc(ss ? (mb.shipCol || hs) : hs)}${u.crew || C.crewLine(u) ? ' crew' : ''}${usel ? ' sel' : ''}`;
      if (el.className.replace(/\s*gone/, '') !== cls) el.className = cls;
      setHTML(el, u.crew ? C.crewTag(u) : C.soloTag(u, P.mapTag(mb)));
      el.dataset.act = 'sel';
      el.dataset.arg = JSON.stringify(mb.ref);
      el.title = u.crew ? u.members.map(m => m.line || m.name || '').join('\n') : (mb.line || '');
      seenT.add(u.key);
      const url = mb.shipKey ? ctx.modelUrl('ship', mb.shipKey) : null;
      // (item 26: their landing gear: up / down / lowering / raising, '' = not known)
      const gear = mb.stale ? '' : (mb.shipGear || '');
      // (to-do 75: their shield sides, whole per cents in the game's order; none while their news is old)
      const shields = mb.stale || !Array.isArray(mb.shields) ? [] : mb.shields.filter(x => typeof x === 'number' && x >= 0 && x <= 100);
      return { ref: mb.ref, key: mb.shipKey || '', url, state: ss || hs, gear, shields, el, you: u.members.some(m => m.you), sel: usel };
    });
    return { name, state: st, members, el: lab };
  });
  for (const [k, el] of h.tagEls) if (!seenT.has(k)) { el.remove(); h.tagEls.delete(k); }
  for (const [k, el] of h.labEls) if (!seenL.has(k)) { el.remove(); h.labEls.delete(k); }
  h.units = units;
  h.sqNames = squads.map(q => q.name);   // (to-do 49: the pads' order, for a squad name pressed)
  if (h.crew) { h.crew.setParty({ members: arr(sm.members), lead: !!sm.lead }); h.crew.update(units); }   // (item 76: the party, for the stations)
  const s = h.stage;
  track(s.setParty(squads)).then(miss => { if (h.stage !== s) return; for (const mm of arr(miss)) if (mm.key) needModel(ctx, 'ship:' + mm.key); });
}
// ---------------------------------------------------------------- after the browser laid the page out: fit what needs measuring
export function afterLayout(root, ctx) {
  const s = ctx.scale || 1;
  // gauge tiles: rows too short for their numbers -> fewer, longer rows (as the app's own Write-GaugeGrid)
  for (const g of root.querySelectorAll('.tiles[data-cols]')) {
    const n = +g.dataset.n, want0 = Math.min(+g.dataset.cols, n);
    if (!n) continue;
    const W = g.clientWidth / s, H = g.clientHeight / s, gap = 12;
    let cols = want0, rows = Math.ceil(n / cols);
    while (rows > 1) {
      const gh = (H - (rows - 1) * gap) / rows;
      if (gh >= 72) break;
      const c1 = Math.ceil(n / (rows - 1));
      if ((W - (c1 - 1) * gap) / c1 < 104) break;
      cols = c1; rows = Math.ceil(n / cols);
    }
    // (and tiles too narrow for their numbers -> more rows, while they stay tall enough)
    while (cols > 1 && (W - (cols - 1) * gap) / cols < 96) {
      const c1 = cols - 1, r1 = Math.ceil(n / c1);
      if ((H - (r1 - 1) * gap) / r1 < 60) break;
      cols = c1;
    }
    const v = String(cols);
    if (g.style.getPropertyValue('--cols') !== v) g.style.setProperty('--cols', v);
  }
  // power and controls: cells too narrow -> two rows
  for (const c of root.querySelectorAll('.cells[data-n]')) {
    const n = +c.dataset.n;
    const W = c.clientWidth / s;
    let per = n;
    if ((W - 24 - (n - 1) * 12) / n < 64 && n > 3) per = Math.ceil(n / 2);
    const v = String(per);
    if (c.style.getPropertyValue('--n') !== v) c.style.setProperty('--n', v);
    c.classList.toggle('two', per < n);
    // (and power cells too narrow for their names: the short names, as the bar at the bottom)
    c.classList.toggle('short', (W - 24 - (per - 1) * 12) / per < 84);
  }
  // every round dial on the page the same size (after the tile rows above are settled: they change the room)
  sameDials(root);
  // big words that must fit their box (ship name, the place on the map, tile words)
  for (const e of root.querySelectorAll('.fit, .tile .v.word b, .cw .w span')) fitText(e);
  // lists with more below than fits: their bottom edge fades (so a half-shown row reads as "scroll for more")
  for (const e of root.querySelectorAll(SCROLLERS)) {
    if (!e.__more) { e.__more = true; e.addEventListener('scroll', () => moreHint(e), { passive: true }); }
    moreHint(e);
  }
}
const SCROLLERS = '.pb.scroll, .pers .pb, .log .pb, .chr .pb, .lst .pb, .mfd .pb, .soc .pb, .sqd .list, .asks .pb, .frs .pb, .crw .pb, .bcn .pb, .ops .list, .opc .pb';
function moreHint(e) {
  const more = e.scrollHeight - e.scrollTop - e.clientHeight > 2;
  if (e.classList.contains('more') !== more) e.classList.toggle('more', more);
}
// owner 2026-12-09 ("make all the gauges the same size"): the room every dial has (its card's dial space, less the
// BOOST caption over its dial) gives the biggest size each could be (a dial box is 200 x var(--vb) drawing units);
// the page draws them all at the smallest of those (--du = page pixels a drawing unit, app.css .dial). A dial
// squeezed under DIAL_MIN tall (a cramped card) is left out of it: it keeps its own smaller size instead of
// pulling every other dial down with it. The dial space does not depend on the dial in it (container sizes), so
// setting --du never changes the room it was worked out from.
const DIAL_MIN = 4;   // rem
function sameDials(root) {
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  let du = Infinity;
  for (const d of root.querySelectorAll('.dial:not(.big)')) {   // (.big: the strip FLIGHT's speedometer, bigger on purpose)
    const w = d.parentElement;
    if (!w || !w.clientWidth || !w.clientHeight) continue;
    let h = w.clientHeight;
    for (const c of w.children) if (c !== d) h -= c.offsetHeight;
    const vb = parseFloat(d.style.getPropertyValue('--vb')) || 150;
    const k = Math.min(h / vb, w.clientWidth / 200);
    if (k * vb >= DIAL_MIN * rem && k < du) du = k;
  }
  const v = Number.isFinite(du) ? (Math.floor(du * 1000) / 1000) + 'px' : '';
  if (root.style.getPropertyValue('--du') !== v) { if (v) root.style.setProperty('--du', v); else root.style.removeProperty('--du'); }
}
function fitText(e) {
  e.style.fontSize = '';
  const box = e.clientWidth;
  if (!box) return;
  let k = 1;
  const base = parseFloat(getComputedStyle(e).fontSize);
  for (let i = 0; i < 8 && e.scrollWidth > box + 1 && k > 0.45; i++) { k *= Math.max(0.45, Math.min(0.95, box / e.scrollWidth)); e.style.fontSize = (base * k).toFixed(2) + 'px'; }
}
export { HOLO };
