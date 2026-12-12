"""facility.py: ftirt on a shared facility PC, through labt (lab_translator).

ftirt describes itself once (`INSTRUMENT`) and labt does the rest: who is asking (single, admin, user), the admin's
policy and each account's limits, the usage log, the session (pairing, `/mcp` over HTTPS, the session window), the
admin page, labt-client.

  The facility folder   FTIRT_FACILITY, else %ProgramData%\\ftirt on Windows; active once
                        `ftirt admin init` made facility.json. Every account then reads the profile there and takes
                        the lock in its live\\ folder (one request at a time, whoever's); requests and results stay in
                        each account's own output folder.
  Limits                the profile's are the instrument's own; the policy lowers them per account (LIMITS). A request
                        keeps the limits it was validated with for its whole run.
"""
from __future__ import annotations

from lab_translator.facility import Facility
from lab_translator.instrument import Instrument, Limit

from . import __version__, config, profile, studies

# Each limit an admin may lower per account: its policy key, label, unit, and where the instrument's own maximum is in
# the profile's "limits".
LIMITS = [
    Limit("study_minutes_max", "longest study", "min", "study_minutes_max"),
    Limit("scans_max", "most scans in a collection", "", "scans_max", integer=True),
]


def _holder() -> dict | None:
    from lab_translator.lock import InstrumentLock
    h = InstrumentLock(config.lock_path()).holder()
    if not h:
        return None
    return {"request": h.get("request"), "user": h.get("user"), "since": h.get("since"), "pid": h.get("pid")}


def _cancel(request: str, by: str) -> dict:
    from . import api
    return api.cancel(request, by)


def _reach() -> dict:
    """Can this account reach the FTIR? OMNIC running, answering DDE in this session."""
    from . import instrument
    try:
        st = instrument.connect().status()
    except Exception as ex:  # noqa: BLE001
        return {"ok": False, "error": str(ex), "note": "the FTIR cannot be reached"}
    return {"ok": True} if st.get("reachable") else {"ok": False, "error": st.get("why") or "not reachable",
                                                     "note": "the FTIR cannot be reached"}


class _LazyTools:
    """The MCP server's tools, imported when a session first lists them (the mcp package only where it is used)."""

    def __init__(self):
        self._t = None

    def _get(self):
        if self._t is None:
            from lab_translator.sessions import MCPTools
            from . import mcp_server
            self._t = MCPTools(mcp_server.server, names=mcp_server.USER_TOOLS)
        return self._t

    def list(self) -> list:
        return self._get().list()

    def call(self, name: str, args: dict) -> dict:
        return self._get().call(name, args)


def _kind_errors(name: str, study, kinds, user: str):
    """labt's hook for a facility user's study: the admin's kinds (diagnostics, alignment, bench) are never a user's,
    whatever the policy lists (Nicola, 2026-12-11); every other kind follows labt's rule (None)."""
    k = study.get("kind") if isinstance(study, dict) else None
    if k in studies.ADMIN_KINDS:
        return [f"{name}: kind '{k}' is the instrument admin's only: ask the instrument's admin"]
    return None


INSTRUMENT = Instrument(
    tool="ftirt", title="the FTIR", prefix="FTIRT", port=8913, version=__version__,
    repo="https://github.com/feranick/nicoletFTIR_translator",                                      # its releases hold labt-client-ftirt
    home=config.home, facility_dir=config.facility_dir,
    profile=profile.load, profile_path=config.profile_path,
    limits=LIMITS, kinds=studies.KINDS, default_kinds=studies.DEFAULT_KINDS,
    live_names=("lock.json", "lock.json.lock", "bridge",
                "background_reference.spa", "background_reference.json",
                "background_last.spa", "background_last.json", "bench_state.json"),
    init_skip=("lock.json", "lock.json.lock", "sim_lock.json", "sim_lock.json.lock",
               "bridge", "sim_bridge", "omnic_exe.json"),
    tools=_LazyTools(), instrument_name=lambda: "Thermo Nicolet iS5 FTIR",
    lock_holder=_holder, cancel=_cancel, reach_check=_reach,
    kind_errors=_kind_errors)
FAC = Facility(INSTRUMENT)


def with_instructions() -> Instrument:
    """INSTRUMENT with the MCP server's instructions (imported only where a session serves them)."""
    if not INSTRUMENT.instructions:
        from . import mcp_server
        INSTRUMENT.instructions = mcp_server.INSTRUCTIONS
    return INSTRUMENT


def other_session() -> dict | None:
    """Another account's live session on this PC (an admin's requests are refused while one runs)."""
    from lab_translator.facility import norm
    from lab_translator.sessions import Files
    if not FAC.active():
        return None
    cur = Files(FAC).current()
    if cur and norm(cur.get("user")) != norm(FAC.access()["user"]):
        return cur
    return None


def session_window_open() -> bool:
    """A facility session's window is open on this PC: the go-ahead can be answered there."""
    from lab_translator.sessions import Files
    try:
        return FAC.active() and Files(FAC).current() is not None
    except Exception:  # noqa: BLE001
        return False
