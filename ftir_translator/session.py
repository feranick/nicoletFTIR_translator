"""session.py: `ftirt session`, the bridge in a window at the PC (Start > ftirt > ftirt session, or at log-in).

OMNIC answers DDE only in its own desktop session, so the bridge runs there. As dsxt's session does (dsxt's
session.py is the model), a session runs the bridge in a thread of a small window that shows what it does:

  - the bridge: idle, or the verb it is answering; how many it has answered;
  - OMNIC: reachable, busy, the dialog it shows;
  - the request running (whose, which study, its stage) with STOP (as `ftirt cancel`);
  - the last steps (bridge.log);
  - End session: the bridge stops (asked first when a request runs, which is stopped and puts OMNIC's settings back
    first); closing the window does the same;
  - Always on top (on unless turned off, the choice kept): OMNIC fills the screen and would hide the window.

One at a time: a second `ftirt session` asks the first to come to the front and ends. The installer's request to end
(labt's lifecycle) stops the bridge cleanly, its heartbeat saying stopped, and closes the window. On a facility PC
`ftirt session` is labt's session window instead (facility_session.py: pairing, the go-ahead), which hosts the same
bridge. `ftirt bridge` (a console) stays, for tests and diagnosis.

The window (Tk) is a thin view: what it shows comes from `snapshot` and `lines`, plain functions on the bridge's
files, tested without a display.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from lab_translator import bridge as B
from lab_translator import procs, store
from lab_translator import requests as R
from lab_translator.lock import InstrumentLock

from . import __version__, config, instrument

POLL_MS = 1000
RAISE = "session_raise"          # a second `ftirt session` writes it: the running one comes to the front
PREFS = "session_window.json"    # the window's own choices (Always on top), kept for the next session
LOG_LINES = 6
WHERE = "the session window at the PC"


# ---------------------------------------------------------------- what the window shows (plain functions)
def _log_tail(folder: Path, n: int = LOG_LINES) -> list[str]:
    try:
        with open(folder / "bridge.log", encoding="utf-8") as f:
            return [ln.rstrip() for ln in f.readlines()[-n:]]
    except OSError:
        return []


def _holder() -> dict | None:
    return InstrumentLock(config.lock_path()).holder()


def _request() -> dict:
    """The request holding the instrument, if one runs: its id, who, its stage and study, its question."""
    from lab_translator import goahead
    from . import api
    h = _holder() or {}
    if not h.get("request"):
        return {}
    f = api.STORE.find(h["request"])
    st = R.state(f) if f else {}
    if st.get("state") in R.FINISHED:
        return {}
    q = goahead.pending(f) if f else None
    return {"request": h["request"], "user": h.get("user"), "state": st.get("state"), "stage": st.get("stage"),
            "study": st.get("study"), "folder": str(f) if f else None, "question": (q or {}).get("text")}


def snapshot(folder: Path) -> dict:
    """Everything the window shows, from the bridge's own files."""
    return {"heartbeat": store.read_json(folder / "heartbeat.json"), "request": _request(),
            "log": _log_tail(folder)}


def _omnic_line(d: dict) -> str:
    if not d:
        return "not looked at yet"
    if not d.get("reachable"):
        return d.get("why") or ("not running" if d.get("running") is False else "not reachable")
    bits = ["reachable", "busy" if d.get("busy") else "idle"]
    if d.get("dialogs"):
        bits.append("a dialog waits: " + ", ".join(d["dialogs"]))
    return ", ".join(bits)


def lines(snap: dict) -> list[tuple[str, str]]:
    """(label, text) rows for the window."""
    hb, rq = snap.get("heartbeat") or {}, snap.get("request") or {}
    if hb.get("state") == "busy":
        bridge_text = f"answering {hb.get('verb')} (#{hb.get('seq')})"
    else:
        bridge_text = hb.get("state") or "starting"
    bridge_text += f"; {hb.get('handled', 0)} answered since {time.strftime('%H:%M', time.localtime(hb['started']))}" \
        if hb.get("started") else ""
    req = (f"{rq['request']} by {rq.get('user') or '?'}: {rq.get('state')}, "
           f"{rq.get('stage') or ''} {rq.get('study') or ''}".strip()) if rq else "none"
    if rq.get("question"):
        req += f"\nWaiting for a go-ahead (`ftirt confirm`): {rq['question']}"
    return [("Bridge", bridge_text), ("OMNIC", _omnic_line(hb.get("instrument") or {})), ("Request", req)]


# ---------------------------------------------------------------- the bridge in a thread
class Session:
    """The bridge, served in a thread of this process (the window keeps the main thread)."""

    def __init__(self, folder: Path | None = None):
        self.sim = config.simulated()
        self.folder = Path(folder or config.bridge_dir())
        self.bridge: B.Bridge | None = None
        self.thread: threading.Thread | None = None
        self.error: str | None = None

    def other(self) -> dict | None:
        """A live bridge or session already serving this folder (another process)."""
        hb = store.read_json(self.folder / "heartbeat.json")
        if hb and hb.get("state") != "stopped" and time.time() - float(hb.get("time") or 0) < 5 * B.HEARTBEAT_S \
                and procs.pid_alive(hb.get("pid")) and hb.get("pid") != os.getpid():
            return hb
        return None

    def start(self) -> bool:
        try:
            self.bridge = instrument.make_bridge(kind="session")
            self.bridge.heartbeat()
        except Exception as ex:  # noqa: BLE001
            self.error = f"{type(ex).__name__}: {ex}"
            return False
        self.thread = self.bridge.serve_in_background()
        return True

    def stop(self, timeout: float = 5) -> bool:
        return self.bridge.stop_and_wait(timeout) if self.bridge else True

    def stop_when_free(self) -> bool:
        """The installer's request (a runner takes it as STOP) or End session: a running request puts OMNIC's
        settings back through this bridge first (labt's end_when_free), then the bridge stops."""
        return self.bridge.end_when_free(_holder) if self.bridge else True

    def raise_asked(self) -> bool:
        p = self.folder / RAISE
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
            return True
        return False

    def on_top(self) -> bool:
        return bool(store.read_json(self.folder / PREFS).get("on_top", True))

    def set_on_top(self, on: bool) -> None:
        store.write_json(self.folder / PREFS, {"on_top": bool(on)})

    def ask_other_to_raise(self) -> None:
        store.write_json(self.folder / RAISE, {"pid": os.getpid(), "time": time.time()})


# ---------------------------------------------------------------- the window (Tk)
def _window(s: Session, minimized: bool, close_after: float | None) -> int:
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title(f"ftirt session {__version__}" + (" (simulator)" if s.sim else ""))
    root.minsize(560, 300)
    rows, vals = tk.Frame(root, padx=12, pady=10), {}
    rows.pack(fill="x")
    for r, label in enumerate(("Bridge", "OMNIC", "Request")):
        tk.Label(rows, text=label + ":", font=("Segoe UI", 10, "bold"), anchor="w").grid(row=r, column=0, sticky="nw")
        vals[label] = tk.Label(rows, text="", anchor="w", justify="left", wraplength=470, font=("Segoe UI", 10))
        vals[label].grid(row=r, column=1, sticky="w", padx=(8, 0))
    tk.Label(root, text="Last steps", font=("Segoe UI", 9, "bold"), anchor="w", padx=12).pack(fill="x")
    log = tk.Label(root, text="", anchor="nw", justify="left", font=("Consolas", 8), padx=12, fg="#444")
    log.pack(fill="both", expand=True)
    bar = tk.Frame(root, padx=12, pady=10)
    bar.pack(fill="x")
    state = {"request": {}}
    ending = {"t0": None}

    def stop_request():
        rq = state["request"]
        if rq.get("folder"):
            R.cancel(Path(rq["folder"]), WHERE)

    def finish():
        """After STOP: the request puts OMNIC's settings back through this bridge and lets the instrument go; then
        the bridge stops (dsxt H7, 2026-12-09: stopping it at once left the set-up unrestored)."""
        if _holder() and time.time() - ending["t0"] < B.END_WAIT_S:
            root.after(500, finish)
            return
        s.stop()
        root.destroy()

    def end():
        if ending["t0"]:
            return
        if state["request"] and not messagebox.askyesno(
                "ftirt session", f"Request {state['request']['request']} is running. Stop it and end the session? "
                                 "OMNIC's settings are put back first."):
            return
        ending["t0"] = time.time()
        if state["request"] or _holder():
            stop_request()
            vals["Request"].config(text="stopping: OMNIC's settings are being put back, then the session ends")
            stop_btn.config(state="disabled")
        finish()

    stop_btn = tk.Button(bar, text="STOP the request", fg="white", bg="#b00020", activebackground="#d0002a",
                         font=("Segoe UI", 10, "bold"), command=stop_request, state="disabled")
    stop_btn.pack(side="left")
    tk.Button(bar, text="End session", command=end, font=("Segoe UI", 10)).pack(side="right")
    on_top = tk.BooleanVar(value=s.on_top())

    def apply_on_top():
        root.attributes("-topmost", bool(on_top.get()))
        s.set_on_top(on_top.get())

    tk.Checkbutton(bar, text="Always on top", variable=on_top, command=apply_on_top,
                   font=("Segoe UI", 9)).pack(side="right", padx=12)
    root.attributes("-topmost", bool(on_top.get()))
    root.protocol("WM_DELETE_WINDOW", end)

    def poll():
        snap = snapshot(s.folder)
        state["request"] = snap["request"]
        for label, text in lines(snap):
            vals[label].config(text=text)
        log.config(text="\n".join(snap["log"]) or "(none yet)")
        stop_btn.config(state="normal" if snap["request"] and not ending["t0"] else "disabled")
        if ending["t0"] and snap["request"]:
            vals["Request"].config(text="stopping: OMNIC's settings are being put back, then the session ends")
        if s.raise_asked():
            root.deiconify()
            root.lift()
            root.attributes("-topmost", True)
            root.after(500, lambda: root.attributes("-topmost", bool(on_top.get())))
        if s.thread is not None and not s.thread.is_alive():
            root.destroy()                       # the bridge ended (the installer's request): nothing to show
            return
        root.after(POLL_MS, poll)

    if minimized:
        root.iconify()
    if close_after:
        root.after(int(close_after * 1000), end)
    poll()
    root.mainloop()
    return 0


def main(minimized: bool = False, close_after: float | None = None) -> int:
    from .runner import LIFE
    if config.facility_active() and not close_after:     # a facility PC: labt's session (pairing, policy, the line)
        from . import facility_session
        return facility_session.main(minimized=minimized)
    s = Session()
    other = s.other()
    if other:
        s.ask_other_to_raise()
        _tell(f"ftirt is already serving OMNIC here: {'a session' if other.get('kind') == 'session' else 'a bridge in '
              'a console'} (pid {other.get('pid')}). "
              + ("Its window was brought to the front." if other.get("kind") == "session" else
                 "Stop it (Ctrl+C in its window) to use a session instead."))
        return 1
    if not s.start():
        _tell(f"The bridge did not start: {s.error}")
        return 1
    LIFE.watch_exit(on_exit=s.stop_when_free)     # the installer's request: a running request put back first
    try:
        return _window(s, minimized, close_after)
    except Exception as ex:  # noqa: BLE001  (no Tk: the bridge serves without a window, as `ftirt bridge`)
        _tell(f"no window ({type(ex).__name__}: {ex}); the bridge serves until Ctrl+C")
        try:
            while s.thread.is_alive():
                time.sleep(1)
        except KeyboardInterrupt:
            s.stop()
        return 0


def _tell(msg: str) -> None:
    """A message the person sees: a dialog under pythonw (no console), else the console."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo("ftirt session", msg)
        r.destroy()
    except Exception:  # noqa: BLE001
        import sys
        if sys.stderr:
            sys.stderr.write(msg + "\n")
