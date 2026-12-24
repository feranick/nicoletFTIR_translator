"""cli.py: the ftirt command (JSON out, for people and scripts).

  ftirt status | settings                  ftirt's version, settings, profile, facility mode
  ftirt format                             the study format and this account's limits
  ftirt instrument                         the instrument now (read only)
  ftirt validate FILE                      check a request ({name: study} in a JSON file)
  ftirt run FILE [--wait S]                start it; ftirt study-status ID [--wait S] follows it
  ftirt confirm ID yes|no [--question Q]   the go-ahead, answered at the PC
  ftirt cancel ID                          STOP
  ftirt jobs                               recent requests, who holds the instrument
  ftirt refs [--query Q] [--library L]     list or search installed local .h5 reference libraries
  ftirt match ID STUDY | FILE.spa          match a spectrum against local .h5 reference libraries
  ftirt profile show | set KEY VALUE       the machine profile (a person's: limits, the go-ahead)
  ftirt session [--minimized]              the bridge to OMNIC in a window, in OMNIC's desktop session (the
                                           request, STOP, End session); a facility PC: labt's session window
                                           (pairing, the go-ahead), which hosts the same bridge
  ftirt view [--check]                     the view window: the newest spectrum, beside the session window (labt's;
                                           viewer.collect() gives the data) | --check: Tk and collect()
  ftirt bridge [start|at-logon|remove]     the bridge in this console (tests, diagnosis); start ftirt session in
                                           this account's desktop now (from SSH too); at each log-in; remove
  ftirt admin [--ssh USER@PC]              the facility's admin page (labt), in this computer's browser
  ftirt admin init [--from DIR]            make the facility folder (an Administrator, once)
  ftirt admin-feed                         (internal) what `ftirt admin --ssh` reads over SSH
  ftirt run-request FOLDER                 (internal) one request's runner

FTIRT_MODE=sim: the simulated instrument (any computer).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__


def _out(obj, ok: bool | None = None) -> int:
    print(json.dumps(obj, indent=2, default=str))
    ok = obj.get("ok", True) if ok is None and isinstance(obj, dict) else ok
    return 0 if ok in (None, True) else 1


def _read(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _value(v: str):
    try:
        return json.loads(v)
    except ValueError:
        return v


BRIDGE_TASK = "ftirt bridge"


def cmd_bridge(a):
    """The bridge (labt): `serve` it in this console (tests, diagnosis); `start` ftirt session (the bridge in its
    window, minimized) in this account's desktop session as a scheduled task with an Interactive log-on, from SSH too
    (the account logged on at the PC); `at-logon` the same at each log-in; `remove` the task. The window is how the
    bridge runs (Nicola, 2026-12-11: within the session, as dsxt's)."""
    from lab_translator import bridge as B
    from lab_translator import winsetup as W
    from lab_translator.lock import InstrumentLock
    from . import config, instrument
    from .runner import LIFE
    if a.action == "serve":
        b = instrument.make_bridge()
        return B.main_serve(b, lifecycle=LIFE, holding=lambda: InstrumentLock(config.lock_path()).holder(),
                            start_hint="Normally ftirt session runs it in its window (Start > ftirt > ftirt session).")
    if a.action == "remove":
        return _out({"ok": W.remove_task(BRIDGE_TASK)})
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")                    # no console window on the desktop
    cmd = quiet if quiet.exists() else exe
    args = "-m ftir_translator.cli session --minimized"
    config.home().mkdir(parents=True, exist_ok=True)
    if a.action == "start":
        ok = W.start_in_desktop(BRIDGE_TASK, cmd, args, workdir=config.home())
    else:
        ok = W.register_at_logon(BRIDGE_TASK, cmd, args, workdir=config.home(), start=True)
    return _out({"ok": ok, "task": BRIDGE_TASK, "command": f"{cmd} {args}", "folder": str(config.bridge_dir())})


def cmd_admin(a):
    from lab_translator import adminpanel, tls
    from .facility import FAC
    if a.action == "init":
        try:
            return _out({"ok": True, **FAC.init(Path(a.copy_from) if a.copy_from else None,
                                                make_cert=lambda d: tls.ensure_cert(d, "ftirt"))})
        except (PermissionError, RuntimeError) as ex:
            return _out({"ok": False, "errors": [str(ex)]})
    return adminpanel.main(FAC, ssh=a.ssh, port=a.port, open_browser=not a.no_browser)


def cmd_admin_feed(a):
    from lab_translator import adminpanel
    from .facility import FAC
    return adminpanel.feed(adminpanel.Local(FAC))


def cmd_session(a):
    """The bridge in a window at the PC (session.py, as dsxt's); on a facility PC labt's session window, which hosts
    the same bridge."""
    from . import session
    return session.main(minimized=a.minimized, close_after=a.close_after)


def cmd_view(a):
    from lab_translator import viewer as V
    from . import config, viewer
    from .runner import LIFE
    if a.check:
        return V.check("ftirt", viewer.collect)
    return V.main("ftirt", viewer.collect, config.home(), title="ftirt view: the FTIR", lifecycle=LIFE,
                  close_after=a.close_after)


def cmd_profile(a):
    from . import profile
    if a.action == "set":
        if not (a.key and a.value is not None):
            return _out({"ok": False, "errors": ["ftirt profile set KEY VALUE"]})
        return _out(profile.set_value(a.key, _value(a.value)))
    return _out(profile.load())


def cmd_connect(a):
    """The Claude app's entry for another computer (ftirt-mcp over SSH) and its check, as `phnt connect`."""
    from . import winsetup
    print(winsetup.connect(a.user, a.host, a.on_path), flush=True)
    return 0


def cmd_run_request(a):
    from . import runner
    st = runner.run(Path(a.folder))
    return 0 if st.get("state") == "finished" else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ftirt", description="the FTIR through ftirt")
    ap.add_argument("--version", action="version", version=f"ftirt {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("settings")
    sub.add_parser("format")
    sub.add_parser("instrument")
    sub.add_parser("jobs")
    p = sub.add_parser("validate")
    p.add_argument("file")
    p = sub.add_parser("run")
    p.add_argument("file")
    p.add_argument("--wait", type=float, default=5)
    p = sub.add_parser("study-status")
    p.add_argument("request")
    p.add_argument("--wait", type=float, default=0)
    p = sub.add_parser("confirm")
    p.add_argument("request")
    p.add_argument("answer", choices=["yes", "no"])
    p.add_argument("--question", help="the question's id (study-status shows it)")
    p = sub.add_parser("cancel")
    p.add_argument("request")
    p = sub.add_parser("refs", help="list or search installed local .h5 reference libraries")
    p.add_argument("--query", default="", help="substring search over name, ID, formula, collection")
    p.add_argument("--library", default="", help="filter to a library filename or source")
    p.add_argument("--limit", type=int, default=20)
    p = sub.add_parser("match", help="match a collected request study or .spa file against local .h5 libraries")
    p.add_argument("target", help="request id (with STUDY) or path to a .spa file")
    p.add_argument("study", nargs="?", help="study name within the request")
    p.add_argument("--library", dest="libraries", action="append", help="library filename/source filter (repeatable)")
    p.add_argument("--peaks", type=float, nargs="+", help="explicit peak positions (cm-1) instead of auto-detection")
    p.add_argument("--range", dest="range_cm1", type=float, nargs=2, metavar=("LO", "HI"), help="wavenumber window")
    p.add_argument("--tol", type=float, default=12.0, help="peak match tolerance in cm-1 (default 12)")
    p.add_argument("--no-exclusive", action="store_true", help="rank peak matching by recall instead of exclusive F1")
    p.add_argument("--no-diamond-mask", action="store_true", help="include 1900-2300 cm-1 diamond ATR band")
    p.add_argument("--atr", action="store_true", help="apply simple 1/nu ATR intensity correction for HQI")
    p.add_argument("--rank", default="auto", choices=["auto", "hqi", "peak_f1", "recall"])
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--no-plot", action="store_true", help="do not write an overlay match.html")
    p = sub.add_parser("profile")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set"])
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p = sub.add_parser("bridge")
    p.add_argument("action", nargs="?", default="serve", choices=["serve", "start", "at-logon", "remove"])
    p = sub.add_parser("session", help="the bridge in a window at the PC (a facility PC: labt's session window)")
    p.add_argument("--minimized", action="store_true", help="start minimized (the log-in shortcut)")
    p.add_argument("--close-after", type=float, help="end the session after this many seconds (tests)")
    p = sub.add_parser("view", help="the view window: the newest spectrum (beside the session window)")
    p.add_argument("--check", action="store_true", help="Tk and collect(), without a window")
    p.add_argument("--close-after", type=float, help="close after this many seconds (tests)")
    p = sub.add_parser("connect", help="the Claude app's entry for another computer: ftirt-mcp over SSH")
    p.add_argument("--user", help="the account to log in with over SSH (default this one)")
    p.add_argument("--host", help="this PC's name as the other computer reaches it (default its own name)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--on-path", dest="on_path", action="store_true", default=None,
                   help="ftirt-mcp, as on the machine's PATH (the default for the installed setup)")
    g.add_argument("--full-path", dest="on_path", action="store_false",
                   help="this Python's full path (the default for a pip install)")
    p = sub.add_parser("admin")
    p.add_argument("action", nargs="?", default="page", choices=["page", "init"])
    p.add_argument("--ssh", help="USER@PC: the instrument PC's page from this computer, over SSH")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--from", dest="copy_from", help="init: the folder to copy (default this account's FTIRT_HOME)")
    sub.add_parser("admin-feed")
    p = sub.add_parser("run-request")
    p.add_argument("folder")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "settings":
            from . import config
            return _out(config.settings())
        if a.cmd == "profile":
            return cmd_profile(a)
        if a.cmd == "bridge":
            return cmd_bridge(a)
        if a.cmd == "session":
            return cmd_session(a)
        if a.cmd == "view":
            return cmd_view(a)
        if a.cmd == "connect":
            return cmd_connect(a)
        if a.cmd == "admin":
            return cmd_admin(a)
        if a.cmd == "admin-feed":
            return cmd_admin_feed(a)
        if a.cmd == "run-request":
            return cmd_run_request(a)
        from . import api
        if a.cmd == "status":
            return _out(api.status())
        if a.cmd == "format":
            return _out(api.study_format())
        if a.cmd == "instrument":
            return _out(api.instrument())
        if a.cmd == "jobs":
            return _out(api.jobs())
        if a.cmd == "validate":
            return _out(api.validate_request(_read(a.file)))
        if a.cmd == "run":
            return _out(api.run_studies(_read(a.file), wait_s=a.wait, by="the command line"))
        if a.cmd == "study-status":
            return _out(api.study_status(a.request, wait_s=a.wait))
        if a.cmd == "confirm":
            return _out(api.confirm(a.request, a.answer, a.question, by="cli"))
        if a.cmd == "cancel":
            return _out(api.cancel(a.request, by="the command line"))
        if a.cmd == "refs":
            return _out(api.references(query=a.query or None, library=a.library or None, limit=a.limit))
        if a.cmd == "match":
            kw = dict(libraries=a.libraries, peaks=a.peaks, range_cm1=a.range_cm1, tolerance_cm1=a.tol,
                      exclusive=not a.no_exclusive, mask_diamond=not a.no_diamond_mask,
                      atr_correction=a.atr, rank_by=a.rank, top_n=a.top)
            if a.study:
                return _out(api.match_spectrum(a.target, a.study, write_plot=not a.no_plot, **kw))
            p = Path(a.target)
            if p.is_file():
                plot_out = None if a.no_plot else p.with_name(f"{p.stem}_match.html")
                return _out(api.match_file(p, plot_out=plot_out, **kw))
            return _out({"ok": False, "errors": ["ftirt match REQUEST STUDY, or ftirt match FILE.spa"]})
    except (OSError, ValueError) as ex:
        return _out({"ok": False, "errors": [f"{type(ex).__name__}: {ex}"]})
    return 2


if __name__ == "__main__":
    sys.exit(main())
