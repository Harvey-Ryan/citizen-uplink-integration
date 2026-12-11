// Toad Uplink: the RADIO (Toad Uplink to-do 15, 2026-12-07). Our own code.
// The Spacetoads stations stream from the org's server (the address the app gives as ui.radio.base, also named in
// index.html's Content-Security-Policy). This plays them with the page's own <audio>: nothing is saved on this PC,
// the songs are never downloaded as files. The station list (stations.json) and what plays (now.json) come from the
// same server, so new stations show up here without an app update.
// The RADIO key sits in the bottom bar on every page; it opens the radio panel over the page. The music goes on
// while you change pages. It never starts by itself: only the tuner's POWER switch (or a station key) starts it.
import { esc, dot } from './util.js';
import { toggle, knob } from './controls.js';   // (to-do 29's shared controls: the POWER switch + the TUNING knob)
import { initRequest, requestHTML, requestClick, requestUi, requestPatch, requestOpened, requestFormOpen } from './request.js';   // (to-do 46)

let S = null, send = () => {}, queue = () => {};
const R = { open: false, want: false, state: 'off', note: '', station: '', stations: [], now: {}, vol: 60,
            tries: 0, retryAt: 0, startedOnce: false, lastLog: {}, volShow: 0 };
let audio = null, panel = null, nowTimer = 0, stTimer = 0, retryTimer = 0, stallTimer = 0;
let volSave = 0, volFoot = 0, volHold = 0;

const cfg = () => (S && S.ui && S.ui.radio) || null;
const base = () => String((cfg() && cfg().base) || '');
const cur = () => R.stations.find(s => s.id === R.station) || R.stations.find(s => s.on) || null;

// ---------------------------------------------------------------- the app: settings + log lines
function tell(ev, more) { send('radio', Object.assign({ ev }, more || {})); }
function logLine(what) {
  const t = Date.now();
  if (t - (R.lastLog[what] || 0) < 20000) return;      // (a few lines, not one per hiccup)
  R.lastLog[what] = t;
  tell('log', { what, station: R.station });
}

// ---------------------------------------------------------------- the server: stations + now playing
async function getJson(name) {
  const r = await fetch(base() + name, { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' });
  if (!r.ok) throw new Error(name + ' ' + r.status);
  return r.json();
}
async function loadStations() {
  try {
    const j = await getJson('stations.json');
    R.stations = (Array.isArray(j.stations) ? j.stations : []).filter(s => s && /^[a-z0-9-]{1,32}$/.test(String(s.id)))
      .map(s => ({ id: String(s.id), name: String(s.name || s.id), host: String(s.host || ''), about: String(s.about || ''),
                   stream: /^[a-z0-9-]{1,32}$/.test(String(s.stream)) ? String(s.stream) : String(s.id), on: s.on !== false }));
    if (!cur() && R.stations.length) R.station = R.stations[0].id;
    if (!R.station && cur()) R.station = cur().id;
  } catch { /* keeps the last list */ }
  draw();
}
async function loadNow() {
  try { const j = await getJson('now.json'); R.now = (j && j.stations) || {}; } catch { /* keeps the last */ }
  draw();
}
function timers() {
  clearInterval(nowTimer); nowTimer = 0;
  if (R.open || R.want) nowTimer = setInterval(loadNow, 5000);
  if (!stTimer) stTimer = setInterval(() => { if (R.open || R.want) loadStations(); }, 600000);
}

// ---------------------------------------------------------------- playing
function ensureAudio() {
  if (audio) return audio;
  audio = new Audio();
  audio.preload = 'none';
  audio.addEventListener('playing', () => {
    clearTimeout(stallTimer);
    clearTimeout(hissCap); hiss(0, 500);                    // (the tuner's static goes once the station really plays)
    if (!T.drag) setVol(R.vol);
    const back = R.tries > 0 || R.state === 'stalled';
    R.state = 'playing'; R.note = ''; R.tries = 0;
    logLine(back ? 'reconnected' : 'started');
    R.startedOnce = true;
    draw();
  });
  const stalled = () => {
    // (2026-12-09 evening: a new station always says 'waiting' while it loads, which flashed SIGNAL LOST on every
    //  station change; while TUNING IN it is normal, and tune()'s own timer catches a station that never starts)
    if (!R.want || R.state === 'retry' || R.state === 'tuning') return;
    R.state = 'stalled'; R.note = 'The signal dropped. Waiting for it...'; draw();
    clearTimeout(stallTimer);
    stallTimer = setTimeout(() => { if (R.want && R.state === 'stalled') { logLine('stalled'); retry(); } }, 8000);
  };
  audio.addEventListener('waiting', stalled);
  audio.addEventListener('stalled', stalled);
  audio.addEventListener('error', () => { if (R.want) { logLine('error'); retry(); } });
  audio.addEventListener('ended', () => { if (R.want) retry(); });
  setVol(R.vol);
  return audio;
}
function tune() {
  const st = cur();
  if (!st || !base()) { R.want = false; R.state = 'off'; R.note = 'No station to play right now.'; draw(); return; }
  if (!st.on) { R.want = false; R.state = 'off'; R.note = st.name + ' is off the air.'; draw(); return; }
  const a = ensureAudio();
  R.state = R.tries ? 'retry' : 'tuning'; draw();
  clearTimeout(stallTimer);
  stallTimer = setTimeout(() => { if (R.want && (R.state === 'tuning' || R.state === 'retry')) { logLine('stalled'); retry(); } }, 15000);
  a.src = base() + encodeURIComponent(st.stream) + '?t=' + Date.now();     // (a fresh connection: live, not cached)
  const p = a.play();
  if (p && p.catch) p.catch(() => { if (R.want) retry(); });
}
function retry() {
  clearTimeout(retryTimer); clearTimeout(stallTimer);
  hush(); hiss(0, 300);
  R.tries++;
  const wait = Math.min(60, 2 ** Math.min(R.tries, 6));       // 2, 4, 8 ... 60 s
  R.state = 'retry'; R.retryAt = Date.now() + wait * 1000;
  R.note = 'Lost the station (it may be full or off the air). Trying again in ' + wait + ' s.';
  draw();
  retryTimer = setTimeout(() => { if (R.want) tune(); }, wait * 1000);
}
function hush() {           // stop + let go of the connection (no data while stopped)
  if (!audio) return;
  try { audio.pause(); audio.removeAttribute('src'); audio.load(); } catch { /* ignore */ }
}
function play() {
  if (!R.stations.length) { loadStations().then(() => { if (R.stations.length) play(); }); return; }
  R.want = true; R.tries = 0; R.note = '';
  hissFor(0.25);                                           // (warming up: a breath of static until it plays)
  timers(); loadNow(); tune();
}
function stop() {
  const was = R.want;
  R.want = false; R.state = 'off'; R.note = ''; R.tries = 0;
  clearTimeout(retryTimer); clearTimeout(stallTimer);
  hush(); hiss(0, 120);
  if (was) logLine('stopped');
  timers(); draw();
}
function setVol(v) {
  R.vol = Math.max(0, Math.min(100, Math.round(Number(v) || 0)));
  if (audio) audio.volume = (R.vol / 100) ** 2;            // (sounds even across the slider)
}
// VOLUME on this PC (2026-12-08 evening, the owner: "need the radio to have volume controls for members to adjust the
// volume on their own pc's"): - and + (finger-sized; hold = keep going), the slider, or the mouse wheel over RADIO in
// the bottom bar or over the volume row. Only this app's radio changes, never Windows or the game. The bottom bar's
// RADIO key shows VOL N for a moment; the number is kept (link-settings radio_volume) a moment after the last step.
function nudge(d) {
  const was = R.vol;
  setVol(R.vol + d);
  if (R.vol === was) return;
  if (panel) {
    const v = panel.querySelector('input[data-radio-vol]'); if (v) v.value = String(R.vol);
    const b = panel.querySelector('.rvolrow b.num'); if (b) b.textContent = String(R.vol);
    if (R.open) panel.__h = panelHTML();                  // (the panel already shows it: no redraw mid-press)
  }
  R.volShow = Date.now() + 1500;
  clearTimeout(volFoot); volFoot = setTimeout(() => queue(), 1600);
  clearTimeout(volSave); volSave = setTimeout(() => tell('vol', { vol: R.vol }), 600);
  deckTell(); queue();
}
function holdStop() { clearTimeout(volHold); volHold = 0; }
function holdStep(d, first) {
  nudge(d);
  volHold = setTimeout(() => holdStep(d, false), first ? 420 : 110);
}
function pick(id) {
  if (!R.stations.some(s => s.id === id)) return;
  const changed = id !== R.station;
  R.station = id;
  if (changed) tell('station', { station: id });
  if (R.want && changed) { R.tries = 0; setVol(R.vol); hissFor(0.4); tune(); } else if (!R.want) play();
  draw();
}

// ---------------------------------------------------------------- THE TUNER (to-do 30, 2026-12-09)
// Owner 12-06: "a radio tuner built in to the app in the style that matches the redesign but keep it retro ... you'll be
// able to tune the radio and turn it on or off straight from the tuner." Under the studio: POWER (to-do 29's switch), VOL,
// a lit dial (green while the radio is on, dark when off) with every station's spot from stations.json and a needle, a
// "magic eye" lock light like old valve radios (it closes when a station locks in) and the TUNING knob (drag it or the
// dial, roll the wheel over it, arrow keys). Between stations you hear a little static, made right here in the page (Web
// Audio noise through a filter: no sound file, nothing downloaded); the station itself is never routed through Web Audio,
// it only fades with the player's own volume. Turning while the radio is off only moves the needle, like a real set;
// POWER then plays the station under it. Nothing animates while the knob is still.
const F0 = 87.5, F1 = 108, LOCK = 0.45;
const T = { f: null, drag: null };          // f = where the needle is while turned (null = on the picked station)
const fOf = s => Number(freqOf(s));
const onAir = () => R.stations.filter(s => s.on).sort((a, b) => fOf(a) - fOf(b));
const nearest = f => { let b = null, d = 1e9; for (const s of onAir()) { const x = Math.abs(fOf(s) - f); if (x < d) { d = x; b = s; } } return b; };
const lockAt = f => { const s = nearest(f); return s && Math.abs(fOf(s) - f) <= LOCK ? s : null; };
const rawF = () => { if (T.f !== null) return T.f; const s = cur(); return s ? fOf(s) : 98; };
const needleF = () => { const f = rawF(), l = T.f === null ? null : lockAt(f); return l ? fOf(l) : f; };   // (it snaps onto a station near it)
const knobAngle = f => (f - F0) / (F1 - F0) * 270 - 135;
const shortName = s => String(s.name).replace(/^(Lou's|The)\s+/i, '').replace(/\s+Radio$/i, '');
const needleCls = l => !R.want ? 'idle' : T.drag ? (l && l.id === R.station && R.state === 'playing' ? 'ok' : 'amber') : (STATE[R.state] || STATE.off)[0];
const eyeCls = l => !R.want ? 'off' : (l && l.id === R.station && R.state === 'playing') ? 'ok' : 'amber';
function eyeDeg(l) {
  if (!R.want) return 100;
  if (l && l.id === R.station) return R.state === 'playing' ? 6 : 55;
  if (l) return 26;
  const n = nearest(rawF());
  return Math.round(Math.min(118, 40 + (n ? Math.abs(fOf(n) - rawF()) : 3) * 45));
}
const tunerText = l => l ? `${freqOf(l)} FM, ${l.name}` : `${rawF().toFixed(1)} FM, between stations`;

// the static: one quiet noise source, made on the first turn; asleep (suspended) whenever it is silent
let ac = null, hissGain = null, hissOff = 0, hissCap = 0;
function hissReady() {
  if (ac) return true;
  try {
    const C = window.AudioContext || window.webkitAudioContext;
    if (!C) return false;
    ac = new C();
    const n = ac.sampleRate * 2, buf = ac.createBuffer(1, n, ac.sampleRate), d = buf.getChannelData(0);
    let low = 0;
    for (let i = 0; i < n; i++) { const w = Math.random() * 2 - 1; low = 0.985 * low + 0.015 * w; d[i] = 0.55 * w + 3 * low; }   // (hiss + a soft rumble)
    const src = ac.createBufferSource(); src.buffer = buf; src.loop = true;
    const band = ac.createBiquadFilter(); band.type = 'bandpass'; band.frequency.value = 1900; band.Q.value = 0.45;
    hissGain = ac.createGain(); hissGain.gain.value = 0;
    src.connect(band); band.connect(hissGain); hissGain.connect(ac.destination); src.start();
    return true;
  } catch { ac = null; hissGain = null; return false; }
}
function hiss(level, ms = 80) {            // level 0-1, always under the radio's own volume; only while the radio is on
  level = R.want ? Math.max(0, Math.min(1, Number(level) || 0)) : 0;
  if (!ac && (!level || !hissReady())) return;
  clearTimeout(hissOff);
  try {
    if (level && ac.state === 'suspended') ac.resume().catch(() => {});
    hissGain.gain.cancelScheduledValues(ac.currentTime);
    hissGain.gain.setTargetAtTime(level * 0.14 * (R.vol / 100) ** 2, ac.currentTime, ms / 3000);
    if (!level) hissOff = setTimeout(() => { try { ac.suspend().catch(() => {}); } catch { /* ignore */ } }, ms + 900);
  } catch { /* ignore */ }
}
function hissFor(level) {                  // static while a station tunes in; it goes at 'playing' (or after 6 s at most)
  hiss(level, 150);
  clearTimeout(hissCap); hissCap = setTimeout(() => { if (R.state !== 'playing') hiss(0, 600); }, 6000);
}
function fade(f) {                         // while turning: the station fades with the needle's distance, static rises between
  if (!R.want) return;
  const s = cur(), away = s ? Math.abs(f - fOf(s)) : 9;
  if (audio) audio.volume = (R.vol / 100) ** 2 * Math.max(0, 1 - away / 1.1);
  const l = lockAt(f), n = nearest(f), gap = n ? Math.abs(fOf(n) - f) : 9;
  hiss(l ? (l.id === R.station ? 0 : 0.3) : Math.min(1, 0.35 + gap / 1.6));
}
function paintTuner() {                    // (while turning: only these few things change, the panel is not redrawn)
  if (!panel) return;
  const f = needleF(), l = lockAt(f);
  const nd = panel.querySelector('.rglass .rneedle');
  if (nd) { nd.style.left = dialPos(f).toFixed(2) + '%'; nd.className = 'rneedle ' + needleCls(l); }
  const k = panel.querySelector('.rtuner .ct-knob');
  if (k) { k.style.setProperty('--a', knobAngle(rawF()).toFixed(1) + 'deg'); k.setAttribute('aria-valuenow', String(Math.round(rawF() * 10))); k.setAttribute('aria-valuetext', tunerText(l)); }
  const e = panel.querySelector('.rtuner .reye');
  if (e) { e.className = 'reye ' + eyeCls(l); e.style.setProperty('--eye', eyeDeg(l) + 'deg'); }
  panel.querySelectorAll('.rglass .rmk').forEach(m => m.classList.toggle('lk', !!l && m.dataset.id === l.id));
}
function turnTo(id) {                      // the needle came to rest on a station
  const changed = id !== R.station;
  if (changed) { R.station = id; tell('station', { station: id }); }
  setVol(R.vol);
  if (R.want && changed) { R.tries = 0; hissFor(0.4); tune(); } else hiss(0, 300);
  if (panel) panel.__h = '';
  draw();
}
function turnStart(e, el) {
  const glass = el.classList.contains('rglass');
  T.drag = { id: e.pointerId, el, glass, x: e.clientX, y: e.clientY, f: needleF() };
  T.f = T.drag.f;
  try { el.setPointerCapture(e.pointerId); } catch { /* ignore */ }
  const tu = el.closest('.rtuner'); if (tu) tu.classList.add('turning');
  if (!glass) el.classList.add('turning');
  turnMove(e);
}
function turnMove(e) {
  const d = T.drag;
  if (!d || e.pointerId !== d.id) return;
  let f;
  if (d.glass) { const r = d.el.getBoundingClientRect(); f = F0 + (e.clientX - r.left) / Math.max(1, r.width) * (F1 - F0); }
  else f = d.f + ((e.clientX - d.x) - (e.clientY - d.y)) * (F1 - F0) / (6 * Math.max(1, d.el.offsetWidth));   // (one knob width = about one station)
  T.f = Math.max(F0 + 0.4, Math.min(F1 - 0.4, f));
  paintTuner(); fade(T.f);
}
function turnEnd(e) {
  const d = T.drag;
  if (!d || (e && e.pointerId !== d.id)) return;
  T.drag = null;
  d.el.classList.remove('turning');
  const tu = d.el.closest('.rtuner'); if (tu) tu.classList.remove('turning');
  const s = nearest(rawF());
  T.f = null;
  if (s) turnTo(s.id); else { setVol(R.vol); hiss(0, 250); if (panel) panel.__h = ''; draw(); }
}
function step(dir) {                       // wheel / arrow keys: the next station up or down the dial
  const list = onAir(), f = needleF();
  const next = dir > 0 ? list.find(s => fOf(s) > f + 0.05) : [...list].reverse().find(s => fOf(s) < f - 0.05);
  if (next) turnTo(next.id);
}

// ---------------------------------------------------------------- drawing: the key in the bottom bar + the panel
// THE RADIO LOOK (2026-12-09, owner: "The radio is a unique part of the spacetoads experience and I want it not to feel
// like an after thought"): the panel is the station's own studio: the record playing (its cover glows behind it),
// how far into the song, the DJ on air (their face, ON THE MIC while they talk), the tuner (to-do 30, below) and each
// station's preset key showing what plays there right now. Colours keep their meaning: green
// = on air, amber = tuning / signal lost, grey = off. Each station looks its own through its pictures, never a colour.
const STATE = { playing: ['ok', 'ON AIR'], tuning: ['amber', 'TUNING IN'], stalled: ['amber', 'SIGNAL LOST'], retry: ['amber', 'RECONNECTING'], off: ['grey', 'OFF'] };
const FREQ = { rockblock: '88.7', hophop: '91.5', steelhorse: '94.3', neonswamp: '98.1', lofi: '101.9', top20: '104.7', croak: '107.5' };   // (top20 + croak 2026-12-09 night: the Croak fell past the dial's end, its name over SWAMP TOP 20)   // (the dial's spots: look only)
const freqOf = s => FREQ[s.id] || (88.1 + 3.4 * Math.max(0, R.stations.indexOf(s))).toFixed(1);
const dialPos = f => Math.max(2, Math.min(98, (Number(f) - 87.5) / (108 - 87.5) * 100));
const djInit = h => { const w = String(h || '').replace(/^(DJ|The)\s+/i, '').split(/\s+/).filter(Boolean); return w.length ? (w[0][0] + (w.length > 1 ? w[w.length - 1][0] : '')).toUpperCase() : '&#9835;'; };
// (DJ faces: a station listed here has its DJ's picture in the pack, screen\img\dj\<station>.webp; the rest show initials)
const DJ_PICS = new Set([]);
// who = the voice on air when it isn't the station's own DJ (The Daily Croak's hosts take turns: its now.json names the
// one talking, 2026-12-09, owner: "this should actually say whos talking on thew daily croak")
const djFace = (s, who) => s && DJ_PICS.has(s.id) && (!who || who === s.host) ? `<img src="img/dj/${esc(s.id)}.webp" alt="">` : `<b>${djInit(who || (s && s.host) || 'The DJ')}</b>`;
const onMic = (s, n) => String((n && n.host) || (s && s.host) || 'The DJ');
const coverOf = n =>(n && n.cover && /^covers\/\d{1,12}\.jpg$/.test(n.cover)) ? base() + n.cover : '';
const mmss = s => { s = Math.max(0, Math.round(Number(s) || 0)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const talking = n => !!(n && (n.dj || n.lou));
export function radioFoot() {
  if (!cfg() || (S.ui && S.ui.pop)) return '';
  const [st] = STATE[R.state] || STATE.off;
  const s = cur();
  const n = R.now[R.station];
  const art = R.want ? coverOf(n) : '';
  const what = Date.now() < R.volShow ? `<span class="ell rvn">VOL ${R.vol}</span>`
    : R.state === 'playing' && n && talking(n) ? `<span class="ell"><em>${esc(onMic(s, n))}</em> on the mic</span>`
    : R.state === 'playing' && n && n.title ? `<span class="ell">${esc(n.artist)} – ${esc(n.title)}</span>` : '';
  const lamp = R.state === 'playing' ? '<span class="eq"><i></i><i></i><i></i></span>' : `<span class="lamp ${st}"></span>`;
  const thumb = art ? `<img class="rkc" src="${esc(art)}" alt="">` : '';
  const name = R.want && s ? `<span class="rks">${esc(s.name)}</span>` : '';
  return `<button class="rkey ${st}${R.open ? ' on' : ''}${art ? ' art' : ''}" data-radio="panel" title="The Spacetoads radio: open the radio (mouse wheel = volume, now ${R.vol})">${thumb}${lamp}<b>RADIO</b>${name}${what}</button>`;
}
function stageHTML(st, sc, label) {
  const n = (st && R.now[st.id]) || null;
  const art = coverOf(n);
  const sleeve = art ? `<img src="${esc(art)}" alt="">` : '<div class="nocover">&#9835;</div>';
  const has = !!(n && n.title);
  const line2 = has ? [n.artist, n.album, n.year].filter(Boolean).map(esc).join(' · ') : (st ? esc(st.about) : 'The station list could not be read.');
  let prog = '';
  if (has && Number(n.len) > 0 && Number(n.started) > 0) {
    const el = Math.max(0, Math.min(Number(n.len), (Date.now() - Number(n.started)) / 1000));
    prog = `<div class="rprog"><i style="width:${(el / Number(n.len) * 100).toFixed(1)}%"></i></div><div class="rtime"><span>${mmss(el)}</span><span>${mmss(n.len)}</span></div>`;
  }
  const mic = talking(n);
  const host = mic ? onMic(st, n) : (st && st.host) || 'The DJ';
  const air = R.want ? label : st && st.on ? 'LIVE NOW' : 'OFF AIR';
  const airc = R.want ? sc : st && st.on ? 'ok' : 'grey';
  return `<div class="rstage${mic ? ' talk' : ''}${R.state === 'playing' ? ' spin' : ''}">${art ? `<div class="rglow" style="background-image:url('${esc(art)}')"></div>` : ''}
<div class="rart">${sleeve}</div>
<div class="rinfo"><div class="rair ${airc}${R.want ? ' live' : ''}"><span class="lamp"></span><b>${esc(air)}</b>${st ? `<span class="rfq">${esc(freqOf(st))}</span><span class="rsn ell">${esc(st.name)}</span>` : ''}</div>
<b class="rtitle ell">${has ? esc(n.title) : st ? esc(st.name) : 'No station yet'}</b><span class="rsub ell">${line2}</span>${prog}</div>
<div class="rdj${mic ? ' on' : ''}"><span class="rface">${djFace(st, mic ? onMic(st, n) : '')}</span><span class="rdjt"><i>${mic ? 'ON THE MIC NOW' : 'YOUR DJ'}</i><b class="ell">${esc(host)}</b><small class="ell">${st ? esc(st.about) : ''}</small></span></div></div>`;
}
// the faceplate (to-do 30): POWER | VOL | the lit dial with the needle | the lock light | TUNING
function tunerHTML() {
  const on = R.want, st = cur();
  const f = needleF(), l = lockAt(f);
  const lit = !on ? 'grey' : R.state === 'playing' ? 'ok' : 'amber';
  const sw = toggle({ state: on ? 'on' : 'off', st: !on ? 'grey' : R.state === 'playing' ? 'green' : 'amber' });
  let ticks = '';
  for (let x = 88; x <= 108; x++) ticks += `<i class="${x % 4 ? '' : 'mj'}" style="left:${dialPos(x).toFixed(2)}%"></i>`;
  const nums = [88, 92, 96, 100, 104, 108].map(x => `<span style="left:${dialPos(x).toFixed(2)}%">${x}</span>`).join('');
  // (a mark at the right end of the glass hangs its name to the left of its dot, so "DAILY CROAK" at 108.5 isn't cut off)
  const marks = R.stations.map(s => `<span class="rmk${dialPos(fOf(s)) > 92 ? ' end' : ''}${s.on ? '' : ' off'}${st && s.id === st.id ? ' sel' : ''}${l && l.id === s.id ? ' lk' : ''}" data-id="${esc(s.id)}" style="left:${dialPos(fOf(s)).toFixed(2)}%"><b>${esc(shortName(s))}</b></span>`).join('');
  return `<div class="rtuner ${lit}">
<button class="rpow" data-radio="power" role="switch" aria-checked="${on}" aria-label="Radio power" title="${on ? 'Turn the radio off' : 'Turn the radio on: plays the station under the needle'}"><i class="cap">POWER</i><span class="rsw" aria-hidden="true">${sw}</span><b>${on ? 'ON' : 'OFF'}</b></button>
<div class="rvolrow" title="Radio volume on this PC (this app only, not Windows or the game)"><i class="cap">VOL</i><button class="rvb" data-radio="vol-" aria-label="Quieter" title="Quieter (hold = keep going)">&minus;</button><input type="range" min="0" max="100" step="1" value="${R.vol}" data-radio-vol="1" aria-label="Radio volume"><button class="rvb" data-radio="vol+" aria-label="Louder" title="Louder (hold = keep going)">+</button><b class="num">${R.vol}</b></div>
<div class="rglass${on ? ' lit' : ''}" data-radio="glass" title="The dial: press or drag along it to tune"><div class="rticks">${ticks}</div><div class="rnums">${nums}</div>${marks}<i class="rneedle ${needleCls(l)}" style="left:${dialPos(f).toFixed(2)}%"></i></div>
<div class="reyebox"><span class="reye ${eyeCls(l)}" style="--eye:${eyeDeg(l)}deg" title="The tuning light: it closes when a station locks in"></span><i class="cap">LOCK</i></div>
<div class="rknobbox">${knob({ angle: knobAngle(rawF()), st: on ? 'green' : 'grey', label: 'Tuner', min: 875, max: 1080, now: Math.round(rawF() * 10), text: tunerText(l), data: { radio: 'knob' }, tip: 'TUNING: drag it, roll the mouse wheel over it, or use the arrow keys' })}<i class="cap">TUNING</i></div>
</div>`;
}
function dialHTML(label) {
  if (!R.stations.length) return `<div class="rdial">${tunerHTML()}<div class="rempty">No stations yet.</div></div>`;
  const st = cur();
  const keys = R.stations.map(s => {
    const on = st && s.id === st.id;
    const n = R.now[s.id];
    const art = s.on ? coverOf(n) : '';
    const pic = art ? `<img src="${esc(art)}" alt="">` : djFace(s);
    const nowl = !s.on ? 'Off the air' : talking(n) ? `${onMic(s, n)} on the mic` : n && n.title ? `${n.artist} – ${n.title}` : s.about;
    const tag = !s.on ? 'OFF AIR' : on && R.want ? label : '';
    const col = !s.on ? 'grey' : on && R.want ? (STATE[R.state] || STATE.off)[0] : 'ok';
    return `<button class="rst${on ? ' sel' : ''}${on && R.want ? ' live' : ''} ${col}" data-radio="pick" data-id="${esc(s.id)}"${s.on ? '' : ' disabled'} title="${esc(s.name + (s.host ? ' with ' + s.host : '') + (s.about ? ': ' + s.about : ''))}"><span class="rpc">${pic}</span><span class="nm"><span class="rtop"><i class="rfq">${esc(freqOf(s))}</i>${tag ? `<em>${esc(tag)}</em>` : ''}</span><b class="ell">${esc(s.name)}</b><small class="ell">${esc(s.host)}</small><span class="rnl ell">${esc(nowl)}</span></span></button>`;
  }).join('');
  return `<div class="rdial">${tunerHTML()}<div class="rpre">${keys}</div></div>`;
}
function panelHTML() {
  const st = cur();
  const [sc, label] = STATE[R.state] || STATE.off;
  const note = R.note ? `<div class="rnote ${sc}">${dot(sc === 'ok' ? 'green' : sc)}<span>${esc(R.note)}</span></div>` : '';
  const form = requestFormOpen();
  return `<header class="ph"><b>SPACETOADS RADIO</b><span>Live from the swamp</span><button class="rx" data-radio="close" title="Close">&#10005;</button></header>
<div class="rbody${form ? ' rform' : ''}">${stageHTML(st, sc, label)}${note}<div class="rreq">${requestHTML(st, R.stations)}</div>${dialHTML(label)}</div>`;   // (to-do 46: REQUEST A SONG)
}
// ---------------------------------------------------------------- the owner's Stream Deck (to-do 21, 2026-12-08)
// deck.py's RADIO TUNER page drops a word for this radio (tune <station> / play / stop / vol+ / vol-); the app passes it
// on as {t:'radio', w, id}. What the radio plays goes back as 'radiodeck' (the app writes radio-now.json for the deck).
let deckSeen = '';
function deckTell() {
  if (!/^[a-z0-9-]{1,32}$/.test(R.station)) return;
  const state = !R.want ? 'stopped' : R.state === 'playing' ? 'playing' : 'starting';
  const k = [state, R.station, R.vol].join('|');
  if (k === deckSeen) return;
  deckSeen = k;
  send('radiodeck', { state, station: R.station, vol: R.vol });
}
export async function radioDeck(d) {
  const w = String((d && d.w) || '');
  if (w === 'tune') {
    const id = String(d.id || '');
    if (!/^[a-z0-9-]{1,32}$/.test(id)) return;
    if (!R.stations.some(s => s.id === id)) await loadStations();
    if (id === R.station && R.want) return;            // (already on it)
    if (R.stations.some(s => s.id === id)) pick(id);
  } else if (w === 'play') { if (!R.want) play(); }
  else if (w === 'stop') stop();
  else if (w === 'vol+' || w === 'vol-') {
    setVol(R.vol + (w === 'vol+' ? 5 : -5));
    if (panel) panel.__h = '';
    draw();
  }
}

function draw() {
  deckTell();
  if (panel) {
    panel.hidden = !R.open;
    panel.className = 'panel radio ' + ((STATE[R.state] || STATE.off)[0]);
    if (R.open) {
      // (2026-12-09 evening, the owner: "frozen and not changing stations": the slider KEEPS the focus after a press, so
      //  "the slider has the focus" froze the panel until a click elsewhere; the knob, the wheel and - / + never move the
      //  focus, so the station changed but the panel kept showing the old one. Now only a slider really being moved holds it.)
      // (2026-12-09 night: nor a press: a key rebuilt between the finger going down and up never gets its click)
      const dragging = R.volDrag || Date.now() - (R.volAt || 0) < 1200 || (R.pressAt && Date.now() - R.pressAt < 2500);
      const ae = document.activeElement;   // (to-do 46: only a box of the OPEN form being typed in keeps the panel as it is; since
      // 2026-12-09 a key in the form (CANCEL, a hit, CALL IT IN) or Escape redraws at once: a mouse press leaves the focus on
      // that key, and the form used to stay on screen after CANCEL until you clicked somewhere else)
      const typing = requestFormOpen() && ae && ae.matches && ae.matches('#radio .rq input');
      if (typing) requestPatch(panel, cur());
      else if (!dragging && !T.drag) {
        const h = panelHTML();
        if (panel.__h !== h) {
          const fa = panel.contains(document.activeElement) ? document.activeElement : null;   // (a key that had the focus keeps it)
          panel.__h = h; panel.innerHTML = h;
          if (fa && fa.dataset && fa.dataset.radio) {
            const n = panel.querySelector(`[data-radio="${CSS.escape(fa.dataset.radio)}"]` + (fa.dataset.id ? `[data-id="${CSS.escape(fa.dataset.id)}"]` : ''));
            if (n) n.focus({ preventScroll: true });
          }
        }
      }
    }
  }
  queue();
}

// ---------------------------------------------------------------- presses (the radio's own; the cockpit lock still holds)
function onClick(e) {
  // (2026-12-09 evening, the owner: "radio needs to collapse the moment a person clicks another tab open": a tab press
  //  closes the panel; the music goes on, only the panel folds away)
  if (R.open && e.target.closest && e.target.closest('[data-act="page"]')) { R.open = false; timers(); draw(); }
  const el = e.target.closest('[data-radio]');
  if (!el || el.disabled) return;
  e.stopPropagation();
  if (S.ui && S.ui.locked) { send('radio', null); return; }     // (the app flashes COCKPIT LOCK and says how to unlock)
  const w = el.dataset.radio;
  if (w.startsWith('req') && requestClick(w, el, cur(), pick)) return;   // (to-do 46)
  if (w === 'panel') { R.open = !R.open; if (R.open) { loadStations(); loadNow(); requestOpened(); } timers(); draw(); }
  else if (w === 'close') { R.open = false; timers(); draw(); }
  else if (w === 'play') play();
  else if (w === 'stop') stop();
  else if (w === 'power') { if (R.want) stop(); else play(); }   // (to-do 30: the tuner's POWER switch)
  else if (w === 'pick') pick(el.dataset.id);
  else if (w === 'vol-' || w === 'vol+') { if (e.detail === 0) nudge(w === 'vol+' ? 5 : -5); }   // (keyboard; a press = pointerdown)
}
let wheelAcc = 0, tuneAcc = 0;
function onWheel(e) {
  const k = e.target && e.target.closest && e.target.closest('#radio .ct-knob, #radio .rglass');   // (to-do 30: the wheel tunes)
  if (k && cfg()) {
    e.preventDefault();
    if (S.ui && S.ui.locked) return;
    tuneAcc += e.deltaY * (e.deltaMode === 1 ? 33 : 1);
    if (Math.abs(tuneAcc) < 60) return;
    step(tuneAcc < 0 ? 1 : -1);
    tuneAcc = 0;
    return;
  }
  const t = e.target && e.target.closest && e.target.closest('#foot .rkey, #radio .rvolrow');
  if (!t || !cfg()) return;
  e.preventDefault();
  if (S.ui && S.ui.locked) return;
  wheelAcc += e.deltaY * (e.deltaMode === 1 ? 33 : 1);
  if (Math.abs(wheelAcc) < 60) return;                    // (one wheel notch = one step; touchpads add up)
  nudge(wheelAcc < 0 ? 5 : -5);
  wheelAcc = 0;
}

export function initRadio(o) {
  S = o.S; send = o.send; queue = o.queue;
  panel = document.createElement('section');
  panel.id = 'radio';
  panel.hidden = true;
  document.body.appendChild(panel);
  document.addEventListener('click', onClick, true);
  initRequest({ S, send, panel, isOpen: () => R.open, redraw: () => { if (panel) panel.__h = ''; draw(); } });   // (to-do 46)
  panel.addEventListener('input', e => {
    if (!e.target.matches('input[data-radio-vol]')) return;
    R.volAt = Date.now();
    setVol(e.target.value);
    const b = e.target.parentElement.querySelector('b'); if (b) b.textContent = String(R.vol);
  });
  panel.addEventListener('change', e => {
    if (!e.target.matches('input[data-radio-vol]')) return;
    tell('vol', { vol: R.vol });
    R.volDrag = false; R.volAt = 0;
    panel.__h = ''; draw();
  });
  panel.addEventListener('pointerdown', e => { R.pressAt = Date.now(); if (e.target.matches && e.target.matches('input[data-radio-vol]')) R.volDrag = true; });
  for (const ev of ['pointerup', 'pointercancel']) window.addEventListener(ev, () => {
    const was = R.volDrag || R.pressAt;
    R.volDrag = false; R.pressAt = 0;
    if (was) setTimeout(draw, 50);   // (after the click has landed)
  });
  panel.addEventListener('pointerdown', e => {          // - / + : a press steps at once, holding keeps going
    const el = e.target.closest('[data-radio="vol-"], [data-radio="vol+"]');
    if (!el || e.button > 0 || (S.ui && S.ui.locked)) return;    // (locked: the click that follows says so)
    e.preventDefault();
    holdStop(); holdStep(el.dataset.radio === 'vol+' ? 5 : -5, true);
  });
  for (const ev of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(ev, holdStop);
  panel.addEventListener('pointerdown', e => {          // (to-do 30) the TUNING knob or the dial: drag to tune
    const el = e.target.closest('.rtuner .ct-knob, .rtuner .rglass');
    if (!el || e.button > 0 || (S.ui && S.ui.locked)) return;    // (locked: the click that follows says so)
    e.preventDefault();
    turnStart(e, el);
  });
  panel.addEventListener('pointermove', turnMove);
  panel.addEventListener('pointerup', turnEnd);
  panel.addEventListener('pointercancel', turnEnd);
  panel.addEventListener('keydown', e => {              // arrow keys on the knob: the next station; Home / End: the ends
    if (!e.target.matches || !e.target.matches('.rtuner .ct-knob')) return;
    const d = e.key === 'ArrowRight' || e.key === 'ArrowUp' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowDown' ? -1 : 0;
    if (!d && e.key !== 'Home' && e.key !== 'End') return;
    e.preventDefault();
    if (S.ui && S.ui.locked) { send('radio', null); return; }
    if (d) step(d);
    else { const l = onAir(); if (l.length) turnTo((e.key === 'Home' ? l[0] : l[l.length - 1]).id); }
  });
  document.addEventListener('wheel', onWheel, { passive: false });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && R.open) { R.open = false; timers(); draw(); } });
}
// the app's settings arrived (or changed): volume + the last station, kept in link-settings.json
let seen = '';
export function radioUi() {
  const c = cfg();
  if (!c) { if (R.want) stop(); if (panel) panel.hidden = true; return; }
  const rq = requestUi();   // (to-do 46: the app's ui.radioreq changed)
  const k = JSON.stringify([c.vol, c.station, c.base]);
  if (k === seen) { if (rq && panel && R.open) draw(); return; }
  seen = k;
  if (Number.isFinite(Number(c.vol))) setVol(c.vol);
  if (c.station && /^[a-z0-9-]{1,32}$/.test(String(c.station)) && !R.want) R.station = String(c.station);
  if (panel && R.open) { panel.__h = ''; draw(); } else deckTell();
}
