"""Scan signatures from ASOP's live list, for the overlay's decoder.

Qt-free. ASOP (asop.f919.org) publishes every deposit's signature from the
game files at ``/api/game-tools/mining`` and its members' approved fixes at
``/api/corrections/live`` (the same two RockCrawler reads). With the Overlay
tab's ``asop_signatures`` switch on, ``AsopSignatureFetchWorker`` fetches
them, applies the fixes, keeps the result in a disk cache and hands
:func:`rows_from_signatures`'s rows to ``mining_signatures.set_signature_rows``.
Offline, the cache is used; with no cache, the built-in table stays.

Nothing about the player is sent: two plain GETs with a generic User-Agent.
The Battaglia ``[RS ####]`` tag keeps the built-in table either way.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
from pathlib import Path

from src.utils.atomic_io import atomic_write_text
from src.utils.mining_signatures import ORE_SIGNATURES, OTHER_SIGNATURES, SignatureRow

logger = logging.getLogger(__name__)

ASOP_BASE_URL = "https://asop.f919.org"
MINING_URL = ASOP_BASE_URL + "/api/game-tools/mining"
CORRECTIONS_URL = ASOP_BASE_URL + "/api/corrections/live"
USER_AGENT = "SmartCitizen-Overlay"
FETCH_TIMEOUT_S = 10
# A cache younger than this is used without asking ASOP again.
CACHE_FRESH_S = 60 * 60
CACHE_FILE = "asop_mining_signatures.json"

# ASOP's method -> the overlay's kind for deposits that are not ship ore.
METHOD_KINDS = {"hand": "fps", "roc": "roc", "salvage": "salvage"}
# ASOP's ore spellings that differ from the ``ORE_SIGNATURES`` keys.
ORE_ALIASES = {"aluminum": "aluminium", "savrilium": "savrillium"}


def ore_kind(rock: str) -> str:
    """The overlay's kind for one of ASOP's ship rocks: "Gold (Ore)" ->
    "gold", "Raw Silicon" -> "silicon", "Hephaestanite (R)" ->
    "hephaestanite". An ore the built-in table lacks keeps its own name."""
    name = re.sub(r"\s*\([^)]*\)\s*$", "", rock).strip().lower()
    name = re.sub(r"^raw\s+", "", name)
    return ORE_ALIASES.get(name, name)


def apply_corrections(sigs: list[dict], corrections: list) -> int:
    """Apply members' approved fixes (kind ``rock-signature``, keyed
    ``"<rock>|<method>"``), as ASOP's website does. Returns how many changed."""
    by_key = {f"{s['rock']}|{s['method']}": s for s in sigs}
    changed = 0
    for c in corrections if isinstance(corrections, list) else ():
        if not isinstance(c, dict) or c.get("kind") != "rock-signature":
            continue
        if c.get("field") not in ("signature", "maxCluster"):
            continue
        target = by_key.get(str(c.get("recordKey")))
        try:
            value = int(c.get("value"))
        except (TypeError, ValueError):
            continue
        if target is not None and value > 0:
            target[c["field"]] = value
            changed += 1
    return changed


def parse_mining(payload) -> list[dict]:
    """The signature list from ``/api/game-tools/mining``'s answer, with
    anything malformed left out. Raises ValueError when nothing is usable."""
    data = payload.get("data") if isinstance(payload, dict) else None
    out = []
    for s in (data or {}).get("signatures") or []:
        if not isinstance(s, dict) or not isinstance(s.get("rock"), str):
            continue
        try:
            signature = int(s.get("signature") or 0)
            most = int(s.get("maxCluster") or 0)
        except (TypeError, ValueError):
            continue
        if signature > 0:
            out.append(
                {
                    "rock": s["rock"],
                    "method": str(s.get("method") or "ship"),
                    "signature": signature,
                    "maxCluster": most or None,
                }
            )
    if not out:
        raise ValueError("ASOP returned no signatures")
    return out


def rows_from_signatures(sigs: list[dict]) -> list[SignatureRow]:
    """Decoder rows (kind, base, largest count) from ASOP's signatures.

    Ship rocks become their ore's kind and hand gems, ROC gems and salvage
    the overlay's ``fps``, ``roc`` and ``salvage``, so watched ores and the
    salvage alert keep working. A row without a largest count takes the
    built-in one for its kind, else 1. Unknown methods are left out.
    """
    built_in = {**ORE_SIGNATURES, **OTHER_SIGNATURES}
    rows: set[SignatureRow] = set()
    for s in sigs:
        method = s.get("method") or "ship"
        kind = ore_kind(s["rock"]) if method == "ship" else METHOD_KINDS.get(method)
        if not kind:
            continue
        most = s.get("maxCluster") or built_in.get(kind, (0, 1))[1]
        rows.add((kind, int(s["signature"]), int(most)))
    return sorted(rows, key=lambda r: (r[1], r[0], r[2]))


def _get_json(url: str, timeout: float):
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(
        req, timeout=timeout
    ) as r:  # noqa: S310 - fixed https URLs
        return json.loads(r.read().decode("utf-8"))


def fetch_table(get_json=_get_json, timeout: float = FETCH_TIMEOUT_S) -> dict:
    """ASOP's list with its live fixes applied, as a cacheable dict.

    A failure to read the fixes keeps the game values (they still decode);
    a failure to read the list raises.
    """
    payload = get_json(MINING_URL, timeout)
    sigs = parse_mining(payload)
    fixed = None
    try:
        live = get_json(CORRECTIONS_URL, timeout)
        fixed = apply_corrections(
            sigs, ((live or {}).get("data") or {}).get("corrections") or []
        )
    except Exception as exc:  # noqa: BLE001 - fixes are a bonus
        logger.info("SCO: ASOP corrections unavailable (%s); using game values", exc)
    build = (payload.get("data") or {}).get("build")
    return {
        "build": build if isinstance(build, (str, dict)) else None,
        "fetched_at": time.time(),
        "corrections": fixed,
        "signatures": sigs,
    }


def load_cache(path: Path) -> dict | None:
    """The cached table, or None when there is none or it can't be read."""
    try:
        table = json.loads(path.read_text("utf-8"))
        parse_mining({"data": table})
        return table
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def save_cache(path: Path, table: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(table, indent=1))


def cache_is_fresh(table: dict | None, now: float | None = None) -> bool:
    if not table:
        return False
    try:
        age = (time.time() if now is None else now) - float(
            table.get("fetched_at") or 0
        )
    except (TypeError, ValueError):
        return False
    return 0 <= age < CACHE_FRESH_S


def resolve_table(
    cache_path: Path, fetch=fetch_table, now: float | None = None
) -> tuple[dict | None, str]:
    """The table to decode with and where it came from: ``"asop"`` (just
    fetched, and cached), ``"cache"`` (fresh, or ASOP unreachable) or
    ``"builtin"`` (no cache and ASOP unreachable: the caller keeps the
    built-in table)."""
    cached = load_cache(cache_path)
    if cache_is_fresh(cached, now):
        return cached, "cache"
    try:
        table = fetch()
    except Exception as exc:  # noqa: BLE001 - offline is normal
        logger.info("SCO: ASOP signature list unavailable (%s)", exc)
        return (cached, "cache") if cached else (None, "builtin")
    try:
        save_cache(cache_path, table)
    except OSError as exc:
        logger.warning("SCO: could not cache ASOP's signature list: %s", exc)
    return table, "asop"
