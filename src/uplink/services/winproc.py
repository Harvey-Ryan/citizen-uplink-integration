"""Windows process facts through kernel32 alone (no psutil, nothing to install).

``processes()`` is one snapshot of the process list; ``usage(pid)`` reads one
process's CPU time, memory and handle count. Elsewhere both return nothing.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    exe: str  # lower case file name
    threads: int


@dataclass(frozen=True)
class Usage:
    cpu_s: float  # kernel + user time so far
    private_mb: float
    working_set_mb: float
    handles: int


def processes() -> List[Proc]:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    out = []
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append(
                Proc(
                    int(e.th32ProcessID),
                    int(e.th32ParentProcessID),
                    e.szExeFile.lower(),
                    int(e.cntThreads),
                )
            )
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def usage(pid: int) -> Optional[Usage]:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x1000 | 0x0400, False, pid)  # QUERY_LIMITED_INFORMATION | QUERY_INFORMATION
    if not h:
        h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    try:
        c, e, kt, ut = (wintypes.FILETIME() for _ in range(4))
        if not k.GetProcessTimes(
            h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut)
        ):
            return None

        def ft(t):
            return ((t.dwHighDateTime << 32) | t.dwLowDateTime) / 1e7

        pmc = PMC()
        pmc.cb = ctypes.sizeof(pmc)
        psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
        handles = wintypes.DWORD()
        k.GetProcessHandleCount(h, ctypes.byref(handles))
        mb = 1024 * 1024
        return Usage(
            ft(kt) + ft(ut), pmc.PrivateUsage / mb, pmc.WorkingSetSize / mb, int(handles.value)
        )
    finally:
        k.CloseHandle(h)


def tree(roots: List[int], procs: List[Proc]) -> List[Proc]:
    """*roots* and every process started under them (WebView2 helpers, PowerShell children)."""
    by_parent: dict = {}
    for p in procs:
        by_parent.setdefault(p.ppid, []).append(p)
    keep = {p.pid: p for p in procs if p.pid in roots}
    todo = list(keep)
    while todo:
        for child in by_parent.get(todo.pop(), []):
            if child.pid not in keep and child.pid != child.ppid:
                keep[child.pid] = child
                todo.append(child.pid)
    return list(keep.values())
