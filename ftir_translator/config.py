"""config.py: settings (environment variables only) and the folders ftirt writes to.

| Variable | Meaning | Default |
|---|---|---|
| FTIRT_MODE | instrument, or sim (the simulated instrument: any computer, no instrument) | instrument |
| FTIRT_HOME | the profile, the lock (single mode) | ~/ftirt |
| FTIRT_OUT | the request folders; the simulator's state (sim_*) | ~/ftirt_runs |
| FTIRT_PROFILE | the machine profile (a person reviews it) | $HOME/profile.json; on a facility PC, the facility's |
| FTIRT_FACILITY | the facility folder (labt: policy, usage, the shared profile and lock) | %ProgramData%\\ftirt on Windows |
| FTIRT_ACCESS | `user`: this process is a facility user whatever its account (an admin's test entry; labt reads it) | unset |
| FTIRT_SIM_SPEED | how much faster than OMNIC the simulator collects | 10 |
| FTIRT_BRIDGE | `off`: talk DDE to OMNIC directly (only in OMNIC's desktop session; debugging), not through the bridge | on |
| FTIRT_LIBRARIES | path(s) to local ScienceScripts .h5 reference libraries or folders (`os.pathsep`-separated) | %ProgramData%\\ftirt\\libraries (all users on Windows) and $HOME/libraries |
"""
from __future__ import annotations

import os
from pathlib import Path

MODES = ("instrument", "sim")


def _path(var: str, default: Path) -> Path:
    v = os.environ.get(var, "").strip()
    return Path(v).expanduser() if v else default


def mode() -> str:
    m = os.environ.get("FTIRT_MODE", "instrument").strip().lower() or "instrument"
    if m not in MODES:
        raise ValueError(f"FTIRT_MODE={m!r}: use one of {', '.join(MODES)}")
    return m


def simulated() -> bool:
    return mode() == "sim"


def sim_speed() -> float:
    try:
        return max(float(os.environ.get("FTIRT_SIM_SPEED", "10")), 1e-3)
    except ValueError:
        return 10.0


def home() -> Path:
    return _path("FTIRT_HOME", Path.home() / "ftirt")


def out_dir() -> Path:
    return _path("FTIRT_OUT", Path.home() / "ftirt_runs")


def facility_dir() -> Path | None:
    """The facility folder (labt), whether or not `ftirt admin init` has made it."""
    v = os.environ.get("FTIRT_FACILITY", "").strip()
    if v:
        return Path(v).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "ftirt"
    return None


def facility_active() -> bool:
    f = facility_dir()
    return bool(f and (f / "facility.json").exists())


def profile_path() -> Path:
    """The profile: FTIRT_PROFILE; on a facility PC the facility's (every account reads the one a person
    reviewed; users cannot change it); else this account's."""
    default = (facility_dir() / "profile.json") if facility_active() else (home() / "profile.json")
    return _path("FTIRT_PROFILE", default)


def direct() -> bool:
    """FTIRT_BRIDGE=off: OMNIC by DDE from this process (in OMNIC's session), not through the bridge."""
    return os.environ.get("FTIRT_BRIDGE", "on").strip().lower() == "off"


def bridge_dir() -> Path:
    """The bridge's folder (labt's bridge: commands, answers, heartbeat): on a facility PC in live\\, shared by every
    account; else this account's home. The simulator's apart."""
    return _live("bridge")


def background_reference() -> Path:
    """The last clean background (the background check's reference): the instrument's, so on a facility PC in
    live\\, shared by every account; else this account's home. The simulator's apart."""
    name = ("sim_" if simulated() else "") + "background_reference.spa"
    if facility_active():
        return facility_dir() / "live" / name
    return home() / name


def _live(name: str) -> Path:
    """A file of the instrument's (facility PC: live\\, shared by every account; else this account's home); the
    simulator's apart."""
    name = ("sim_" if simulated() else "") + name
    if facility_active():
        return facility_dir() / "live" / name
    return home() / name


def background_last() -> Path:
    """The newest background ftirt collected, clean or not (diagnostics reads its interferogram); beside it
    <name>.json: the bench when it was collected (gain, range)."""
    return _live("background_last.spa")


def bench_state() -> Path:
    """The bench's state as ftirt last left it: an alignment stopped (collections refused until a full one), or one
    completed (the next clean background becomes the reference without a comparison)."""
    return _live("bench_state.json")


def lock_path() -> Path:
    """The instrument lock's record (labt's InstrumentLock adds <name>.lock beside it): on a facility PC in live\\,
    shared by every account (one request at a time, whoever's); else this account's home. The simulator's apart."""
    name = ("sim_" if simulated() else "") + "lock.json"
    if facility_active():
        return facility_dir() / "live" / name
    return home() / name


def shared_library_dir() -> Path | None:
    """Machine-wide reference-library folder accessible to every account (%ProgramData%\\ftirt\\libraries on Windows,
    or $FTIRT_FACILITY/libraries when set), whether or not facility mode (`ftirt admin init`) is active."""
    f = facility_dir()
    return (f / "libraries") if f else None


def library_paths() -> list[Path]:
    """Folders or .h5 files searched for offline ScienceScripts FTIR reference libraries.

    Checks FTIRT_LIBRARIES when set; otherwise checks the shared all-users folder (%ProgramData%\\ftirt\\libraries on
    Windows, or $FTIRT_FACILITY/libraries) first, followed by this account's $HOME/libraries."""
    v = os.environ.get("FTIRT_LIBRARIES", "").strip()
    if v:
        return [Path(p.strip()).expanduser() for p in v.split(os.pathsep) if p.strip()]
    out: list[Path] = []
    shared = shared_library_dir()
    if shared is not None:
        out.append(shared)
    personal = home() / "libraries"
    if not out or personal != out[0]:
        out.append(personal)
    return out


def settings() -> dict:
    return {"FTIRT_MODE": mode(), "FTIRT_HOME": str(home()), "FTIRT_OUT": str(out_dir()),
            "FTIRT_PROFILE": str(profile_path()),
            "FTIRT_FACILITY": str(facility_dir()) if facility_dir() else None, "facility": facility_active(),
            "FTIRT_LIBRARIES": os.pathsep.join(str(p) for p in library_paths())}
