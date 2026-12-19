"""instrument.py: the FTIR itself: the few verbs ftirt needs, the same for OMNIC and for the simulator.

`FTIR` drives OMNIC through omnic.Omnic, with one sequence for every collection (planning.md 1.4 and section 2):
OMNIC idle; Preview off, scans, resolution and format set and each read back; the collection started (Auto
Polling) and followed by MenuStatus, with STOP looked for while it runs (StopCollect); a spectrum exported as .spa
and .csv into the request's folder and its header read back against what was asked. `restore` writes back every
setting a request changed. Nothing else in ftirt talks to OMNIC.

  Simulated      omnic.SimPort: any computer, FTIRT_MODE=sim (FTIRT_SIM_SPEED: how much faster than OMNIC)
  connect()      the simulator; else OMNIC through labt's desktop-session bridge (OmnicBridge: from anywhere, SSH
                 too); FTIRT_BRIDGE=off: by DDE from this process, which must be in OMNIC's session (P1.2)
  bridge_verbs   what `ftirt bridge` does in OMNIC's session: OMNIC's verbs (omnic.Omnic's, and status, running,
                 dialogs, launch), each a labt bridge.Verb with its allowance and tier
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

from lab_translator import bridge as B
from lab_translator import store

from . import checks, config, spa, studies as S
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
        except (DDEError, OSError, OmnicError) as ex:
            self.reset()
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

    def reset(self) -> None:
        """Forget a conversation that stopped answering (OMNIC restarted): the next call opens a new one."""

    def unreachable(self, ex: Exception) -> str:
        return f"OMNIC does not answer: {ex}"

    def running(self) -> bool:
        raise NotImplementedError

    def launch(self, prof: dict) -> str | None:
        """Starts OMNIC; None, or why it cannot."""
        raise NotImplementedError

    def ensure_running(self, prof: dict, progress=None) -> dict:
        st = self.status()
        if st.get("reachable"):
            return {"started": False}
        if st.get("running") if "running" in st else self.running():
            return {"error": st.get("why")}                 # running, not answering here: say why, start nothing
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
        t0 = time.monotonic()
        o.start(what, study.get("title"))
        seen, limit = False, S.estimate_s(study) * 2 + 60
        try:
            while True:
                if stopped():
                    o.stop()
                    self._wait_idle(o, STOP_S)
                    closed = o.close_collect_window()
                    raise Stopped(f"STOP during the {what} ({time.monotonic() - t0:.1f} s in): not kept (OMNIC keeps a "
                                  f"partial only by its own Add button); {closed}")
                busy = o.busy()
                el = time.monotonic() - t0
                if busy:
                    seen = True
                elif seen or el > START_S:
                    break
                if el > limit:
                    o.stop()
                    self._wait_idle(o, STOP_S)
                    closed = o.close_collect_window()
                    raise OmnicError(f"the {what} did not end within {limit:.0f} s: stopped ({closed}). A collection "
                                     "stalled after a stopped alignment (2026-12-11 22:15): run an alignment?")
                time.sleep(POLL_S)
        except (DDEError, OSError) as ex:
            self.reset()
            raise OmnicError(f"OMNIC stopped answering during the {what}: {ex}") from ex
        seconds = round(time.monotonic() - t0, 1)
        if not seen:
            raise OmnicError(f"the {what} did not start (MenuStatus never busy within {START_S:.0f} s): a dialog in "
                             "OMNIC?")
        out = {"seconds": seconds, "settings": {k: v["read"] for k, v in applied.items()}}
        if what == "background":
            return {**out, "reliable": True, **self._background_check(o, study, Path(folder), name)}
        return {**out, **self._read_back(o, study, Path(folder), name)}

    def _read_back(self, o: Omnic, study: dict, folder: Path, name: str) -> dict:
        spa_path, csv_path = folder / f"{name}.spa", folder / f"{name}.csv"
        o.display()                     # the new spectrum, from OMNIC's invisible DDE window, selected (17:29)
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
        sp = checks.span(h["x"], y, h["final_format"])
        warnings = [w for w in [checks.flat_warning(sp, study.get("flat_absorbance", 0.02))] if w]
        return {"reliable": not why, **({"unreliable_because": why} if why else {}),
                **({"warnings": warnings} if warnings else {}),
                "absorbance_span": round(sp, 4),
                "files": {"spa": spa_path.name, "csv": csv_path.name},
                "file": {k: h[k] for k in ("title", "points", "x_first", "x_last", "scans", "background_scans",
                                           "resolution", "final_format", "background_time")},
                "y_range": [round(float(np.min(y)), 6), round(float(np.max(y)), 6)] if len(y) else None,
                **({"plot": spectrum_plot(h, name, h["final_format"] or FORMATS[study["format"]],
                                          {"spa": spa_path.name, "csv": csv_path.name})} if len(y) else {})}

    def _background_check(self, o, study: dict, folder: Path, name: str) -> dict:
        """The new background exported and compared with the last clean one (checks.background_change); a clean one
        becomes the reference. Never fails the study: a check that cannot run says why."""
        path = folder / f"{name}.spa"
        try:
            o.export_background(path)
            new = spa.read(path)
        except (OmnicError, DDEError, OSError, ValueError) as ex:
            return {"background_check": f"not done: {ex}"}
        if new["title"].startswith("Background"):      # ftirt's own display of it, read: out of OMNIC's window
            try:
                o.delete_selected()
            except (OmnicError, DDEError):
                pass                                     # left in the window: harmless
        ref_path = config.background_reference()
        out = {"files": {"spa": path.name}}
        if len(new["y"]):
            out["plot"] = spectrum_plot(new, name, "single beam", {"spa": path.name})
        try:
            return self._keep_background(o, study, path, new, ref_path, out)
        except OSError as ex:   # the spectrum stands; only the next check loses its comparison (Windows: a file held)
            out["background_check"] = f"not done: the background could not be kept for the next check ({ex})"
            return out

    def _keep_background(self, o, study: dict, path: Path, new: dict, ref_path: Path, out: dict) -> dict:
        """The new background kept as the last one and, when clean, as the reference (_background_check's second
        half: its files written through labt's store, which retries while Windows lets a reader hold the old one)."""
        meta = {"title": new["title"], "time": time.time()}
        try:
            b = o.bench(("gain", "high_cutoff", "low_cutoff")).get("values", {})
            meta.update({k: b.get(k) for k in ("gain", "high_cutoff", "low_cutoff")})
        except (OmnicError, DDEError, OSError):
            pass
        _put_background(config.background_last(), path, meta)
        state = bench_state()
        if state.get("reference_due"):                 # the first background after an alignment: the throughput has
            _put_background(ref_path, path, meta)      # changed, so no comparison with the one before (22:00)
            set_bench_state(reference_due=False)
            out["background_check"] = ("the first background after an alignment: now the reference (not compared "
                                       "with the one before it: an alignment changes the throughput)")
            return out
        try:
            ref = spa.read(ref_path)
        except (OSError, ValueError):
            ref = None
        change = checks.background_change(new["x"], new["y"], ref["x"], ref["y"]) if ref else None
        threshold = float(study.get("background_change", 0.02))
        warn = checks.background_warning(change, threshold, ref["title"] if ref else "")
        if change is not None:
            out["background_change"] = round(change, 4)
        if warn:
            out["warnings"] = [warn]
            out["background_check"] = "kept the last clean background as the reference"
        else:
            _put_background(ref_path, path, meta)
            out["background_check"] = ("clean: now the reference" if ref and change is not None else
                                       "no earlier background to compare at these settings: now the reference")
        return out

    # ------------------------------------------------------------ the admin's kinds (planning.md 2.0, 2.3)
    def diagnostics(self, prof: dict) -> dict:
        """Read only: OMNIC's state, the Bench group (its range against the profile's), the bench's state as ftirt
        left it (a stopped alignment), and the interferogram of the newest background ftirt collected: its peak
        against OMNIC's acceptable range for the gain it was collected at (the Bench tab, 16:57: "1.0 - 9.8
        (Gain:1)", Max read in Min/Max mode); the reference's too when it is another background (21:57: the newest was
        flagged, and diagnostics showed only the older reference)."""
        st = self.status()
        out = {"omnic": {k: st.get(k) for k in ("reachable", "busy", "why", "dialogs", "settings")
                         if st.get(k) is not None}}
        state = bench_state()
        if state.get("alignment") == "stopped":
            out["bench_state"] = (f"the last alignment was stopped ({state.get('when')}): collections are refused "
                                  "until a full alignment has run")
        if not st.get("reachable"):
            return out
        out["bench"] = self.omnic().bench()
        vals = out["bench"].get("values", {})
        want = (prof.get("diagnostics", {}) or {}).get("range_cm1")
        if want and vals.get("high_cutoff") is not None and vals.get("low_cutoff") is not None and \
                (abs(float(vals["high_cutoff"]) - want[0]) > 1e-6 or abs(float(vals["low_cutoff"]) - want[1]) > 1e-6):
            out["range_warning"] = (f"the bench's range is {vals['high_cutoff']:g}-{vals['low_cutoff']:g} cm-1, not "
                                    f"{want[0]:g}-{want[1]:g} (default.exp): a background and a spectrum taken at "
                                    "different ranges only partly overlap (OMNIC: \"the background spectral range is "
                                    "not good\"). Restart OMNIC, or set Max / Min range limit on Expt Set's Bench tab")
        last, ref = config.background_last(), config.background_reference()
        src = last if last.exists() else ref
        src_raw = src.read_bytes() if src.exists() else None
        out["signal"] = interferogram_signal(src, _at_collection(src, vals), prof, raw=src_raw)
        if src != ref and ref.exists():
            ref_raw = ref.read_bytes()
            if ref_raw != src_raw:
                out["reference_signal"] = interferogram_signal(ref, _at_collection(ref, vals), prof, raw=ref_raw)
        return out

    def align(self, prof: dict, stopped, progress=None) -> dict:
        """OMNIC's AutoTune (15:45: 228 s): NumScans 1 first (the DDE manual), [AutoTune Polling], its stages read
        from Result Current until OMNIC is idle; the result says complete or stopped. The runner's restore puts
        NumScans back."""
        o = self.omnic()
        try:
            b = o.bench(("high_cutoff", "low_cutoff")).get("values", {})
            rng = (b["high_cutoff"], b["low_cutoff"]) if b.get("high_cutoff") is not None and \
                b.get("low_cutoff") is not None else None
        except (OmnicError, DDEError, OSError, KeyError):
            rng = None
        a = o.apply({"scans": 1})
        if not a["scans"]["ok"]:
            raise OmnicError(f"OMNIC did not take NumScans 1 (read {a['scans']['read']!r}): nothing aligned")
        limit = float(prof.get("admin", {}).get("alignment_max_s", 600.0))

        def range_back() -> dict:
            """The range as it was before (a stopped AutoTune left 5500 where default.exp has 4000: 22:29)."""
            if not rng:
                return {}
            try:
                done = o.set_range(*rng)
            except (OmnicError, DDEError, OSError) as ex:
                return {"range": {"put_back": False, "error": str(ex)}}
            changed = {k: v for k, v in done.items() if v.get("before") is None or v.get("before") != v.get("asked")}
            return {"range": {"put_back": all(v.get("ok") for v in done.values()), **changed}} if changed else {}

        o.autotune()
        t0, seen, stages, last = time.monotonic(), False, [], None
        try:
            while True:
                el = time.monotonic() - t0
                if stopped():
                    o.stop()                # it ends AutoTune: idle within seconds (F4, 22:02)
                    self._wait_idle(o, STOP_S)
                    rb = range_back()
                    set_bench_state(alignment="stopped", reference_due=False)
                    raise Stopped(f"STOP during the alignment ({el:.1f} s in; OMNIC last said "
                                  f"{o.result_current()!r}). The bench may now be out of alignment (a collection "
                                  "stalled after a stopped one, 2026-12-11 22:15): collections are refused until a "
                                  "full alignment has run"
                                  + (f"; the range put back: {rb['range']}" if rb else ""))
                cur = o.result_current()
                if cur and cur != last:
                    stages.append({"s": round(el, 1), "stage": cur})
                    last = cur
                    if progress:
                        progress(f"alignment: {cur}")
                busy = o.busy()
                if busy:
                    seen = True
                elif seen or el > START_S:
                    break
                if el > limit:
                    o.stop()
                    self._wait_idle(o, STOP_S)
                    range_back()
                    set_bench_state(alignment="stopped", reference_due=False)
                    raise OmnicError(f"the alignment did not end within {limit:.0f} s: stopped; collections are "
                                     "refused until a full alignment has run")
                time.sleep(POLL_S)
        except (DDEError, OSError) as ex:
            self.reset()
            raise OmnicError(f"OMNIC stopped answering during the alignment: {ex}") from ex
        final = o.result_current()
        if final and final != last:
            stages.append({"s": round(time.monotonic() - t0, 1), "stage": final})
        done = "complete" in (final or "").lower()
        if not seen:
            raise OmnicError("the alignment did not start (MenuStatus never busy within "
                             f"{START_S:.0f} s): a dialog in OMNIC?")
        rb = range_back()
        if not done:
            set_bench_state(alignment="stopped", reference_due=False)
            raise OmnicError(f"the alignment did not complete: OMNIC says {final!r}; collections are refused until a "
                             "full alignment has run")
        set_bench_state(alignment="complete", reference_due=True)
        return {"aligned": True, "seconds": round(time.monotonic() - t0, 1), "stages": stages, **rb,
                "note": "the next background becomes the reference, and its interferogram (diagnostics) shows the "
                        "signal after the alignment"}

    def set_bench(self, want: dict) -> dict:
        """Bench Gain / Velocity, each read back. They stay (the admin's choice) until OMNIC is restarted: OMNIC
        then opens default.exp again (OMNIC 9.13 writes no experiment file by DDE: planning.md 1.3.1)."""
        o = self.omnic()
        done = o.set_bench(want)
        bad = [f"{k} read back {v['read']!r}, not {v['asked']!r}" for k, v in done.items() if not v["ok"]]
        if bad:
            raise OmnicError("OMNIC did not take the bench settings: " + "; ".join(bad))
        return {"bench": done, "note": "kept until OMNIC is restarted (it opens default.exp again)"}

    def stop_now(self) -> None:
        try:
            self.omnic().stop()
        except (DDEError, OSError, OmnicError):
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
        return Omnic(c, title=_omnic_title)

    def reset(self) -> None:
        c = getattr(self._local, "client", None)
        self._local.client = None
        if c is not None:
            try:
                c.close()
            except Exception:  # noqa: BLE001 - a conversation with an OMNIC that is gone
                pass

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
        """No conversation yet: OMNIC must run in this session before ftirt opens one. Opening a DDE conversation
        broadcasts to every top-level window and waits for each; while OMNIC was closed the heartbeat did that every
        few seconds, and with labt's session window waiting on the bridge in the same process the whole desktop
        slowed down (2026-12-11 21:25)."""
        if getattr(self._local, "client", None) is None and sys.platform == "win32":
            mine, theirs = _sessions()
            if mine not in theirs:
                why = (f"OMNIC runs in Windows session {', '.join(map(str, theirs))} and ftirt in session {mine} "
                       "(over SSH?): DDE does not cross sessions; ftirt session at the PC runs the bridge there"
                       if theirs else "OMNIC is not running: start it on the instrument PC")
                return {"reachable": False, "simulated": False, "running": bool(theirs), "why": why}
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


def _session_of(pid: int) -> int | None:
    import ctypes
    sid = ctypes.c_ulong()
    return sid.value if ctypes.windll.kernel32.ProcessIdToSessionId(int(pid), ctypes.byref(sid)) else None


def _omnic_processes() -> list[tuple[int, int | None]]:
    """[(pid, Windows session)] of omnic32.exe, read with psutil (labt's dependency): no process started for it.
    Until 2026.12.11.47 a `tasklist` ran at every heartbeat (a console flashed until .41)."""
    if sys.platform != "win32":
        return []
    import psutil
    out = []
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() == "omnic32.exe":
                out.append((p.pid, _session_of(p.pid)))
        except (psutil.Error, OSError):
            continue
    return out


def _sessions() -> tuple[int | None, list[int]]:
    """(this process's Windows session, the sessions omnic32.exe runs in)."""
    if sys.platform != "win32":
        return None, []
    return _session_of(os.getpid()), sorted({s for _, s in _omnic_processes() if s is not None})


def _omnic_dialogs() -> list[str]:
    """The titles of omnic32.exe's visible top-level windows other than its main one ("OMNIC - [...]"), in this
    session: its dialogs (Smart Accessory Change at start, 2026-12-11)."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes as w
    pids = {pid for pid, _ in _omnic_processes()}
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


def _omnic_title() -> str | None:
    """OMNIC's main window title in this session ("OMNIC - [Collect Sample]", "OMNIC - [Window1]"), or None."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as w
    pids = {pid for pid, _ in _omnic_processes()}
    u = ctypes.windll.user32
    found: list[str] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _):
        pid = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and u.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, buf, 256)
            t = buf.value.strip()
            if t.startswith("OMNIC - ") or t == "OMNIC":
                found.append(t)
        return True
    u.EnumWindows(each, 0)
    return found[0] if found else None


PLOT_MAX_POINTS = 4000      # a plot page (and the view window): a few thousand points (labt's plotpage, get_file's 512 KB)


def plot_series(x, y, max_points: int = PLOT_MAX_POINTS) -> tuple[list[float], list[float], int]:
    """(x, y, bin) for a plot page or the view window: every point when there are at most max_points, else each
    bin's minimum and maximum in x order (bin points per bin), so no band's top or bottom is lost; y to 7 significant
    digits (the .spa's float32 holds no more). bin 1: every point."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    n = len(y)
    k = 1 if n <= max_points else int(np.ceil(n / (max_points // 2)))
    if k == 1:
        xs, ys = x, y
    else:
        m = (n // k) * k
        yb = y[:m].reshape(-1, k)
        lo, hi = np.argmin(yb, axis=1), np.argmax(yb, axis=1)
        rows = np.arange(len(yb))
        first, second = np.minimum(lo, hi), np.maximum(lo, hi)
        idx = np.stack([rows * k + first, rows * k + second], axis=1).ravel()
        if m < n:
            tail = np.arange(m, n)
            idx = np.concatenate([idx, [tail[np.argmin(y[tail])], tail[np.argmax(y[tail])]]])
        idx = np.unique(idx)
        xs, ys = x[idx], y[idx]
    return ([round(float(v), 4) for v in xs], [float(f"{v:.7g}") for v in ys], k)


def spectrum_plot(h: dict, name: str, unit: str, files: dict) -> dict:
    """A result's "plot" (the runner writes the page, labt's plotpage): the spectrum OMNIC's file holds."""
    xs, ys, k = plot_series(h["x"], h["y"])
    meta = {"title": h["title"], "points in the file": h["points"],
            "points shown": len(xs) if k == 1 else f"{len(xs)}: each run of {k} points' minimum and maximum",
            "every point": files.get("csv") or files.get("spa"), "scans": h.get("scans"),
            "resolution (cm-1)": h.get("resolution"), "background": h.get("background_time")}
    return {"title": h["title"] or name, "unit": unit, "x_label": "cm-1",
            "series": [{"name": h["title"] or name, "x": xs, "y": ys}],
            "meta": {k2: v for k2, v in meta.items() if v is not None}}


def bench_state() -> dict:
    """{alignment: stopped|complete, when, reference_due}: as ftirt last left the bench (config.bench_state)."""
    return store.read_json(config.bench_state()) or {}


def set_bench_state(**kw) -> dict:
    st = {**bench_state(), **kw}
    if "alignment" in kw:
        st["when"] = time.strftime("%Y-%m-%d %H:%M:%S")
    config.bench_state().parent.mkdir(parents=True, exist_ok=True)
    store.write_json(config.bench_state(), st)
    return st


def _put_background(dest: Path, src: Path, meta: dict) -> None:
    """Atomic, through labt's store: retried while Windows lets another process (an antivirus scan, the indexer, a
    reader) hold the file being replaced; a bare os.replace failed the whole request (Windows CI, 2026-12-19)."""
    store.write_bytes(dest, Path(src).read_bytes())
    store.write_json(dest.with_suffix(".json"), meta)


def _at_collection(path: Path, now: dict) -> dict:
    """The bench when the background at `path` was collected (its .json beside it), else as it is now: the signal's
    verdict goes by the gain the background was collected at (21:50: none at gain 2 for a gain-1 background)."""
    meta = store.read_json(Path(path).with_suffix(".json")) or {}
    return {**now, **{k: v for k, v in meta.items() if v is not None and k in ("gain", "high_cutoff", "low_cutoff")}}


def _exe_record() -> Path:
    return config.home() / "omnic_exe.json"


def _remember_exe() -> None:
    """The path OMNIC runs from, kept for starting it later (once per process)."""
    if getattr(_remember_exe, "done", False) or sys.platform != "win32":
        return
    _remember_exe.done = True
    try:
        import ctypes
        pids = [pid for pid, _ in _omnic_processes()]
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


START_HINT = ("start ftirt session in OMNIC's desktop session (Start > ftirt > ftirt session at the PC; from SSH: "
              "`ftirt bridge start`, while the account is logged on at the PC)")


def bridge_verbs(inst: FTIR) -> dict:
    """OMNIC's verbs, as the bridge does them in OMNIC's session (labt bridge.Verb: allowance s, tier 0 reads,
    1 sets, 2 acts). A collection is followed from the runner (busy, stop), so STOP reaches OMNIC between polls."""
    def guarded(fn):
        def verb(ctx):
            try:
                return fn(ctx)
            except DDEError:
                inst.reset()                # OMNIC restarted: the next command opens a new conversation
                raise
        return verb

    def o():
        return inst.omnic()

    def launch(ctx):
        from . import profile
        why = inst.launch(profile.load())
        return {"launched": not why, **({"error": why} if why else {})}

    def start(ctx):
        o().start(ctx.args["what"], ctx.args.get("title"))
        return {"started": True}

    def stop(ctx):
        o().stop()
        return {"stopped": True}

    def export(ctx):
        o().export(Path(ctx.args["path"]))
        return {"path": ctx.args["path"]}

    def export_background(ctx):
        o().export_background(Path(ctx.args["path"]))
        return {"path": ctx.args["path"]}

    def display(ctx):
        o().display()
        return {}

    def delete_selected(ctx):
        o().delete_selected()
        return {}

    def autotune(ctx):
        o().autotune()
        return {"started": True}

    def close_collect_window(ctx):
        return {"done": o().close_collect_window()}

    verbs = {
        "status": (lambda ctx: inst.status(), 30, 0),
        "settings": (lambda ctx: o().settings(), 15, 0),
        "busy": (lambda ctx: {"busy": o().busy()}, 15, 0),
        "dialogs": (lambda ctx: {"dialogs": inst.dialogs()}, 30, 0),
        "running": (lambda ctx: {"running": inst.running()}, 30, 0),
        "apply": (lambda ctx: o().apply(ctx.args["want"]), 30, 1),
        "stop": (stop, 15, 1),
        "export": (export, 60, 1),
        "export_background": (export_background, 60, 1),
        "display": (display, 30, 1),
        "delete_selected": (delete_selected, 30, 1),
        "bench": (lambda ctx: o().bench(ctx.args.get("keys")), 30, 0),
        "result_current": (lambda ctx: {"result": o().result_current()}, 15, 0),
        "set_bench": (lambda ctx: o().set_bench(ctx.args["want"]), 30, 1),
        "set_range": (lambda ctx: o().set_range(ctx.args["high"], ctx.args["low"]), 30, 1),
        "close_collect_window": (close_collect_window, 30, 1),
        "autotune": (autotune, 30, 2),
        "start": (start, 30, 2),
        "launch": (launch, 30, 2),
    }
    return {name: B.Verb(guarded(fn), allowance, tier) for name, (fn, allowance, tier) in verbs.items()}


def interferogram_signal(path: Path, bench: dict, prof: dict, raw: bytes | None = None) -> dict:
    """The interferogram of a background file (key 102): max, min, peak to peak and the centerburst's point, against
    OMNIC's acceptable range for the gain in `bench` (since .49 the gain the background was collected at, kept beside
    it; the profile's diagnostics.signal_range is given for one gain; another gain: the numbers only)."""
    try:
        title, ifg = spa.interferogram_info(path, raw=raw)
    except (OSError, ValueError) as ex:
        return {"reference": None, "why": f"no reference background to read ({type(ex).__name__}): collect a clean "
                                          "background first"}
    if ifg is None or not len(ifg):
        return {"reference": title, "why": "the background file has no interferogram (OMNIC's Save "
                                           "interferograms is off)"}
    mx, mn = float(np.max(ifg)), float(np.min(ifg))
    age_h = (time.time() - Path(path).stat().st_mtime) / 3600.0
    out = {"reference": title, "age_hours": round(age_h, 2), "max": round(mx, 4), "min": round(mn, 4),
           "peak_to_peak": round(mx - mn, 4), "centerburst_point": int(np.argmax(np.abs(ifg))), "points": len(ifg)}
    rng = prof.get("diagnostics", {}).get("signal_range") or {}
    gain = bench.get("gain")
    if gain is not None:
        out["gain"] = gain
    if rng and gain is not None and abs(float(gain) - float(rng.get("gain", 1))) < 1e-6:
        lo, hi = float(rng["min"]), float(rng["max"])
        out["acceptable"] = [lo, hi]
        out["verdict"] = ("low: under OMNIC's acceptable range (alignment, the source, the crystal?)" if mx < lo else
                          "high: over OMNIC's acceptable range (the gain?)" if mx > hi else "within OMNIC's range")
    return out


def make_bridge(kind: str = "console"):
    """The bridge `ftirt session` hosts in its window (kind session) and `ftirt bridge` serves in a console (labt's
    Bridge over OMNIC's DDE, or the simulator)."""
    from . import __version__
    inst = Simulated() if config.simulated() else OmnicDDE()
    return B.Bridge("ftirt", bridge_verbs(inst), config.bridge_dir(), version=__version__,
                    info=lambda: bridge_info(inst), mode="sim" if config.simulated() else "dde", kind=kind)


def host():
    """The bridge as a session window hosts it (labt's bridge.Host, 2026.12.10.23): one at a time; ending waits for a
    running request to put OMNIC's settings back."""
    from lab_translator.lock import InstrumentLock
    return B.Host(make_bridge(kind="session"), holding=lambda: InstrumentLock(config.lock_path()).holder())


def bridge_info(inst: FTIR) -> dict:
    """The heartbeat's view of OMNIC (every few seconds): reachable, busy, the dialogs it shows."""
    st = inst.status()
    out = {k: st.get(k) for k in ("reachable", "busy", "why", "dialogs") if st.get(k) is not None}
    if not st.get("reachable"):
        out["running"] = st["running"] if "running" in st else inst.running()
    return out


class BridgeOmnic:
    """omnic.Omnic's verbs, done by the bridge in OMNIC's session; a refusal there is an OmnicError here."""

    def __init__(self, client: B.Client):
        self.c = client

    def _call(self, verb: str, args: dict | None = None, timeout_s: float = 30.0) -> dict:
        try:
            out = self.c.call(verb, args or {}, timeout_s=timeout_s)
        except B.BridgeError as ex:
            raise OmnicError(str(ex)) from ex
        out.pop("_bridge", None)
        return out

    def busy(self) -> bool:
        return bool(self._call("busy")["busy"])

    def settings(self) -> dict:
        return self._call("settings")

    def apply(self, want: dict) -> dict:
        return self._call("apply", {"want": want})

    def start(self, what: str, title: str | None) -> None:
        self._call("start", {"what": what, "title": title})

    def stop(self) -> None:
        self._call("stop", timeout_s=15)

    def export(self, path: Path) -> Path:
        self._call("export", {"path": str(path)}, timeout_s=60)
        return Path(path)

    def display(self) -> None:
        self._call("display", {}, timeout_s=30)

    def delete_selected(self) -> None:
        self._call("delete_selected", {}, timeout_s=30)

    def export_background(self, path: Path) -> Path:
        self._call("export_background", {"path": str(path)}, timeout_s=60)
        return Path(path)

    def bench(self, keys=None) -> dict:
        return self._call("bench", {"keys": list(keys)} if keys is not None else {})

    def set_bench(self, want: dict) -> dict:
        return self._call("set_bench", {"want": want})

    def autotune(self) -> None:
        self._call("autotune")

    def set_range(self, high: float, low: float) -> dict:
        return self._call("set_range", {"high": high, "low": low})

    def close_collect_window(self) -> str:
        return str(self._call("close_collect_window").get("done", ""))

    def result_current(self) -> str:
        return str(self._call("result_current").get("result", ""))


class OmnicBridge(FTIR):
    """OMNIC through labt's desktop-session bridge (`ftirt bridge`, in OMNIC's session): from any process of the
    account, over SSH too."""

    def __init__(self, folder: Path | None = None):
        self.client = B.Client("ftirt", folder or config.bridge_dir(), start_hint=START_HINT)

    def omnic(self) -> BridgeOmnic:
        return BridgeOmnic(self.client)

    def status(self) -> dict:
        ok, why = self.client.alive()
        if not ok:
            return {"reachable": False, "simulated": False, "why": why, "bridge": "not running"}
        try:
            out = self.client.call("status", timeout_s=30)
        except B.BridgeError as ex:
            return {"reachable": False, "simulated": False, "why": str(ex)}
        out.pop("_bridge", None)
        return out

    def _value(self, verb: str, key: str, default):
        try:
            return self.client.call(verb, timeout_s=30).get(key, default)
        except B.BridgeError:
            return default

    def running(self) -> bool:
        return bool(self._value("running", "running", False))

    def dialogs(self) -> list[str]:
        return list(self._value("dialogs", "dialogs", []))

    def launch(self, prof: dict) -> str | None:
        try:
            return self.client.call("launch", timeout_s=30).get("error")
        except B.BridgeError as ex:
            return str(ex)

    def ensure_running(self, prof: dict, progress=None) -> dict:
        ok, why = self.client.alive()
        if not ok:
            return {"error": why}
        return super().ensure_running(prof, progress)


def connect() -> Instrument:
    """The simulator in sim mode; else OMNIC through the bridge (FTIRT_BRIDGE=off: by DDE from this process)."""
    if config.simulated():
        return Simulated()
    return OmnicDDE() if config.direct() else OmnicBridge()
