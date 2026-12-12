"""facility_session.py: `ftirt session` on a facility PC: labt's session window with ftirt's part.

labt's window shows whose session it is, the line to pair a chat (with its QR code), End session, and ftirt's part
through `Panel`: the instrument now, the bridge, the request with its go-ahead question (Yes / No) and STOP.

The window also hosts the bridge when none runs (as dsxt's session does): a user who starts a session at the PC has
the bridge in their own desktop, where their OMNIC runs. It stops with the session (End session, the window closed,
the installer's request to end), after a running request has put OMNIC's settings back (labt's end_when_free).
"""
from __future__ import annotations

from lab_translator import goahead
from lab_translator import requests as R

from . import api, config, instrument
from .facility import FAC, _holder, with_instructions

WHERE = "the session window at the PC"
HOSTED: dict = {}               # the bridge this window hosts, if it hosts one


def host_bridge():
    """Serve the bridge in this process when no other serves its folder; returns it (None: another serves)."""
    b = instrument.make_bridge(kind="session")
    if b.other_bridge():
        return None
    b.serve_in_background()
    HOSTED["bridge"] = b
    return b


def end_hosted() -> None:
    """Stop the hosted bridge, once a request holding the instrument has finished (or after labt's wait)."""
    from lab_translator.lock import InstrumentLock
    b = HOSTED.pop("bridge", None)
    if b is not None:
        b.end_when_free(lambda: InstrumentLock(config.lock_path()).holder())


def _omnic_text() -> str:
    from lab_translator import bridge as B
    c = B.Client("ftirt", config.bridge_dir())
    hb = c.heartbeat()
    ok, why = c.alive(hb)
    if not ok:
        return f"not known: {why}"
    d = hb.get("instrument") or {}
    if not d:
        return "not looked at yet"
    if not d.get("reachable"):
        return f"not reachable: {d.get('why') or 'OMNIC does not answer'}"
    return "reachable, " + ("busy" if d.get("busy") else "idle") + (
        f"; a dialog waits: {', '.join(d['dialogs'])}" if d.get("dialogs") else "")


def _bridge_row() -> list:
    if HOSTED.get("bridge"):
        return ["the bridge", "in this window"]
    from lab_translator import bridge as B
    c = B.Client("ftirt", config.bridge_dir())
    hb = c.heartbeat()
    return ["the bridge", f"another (pid {hb.get('pid')})" if c.alive(hb)[0] else "not running"]


class Panel:
    """What labt's session window shows of ftirt (labt.sessionui: view, stop, answer, close)."""

    def __init__(self, minimized: bool = False):
        self._minimize = minimized

    def view(self) -> dict:
        """Called by labt's window every second, on its own thread: files only, never a call to the bridge. OMNIC's
        state is the bridge's heartbeat (it refreshes it every few seconds). Until 2026.12.11.47 this asked the bridge
        for its status and waited: the bridge, in this process, opened DDE conversations, whose broadcast waits for
        every top-level window, this one too, which was waiting on the bridge (the desktop slowed down, 21:25)."""
        if self._minimize:                 # the log-in shortcut's --minimized: labt's sessionui.main takes no such
            self._minimize = False         # option (E3, 2026-12-12 00:53: a full window), and Tk ignores the
            _iconify()                     # shortcut's SW_SHOWMINIMIZED; view() is the first call on its Tk thread
        rows = [["the FTIR", _omnic_text()]]
        try:
            rows.append(_bridge_row())
        except Exception:  # noqa: BLE001
            pass
        out = {"rows": rows, "warnings": [], "request": {}}
        h = _holder()
        f = api.STORE.find(h["request"]) if h and h.get("request") else None
        if f:
            st, q = R.state(f), goahead.pending(f)
            out["request"] = {"request": h["request"], "question": (q or {}).get("text") or "",
                              "line": f"{h['request']} ({h.get('user') or '?'}): {st.get('state')} "
                                      f"{st.get('study') or ''}".strip(),
                              "can_answer": bool(q), "can_stop": True}
        return out

    def stop(self, request: str) -> None:
        api.cancel(request, by=WHERE)

    def answer(self, request: str, yes: bool) -> None:
        f = api.STORE.find(request)
        q = goahead.pending(f) if f else None
        if q:
            goahead.answer(f, q["id"], "yes" if yes else "no", "window")

    def close(self) -> None:
        pass


def _iconify() -> None:
    try:
        import tkinter
        root = tkinter._default_root            # labt's window, the process's first Tk
        if root is not None:
            root.iconify()
    except Exception:  # noqa: BLE001 - a window left open is no failure
        pass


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
