"""A small read-only DataForge (Game2.dcb) reader, ported from Toad Uplink's
``textbuilder/dcb_reader.py`` (chunk 10).

unforge writes most records as XML files, but not the Tag records (they share
the tag database's file path) or the ResourceType names. Toad Uplink's extra
game text needs both: the tag tree to tell which ships a contract's waves can
spawn, and resource names for illegal goods. :func:`read_tables` reads just
those two tables out of the Game2.dcb an extraction's working folder still
holds. It only reads; the file is mapped, not copied into memory.

Layout (from the public description of the format): a header of counts,
definition tables (structs, properties, enums, data mappings, records), the
value arrays, the text and blob string tables, then every struct instance in
data-mapping order.
"""
from __future__ import annotations

import mmap
import struct
from pathlib import Path

DT = {
    0x0001: "bool", 0x0002: "int8", 0x0003: "int16", 0x0004: "int32", 0x0005: "int64",
    0x0006: "uint8", 0x0007: "uint16", 0x0008: "uint32", 0x0009: "uint64",
    0x000A: "string", 0x000B: "single", 0x000C: "double", 0x000D: "locale",
    0x000E: "guid", 0x000F: "enum", 0x0010: "class", 0x0110: "strong",
    0x0210: "weak", 0x0310: "reference",
}  # fmt: skip
INLINE_SIZE = {
    "bool": 1, "int8": 1, "int16": 2, "int32": 4, "int64": 8, "uint8": 1, "uint16": 2,
    "uint32": 4, "uint64": 8, "string": 4, "single": 4, "double": 8, "locale": 4,
    "guid": 16, "enum": 4, "strong": 8, "weak": 8, "reference": 20,
}  # fmt: skip
_COUNTS = (
    "struct", "prop", "enum", "mapping", "record",
    "bool", "int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64",
    "single", "double", "guid", "string", "locale", "enumv", "strong", "weak",
    "reference", "enumopt",
)  # fmt: skip
# the value arrays, in file order, with each item's size
_ARRAYS = (
    ("int8", 1), ("int16", 2), ("int32", 4), ("int64", 8), ("uint8", 1), ("uint16", 2),
    ("uint32", 4), ("uint64", 8), ("bool", 1), ("single", 4), ("double", 8), ("guid", 16),
    ("string", 4), ("locale", 4), ("enumv", 4), ("strong", 8), ("weak", 8),
    ("reference", 20), ("enumopt", 4),
)  # fmt: skip
_ARRNAME = {t: t for t in INLINE_SIZE}
_ARRNAME["enum"] = "enumv"
_NONE = 0xFFFFFFFF


def guid_from(b) -> str:
    """A DataForge GUID in the text form unforge prints."""
    a = struct.unpack_from("<I", b, 4)[0]
    bb = struct.unpack_from("<H", b, 2)[0]
    c = struct.unpack_from("<H", b, 0)[0]
    rest = bytes(reversed(bytes(b[8:16])))
    return f"{a:08x}-{bb:04x}-{c:04x}-{rest[0]:02x}{rest[1]:02x}-{rest[2:8].hex()}"


class DCB:
    """One Game2.dcb, read through *buf* (bytes or a memory map)."""

    def __init__(self, buf):
        self.buf = buf
        o = 0
        _unk, self.version = struct.unpack_from("<ii", buf, o)
        o += 16  # two int32, then four uint16
        c = self.counts = {}
        for n in _COUNTS:
            c[n] = struct.unpack_from("<i", buf, o)[0]
            o += 4
        text_len, blob_len = struct.unpack_from("<II", buf, o)
        o += 8
        self.structs = []
        for _ in range(c["struct"]):
            self.structs.append(struct.unpack_from("<IIHHI", buf, o))
            o += 16
        self.props = []
        for _ in range(c["prop"]):
            self.props.append(struct.unpack_from("<IHHH", buf, o))
            o += 12
        o += c["enum"] * 8
        mappings = []
        for _ in range(c["mapping"]):
            mappings.append(struct.unpack_from("<II", buf, o))
            o += 8
        # Version 8 records are 36 bytes: name, file name, one more uint32,
        # struct index, GUID, variant index, other index.
        self.records = []
        size = 36 if self.version >= 8 else 32
        g_at = 16 if size == 36 else 12
        si_fmt = "<IIII" if size == 36 else "<III"
        for _ in range(c["record"]):
            vals = struct.unpack_from(si_fmt, buf, o)
            g = guid_from(buf[o + g_at : o + g_at + 16])
            vi = struct.unpack_from("<H", buf, o + g_at + 16)[0]
            self.records.append((vals[0], vals[-1], g, vi))
            o += size
        self.arr = {}
        for name, item in _ARRAYS:
            self.arr[name] = (o, item)
            o += c[name] * item
        self.text_off = o
        self.blob_off = o + text_len
        p = self.blob_off + blob_len
        self._sizes: dict = {}
        self.map_off: dict = {}
        for count, si in mappings:
            self.map_off.setdefault(si, p)
            p += count * self.struct_size(si)

    def _cstr(self, at: int) -> str:
        end = self.buf.find(b"\x00", at)
        return bytes(self.buf[at:end]).decode("utf-8", "replace")

    def text(self, off: int) -> str:
        return self._cstr(self.text_off + off)

    def blob(self, off: int) -> str:
        return self._cstr(self.blob_off + off)

    def struct_name(self, si: int) -> str:
        return self.blob(self.structs[si][0])

    def struct_props(self, si: int) -> list:
        chain = []
        while si != _NONE and si < len(self.structs):
            chain.append(si)
            si = self.structs[si][1]
        out = []
        for s in reversed(chain):
            _no, _parent, count, first, _ntype = self.structs[s]
            out.extend(range(first, first + count))
        return out

    def struct_size(self, si: int) -> int:
        if si not in self._sizes:
            size = 0
            for pi in self.struct_props(si):
                _no, psi, dtype, conv = self.props[pi]
                t = DT.get(dtype, "?")
                if conv != 0:
                    size += 8
                elif t == "class":
                    size += self.struct_size(psi)
                else:
                    size += INLINE_SIZE[t]
            self._sizes[si] = size
        return self._sizes[si]

    def _value(self, t: str, off: int):
        b = self.buf
        if t in ("string", "locale", "enum"):
            return self.text(struct.unpack_from("<I", b, off)[0])
        if t == "guid":
            return guid_from(b[off : off + 16])
        if t == "reference":
            return guid_from(b[off + 4 : off + 20])
        return None  # numbers and pointers: not needed for the two tables

    def read_fields(self, rec, names) -> dict:
        """The record's top-level fields named in *names*: text values, and
        lists of references or texts. Nested structs are skipped over."""
        _no, si, _g, vi = rec
        p = self.map_off[si] + vi * self.struct_size(si)
        out = {}
        for pi in self.struct_props(si):
            no, psi, dtype, conv = self.props[pi]
            t = DT.get(dtype, "?")
            name = self.blob(no)
            if conv != 0:
                if name in names and t != "class":
                    count, first = struct.unpack_from("<II", self.buf, p)
                    base, item = self.arr[_ARRNAME[t]]
                    out[name] = [self._value(t, base + (first + k) * item) for k in range(count)]
                p += 8
            elif t == "class":
                p += self.struct_size(psi)
            else:
                if name in names:
                    out[name] = self._value(t, p)
                p += INLINE_SIZE[t]
        return out


def read_tables(dcb_path: Path) -> dict:
    """{"tags": {guid: [name, parent guid]}, "resources": {guid: loc key}}."""
    with open(dcb_path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as m:
        d = DCB(m)
        names, kids, res = {}, {}, {}
        for rec in d.records:
            sn = d.struct_name(rec[1])
            if sn == "Tag":
                x = d.read_fields(rec, {"tagName", "children"})
                names[rec[2]] = str(x.get("tagName") or "")
                kids[rec[2]] = [c for c in (x.get("children") or []) if isinstance(c, str)]
            elif sn == "ResourceType":
                x = d.read_fields(rec, {"displayName"})
                res[rec[2]] = str(x.get("displayName") or "").lstrip("@")
        del d
    parent = {c: g for g, ch in kids.items() for c in ch}
    return {"tags": {g: [n, parent.get(g)] for g, n in names.items()}, "resources": res}
