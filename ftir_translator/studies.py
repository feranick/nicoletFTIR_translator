"""studies.py: the study format: what a chat may ask, how it is checked, how long it takes (planning.md section 2).

A request is {name: study}; each study has a `kind`:
  background   a background, which replaces OMNIC's current one (the crystal clean and empty)
  spectrum     a sample spectrum, read back from the .spa OMNIC exports (the sample on the crystal)
Both need a person's go-ahead, asked before each collection: one sample on the crystal at a time. Unset keys take
the profile's defaults (resolution 1 cm-1, 32 scans, absorbance). Every error says the fix.

The admin's kinds (Nicola, 2026-12-11: alignment, laser calibration, diagnostics and bench settings, for the admin
only; never a facility user's, whatever the policy says: facility.kind_errors):
  diagnostics  read only: OMNIC, the Bench group, the reference background's interferogram against OMNIC's range
  alignment    OMNIC's AutoTune (about 4 min), after a person's go-ahead (nothing on the crystal)
  bench        Bench Gain and/or Velocity, each one of the profile's lists, read back; kept until OMNIC restarts
Laser verification is not a kind yet: its DDE command is not known (planning.md 2.3).
"""
from __future__ import annotations

import math
import re

ADMIN_KINDS = ("diagnostics", "alignment", "bench")
KINDS = ("background", "spectrum") + ADMIN_KINDS
DEFAULT_KINDS = ("background", "spectrum")      # what a facility user may run until an admin allows otherwise
GO_AHEAD_KINDS = ("background", "spectrum", "alignment")    # a person allows each, at the PC (or in the chat)
# What a chat gets of the results (labt's compact, 2026.12.12.6): lists over 30 items cut to 30 evenly spaced ones.
# "series" cuts only lists of numbers, of rows of numbers or of records of numbers: ftirt's tables (an alignment's
# stages, warnings, a request's studies) stay whole whatever their length; a spectrum's values, were one ever put in a
# result (today they are in the .spa and .csv files), would be cut. WHOLE_IN_CHAT names more parts to keep whole.
WHOLE_IN_CHAT: tuple = ()
CUT_IN_CHAT = "series"
# ftirt's line after labt's reporting note, in every `instrument` and `study_status` answer (labt 2026.12.16.1: chats
# linked values of their own accord despite the instructions; the note travels with the values).
REPORTING = ("ftirt's own judgements (`verdict`, `warnings`, `unreliable_because`, `background_check`) are its text: "
             "quote them, and add none of your own about OMNIC, the bench or the sample.")
REFERENCES_REPORTING = ("Reference library scores (`hqi`, `hqi_deriv`, `peak_f1`, `recall`, `precision`) are "
                        "similarity metrics against the installed local libraries only, not a confirmed material "
                        "identification: report candidate scores, `libraries_searched` coverage, and unexplained bands "
                        "as returned, and do not claim a match beyond those numbers.")
FORMATS = ("absorbance", "transmittance")
KEYS = {"background": ("kind", "scans", "resolution", "title"),
        "spectrum": ("kind", "scans", "resolution", "title", "format"),
        "diagnostics": ("kind",), "alignment": ("kind",), "bench": ("kind", "gain", "velocity")}
# a title goes inside a DDE command ([CollectSample "<title>" ...]): nothing that could end or add a command
TITLE = re.compile(r'[^"\[\];\x00-\x1f]{1,100}')
TIMING = {"s_per_scan_at_1": 2.875, "overhead_s": 5.0}         # OMNIC's 1:32 for 32 scans at 1 cm-1, +5 s (P1.10)

FORMAT = {
    "kinds": {
        "background": {
            "scans": "how many scans (1 to the profile's scans_max; default the profile's, 32)",
            "resolution": "cm-1, one of the profile's resolutions (default 1)",
            "title": "optional, up to 100 characters, no quotes, brackets or semicolons",
            "go_ahead": "yes: a person confirms the crystal is clean and empty; it replaces OMNIC's background",
            "example": {"kind": "background"}},
        "spectrum": {
            "title": "the spectrum's title in OMNIC (default the study's name); up to 100 characters, no quotes, "
                     "brackets or semicolons",
            "scans": "how many scans (default 32)", "resolution": "cm-1 (default 1)",
            "format": "absorbance or transmittance (default absorbance)",
            "go_ahead": "yes: a person confirms the sample is on the crystal, the pressure arm down",
            "example": {"kind": "spectrum", "title": "PET film", "scans": 32}},
        "diagnostics": {
            "admin": "the instrument admin's only",
            "what": "read only: OMNIC's state, the bench (gain, velocity, aperture, source, beamsplitter, detector, "
                    "range: flagged when not the profile's), a stopped alignment, and the newest background's "
                    "interferogram (the reference's too when it differs): its peak against OMNIC's acceptable range "
                    "at the gain it was collected at",
            "go_ahead": "no: nothing changes",
            "example": {"kind": "diagnostics"}},
        "alignment": {
            "admin": "the instrument admin's only",
            "what": "OMNIC's automatic alignment (AutoTune), about 4 minutes; its stages reported as it goes",
            "go_ahead": "yes: a person confirms nothing is on the crystal (or its cover is) and the sample area is closed",
            "example": {"kind": "alignment"}},
        "bench": {
            "admin": "the instrument admin's only",
            "gain": "one of the profile's bench.gains (OMNIC's Gain list)",
            "velocity": "optical velocity, one of the profile's bench.velocities (OMNIC's list)",
            "go_ahead": "no: nothing moves; the settings stay until OMNIC is restarted (it opens default.exp again)",
            "example": {"kind": "bench", "gain": 1}},
    },
    "conventions": ("A request is {name: study}; studies run in `order` (run_studies' list of the names), else in "
                    "the order the names arrive, which on the way from a chat may be sorted alphabetically "
                    "(2026-12-11 21:50): give order whenever it matters. Each collection runs after its own go-ahead "
                    "(a person changes the sample between them). A spectrum needs a current background: start a "
                    "request with one unless the person says OMNIC has one. Units: cm-1, s."),
}


def describe(kind: str | None = None, allowed_kinds=None) -> dict:
    """FORMAT filtered by facility policy (`allowed_kinds`) and optional `kind` (single or comma-separated)."""
    all_kinds = FORMAT["kinds"]
    avail = [k for k in all_kinds if allowed_kinds is None or k in allowed_kinds]
    extra: dict = {}
    if kind:
        req = [x.strip() for x in re.split(r"[,\s]+", str(kind)) if x.strip()]
        picked = [k for k in req if k in avail]
        unknown = [k for k in req if k not in avail]
        kinds_out = {k: all_kinds[k] for k in picked}
        extra["all_kinds"] = avail
        if unknown:
            extra["unknown_kinds"] = unknown
    else:
        kinds_out = {k: all_kinds[k] for k in avail}
    return {"kinds": kinds_out, **extra, "conventions": FORMAT["conventions"]}


def resolved(name: str, study: dict, prof: dict) -> dict:
    """The study with the profile's defaults for its unset keys."""
    if study.get("kind") in ADMIN_KINDS:
        return {k: v for k, v in study.items()}
    c = prof["collect"]
    out = {"kind": study["kind"], "scans": int(study.get("scans", c["scans"])),
           "resolution": float(study.get("resolution", c["resolution"]))}
    if study["kind"] == "spectrum":
        out["title"] = str(study.get("title") or name)
        out["format"] = str(study.get("format", c["format"])).lower()
    elif study.get("title"):
        out["title"] = str(study["title"])
    return out


def estimate_s(study: dict, prof: dict | None = None) -> float:
    """A collection's time: OMNIC's per-scan time at 1 cm-1 scaled by 1/resolution (the scan's length), plus
    processing (measured at 1 cm-1 only)."""
    k = study.get("kind")
    if k == "alignment":
        return float((prof or {}).get("admin", {}).get("alignment_s", 240.0))
    if k in ADMIN_KINDS:
        return 5.0
    t = (prof or {}).get("collect", {}).get("timing") or TIMING
    res = float(study.get("resolution") or 1.0)
    return t["overhead_s"] + int(study.get("scans") or 0) * t["s_per_scan_at_1"] / res


def check(name: str, study, prof: dict) -> list[str]:
    """Every error in one study, each saying the fix."""
    if not isinstance(study, dict):
        return [f"{name}: a study is an object with a kind ({', '.join(KINDS)})"]
    k = study.get("kind")
    if k not in KINDS:
        return [f"{name}: kind {k!r} is not one of {', '.join(KINDS)}"]
    if k in ADMIN_KINDS:
        return _admin_check(name, study, prof)
    lim, c = prof["limits"], prof["collect"]
    errors = []
    s = study.get("scans", c["scans"])
    if not isinstance(s, int) or isinstance(s, bool) or s < 1:
        errors.append(f"{name}: scans: a whole number, at least 1")
    elif s > lim["scans_max"]:
        errors.append(f"{name}: scans {s} is over {lim['scans_max']:g} (the profile's scans_max)")
    r = study.get("resolution", c["resolution"])
    if not isinstance(r, (int, float)) or isinstance(r, bool) or not math.isfinite(r) or \
            float(r) not in [float(x) for x in c["resolutions"]]:
        errors.append(f"{name}: resolution {r!r}: one of {', '.join(f'{float(x):g}' for x in c['resolutions'])} "
                      "cm-1 (the profile's resolutions)")
    title = study.get("title") if study.get("title") is not None else (name if k == "spectrum" else None)
    if title is not None and not (isinstance(title, str) and TITLE.fullmatch(title)):
        errors.append(f"{name}: title {title!r}: up to 100 characters, without quotes, brackets, semicolons or line "
                      "breaks" + (" (a spectrum's title is the study's name unless given)" if k == "spectrum" else ""))
    if k == "spectrum" and str(study.get("format", c["format"])).lower() not in FORMATS:
        errors.append(f"{name}: format {study.get('format')!r}: absorbance or transmittance")
    extra = set(study) - set(KEYS[k])
    if extra:
        errors.append(f"{name}: unknown keys {', '.join(sorted(extra))} (study_format lists each kind's)")
    if not errors:
        est = estimate_s(resolved(name, study, prof), prof)
        if est > lim["study_minutes_max"] * 60:
            errors.append(f"{name}: about {est / 60:.1f} min is over the longest study "
                          f"({lim['study_minutes_max']:g} min): fewer scans or a coarser resolution")
    return errors


def _admin_check(name: str, study: dict, prof: dict) -> list[str]:
    k, errors = study["kind"], []
    extra = set(study) - set(KEYS[k])
    if extra:
        errors.append(f"{name}: unknown keys {', '.join(sorted(extra))} (study_format lists each kind's)")
    if k == "bench":
        b = prof.get("bench", {})
        if not any(x in study for x in ("gain", "velocity")):
            errors.append(f"{name}: a bench study sets gain, velocity or both")
        for key, lst in (("gain", "gains"), ("velocity", "velocities")):
            if key in study:
                v, allowed = study[key], [float(x) for x in b.get(lst, [])]
                if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or \
                        not any(abs(float(v) - a) <= 1e-4 * max(1.0, a) for a in allowed):
                    errors.append(f"{name}: {key} {v!r}: one of {', '.join(f'{a:g}' for a in allowed)} (the "
                                  f"profile's bench.{lst})")
    return errors


def order_errors(studies: dict, order) -> list:
    """`order`, when given: every study's name once, nothing else."""
    if order is None or order == []:
        return []
    if not isinstance(order, list) or not all(isinstance(n, str) for n in order):
        return ["order: a list of the studies' names"]
    errs = []
    if len(set(order)) != len(order):
        errs.append("order: each name once")
    missing, extra = [n for n in studies if n not in order], [n for n in order if n not in studies]
    if missing:
        errs.append(f"order: missing {', '.join(missing)}")
    if extra:
        errs.append(f"order: no study named {', '.join(extra)}")
    return errs


def validate(studies, prof: dict, order=None) -> dict:
    """{ok, studies: {name: {ok, kind, errors, estimate_s}}, order, minutes, errors}. `order`: the names in the order
    they run (a chat's {name: study} may reach ftirt with its names sorted); else the order they came in."""
    if not isinstance(studies, dict) or not studies:
        return {"ok": False, "studies": {}, "order": [], "minutes": 0, "errors": ["studies: {name: study}, at least one"]}
    oerr = order_errors(studies, order)
    out, total = {}, 0.0
    for name, s in studies.items():
        errs = check(name, s, prof)
        est = estimate_s(resolved(name, s, prof), prof) if not errs else 0.0
        total += est
        out[name] = {"ok": not errs, "kind": s.get("kind") if isinstance(s, dict) else None, "errors": errs,
                     "estimate_s": round(est, 1)}
    return {"ok": all(r["ok"] for r in out.values()) and not oerr, "studies": out,
            "order": list(order) if order and not oerr else list(studies), "minutes": round(total / 60.0, 2),
            "errors": oerr}


def question_text(name: str, study: dict, prof: dict) -> str:
    """The go-ahead's question for one collection: what the person must have done, and what ftirt will do."""
    if study.get("kind") == "alignment":
        return (f"ftirt will align the bench ({name}: OMNIC's AutoTune, about {estimate_s(study, prof) / 60:.0f} "
                "min). Is nothing on the crystal (or the cover on it), the pressure arm up and the sample area closed? "
                "Answer yes or no.")
    s = resolved(name, study, prof)
    how = f"{s['scans']} scans at {s['resolution']:g} cm-1, about {estimate_s(s, prof):.0f} s"
    if s["kind"] == "background":
        return (f"ftirt will collect a background ({name}: {how}); it replaces OMNIC's current background. Is the "
                "crystal clean and empty (or the cover on it)? Answer yes or no.")
    return (f"ftirt will collect the spectrum \"{s['title']}\" ({how}). Is the sample on the crystal, the pressure "
            "arm down? Answer yes or no.")
