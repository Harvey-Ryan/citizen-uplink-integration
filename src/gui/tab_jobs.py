"""The overlay's Jobs tab (docs/overlay-tabs/spec.md §1 Jobs, §3 W1, §4).

Three panels, in the order of the questions they answer:

1. **Open jobs you can take**: kind glyph, title, reward and where, the
   fill ("1/3"), and Take on the jobs ASOP says the reader can take.
2. **Your jobs**: the reader's posted jobs, their crew and fill ("2/2",
   "Full").
3. **Crewing**: the jobs the reader crews, with Leave on the open ones.

Everything else is the quiet "Open on ASOP" link. Rows and their order come
from ``asop_tabs.jobs_rows``; each panel's state from
``asop_tabs.tab_panel_state`` (Jobs goes stale at 10 minutes).

W1 (take, leave) never goes out from a key or a single click: the row asks
``TabPage.ask_confirm`` with a question naming the job and its server, the
ConfirmRow lapses after 10 s, and only its Confirm sends, with a fresh
``Idempotency-Key`` per confirm (``write_requested``). A sign-in without
``jobs:write`` gets "Sign in again to take jobs from the overlay" instead of
the confirm row (a persistent line says so, and Take/Leave are dropped, as
they are while ASOP refuses writes as not enabled). The result line shows
ASOP's ``auditRef`` ("Taken. Ref …") or the refusal in words (ASOP's own
for a 4xx it gave no code for), and the tab reads again.

``JobsFeed`` (owned by MainWindow, ``_jobs_feed``) polls ``/api/desktop/jobs``
every 120 s while a JobsPage shows, sends the writes and feeds every page.
A page is rebuilt only when what it shows changed; a tick otherwise moves
only its FreshnessLine, so a hold-F click is never lost to a rebuild. A tab
ASOP answers 404 ``not_enabled`` for is hidden with the drawer's
``set_tab_server_off`` and asked again once per ``/me`` interval.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from typing import Optional

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices

from src.gui import tab_page as tp
from src.gui.ui import tokens as t
from src.gui.ui.components import ListRow
from src.utils import asop_events, asop_home as h, asop_tabs as at
from src.utils.i18n import tr

logger = logging.getLogger(__name__)

TAB = "jobs"
# How long a result line ("Taken. Ref 7KQ2") stays.
RESULT_MS = 8_000
# The feed's tick while a JobsPage shows (asop_tabs.tab_due decides reads).
TICK_MS = 5_000
CLOSE_WAIT_MS = 22_000
# The result line's glyph: plain text, never colour alone (redesign §5).
RESULT_GLYPH = {"ok": t.GLYPH["ok"], "refused": t.GLYPH["error"], "sending": t.GLYPH["loading"],
                "needs_scope": t.GLYPH["needs_scope"]}
# Row action keys: "<kind>:<guild id>/<job id>".
ROW_TAKE, ROW_LEAVE, ROW_OPEN = at.JOB_TAKE + ":", at.JOB_LEAVE + ":", "open:"


def _job_key(job: at.Job) -> str:
    return f"{job.guild_id}/{job.id}"


def kind_glyph(kind: str) -> str:
    """A job kind's glyph (``tokens.GLYPH["job_<kind>"]``)."""
    return t.GLYPH.get(f"job_{kind.lower()}", t.GLYPH["job_other"])


class JobsPage(tp.TabPage):
    """The Jobs tab's page. ``set_model`` draws it; ``write_requested(action,
    guild id, job id, idempotency key)`` is the one place a write leaves it,
    and only from a confirmed ConfirmRow; ``write_done`` shows the result."""

    write_requested = pyqtSignal(str, str, str, str)

    def __init__(self, density: str = "compact", in_overlay: bool = True, parent=None):
        super().__init__(TAB, [(k, tr(f"tab_jobs.panel.{k}")) for k in at.JOBS_PANELS],
                         density, in_overlay, parent)
        self.setObjectName("uiTabPageJobs")
        self._jobs: dict[str, at.Job] = {}
        self._access = None
        self._drawn = None         # what the panels were last built from
        self.redraws = 0           # rebuilds (tests: a tick doesn't rebuild)
        self.can_write = True
        self.busy = False          # a write is out
        self.last_key = ""         # the last write's Idempotency-Key (tests)
        self.result_row: Optional[ListRow] = None
        self.result_kind = ""
        self.scope_row: Optional[ListRow] = None
        self._result_timer = QTimer(self)
        self._result_timer.setSingleShot(True)
        self._result_timer.timeout.connect(self.clear_result)
        self.action_requested.connect(self._on_action)
        self.write_confirmed.connect(self._on_confirmed)

    # ── Drawing ──────────────────────────────────────────────────────────

    def set_model(self, states: dict, access=None, can_write: bool = True,
                  scope_missing: bool = False, more_urls: Optional[dict] = None) -> bool:
        """Draw each panel from its ``PanelState`` (whose ``rows`` are
        ``asop_tabs.Job``, already capped). *access* names servers in the
        confirm question; *can_write* offers Take and Leave; *scope_missing*
        shows the persistent "Sign in again" line; *more_urls* is each
        panel's "+N more" link (``asop_tabs.jobs_more_url``).

        Rebuilds the panels only when what they show changed, and returns
        whether it did; otherwise only the FreshnessLine moves."""
        self._access = access
        more_urls = more_urls or {}
        drawn = (tuple((k, replace(states[k], age_s=None)) for k in at.JOBS_PANELS),
                 bool(can_write), bool(scope_missing), tuple(sorted(more_urls.items())))
        if drawn == self._drawn:
            self._draw_freshness(self.panels[self.first_panel()], states[self.first_panel()])
            return False
        self._drawn, self.can_write = drawn, bool(can_write)
        self.redraws += 1
        self._set_scope_line(scope_missing)
        self._jobs = {}
        for key in at.JOBS_PANELS:
            state = states[key]
            rows = [self._row(key, job) for job in state.rows]
            self.show_panel(key, state, rows, empty=tr(f"tab_jobs.empty.{key}"),
                            more_url=more_urls.get(key, ""))
        return True

    def _row(self, panel: str, job: at.Job) -> tp.RowSpec:
        self._jobs[_job_key(job)] = job
        fill = at.jobs_fill(job)
        status = tr(f"tab_jobs.status.{at.jobs_status_key(job)}")
        glyph = kind_glyph(job.kind)
        opens = ROW_OPEN + _job_key(job)
        if panel == "open":
            secondary = " · ".join(x for x in (job.reward, job.location, job.guild_tag) if x)
            if self.can_write and job.can_take:
                return tp.RowSpec(job.title, secondary, job.when_text, glyph,
                                  (fill, tr("tab_jobs.badge.take")), ROW_TAKE + _job_key(job))
            return tp.RowSpec(job.title, secondary, job.when_text, glyph, (fill,), opens)
        if panel == "posted":
            names = ", ".join(p.username for p in job.crew)
            secondary = tr("tab_jobs.crew", names=names) if names else tr("tab_jobs.no_crew")
            return tp.RowSpec(job.title, secondary, job.when_text, glyph, (fill, status), opens)
        secondary = " · ".join(
            x for x in (tr("tab_jobs.posted_by", name=job.poster.username), job.guild_tag) if x)
        if self.can_write and at.jobs_can_leave(job):
            return tp.RowSpec(job.title, secondary, job.when_text, glyph,
                              (fill, status, tr("tab_jobs.badge.leave")),
                              ROW_LEAVE + _job_key(job))
        return tp.RowSpec(job.title, secondary, job.when_text, glyph, (fill, status), opens)

    def _set_scope_line(self, missing: bool) -> None:
        """The sign-in lacks ``jobs:write``: one lasting line says so, and
        clicking it signs in again (spec §3 "needs-scope names it")."""
        if bool(missing) == (self.scope_row is not None):
            return
        if not missing:
            row, self.scope_row = self.scope_row, None
            row.hide()
            row.deleteLater()
            return
        row = ListRow(tr("tab_jobs.needs_write_scope"), glyph=t.GLYPH["needs_scope"],
                      actionable=True, density=self.density, in_overlay=self.in_overlay)
        row.setProperty("result", "needs_scope")
        row.activated.connect(lambda: self.action_requested.emit(
            self.first_panel(), tp.ACT_SIGN_IN_AGAIN))
        self._box.insertWidget(1 if self.result_row is not None else 0, row)
        row.show()
        self.scope_row = row

    def server_name(self, job: at.Job) -> str:
        server = self._access.server(job.guild_id) if self._access is not None else None
        return server.name if server is not None else (job.guild_tag or job.guild_id)

    # ── Rows and writes ──────────────────────────────────────────────────

    def _on_action(self, panel: str, key: str) -> None:
        for prefix, action in ((ROW_TAKE, at.JOB_TAKE), (ROW_LEAVE, at.JOB_LEAVE)):
            if key.startswith(prefix):
                job = self._jobs.get(key[len(prefix):])
                if job is not None:
                    self.request_write(panel, action, job)
                return
        if key.startswith(ROW_OPEN):
            job = self._jobs.get(key[len(ROW_OPEN):])
            url = (job.web_url if job is not None else "") or self.web_url
            if url:
                self.open_url.emit(url)

    def request_write(self, panel: str, action: str, job: at.Job) -> None:
        """Ask before *action* on *job*: the confirm row naming it, or the
        needs-scope line when the sign-in lacks ``jobs:write``. Take only
        when ASOP said ``canTake``; Leave only on an open job I crew."""
        if self.busy:
            return
        if action == at.JOB_TAKE and not job.can_take:
            return
        if action == at.JOB_LEAVE and not at.jobs_can_leave(job):
            return
        if not self.can_write:
            self.show_result("needs_scope", tr("tab_jobs.needs_write_scope"),
                             tp.ACT_SIGN_IN_AGAIN)
            return
        question = tr(f"tab_jobs.confirm.{action}", title=job.title,
                      server=self.server_name(job))
        self.ask_confirm(panel, question, (action, job),
                         confirm_text=tr(f"tab_jobs.confirm.{action}_button"))

    def _on_confirmed(self, panel: str, payload) -> None:
        if not payload or self.busy:
            return
        action, job = payload
        self.busy = True
        self.last_key = at.new_idempotency_key()  # fresh for every confirm
        self.show_result("sending", tr("tab_jobs.sending"), timeout=False)
        self.write_requested.emit(action, job.guild_id, job.id, self.last_key)

    def write_done(self, action: str, ok: bool, detail: str, text: str = "") -> None:
        """A write ended: *detail* is ASOP's ``auditRef`` on success, else the
        refusal word (``asop_tabs.jobs_refusal``); *text* is ASOP's own words
        (``asop_tabs.refusal_words``), shown for the word "server" and for
        "bad_request" (e.g. an Idempotency-Key reused for another change)."""
        self.busy = False
        if ok:
            self.show_result("ok", tr(f"tab_jobs.done.{action}", ref=detail))
            return
        if detail == "missing_scope":
            self.can_write = False
            self.show_result("needs_scope", tr("tab_jobs.refused.missing_scope"),
                             tp.ACT_SIGN_IN_AGAIN)
            return
        if detail == at.JOB_REFUSED_EXPIRED:
            self.show_result("refused", tr("tab_jobs.refused.expired"), tp.ACT_SIGN_IN)
            return
        if detail in (at.JOB_REFUSED_SERVER, "bad_request") and text:
            self.show_result("refused", text)
            return
        word = detail if detail in at.JOB_REFUSALS.values() or detail == "offline" else "failed"
        self.show_result("refused", tr(f"tab_jobs.refused.{word}"))

    # ── The result line ──────────────────────────────────────────────────

    def show_result(self, kind: str, text: str, action: str = "", timeout: bool = True) -> None:
        """One line at the top of the page: its glyph and words, and when
        *action* is set a click sends it (``ACT_SIGN_IN_AGAIN``)."""
        self.clear_result()
        row = ListRow(text, glyph=RESULT_GLYPH[kind], actionable=bool(action),
                      density=self.density, in_overlay=self.in_overlay)
        row.setProperty("result", kind)
        if action:
            row.activated.connect(lambda a=action: self.action_requested.emit(
                self.first_panel(), a))
        self._box.insertWidget(0, row)
        row.show()
        self.result_row, self.result_kind = row, kind
        if timeout:
            self._result_timer.start(RESULT_MS)

    def clear_result(self) -> None:
        self._result_timer.stop()
        row, self.result_row, self.result_kind = self.result_row, None, ""
        if row is not None:
            row.hide()
            row.deleteLater()

    def hideEvent(self, event):  # noqa: N802 (Qt's name)
        # A confirm row never outlives the tab showing it.
        self.drop_confirm()
        super().hideEvent(event)

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        for key, panel in self.panels.items():
            title = tr(f"tab_jobs.panel.{key}")
            panel.title.setText(title)
            panel.title.setAccessibleName(title)
        if self.scope_row is not None:
            self.scope_row.primary.setText(tr("tab_jobs.needs_write_scope"))
        self._drawn = None  # the next set_model rebuilds the rows' words


class JobsFeed(QObject):
    """The Jobs tab's reads and writes, owned by MainWindow (``_jobs_feed``).

    *window* is the MainWindow: the feed reads ``_asop_account`` and the
    ``/me`` access Home keeps (``_home_feed().access``), hides the tab with
    ``_sco_overlay.drawer.set_tab_server_off``, and calls
    ``_asop_signed_out_remotely``, ``_on_asop_sign_in``,
    ``_on_session_changed`` and ``_reap_worker``. *fetch_worker* and
    *write_worker* make the QThreads (``workers.AsopJobsFetchWorker`` and
    ``AsopJobWriteWorker``; tests pass their own)."""

    def __init__(self, window, fetch_worker=None, write_worker=None, access=None):
        super().__init__(window)
        from src.gui import workers
        self._w = window
        self._make_fetch = fetch_worker or workers.AsopJobsFetchWorker
        self._make_write = write_worker or workers.AsopJobWriteWorker
        self._access_of = access or (lambda: window._home_feed().access)
        self.pages: list[JobsPage] = []
        self.fetch = at.TabFetch()
        # ASOP refused a write for jobs:write (an old token): needs-scope
        # until a new sign-in, whatever the saved scope list says.
        self.write_scope_refused = False
        # ASOP refused a write as not enabled (DESKTOP_WRITES off): no
        # Take/Leave until the next /me interval or a new sign-in.
        self.writes_off_at = None
        self.read_again = False    # a read was asked while one ran
        self._token = None
        self._worker = None
        self._writer = None
        self._closed = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    # ── Pages ────────────────────────────────────────────────────────────

    def register(self, page: JobsPage) -> None:
        if page in self.pages:
            return
        self.pages.append(page)
        page.installEventFilter(self)
        page.action_requested.connect(self.on_action)
        page.open_url.connect(self.open_url)
        page.write_requested.connect(
            lambda action, guild, job, key, p=page: self.send_write(p, action, guild, job, key))
        page.set_web_url(_dashboard_url())
        self.refresh()

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide) and obj in self.pages:
            QTimer.singleShot(0, self._sync_timer)
        return False

    def visible(self) -> bool:
        self.pages = [p for p in self.pages if not sip.isdeleted(p)]
        return any(p.isVisible() for p in self.pages)

    def _sync_timer(self) -> None:
        """Tick every ``TICK_MS`` while a page shows; while ASOP has the tab
        switched off (hidden), one single shot at the ``/me`` interval."""
        if self._closed or self._account() is None:
            self._timer.stop()
            return
        if self.fetch.not_enabled:
            if not (self._timer.isActive() and self._timer.isSingleShot()):
                self._timer.stop()
                self._timer.setSingleShot(True)
                self._timer.start(h.POLL_S["me"] * 1000)
            return
        if self.visible():
            if not self._timer.isActive() or self._timer.isSingleShot():
                self._timer.stop()
                self._timer.setSingleShot(False)
                self._timer.start(TICK_MS)
                self._tick()
            return
        self._timer.stop()

    # ── State ────────────────────────────────────────────────────────────

    def _account(self):
        return getattr(self._w, "_asop_account", None)

    def access(self):
        try:
            return self._access_of()
        except Exception:  # noqa: BLE001 - no /me yet
            return None

    def states(self, density: str = "compact") -> dict:
        """Each panel's ``PanelState`` (``asop_tabs.tab_panel_state``)."""
        account, access, data = self._account(), self.access(), self.fetch.data
        now = asop_events.CLOCK.now()
        out = {}
        for key in at.JOBS_PANELS:
            rows = at.jobs_rows(data, key, access)
            out[key] = at.tab_panel_state(
                TAB, account=account, access=access, fetch=self.fetch, rows=rows, now=now,
                panel=key, density=density,
                hidden_by_server=data.hidden_guilds if data is not None else 0,
                unavailable_by_server=bool(data is not None and data.servers_unavailable))
        return out

    def more_urls(self) -> dict:
        """Each panel's "+N more" link, from all its rows (not only those shown)."""
        access, data = self.access(), self.fetch.data
        return {key: at.jobs_more_url(at.jobs_rows(data, key, access))
                for key in at.JOBS_PANELS}

    def writes_off(self) -> bool:
        if self.writes_off_at is None:
            return False
        age = (asop_events.CLOCK.now() - self.writes_off_at).total_seconds()
        if age >= h.POLL_S["me"]:
            self.writes_off_at = None
            return False
        return True

    def refresh(self, fetch: bool = False) -> None:
        """Redraw every page; read now when *fetch* and a page shows. A new
        or forgotten sign-in drops the last answer (and shows a tab ASOP
        had switched off, until it says so again)."""
        if self._closed:
            return
        self._check_token()
        if fetch and self._token is not None and self.visible():
            self._start()
        self._draw()
        self._sync_timer()

    def _check_token(self) -> None:
        account = self._account()
        token = None if account is None else account.get("token")
        if token != self._token:
            self._token = token
            self.fetch = at.TabFetch()
            self.write_scope_refused = False
            self.writes_off_at = None
            self._apply_server_off()

    def _draw(self) -> None:
        account, access = self._account(), self.access()
        scope_ok = (account is not None and at.jobs_can_write(account)
                    and not self.write_scope_refused)
        can_write = scope_ok and not self.writes_off()
        scope_missing = account is not None and not scope_ok and not self.fetch.missing_scope
        urls = self.more_urls()
        self.pages = [p for p in self.pages if not sip.isdeleted(p)]
        for page in self.pages:
            page.set_model(self.states(page.density), access, can_write, scope_missing, urls)

    def _apply_server_off(self) -> None:
        """Hide the drawer's Jobs tab while ASOP says 404 not_enabled, and
        show it again (in its place) once it doesn't: the drawer's one switch
        for that, which the settings cannot undo."""
        drawer = getattr(getattr(self._w, "_sco_overlay", None), "drawer", None)
        if drawer is not None and hasattr(drawer, "set_tab_server_off"):
            drawer.set_tab_server_off(TAB, self.fetch.not_enabled)

    # ── Reading ──────────────────────────────────────────────────────────

    def _tick(self) -> None:
        if self._closed:
            return
        self._check_token()
        now = asop_events.CLOCK.now()
        if self.fetch.not_enabled:
            # Hidden: no redraw, just ask ASOP again once due.
            if self._token is not None and at.tab_due(TAB, self.fetch, now, False):
                self._start()
            self._sync_timer()
            return
        if not self.visible():
            self._timer.stop()
            return
        self._draw()  # rebuilds only on a change; else the FreshnessLine
        if self._token is not None and at.tab_due(TAB, self.fetch, now, True):
            self._start()

    def _start(self) -> None:
        if self._token is None or self._closed:
            return
        if self._worker is not None:
            self.read_again = True  # read once the running one ends
            return
        self.read_again = False
        worker = self._make_fetch(self._token)
        worker.token = self._token
        worker.finished.connect(
            lambda outcome, data, w=worker: self._on_fetched(w, outcome, data))
        self._worker = worker
        self.fetch.in_flight = True
        worker.start()

    def _on_fetched(self, worker, outcome: str, data) -> None:
        if worker is not self._worker:
            return
        self._worker = None
        self._w._reap_worker(worker)
        if self._closed:
            return
        if worker.token != self._token:
            self.fetch.in_flight = False
            if self.read_again:
                self._start()
            return
        self.fetch = at.record(self.fetch, outcome, data, asop_events.CLOCK.now())
        if outcome == at.SIGNED_OUT_OUTCOME:
            self.fetch = replace(self.fetch, not_enabled=False)
            self._apply_server_off()
            self._w._asop_signed_out_remotely()
            return
        self._apply_server_off()
        again, self.read_again = self.read_again, False
        if self.fetch.not_enabled:
            self._sync_timer()
            return
        self.refresh()
        if again:
            self._start()

    # ── Writing (W1) ─────────────────────────────────────────────────────

    def send_write(self, page: JobsPage, action: str, guild_id: str, job_id: str,
                   key: str) -> None:
        """Send one confirmed W1. Only ``JobsPage.write_requested`` calls
        this, so a write always follows a ConfirmRow's Confirm."""
        if self._writer is not None or self._token is None or self._closed:
            page.write_done(action, False, "failed")
            return
        writer = self._make_write(self._token, action, guild_id, job_id, key)
        writer.finished.connect(
            lambda ok, detail, extra, w=writer, p=page: self._on_written(w, p, ok, detail, extra))
        self._writer = writer
        writer.action = action
        writer.start()

    def _on_written(self, writer, page: JobsPage, ok: bool, detail: str, extra=None) -> None:
        if writer is not self._writer:
            return
        self._writer = None
        self._w._reap_worker(writer)
        if self._closed:
            return
        usage = getattr(getattr(self._w, "_sco_overlay", None), "usage", None)
        if usage is not None:
            usage.write(f"job_{writer.action}", "ok" if ok else "refused")
        if not ok and detail == at.JOB_REFUSED_EXPIRED:
            page.write_done(writer.action, False, detail)
            self._w._asop_signed_out_remotely()
            return
        if ok and isinstance(extra, at.Job) and self.fetch.data is not None:
            # Show the job where it now is before the read below answers.
            self.fetch = replace(self.fetch, data=at.jobs_apply(self.fetch.data, extra))
        if not ok and detail == "missing_scope":
            self.write_scope_refused = True
        if not ok and detail == "not_enabled":
            self.writes_off_at = asop_events.CLOCK.now()
        page.write_done(writer.action, ok, detail, extra if isinstance(extra, str) else "")
        # Taken, left, refused or not reached (a timeout may have landed):
        # read again now, so the tab shows what is true.
        self._draw()
        self._start()

    # ── Actions ──────────────────────────────────────────────────────────

    def on_action(self, panel: str, key: str) -> None:
        if key in (tp.ACT_RETRY, tp.ACT_REFRESH):
            self._start()
        elif key == tp.ACT_SIGN_IN_AGAIN:
            from src.utils import asop_session
            self._w._on_session_changed(asop_session.REASON_NEEDS_SCOPE)
        elif key == tp.ACT_SIGN_IN:
            self._w._on_asop_sign_in()
        elif key == tp.ACT_OPEN_ASOP:
            self.open_url(_dashboard_url())
        elif key.startswith(tp.ACT_OPEN_SERVER):
            from src.gui.home_workers import server_url
            self.open_url(server_url(key[len(tp.ACT_OPEN_SERVER):]) + "/jobs")

    def open_url(self, url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))

    # ── Close ────────────────────────────────────────────────────────────

    def stop_for_close(self) -> None:
        """Stop polling and let a running read or write end (its own timeout
        bounds it); one still running after that is kept."""
        self._timer.stop()
        self._closed = True
        for worker in (self._worker, self._writer):
            if worker is not None and not worker.wait(CLOSE_WAIT_MS):
                logger.warning("ASOP: a jobs tab call still running at exit")


def _dashboard_url() -> str:
    from src.gui.home_workers import DASHBOARD_URL
    return DASHBOARD_URL


__all__ = ["JobsFeed", "JobsPage", "RESULT_MS", "TICK_MS", "kind_glyph"]
