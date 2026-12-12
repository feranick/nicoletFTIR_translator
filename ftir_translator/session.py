"""session.py: `ftirt session`, the session window at the PC (Start > ftirt > ftirt session, or at log-in).

OMNIC answers DDE only in its own desktop session, so the bridge runs there, in this window (labt's bridge.Host and
sessionui.single_main since labt 2026.12.10.23; dsxt's session, then ftirt's own until 2026.12.12.50, were the
model): a person at the PC sees in one place the bridge (idle, or the verb it is answering), the FTIR now
(`Panel.rows`: OMNIC reachable, busy, the dialog it shows), the request with its go-ahead question (Yes / No) and
STOP, the last steps, End session (a running request is stopped and puts OMNIC's settings back first, then the bridge
stops) and Always on top. One at a time: a second `ftirt session` brings the first to the front. `ftirt bridge start`
over SSH opens it, minimized, in the account's desktop; the installer's request to end closes it cleanly.

On a facility PC `ftirt session` is labt's facility window instead (facility_session.py: pairing, the line and its
QR code), which hosts the same bridge and shows the same `Panel`. Logging off ends the session and its bridge, as it
ends OMNIC: lock the screen or disconnect instead. `ftirt bridge` (a console) stays, for tests.

`Panel.view` runs on the window's thread every second: it reads files only (the bridge's heartbeat, the lock, the
request's folder), never the bridge or OMNIC. Until 2026.12.11.47 it asked the bridge for OMNIC's status and waited:
the bridge, in this process, opened DDE conversations, whose broadcast waits for every top-level window, this one
too, which was waiting on the bridge (the whole desktop slowed down, 2026-12-11 21:25).
"""
from __future__ import annotations

from lab_translator import goahead
from lab_translator import requests as R
from lab_translator.lock import InstrumentLock

from . import __version__, api, config

WHERE = "the session window at the PC"
TITLE = "the FTIR"


def holder() -> dict | None:
    return InstrumentLock(config.lock_path()).holder()


def omnic_text() -> str:
    """OMNIC as the bridge's heartbeat last saw it (the bridge refreshes it every few seconds)."""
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


class Panel:
    """What the session windows (labt.sessionui: single mode and the facility's) show of ftirt: view, stop, answer,
    close."""

    def rows(self) -> list:
        return [[TITLE, omnic_text()]]

    def view(self) -> dict:
        try:
            rows = self.rows()
        except Exception as ex:  # noqa: BLE001
            rows = [[TITLE, f"not known: {ex}"]]
        out = {"rows": rows, "warnings": [], "request": {}}
        h = holder()
        f = api.STORE.find(h["request"]) if h and h.get("request") else None
        if f:
            st, q = R.state(f), goahead.pending(f)
            if st.get("state") not in R.FINISHED:
                line = ", ".join(str(x) for x in (st.get("state"), st.get("stage"), st.get("study")) if x)
                out["request"] = {"request": h["request"], "question": (q or {}).get("text") or "",
                                  "line": f"{h['request']} ({h.get('user') or '?'}): {line}",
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


def main(minimized: bool = False, close_after: float | None = None) -> int:
    from lab_translator import sessionui
    from . import instrument
    from .runner import LIFE
    if config.facility_active() and not close_after:   # a facility PC: labt's window (pairing), the same bridge
        from . import facility_session
        return facility_session.main(minimized=minimized)
    return sessionui.single_main(instrument.host(), Panel(), "ftirt", TITLE, __version__, lifecycle=LIFE,
                                 minimized=minimized, close_after=close_after, sim=config.simulated())
