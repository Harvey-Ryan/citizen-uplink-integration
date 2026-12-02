"""Uploading the player's owned blueprints to ASOP (Qt-free).

The Owned set (``AppSettings.get_owned_items``) has many writers (the
tracker, a log scan, the overlay's live watch, Import, the starter seed,
the language renames), so this module never hooks them. Each sync compares
the Owned set with the last one it noted (``baseline``) and journals the
difference as changes, dated when they were noticed:

- the first sync for an account uploads the whole set as ``IMPORT``;
- later, an added name is ``owned: true`` and a removed one ``owned:
  false``, with the source the caller saw (``LOG`` after a scan, else
  ``MANUAL``).

Changes wait in ``pending`` until an upload takes up to
``BATCH_MAX`` of them as ``inflight`` with a new batch id. They leave the
journal only once ASOP has answered that batch (the "watermark moves only
after confirm" rule); a failed upload keeps the batch and the next sync
sends it again under the same id, which ASOP answers from its stored
receipt without writing twice. Names are sent as the caller maps them
(English where it can, so ASOP can match them to its blueprint list).
The journal belongs to one ASOP account: another one starts it again.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.utils.asop_link import AsopError, AsopSignedOut, request_json
from src.utils.atomic_io import atomic_write_text

logger = logging.getLogger(__name__)

STATE_FILE = "asop_blueprint_sync.json"
BATCH_MAX = 500  # ASOP's BLUEPRINT_BATCH_MAX
CHANNEL = "LIVE"  # the Owned set is shared by LIVE and HOTFIX, one progression
SOURCES = ("MANUAL", "LOG", "IMPORT")
# A batch ASOP refused as malformed is dropped rather than retried for ever.
_DROP_STATUSES = {400, 413, 422}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def empty_state(account: str) -> dict:
    return {"account": account, "baseline": None, "pending": [], "inflight": None}


def load_state(path: Path, account: str) -> dict:
    """The journal for *account*; a missing, unreadable or other account's
    journal starts again (the next sync uploads the whole set)."""
    try:
        state = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return empty_state(account)
    if not isinstance(state, dict) or state.get("account") != account:
        return empty_state(account)
    state.setdefault("baseline", None)
    state["pending"] = [c for c in state.get("pending") or [] if isinstance(c, dict)]
    inflight = state.get("inflight")
    state["inflight"] = inflight if isinstance(inflight, dict) and inflight.get("changes") else None
    return state


def save_state(path: Path, state: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(state, indent=1))


def note_owned(state: dict, owned: dict[str, str], when: str, source: str = "MANUAL") -> int:
    """Journal how *owned* ({name sent to ASOP: name shown}) differs from the
    baseline, dated *when*. Returns how many changes were added."""
    source = source if source in SOURCES else "MANUAL"
    names = set(owned)
    baseline = state.get("baseline")
    if baseline is None:
        changes = [(n, True) for n in sorted(names)]
        source = "IMPORT"
    else:
        before = set(baseline)
        changes = [(n, True) for n in sorted(names - before)] + [
            (n, False) for n in sorted(before - names)
        ]
    if not changes:
        return 0
    by_name = {c["name"]: c for c in state["pending"]}
    for name, is_owned in changes:
        # A newer change to the same name replaces one not yet sent.
        by_name[name] = {
            "name": name,
            "displayName": owned.get(name, name),
            "owned": is_owned,
            "changedAt": when,
            "source": source,
            "channel": CHANNEL,
        }
    state["pending"] = list(by_name.values())
    state["baseline"] = sorted(names)
    return len(changes)


def names_for_asop(owned, names_by_key: dict, english_table: dict | None) -> dict[str, str]:
    """``{name sent to ASOP: name shown}`` for the Owned set *owned*.

    ASOP matches names to its (English) blueprint list, so a name the
    loaded language shows is sent under its English name where the loc key
    leads to one: *names_by_key* is the loaded strings' ``{loc key: name}``
    (``blueprint_meta.item_name_sets``) and *english_table* the English
    base.ini's ``{name: loc keys}`` (``blueprint_meta.item_keys_by_name``),
    None when English is the loaded language or isn't cached. A name either
    side doesn't know is sent as shown. The baseline holds these sent
    names, so a language switch alone changes nothing on ASOP."""
    out: dict[str, str] = {}
    english_by_key: dict[str, str] = {}
    if english_table:
        for name, keys in english_table.items():
            for key in keys:
                english_by_key.setdefault(key, name)
    key_by_name = (
        {name: key for key, name in (names_by_key or {}).items()} if english_by_key else {}
    )
    for shown in sorted(owned):
        sent = english_by_key.get(key_by_name.get(shown, ""), shown)
        out.setdefault(sent, shown)
    return out


def english_table_of(tables: dict) -> dict | None:
    """The English base.ini's ``{name: loc keys}`` among a window's other
    language tables (``{path: (stamp, table)}``): English is the base.ini
    straight in a channel's ``cache`` folder, every other language is under
    ``cache/lang/<language>``."""
    for path, (_stamp, table) in (tables or {}).items():
        if Path(path).parent.name.lower() == "cache" and table:
            return table
    return None


def next_batch(state: dict, new_id=lambda: str(uuid.uuid4())) -> dict | None:
    """The batch to send: the unconfirmed one again, else up to
    ``BATCH_MAX`` pending changes under a new id. None when nothing waits."""
    if state.get("inflight"):
        return state["inflight"]
    if not state["pending"]:
        return None
    take, state["pending"] = state["pending"][:BATCH_MAX], state["pending"][BATCH_MAX:]
    state["inflight"] = {"batchId": new_id(), "changes": take}
    return state["inflight"]


def sync(
    state_path: Path,
    token: str,
    account: str,
    owned: dict[str, str] | None,
    source: str = "MANUAL",
    request=request_json,
    when: str | None = None,
    new_id=lambda: str(uuid.uuid4()),
) -> dict:
    """Note *owned* (None: note nothing, only send what waits) and send
    every waiting batch. Returns ``{"sent", "applied", "unresolved",
    "rejected", "pending"}``. The journal is saved after the note and after
    each confirmed batch, so a crash loses nothing. Raises
    :class:`AsopSignedOut` (the caller signs out) and :class:`AsopError`
    when ASOP can't be reached (the batch stays for the next sync)."""
    state = load_state(state_path, account)
    if owned is not None and note_owned(state, owned, when or now_iso(), source):
        save_state(state_path, state)
    totals = {"sent": 0, "applied": 0, "unresolved": 0, "rejected": 0}
    while (batch := next_batch(state, new_id)) is not None:
        save_state(state_path, state)  # the batch id is kept before it is sent
        try:
            result = request(
                "PUT",
                "/blueprints",
                token=token,
                body={"batchId": batch["batchId"], "changes": batch["changes"]},
            )
        except AsopSignedOut:
            raise
        except AsopError as exc:
            if exc.status not in _DROP_STATUSES:
                raise
            logger.warning(
                "ASOP refused %d blueprint changes (%s); they are dropped",
                len(batch["changes"]),
                exc,
            )
            result = {"rejected": [{"index": i} for i in range(len(batch["changes"]))]}
        state["inflight"] = None
        save_state(state_path, state)
        result = result if isinstance(result, dict) else {}
        rejected = result.get("rejected") or []
        for r in rejected[:5]:
            i = r.get("index") if isinstance(r, dict) else None
            name = (
                batch["changes"][i]["name"]
                if isinstance(i, int) and 0 <= i < len(batch["changes"])
                else "?"
            )
            logger.info(
                "ASOP did not take blueprint %r (%s)", name, (r or {}).get("error", "refused")
            )
        totals["sent"] += len(batch["changes"])
        totals["rejected"] += len(rejected)
        for key in ("applied", "unresolved"):
            try:
                totals[key] += int(result.get(key) or 0)
            except (TypeError, ValueError):
                pass
    totals["pending"] = len(state["pending"])
    return totals
