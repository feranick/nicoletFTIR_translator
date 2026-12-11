"""instrument.py: the FTIR itself: the few verbs ftirt needs, the same for OMNIC and for the simulator.

`FTIR` drives OMNIC through omnic.Omnic, with one sequence for every collection (planning.md 1.4 and section 2):
OMNIC idle; Preview off, scans, resolution and format set and each read back; the collection started (Auto
Polling) and followed by MenuStatus, with STOP looked for while it runs (StopCollect); a spectrum exported as .spa
and .csv into the request's folder and its header read back against what was asked. `restore` writes back every
setting a request changed. Nothing else in ftirt talks to OMNIC.

  Simulated      omnic.SimPort: any computer, FTIRT_MODE=sim (FTIRT_SIM_SPEED: how much faster than OMNIC)
  connect()      the simulator, or OMNIC by DDE; DDE reaches OMNIC only from its desktop session (P1.2): over SSH
                 that needs the desktop-session bridge, proposed to labt (planning.md 2.1)
  ensure_running a request's first step: OMNIC started when it is not running (Nicola, 2026-12-11), from the
                 profile's omnic.exe, else the path ftirt last saw it run from, else Windows' App Paths, else
                 OMNIC's usual folder (DEFAULT_EXE); a status read never starts it
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import config, spa, studies as S
from .dde import DDEError
from .omnic import FORMATS, Omnic, OmnicError, SimPort

START_S = 15.0          # a collection not seen busy by then did not start (a dialog in OMNIC?)
STOP_S = 15.0           # OMNIC idle again after StopCollect (P1.12: under 1 s)
POLL_S = 0.5


class Stopped(Exception):
    """STOP arrived while the instrument acted."""


class Instrument:
    """The verbs ftirt uses."""

    def ensure_running(self, prof: dict, progress=None) -> dict:
        """OMNIC running and answering, started if it was not: {started, seconds} or {error}."""
        return {"started": False}

    def status(self) -> dict:
        raise NotImplementedError

    def collect(self, what: str, study: dict, folder: Path, name: str, stopped) -> dict:
        raise NotImplementedError

    def stop_now(self) -> None:
        """Stop what the instrument is doing at once (STOP), where it can."""

    def restore(self, before: dict) -> dict:
        return {}


class FTIR(Instrument):
    simulated = False

    def omnic(self) -> Omnic:
        raise NotImplementedError

    def status(self) -> dict:
        try:
            o = self.omnic()
            busy, settings = o.busy(), o.settings()
        except (DDEError, OSError) as ex:
            return {"reachable": False, "simulated": self.simulated, "why": self.unreachable(ex)}
        out = {"reachable": True, "simulated": self.simulated, "busy": busy, "settings": settings}
        if busy:
            d = self.dialogs()
            if d:
                out["dialogs"] = d          # OMNIC's windows besides its main one: a dialog waits for a person
        return out

    def dialogs(self) -> list[str]:
        """The titles of OMNIC's open dialogs (read only: ftirt never answers OMNIC's dialogs)."""
        return []

    def unreachable(self, ex: Exception) -> str:
        return f"OMNIC does not answer: {ex}"

    def running(self) -> bool:
        raise NotImplementedError

    def launch(self, prof: dict) -> str | None:
        """Starts OMNIC; None, or why it cannot."""
        raise NotImplementedError

    def ensure_running(self, prof: dict, progress=None) -> dict:
        if self.status().get("reachable"):
            return {"started": False}
        if self.running():
            return {"error": self.status().get("why")}     # running, not answering here: say why, start nothing
        if not prof.get("omnic", {}).get("start", True):
            return {"error": "OMNIC is not running, and the profile says ftirt does not start it (omnic.start)"}
        why = self.launch(prof)
        if why:
            return {"error": why}
        t0, wait = time.monotonic(), float(prof.get("omnic", {}).get("start_wait_s", 180))
        said, d = None, []
        while time.monotonic() - t0 < wait:
            st = self.status()
            if st.get("reachable") and not st.get("busy"):
                return {"started": True, "seconds": round(time.monotonic() - t0, 1)}
            d = self.dialogs()
            msg = (f"OMNIC started; its dialog {', '.join(repr(x) for x in d)} waits for a person at the PC" if d
                   else "starting OMNIC")
            if progress and msg != said:
                progress(msg)
                said = msg
            time.sleep(1.0 if not self.simulated else 0.05)
        if d:
            return {"error": f"OMNIC was started, but its dialog {', '.join(repr(x) for x in d)} was not answered "
                             f"at the PC within {wait:.0f} s: answer it there, then run the request again"}
        return {"error": f"OMNIC was started but did not answer, idle, within {wait:.0f} s"}

    def _wait_idle(self, o: Omnic, limit_s: float) -> bool:
        end = time.monotonic() + limit_s
        while time.monotonic() < end:
            if not o.busy():
                return True
            time.sleep(POLL_S / 2)
        return not o.busy()

    def collect(self, what: str, study: dict, folder: Path, name: str, stopped) -> dict:
        """One collection, `what` = background or spectrum, its keys resolved (studies.resolved). The result says
        what was read back; `reliable` is false, with the reasons, where it differs from what was asked."""
        o = self.omnic()
        want = {"preview": False, "scans": study["scans"], "resolution": study["resolution"],
                "format": FORMATS[study["format"]]} if what == "spectrum" else \
               {"preview": False, "scans": study["scans"], "resolution": study["resolution"]}
        applied = o.apply(want)
        bad = [f"{k} read back {v['read']!r}, not {v['asked']!r}" for k, v in applied.items() if not v["ok"]]
        if bad:
            raise OmnicError("OMNIC did not take the settings: " + "; ".join(bad) + " (nothing collected)")
        t0 = time.time()
        o.start(what, study.get("title"))
        seen, limit = False, S.estimate_s(study) * 2 + 60
        try:
            while True:
                if stopped():
                    o.stop()
                    self._wait_idle(o, STOP_S)
                    raise Stopped(f"STOP during the {what} ({time.time() - t0:.1f} s in)")
                busy = o.busy()
                el = time.time() - t0
                if busy:
                    seen = True
                elif seen or el > START_S:
                    break
                if el > limit:
                    o.stop()
                    self._wait_idle(o, STOP_S)
                    raise OmnicError(f"the {what} did not end within {limit:.0f} s: stopped")
                time.sleep(POLL_S)
        except (DDEError, OSError) as ex:
            raise OmnicError(f"OMNIC stopped answering during the {what}: {ex}") from ex
        seconds = round(time.time() - t0, 1)
        if not seen:
            raise OmnicError(f"the {what} did not start (MenuStatus never busy within {START_S:.0f} s): a dialog in "
                             "OMNIC?")
        out = {"seconds": seconds, "settings": {k: v["read"] for k, v in applied.items()}}
        if what == "background":
            return {**out, "reliable": True}
        return {**out, **self._read_back(o, study, Path(folder), name)}

    def _read_back(self, o: Omnic, study: dict, folder: Path, name: str) -> dict:
        spa_path, csv_path = folder / f"{name}.spa", folder / f"{name}.csv"
        o.export(spa_path)
        o.export(csv_path)
        h = spa.read(spa_path)
        why = []
        if h["title"] != study["title"]:
            why.append(f"the exported spectrum is titled {h['title']!r}, not {study['title']!r}: OMNIC's selected "
                       "spectrum was not the new one")
        if h["scans"] != study["scans"]:
            why.append(f"{h['scans']} scans in the file, {study['scans']} asked")
        if h["resolution"] is not None and abs(h["resolution"] - study["resolution"]) > 1e-6:
            why.append(f"resolution {h['resolution']:g} cm-1 in the file, {study['resolution']:g} asked")
        if h["final_format"] and h["final_format"] != FORMATS[study["format"]]:
            why.append(f"format {h['final_format']} in the file, {FORMATS[study['format']]} asked")
        y = h["y"]
        return {"reliable": not why, **({"unreliable_because": why} if why else {}),
                "files": {"spa": spa_path.name, "csv": csv_path.name},
                "file": {k: h[k] for k in ("title", "points", "x_first", "x_last", "scans", "background_scans",
                                           "resolution", "final_format", "background_time")},
                "y_range": [round(float(np.min(y)), 6), round(float(np.max(y)), 6)] if len(y) else None}

    def stop_now(self) -> None:
        try:
            self.omnic().stop()
        except (DDEError, OSError):
            pass

    def restore(self, before: dict) -> dict:
        """Every setting back as it was before the request (planning.md section 2: no SaveParameters on 9.13)."""
        was = before.get("settings")
        if not was:
            return {}
        o = self.omnic()
        if not self._wait_idle(o, STOP_S):
            o.stop()
            self._wait_idle(o, STOP_S)
        back = o.apply({k: was[k] for k in ("scans", "resolution", "format", "preview")})
        return {k: v["read"] for k, v in back.items()} | ({"not_restored": [k for k, v in back.items() if not v["ok"]]}
                                                         if not all(v["ok"] for v in back.values()) else {})


class Simulated(FTIR):
    """The same verbs on a simulated OMNIC (omnic.SimPort): any computer, no instrument."""
    simulated = True

    def omnic(self) -> Omnic:
        return Omnic(SimPort(config.out_dir() / "sim_omnic.json", config.sim_speed()))

    def running(self) -> bool:
        return self.omnic().p.running()

    def launch(self, prof: dict) -> str | None:
        self.omnic().p.launch()
        return None

    def dialogs(self) -> list[str]:
        return self.omnic().p.dialogs()


class OmnicDDE(FTIR):
    """OMNIC by DDE, one conversation per thread (a DDEML instance belongs to its thread), from OMNIC's desktop
    session."""

    def __init__(self):
        self._local = threading.local()

    def omnic(self) -> Omnic:
        c = getattr(self._local, "client", None)
        if c is None:
            from .dde import Client
            c = self._local.client = Client("OMNIC", "Spectra")
        return Omnic(c)

    def running(self) -> bool:
        return bool(_sessions()[1])

    def dialogs(self) -> list[str]:
        try:
            return _omnic_dialogs()
        except Exception:  # noqa: BLE001 - a convenience for the message
            return []

    def launch(self, prof: dict) -> str | None:
        exe = _omnic_exe(prof)
        if not exe:
            return ("OMNIC is not running and ftirt does not know where omnic32.exe is: set it once "
                    "(ftirt profile set omnic.exe \"C:\\...\\omnic32.exe\"), or start OMNIC by hand")
        import subprocess
        try:
            subprocess.Popen([str(exe)], cwd=str(Path(exe).parent), close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except OSError as ex:
            return f"OMNIC could not be started from {exe}: {ex}"
        return None

    def status(self) -> dict:
        st = super().status()
        if st.get("reachable"):
            _remember_exe()
        return st

    def unreachable(self, ex: Exception) -> str:
        if isinstance(ex, DDEError) and ex.code == "NO_CONV_ESTABLISHED":
            mine, theirs = _sessions()
            if theirs and mine not in theirs:
                return (f"OMNIC runs in Windows session {', '.join(map(str, theirs))} and ftirt in session {mine} "
                        "(over SSH?): DDE does not cross sessions. Run ftirt on OMNIC's desktop; from SSH it needs "
                        "the desktop-session bridge (planning.md 2.1)")
            if not theirs:
                return "OMNIC is not running: start it on the instrument PC"
        return f"OMNIC does not answer DDE: {ex}"


def _sessions() -> tuple[int | None, list[int]]:
    """(this process's Windows session, the sessions omnic32.exe runs in)."""
    if sys.platform != "win32":
        return None, []
    import ctypes
    import subprocess
    sid = ctypes.c_ulong()
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq omnic32.exe"], capture_output=True,
                         text=True, timeout=20).stdout
    theirs = sorted({int(p[3]) for line in out.splitlines()
                     if len(p := [x.strip('"') for x in line.split('","')]) >= 5 and p[3].isdigit()})
    return sid.value, theirs


def _omnic_dialogs() -> list[str]:
    """The titles of omnic32.exe's visible top-level windows other than its main one ("OMNIC - [...]"), in this
    session: its dialogs (Smart Accessory Change at start, 2026-12-11)."""
    if sys.platform != "win32":
        return []
    import ctypes
    import subprocess
    from ctypes import wintypes as w
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq omnic32.exe"], capture_output=True,
                         text=True, timeout=20).stdout
    pids = {int(p[1]) for line in out.splitlines()
            if len(p := [x.strip('"') for x in line.split('","')]) >= 2 and p[1].isdigit()}
    u = ctypes.windll.user32
    titles: list[str] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _):
        pid = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and u.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, buf, 256)
            t = buf.value.strip()
            if t and not t.startswith("OMNIC - ") and t != "OMNIC":
                titles.append(t)
        return True
    u.EnumWindows(each, 0)
    return sorted(set(titles))


def _exe_record() -> Path:
    return config.home() / "omnic_exe.json"


def _remember_exe() -> None:
    """The path OMNIC runs from, kept for starting it later (once per process)."""
    if getattr(_remember_exe, "done", False) or sys.platform != "win32":
        return
    _remember_exe.done = True
    try:
        import ctypes
        import subprocess
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq omnic32.exe"], capture_output=True,
                             text=True, timeout=20).stdout
        pids = [int(p[1]) for line in out.splitlines()
                if len(p := [x.strip('"') for x in line.split('","')]) >= 2 and p[1].isdigit()]
        if not pids:
            return
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pids[0])             # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return
        try:
            buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                from lab_translator import store
                _exe_record().parent.mkdir(parents=True, exist_ok=True)
                store.write_json(_exe_record(), {"exe": buf.value, "seen": time.time()})
        finally:
            k32.CloseHandle(h)
    except Exception:  # noqa: BLE001 - remembering is a convenience
        pass


DEFAULT_EXE = r"C:\Program Files (x86)\omnic\omnic32.exe"     # OMNIC 9's folder (the iS5's PC, 2026-12-11)


def _omnic_exe(prof: dict) -> Path | None:
    """omnic32.exe: the profile's, else the one ftirt saw OMNIC run from, else Windows' App Paths, else OMNIC's
    usual folder."""
    from lab_translator import store
    cands = [prof.get("omnic", {}).get("exe"), (store.read_json(_exe_record()) or {}).get("exe")]
    try:
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for sub in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\omnic32.exe",
                        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\omnic32.exe"):
                try:
                    cands.append(winreg.QueryValue(root, sub))
                except OSError:
                    pass
    except ImportError:
        pass
    cands.append(DEFAULT_EXE)
    return next((Path(c) for c in cands if c and Path(c).is_file()), None)


def connect() -> Instrument:
    """The simulator in sim mode, else OMNIC by DDE."""
    return Simulated() if config.simulated() else OmnicDDE()
