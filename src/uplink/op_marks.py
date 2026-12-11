"""Op marks (chunk 10 part 3b): the org's ops and hangouts in the game text,
ported from Toad Uplink pack 30's star map marks and main menu line.

Toad read its quest list; here the ops are ASOP's events (the list the app
already keeps for the OPS view) and the notice and hangout are ASOP's org
notices (``GET /api/desktop/org-notices``, Bot Settings → In-Game Notice).

* Star map: an op's muster point names a station; that station's name gets
  " (TAG THU 8PM OP)" while the op is ahead (``days_ahead``) or under way
  (``keep_hours`` after its start). One mark per station, the soonest op
  first. A server's hangout gets " (TAG HANGOUT)" where no op is marked.
* Main menu: under the version line, today's ops, else the next one within
  ``next_days``, else "No ops this week"; then each server's live notice.

The text is built when Apply runs, so it says what was known then. Times are
this PC's own clock. Words and patterns are in ``words/game_words.json``
("places" and "menu"), the part's switch is ``game_words.OP_MARKS``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Optional

LB = "\\n"
_SAFE_DROP = re.compile(r"[<>\\{}%~]")
_NOT_LATIN = re.compile(r"[^\x20-\x7e -ÿ]")
NAME_MAX = 60
NOTICE_MAX = 120


@dataclass(frozen=True)
class Op:
    start: datetime  # aware
    name: str
    where: str  # the muster point, as the organisers typed it
    tag: str  # the host server's tag


@dataclass(frozen=True)
class OrgNotice:
    tag: str
    notice: str  # "" when none is live
    until: Optional[datetime]
    hangout: str  # "" when none is set


@dataclass(frozen=True)
class Ops:
    """What the app knew at Apply: ops that are not ended or cancelled."""

    now: datetime  # aware, ASOP's clock
    ops: tuple = ()
    notices: tuple = ()
    tz: Optional[tzinfo] = None  # None: this PC's zone


def owner_text(s: str) -> str:
    """Words someone typed on ASOP, made safe for the game's text file: one
    line of Latin letters, without the characters the game reads as codes."""
    s = re.sub(r"[\r\n\t]+", " ", s or "")
    s = _SAFE_DROP.sub("", _NOT_LATIN.sub("", s))
    return re.sub(r"\s{2,}", " ", s).strip()


def _game_text(s: str) -> str:
    return (s or "").replace("\r\n", LB).replace("\r", LB).replace("\n", LB)


def _expand(template: str, values: dict) -> str:
    out = template
    for k, v in values.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def clock(t: datetime) -> str:
    """8 PM, 8:30 PM."""
    h12 = t.hour % 12 or 12
    ap = "PM" if t.hour >= 12 else "AM"
    return f"{h12} {ap}" if t.minute == 0 else f"{h12}:{t.minute:02d} {ap}"


def find_word(text: str, word: str) -> int:
    """Where *word* starts in *text* as a whole word (case ignored), else -1."""
    if not text or not word:
        return -1
    lo, wl = text.lower(), word.lower()
    at = lo.find(wl)
    while at >= 0:
        end = at + len(wl)
        ok_l = at == 0 or not text[at - 1].isalnum()
        ok_r = end >= len(text) or not text[end].isalnum()
        if ok_l and ok_r:
            return at
        at = lo.find(wl, at + 1)
    return -1


# ------------------------------------------------------------------ star map


def _spots(merged: dict, places: dict) -> list:
    rx = re.compile(places["keys"], re.I)
    systems = [(n, re.compile(p, re.I)) for n, p in (places.get("systems") or {}).items()]
    out = []
    for k, v in merged.items():
        if not rx.search(k):
            continue
        name = (v or "").strip()
        if len(name) < 4:
            continue
        sys_name = next((n for n, r in systems if r.search(k)), None)
        out.append((k, name, sys_name))
    return out


def _system_of(where: str, places: dict) -> Optional[str]:
    names = list((places.get("systems") or {}).keys())
    if not names or not where:
        return None
    alt = "|".join(re.escape(n) for n in names)
    for pat in (r"\((" + alt + r")\)", r"\b(" + alt + r")\s+system\b"):
        m = re.search(pat, where, re.I)
        if m:
            return next(n for n in names if n.lower() == m.group(1).lower())
    return None


def _best_spot(where: str, spots: list) -> Optional[str]:
    best, best_at = None, None
    for _k, name, _s in spots:
        at = find_word(where, name)
        if at < 0:
            continue
        if best is None or at < best_at or (at == best_at and len(name) > len(best)):
            best, best_at = name, at
    return best


def _mark(merged: dict, spots: list, done: set, where: str, text: str, places: dict) -> int:
    best = _best_spot(where, spots)
    if best is None:
        return 0
    want_sys = _system_of(where, places)
    n = 0
    for k, name, sys_name in spots:
        if name.lower() != best.lower():
            continue
        if want_sys and sys_name and sys_name != want_sys:
            continue
        if k in done:
            continue
        done.add(k)
        merged[k] = merged[k] + text
        n += 1
    return n


def _tidy_mark(text: str) -> str:
    text = re.sub(r"\s{2,}", " ", text)
    return _game_text(re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", text)))


def add_place_marks(merged: dict, w: dict, ops: Ops) -> int:
    places = w.get("places") or {}
    if not places.get("keys"):
        return 0
    spots = _spots(merged, places)
    if not spots:
        return 0
    keep = timedelta(hours=float(places.get("keep_hours", 3)))
    ahead = timedelta(days=float(places.get("days_ahead", 7)))
    today = ops.now.astimezone(ops.tz).date()
    done: set = set()
    n = 0
    for op in sorted(ops.ops, key=lambda o: o.start):
        where = owner_text(op.where)
        if not where or op.start + keep <= ops.now or op.start > ops.now + ahead:
            continue
        local = op.start.astimezone(ops.tz)
        when = clock(local).replace(" ", "")
        if local.date() != today:
            when = local.strftime("%a").upper() + " " + when
        tag = owner_text(op.tag).upper()
        text = _tidy_mark(_expand(places.get("mark", ""), {"tag": tag, "when": when}))
        n += _mark(merged, spots, done, where, text, places)
    if places.get("hangout_mark"):
        for note in ops.notices:
            hangout = owner_text(note.hangout)
            if hangout:
                tag = owner_text(note.tag).upper()
                text = _tidy_mark(_expand(places["hangout_mark"], {"tag": tag}))
                n += _mark(merged, spots, done, hangout, text, places)
    return n


# ------------------------------------------------------------------ main menu


def menu_text(w: dict, ops: Ops) -> str:
    menu = w.get("menu") or {}
    now_local = ops.now.astimezone(ops.tz)
    today = now_local.date()

    def values(op: Op) -> dict:
        local = op.start.astimezone(ops.tz)
        name = owner_text(op.name)[:NAME_MAX].rstrip()
        return {"time": clock(local), "name": name, "day": local.strftime("%a"),
                "tag": owner_text(op.tag)}  # fmt: skip

    todays = sorted(
        (o for o in ops.ops if o.start.astimezone(ops.tz).date() == today), key=lambda o: o.start
    )
    if todays:
        events = menu.get("join", " + ").join(
            _expand(menu.get("event", ""), values(o)) for o in todays
        )
        text = _expand(menu.get("line", ""), {"events": events})
    else:
        limit = today + timedelta(days=int(menu.get("next_days", 7)))
        later = sorted(
            (o for o in ops.ops if today < o.start.astimezone(ops.tz).date() <= limit),
            key=lambda o: o.start,
        )
        text = _expand(menu.get("next", ""), values(later[0])) if later else menu.get("none", "")
    if menu.get("notice"):
        for note in ops.notices:
            words = owner_text(note.notice)[:NOTICE_MAX].rstrip()
            if words and (note.until is None or ops.now < note.until):
                text += _expand(menu["notice"], {"tag": owner_text(note.tag), "notice": words})
    return _game_text(text)


def add_menu_line(merged: dict, w: dict, ops: Ops) -> int:
    key = (w.get("menu") or {}).get("key")
    if not key or key not in merged:
        return 0
    text = menu_text(w, ops)
    if not text:
        return 0
    merged[key] = merged[key] + text
    return 1


def apply(merged: dict, w: dict, ops: Optional[Ops]) -> dict:
    """Star map marks and the main menu line, from what the app knew at Apply.
    Nothing without a snapshot (signed out, or the OPS module off)."""
    if ops is None:
        return {}
    return {"places": add_place_marks(merged, w, ops), "menu": add_menu_line(merged, w, ops)}


# ------------------------------------------------------------------ ASOP's org notices

# Read with the events list at most this often (no timer of its own).
NOTICES_EVERY_S = 30 * 60


def _when(text) -> Optional[datetime]:
    if not isinstance(text, str) or not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def parse_org_notices(data) -> Optional[tuple]:
    """``GET /org-notices``' answer as :class:`OrgNotice` rows, or None for
    an answer that is not one."""
    if not isinstance(data, dict) or not isinstance(data.get("servers"), list):
        return None
    out = []
    for s in data["servers"]:
        if not isinstance(s, dict):
            continue

        def text(key: str) -> str:
            v = s.get(key)
            return v if isinstance(v, str) else ""

        out.append(
            OrgNotice(
                tag=text("tag") or text("name"),
                notice=text("notice"),
                until=_when(s.get("noticeUntil")),
                hangout=text("hangout"),
            )
        )
    return tuple(out)


def fetch_org_notices(token: str, request) -> Optional[tuple]:
    """``GET /org-notices`` (scope ``events:read``); raises as *request* does."""
    return parse_org_notices(request("GET", "/org-notices", token=token))


def snapshot(events, notices, now: datetime, tz: Optional[tzinfo] = None) -> Optional[Ops]:
    """The :class:`Ops` for Apply from the app's events list
    (``asop_events.EventList``) and org notices, or None when the list was
    never read (signed out, the module off)."""
    if events is None:
        return None
    ops = tuple(
        Op(start=e.start, name=e.name, where=e.muster_point, tag=e.host_tag or e.host_name)
        for e in events.events
        if e.phase_at(now) not in ("ended", "cancelled")
    )
    return Ops(now=now, ops=ops, notices=tuple(notices or ()), tz=tz)
