// Toad Uplink, item 36 (to-do 18): toads in ONE ship show as one ship with its crew on the party map, a line under
// the names says how many are aboard and how many gun seats are open, and a double-click (or double-tap) on a ship
// opens its crew card. Our own code. Rules (the owner's picks, 2026-12-08):
//  - merged only when their apps send the SAME ship ref (made from the game's own number for that very ship +
//    the party code); a guess ("same ship type, same place") never merges;
//  - seats come from the game's own files (crew-seats.json, made by make_crew_seats.py from LIVE 4.10);
//  - a gun seat = a seat that fires guns or missiles and isn't the pilot's; tractor, mining and salvage = crew;
//  - only toads with Toad Uplink are known: an OPEN seat may hold someone else (the card says so).
import { esc, chip, thin, act } from './util.js';
import { pctState } from './panels.js';

const SEP = ' \u00b7 ';
let table = null, asked = null;
// the seat table (once; until it's here the map shows the ships without the crew line)
export function loadSeats() {
  if (!asked) asked = fetch(new URL('./crew-seats.json', import.meta.url)).then(r => r.json())
    .then(j => { table = (j && j.ships) || {}; return table; })
    .catch(e => { console.error('crew seats: ' + (e && e.message)); asked = null; return null; });
  return asked;
}
export const seatsReady = () => !!table;

// item 76: crew stations (the jobs aboard: pilot, turrets, engineer, medic, marines, wing pilots...), one list per
// ship from stations.json; the party leader seats party members on them from the crew card, everyone sees it, and
// the member gets a pop-up in their game. A station = '<ship key>:<CODE>' (the ship key = the game's ship code,
// small letters, as shipKey). Rows: [code, name, job, critical 1/0, how many, what it does, view, x, y].
let stTable = null, stAsked = null;
export function loadStations() {
  if (!stAsked) stAsked = fetch(new URL('./stations.json', import.meta.url)).then(r => r.json())
    .then(j => { stTable = (j && j.ships) || {}; return stTable; })
    .catch(e => { console.error('crew stations: ' + (e && e.message)); stAsked = null; return null; });
  return stAsked;
}
export const shipStations = key => (stTable && key && stTable[key]) || null;
const JOB = { pilot: 'PILOT', copilot: 'CO-PILOT', gunner: 'GUNNER', engineer: 'ENGINEER', specialist: 'SPECIALIST', crew: 'CREW',
  marine: 'MARINE', medic: 'MEDIC', captain: 'CAPTAIN', wing: 'WING PILOT', sensors: 'SENSORS', comms: 'COMMS', missiles: 'MISSILES',
  torpedoes: 'TORPEDOES' };
export const jobWord = j => JOB[j] || 'CREW';
// who the leader put on each station of this ship: [{ st, code, name, job, crit, max, what, view, x, y, who: [members] }]
export function stationRows(key, members) {
  const e = shipStations(key);
  if (!e) return [];
  return e.s.map(r => {
    const st = key + ':' + r[0];
    return { st, code: r[0], name: r[1], job: r[2], crit: !!r[3], max: r[4] || 1, what: r[5] || '', view: r[6], x: r[7], y: r[8],
      who: (members || []).filter(m => m.station === st) };
  });
}
// what a station is called, for notes and the pop-up ('' = not in the list): "LEFT TURRET · CARRACK"
export function stationSay(st) {
  const i = String(st || '').indexOf(':');
  if (i < 0) return '';
  const e = shipStations(st.slice(0, i));
  const r = e && e.s.find(x => x[0] === st.slice(i + 1));
  return r ? (r[1] + SEP + e.n).toUpperCase() : '';
}
// item 76: where each seat sits (seat-spots.json, from the game's own ship files: metres in the frame of the ship's
// model file), for the rings on your ship's hologram. Per ship key (small letters): [label, gun 1/0, x, y, z] rows
let spTable = null, spAsked = null;
export function loadSeatSpots() {
  if (!spAsked) spAsked = fetch(new URL('./seat-spots.json', import.meta.url)).then(r => r.json())
    .then(j => { spTable = (j && j.ships) || {}; return spTable; })
    .catch(e => { console.error('seat spots: ' + (e && e.message)); spAsked = null; return null; });
  return spAsked;
}
// the rings for your ship: every seat, with the names of who the leader put there ([{ p, names, me }]). A station
// (the leader's plan) goes to the seat of its kind: PILOT to the pilot's seat, CO-PILOT to a co-pilot's, a turret
// or gunner station to the gun seat whose words match best (LEFT, RIGHT, TOP, BOTTOM, REAR, FRONT, REMOTE); a job
// that has no seat of its own in the game (engineer, medic, marines, crew...) gets no ring: the crew card lists it
const SIDES = ['LEFT', 'RIGHT', 'TOP', 'BOTTOM', 'REAR', 'FRONT', 'REMOTE'];
const SEAT_OF_JOB = { engineer: /ENGINEER/, medic: /MED/, sensors: /SCAN|RADAR|SENSOR/, comms: /COMM/, captain: /CAPTAIN|BRIDGE/ };
function seatFor(row, seats, used) {
  const free = seats.map((s, i) => i).filter(i => !used.has(i)), L = i => seats[i].label;
  const one = re => { const i = free.find(k => re.test(L(k))); return i === undefined ? -1 : i; };
  if (row.job === 'pilot') return one(/^PILOT$/);
  if (row.job === 'copilot') return one(/CO-?PILOT/);
  if (row.job === 'gunner' || row.job === 'missiles' || row.job === 'torpedoes') {
    const words = new Set(String(row.name).split(/[^A-Z]+/));
    let best = -1, bs = -Infinity;
    for (const i of free) {
      if (!seats[i].gun || !/TURRET|GUN/.test(L(i))) continue;
      let sc = 0;
      for (const w of SIDES) { const a = words.has(w), b = L(i).includes(w); if (a && b) sc += 2; else if (a !== b && w !== 'REMOTE') sc -= 1; }
      if (sc > bs) { bs = sc; best = i; }
    }
    return best;
  }
  return SEAT_OF_JOB[row.job] ? one(SEAT_OF_JOB[row.job]) : -1;
}
export function seatDots(key, members) {
  const sp = spTable && key && spTable[key];
  if (!Array.isArray(sp)) return [];
  const seats = sp.map(r => ({ label: String(r[0] || ''), gun: !!r[1], p: r.slice(2, 5), names: [], me: false }));
  const used = new Set();
  for (const row of stationRows(key, members)) {
    if (!row.who.length) continue;
    const i = seatFor(row, seats, used);
    if (i < 0) continue;
    used.add(i);
    for (const m of row.who) { seats[i].names.push(m.you ? 'YOU' : first(m.name)); if (m.you) seats[i].me = true; }
  }
  return seats.map(s => ({ p: s.p, names: s.names, me: s.me }));
}
const shipSeats = vcls => (table && vcls && table[vcls]) || null;
// (a clan tag in front is skipped: [CNT] Jay -> JAY; a name that is only a tag keeps the tag's letters)
const firstWord = s => { const t = String(s || '').trim(), r = t.replace(/^(?:[\[({<][^\])}>]*[\])}>]\s*)+/, ''); return (r || t.replace(/[^\w-]+/g, ' ').trim()).split(/\s+/)[0]; };
const first = n => firstWord(n).toUpperCase();

// the members of one squad at the map's place -> units: one per ship (2+ toads with the same ship ref and the same
// ship) or one per toad as before. In a unit the pilot comes first, then the seats in the ship's own order.
export function crewUnits(ms) {
  const byRef = new Map();
  for (const mb of ms) {
    if (!mb.shipRef || !mb.shipKey || mb.stale) continue;
    const k = mb.shipRef + '|' + mb.shipKey;
    if (!byRef.has(k)) byRef.set(k, []);
    byRef.get(k).push(mb);
  }
  const done = new Set(), units = [];
  for (const mb of ms) {
    if (done.has(mb)) continue;
    const k = mb.shipRef && mb.shipKey && !mb.stale ? mb.shipRef + '|' + mb.shipKey : '';
    const all = k && byRef.get(k).length > 1 ? byRef.get(k) : [mb];
    for (const x of all) done.add(x);
    units.push(unitOf(all));
  }
  return units;
}
function seatOrder(mb, e) {
  if (mb.move === 'seat' && /pilot/i.test(mb.seat || '') && !/co_?pilot/i.test(mb.seat || '')) return -1;
  if (!e) return 99;
  const i = e.s.findIndex(r => r[0] === mb.seat);
  return i < 0 ? 98 : i;
}
function unitOf(all) {
  const e = shipSeats(all[0].vcls);
  const ms = all.slice().sort((a, b) => seatOrder(a, e) - seatOrder(b, e));
  const lead = ms[0];
  return { key: all.length > 1 ? 'crew:' + lead.shipRef : lead.ref, crew: all.length > 1, members: ms, lead, seats: e };
}

// who sits where: each seat row of the ship with the toad in it (a seat class the ship has twice takes them in
// order); toads whose seat isn't in the list come after, as their own rows
export function seatRows(u) {
  const e = u.seats;
  const left = u.members.filter(m => m.move === 'seat');
  const rows = [];
  if (e) {
    for (const r of e.s) {
      const i = left.findIndex(m => m.seat === r[0]);
      const who = i >= 0 ? left.splice(i, 1)[0] : null;
      rows.push({ label: r[1], small: r[2], gun: !!r[3], who });
    }
  }
  for (const m of left) {
    const job = m.mv && m.mv.split(SEP)[1] || 'SEAT';
    rows.push({ label: job, small: '', gun: /GUNNER/.test(job), who: m });
  }
  return rows;
}
// the counts for the line + the card: aboard, seats, gun seats, gun seats open ('' = not known)
export function crewCounts(u) {
  const rows = seatRows(u), e = u.seats;
  const aboard = u.members.length;
  if (!e) return { aboard, seats: '', guns: '', open: '' };
  const guns = rows.filter(r => r.gun && rows.indexOf(r) < e.s.length).length;
  const open = rows.filter((r, i) => r.gun && i < e.s.length && !r.who).length;
  return { aboard, seats: e.n, guns, open };
}
// the line under the names ('' = no line: a one-seat ship, or a lone toad in a ship with no gun seats)
// (a lone toad: only "N GUN SEATS OPEN", and only when there are; the map stays clean)
export function crewLine(u) {
  const c = crewCounts(u);
  const open = c.open ? `<em>${c.open} GUN SEAT${c.open > 1 ? 'S' : ''} OPEN</em>` : '';
  if (!u.crew) return c.seats !== '' && c.seats > 1 ? open : '';
  if (c.seats === '' || c.seats < 2) return `CREW ${c.aboard}`;
  let s = `CREW ${c.aboard}/${c.seats}`;
  if (c.guns) s += SEP + (open || 'GUN SEATS FULL');
  return s;
}

// a crew ship's tag: the names (the star for a squad lead), the worst tag (DOWN / HELP / a ship state), the crew
// line, the lowest health aboard + the ship's fuel
export function crewTag(u, tagOf) {
  const ms = u.members;
  const names = ms.length > 3 ? ms.slice(0, 2).map(m => first(m.name)).join(' + ') + ` +${ms.length - 2}` : ms.map(m => first(m.name)).join(' + ');
  const rank = { red: 3, amber: 2 };
  let tg = null;
  for (const m of ms) if (m.tag && (!tg || (rank[m.tagState] || 1) > (rank[tg.tagState] || 1))) tg = m;
  const tags = tg ? chip(tg.tag, tg.tagState || 'amber', tg.tagState === 'red') : ms.some(m => m.you) ? chip('YOU', 'green') : '';
  const lead = ms.some(m => m.lead) ? '<span class="star">&#9733;</span>' : '';
  const tn = `<div class="tn">${lead}<span>${esc(names)}</span>${tags}</div>`;
  const line = crewLine(u);
  let hp = 101;
  for (const m of ms) { const v = Number(m.hp ?? -1); if (v >= 0 && v < hp) hp = v; }
  if (hp > 100) hp = -1;
  const fu = Number(u.lead.b2k === 'FUEL' ? u.lead.b2 : u.lead.fu ?? -1);
  return tn + (line ? `<div class="tm cl">${line}</div>` : '')
    + `<div class="tb lb"><div><i>HP</i>${thin(hp < 0 ? 0 : hp / 100, pctState(hp, 30, 60))}</div><div><i>FUEL</i>${thin(fu < 0 ? 0 : fu / 100, pctState(fu, 15, 30))}</div></div>`;
}
// a lone toad's tag: as before (panels.js mapTag), with the crew line under the names when their ship has gun seats
export function soloTag(u, html) {
  const line = crewLine(u);
  if (!line) return html;
  const i = html.indexOf('</div>');   // (the end of the names row: it holds spans only)
  return i < 0 ? html : html.slice(0, i + 6) + `<div class="tm cl">${line}</div>` + html.slice(i + 6);
}

// ---------------------------------------------------------------- the crew card (double-click / double-tap a ship)
export class CrewCard {
  constructor(host) {
    this.host = host;
    this.key = '';
    this.el = document.createElement('div');
    this.el.className = 'crewcard';
    this.el.hidden = true;
    host.appendChild(this.el);
    this.el.addEventListener('pointerdown', e => e.stopPropagation());
    this.el.addEventListener('pointerup', e => {
      e.stopPropagation();
      if (e.target.closest('.x')) { this.close(); return; }
      // (item 76: the two tabs; a station pressed by the party leader = who to put there, pressed again = closed;
      //  a name in that list is a data-act press the app sends, then the list closes with the next feed)
      const tb = e.target.closest('[data-tab]');
      if (tb) { this.tab = tb.dataset.tab; this.pick = ''; this.redraw(); return; }
      if (e.target.closest('[data-act="station"]')) { this.pick = ''; return; }
      const sr = e.target.closest('.strow[data-st]');
      if (sr && this.party && this.party.lead) { this.pick = this.pick === sr.dataset.st ? '' : sr.dataset.st; this.redraw(); }
    });
    this.tab = '';
    this.pick = '';
    this.party = null;
    this.onKey = e => { if (e.key === 'Escape' && !this.el.hidden) this.close(); };
    document.addEventListener('keydown', this.onKey);
  }
  // (2026-12-09, the XENEON EDGE strip: the map there is too short for the card, so it opens over the left column and
  //  the map instead, as the SOCIAL keys' panels do: xeneon.css)
  place() {
    const row = document.body.classList.contains('xeneon') && this.host.closest ? this.host.closest('.xs-row') : null;
    const par = row || this.host;
    if (this.el.parentNode !== par) par.appendChild(this.el);
  }
  open(u, squad) { this.key = u.key; this.tab = ''; this.pick = ''; this.draw(u, squad); this.place(); this.el.hidden = false; }
  close() { this.key = ''; this.pick = ''; this.el.hidden = true; }
  // (item 76: the whole party, for the stations: { members, lead } from SOCIAL; set before each update)
  setParty(p) { this.party = p; }
  redraw() { if (this.last) this.draw(this.last[0], this.last[1]); }
  // each feed: the open card follows its ship (a toad who left it drops off; the ship gone = the card closes)
  update(units) {
    if (!this.key) return;
    const u = units.find(x => x.u.key === this.key || x.u.members.some(m => 'crew:' + m.shipRef === this.key || m.ref === this.key));
    if (!u) { this.close(); return; }
    this.key = u.u.key;
    this.draw(u.u, u.squad);
    this.place();
  }
  draw(u, squad) {
    this.last = [u, squad];
    const L = u.lead;
    const ship = String(L.ship || L.vcls || 'SHIP').toUpperCase();
    // (item 76: STATIONS = the leader's plan, SEATS NOW = who sits where in the game; a ship with no station list
    //  shows SEATS NOW only)
    const sts = stationRows(L.shipKey || '', (this.party && this.party.members) || []);
    const tab = sts.length ? (this.tab || 'st') : 'seats';
    const old = this.el.querySelector('.rows'), keep = old && this.drawnTab === tab ? old.scrollTop : 0;
    const tabs = sts.length ? `<div class="tabs"><button type="button" data-tab="st" class="${tab === 'st' ? 'on' : ''}">STATIONS</button>`
      + `<button type="button" data-tab="seats" class="${tab === 'seats' ? 'on' : ''}">SEATS NOW</button></div>` : '';
    const inner = tab === 'st' ? this.stationsHtml(u, sts) : this.seatsHtml(u);
    this.el.innerHTML = `<button class="x" type="button" aria-label="Close">&#10005;</button><h2>${esc(ship)}</h2>`
      + `<div class="sub">${esc(squad || '')}${squad ? SEP : ''}CREW CARD</div>${tabs}${inner}`;
    this.drawnTab = tab;
    const rw = this.el.querySelector('.rows');
    if (rw && keep) rw.scrollTop = keep;
  }
  // item 76: the STATIONS tab. Each station: its code, name, job (and CRITICAL), who the leader put there (ABOARD =
  // they're in this very ship now); the leader presses one for the party's names (a name on it = TAKE OFF)
  stationsHtml(u, sts) {
    const pa = this.party || {}, lead = !!pa.lead, aboard = new Set(u.members.map(m => m.ref));
    const filled = sts.filter(r => r.who.length).length, me = sts.find(r => r.who.some(m => m.you));
    const sum = `<div>STATIONS FILLED<strong>${filled} OF ${sts.length}</strong></div>`
      + `<div>YOUR STATION<strong>${me ? esc(me.code) : 'NONE'}</strong></div>`;
    const people = (pa.members || []).filter(m => !m.gone && m.ref);
    const body = sts.map(r => {
      const who = r.who.length ? r.who.map(m => `<span class="${aboard.has(m.ref) ? 'in' : ''}">${esc(String(m.name || '').trim())}${aboard.has(m.ref) ? '<i>ABOARD</i>' : ''}</span>`).join('')
        : '<span class="open">OPEN</span>';
      const small = jobWord(r.job) + (r.max > 1 ? `${SEP}${r.who.length}/${r.max}` : '') + (r.crit ? `${SEP}CRITICAL` : '');
      let h = `<div class="strow${r.crit ? ' crit' : ''}${lead ? ' can' : ''}${this.pick === r.st ? ' open' : ''}" data-st="${esc(r.st)}">`
        + `<div class="cd">${esc(r.code)}</div><div class="what">${esc(r.name)}<small>${esc(small)}</small></div><div class="who">${who}</div></div>`;
      if (lead && this.pick === r.st) {
        const say = (r.name + SEP + (shipStations(r.st.split(':')[0]) || {}).n).toUpperCase();
        const ks = people.map(m => {
          const on = m.station === r.st;
          return `<button type="button" class="k${on ? ' on' : ''}"${act('station', { ref: m.ref, st: on ? '' : r.st, say: on ? '' : say })}>`
            + `${esc(String(m.name || '').trim())}${on ? ' &#10005;' : ''}</button>`;
        }).join('');
        h += `<div class="stpick">${r.what ? `<div class="hint">${esc(r.what)}</div>` : ''}<div class="hint">PUT ON ${esc(r.code)}${r.who.length ? ' (&#10005; = TAKE OFF)' : ''}:</div><div class="ks">${ks}</div></div>`;
      }
      return h;
    }).join('');
    const note = lead ? 'Tap a station to put someone from the party on it. They get a pop-up in their game.'
      : 'The party leader sets the stations. Yours pops up in your game.';
    return `<div class="sum">${sum}</div><div class="rows">${body}</div><div class="note">${note}</div>`;
  }
  seatsHtml(u) {
    const c = crewCounts(u), rows = seatRows(u);
    const sum = c.seats === ''
      ? `<div>TOADS ABOARD<strong>${c.aboard}</strong></div>`
      : `<div>TOADS ABOARD<strong>${c.aboard} OF ${c.seats}</strong></div>`
        + (c.guns ? `<div>GUN SEATS OPEN<strong>${c.open} OF ${c.guns}</strong></div>` : `<div>GUN SEATS<strong>NONE</strong></div>`);
    const body = rows.map(r => `<div class="row${r.gun ? ' gun' : ''}"><div class="ic"></div>`
      + `<div class="what">${esc(r.label)}${r.small ? `<small>${esc(r.small)}</small>` : ''}</div>`
      + (r.who ? `<div class="who">${esc(String(r.who.name || '').trim())}</div>` : '<div class="who open">OPEN</div>') + '</div>').join('');
    const note = (u.seats
      ? 'OPEN = no toad sits there. Players without Toad Uplink can\'t be seen, so one may be in an open seat.<br>Seats from the game\'s own files (LIVE 4.10). Escape-pod beds not counted.'
      : 'This ship\'s seats aren\'t in the list yet: only the toads aboard are shown.')
      + (u.crew ? '' : '<br>One toad aboard: another toad shows here once their app says they\'re in this very ship.');
    return `<div class="sum">${sum}</div><div class="rows">${body}</div><div class="note">${note}</div>`;
  }
  dispose() { document.removeEventListener('keydown', this.onKey); this.el.remove(); }
}

// a double-click or double-tap on the map (a ship or its tag): two presses within 0.35 s, close together
export function onDouble(host, cb) {
  let last = null;
  host.addEventListener('pointerup', e => {
    if (e.target.closest && e.target.closest('.crewcard')) return;
    const t = performance.now();
    if (last && t - last.t < 350 && Math.hypot(e.clientX - last.x, e.clientY - last.y) < 24) { last = null; cb(e); return; }
    last = { t, x: e.clientX, y: e.clientY };
  });
}
export const _test = { units: crewUnits, rows: seatRows, counts: crewCounts, line: crewLine, setTable: t => { table = t; asked = Promise.resolve(t); } };
