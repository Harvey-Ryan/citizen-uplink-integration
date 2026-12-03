"""Home's ASOP traffic: the fetch worker, the presence heartbeat worker, and
``HomeFeed``, which polls while a HomeView shows and feeds every HomeView.

Spec: docs/ui-redesign/03-spec.md §5 to §7. The Events panel reuses the
list MainWindow reads for the drawer (``_asop_events`` and friends): Home
asks ``MainWindow._fetch_asop_events`` for it when it is due and never reads
``/events`` itself. Loot, presence and ``/me`` are read here.

Polling (spec §7): while any registered HomeView is visible, a tick every
``TICK_MS`` reads each panel that is due (``asop_home.due``: events 60 s,
loot 120 s, players 30 s, ``/me`` 10 min). With none visible the tick stops,
so nothing is read for Home. The heartbeat is separate: it runs while signed
in, whatever shows (``asop_presence``).
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QEvent, QObject, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices

from src.gui.workers import ASOP_OK, ASOP_SIGNED_OUT, _asop_events_outcome
from src.utils import asop_events, asop_home
from src.utils.asop_signatures import ASOP_BASE_URL
from src.utils.settings import AppSettings

logger = logging.getLogger(__name__)

TICK_MS = 5_000
# Closing waits this long for a running read and for the final heartbeat.
CLOSE_WAIT_MS = 22_000
DASHBOARD_URL = ASOP_BASE_URL + "/dashboard"


def server_url(guild_id: str) -> str:
    from urllib.parse import quote
    return f"{DASHBOARD_URL}/servers/{quote(guild_id, safe='')}"


class AsopHomeFetchWorker(QThread):
    """Read one of Home's answers (``asop_home.FETCHERS``: "me", "loot",
    "players"). ``finished(outcome, data)`` fires once: ``ASOP_OK`` with the
    parsed answer (the clock learned from it), or ``ASOP_SIGNED_OUT``,
    ``ASOP_NEEDS_PERMISSION`` (403 missing_scope), ``ASOP_OFFLINE`` or
    ``ASOP_FAILED`` with None."""

    finished = pyqtSignal(str, object)

    def __init__(self, token: str, what: str, request=None):
        super().__init__()
        self._token, self.what = token, what
        self._request = request

    def run(self):
        from src.utils import asop_link
        request = self._request or asop_link.request_json
        try:
            data = asop_home.FETCHERS[self.what](self._token, request)
        except Exception as exc:  # noqa: BLE001 - offline is normal
            outcome = _asop_events_outcome(exc)
            log = logger.info if hasattr(exc, "status") else logger.warning
            log("ASOP: home %s not read (%s): %s", self.what, outcome, exc)
            self.finished.emit(outcome, None)
            return
        self.finished.emit(ASOP_OK, data)


class PresenceHeartbeatWorker(QThread):
    """Runs ``asop_presence.HeartbeatLoop`` until ``stop()`` (which sends the
    final ``inGame: false`` when one is owed). ``signed_out`` on a 401,
    ``missing_scope`` on a 403 for an old token; the loop then ends."""

    signed_out = pyqtSignal()
    missing_scope = pyqtSignal()

    def __init__(self, token: str, sharing: bool, request=None, is_running=None,
                 interval: float | None = None):
        super().__init__()
        from src.utils import asop_link, asop_presence, shader_cache
        self.token = token
        self.loop = asop_presence.HeartbeatLoop(
            token, request or asop_link.request_json,
            is_running or shader_cache.is_star_citizen_running,
            interval if interval is not None else asop_presence.HEARTBEAT_S,
            on_signed_out=self.signed_out.emit, on_missing_scope=self.missing_scope.emit)
        self.loop.update(signed_in=True, sharing=sharing)

    def set_sharing(self, sharing: bool) -> None:
        self.loop.update(sharing=sharing)

    def stop(self) -> None:
        self.loop.stop()

    def run(self):
        self.loop.run()


class HomeFeed(QObject):
    """Home's state and polling, owned by MainWindow (``_home_feed``).

    *window* is the MainWindow: the feed reads its account and events list
    and calls ``_fetch_asop_events``, ``_asop_signed_out_remotely``,
    ``_on_asop_sign_in``, ``_on_session_changed``, ``_show_page`` and
    ``_reap_worker``."""

    def __init__(self, window):
        super().__init__(window)
        self._w = window
        self.views: list = []
        self.account_view = None
        self.me = asop_home.Fetch()
        self.loot = asop_home.Fetch()
        self.players = asop_home.Fetch()
        self.access: asop_home.Access | None = None
        # The last /me that Discord fully answered: kept when a newer one
        # says serversUnavailable, so a busy Discord never empties Home.
        self._good_access: asop_home.Access | None = None
        self.expired = False
        self.presence_write_missing = False
        self._token = None
        self._workers: dict[str, AsopHomeFetchWorker] = {}
        self._heartbeat: PresenceHeartbeatWorker | None = None
        self._ending: list = []
        self._closed = False
        # When Home last asked for the events list (failures wait before retrying).
        self._events_tried_at = None
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)

    # ── Views ────────────────────────────────────────────────────────────

    def register(self, view) -> None:
        if view in self.views:
            return
        self.views.append(view)
        view.installEventFilter(self)
        view.action_requested.connect(self.on_action)
        view.open_event.connect(self.on_open_event)
        self._draw(view)
        self._sync_timer()

    def set_account_view(self, view) -> None:
        self.account_view = view
        view.sharing_changed.connect(self.set_sharing)
        self._draw_account()

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide) and obj in self.views:
            QTimer.singleShot(0, self._sync_timer)
        return False

    def visible(self) -> bool:
        return any(v.isVisible() for v in self.views)

    def _sync_timer(self) -> None:
        if self._closed:
            return
        if self.visible() and self._account() is not None:
            if not self._timer.isActive():
                self._timer.start()
                self._tick()
        else:
            self._timer.stop()

    # ── State ────────────────────────────────────────────────────────────

    def _account(self):
        return getattr(self._w, "_asop_account", None)

    def events_fetch(self) -> asop_home.Fetch:
        w = self._w
        return asop_home.Fetch(
            data=getattr(w, "_asop_events", None),
            loaded_at=getattr(w, "_asop_events_loaded_at", None),
            failed=bool(getattr(w, "_asop_events_failed", False)),
            missing_scope=bool(getattr(w, "_asop_events_missing_scope", False)),
            in_flight=getattr(w, "_asop_events_worker", None) is not None,
            tried_at=self._events_tried_at,
        )

    def model(self, density: str = "comfortable") -> asop_home.HomeModel:
        return asop_home.build_home(
            account=self._account(), access=self.access, events=self.events_fetch(),
            loot=self.loot, players=self.players, now=asop_events.CLOCK.now(),
            expired=self.expired, sharing=AppSettings.get_asop_presence_sharing(),
            density=density)

    def note_expired(self) -> None:
        """A 401 anywhere: the panels say the session ended, not signed out."""
        self.expired = True

    def _account_changed(self, account) -> None:
        self._token = None if account is None else account.get("token")
        self.me, self.loot, self.players = (asop_home.Fetch() for _ in range(3))
        self.access = None
        self._good_access = None
        self.presence_write_missing = False
        if account is not None:
            self.expired = False
        self._sync_heartbeat()
        self._sync_timer()

    def refresh(self, fetch: bool = False) -> None:
        if self._closed:
            return
        account = self._account()
        token = None if account is None else account.get("token")
        if token != self._token:
            self._account_changed(account)
            if account is not None:
                # The tiers feed the Account page too, so /me is read even
                # while no Home shows; the panels wait until one does.
                self._start("me")
        if fetch and account is not None and self.visible():
            self._fetch_due(force=True)
        for view in self.views:
            self._draw(view)
        self._draw_account()

    def _draw(self, view) -> None:
        view.set_model(self.model(getattr(view, "density", "comfortable")))

    def _draw_account(self) -> None:
        if self.account_view is None:
            return
        account = self._account()
        self.account_view.set_account(
            None if account is None else str(account.get("username") or ""),
            self.access, AppSettings.get_asop_presence_sharing(),
            needs_scope=self.presence_write_missing or (
                account is not None
                and not asop_home.has_scope(account, asop_home.PRESENCE_WRITE_SCOPE)))

    # ── Fetching ─────────────────────────────────────────────────────────

    def _tick(self) -> None:
        if not self.visible():
            self._timer.stop()
            return
        self._fetch_due()
        for view in self.views:
            self._draw(view)

    def _fetch_due(self, force: bool = False) -> None:
        account = self._account()
        if account is None or self._closed or getattr(self._w, "_close_committed", False):
            return
        now = asop_events.CLOCK.now()
        if force or asop_home.due("me", self.me, now):
            self._start("me")
        for name, fetch in (("loot", self.loot), ("players", self.players)):
            if not asop_home.has_scope(account, asop_home.PANEL_SCOPE[name]):
                continue
            if force or asop_home.due(name, fetch, now):
                self._start(name)
        events = self.events_fetch()
        if not events.in_flight and (force or asop_home.due("events", events, now)):
            self._events_tried_at = now
            self._w._fetch_asop_events()

    def fetch_now(self, panel: str) -> None:
        if panel == "events":
            self._w._fetch_asop_events()
        elif panel in ("loot", "players"):
            self._start(panel)

    def _fetch_of(self, what: str) -> asop_home.Fetch:
        return {"me": self.me, "loot": self.loot, "players": self.players}[what]

    def _start(self, what: str) -> None:
        if what in self._workers or self._token is None:
            return
        worker = AsopHomeFetchWorker(self._token, what)
        worker.token = self._token
        worker.finished.connect(
            lambda outcome, data, w=worker: self._on_fetched(w, outcome, data))
        self._workers[what] = worker
        self._fetch_of(what).in_flight = True
        worker.start()

    def _on_fetched(self, worker, outcome: str, data) -> None:
        from src.gui.workers import ASOP_NEEDS_PERMISSION
        what = worker.what
        if self._workers.get(what) is not worker:
            return
        del self._workers[what]
        self._w._reap_worker(worker)
        if self._closed or worker.token != self._token:
            return
        fetch = self._fetch_of(what)
        fetch.in_flight = False
        fetch.tried_at = asop_events.CLOCK.now()
        if outcome == ASOP_SIGNED_OUT:
            self.note_expired()
            self._w._asop_signed_out_remotely()
            return
        if outcome == ASOP_NEEDS_PERMISSION:
            fetch.missing_scope = True
        elif outcome == ASOP_OK:
            fetch.data, fetch.loaded_at = data, asop_events.CLOCK.now()
            fetch.failed = fetch.missing_scope = False
            if what == "me":
                self._take_access(data)
        else:
            fetch.failed = True
        self.refresh()

    def _take_access(self, access: asop_home.Access) -> None:
        """A new /me. One that says serversUnavailable keeps the last full
        list (flagged, so the panels note it); with none yet it is used as
        it is (no servers then reads "Discord is busy", never "outsider")."""
        from dataclasses import replace
        if access.servers_unavailable and self._good_access is not None:
            self.access = replace(self._good_access, scopes=access.scopes,
                                  servers_unavailable=True)
            return
        self.access = access
        if not access.servers_unavailable:
            self._good_access = access

    # ── Presence ─────────────────────────────────────────────────────────

    def set_sharing(self, sharing: bool) -> None:
        AppSettings.set_asop_presence_sharing(sharing)
        if self._heartbeat is not None:
            self._heartbeat.set_sharing(sharing)
        self.refresh()

    def _sync_heartbeat(self) -> None:
        hb = self._heartbeat
        if hb is not None and hb.token != self._token:
            self._end_heartbeat()
            hb = None
        if hb is None and self._token and not self._closed:
            hb = PresenceHeartbeatWorker(self._token, AppSettings.get_asop_presence_sharing())
            hb.signed_out.connect(lambda w=hb: self._on_heartbeat_signed_out(w))
            hb.missing_scope.connect(lambda w=hb: self._on_heartbeat_missing_scope(w))
            hb.finished.connect(lambda w=hb: self._on_heartbeat_ended(w))
            self._heartbeat = hb
            hb.start()

    def _end_heartbeat(self) -> None:
        hb, self._heartbeat = self._heartbeat, None
        if hb is not None:
            hb.stop()  # its thread sends the final inGame:false when owed
            self._ending.append(hb)

    def _on_heartbeat_ended(self, worker) -> None:
        if worker in self._ending:
            self._ending.remove(worker)
        elif worker is self._heartbeat:
            self._heartbeat = None
        else:
            return
        self._w._reap_worker(worker)

    def _on_heartbeat_signed_out(self, worker) -> None:
        if worker is self._heartbeat and not self._closed:
            self.note_expired()
            self._w._asop_signed_out_remotely()

    def _on_heartbeat_missing_scope(self, worker) -> None:
        if worker is self._heartbeat:
            self.presence_write_missing = True
            self._draw_account()

    # ── Actions ──────────────────────────────────────────────────────────

    def on_action(self, panel: str, key: str) -> None:
        if key in ("retry", "refresh"):
            if self.access is not None and self.access.servers_unavailable:
                self._start("me")  # Discord was busy: ask for the servers again
            self.fetch_now(panel)
        elif key == "sign_in_again":
            # Login with the needs-scope note; its button starts the sign-in.
            from src.utils import asop_session
            self._w._on_session_changed(asop_session.REASON_NEEDS_SCOPE)
        elif key == "sign_in":
            self._w._on_asop_sign_in()
        elif key in ("open_calendar", "open_loot", "open_asop"):
            QDesktopServices.openUrl(QUrl(DASHBOARD_URL))
        elif key.startswith("open_server:"):
            QDesktopServices.openUrl(QUrl(server_url(key.split(":", 1)[1])))
        elif key == "share":
            self.set_sharing(True)
        elif key == "account":
            self._w._show_page("account")
        self.refresh()

    def on_open_event(self, guild_id: str, event_id: str) -> None:
        events = getattr(self._w, "_asop_events", None)
        hit = next((e for e in (events.events if events else ())
                    if e.id == event_id and e.guild_id == guild_id), None)
        url = (hit.web_url if hit is not None else None) or server_url(guild_id)
        QDesktopServices.openUrl(QUrl(url))

    # ── Close ────────────────────────────────────────────────────────────

    def stop_for_close(self) -> None:
        """Stop polling, send the final heartbeat, and let each read still
        running end (its own timeout bounds it). One still running after
        that is kept, so Qt never destroys a live thread."""
        self._timer.stop()
        self._end_heartbeat()
        self._closed = True
        for what, worker in list(self._workers.items()):
            if worker.wait(CLOSE_WAIT_MS):
                self._workers.pop(what, None)
            else:
                logger.warning("ASOP: home %s read still running at exit", what)
        for worker in list(self._ending):
            if worker.wait(CLOSE_WAIT_MS):
                self._ending.remove(worker)
            else:
                logger.warning("ASOP: the presence heartbeat still running at exit")
