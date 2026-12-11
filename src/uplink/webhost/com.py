"""The few COM pieces the WebView2 host needs, in plain ctypes (no .NET, no pywin32).

- ``call(ptr, index, restype, argtypes, *args)`` calls method *index* of a COM
  object's vtable (0-2 are IUnknown's QueryInterface, AddRef, Release).
- ``ComObject`` is a COM object made in Python (IUnknown plus methods), for the
  handlers WebView2 calls back: "environment created", "message received" and so on.
- ``guid()`` turns "{xxxxxxxx-...}" into a GUID.

Every vtable index and interface id used is checked against Microsoft's own
WebView2.h on Windows CI (``tests/uplink/test_webview2_header.py``), so a wrong
number fails CI instead of crashing a player's app.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from ctypes import POINTER, c_ubyte, c_ulong, c_ushort, c_void_p
from typing import Callable, Iterable, List, Sequence, Tuple

log = logging.getLogger(__name__)

# Windows COM uses stdcall-style callbacks; elsewhere (tests) the C convention stands in.
FUNCTYPE = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
HRESULT = ctypes.c_long

S_OK = 0
E_NOINTERFACE = -2147467262  # 0x80004002
E_FAIL = -2147467259  # 0x80004005


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", c_ulong),
        ("Data2", c_ushort),
        ("Data3", c_ushort),
        ("Data4", c_ubyte * 8),
    ]

    def __eq__(self, other) -> bool:
        return isinstance(other, GUID) and bytes(self) == bytes(other)

    def __hash__(self) -> int:
        return hash(bytes(self))

    def __str__(self) -> str:
        d4 = bytes(self.Data4).hex().upper()
        return f"{{{self.Data1:08X}-{self.Data2:04X}-{self.Data3:04X}-{d4[:4]}-{d4[4:]}}}"


def guid(text: str) -> GUID:
    h = text.strip("{}").replace("-", "")
    if len(h) != 32:
        raise ValueError(f"not a GUID: {text!r}")
    g = GUID()
    g.Data1 = int(h[0:8], 16)
    g.Data2 = int(h[8:12], 16)
    g.Data3 = int(h[12:16], 16)
    for i in range(8):
        g.Data4[i] = int(h[16 + 2 * i : 18 + 2 * i], 16)
    return g


IID_IUnknown = guid("{00000000-0000-0000-C000-000000000046}")


class ComError(OSError):
    def __init__(self, hr: int, what: str):
        super().__init__(f"{what} failed (0x{hr & 0xFFFFFFFF:08X})")
        self.hr = hr


def check(hr: int, what: str) -> None:
    if hr < 0:
        raise ComError(hr, what)


def call(ptr: int, index: int, restype, argtypes: Sequence, *args):
    """Call method *index* of the COM object at *ptr*."""
    if not ptr:
        raise ValueError("call on a null COM pointer")
    vtbl = ctypes.cast(c_void_p(ptr), POINTER(POINTER(c_void_p))).contents
    fn = FUNCTYPE(restype, c_void_p, *argtypes)(vtbl[index])
    return fn(c_void_p(ptr), *args)


def add_ref(ptr: int) -> None:
    if ptr:
        call(ptr, 1, c_ulong, ())


def release(ptr: int) -> None:
    if ptr:
        call(ptr, 2, c_ulong, ())


def query(ptr: int, iid: GUID) -> int:
    """QueryInterface: the interface pointer (one reference held), or 0."""
    out = c_void_p()
    hr = call(
        ptr, 0, HRESULT, (POINTER(GUID), POINTER(c_void_p)), ctypes.byref(iid), ctypes.byref(out)
    )
    if hr < 0:
        return 0
    return out.value or 0


Method = Tuple[object, Tuple, Callable]  # (restype, argtypes after `this`, python function)


class ComObject:
    """A COM object made in Python.

    *iids* are the interfaces it answers QueryInterface for (IUnknown always);
    *methods* follow IUnknown's three in vtable order. Each Python function gets
    the arguments after ``this``. It stays alive while COM holds a reference
    (the class keeps it in ``_live``) and while Python holds it.
    """

    _live: set = set()
    _lock = threading.Lock()

    def __init__(self, iids: Iterable[GUID], methods: List[Method]):
        self._iids = {bytes(IID_IUnknown)} | {bytes(i) for i in iids}
        self._refs = 0
        unknown = [
            (HRESULT, (POINTER(GUID), POINTER(c_void_p)), self._query_interface),
            (c_ulong, (), self._add_ref),
            (c_ulong, (), self._release),
        ]
        self._funcs = []
        for restype, argtypes, fn in unknown + list(methods):
            self._funcs.append(FUNCTYPE(restype, c_void_p, *argtypes)(self._guard(fn, restype)))
        self._vtbl = (c_void_p * len(self._funcs))(
            *[ctypes.cast(f, c_void_p).value for f in self._funcs]
        )
        self._obj = (c_void_p * 1)(ctypes.addressof(self._vtbl))
        self.ptr = ctypes.addressof(self._obj)

    @staticmethod
    def _guard(fn: Callable, restype):
        def wrapped(_this, *args):
            try:
                result = fn(*args)
            except Exception:
                log.warning("a WebView2 callback failed", exc_info=True)
                return E_FAIL if restype is HRESULT else 0
            return S_OK if result is None else result

        return wrapped

    def _query_interface(self, riid, out):
        if bytes(riid.contents) not in self._iids:
            out[0] = None
            return E_NOINTERFACE
        self._add_ref()
        out[0] = self.ptr
        return S_OK

    def _add_ref(self) -> int:
        with self._lock:
            self._refs += 1
            ComObject._live.add(self)
            return self._refs

    def _release(self) -> int:
        with self._lock:
            self._refs = max(self._refs - 1, 0)
            if self._refs == 0:
                ComObject._live.discard(self)
            return self._refs


def _co_task_mem_free(pointer: c_void_p) -> None:  # pragma: no cover - Windows only
    if sys.platform == "win32":
        ctypes.windll.ole32.CoTaskMemFree(pointer)


def wide_out_to_str(pointer: c_void_p, free: Callable[[c_void_p], None] = _co_task_mem_free) -> str:
    """Read an LPWSTR WebView2 handed out and free it (CoTaskMemFree)."""
    if not pointer.value:
        return ""
    text = ctypes.wstring_at(pointer.value)
    free(pointer)
    return text
