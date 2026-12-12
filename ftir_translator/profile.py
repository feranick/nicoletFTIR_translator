"""profile.py: the machine profile: what this instrument allows, set by a person who knows it (reviewed: true).

Every limit a study is checked against comes from here: the instrument's own maxima (`limits`, labt's facility
policy lowers them per account, never raises them) and how the operator is asked (`operator`). The simulator runs
without a reviewed profile; the instrument does not.
"""
from __future__ import annotations

import copy

from lab_translator import store

from . import config

# The FTIR's own limits and choices (planning.md section 2). Each limit labt's facility policy may lower is a Limit in
# facility.py. A person who knows the instrument checks them against OMNIC (its Resolution list) and sets reviewed.
DEFAULTS = {
    "reviewed": False,                   # a person checked these values against the instrument
    "limits": {
        "study_minutes_max": 10.0,       # the longest study (a collection)
        "scans_max": 256,                # the most scans in one collection
    },
    "collect": {                         # what a study leaves unset (Nicola, 2026-12-11: 1 cm-1, 32 scans)
        "scans": 32,
        "resolution": 1.0,               # cm-1
        "format": "absorbance",
        "resolutions": [0.8, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0],     # cm-1: OMNIC's Resolution list (2026-12-11)
        "timing": {"s_per_scan_at_1": 2.875, "overhead_s": 5.0},    # P1.10: 1:32 for 32 scans at 1 cm-1, +5 s
        "flat_absorbance": 0.02,         # a spectrum whose bands stay under this is flagged: nothing in contact?
        "background_change": 0.02,       # a background this far from the last clean one is flagged: something on it?
    },
    "omnic": {                           # Nicola, 2026-12-11: ftirt starts OMNIC when a request finds it closed
        "start": True,
        "exe": "",                       # omnic32.exe; empty: the path ftirt saw OMNIC run from, or Windows' App Paths
        "start_wait_s": 180.0,           # OMNIC answering DDE and idle within this, or the request is refused
    },
    "bench": {                           # what a bench study may set (the Bench tab's dropdowns: to check against them)
        "gains": [1.0, 2.0, 4.0, 8.0],
        "velocities": [0.4747],          # cm/s: OMNIC's Optical velocity list here has 0.4747 only (DTGS, 21:48)
    },
    "diagnostics": {                     # OMNIC's Bench tab, 2026-12-11 16:57: "Outside acceptable range: 1.0 - 9.8
        "signal_range": {"gain": 1.0, "min": 1.0, "max": 9.8},                     # (Gain:1)", Max 0.97, Min -0.53
        "range_cm1": [4000.0, 400.0],    # the Bench tab's Max / Min range limit (default.exp); 5500 after a stopped
    },                                   # alignment (22:29): flagged
    "admin": {
        "alignment_s": 240.0,            # AutoTune took 228 s (15:45)
        "alignment_max_s": 600.0,        # not idle by then: stopped, the request fails
    },
    "operator": {
        "chat_answers": False,           # the go-ahead may be answered in the chat (confirm): a person turns it on
        "answer_wait_min": 10.0,         # no answer to a go-ahead in this time: that collection is not made
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load() -> dict:
    return _merge(DEFAULTS, store.read_json(config.profile_path()) or {})


def save(prof: dict) -> None:
    config.profile_path().parent.mkdir(parents=True, exist_ok=True)
    store.write_json(config.profile_path(), prof)


def set_value(key: str, value) -> dict:
    """`ftirt profile set limits.move_max_mm 2`: one value, by its dotted key (a person's command)."""
    prof = store.read_json(config.profile_path()) or {}
    d = prof
    parts = key.split(".")
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = value
    save(prof)
    return load()
