"""facility_session.py: `ftirt session` on a facility PC: labt's session window with ftirt's part.

labt's window shows whose session it is, the line to pair a chat (with its QR code), End session, and ftirt's part
through session.Panel: the FTIR now, the bridge, the request with its go-ahead question (Yes / No) and STOP.

The window also hosts the bridge when none serves its folder (labt's bridge.Host, as the single-mode window does): a
user who starts a session at the PC has the bridge in their own desktop, where their OMNIC runs. It stops with the
session (End session, the window closed, the installer's request to end), after a running request has put OMNIC's
settings back (labt's end_when_free).

labt's facility window (sessionui.main, labt 2026.12.10.23) takes no 'minimized': the log-in shortcut's
`--minimized` is honoured here, the panel iconifying the window at its first view (E3, 2026-12-12 00:53: a full
window at log-in; planning.md 2.6, note 3).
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


def _iconify() -> None:
    try:
        import tkinter
        root = tkinter._default_root            # labt's window, the process's first Tk
        if root is not None:
            root.iconify()
    except Exception:  # noqa: BLE001 - a window left open is no failure
        pass


class Panel(session.Panel):
    """session.Panel, with where the bridge runs; minimized at its first view when asked."""

    def __init__(self, minimized: bool = False):
        self._minimize = minimized

    def rows(self) -> list:
        rows = super().rows()
        try:
            rows.append(_bridge_row())
        except Exception:  # noqa: BLE001
            pass
        return rows

    def view(self) -> dict:
        if self._minimize:             # view() is the first call on the window's Tk thread
            self._minimize = False
            _iconify()
        return super().view()


def main(minimized: bool = False) -> int:
    from lab_translator import sessions, sessionui
    from .runner import LIFE
    if not FAC.active():
        print("ftirt session is for a facility PC: ftirt admin init first (an Administrator, once)")
        return 1
    LIFE.watch_exit(on_exit=end_hosted)

    def factory():
        s = sessions.Session(FAC)          # refused (not allowed, another account's session): no bridge started
        host_bridge()
        return s
    with_instructions()
    try:
        return sessionui.main(factory, Panel(minimized=minimized), close_extra=end_hosted)
    finally:
        end_hosted()
