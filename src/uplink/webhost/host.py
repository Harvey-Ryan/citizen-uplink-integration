"""A WebView2 page inside a Qt widget, without .NET (merge chunk 4).

``WebHost`` is a ``QWidget`` that shows one local web page in Microsoft's
WebView2 (part of Windows 10/11). The page's folder is served as
``https://<host_name>/`` (``SetVirtualHostNameToFolderMapping``), so no web
server runs. Python talks to the page with ``post_json()``; the page answers with
``chrome.webview.postMessage``, which arrives as ``message_received``.

Lightness:
- WebView2 starts only when the widget is first shown, never for tray-only use.
- Hidden (or minimised), the page is suspended (``TrySuspend``): its script and
  timers stop and WebView2 can trim memory. Shown again, it resumes.
- Dev tools, context menus, the status bar, zoom and host objects are off.

Every WebView2 call happens on the GUI thread; WebView2 answers there too, through
the Windows messages Qt already pumps. Not on Windows, ``start()`` reports
"unavailable" and nothing else happens, so the rest of the app and the tests run
anywhere.
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from ctypes import POINTER, c_int, c_int64, c_long, c_void_p, c_wchar_p
from pathlib import Path
from typing import Callable, Dict, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget

from src.uplink.webhost import webview2 as wv
from src.uplink.webhost.com import (
    HRESULT,
    ComObject,
    add_ref,
    call,
    check,
    query,
    release,
    wide_out_to_str,
)

log = logging.getLogger(__name__)

LOADER_ENV = "UPLINK_WEBVIEW2_LOADER"  # for CI and development: where WebView2Loader.dll is
LOADER_RESOURCE = "assets/webview2/WebView2Loader.dll"


class RECT(ctypes.Structure):
    _fields_ = [("left", c_long), ("top", c_long), ("right", c_long), ("bottom", c_long)]


class EventToken(ctypes.Structure):
    _fields_ = [("value", c_int64)]


def find_loader() -> Optional[Path]:
    env = os.environ.get(LOADER_ENV)
    if env and Path(env).is_file():
        return Path(env)
    from src.utils.resource_path import get_resource_path

    bundled = Path(get_resource_path(LOADER_RESOURCE))
    return bundled if bundled.is_file() else None


def default_user_data_dir() -> Path:
    """WebView2's own profile (cache, storage): under LocalAppData, never the install folder."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Smart Citizen" / "WebView2"


class WebHost(QWidget):
    message_received = pyqtSignal(str)  # the page's message, as JSON text
    ready = pyqtSignal()  # the page's first navigation started; post_json works
    failed = pyqtSignal(str)  # why WebView2 could not start
    suspended_changed = pyqtSignal(bool)

    def __init__(
        self,
        folder: Path,
        host_name: str = "app.toad.local",
        start_page: str = "index.html",
        user_data_dir: Optional[Path] = None,
        parent: Optional[QWidget] = None,
        extra_folders: Optional[Dict[str, Path]] = None,
        rewrite_page: Optional[Callable[[str], str]] = None,
    ):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._folder = Path(folder)
        self._host_name = host_name
        self._start_page = start_page
        # More of the app's own folders under their own made-up hosts (shared
        # libraries such as three.js, the 3D models, the pictures). The page may
        # load from them (modules need CORS); nothing else can reach them.
        self._extra_folders = {h: Path(f) for h, f in (extra_folders or {}).items()}
        # The start page as served: its text through this function first (values
        # known only at run time, such as an address the page's CSP must name).
        self._rewrite_page = rewrite_page
        self.resource_requests = []  # what the rewrite filter saw (for the Windows check)
        self._user_data_dir = user_data_dir or default_user_data_dir()
        self._state = "new"  # new, starting, ready, failed, closed
        self._env = 0
        self._ctrl = 0
        self._view = 0
        self._view3 = 0
        self._token = EventToken()
        self._handlers = []  # our COM handler objects, kept alive while WebView2 may call them
        self._suspend_handler = None  # the latest TrySuspend's, replaced by the next
        self.suspended = False
        self._queued = []  # messages posted before the page was ready

    # ---- public -------------------------------------------------------------------

    @property
    def host_name(self) -> str:
        """The made-up https host the page folder is served under."""
        return self._host_name

    @property
    def state(self) -> str:
        return self._state

    def start(self) -> None:
        """Create WebView2 (once). Called on first show; safe to call again."""
        if self._state != "new":
            return
        if sys.platform != "win32":
            self._fail("WebView2 needs Windows")
            return
        loader = find_loader()
        if loader is None:
            self._fail("WebView2Loader.dll not found")
            return
        self._state = "starting"
        try:
            self._create_environment(loader)  # pragma: no cover - Windows only
        except Exception as exc:  # pragma: no cover - Windows only
            self._fail(str(exc))

    def post_json(self, text: str) -> None:
        """Send one JSON message to the page (queued until the page is ready)."""
        if self._state != "ready":
            if self._state in ("new", "starting"):
                self._queued.append(text)
            return
        check(  # pragma: no cover - Windows only
            call(self._view, wv.WV_POST_JSON, HRESULT, (c_wchar_p,), text), "PostWebMessageAsJson"
        )

    def close_view(self) -> None:
        """Close WebView2 and let go of everything (the widget can be dropped after)."""
        if self._state == "closed":
            return
        if self._view:  # pragma: no cover - Windows only
            call(self._view, wv.WV_REMOVE_MESSAGE, HRESULT, (EventToken,), self._token)
        if self._ctrl:  # pragma: no cover - Windows only
            call(self._ctrl, wv.CTRL_CLOSE, HRESULT, ())
        for ptr in (self._view3, self._view, self._ctrl, self._env):
            release(ptr)
        self._env = self._ctrl = self._view = self._view3 = 0
        self._handlers.clear()
        self._suspend_handler = None
        self._queued.clear()
        self._state = "closed"

    # ---- Qt events ------------------------------------------------------------------

    def showEvent(self, event):  # noqa: N802 - Qt name
        super().showEvent(event)
        if self._state == "new":
            self.start()
        elif self._state == "ready":
            self._set_visible(True)

    def hideEvent(self, event):  # noqa: N802 - Qt name
        super().hideEvent(event)
        if self._state == "ready":
            self._set_visible(False)

    def resizeEvent(self, event):  # noqa: N802 - Qt name
        super().resizeEvent(event)
        self._put_bounds()

    def moveEvent(self, event):  # noqa: N802 - Qt name
        super().moveEvent(event)
        if self._ctrl:  # pragma: no cover - Windows only
            call(self._ctrl, wv.CTRL_NOTIFY_PARENT_MOVED, HRESULT, ())

    def closeEvent(self, event):  # noqa: N802 - Qt name
        self.close_view()
        super().closeEvent(event)

    # ---- WebView2 start-up (Windows) ------------------------------------------------------

    def _fail(self, why: str) -> None:
        log.warning("web host: %s", why)
        self._state = "failed"
        self._queued.clear()
        self.failed.emit(why)

    def _create_environment(self, loader: Path) -> None:  # pragma: no cover - Windows only
        self._user_data_dir.mkdir(parents=True, exist_ok=True)
        dll = ctypes.WinDLL(str(loader))
        create = dll.CreateCoreWebView2EnvironmentWithOptions
        create.restype = HRESULT
        create.argtypes = (c_wchar_p, c_wchar_p, c_void_p, c_void_p)
        handler = ComObject(
            [wv.IID_ENV_COMPLETED],
            [(HRESULT, (HRESULT, c_void_p), self._on_environment)],
        )
        self._handlers.append(handler)
        check(create(None, str(self._user_data_dir), None, handler.ptr), "CreateEnvironment")

    def _on_environment(self, hr: int, env: int) -> int:  # pragma: no cover - Windows only
        if self._state != "starting":
            return 0
        if hr < 0 or not env:
            self._fail(f"WebView2 environment failed (0x{hr & 0xFFFFFFFF:08X})")
            return 0
        add_ref(env)
        self._env = env
        handler = ComObject(
            [wv.IID_CONTROLLER_COMPLETED],
            [(HRESULT, (HRESULT, c_void_p), self._on_controller)],
        )
        self._handlers.append(handler)
        hwnd = int(self.winId())
        check(
            call(env, wv.ENV_CREATE_CONTROLLER, HRESULT, (c_void_p, c_void_p), hwnd, handler.ptr),
            "CreateCoreWebView2Controller",
        )
        return 0

    def _on_controller(self, hr: int, ctrl: int) -> int:  # pragma: no cover - Windows only
        if self._state != "starting":
            return 0
        if hr < 0 or not ctrl:
            self._fail(f"WebView2 controller failed (0x{hr & 0xFFFFFFFF:08X})")
            return 0
        add_ref(ctrl)
        self._ctrl = ctrl
        out = c_void_p()
        check(
            call(ctrl, wv.CTRL_GET_CORE, HRESULT, (POINTER(c_void_p),), ctypes.byref(out)),
            "get_CoreWebView2",
        )
        self._view = out.value or 0
        self._view3 = query(self._view, wv.IID_ICoreWebView2_3)
        if not self._view3:
            self._fail("this WebView2 is too old (needs ICoreWebView2_3)")
            return 0
        self._lock_down_settings()
        check(
            call(
                self._view3,
                wv.WV3_SET_FOLDER_MAPPING,
                HRESULT,
                (c_wchar_p, c_wchar_p, c_int),
                self._host_name,
                str(self._folder),
                # A rewritten start page comes from another made-up host (below),
                # so the page's own files must be loadable from there.
                wv.ACCESS_ALLOW if self._rewrite_page is not None else wv.ACCESS_DENY_CORS,
            ),
            "SetVirtualHostNameToFolderMapping",
        )
        for host_name, folder in self._extra_folders.items():
            check(
                call(
                    self._view3,
                    wv.WV3_SET_FOLDER_MAPPING,
                    HRESULT,
                    (c_wchar_p, c_wchar_p, c_int),
                    host_name,
                    str(folder),
                    wv.ACCESS_ALLOW,
                ),
                f"SetVirtualHostNameToFolderMapping({host_name})",
            )
        if self._rewrite_page is not None:
            self._serve_rewritten_page()
        handler = ComObject(
            [wv.IID_MESSAGE_RECEIVED],
            [(HRESULT, (c_void_p, c_void_p), self._on_message)],
        )
        self._handlers.append(handler)
        check(
            call(
                self._view,
                wv.WV_ADD_MESSAGE,
                HRESULT,
                (c_void_p, POINTER(EventToken)),
                handler.ptr,
                ctypes.byref(self._token),
            ),
            "add_WebMessageReceived",
        )
        self._put_bounds()
        url = self.page_url()
        check(call(self._view, wv.WV_NAVIGATE, HRESULT, (c_wchar_p,), url), "Navigate")
        self._state = "ready"
        queued, self._queued = self._queued, []
        for text in queued:
            self.post_json(text)
        if not self.isVisible():
            self._set_visible(False)
        self.ready.emit()
        return 0

    def _lock_down_settings(self) -> None:  # pragma: no cover - Windows only
        out = c_void_p()
        check(
            call(self._view, wv.WV_GET_SETTINGS, HRESULT, (POINTER(c_void_p),), ctypes.byref(out)),
            "get_Settings",
        )
        settings = out.value
        try:
            for index in (
                wv.SET_PUT_STATUS_BAR,
                wv.SET_PUT_DEV_TOOLS,
                wv.SET_PUT_CONTEXT_MENUS,
                wv.SET_PUT_HOST_OBJECTS,
                wv.SET_PUT_ZOOM_CONTROL,
            ):
                call(settings, index, HRESULT, (c_int,), 0)
        finally:
            release(settings)

    @property
    def start_host(self) -> str:
        """Where a rewritten start page is served from. WebView2 never asks the app
        about requests to a folder-mapped host, so the page comes from a host of
        its own, and its files still from ``host_name`` (a ``<base>`` tag)."""
        return f"start.{self._host_name}"

    def page_url(self) -> str:
        host = self.start_host if self._rewrite_page is not None else self._host_name
        return f"https://{host}/{self._start_page}"

    def rewritten_page(self) -> bytes:
        """The start page's bytes as served when ``rewrite_page`` is set: the
        file's text through the function, with a ``<base>`` pointing at the page
        folder's host and that host allowed wherever its CSP says ``'self'``."""
        text = self._rewrite_page((self._folder / self._start_page).read_text(encoding="utf-8"))
        files = f"https://{self._host_name}"
        text = text.replace("'self'", f"'self' {files}")
        head = text.find("<head>")
        at = head + len("<head>") if head >= 0 else 0
        return (text[:at] + f'<base href="{files}/">' + text[at:]).encode("utf-8")

    def _serve_rewritten_page(self) -> None:  # pragma: no cover - Windows only
        handler = ComObject(
            [wv.IID_RESOURCE_REQUESTED],
            [(HRESULT, (c_void_p, c_void_p), self._on_resource)],
        )
        self._handlers.append(handler)
        check(
            call(
                self._view,
                wv.WV_ADD_RESOURCE_REQUESTED,
                HRESULT,
                (c_void_p, POINTER(EventToken)),
                handler.ptr,
                ctypes.byref(EventToken()),
            ),
            "add_WebResourceRequested",
        )
        check(
            call(
                self._view,
                wv.WV_ADD_RESOURCE_FILTER,
                HRESULT,
                (c_wchar_p, c_int),
                f"https://{self.start_host}/*",
                wv.CONTEXT_DOCUMENT,
            ),
            "AddWebResourceRequestedFilter",
        )

    def _on_resource(self, _sender: int, args: int) -> int:  # pragma: no cover - Windows only
        request, uri = c_void_p(), c_void_p()
        out = (POINTER(c_void_p),)
        if call(args, wv.RES_ARGS_GET_REQUEST, HRESULT, out, ctypes.byref(request)) < 0:
            return 0
        try:
            if call(request.value, wv.REQ_GET_URI, HRESULT, out, ctypes.byref(uri)) < 0:
                return 0
            seen = wide_out_to_str(uri)
            self.resource_requests.append(seen)
            if seen.split("?", 1)[0].split("#", 1)[0] != self.page_url():
                return 0
            body = self.rewritten_page()
            shlwapi = ctypes.WinDLL("shlwapi")
            make_stream = shlwapi.SHCreateMemStream
            make_stream.restype = c_void_p
            make_stream.argtypes = (ctypes.c_char_p, ctypes.c_uint)
            stream = make_stream(body, len(body))
            if not stream:
                return 0
            response = c_void_p()
            try:
                hr = call(
                    self._env,
                    wv.ENV_CREATE_RESPONSE,
                    HRESULT,
                    (c_void_p, c_int, c_wchar_p, c_wchar_p, POINTER(c_void_p)),
                    stream,
                    200,
                    "OK",
                    "Content-Type: text/html; charset=utf-8",
                    ctypes.byref(response),
                )
                if hr >= 0 and response.value:
                    call(args, wv.RES_ARGS_PUT_RESPONSE, HRESULT, (c_void_p,), response.value)
                    release(response.value)
            finally:
                release(stream)
        except Exception:
            log.warning("web host: could not serve the rewritten page", exc_info=True)
        finally:
            release(request.value)
        return 0

    def _on_message(self, _sender: int, args: int) -> int:  # pragma: no cover - Windows only
        out = c_void_p()
        hr = call(args, wv.MSG_GET_JSON, HRESULT, (POINTER(c_void_p),), ctypes.byref(out))
        if hr >= 0:
            self.message_received.emit(wide_out_to_str(out))
        return 0

    # ---- size and sleep -------------------------------------------------------------------

    def _put_bounds(self) -> None:
        if not self._ctrl:
            return
        ratio = self.devicePixelRatioF()  # pragma: no cover - Windows only
        rect = RECT(0, 0, round(self.width() * ratio), round(self.height() * ratio))
        call(self._ctrl, wv.CTRL_PUT_BOUNDS, HRESULT, (RECT,), rect)

    def _set_visible(self, visible: bool) -> None:  # pragma: no cover - Windows only
        call(self._ctrl, wv.CTRL_PUT_IS_VISIBLE, HRESULT, (c_int,), 1 if visible else 0)
        if visible:
            if self.suspended:
                call(self._view3, wv.WV3_RESUME, HRESULT, ())
                self.suspended = False
                self.suspended_changed.emit(False)
            return
        handler = ComObject(
            [wv.IID_TRY_SUSPEND_COMPLETED],
            [(HRESULT, (HRESULT, c_int), self._on_suspended)],
        )
        self._suspend_handler = handler
        call(self._view3, wv.WV3_TRY_SUSPEND, HRESULT, (c_void_p,), handler.ptr)

    def _on_suspended(self, hr: int, ok: int) -> int:  # pragma: no cover - Windows only
        if hr >= 0 and ok and not self.isVisible():
            self.suspended = True
            self.suspended_changed.emit(True)
        return 0
