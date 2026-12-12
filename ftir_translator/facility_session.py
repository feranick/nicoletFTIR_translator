"""facility_session.py: `ftirt session` on a facility PC: labt's session window with ftirt's part.

labt's window shows whose session it is, the line to pair a chat (with its QR code), End session, and ftirt's part
through session.Panel: the FTIR now, the bridge, the request with its go-ahead question (Yes / No) and STOP.

The window also hosts the bridge when none serves its folder (labt's bridge.Host, as the single-mode window does): a
user who starts a session at the PC has the bridge in their own desktop, where their OMNIC runs. It stops with the
session (End session, the window closed, the installer's request to end), after a running request has put OMNIC's
settings back (labt's end_when_free).

The log-in shortcut's `--minimized` goes to labt's window (sessionui.main's `minimized`, labt 2026.12.12.1; E3,
2026-12-12 00:53: a full window at log-in, ftirt .50-.51 iconified it from the panel instead).
"""
from __future__ import annotations

from . import config, session
from .facility import FAC, with_instructions

HOSTED: dict = {}               # the bridge this window hosts (its Host), if it hosts one


def host_bridge():
    """Serve the bridge in this process when no other serves its folder; returns its Host (None: another serves)."""
    from . import instrument
    h = instrument.host()
    if not h.start():
        return None
    HOSTED["host"] = h
    return h


def end_hosted() -> None:
    """Stop the hosted bridge, once a request holding the instrument has finished (or after labt's wait)."""
    h = HOSTED.pop("host", None)
    if h is not None:
        h.end_when_free()


def _bridge_row() -> list:
    if HOSTED.get("host"):
        return ["the bridge", "in this window"]
    from lab_translator import bridge as B
    c = B.Client("ftirt", config.bridge_dir())
    hb = c.heartbeat()
    return ["the bridge", f"another (pid {hb.get('pid')}, {hb.get('kind')})" if c.alive(hb)[0] else "not running"]


class Panel(session.Panel):
    """session.Panel, with where the bridge runs."""

    def rows(self) -> list:
        rows = super().rows()
        try:
            rows.append(_bridge_row())
        except Exception:  # noqa: BLE001
            pass
        return rows


def make_session(serve: bool = True):
    """The session, then the bridge in this window. Refused (not allowed, another account's session): no bridge
    started. The session's first reach check runs before the bridge serves (OMNIC is reached through it), so it is
    checked again at once; labt (2026.12.12.2) also checks again every 10 s while it fails, which covers OMNIC opened
    after the session started (instront 2026-12-12: "cannot be reached ... the bridge has never run" stayed red)."""
    from lab_translator import sessions
    s = sessions.Session(FAC, serve=serve)
    if host_bridge():
        s.recheck_reach()
    return s


def main(minimized: bool = False) -> int:
    from lab_translator import sessionui
    from .runner import LIFE
    if not FAC.active():
        print("ftirt session is for a facility PC: ftirt admin init first (an Administrator, once)")
        return 1
    LIFE.watch_exit(on_exit=end_hosted)
    with_instructions()
    try:
        return sessionui.main(make_session, Panel(), close_extra=end_hosted, minimized=minimized)
    finally:
        end_hosted()
