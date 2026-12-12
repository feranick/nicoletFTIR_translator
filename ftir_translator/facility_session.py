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


def _bridge_row() -> list:
    if HOSTED.get("bridge"):
        return ["the bridge", "in this window"]
    from lab_translator import bridge as B
    hb = B.Client("ftirt", config.bridge_dir()).heartbeat()
    alive = hb and hb.get("state") != "stopped"
    return ["the bridge", f"another (pid {hb.get('pid')})" if alive else "not running"]


class Panel:
    """What labt's session window shows of ftirt (labt.sessionui: view, stop, answer, close)."""

    def view(self) -> dict:
        try:
            st = instrument.connect().status()
            rows = [["the FTIR", "reachable" if st.get("reachable") else f"not reachable: {st.get('why')}"]]
        except Exception as ex:  # noqa: BLE001
            rows = [["the FTIR", f"not reachable: {ex}"]]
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


def main() -> int:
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
        return sessionui.main(factory, Panel(), close_extra=end_hosted)
    finally:
        end_hosted()
