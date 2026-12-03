"""In-memory stand-in for the Windows-only ``winreg`` module.

Used ONLY by the UI audit harness so the app can be rendered headless on Linux.
On Windows the real winreg is imported and this file is never on sys.path.
"""
HKEY_CURRENT_USER = "HKCU"
# Other roots exist so the standard library can look in them (mimetypes
# reads HKEY_CLASSES_ROOT when winreg imports); they hold nothing.
HKEY_CLASSES_ROOT = "HKCR"
HKEY_LOCAL_MACHINE = "HKLM"
_ROOTS = {HKEY_CURRENT_USER, HKEY_CLASSES_ROOT, HKEY_LOCAL_MACHINE}
KEY_READ = 1
KEY_ALL_ACCESS = 2
KEY_WRITE = 4
REG_SZ = 1
REG_DWORD = 4
_store = {}


class _Key:
    def __init__(self, path):
        self.path = path

    def Close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _p(root, sub):
    base = root.path if isinstance(root, _Key) else str(root)
    return (base + "\\" + sub).strip("\\").lower() if sub else base.lower()


def CreateKey(root, sub):
    p = _p(root, sub)
    _store.setdefault(p, {})
    return _Key(p)


CreateKeyEx = lambda root, sub, reserved=0, access=0: CreateKey(root, sub)


def OpenKey(root, sub, reserved=0, access=KEY_READ):
    p = _p(root, sub)
    if p not in _store and not (not sub and root in _ROOTS):
        raise FileNotFoundError(p)
    return _Key(p)


OpenKeyEx = OpenKey


def CloseKey(k):
    pass


def QueryValueEx(k, name):
    vals = _store.get(k.path, {})
    if name not in vals:
        raise FileNotFoundError(name)
    return vals[name]


def SetValueEx(k, name, reserved, typ, value):
    _store.setdefault(k.path, {})[name] = (value, typ)


def DeleteValue(k, name):
    _store.get(k.path, {}).pop(name, None)


def DeleteKey(root, sub):
    p = _p(root, sub)
    if p not in _store:
        raise FileNotFoundError(p)
    del _store[p]


def EnumKey(k, i):
    pre = k.path + "\\"
    kids = sorted({p[len(pre):].split("\\")[0] for p in _store if p.startswith(pre)})
    if i >= len(kids):
        raise OSError("no more")
    return kids[i]


def EnumValue(k, i):
    items = list(_store.get(k.path, {}).items())
    if i >= len(items):
        raise OSError("no more")
    n, (v, t) = items[i]
    return n, v, t
