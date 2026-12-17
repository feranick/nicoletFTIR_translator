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


def _newest(store, requests):
    """(request id, study, kind, .spa path) of the newest collection with a file, and a running collection if any."""
    running = None
    for f in store.recent(LOOK_BACK):
        rq, st = requests.request(f), requests.state(f)
        if running is None and st.get("state") not in requests.FINISHED and st.get("stage") == "running":
            s = (rq.get("studies") or {}).get(st.get("study") or "", {})
            if s.get("kind") in ("background", "spectrum"):
                running = f"{rq.get('id')}: collecting {st.get('study')}"
        for name in reversed(rq.get("order") or []):
            res = requests.result(f, name) or {}
            spa = (res.get("files") or {}).get("spa")
            if res.get("complete") and spa and (Path(f) / spa).is_file():
                kind = (rq.get("studies") or {}).get(name, {}).get("kind", "")
                return (rq.get("id"), name, kind, Path(f) / spa), running
    return None, running


def collect() -> dict:
    """What the view window draws now: the newest collected spectrum (or background), else "no data yet"."""
    from lab_translator import requests as R
    from . import api, instrument, spa
    found, running = _newest(api.STORE, R)
    if found is None:
        return {**NO_DATA, **({"note": running + " (the spectrum appears when OMNIC has finished)"} if running else {})}
    req, name, kind, path = found
    h = spa.read(path)
    unit = "single beam" if kind == "background" else (h.get("final_format") or "")
    p = instrument.spectrum_plot(h, name, unit, {"spa": path.name})
    note = f"{req} / {name}"
    if running:
        note += f"; now {running} (the spectrum appears when OMNIC has finished)"
    return {"title": p["title"], "unit": unit, "x_label": "cm-1", "series": p["series"],
            "points": len(p["series"][0]["x"]), "expected": None, "live": False,
            "time": time.strftime("%H:%M:%S", time.localtime(path.stat().st_mtime)), "note": note, "file": str(path)}
