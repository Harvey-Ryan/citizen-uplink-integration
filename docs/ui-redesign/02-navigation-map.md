# Navigation map

## Before (main e312acc)

```mermaid
flowchart TD
  start([App start]) --> upd{Update check gate}
  upd --> mode{ui_mode}
  mode -->|simple| simple[Simple view<br/>Apply Enhancements / Switch to Advanced]
  mode -->|advanced| adv[Advanced window]
  simple -->|Switch to Advanced| adv
  adv --> tb[Toolbar: Apply, Editor, Help, Tutorial, Overlay, More menu]
  adv --> tabs[9 tabs]
  tabs --> t1[String Editor] & t2[Config] & t3[Enhancements] & t4[Blueprint Tracker] & t5[Overlay] & t6[Log] & t7[About] & t8[FAQ] & t9[Legal]
  t5 --> asopbox[ASOP Terminal box<br/>Sign in / Sign out, sync + alerts switches]
  asopbox -->|Sign in| dlg[Device-code dialog] -->|approved in browser| asopbox
  tb -->|Overlay| ov[Overlay running]
  t5 -->|Start Overlay| ov
  ov --> label[Scan label, click-through]
  ov --> banner[Alert banner, click-through]
  ov --> drawer[Drawer tabs]
  drawer --> d1[Blueprints] & d2[Minerals] & d3[Crafting] & d4[Events]
  d4 --> es{state}
  es --> so[Signed out → Sign in] & np[Needs permission → Sign in again] & ld[Loading] & off[Offline → Try again] & rdy[Ready: card + list + details + RSVP]
```

Depth to see the next op: 5 actions (open app → Overlay tab → Start Overlay →
drawer → Events tab). Loot and online players: not reachable.

## After (this redesign)

```mermaid
flowchart TD
  start([App start]) --> upd{Update check gate<br/>unchanged}
  upd --> tok{Saved ASOP token?}
  tok -->|no| login[Login screen<br/>one button: Sign in with ASOP]
  tok -->|yes, valid| home
  tok -->|401 on first call| expired[Login screen, 'session ended' note]
  login -->|Sign in| code[Code step, same device-code flow] -->|approved| home
  login -.->|Use offline tools| tools
  expired -->|Sign in| code
  home[Home<br/>Events · Loot rolls · In game now] --> rail
  rail[Left rail] --> home & tools[Tools<br/>String Editor, Config, Enhancements, Blueprints] & ovs[Overlay settings] & acct[Account<br/>sign out, sharing, presence opt-in] & about[About · Help · Legal]
  home -->|event row| evd[Event details + RSVP<br/>existing Events logic]
  ovrun[Overlay running] --> drawer2[Drawer: Home first, then Blueprints, Minerals, Crafting, Events]
```

Depth to see the next op, last loot and who is in game: 0 actions after
sign-in (Home is the landing screen), 1 action in game (drawer hotkey opens on
Home).
