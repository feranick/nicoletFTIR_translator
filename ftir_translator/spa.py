"""spa.py: OMNIC's .spa file: what ftirt reads back after a collection (planning.md 1.3.1, P1.11).

A .spa starts "Spectral Data File", the title at byte 30 (256 bytes), and a table of 16-byte entries from byte 304
(key, then offset and size, little-endian uint32 at +2 and +6), ended by key 0. ftirt reads three keys:
  2   the spectral header: points (uint32 at +4), first and last x (float32 at +16, +20), scans (uint32 at +36),
      background scans (uint32 at +52)
  3   the data: float32, one per point, from the first x to the last
  27  the history: text (the collection's resolution, final format, background time, bench serial...)
  102 the interferogram (float32), saved because OMNIC's Save interferograms is on: in an exported background, its
      own (2026-12-11: max 1.00 in clean backgrounds 16:06-16:24, 0.91 with the film on; OMNIC's Bench tab showed
      Max 0.97 live at 16:57): `interferogram`
A short reader of these keys rather than a library's (planning.md section 2). `write` makes such a file (the
simulator's Export, the tests).
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

SIGNATURE = b"Spectral Data File"
TABLE = 304
_RE_RES = re.compile(r"Resolution:\s*([0-9.]+)")
_RE_FMT = re.compile(r"Final format:\s*([^\r\n;]+)")
_RE_BT = re.compile(r"Background collected on\s*([^;\r\n]+)")


def _keys(b: bytes) -> dict[int, tuple[int, int]]:
    keys, pos = {}, TABLE
    while pos + 10 <= len(b):
        k = b[pos]
        if k == 0:
            break
        off, size = struct.unpack("<II", b[pos + 2:pos + 10])
        if size and off + size <= len(b):
            keys.setdefault(k, (off, size))
        pos += 16
    return keys


def read(path) -> dict:
    """{title, points, x_first, x_last, scans, background_scans, history, resolution, final_format, background_time,
    x, y}; ValueError when it is not a .spa or lacks its header or data."""
    b = Path(path).read_bytes()
    if not b.startswith(SIGNATURE):
        raise ValueError(f"{Path(path).name} is not an OMNIC .spa file")
    keys = _keys(b)
    if 2 not in keys or 3 not in keys:
        raise ValueError(f"{Path(path).name} has no spectrum (keys {sorted(keys)})")
    h, hsize = keys[2]
    if hsize < 56 or h + 56 > len(b):
        raise ValueError(f"{Path(path).name} has a truncated spectral header ({hsize} bytes)")
    n = struct.unpack("<I", b[h + 4:h + 8])[0]
    x0, x1 = struct.unpack("<ff", b[h + 16:h + 24])
    scans = struct.unpack("<I", b[h + 36:h + 40])[0]
    bkg = struct.unpack("<I", b[h + 52:h + 56])[0]
    d, size = keys[3]
    if size < 4 * n:
        raise ValueError(f"{Path(path).name} has truncated spectrum data ({size} bytes for {n} points)")
    y = np.frombuffer(b[d:d + 4 * n], dtype="<f4").astype(float)
    hist = ""
    if 27 in keys:
        o, s = keys[27]
        hist = b[o:o + s].decode("latin-1", "replace").replace("\x00", "").strip()
    res = _RE_RES.search(hist)
    fmt = _RE_FMT.search(hist)
    bt = _RE_BT.search(hist)
    return {"title": b[30:286].split(b"\x00", 1)[0].decode("latin-1"), "points": n,
            "x_first": round(x0, 4), "x_last": round(x1, 4), "scans": scans, "background_scans": bkg,
            "history": hist, "resolution": float(res.group(1)) if res else None,
            "final_format": fmt.group(1).strip() if fmt else None,
            "background_time": bt.group(1).strip() if bt else None,
            "x": np.linspace(x0, x1, n), "y": y}


def interferogram_info(path, raw: bytes | None = None) -> tuple[str, np.ndarray | None]:
    """(title, key-102 interferogram as float64 or None) in one file read without decoding the spectrum array."""
    b = raw if raw is not None else Path(path).read_bytes()
    if not b.startswith(SIGNATURE):
        raise ValueError(f"{Path(path).name} is not an OMNIC .spa file")
    title = b[30:286].split(b"\x00", 1)[0].decode("latin-1")
    k = _keys(b).get(102)
    if not k:
        return title, None
    off, size = k
    return title, np.frombuffer(b[off:off + size - size % 4], dtype="<f4").astype(float)


def interferogram(path) -> np.ndarray | None:
    """Key 102 as float32, or None when the file has none (Save interferograms off)."""
    return interferogram_info(path)[1]


def write(path, title: str, x_first: float, x_last: float, y, scans: int, background_scans: int,
          history: str, ifg=None) -> Path:
    """A .spa with the keys ftirt reads (the simulator's Export); `ifg`: an interferogram (key 102)."""
    y = np.asarray(y, dtype="<f4")
    hist = history.encode("latin-1", "replace")
    head = bytearray(140)
    struct.pack_into("<I", head, 4, len(y))
    struct.pack_into("<ff", head, 16, float(x_first), float(x_last))
    struct.pack_into("<I", head, 36, int(scans))
    struct.pack_into("<I", head, 52, int(background_scans))
    blocks = [(2, bytes(head)), (27, hist), (3, y.tobytes())]
    if ifg is not None:
        blocks.append((102, np.asarray(ifg, dtype="<f4").tobytes()))
    start = TABLE + 16 * (len(blocks) + 1)            # +1: explicit key-0 terminator entry before block data
    out = bytearray(start)
    out[:len(SIGNATURE)] = SIGNATURE
    t = title.encode("latin-1", "replace")[:255]
    out[30:30 + len(t)] = t
    off = start
    for i, (k, data) in enumerate(blocks):
        e = TABLE + 16 * i
        out[e] = k
        struct.pack_into("<II", out, e + 2, off, len(data))
        off += len(data)
    for _, data in blocks:
        out += data
    p = Path(path)
    p.write_bytes(bytes(out))
    return p
