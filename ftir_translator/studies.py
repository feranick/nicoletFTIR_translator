"""studies.py: the study format: what a chat may ask, how it is checked, how long it takes (planning.md section 2).

A request is {name: study}; each study has a `kind`:
  background   a background, which replaces OMNIC's current one (the crystal clean and empty)
  spectrum     a sample spectrum, read back from the .spa OMNIC exports (the sample on the crystal)
Both need a person's go-ahead, asked before each collection: one sample on the crystal at a time. Unset keys take
the profile's defaults (resolution 1 cm-1, 32 scans, absorbance). Every error says the fix.
"""
from __future__ import annotations

import re

KINDS = ("background", "spectrum")
DEFAULT_KINDS = ("background", "spectrum")      # what a facility user may run until an admin allows otherwise
GO_AHEAD_KINDS = ("background", "spectrum")     # a person allows each, at the PC (or in the chat if allowed)
FORMATS = ("absorbance", "transmittance")
KEYS = {"background": ("kind", "scans", "resolution", "title"),
        "spectrum": ("kind", "scans", "resolution", "title", "format")}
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
    },
    "conventions": ("A request is {name: study}; studies run in their order, each collection after its own go-ahead "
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
    lim, c = prof["limits"], prof["collect"]
    errors = []
    s = study.get("scans", c["scans"])
    if not isinstance(s, int) or isinstance(s, bool) or s < 1:
        errors.append(f"{name}: scans: a whole number, at least 1")
    elif s > lim["scans_max"]:
        errors.append(f"{name}: scans {s} is over {lim['scans_max']:g} (the profile's scans_max)")
    r = study.get("resolution", c["resolution"])
    if not isinstance(r, (int, float)) or isinstance(r, bool) or float(r) not in [float(x) for x in c["resolutions"]]:
        errors.append(f"{name}: resolution {r!r}: one of {', '.join(f'{float(x):g}' for x in c['resolutions'])} "
                      "cm-1 (the profile's resolutions)")
    title = study.get("title", name if k == "spectrum" else None)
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


def validate(studies, prof: dict) -> dict:
    """{ok, studies: {name: {ok, kind, errors, estimate_s}}, order, minutes, errors}."""
    if not isinstance(studies, dict) or not studies:
        return {"ok": False, "studies": {}, "order": [], "minutes": 0, "errors": ["studies: {name: study}, at least one"]}
    out, total = {}, 0.0
    for name, s in studies.items():
        errs = check(name, s, prof)
        est = estimate_s(resolved(name, s, prof), prof) if not errs else 0.0
        total += est
        out[name] = {"ok": not errs, "kind": s.get("kind") if isinstance(s, dict) else None, "errors": errs,
                     "estimate_s": round(est, 1)}
    return {"ok": all(r["ok"] for r in out.values()), "studies": out, "order": list(studies),
            "minutes": round(total / 60.0, 2), "errors": []}


def question_text(name: str, study: dict, prof: dict) -> str:
    """The go-ahead's question for one collection: what the person must have done, and what ftirt will do."""
    s = resolved(name, study, prof)
    how = f"{s['scans']} scans at {s['resolution']:g} cm-1, about {estimate_s(s, prof):.0f} s"
    if s["kind"] == "background":
        return (f"ftirt will collect a background ({name}: {how}); it replaces OMNIC's current background. Is the "
                "crystal clean and empty? Answer yes or no.")
    return (f"ftirt will collect the spectrum \"{s['title']}\" ({how}). Is the sample on the crystal, the pressure "
            "arm down? Answer yes or no.")
