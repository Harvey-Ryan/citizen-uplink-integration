// Toad Uplink: SONG REQUESTS in the RADIO panel (to-do 46, 2026-12-08). Our own code.
// REQUEST A SONG calls the station's DJ. The DJ answers ON AIR, by your app name (clan tag left out): the song plays
// next, or the DJ goes looking for the record (and shouts you out when it plays), or tells you it belongs on another
// station. Nothing is played or downloaded on this PC: the page only sends words to the app, which asks the
// Spacetoads server (toadlink.ps1 -RadioReq). What comes back sits in the app's ui.radioreq:
//   {on, why, name, busy, demo, search: {q, songs: [{id, artist, title, year, fits, rock}]}, calls: [...], sent, err}
// The page sends ('radioreq', {w: 'search', q}) / {w: 'call', station, artist, title, pick} / {w: 'calls'}.
import { esc, arr } from './util.js';

const MAX = 120;                 // characters per box (the server takes no more)
const PER_HOUR = 3;
// the stations whose DJs take calls (= the app's $RadioReqStations in toad-uplink.ps1: keep the two the same)
const REQ_STATIONS = new Set(['rockblock', 'hophop', 'steelhorse', 'neonswamp', 'lofi', 'top20']);
const Q = { open: false, artist: '', title: '', pick: null, q: '', sentQ: '', timer: 0, poll: 0, lastCalls: 0, seenSent: '', sentAt: 0, calling: 0, err: '', seenErr: '' };
let S = null, send = () => {}, redraw = () => {}, isOpen = () => false;

const rr = () => (S && S.ui && S.ui.radioreq) || null;
// the page's own asks (search, your calls) wait while COCKPIT LOCK is on: send() would show the lock's note
const ask = x => { if (S && S.ui && S.ui.locked) return; send('radioreq', x); };
const norm = s => String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/[‘’'`]/g, '').replace(/\s*[([].*?[)\]]/g, '').replace(/[^a-z0-9]+/g, ' ').trim().replace(/^the /, '');
// the name the DJ says: a clan tag in front ([STD], (ABC), <X>) is left out, as the DJs' worker does
const sayName = n => String(n || '').replace(/^\s*[[(<{][^\])>}]{1,12}[\])>}]\s*/, '').trim();

const STATE = {   // the worker's states -> [colour, label]
  'new': ['grey', 'ON THE LINE'], 'plays next': ['ok', 'PLAYS NEXT'], 'looking': ['amber', 'LOOKING FOR THE RECORD'],
  'wrong station': ['amber', 'WRONG STATION'], 'played': ['grey', 'PLAYED'], 'counted': ['ok', 'VOTE COUNTED'],
  'no station': ['grey', 'NO STATION PLAYS IT'], 'set list locked': ['grey', "LOU'S LIST IS LOCKED"],
  'not found': ['grey', 'RECORD NOT FOUND'], 'missed': ['grey', 'MISSED (STATION WAS OFF)'], 'refused': ['amber', 'TURNED AWAY'],
};
const ACTIVE = new Set(['new', 'plays next', 'looking']);
const hhmm = ms => { try { return new Date(ms).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); } catch { return ''; } };

const CALL_WAIT = 40000;   // ms the key says CALLING... before the form says no answer came
const calling = () => !!(Q.calling && Date.now() - Q.calling < CALL_WAIT) || !!(rr() && rr().busy === 'call');
function callsLeft() {
  const hour = Date.now() - 3600000;
  const n = arr(rr() && rr().calls).filter(c => Number(c.ts) > hour).length;
  return Math.max(0, PER_HOUR - n);
}

// ---------------------------------------------------------------- drawing
function tag(song, st) {
  const fits = arr(song.fits).map(String);
  if (st.id === 'top20') return ['mint', 'COUNTS AS A VOTE', ''];
  if (fits.includes(st.id)) return ['mint', 'ON THIS STATION', ''];
  if (song.rock && st.id === 'rockblock') return ['grey', "NOT ON LOU'S LIST", "The Rock Block's set list is locked"];
  if (fits.length) return ['amber', 'WRONG STATION', ''];
  if (song.rock) return ['grey', "LOU'S KIND OF SONG", "Rock: Lou's Rock Block, and its set list is locked"];
  return ['amber', 'THE DJ DECIDES', ''];
}
// (2026-12-09 night, the owner: "when I click it to select it, it then goes to the screen where it's yellow and I can't
//  call it in": a pick rewrote the boxes AND the query the list belonged to, so the list vanished and only the amber
//  "as you typed it" row stayed. Now a pick keeps the list (Q.sentQ stays the search's own words), the picked song turns
//  green with PICKED, and CALL IT IN names the song it will send.)
function hitsHTML(st) {
  const r = rr();
  const want = (Q.artist + ' ' + Q.title).trim();
  if (!want) return '';
  const songs = r && r.search && r.search.q === Q.sentQ ? arr(r.search.songs).slice(0, 4) : [];
  const exact = Q.pick !== null || songs.some(s => norm(s.title) === norm(Q.title) && (!Q.artist || norm(s.artist).includes(norm(Q.artist)) || norm(Q.artist).includes(norm(s.artist))));
  const rows = songs.map(s => {
    const sel = Q.pick === s.id;
    const [c, label, why] = sel ? ['mint', '✓ PICKED', ''] : tag(s, st);
    return `<button class="hit${sel ? ' sel' : ''}${Q.pick !== null && !sel ? ' dim' : ''}" data-radio="reqpick" data-id="${esc(s.id)}" title="${esc(why || 'Pick this song')}"><span class="nm"><b>${esc(s.title)}</b> · ${esc(s.artist)}${s.year ? ' · ' + esc(s.year) : ''}</span><span class="tag" style="--c:var(--${c})">${esc(label)}</span></button>`;
  });
  if (Q.title.trim() && !exact) {   // (nothing in our crates matches what you typed: the DJ goes looking for it)
    const label = st.id === 'top20' ? 'COUNTS AS A VOTE' : 'THE DJ LOOKS FOR IT';
    rows.push(`<div class="hit typed"><span class="nm"><b>${esc(Q.title.trim())}</b>${Q.artist.trim() ? ' · ' + esc(Q.artist.trim()) : ''} · as you typed it</span><span class="tag" style="--c:var(--amber)">${label}</span></div>`);
  }
  const busy = r && r.busy === 'search' ? '<div class="hit wait">Looking through the record crates...</div>' : '';
  const cap = songs.length ? `<i class="cap">${Q.pick !== null ? 'YOUR SONG (TAP ANOTHER TO CHANGE)' : 'TAP YOUR SONG'}</i>` : '';
  return rows.length || busy ? `${cap}<div class="hits">${busy}${rows.join('')}</div>` : '';
}
// the words on the CALL key: the song it sends
function callLabel(top) {
  const t = Q.title.trim();
  const verb = top ? 'VOTE FOR' : 'CALL IN';
  return t ? `&#9742; ${verb} <b>${esc(t.length > 34 ? t.slice(0, 33) + '…' : t)}</b>` : `&#9742; ${top ? 'CALL IN YOUR VOTE' : 'CALL IT IN'}`;
}
function formHTML(st) {
  const r = rr();
  const dj = st.host || 'The DJ';
  const name = sayName(r && r.name);
  const left = callsLeft();
  const top = st.id === 'top20';
  const say = top
    ? `${esc(dj)} counts it as a vote for next week's Swamp Top 20 and reads it on air${name ? ' as <b>' + esc(name) + '</b>' : ''}.`
    : `${esc(dj)} answers on air${name ? ' and says <b>' + esc(name) + '</b>' : ''}. A song we don't have yet: the DJ goes looking and shouts you out when it plays.`;
  const sending = calling();
  const can = Q.title.trim() && left > 0 && !sending;
  const err = Q.err ? `<div class="err">&#9888; ${esc(Q.err)}</div>` : '';
  return `<div class="rq">
 <div class="hd"><b>&#9742; ${top ? 'Vote on ' : 'Call '}${esc(st.name)}</b><span class="${left ? '' : 'none'}">${left ? `${left} OF ${PER_HOUR} CALLS LEFT` : 'NO CALLS LEFT THIS HOUR'}</span></div>
 <div class="boxes"><label class="row"><i>ARTIST</i><input class="in" data-req="artist" maxlength="${MAX}" autocomplete="off" spellcheck="false" value="${esc(Q.artist)}" placeholder="Who sings it"></label>
 <label class="row"><i>SONG</i><input class="in" data-req="title" maxlength="${MAX}" autocomplete="off" spellcheck="false" value="${esc(Q.title)}" placeholder="The song's name"></label></div>
 <div class="rqhits">${hitsHTML(st)}</div>
 <div class="say">${say}</div>
 ${err}
 <div class="acts"><button class="btn lg main ok" data-radio="reqcall"${can ? '' : ' disabled'}>${sending ? 'CALLING...' : callLabel(top)}</button><button class="btn lg" data-radio="reqcancel">CANCEL</button></div>
</div>`;
}
function callHTML(c, stations) {
  const [col, label0] = STATE[c.state] || ['grey', String(c.state || '').toUpperCase()];
  const label = c.state === 'played' && c.played_ts ? 'PLAYED ' + hhmm(Number(c.played_ts)) : label0;
  const st = stations.find(s => s.id === c.station);
  const who = (c.dj || (st && st.host) || 'The DJ').split(' ').pop();
  const said = c.said ? `<q data-who="${esc(who)}">${esc(c.said)}</q>` : '';
  let more = '';
  if (c.state === 'looking') more = '<span class="sm">You get a shout-out on air before it plays.</span>';
  else if (c.state === 'wrong station' && c.right) {
    const rs = stations.find(s => s.id === c.right);
    const rn = c.right_name || (rs && rs.name) || 'that station';
    more = `<span class="sm">Ask on ${esc(rn)} and it plays there.</span>` + (rs && rs.on ? `<button class="btn go" data-radio="reqtune" data-id="${esc(rs.id)}">TUNE TO ${esc(rn).toUpperCase()}</button>` : '');
  }
  return `<div class="call" style="--c:var(--${col === 'ok' ? 'mint' : col})"><div class="t"><b>${esc([c.artist, c.title].filter(Boolean).join(' – '))}</b><em>${esc(label)}</em></div>${said}${more}</div>`;
}

// the part of the RADIO panel under PLAY / VOL (radio.js puts it there); st = the station picked
export function requestHTML(st, stations) {
  const r = rr();
  if (!r || !st) return '';
  const calls = arr(r.calls).slice(0, 4).map(c => callHTML(c, stations)).join('');
  const list = calls ? `<div class="calls"><i class="cap soft">YOUR CALLS</i>${calls}</div>` : '';
  // (2026-12-09 evening, the owner: "CALL IT IN BUTTON NOT WORKING": on The Daily Croak the form opened but the app
  //  drops a call to any station it doesn't take requests for, so CALL IT IN did nothing. Talk stations say so instead.)
  const takes = REQ_STATIONS.has(st.id);
  if (Q.open && r.on && st.on && takes) return formHTML(st) + list;
  const why = !st.on ? `${st.name} is off the air` : !takes ? 'Talk radio: no song calls here. Tune to a music station' : !r.on ? (r.why || 'Link to Discord first (SETTINGS)') : `${st.host || 'The DJ'} takes your call`;
  return `<button class="btn lg main ok rqkey" data-radio="req"${r.on && st.on && takes ? '' : ' disabled'} title="Call the DJ and ask for a song"><b>&#9742; ${st.id === 'top20' ? 'VOTE FOR A SONG' : 'REQUEST A SONG'}</b><small>${esc(why)}</small></button>` + list;
}
export const requestFormOpen = () => Q.open;

// while a box is being typed in, radio.js leaves the panel as it is and asks for this instead (the hits and the
// buttons change, the box keeps its caret)
export function requestPatch(panel, st) {
  const h = panel.querySelector('.rq .rqhits');
  if (h) { const x = hitsHTML(st); if (h.__h !== x) { h.__h = x; h.innerHTML = x; } }
  const b = panel.querySelector('.rq [data-radio="reqcall"]');
  if (b) {
    const sending = calling();
    b.disabled = !(Q.title.trim() && callsLeft() > 0 && !sending);
    const lab = sending ? 'CALLING...' : callLabel(st && st.id === 'top20');
    if (b.__l !== lab) { b.__l = lab; b.innerHTML = lab; }
  }
}

// ---------------------------------------------------------------- presses + typing
function search() {
  clearTimeout(Q.timer);
  const q = (Q.artist + ' ' + Q.title).trim().slice(0, MAX);
  if (norm(q).length < 3 || q === Q.sentQ) return;
  Q.timer = setTimeout(() => { Q.sentQ = q; ask({ w: 'search', q }); }, 600);
}
// a press inside the request part: true = it was ours
export function requestClick(w, el, st, tune) {
  if (w === 'req') { Q.open = true; Q.pick = null; Q.err = ''; askCalls(true); redraw(); setTimeout(() => { const i = document.querySelector('#radio .rq input[data-req="artist"]'); if (i) i.focus(); }, 0); return true; }
  if (w === 'reqcancel') { Q.open = false; redraw(); return true; }
  if (w === 'reqpick') {
    const id = el.dataset.id;
    if (!id) Q.pick = null;
    else {
      const s = arr(rr() && rr().search && rr().search.songs).find(x => String(x.id) === id);
      // (Q.sentQ stays the words the list came from, so the list stays; typing in a box again starts a new search)
      if (s) {
        Q.pick = s.id; Q.artist = String(s.artist).slice(0, MAX); Q.title = String(s.title).slice(0, MAX); clearTimeout(Q.timer);
        // (the boxes show the picked song at once, even with the caret still in one: a box being typed in isn't redrawn)
        for (const i of document.querySelectorAll('#radio .rq input[data-req]')) i.value = Q[i.dataset.req];
        const ae = document.activeElement; if (ae && ae.matches && ae.matches('#radio .rq input')) ae.blur();
      }
    }
    redraw(); return true;
  }
  if (w === 'reqcall') {
    if (!st || !Q.title.trim() || callsLeft() <= 0 || calling()) return true;
    // (2026-12-09 night: the key answers at once - CALLING... - and if nothing comes back the form says so, never silence)
    Q.calling = Date.now(); Q.err = '';
    send('radioreq', { w: 'call', station: st.id, artist: Q.artist.trim(), title: Q.title.trim(), pick: Q.pick });
    setTimeout(() => { if (Q.calling && Date.now() - Q.calling >= CALL_WAIT) { Q.calling = 0; Q.err = 'No answer about your call. Press CALL again.'; redraw(); } }, CALL_WAIT + 100);
    redraw();
    return true;
  }
  if (w === 'reqtune') { tune(el.dataset.id); return true; }
  return false;
}
function onInput(e) {
  const k = e.target && e.target.dataset && e.target.dataset.req;
  if (k !== 'artist' && k !== 'title') return;
  Q[k] = String(e.target.value || '').slice(0, MAX);
  Q.pick = null; Q.err = '';
  search();
  redraw();
}
function onKey(e) {
  if (!e.target.closest || !e.target.closest('#radio .rq')) return;
  if (e.key === 'Enter') { e.preventDefault(); const b = document.querySelector('#radio .rq [data-radio="reqcall"]'); if (b && !b.disabled) b.click(); }
  else if (e.key === 'Escape') { e.stopPropagation(); Q.open = false; redraw(); }
}

// your calls: asked when the panel opens, then every 20 s while one is on its way or for 3 minutes after a call (else every 2 minutes)
function askCalls(now) {
  const r = rr();
  if (!r || !r.on) return;
  const busy = arr(r.calls).some(c => ACTIVE.has(c.state));
  const every = busy || Date.now() - Q.sentAt < 180000 ? 20000 : 120000;
  if (now || Date.now() - Q.lastCalls >= every) { Q.lastCalls = Date.now(); ask({ w: 'calls' }); }
}
// the app's ui.radioreq changed (radio.js calls this from radioUi)
let seen = '';
export function requestUi() {
  const r = rr();
  const k = JSON.stringify(r || null);
  if (k === seen) return false;
  seen = k;
  if (r && r.err && r.err !== Q.seenErr && Q.calling) { Q.seenErr = r.err; Q.calling = 0; Q.err = r.err; }
  if (r && !r.err) Q.seenErr = '';
  if (r && r.sent && r.sent !== Q.seenSent) {           // the call went through: the form closes, the call shows below
    Q.seenSent = r.sent; Q.sentAt = Date.now();
    Q.open = false; Q.artist = ''; Q.title = ''; Q.pick = null; Q.sentQ = ''; Q.calling = 0; Q.err = '';
  }
  return true;
}

export function initRequest(o) {
  S = o.S; send = o.send; redraw = o.redraw; isOpen = o.isOpen;
  o.panel.addEventListener('input', onInput);
  o.panel.addEventListener('keydown', onKey, true);
  Q.seenSent = (rr() && rr().sent) || '';
  Q.poll = setInterval(() => { if (isOpen()) askCalls(false); }, 5000);
}
export function requestOpened() { askCalls(true); }
