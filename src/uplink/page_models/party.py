"""The page's party models (``panels.js``: ``partybar``, ``squads``, ``stage``,
``asks``, ``say``, ``social``; ``ops.js``: ``callouts``) from ``party.PartyView``.

Toad Uplink's helper built them (``toad-uplink.ps1``: ``Get-SocialModel``,
``Get-SocialMember``, ``Get-SocialPageModels``, ``Get-CalloutsModel``) from its
own server's ``social.json``. ASOP's party holds less than that server did:
no place, ship or game party per member, no friends, blocks or contracts, so
those parts of the page stay empty (``newData``, ``gp`` and ``report`` false,
``canInvite`` false until there is a friends list to invite from).

``ui`` is what only this PC knows: the member picked on the list or the map
(``sel``) and who SAY goes to (``say_to``), both page refs.
"""

from __future__ import annotations

from typing import Dict, Optional

from src.uplink import party as pm
from src.uplink.help_calls import READY
from src.utils import asop_party as ap

SEP = " · "
_STATE_ORDER = {"red": 0, "amber": 1, "green": 2, "grey": 3}
WHY = {
    "signed_out": "Parties need ASOP: sign in on the Account page.",
    "needs_sign_in": "Sign in to ASOP again (Account page) to use parties.",
    "server_off": "Parties aren't switched on in ASOP yet.",
    "offline": "ASOP can't be reached right now. Your party shows again once it answers.",
    "loading": "Loading your party from ASOP...",
}
EMOTE_TEXT = {"o7": "o7", "gg": "GG", "thanks": "THANKS", "hand": "NEED A HAND"}


def say_text(what: str) -> str:
    """A bubble's words: an emote, or a crew call (``call:<what>``, Toad's heading)."""
    if what.startswith("call:"):
        from src.uplink.popups import CALL_WORDS

        words = CALL_WORDS.get(what[5:])
        return words[0].upper() if words else what[5:].upper()
    return EMOTE_TEXT.get(what, what.upper())


def _worst(states) -> str:
    states = list(states)
    return min(states, key=lambda s: _STATE_ORDER.get(s, 3)) if states else "grey"


def _first(name: str) -> str:
    return (name or "").strip().split(" ")[0] if name else ""


def member_row(m: ap.Member, say: Optional[tuple] = None, now: float = 0.0) -> dict:
    """Toad's ``Get-SocialMember`` row from what ASOP sends."""
    gone = m.state == "gone"
    tag = tag_state = ""
    bits = []
    if gone:
        state = "grey"
        bits.append(
            f"not in the game ({m.gone_minutes} min)" if m.gone_minutes else "not in the game"
        )
    elif m.help:
        state, tag, tag_state = "red", "HELP", "red"
        bits.append("help call open")
    elif m.state == "away":
        state, tag, tag_state = "amber", "AWAY", "amber"
        bits.append("away from the game")
    else:
        state = "green"
        bits.append("in the game")
    row = {
        "ref": m.ref,
        "name": m.name,
        "you": m.you,
        "lead": m.leader,
        "ally": "",
        "line": SEP.join(bits),
        "state": state,
        "squad": f"SQUAD {m.squad}" if m.squad else "",
        "sq": m.squad,
        "holoState": state,
        "ship": "",
        "place": "",
        "system": "",
        "where": "",
        "hp": -1 if gone else m.health,
        "fu": -1 if gone else m.fuel,
        "tag": tag,
        "tagState": tag_state,
        "sline": bits[0] if gone else "",
        "gone": gone,
        "other": False,
        "wq": "",
        "path": "",
        "slead": m.squad_lead,
        "move": "",
        "mv": "",
        "b2": -1,
        "b2k": "",
        "stale": False,
        "ago": "",
        "game": "",
        "gameName": "",
        "gpAsk": -1,
    }
    if say is not None:
        _, what, to_you, until = say
        row["say"] = {
            "text": say_text(what),
            "toYou": to_you,
            "until": int((time_ms_now() + (until - now) * 1000)),
        }
    return row


def time_ms_now() -> int:
    import time

    return int(time.time() * 1000)


def _squads(rows) -> list:
    out = []
    for sk in (*ap.SQUADS, ""):
        members = [r for r in rows if r["sq"] == sk]
        if not members:
            continue
        lead = next((_first(r["name"]) for r in members if r["slead"]), "") if sk else ""
        out.append(
            {
                "sq": sk,
                "name": f"SQUAD {sk}" if sk else "NO SQUAD",
                "where": "",
                "lead": lead,
                "state": _worst(r["state"] for r in members),
                "members": members,
            }
        )
    return out


def models(
    view: Optional["pm.PartyView"],
    ui: Optional[Dict[str, str]] = None,
    on: bool = True,
    now: float = 0.0,
) -> Dict[str, dict]:
    """Every party model the SOCIAL page reads, by name."""
    ui = ui or {}
    ready = on and view is not None and view.status == READY
    why = (
        ""
        if ready
        else (
            "Parties are switched off (Modules tab)."
            if not on
            else WHY.get(view.status if view is not None else "loading", WHY["offline"])
        )
    )
    party = view.party if ready else None
    says = {s[0]: s for s in (view.says if ready else ())}
    rows = [member_row(m, says.get(m.ref), now) for m in (party.members if party else ())]
    lead_name = next((r["name"] for r in rows if r["lead"]), "")
    pa = None
    if party is not None:
        pa = {
            "code": party.code,
            "private": party.private,
            "lead": party.you_lead,
            "count": len(rows),
            "max": party.max,
            "canInvite": False,
            "sqLeads": True,
            "leadSquad": party.lead_squad,
            "sqMax": 6,
            "canEnd": party.you_lead,
            "newData": False,
            "gp": False,
            "gpIn": 0,
            "gpYou": "",
            "gpLeadsToo": False,
            "doing": [],
        }
    asked = {"code": view.asked} if ready and view.asked else None
    asks = [
        {"id": a.id, "kind": a.kind, "from": a.from_name, "code": "", "ref": ""}
        for a in (view.asks if ready else ())
    ]
    sel = ui.get("sel", "")
    if not any(r["ref"] == sel for r in rows):
        sel = ""
    in_p = party is not None
    squads = _squads(rows)
    note = view.note if view is not None else ""

    out: Dict[str, dict] = {}
    out["partybar"] = {
        "title": "",
        "sub": note,
        "state": "amber" if asked else ("green" if ready else "grey"),
        "can": ready,
        "why": why,
        "party": pa,
        "asked": asked,
        "leadName": lead_name,
        "nextOp": None,
        "opSoon": False,
        "canJoin": False,
    }
    n_asks = len(asks)
    out["asks"] = {
        "title": "ASKS FOR YOU",
        "state": "amber",
        "asks": asks,
        "asked": asked,
        "sub": (
            f"{n_asks} waiting for you"
            if n_asks > 1
            else "1 waiting for you" if n_asks else "waiting for a leader" if asked else ""
        ),
        "on": ready and bool(n_asks or asked),
    }
    n_sq = len([s for s in squads if s["sq"]])
    out["squads"] = {
        "title": "SQUADS",
        "state": _worst(r["state"] for r in rows) if in_p else "grey",
        "sub": (
            ("no squads yet" if not n_sq else "1 squad" if n_sq == 1 else f"{n_sq} squads")
            if in_p
            else ""
        ),
        "squads": squads,
        "party": pa,
        "inParty": in_p,
        "can": ready,
        "why": why,
        "selRef": sel,
        "report": False,
    }
    here = len([r for r in rows if not r["gone"]])
    gone = len(rows) - here
    out["stage"] = {
        "title": "PARTY MAP",
        "sub": "where your party is",
        "state": "green" if in_p else "grey",
        "right": f"{here} IN THE GAME" if in_p and here else "",
        "inParty": in_p,
        "can": ready,
        "why": why or ("Where your party is shows once the game says." if in_p else ""),
        "members": rows,
        "sel": next((r for r in rows if r["ref"] == sel), None),
        "selRef": sel,
        "demo": False,
        "picRev": 0,
        "place": {"inGame": here, "gone": gone} if in_p else None,
        "lead": bool(pa and pa["lead"]),
    }
    say_to = ui.get("say_to", "")
    one = next((r for r in rows if r["ref"] == say_to and not r["you"]), None)
    pick_row = (
        next((r for r in rows if r["ref"] == sel and not r["you"] and not r["gone"]), None) or one
    )
    out["say"] = {
        "title": f"SAY TO {one['name'].upper()}" if one else "SAY TO YOUR PARTY",
        "sub": "pops up in their game only" if one else "pops up in their game",
        "state": "green",
        "on": ready and in_p,
        "to": {
            "cur": one["ref"] if one else "party",
            "pick": {"ref": pick_row["ref"], "name": pick_row["name"]} if pick_row else None,
        },
    }
    out["callouts"] = (
        callouts_model(view, rows, pa, now)
        if ready
        else {"title": "CALLOUTS", "sub": "", "state": "green", "on": False}
    )
    out["social"] = {
        "title": "SOCIAL",
        "sub": f"party {party.code}" if party else "not in a party",
        "state": (
            _worst([r["state"] for r in rows] + (["amber"] if asks or asked else []))
            if ready
            else "grey"
        ),
        "can": ready,
        "party": pa,
        "members": rows,
        "squads": squads,
        "asks": asks,
        "asked": asked,
        "why": why if not ready else ("" if in_p else "Not in a party."),
        "hint": "NEW PARTY makes one (COPY CODE, then give it to friends); "
        "JOIN takes a code from a friend.",
    }
    return out


def _ago(seconds: float) -> str:
    s = max(0, int(seconds))
    return "just now" if s < 10 else f"{s} s ago" if s < 120 else f"{s // 60} min ago"


def _to_text(to: str) -> str:
    return "to everyone" if to == "all" else f"to squad {to}"


def callouts_model(view, rows, pa, now: float) -> dict:
    """Toad's ``Get-CalloutsModel``: the leader sends to everyone or a squad, a squad
    lead to their own squad, everyone else sees the last two they got."""
    m = {"title": "CALLOUTS", "sub": "", "state": "green", "on": False}
    if pa is None:
        return m
    count = {"all": len(rows), **{q: len([r for r in rows if r["sq"] == q]) for q in ap.SQUADS}}
    my_sq = next((r["sq"] for r in rows if r["you"]), "")
    role = "leader" if pa["lead"] else "lead" if pa["leadSquad"] else "member"
    m.update(
        on=True,
        role=role,
        calls=[
            {"id": k, "label": label, "tip": f'Pops up in their game for 8 seconds: "{line}"'}
            for k, (label, line) in ap.CALLOUTS.items()
        ],
    )
    log = list(view.callouts)
    if role == "member":
        got = [c for c in log if not c.you][-2:][::-1]
        m["got"] = [
            {
                "what": ap.CALLOUTS[c.what][0],
                "line": (
                    f"Get to {_first(c.from_name)} and fly in formation."
                    if c.what == "form-on-me"
                    else ap.CALLOUTS[c.what][1]
                ),
                "from": c.from_name,
                "toText": _to_text(c.to),
                "ago": _ago(now - c.at),
            }
            for c in got
        ]
        m["sub"] = f"squad {my_sq}{SEP}from your leads" if my_sq else "from your leads"
        m["note"] = (
            "Only the party leader and squad leads send callouts. "
            "Each one pops up in your game for 8 seconds."
        )
        return m
    own = [c for c in log if c.you]
    if own:
        c = own[-1]
        m["sent"] = {
            "id": c.what,
            "to": c.to,
            "what": ap.CALLOUTS[c.what][0],
            "toText": _to_text(c.to),
            "ago": _ago(now - c.at),
            "seen": "",
            "away": "",
        }
    if role == "leader":
        keys = [{"to": "all", "label": "Everyone", "n": count["all"]}]
        keys += [{"to": q, "label": f"Squad {q}", "n": count[q]} for q in "ABCD"]
        keys += [{"to": q, "label": f"Squad {q}", "n": count[q]} for q in "EF" if count[q]]
        m.update(
            keys=keys,
            defTo=my_sq if my_sq and count.get(my_sq, 0) > 1 else "all",
            sub="you lead the party",
        )
    else:
        ls = pa["leadSquad"]
        names = [_first(r["name"]) for r in rows if not r["you"] and r["sq"] == ls]
        m.update(
            lock={"to": ls, "label": f"SQUAD {ls} ONLY", "names": ", ".join(names)},
            sub=f"you lead squad {ls}",
        )
    return m


__all__ = ["models", "member_row", "callouts_model", "WHY", "EMOTE_TEXT"]
