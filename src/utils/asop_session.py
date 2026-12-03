"""Which screen the ASOP sign-in shows (docs/ui-redesign/03-spec.md §2, §5).

Qt-free, so the whole decision table is tested without a window. MainWindow
asks ``decide`` each time the account changes and hands the answer to the
Login screen (``src/gui/login_view.py``) and the page switcher.

A token missing a Home scope stays signed in: each Home panel shows its own
needs-scope state. The Login screen shows the needs-scope note only when the
player picks "Sign in again" (reason ``NEEDS_SCOPE``).
"""
from __future__ import annotations

from dataclasses import dataclass

from src.utils import asop_link

# Session states.
SIGNED_OUT = "signed_out"
SIGNING_IN = "signing_in"
SIGNED_IN = "signed_in"
EXPIRED = "expired"
NEEDS_SCOPE = "needs_scope"
SESSION_STATES = (SIGNED_OUT, SIGNING_IN, SIGNED_IN, EXPIRED, NEEDS_SCOPE)

# The Login screen's states (login_view.LoginView.set_state).
LOGIN_IDLE = "idle"
LOGIN_WAITING = "waiting"
LOGIN_REFUSED = "refused"
LOGIN_CODE_EXPIRED = "code_expired"
LOGIN_UNREACHABLE = "unreachable"
LOGIN_EXPIRED = "expired"
LOGIN_NEEDS_SCOPE = "needs_scope"
LOGIN_STATES = (LOGIN_IDLE, LOGIN_WAITING, LOGIN_REFUSED, LOGIN_CODE_EXPIRED,
                LOGIN_UNREACHABLE, LOGIN_EXPIRED, LOGIN_NEEDS_SCOPE)

# Reasons MainWindow passes to _on_session_changed. "" means "nothing new".
REASON_EXPIRED = "expired"          # any 401: the token stopped working
REASON_NEEDS_SCOPE = "needs_scope"  # the player picked "Sign in again"
REASON_SIGNED_OUT = "signed_out"    # the player signed out
REASON_CANCELLED = "cancelled"      # the player cancelled the sign-in
# The sign-in's own failures, one Login state each.
REASON_REFUSED = LOGIN_REFUSED
REASON_CODE_EXPIRED = LOGIN_CODE_EXPIRED
REASON_UNREACHABLE = LOGIN_UNREACHABLE
_FAILURES = (REASON_REFUSED, REASON_CODE_EXPIRED, REASON_UNREACHABLE)

# Scopes the token had before the redesign (ASOP's DESKTOP_SCOPES), and the
# ones Home adds (spec §6).
BASE_SCOPES = ("blueprints:read", "blueprints:write", "alerts:read",
               "events:read", "events:write")
HOME_SCOPES = ("loot:read", "presence:read", "presence:write")
REQUIRED_SCOPES = BASE_SCOPES + HOME_SCOPES


@dataclass(frozen=True)
class SessionView:
    state: str        # one of SESSION_STATES
    page: str         # "login" | "home"
    login_state: str  # one of LOGIN_STATES
    missing_scopes: tuple[str, ...] = ()


def reason_for_link_outcome(outcome: str) -> str:
    """The reason for a sign-in that ended without an account.

    *outcome* is AsopLinkWorker's: asop_link's LINK_DENIED / LINK_EXPIRED,
    "cancelled", or workers' ASOP_OFFLINE / ASOP_FAILED ("offline", "failed").
    """
    if outcome == asop_link.LINK_DENIED:
        return REASON_REFUSED
    if outcome == asop_link.LINK_EXPIRED:
        return REASON_CODE_EXPIRED
    if outcome == REASON_CANCELLED:
        return REASON_CANCELLED
    return REASON_UNREACHABLE


def missing_scopes(account, required=REQUIRED_SCOPES) -> tuple[str, ...]:
    """The *required* scopes the saved account lacks. An account that does
    not list its scopes lacks none we know of: ASOP's 403 says so per panel."""
    scopes = account.get("scopes") if isinstance(account, dict) else None
    if not isinstance(scopes, list):
        return ()
    return tuple(s for s in required if s not in scopes)


def decide(account, reason: str = "", signing_in: bool = False,
           required=REQUIRED_SCOPES) -> SessionView:
    """The page and Login state for *account* (the saved account, or None).

    *reason* is what just happened (the REASON_* names, or ""). *signing_in*
    is True while a device-code sign-in runs; it wins over everything, since
    the code must stay on screen.
    """
    missing = missing_scopes(account, required) if account is not None else ()
    if signing_in:
        return SessionView(SIGNING_IN, "login", LOGIN_WAITING, missing)
    if account is None:
        if reason == REASON_EXPIRED:
            return SessionView(EXPIRED, "login", LOGIN_EXPIRED)
        if reason in _FAILURES:
            return SessionView(SIGNED_OUT, "login", reason)
        return SessionView(SIGNED_OUT, "login", LOGIN_IDLE)
    if reason == REASON_NEEDS_SCOPE:
        return SessionView(NEEDS_SCOPE, "login", LOGIN_NEEDS_SCOPE, missing)
    if reason in _FAILURES:
        # A "Sign in again" that failed: the old sign-in still works, but
        # the player should see why the new one did not.
        return SessionView(SIGNED_IN, "login", reason, missing)
    return SessionView(SIGNED_IN, "home", LOGIN_IDLE, missing)
