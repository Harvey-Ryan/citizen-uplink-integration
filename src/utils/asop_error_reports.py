"""Error reports to ASOP (Qt-free).

With the Account page's *Send error reports to ASOP* switch on (off by
default) and the player signed in, each error the app logs (an ERROR or
CRITICAL record) and each crash goes to ASOP's own error log
(``POST /api/desktop/errors``, ASOP v1.71.0), stored under the player's
account so ASOP's Your data lists and deletes it.

What is sent: the error's message, its Python traceback, its kind
(``error`` or ``crash``), ASOP's ref when the error came from one of its
answers (``AsopError.ref``) and the app's version. Never the log file, the
player's files or settings. Before anything leaves:

- ASOP tokens and device codes are masked (``asop_link.redact``);
- the Windows account name is cut from paths (``scrub``: ``C:\\Users\\<name>``
  becomes ``C:\\Users\\~``, and the home folder however it is spelled);
- one kind of error goes once a session (its message with numbers and quoted
  text folded, and its innermost frame), at most ``MAX_PER_SESSION`` in all.

Sending runs on one daemon thread, so a record never waits on the network;
a failed send is dropped (logged at DEBUG only, so it can't report itself).
"""

from __future__ import annotations

import logging
import queue
import re
import sys
import threading
import traceback
from pathlib import Path
from typing import Callable

from src.utils import asop_link, edition

logger = logging.getLogger(__name__)

PATH = "/errors"
MAX_PER_SESSION = 20
# What ASOP keeps of each field (routes/desktopErrors.ts); cut here too, so
# nothing longer leaves the PC.
MESSAGE_MAX = 2000
STACK_MAX = 8000
# How long a crash waits for its report before the app's own crash handling goes on.
CRASH_FLUSH_S = 3.0
SEND_TIMEOUT_S = 10

KIND_ERROR = "error"
KIND_CRASH = "crash"

# Loggers whose records are never sent: this module (a failed send must not
# report itself) and the link (its refusals are INFO, but stay out anyway).
_QUIET_LOGGERS = (__name__, asop_link.__name__)

_USERS_RE = re.compile(
    r"([A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+)[^\\/\"'\r\n]+", re.IGNORECASE)
_HOME_RE = re.compile(r"(/(?:home|Users)/)[^/\"'\s]+")
_FOLD_RE = re.compile(r"\d+|'[^']*'|\"[^\"]*\"")


def scrub(text: str, home: str | None = None) -> str:
    """*text* without tokens and without the Windows account name in paths."""
    text = asop_link.redact(text or "")
    home = str(Path.home()) if home is None else home
    if home and len(home) > 3:
        text = re.sub(re.escape(home), "~", text, flags=re.IGNORECASE)
    text = _USERS_RE.sub(r"\1~", text)
    return _HOME_RE.sub(r"\1~", text)


def _innermost_frame(exc_info) -> str:
    tb = exc_info[2] if exc_info else None
    frames = traceback.extract_tb(tb) if tb is not None else []
    return f"{frames[-1].name}@{Path(frames[-1].filename).stem}" if frames else ""


def _kind_key(message: str, exc_info) -> str:
    return _FOLD_RE.sub("#", message)[:200] + "|" + _innermost_frame(exc_info)


def build_report(message: str, exc_info=None, kind: str = KIND_ERROR,
                 home: str | None = None) -> dict:
    """The body ASOP is sent for one error."""
    stack = ""
    if exc_info and exc_info[0] is not None:
        stack = "".join(traceback.format_exception(*exc_info))
    exc = exc_info[1] if exc_info else None
    ref = getattr(exc, "ref", "") if isinstance(exc, asop_link.AsopError) else ""
    body = {
        "message": scrub(message, home)[:MESSAGE_MAX] or "(no message)",
        "kind": kind,
        "version": edition.get_edition_version(),
    }
    if stack:
        # Keep the end: the innermost frames and the error line are what matter.
        body["stack"] = scrub(stack, home)[-STACK_MAX:]
    if ref:
        body["ref"] = ref
    return body


class ErrorReporter(logging.Handler):
    """Sends the app's errors to ASOP while *token_source* gives a token.

    *token_source* is asked on every record, from any thread; it answers the
    signed-in token only while the switch is on, else None (nothing is sent
    or kept). *send* is ``asop_link.request_json``'s shape, for tests."""

    def __init__(self, token_source: Callable[[], str | None], send=None):
        super().__init__(level=logging.ERROR)
        self._token_source = token_source
        self._send = send or asop_link.request_json
        self._lock = threading.Lock()
        self._seen: set[str] = set()
        self._queue: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None

    # ── what is reported ──────────────────────────────────────────────────

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith(_QUIET_LOGGERS):
            return
        try:
            self.report(record.getMessage(), record.exc_info)
        except Exception:  # noqa: BLE001 - a log handler must never raise
            pass

    def report(self, message: str, exc_info=None, kind: str = KIND_ERROR) -> bool:
        """Queue one error; False when it is not sent (off, signed out, seen
        or over the session's limit)."""
        token = self._token()
        if not token:
            return False
        key = _kind_key(message, exc_info)
        with self._lock:
            if key in self._seen or len(self._seen) >= MAX_PER_SESSION:
                return False
            self._seen.add(key)
        self._queue.put((token, build_report(message, exc_info, kind)))
        self._ensure_thread()
        return True

    def report_crash(self, exc_type, exc_value, exc_tb) -> None:
        """A crash (an uncaught exception): queued, then waited for up to
        ``CRASH_FLUSH_S`` so the report leaves before the app may end."""
        message = f"{exc_type.__name__}: {exc_value}"
        if self.report(message, (exc_type, exc_value, exc_tb), KIND_CRASH):
            self.flush_queue(CRASH_FLUSH_S)

    def _token(self) -> str | None:
        try:
            return self._token_source() or None
        except Exception:  # noqa: BLE001 - asked from any thread, during shutdown too
            return None

    # ── sending ───────────────────────────────────────────────────────────

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run, name="AsopErrorReports", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        while True:
            token, body = self._queue.get()
            try:
                self._send("POST", PATH, token, body, timeout=SEND_TIMEOUT_S)
            except Exception as exc:  # noqa: BLE001 - dropped; never reported again
                logger.debug("Error report not sent: %s", exc)
            finally:
                self._queue.task_done()

    def flush_queue(self, timeout: float) -> bool:
        """Wait up to *timeout* seconds for queued reports; True when none is left."""
        done = threading.Event()

        def wait():
            self._queue.join()
            done.set()

        threading.Thread(target=wait, daemon=True).start()
        return done.wait(timeout)


_installed: ErrorReporter | None = None


def install(token_source: Callable[[], str | None], send=None) -> ErrorReporter:
    """Add the reporter to the root logger and to the crash hooks, once.

    Called by MainWindow after the crash handler is in place, so a crash is
    reported first and then handled (dump, dialog) as before."""
    global _installed
    if _installed is not None:
        # A later window (tests make several) takes over where the token comes from.
        _installed._token_source = token_source
        return _installed
    reporter = ErrorReporter(token_source, send)
    logging.getLogger().addHandler(reporter)
    main_hook, thread_hook = sys.excepthook, threading.excepthook

    def excepthook(exc_type, exc_value, exc_tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            reporter.report_crash(exc_type, exc_value, exc_tb)
        main_hook(exc_type, exc_value, exc_tb)

    def thread_excepthook(args):
        if not issubclass(args.exc_type, SystemExit):
            reporter.report_crash(args.exc_type, args.exc_value, args.exc_traceback)
        thread_hook(args)

    sys.excepthook, threading.excepthook = excepthook, thread_excepthook
    _installed = reporter
    return reporter
