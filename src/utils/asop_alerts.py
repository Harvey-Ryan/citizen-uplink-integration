"""ASOP's overlay alerts, read and queued for the banner (Qt-free).

ASOP works the alerts out when asked (``GET /api/desktop/alerts``): an event
the player signed up for starting soon (``event.starting``), a trade request
(``trade.request``) and a loot session opening (``loot.open``). The app asks
every ``POLL_S`` while the switch is on. The banner shows one alert at a
time for ``SHOW_S``, at most ``QUEUE_MAX`` wait behind it, and an alert is
acknowledged (``POST /alerts/ack``) once shown, so the player's other
devices don't show it again. An alert is shown once a session whatever the
ack's fate.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

KINDS = ("event.starting", "trade.request", "loot.open")
POLL_S = 60
SHOW_S = 8
QUEUE_MAX = 3
TITLE_MAX = 80
BODY_MAX = 160


@dataclass(frozen=True)
class OverlayAlert:
    id: str
    kind: str
    title: str
    body: str
    at: str
    expires_at: datetime


def _when(text) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_alerts(data) -> list[OverlayAlert]:
    """The usable alerts from ``/alerts``' data; anything malformed is left out."""
    out = []
    for a in data if isinstance(data, list) else ():
        if not isinstance(a, dict) or a.get("kind") not in KINDS:
            continue
        aid, title = a.get("id"), a.get("title")
        expires = _when(a.get("expiresAt"))
        if (
            not isinstance(aid, str)
            or not isinstance(title, str)
            or expires is None
            or expires.tzinfo is None
        ):
            continue
        body = a.get("body") if isinstance(a.get("body"), str) else ""
        out.append(
            OverlayAlert(
                aid[:200],
                a["kind"],
                title.strip()[:TITLE_MAX],
                body.strip()[:BODY_MAX],
                str(a.get("at") or ""),
                expires,
            )
        )
    return out


class AlertQueue:
    """Alerts waiting for the banner: new ones only, never expired, soonest
    first, at most ``QUEUE_MAX``."""

    def __init__(self, limit: int = QUEUE_MAX):
        self.limit = limit
        self._waiting: list[OverlayAlert] = []
        self._seen: set[str] = set()

    def offer(self, alerts, now: datetime) -> int:
        """Queue the alerts not seen before. Returns how many were queued."""
        added = 0
        for a in alerts:
            if (
                a.id in self._seen
                or a.expires_at <= now
                or any(w.id == a.id for w in self._waiting)
            ):
                continue
            self._waiting.append(a)
            added += 1
        self._waiting = [w for w in self._waiting if w.expires_at > now]
        self._waiting.sort(key=lambda w: (w.at, w.id))
        del self._waiting[self.limit :]
        return added

    def take(self, now: datetime) -> OverlayAlert | None:
        """The next alert to show (marked seen), or None."""
        while self._waiting:
            a = self._waiting.pop(0)
            if a.expires_at > now:
                self._seen.add(a.id)
                return a
        return None

    def __len__(self) -> int:
        return len(self._waiting)

    def clear(self) -> None:
        self._waiting.clear()
