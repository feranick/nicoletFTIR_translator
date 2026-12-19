"""viewer.py: what `ftirt view` draws: the FTIR's newest spectrum (labt's view window, lab_translator.viewer).

The window is labt's, beside the session window (Start > ftirt > ftirt view): each second it calls collect() and
draws what it returns, with labt's tools (a readout, zoom, marks, peaks). **Read only, from files**: the newest
collection's .spa in this account's request folders (a spectrum, or a background's single beam), never OMNIC or the
bridge (as the session window's Panel.rows). OMNIC gives no partial spectrum over DDE (preview off while ftirt
collects), so a running collection is said in the note, and its spectrum appears when OMNIC has finished.
"""
from __future__ import annotations

import time
from pathlib import Path

NO_DATA = {"title": "no data yet", "series": [], "points": 0, "expected": None, "live": False}
LOOK_BACK = 20          # requests looked at, newest first
_PARSED: tuple | None = None    # ((path, size, mtime_ns, kind, name), (plot, unit, time_str))
_RESULT: tuple | None = None    # ((parsed_key, req, running), out_dict)


def _newest(store, requests):
    """(request id, study, kind, .spa path) of the newest collection with a file, and a running collection if any."""
    running = None
    for f in store.recent(LOOK_BACK):
        rq, st = requests.request(f), requests.state(f)
        studies = None
        if running is None and st.get("state") not in requests.FINISHED and st.get("stage") == "running":
            studies = requests.studies(f) or {}
            s = studies.get(st.get("study") or "") or {}
            if s.get("kind") in ("background", "spectrum"):
                running = f"{rq.get('id')}: collecting {st.get('study')}"
        for name in reversed(rq.get("order") or []):
            res = requests.result(f, name) or {}
            spa = (res.get("files") or {}).get("spa")
            if res.get("complete") and spa and (Path(f) / spa).is_file():
                if studies is None:
                    studies = requests.studies(f) or {}
                kind = (studies.get(name) or {}).get("kind", "")
                return (rq.get("id"), name, kind, Path(f) / spa), running
    return None, running


def collect() -> dict:
    """What the view window draws now: the newest collected spectrum (or background), else "no data yet"."""
    global _PARSED, _RESULT
    from lab_translator import requests as R
    from . import api, instrument, spa
    found, running = _newest(api.STORE, R)
    if found is None:
        rkey = (None, None, running)
        if _RESULT is not None and _RESULT[0] == rkey:
            return _RESULT[1]
        out = {**NO_DATA, **({"note": running + " (the spectrum appears when OMNIC has finished)"} if running else {})}
        _RESULT = (rkey, out)
        return out
    req, name, kind, path = found
    st = path.stat()
    pkey = (str(path), st.st_size, st.st_mtime_ns, kind, name)
    rkey = (pkey, req, running)
    if _RESULT is not None and _RESULT[0] == rkey:
        return _RESULT[1]
    if _PARSED is not None and _PARSED[0] == pkey:
        p, unit, when = _PARSED[1]
    else:
        h = spa.read(path)
        unit = "single beam" if kind == "background" else (h.get("final_format") or "")
        p = instrument.spectrum_plot(h, name, unit, {"spa": path.name})
        when = time.strftime("%H:%M:%S", time.localtime(st.st_mtime))
        _PARSED = (pkey, (p, unit, when))
    note = f"{req} / {name}"
    if running:
        note += f"; now {running} (the spectrum appears when OMNIC has finished)"
    out = {"title": p["title"], "unit": unit, "x_label": "cm-1", "series": p["series"],
           "points": len(p["series"][0]["x"]), "expected": None, "live": False,
           "time": when, "note": note, "file": str(path)}
    _RESULT = (rkey, out)
    return out
