"""Smart Citizen's link to an ASOP Terminal account (Qt-free).

ASOP (asop.f919.org) lets a desktop app sign in with a device code: the app
asks for a code (``POST /api/desktop/device/start``), the player approves it
on ASOP's website, and the app's poll (``POST /api/desktop/device/token``)
then gets one bearer token (``asopd_...``) that works only under
``/api/desktop``. With it the app uploads the player's owned blueprints
(``PUT /blueprints``, see ``asop_blueprint_sync``) and reads overlay alerts
(``GET /alerts``, ``POST /alerts/ack``).

The token is a password for those routes, so:

- it is kept only in :class:`TokenStore`'s file, encrypted with Windows'
  DPAPI for the signed-in Windows user, never in the settings (so Export
  Settings can't carry it) and never in the portable build's config.json;
- it is never logged: :func:`install_log_redaction` masks anything shaped
  like one in every log record, whatever handler writes it;
- the website address the player is sent to is built here, never taken
  from the server's answer.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from src.utils import edition
from src.utils.asop_signatures import ASOP_BASE_URL
from src.utils.atomic_io import atomic_writer

logger = logging.getLogger(__name__)

DESKTOP_API_URL = ASOP_BASE_URL + "/api/desktop"
LINK_PAGE_URL = ASOP_BASE_URL + "/dashboard/link"
# The app and its version (ASOPOverlay/3.0.1-asop.1), so ASOP's logs can tell
# releases apart. Nothing about the player.
USER_AGENT = f"{edition.USER_AGENT_PRODUCT}/{edition.get_edition_version()}"
# ASOP gives every request a ref (its X-Request-Id header, "Ref XXXXXX" on the
# website), stored with any error it records. Failures carry it (AsopError.ref)
# and are logged with it, so a support log leads to ASOP's own record.
REQUEST_ID_HEADER = "X-Request-Id"
REQUEST_TIMEOUT_S = 15
TOKEN_FILE = "asop_token.bin"
# Ties the DPAPI blob to this use, so another program's blob can't be passed off as ours.
DPAPI_ENTROPY = b"Smart Citizen / ASOP desktop token"
# The device-code poll: never faster than ASOP asks, never slower than this.
MAX_POLL_INTERVAL_S = 30

# Anything shaped like an ASOP desktop token (asopd_) or device code (asopdc_).
_SECRET_RE = re.compile(r"asopd(?:c)?_[A-Za-z0-9_-]+")


def redact(text: str) -> str:
    """*text* with every ASOP token or device code masked."""
    return _SECRET_RE.sub(lambda m: m.group(0).split("_", 1)[0] + "_[hidden]", text)


_redaction_installed = False


def install_log_redaction() -> None:
    """Mask ASOP secrets in every log record from now on, whichever handler
    (console, Log tab, error box, crash dump, log export) writes it. Done
    once, through the record factory, so a handler added later is covered."""
    global _redaction_installed
    if _redaction_installed:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - a bad format is the handler's to report
            return record
        if "asopd" in message:
            record.msg, record.args = redact(message), ()
        return record

    logging.setLogRecordFactory(factory)
    _redaction_installed = True


class AsopError(Exception):
    """ASOP answered with an error (``status``) or could not be reached (0)."""

    def __init__(self, status: int, message: str, code: str = "", ref: str = ""):
        super().__init__(redact(message))
        self.status = status
        # ASOP's machine-readable reason, when it sent one (e.g. "missing_scope").
        self.code = code
        # ASOP's ref for the request (REQUEST_ID_HEADER), when it answered.
        self.ref = ref


def _ref_of(headers) -> str:
    """ASOP's ref from a response's headers: short, letters and digits only."""
    try:
        value = (headers or {}).get(REQUEST_ID_HEADER) or ""
    except Exception:  # noqa: BLE001 - a stand-in response without headers
        return ""
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9-]{1,40}", value) else ""


class AsopSignedOut(AsopError):
    """The token no longer works (401): signed out on the website, idle for
    90 days or replaced. The app forgets it and asks the player to sign in."""


Request = Callable[..., object]


def request_json(
    method: str,
    path: str,
    token: str | None = None,
    body=None,
    timeout: float = REQUEST_TIMEOUT_S,
    opener=urllib.request.urlopen,
    headers: dict | None = None,
):
    """One call to ``/api/desktop<path>``; returns the answer's ``data``.

    *headers* adds request headers (the writes' ``Idempotency-Key``); it never
    replaces the app's own User-Agent, Accept, Content-Type or Authorization.

    Raises :class:`AsopSignedOut` on 401 and :class:`AsopError` on any other
    failure, with ASOP's own message when it sent one."""
    data = None if body is None else json.dumps(body).encode("utf-8")
    sent = dict(headers or {})
    sent.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    if data is not None:
        sent["Content-Type"] = "application/json"
    if token:
        sent["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(DESKTOP_API_URL + path, data=data, headers=sent, method=method)
    try:
        with opener(req, timeout=timeout) as r:  # noqa: S310 - fixed https address
            ok_ref = _ref_of(getattr(r, "headers", None))
            payload = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        message, code = f"HTTP {exc.code}", ""
        try:
            answer = json.loads(exc.read().decode("utf-8"))
            message = answer.get("error") or message
            code = answer.get("code") if isinstance(answer.get("code"), str) else ""
        except Exception:  # noqa: BLE001 - keep the status line
            pass
        ref = _ref_of(exc.headers)
        logger.info("ASOP: %s %s answered %s%s%s", method, path.split("?", 1)[0], exc.code,
                    f" ({code[:40]})" if code else "", f", Ref {ref}" if ref else "")
        raise (AsopSignedOut if exc.code == 401 else AsopError)(
            exc.code, str(message), code[:40], ref) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise AsopError(0, f"ASOP could not be reached ({exc})") from None
    if not isinstance(payload, dict) or payload.get("success") is False:
        raise AsopError(
            200, str((payload or {}).get("error") or "ASOP sent an answer the app can't read"),
            ref=ok_ref,
        )
    return payload.get("data")


# ── Sign-in (device code) ────────────────────────────────────────────────────


def link_page_url(user_code: str) -> str:
    """The ASOP page that approves *user_code*, built here, never taken from
    the server's answer, so the app only ever opens ASOP's own address."""
    return f"{LINK_PAGE_URL}?code={urllib.parse.quote(user_code)}"


def start_link(label: str, app_version: str, request: Request = request_json) -> dict:
    """Ask for a sign-in code. Returns ``deviceCode`` (kept, never shown),
    ``userCode`` (shown), ``interval`` and ``expiresIn`` (seconds)."""
    data = request("POST", "/device/start", body={"label": label, "appVersion": app_version})
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("deviceCode"), str)
        or not isinstance(data.get("userCode"), str)
    ):
        raise AsopError(200, "ASOP sent no sign-in code")
    try:
        interval = int(data.get("interval") or 5)
        expires = int(data.get("expiresIn") or 600)
    except (TypeError, ValueError):
        interval, expires = 5, 600
    return {
        "deviceCode": data["deviceCode"],
        "userCode": data["userCode"],
        "interval": min(max(interval, 1), MAX_POLL_INTERVAL_S),
        "expiresIn": max(expires, 1),
    }


# poll_link's outcomes
LINK_PENDING, LINK_DENIED, LINK_EXPIRED, LINK_OK = "pending", "denied", "expired", "ok"


def poll_link(device_code: str, request: Request = request_json) -> tuple[str, dict | str]:
    """Whether the code was approved yet: ``(LINK_OK, account)`` with the
    token, ``(LINK_PENDING, "")``, or ``(LINK_DENIED | LINK_EXPIRED,
    ASOP's message)``. Raises :class:`AsopError` for anything else (offline)."""
    try:
        data = request("POST", "/device/token", body={"deviceCode": device_code})
    except AsopError as exc:
        if exc.status == 428:
            return LINK_PENDING, ""
        if exc.status == 403:
            return LINK_DENIED, str(exc)
        if exc.status == 410:
            return LINK_EXPIRED, str(exc)
        raise
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.startswith("asopd_"):
        raise AsopError(200, "ASOP sent no token")
    account = {
        "token": token,
        "deviceId": str(data.get("deviceId") or ""),
        "discordId": str(data.get("discordId") or ""),
        "username": str(data.get("username") or ""),
    }
    # The scopes ASOP gave this token, so the panels can tell an old sign-in
    # from a new one without asking (asop_events.has_events_scopes).
    scopes = data.get("scopes")
    if isinstance(scopes, list):
        account["scopes"] = [s for s in scopes if isinstance(s, str)]
    return LINK_OK, account


def sign_out(token: str, request: Request = request_json) -> None:
    """Revoke the token on ASOP. A token that already stopped working is
    signed out already, so 401 is fine."""
    try:
        request("POST", "/sign-out", token=token, body={})
    except AsopSignedOut:
        pass


# ── Token store ──────────────────────────────────────────────────────────────


def _dpapi():
    """``(protect, unprotect)`` with Windows' DPAPI for the current user, or
    ``(None, None)`` off Windows."""
    if sys.platform != "win32":
        return None, None
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ui_forbidden = 0x1

    def blob(data: bytes) -> DataBlob:
        buf = ctypes.create_string_buffer(data, len(data))
        b = DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        b._buf = buf  # keep the buffer alive with the struct
        return b

    def run(fn, data: bytes) -> bytes:
        out = DataBlob()
        entropy = blob(DPAPI_ENTROPY)
        if not fn(
            ctypes.byref(blob(data)),
            None,
            ctypes.byref(entropy),
            None,
            None,
            ui_forbidden,
            ctypes.byref(out),
        ):
            raise OSError(ctypes.get_last_error(), "DPAPI refused")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel32.LocalFree(out.pbData)

    def protect(data: bytes) -> bytes:
        return run(lambda i, d, e, r, p, f, o: crypt32.CryptProtectData(i, d, e, r, p, f, o), data)

    def unprotect(data: bytes) -> bytes:
        return run(
            lambda i, d, e, r, p, f, o: crypt32.CryptUnprotectData(i, None, e, r, p, f, o), data
        )

    return protect, unprotect


class TokenStore:
    """The signed-in account (token, Discord id, name), encrypted on disk.

    *protect*/*unprotect* default to DPAPI. With neither (not Windows) the
    account is kept in memory only, for the session. A blob another Windows
    user or machine made can't be read and reads as signed out, so a
    portable copy carried to another PC asks to sign in again."""

    def __init__(self, path: Path, protect=None, unprotect=None):
        if protect is None and unprotect is None:
            protect, unprotect = _dpapi()
        self.path = Path(path)
        self._protect, self._unprotect = protect, unprotect
        self._memory: dict | None = None

    def load(self) -> dict | None:
        if self._memory is not None:
            return dict(self._memory)
        if self._unprotect is None:
            return None
        try:
            account = json.loads(self._unprotect(self.path.read_bytes()).decode("utf-8"))
        except FileNotFoundError:
            return None
        except Exception as exc:  # noqa: BLE001 - unreadable = signed out
            logger.warning(
                "ASOP: the saved sign-in could not be read (%s); sign in again", type(exc).__name__
            )
            return None
        if not isinstance(account, dict) or not str(account.get("token", "")).startswith("asopd_"):
            return None
        self._memory = account
        return dict(account)

    def save(self, account: dict) -> bool:
        """Keep *account*. Returns whether it was written to disk (False =
        kept for this session only)."""
        self._memory = dict(account)
        if self._protect is None:
            return False
        try:
            blob = self._protect(json.dumps(account).encode("utf-8"))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with atomic_writer(self.path, "wb") as f:
                f.write(blob)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "ASOP: the sign-in could not be saved (%s); it lasts this session",
                type(exc).__name__,
            )
            return False

    def clear(self) -> None:
        self._memory = None
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            logger.warning("ASOP: the saved sign-in could not be deleted: %s", exc)


# ── Live notices (GET /alerts/stream) ────────────────────────────────────────

# ASOP pings every 25 s; no line for this long means the connection is dead.
STREAM_READ_TIMEOUT_S = 60
STREAM_PATH = "/alerts/stream"


def notice_kinds(data: str) -> tuple:
    """The kinds a stream notice's JSON names, sorted; () when it names none."""
    try:
        kinds = json.loads(data).get("kinds")
    except (ValueError, AttributeError):
        return ()
    if not isinstance(kinds, list):
        return ()
    return tuple(sorted({k for k in kinds if isinstance(k, str) and k}))


class NoticeStream:
    """ASOP's "fetch again" stream: one server-sent events connection that
    says when something the overlay shows changed in the player's servers
    (loot, and events since ASOP 1.68.0). A notice carries no data; the app
    fetches through the normal, checked routes.

    ``listen(on_notice)`` blocks until the connection ends (ASOP ends it after
    30 minutes), ``stop()`` from another thread ends it at once. Raises like
    ``request_json`` when ASOP refuses it."""

    def __init__(self, token: str, opener=urllib.request.urlopen,
                 timeout: float = STREAM_READ_TIMEOUT_S):
        self._token, self._opener, self._timeout = token, opener, timeout
        self._response = None
        self._stopped = False

    def listen(self, on_notice: Callable[[], None],
               on_ready: Optional[Callable[[], None]] = None,
               on_kinds: Optional[Callable[[tuple], None]] = None) -> None:
        """*on_ready*, when given, is called once ASOP has accepted the stream.

        *on_kinds*, when given, is called instead of *on_notice* with the kinds
        the notice names (ASOP 1.72.0: ``("events", "loot")``); an empty tuple
        means ASOP didn't say (older ASOP), so everything is fetched again."""
        req = urllib.request.Request(
            DESKTOP_API_URL + STREAM_PATH,
            headers={"User-Agent": USER_AGENT, "Accept": "text/event-stream",
                     "Authorization": f"Bearer {self._token}"},
        )
        try:
            response = self._opener(req, timeout=self._timeout)  # noqa: S310 - fixed https address
        except urllib.error.HTTPError as exc:
            raise (AsopSignedOut if exc.code == 401 else AsopError)(
                exc.code, f"HTTP {exc.code}", ref=_ref_of(exc.headers)) from None
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise AsopError(0, f"ASOP could not be reached ({exc})") from None
        self._response = response
        try:
            if self._stopped:
                return
            if on_ready is not None:
                on_ready()
            for raw in response:
                if self._stopped:
                    return
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("data:") and "refetch" in line:
                    if on_kinds is None:
                        on_notice()
                    else:
                        on_kinds(notice_kinds(line[5:]))
        except (OSError, ValueError, AttributeError):
            # Dropped, timed out, or shut by stop(): the caller connects again.
            return
        finally:
            self._response = None
            try:
                response.close()
            except Exception:  # noqa: BLE001 - closing a dead connection
                pass

    def stop(self) -> None:
        """End ``listen`` from another thread, which a blocked read returns
        from at once. Shutting the socket wakes the read on Linux; Windows
        leaves a blocked ``recv`` waiting through a shutdown and ends it only
        when the socket is closed, and ``socket.close()`` waits for the
        response's own reference to it, so the socket is closed for real."""
        self._stopped = True
        response = self._response
        try:
            sock = response.fp.raw._sock  # http.client: buffered reader over the socket
        except AttributeError:
            sock = None
        if sock is not None:
            import socket
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            if sys.platform == "win32":
                try:
                    sock._real_close()
                except OSError:
                    pass
