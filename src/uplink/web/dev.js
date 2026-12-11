// Toad Uplink pack 14 screen: the private test bench (never in the members' zip). index.html?dev=<page> draws a page
// from the app's own models saved from its demo (../dev/<dump>.json) and a made-up window state, and handles the
// presses itself, so every page can be drawn and pressed without the app. Our own code.
//   ?dev=cockpit|onfoot|ship|ground|mfd|social|ops|calls|settings|link   &drawer=1 &edit=1 &locked=1 &linked=0
//   &hidden=vitals,events  &strips=1 (banner, update, game words, note)  &nodata=1 (empty models)  &cfg=gunnery
const DUMP = { cockpit: 'cockpit', onfoot: 'onfoot', ship: 'flight', ground: 'ground', mfd: 'mfd', social: 'social', ops: 'social', calls: 'calls', settings: 'calls', link: 'cockpit' };
// the demo ships we have models for here (the rest: their nearest sister model, as the server will do)
const VARIANT = [[/^aegs_avenger_titan$/, 'aegs_avenger_stalker'], [/^anvl_hornet_f7c_mk2$/, 'anvl_hornet_f7a_mk2'], [/^misc_freelancer_max$/, 'misc_freelancer'],
  [/^cnou_mustang_.*/, 'cnou_mustang_beta'], [/^orig_1(25a|35c)$/, 'orig_100i'], [/^orig_3\d\d\w*$/, 'orig_300i'], [/^rsi_aurora_gs_.*/, 'rsi_aurora_gs_cl'],
  [/^tmbl_cyclone_(?!mt$).*/, 'tmbl_cyclone']];   // (all 158 of the game's holo models are converted now: these are only the keys with none of their own)
const variant = k => { for (const [re, to] of VARIANT) if (re.test(k)) return to; return k; };
// the demo kit on the figure: the game's pilot items, and the pilot's own parts each one covers
const FIG = { helmet: ['m_cds_legacy_medium_armor_helmet_01.glb', ['body_head']], core: ['m_cds_legacy_medium_armor_core_01.glb', ['body_torso']],
  arms: ['m_cds_legacy_medium_armor_arms_01.glb', ['body_armL', 'body_armR']], legs: ['m_cds_legacy_medium_armor_legs_01.glb', ['body_legL', 'body_legR']],
  undersuit: ['m_rsi_explorer_undersuit_01.glb', ['body_torso', 'body_armL', 'body_armR', 'body_legL', 'body_legR']] };
// gear pictures: the mock's own little pictures by kind (the real app uses the server's)
const PIC = { helmet: 'g-helmet', core: 'g-core', arms: 'g-core', legs: 'g-undersuit', undersuit: 'g-undersuit', backpack: 'g-backpack', medgun: 'g-medgun',
  rifle: 'g-rifle', shotgun: 'g-shotgun', pistol: 'g-pistol' };
function picKind(it) {
  const c = String(it.cls || '');
  if (PIC[it.kind]) return PIC[it.kind];
  if (/medgun/.test(c)) return PIC.medgun;
  if (/shotgun/.test(c)) return PIC.shotgun;
  if (/pistol/.test(c)) return PIC.pistol;
  if (/rifle|smg|lmg|sniper/.test(c)) return PIC.rifle;
  return '';
}
const TILES = {
  BLink: ['LINK TO DISCORD', 'link', 'Link to Discord'], BHelp: ['SET MY HELP BUTTON', 'help', 'Makes joystick buttons you hold your help button (Ctrl+Alt+H always works too)'],
  BKind: ['HELP KIND', 'kind-any', 'What your help calls ask for: any help, a medic, backup, fuel or mining help. Ctrl+Alt+H stays your help key.', 'ANY HELP'],
  BName: ['MY GAME NAME', 'name', 'When you call for help, people answering see your in-game name until the call closes.', 'SHOWN ON HELP CALLS'],
  BStream: ['POP-UPS', 'stream', 'Pop-ups stay on your screen either way. HIDDEN ON STREAM: OBS, Discord\'s screen share and screenshots leave them out.', 'HIDDEN ON STREAM'],
  BCheck: ['CHECK AGAIN', 'check', 'Checks again whether Star Citizen will show the Toad Uplink words'],
  BApply: ['APPLY NOW', 'apply', 'Adds the Spacetoads words to the game text right now (close Star Citizen first)'],
  BTab: ['LAUNCHER TAB', 'tab', 'The SPACETOADS tab in the RSI Launcher, on or off (Windows asks for admin)', 'ON / OFF'],
  BReadme: ['READ ME', 'readme', 'What Toad Uplink does, what it sends, and how to uninstall it'],
  BLive: ['LIVE DATA', 'live', 'Star Citizen shares your health, oxygen and ship with Toad Uplink on this PC.', 'ON'],
  BRadio: ['TOAD RADIO', 'radio-off', 'Spacetoad Radio: Lily Pad Lou\'s lines and our live calls while the game is open', 'OFF'],
  BDemo: ['DEMO', 'demo', 'Shows made-up data everywhere (a ship, a party, help calls), so you can see what every part does.', 'ON: MADE-UP DATA'],
  BSocial: ['SOCIALS', 'socials', 'Parties, emotes, friends online and the crew board\'s JOIN, while Star Citizen is open.', 'ON'],
  BSeen: ['ONLINE STATUS', 'seen', 'SHOWN: linked people see when you\'re in the game and can invite you.', 'SHOWN'],
  BInvites: ['PARTY INVITES', 'invites', 'ON: people can invite you to their party (a pop-up asks you first). OFF: nobody can.', 'ON'] };
const tile = k => { const [label, pic, t, sub] = TILES[k]; return { key: k, label, pic, tip: t, sub: sub || '' }; };
const MFD = ['self', 'power', 'config', 'weapons', 'diag'];

// ?dev=controls: every shared control (controls.js, to-do 29) in every state, in the app's own panels. Presses
// change the gallery itself (a switch goes "pressed..." then on/off, REPAIR ALL fills while held), nothing else.
async function controlsGallery() {
  const c = await import('./controls.js');
  const { frame } = await import('./panels.js');
  const st = { coupled: 'on', cruise: 'off', mode: 'scm', tab: 'flight', vol: 0.6, part: 'on', hold: 0 };
  const draw = () => {
    const states = ['on', 'off', 'unknown', 'wait', 'fail', 'cant', 'nopower'].map(s =>
      c.row({ label: 'State: ' + s, ctl: s, state: s === 'on' ? 'green' : 'grey' })).join('');
    const live = [
      c.row({ label: 'Coupled mode (press me)', ctl: st.coupled, state: st.coupled === 'on' ? 'green' : 'amber', a: 'g-tg', arg: 'coupled' }),
      c.row({ label: 'Cruise mode (press me)', ctl: st.cruise, state: st.cruise === 'on' ? 'green' : 'grey', a: 'g-tg', arg: 'cruise' }),
      c.row({ label: 'Weapon group', value: 'GROUP 1', state: 'green' }),
      c.row({ label: 'Shield sides', ctl: 'on', state: 'green', set: true }),
    ].join('');
    const p1 = frame('g1', { title: 'CONFIGURATION' }, c.tabs([['flight', 'FLIGHT'], ['gunnery', 'GUNNERY'], ['hud', 'HUD']], st.tab, { a: 'g-tab' }) + live, { cls: 'mfd' });
    const p2 = frame('g2', { title: 'EVERY STATE' }, states, { cls: 'mfd' });
    const p3 = frame('g3', { title: 'KEYS' },
      `<div class="cap">Pick one</div>${c.mode([['scm', 'SCM'], ['nav', 'NAV']], st.mode, { a: 'g-mode' })}`
      + `<div class="cap">Push keys</div><div style="display:flex;gap:.5rem;flex-wrap:wrap">${c.push('REPAIR ALL', 'g-hold', null, { hold: true, fill: st.hold, tip: 'Hold to repair' })}${c.push('HAIL', 'g-x', null)}${c.push('PRESSED…', 'g-x', null, { state: 'wait' })}${c.push('NO KEY', 'g-x', null, { state: 'cant' })}</div>`
      + `<div class="cap">Per part</div><div class="ct-row ${st.part}"><span class="l">Cooler</span>${c.power(st.part, 'g-pwr', null, { label: 'Cooler' })}</div>`
      + `<div class="ct-row off"><span class="l">Jump module</span>${c.power('off')}</div><div class="ct-row cant"><span class="l">Tractor beam</span>${c.power('cant')}</div>`, { cls: 'mfd' });
    const p4 = frame('g4', { title: 'MORE' },
      `<div class="cap">Pick several (fire groups)</div><div class="ct-row"><span class="l">[S2] Laser repeater</span>${c.boxes([1, 0, 2, 0])}</div><div class="ct-row"><span class="l">[S3] Ballistic gatling</span>${c.boxes([1, 0, 0, 2])}</div>`
      + `<div class="cap">Power pips (hidden in the app until the game reports levels)</div><div style="display:flex;gap:1rem;align-items:flex-end">${c.pips(3, 6, { label: 'WPN' })}${c.pips(2, 6, { label: 'THR' })}${c.pips(5, 6, { label: 'SHLD', over: true })}${c.pips(4, 6, { label: 'SET', set: true })}</div>`
      + `<div class="cap">Stepped slider (volume)</div>${c.slider(st.vol, 10, { a: 'g-vol' })}`, { cls: 'mfd' });
    document.getElementById('app').innerHTML = `<div class="ct-gallery">${p1}${p2}${p3}${p4}</div>`;
  };
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const a = b.dataset.act, arg = b.dataset.arg ? JSON.parse(b.dataset.arg) : null;
    if (a === 'g-tg') { const to = st[arg] === 'on' ? 'off' : 'on'; st[arg] = 'wait'; draw(); setTimeout(() => { st[arg] = to; draw(); }, 600); }
    else if (a === 'g-tab') st.tab = arg; else if (a === 'g-mode') st.mode = arg; else if (a === 'g-vol') st.vol = arg;
    else if (a === 'g-pwr') st.part = st.part === 'on' ? 'off' : 'on';
    draw();
  }, true);
  let t = null;
  document.addEventListener('pointerdown', e => { if (!e.target.closest('[data-act="g-hold"]')) return; t = setInterval(() => { st.hold = Math.min(1, st.hold + 0.1); if (st.hold >= 1) { clearInterval(t); st.hold = 0; } draw(); }, 100); });
  document.addEventListener('pointerup', () => { if (t) { clearInterval(t); t = null; st.hold = 0; draw(); } });
  const css = document.createElement('style');
  css.textContent = '.ct-gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(22rem,1fr));gap:1.25rem;padding:1.25rem;align-items:start}'
    + '.ct-gallery .cap{font:700 .5625rem Bahnschrift,sans-serif;letter-spacing:.14em;color:var(--soft);margin:.625rem 0 .3125rem;text-transform:uppercase}'
    + '.ct-gallery .pb{padding:.5rem .75rem}';
  document.head.appendChild(css);
  draw();
  window.__ready = true;
}

export async function start({ S, queue, setUrls, setAct }) {
  const q = new URLSearchParams(location.search);
  const page = q.get('dev') || 'cockpit';
  if (page === 'controls') return controlsGallery();
  const flag = k => q.get(k) === '1';
  // (the party map's look, to try: &pm=yaw:-0.6,tilt:0.3,flatK:0.3,wireBoost:2.6,bloom:0.26,el:22)
  if (q.get('pm')) window.__partyOpts = Object.fromEntries(q.get('pm').split(',').map(kv => kv.split(':')).map(([k, v]) => [k, Number(v)]));
  let m = {};
  if (!flag('nodata')) {
    const res = await fetch(`../dev/${q.get('m') || DUMP[page] || 'cockpit'}.json`);
    m = await res.json();
  }
  const linked = q.get('linked') !== '0';
  const ui = {
    page: page === 'link' ? 'settings' : page, demo: true, version: 'PACK 14', linked,
    lights: [
      { key: 'words', label: 'GAME WORDS', text: 'READY', state: 'green', tip: 'The Spacetoads words are in the game text' },
      linked ? { key: 'discord', label: 'DISCORD', text: 'LINKED', state: 'green', tip: 'Linked as Toady McToadface' } : { key: 'discord', label: 'DISCORD', text: 'NOT LINKED', state: 'grey', tip: 'optional' },
      { key: 'live', label: 'LIVE DATA', text: 'ON', state: 'green', tip: 'from the game on this PC' },
      { key: 'radio', label: 'TOAD RADIO', text: 'OFF', state: 'grey', tip: 'switched off' }],
    tools: [
      { key: 'BAuto', text: 'AUTO', on: true, tip: 'Auto switch: on (press to turn it off)' },
      { key: 'BEdit', text: 'EDIT', tip: 'Edit panels: hide or show panels on this page' },
      { key: 'BPop', text: 'POP OUT', tip: 'Opens this page in a window of its own' },
      { key: 'BPin', text: 'PIN', tip: 'Pin on top' },
      { key: 'BScreen', text: 'SCREEN', tip: 'Move to the next screen' },
      { key: 'BLock', text: 'LOCK', tip: 'Cockpit lock: press to lock every button' }],
    settings: [
      { id: 'discord', title: 'DISCORD AND HELP CALLS', sub: 'your link, your help button, what your calls show', tiles: ['BLink', 'BHelp', 'BKind', 'BName', 'BStream'].map(tile) },
      { id: 'game', title: 'THE GAME', sub: 'the Spacetoads words in Star Citizen and the launcher tab', tiles: ['BCheck', 'BApply', 'BTab', 'BReadme'].map(tile) },
      { id: 'app', title: 'THIS APP', sub: 'live data, toad radio, demo', tiles: ['BLive', 'BRadio', 'BDemo'].map(tile) },
      { id: 'social', title: 'SOCIALS', sub: 'parties, emotes, who sees you online', tiles: ['BSocial', 'BSeen', 'BInvites'].map(tile) }],
    keys: { kind: '', open: false, sub: 'your help calls ask for any help' },
    mfd: { slots: (q.get('mfd') || 'power,config,diag,weapons').split(','), cfg: q.get('cfg') || 'flight' },
    // (to-do 2: &ctl=0 = MFD CONTROLS off, &lv=0 = no pips set yet, &rk=<key> = REPAIR ALL has a key, &fail=<id> = that press never takes)
    mfdctl: { on: q.get('ctl') !== '0', set: q.get('set') !== '0', seated: q.get('foot') === '1' ? false : true, press: {}, lv: q.get('lv') === '0' ? null : { 'power-weapons': 2, 'power-engines': 3, 'power-shields': 3, 'power-life': 1, 'power-sensors': 1, 'power-coolers': 2 },
      max: { 'power-weapons': 6, 'power-engines': 8, 'power-shields': 6, 'power-life': 2, 'power-sensors': 3, 'power-coolers': 4 },
      keys: Object.assign({ 'tg:power-plant': 'U', 'tg:power-weapons': 'P', 'tg:power-engines': 'I', 'tg:power-shields': 'O', 'pip:wpn:up': 'F5', 'pip:wpn:down': 'Left Alt+F5', 'pip:wpn:max': 'hold F5',
        'pip:thr:up': 'F6', 'pip:thr:down': 'Left Alt+F6', 'pip:thr:max': 'hold F6', 'pip:shd:up': 'F7', 'pip:shd:down': 'Left Alt+F7', 'pip:shd:max': 'hold F7', 'pip:reset': 'F8',
        'tl:coupled': 'C', 'tl:cruise': 'Left Alt+C', 'tl:gear': 'N', 'wg:1': 'Delete', 'wg:2': '\\', 'wg:3': "'", 'wg:4': ';' }, q.get('rk') ? { repair: q.get('rk') } : {}) },
    hidden: (q.get('hidden') || '').split(',').filter(Boolean),
    edit: flag('edit'), drawer: flag('drawer'), locked: flag('locked'),
    // (&card=<id>: that card in a window of its own, as POP OUT next to HIDE opens it)
    ...(q.get('card') ? { card: q.get('card'), pop: true, edit: false } : {}),
    radio: { base: q.get('radio') || '',  // Smart Citizen: the radio's address comes from the app (Anty's routing)
      vol: 60, station: 'rockblock' },
    linkPage: { on: page === 'link', code: '', state: 'Waiting for your code...', stateState: 'grey',
      what: 'Linking lets Toad Uplink send your help calls to the Spacetoads Discord and show you everyone else\'s. Nothing else about you is sent.' },
  };
  if (linked) ui.settings[0].tiles[0] = { key: 'BLink', label: 'UNLINK FROM DISCORD', pic: 'unlink', tip: 'Unlink from Discord' };
  if (flag('strips')) {
    ui.banner = { head: 'NEW', text: 'Toad Uplink pack 14: the new look, with the game\'s own 3D ships.', state: 'green', close: 'banner-x' };
    ui.update = { head: 'UPDATE', text: 'A new Toad Uplink is out: pack 15.', state: 'green', btn: { label: 'Get the update', key: 'BUpdate', main: true } };
    ui.words = { head: 'GAME WORDS', text: 'Star Citizen was updated: the Spacetoads words need adding again.', state: 'amber', btn: { label: 'Get the base text app', key: 'BWeb', main: true } };
    ui.note = { text: 'Copied the party code.', state: 'green' };
  }
  // (as the app does: the lock key reads LOCKED and lights up while the cockpit lock is on)
  const syncLock = u => { const t = u.tools.find(x => x.key === 'BLock'); if (t) { t.on = !!u.locked; t.text = u.locked ? 'LOCKED' : 'LOCK';
    t.tip = u.locked ? 'Cockpit lock is on: hold for a second (or right-click) to unlock' : 'Cockpit lock: press to lock every button'; } };
  syncLock(ui);
  S.m = m;
  S.ui = ui;
  // where the files are on this test server
  const kitOf = () => ((S.m.person && S.m.person._kit) || {});
  const picKinds = new Map();
  setUrls({
    modelUrl: (kind, key) => (kind === 'ship' ? `../thm/${variant(key)}.thm` : '../models-src/pilot/pilot.glb'),
    picUrl: id => {
      if (!picKinds.size) { const k = kitOf(); for (const it of [...(k.wear || []), ...(k.carry || [])]) { const p = picKind(it); if (p && it.pic) picKinds.set(it.pic, p); } }
      const p = picKinds.get(id);
      return p ? `../mock/${p}.png` : '';
    },
    figureItems: p => {
      const k = (p && p._kit) || {};
      if (!k.known || !k.any) return [];
      return (k.wear || []).filter(it => FIG[it.kind]).map(it => ({ url: '../models-src/pilot/items/' + FIG[it.kind][0], hide: FIG[it.kind][1] }));
    },
  });
  setAct(msg => {
    const { act: a, arg } = msg;
    console.log('press ' + JSON.stringify(msg));
    const u = S.ui;
    if (a === 'error') { console.error('page error: ' + arg); return; }
    if (['ready', 'typing', 'model', 'linktype'].includes(a)) return;
    if (a === 'page') { if (arg === 'contracts') u.drawer = !u.drawer; else { u.page = arg; u.linkPage.on = false; } }
    else if (a === 'tool') {
      if (arg === 'BEdit') u.edit = !u.edit;
      else if (arg === 'BLock') { u.locked = true; syncLock(u); }
      else { const t = u.tools.find(x => x.key === arg); if (t) t.on = !t.on; }
    }
    else if (a === 'unlock') { u.locked = false; syncLock(u); }
    else if (a === 'hide') { if (!u.hidden.includes(arg)) u.hidden.push(arg); }
    else if (a === 'show') u.hidden = u.hidden.filter(x => x !== arg);
    else if (a === 'btn' && arg === 'BEditDone') u.edit = false;
    else if (a === 'btn' && arg === 'BLink') u.linkPage.on = true;
    else if (a === 'btn' && arg === 'BBack') u.linkPage.on = false;
    else if (a === 'sel') u.selRef = arg;
    else if (a === 'mfd') { const i = MFD.indexOf(u.mfd.slots[arg.slot]); u.mfd.slots[arg.slot] = MFD[(i + arg.dir + MFD.length) % MFD.length]; }
    else if (a === 'mfdcfg') u.mfd.cfg = arg;
    else if (a === 'mfdk') {   // (to-do 2: a press goes 'PRESSED...', then the made-up game takes it 0.7 s later, or never with &fail=<id>)
      const c0 = u.mfdctl; c0.press = { ...c0.press, [arg]: 'wait' };
      setTimeout(() => {
        if (q.get('fail') === arg) c0.press[arg] = 'fail'; else delete c0.press[arg];
        const [kind, k, d] = String(arg).split(':');
        const flip = c => { const on = c.knob === 'on' || c.value === 'ON' || c.value === 'COUPLED'; c.knob = on ? 'off' : 'on'; c.value = k === 'coupled' ? (on ? 'DECOUPLED' : 'COUPLED') : (on ? 'OFF' : 'ON'); c.state = on ? (k === 'coupled' ? 'amber' : 'grey') : 'green'; };
        if (q.get('fail') !== arg && kind === 'tg') for (const mm of [S.m.power, S.m['scr-power']]) for (const c of ((mm && mm.cells) || [])) if (c.key === k) flip(c);
        if (q.get('fail') !== arg && kind === 'tl') { for (const c of [...((S.m.controls && S.m.controls.cells) || []), ...(((S.m['scr-config'] || {}).tabs || {}).flight || [])]) if (c.key === k) flip(c); }
        // (pips: nothing to change, the game never says them; 2026-12-08 night)
        queue();
      }, 700);
    }
    else if (a === 'key') {
      if (arg === 'call') u.keys.open = !u.keys.open;
      else if (arg !== 'onmyway') u.keys.kind = u.keys.kind === arg ? '' : arg;
    }
    else if (a === 'banner-x') u.banner = null;
    else if (a === 'note-x') u.note = null;
    else u.note = { text: `Pressed: ${a} ${arg === null ? '' : JSON.stringify(arg)}`, state: 'green' };
    queue();
  });
  queue();
}
