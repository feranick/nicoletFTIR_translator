"""omnic.py: OMNIC's verbs over DDE, and a simulated OMNIC that answers the same DDE items (planning.md 1.4).

`Omnic` holds a port with three calls, `request(item)`, `poke(item, value)` and `execute(command)`: the DDE client
(dde.Client, on the PC, in OMNIC's session) or `SimPort` (any computer). Every verb is one that passed at the
instrument (2026-12-11):

  busy()        MenuStatus CollectSample: Disabled while OMNIC collects (or waits in a preview, or shows a dialog)
  settings()    Collect NumScans, Resolution (cm-1), FinalFormat, SurveyScan (= Preview data collection)
  apply(want)   pokes each, reads each back (never while busy: OMNIC does not refuse it)
  start(...)    [CollectSample|CollectBackground "<title>" Auto Polling], then Result Error (OK)
  stop()        [StopCollect]: idle again within a second (P1.12)
  export(path)  [Export "<path>"]: the selected spectrum, the format by the extension (.spa, .csv)
  export_background(path)  [DisplayBackground] (the current background into OMNIC's window, selected), then Export
                (2026-12-11 16:30)
  display()     [Display]: a spectrum collected over DDE goes to OMNIC's invisible window (InvisibleDDEWindow,
                Macros\\Pro guide); Display moves it into the active window, selected, for Export. Without it Export
                writes whatever OMNIC has selected: after a STOP, the stopped partial (2026-12-11 17:29)
  delete_selected()  [DeleteSelectedSpectra]: the selected spectrum out of the window (ftirt's own background display
                only, after its file was read: instrument._background_check)
  close_collect_window()  after a STOP: [StopCollect] leaves OMNIC's Collect Sample window open, paused, its "Add to
                Window1" greyed, the partial in it; the next collection went into it (C6). [CloseWindow] closes it,
                and the next collection is a spectrum of its own (F6, 2026-12-11 22:08-22:22). The partial is lost:
                DDE's [Add] is Process > Add (refused: "the current number of selected spectra"), not the window's
                Add button. Sent only when OMNIC's title names a Collect window: [CloseWindow] closes the active one

The admin's verbs (planning.md 2.0):
  bench()       the Bench group (Gain, Velocity, Aperture, Source, BeamSplitter, Detector, ...), read 2026-12-11 15:41;
                an item OMNIC refuses is reported, not a failure
  set_bench(want)  pokes Bench Gain / Velocity and reads them back (never while busy)
  set_range(high, low)  Bench HighCutoff / LowCutoff back to what they were: a STOPPED AutoTune left 5500 / 400 where
                default.exp has 4000 / 400 (22:29), and OMNIC then warned "the background spectral range is not good"
  autotune()    [AutoTune Polling]: the bench's alignment, about 228 s (15:45); its stages in Result Current
  result_current()  Result Current: AutoTune's stage ("Maximizing laser signal" ... "Auto alignment complete")
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np

from lab_translator import store

from . import spa
from .dde import DDEError

ITEMS = {"scans": "Collect NumScans", "resolution": "Collect Resolution", "format": "Collect FinalFormat",
         "preview": "Collect SurveyScan"}
FORMATS = {"absorbance": "Absorbance", "transmittance": "%Transmittance"}
BUSY_ITEM = "MenuStatus CollectSample"
BENCH_ITEMS = {"gain": "Bench Gain", "velocity": "Bench Velocity", "aperture": "Bench Aperture",
               "source": "Bench Source", "beamsplitter": "Bench BeamSplitter", "detector": "Bench Detector",
               "beam_path": "Bench BeamPath", "adc": "Bench ADC", "high_cutoff": "Bench HighCutoff",
               "low_cutoff": "Bench LowCutoff"}
BENCH_SETTABLE = ("gain", "velocity")        # the Bench tab's dropdowns; its Aperture has none on the iS5 (16:57)
AUTOTUNE_STAGES = ("Initializing bench alignment", "Maximizing laser signal", "Fine interferogram alignment")
COMMANDS = {"background": "CollectBackground", "spectrum": "CollectSample"}


class OmnicError(RuntimeError):
    """OMNIC refused or failed a step; the message says which and what to do."""


def _num(v: str) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class Omnic:
    def __init__(self, port, title=None):
        self.p = port
        self.title = title or getattr(port, "window_title", None)     # OMNIC's main window title, where known

    def busy(self) -> bool:
        return self.p.request(BUSY_ITEM) != "Enabled"

    def settings(self) -> dict:
        """As OMNIC has them now: {scans, resolution, format, preview} (format in OMNIC's words)."""
        raw = {k: self.p.request(item) for k, item in ITEMS.items()}
        return {"scans": int(_num(raw["scans"]) or 0), "resolution": _num(raw["resolution"]),
                "format": raw["format"], "preview": raw["preview"].upper() == "TRUE"}

    @staticmethod
    def _value(key: str, v) -> str:
        if key == "preview":
            return "TRUE" if v else "FALSE"
        if key == "scans":
            return str(int(v))
        if key == "resolution":
            return f"{float(v):g}"
        return str(v)

    def apply(self, want: dict) -> dict:
        """Sets each of want's keys and reads it back: {key: {asked, read, ok}}. Refused while OMNIC is busy."""
        if self.busy():
            raise OmnicError("OMNIC is busy (collecting, in a preview, or a dialog is open): nothing was changed")
        out = {}
        for k, v in want.items():
            self.p.poke(ITEMS[k], self._value(k, v))
        now = self.settings()
        for k, v in want.items():
            got = now[k]
            ok = abs(got - float(v)) < 1e-6 if k == "resolution" and got is not None else got == v
            out[k] = {"asked": v, "read": got, "ok": bool(ok)}
        return out

    def _result_error(self) -> str:
        try:
            return self.p.request("Result Error")
        except DDEError as ex:
            return f"(unreadable: {ex.code})"

    def start(self, what: str, title: str | None) -> None:
        cmd = f'[{COMMANDS[what]}{f" {chr(34)}{title}{chr(34)}" if title else ""} Auto Polling]'
        try:
            self.p.execute(cmd)
        except DDEError as ex:
            raise OmnicError(f"OMNIC refused {cmd} ({ex.code}; Result Error {self._result_error()!r}): is a "
                             "background current, and OMNIC idle with no dialog open?") from ex
        err = self._result_error()
        if err not in ("OK", ""):
            raise OmnicError(f"OMNIC took {cmd} but reports {err!r}")

    def stop(self) -> None:
        self.p.execute("[StopCollect]")

    # ------------------------------------------------------------ the admin's verbs
    def bench(self, keys=None) -> dict:
        """{values: {key: OMNIC's text, numbers as numbers}, not_read: {key: why}}. Optional `keys` reads only those
        BENCH_ITEMS entries instead of all 10 DDE items."""
        items = BENCH_ITEMS.items() if keys is None else [(k, BENCH_ITEMS[k]) for k in keys if k in BENCH_ITEMS]
        vals, nope = {}, {}
        for k, item in items:
            try:
                v = self.p.request(item)
            except DDEError as ex:
                nope[k] = f"{item}: {ex.code}"
                continue
            n = _num(v)
            vals[k] = n if n is not None and k not in ("source", "beamsplitter", "detector", "beam_path") else v
        return {"values": vals, **({"not_read": nope} if nope else {})}

    def set_bench(self, want: dict) -> dict:
        """Sets Bench Gain / Velocity and reads each back: {key: {asked, before, read, ok}}. Refused while busy."""
        if self.busy():
            raise OmnicError("OMNIC is busy (collecting, in a preview, or a dialog is open): nothing was changed")
        out = {}
        for k, v in want.items():
            if k not in BENCH_SETTABLE:
                raise OmnicError(f"bench {k}: not one ftirt sets ({', '.join(BENCH_SETTABLE)})")
            item = BENCH_ITEMS[k]
            before = _num(self.p.request(item))
            try:
                self.p.poke(item, f"{float(v):g}")
            except DDEError as ex:
                raise OmnicError(f"OMNIC refused {item} = {v} ({ex.code})") from ex
            got = _num(self.p.request(item))
            out[k] = {"asked": v, "before": before, "read": got,
                      "ok": got is not None and abs(got - float(v)) <= 1e-4 * max(1.0, abs(float(v)))}
        return out

    def set_range(self, high: float, low: float) -> dict:
        """Bench HighCutoff / LowCutoff poked and read back: {high_cutoff: {asked, before, read, ok}, ...}; a refusal
        is reported, not raised (the caller puts back what a stopped alignment changed)."""
        out = {}
        for k, v in (("high_cutoff", high), ("low_cutoff", low)):
            item = BENCH_ITEMS[k]
            try:
                before = _num(self.p.request(item))
                if before is not None and abs(before - float(v)) < 1e-6:
                    out[k] = {"asked": v, "before": before, "read": before, "ok": True}
                    continue
                self.p.poke(item, f"{float(v):g}")
                got = _num(self.p.request(item))
                out[k] = {"asked": v, "before": before, "read": got,
                          "ok": got is not None and abs(got - float(v)) < 1e-6}
            except DDEError as ex:
                out[k] = {"asked": v, "ok": False, "error": f"{item}: {ex.code}"}
        return out

    def close_collect_window(self) -> str:
        """After a STOP: closes OMNIC's Collect Sample (or Collect Background) window if its title says it is the
        active one; says what it did."""
        try:
            t = self.title() if self.title else None
        except Exception:  # noqa: BLE001 - not known: nothing closed
            t = None
        if t is None:
            return "OMNIC's window not known: nothing closed"
        if "[Collect" not in t:
            return f"no Collect window in front ({t!r}): nothing closed"
        try:
            self.p.execute("[CloseWindow]")
        except DDEError as ex:
            return f"OMNIC refused [CloseWindow] ({ex.code}) on {t!r}: close it at the PC"
        return f"closed {t!r}"

    def autotune(self) -> None:
        self._exec("[AutoTune Polling]")

    def result_current(self) -> str:
        try:
            return self.p.request("Result Current")
        except DDEError as ex:
            return f"(unreadable: {ex.code})"

    def display(self) -> None:
        self._exec("[Display]")

    def delete_selected(self) -> None:
        self._exec("[DeleteSelectedSpectra]")

    def _exec(self, cmd: str) -> None:
        try:
            self.p.execute(cmd)
        except DDEError as ex:
            raise OmnicError(f"OMNIC refused {cmd} ({ex.code}; Result Error {self._result_error()!r})") from ex

    def export_background(self, path: Path) -> Path:
        try:
            self.p.execute("[DisplayBackground]")
        except DDEError as ex:
            raise OmnicError(f"OMNIC refused [DisplayBackground] ({ex.code}; Result Error {self._result_error()!r})"
                             ) from ex
        return self.export(path)

    def export(self, path: Path) -> Path:
        cmd = f'[Export "{path}"]'
        try:
            self.p.execute(cmd)
        except DDEError as ex:
            raise OmnicError(f"OMNIC refused {cmd} ({ex.code}; Result Error {self._result_error()!r})") from ex
        return Path(path)


class SimPort:
    """A simulated OMNIC behind the same DDE items, its state in a file (out/sim_omnic.json) so that every process
    sees one OMNIC: a collection takes OMNIC's time divided by `speed`; with Preview on it waits for Start
    Collection like the real one, so only StopCollect ends it (P1.10's first try)."""

    def __init__(self, path: Path, speed: float = 10.0):
        self.path, self.speed = Path(path), max(float(speed), 1e-3)

    def _state(self) -> dict:
        st = {"scans": "32", "resolution": "1.000000", "format": "Absorbance", "preview": "TRUE",
              "result_error": "OK", "collecting": None, "selected": None, "background": None, "running": True,
              "starting_until": None, "dialog": None, "collect_window": False,
              "sample_on_crystal": False, "invisible": None, "window": [], "result_current": "",
              "bench": {"Gain": "1.000000", "Velocity": "0.474700", "Aperture": "100.000000", "Source": "IR",
                        "BeamSplitter": "KBr", "Detector": "DTGS KBr", "BeamPath": "FrontMain", "ADC": "24",
                        "HighCutoff": "4000.000000", "LowCutoff": "400.000000"}}
        st.update(store.read_json(self.path) or {})
        c = st.get("collecting")
        if c and not c.get("preview") and time.time() >= c["until"]:       # the collection ended: its spectrum
            st["collecting"] = None
            if c["what"] == "autotune":
                st["result_current"] = "Auto alignment complete"
            elif c["what"] == "spectrum" and c.get("into_collect_window"):   # C6: into the stopped one's window,
                st["collect_window"] = True                                  # not where [Display] finds it
            elif c["what"] == "spectrum":         # into OMNIC's invisible DDE window: [Display] shows and selects it
                st["invisible"] = {k: c[k] for k in ("title", "scans", "resolution", "format", "time")}
            else:
                st["background"] = {"time": c["time"], "resolution": c["resolution"], "scans": c["scans"],
                                    "sample": bool(st.get("sample_on_crystal"))}
            self._save(st)
        return st

    def _save(self, st: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        store.write_json(self.path, st)

    def running(self) -> bool:
        return bool(self._state()["running"])

    def close(self) -> None:
        """OMNIC closed (tests): nothing answers DDE until it is started; a new OMNIC has no background."""
        st = self._state()
        st.update(running=False, collecting=None, background=None, selected=None)
        self._save(st)

    def launch(self, start_s: float = 0.3, dialog: str | None = None) -> None:
        """OMNIC started: it answers DDE after start_s, with its default settings; `dialog`: a dialog it shows at
        start (the real one's Smart Accessory Change), which keeps it busy until answered."""
        st = self._state()
        st.update(running=True, starting_until=time.time() + start_s, scans="32", resolution="1.000000",
                  format="%Transmittance", preview="TRUE", dialog=dialog or st.get("next_start_dialog"))
        self._save(st)

    def dialogs(self) -> list[str]:
        d = self._state().get("dialog")
        return [d] if d else []

    def window_title(self) -> str | None:
        st = self._state()
        if not st["running"]:
            return None
        return "OMNIC - [Collect Sample]" if st.get("collect_window") or st.get("collecting") and \
            st["collecting"]["what"] == "spectrum" else "OMNIC - [Window1]"

    def answer_dialog(self) -> None:
        """A person answers OMNIC's dialog (tests)."""
        st = self._state()
        st["dialog"] = None
        self._save(st)

    def _answering(self, st: dict, what: str) -> None:
        if not st["running"] or (st.get("starting_until") or 0) > time.time():
            raise DDEError(what, "NO_CONV_ESTABLISHED")

    def request(self, item: str) -> str:
        st = self._state()
        self._answering(st, f"request {item!r}")
        if item == BUSY_ITEM:
            return "Disabled" if st["collecting"] or st.get("dialog") else "Enabled"
        if item == "Result Error":
            return st["result_error"]
        if item == "Result Current":
            c = st["collecting"]
            if c and c["what"] == "autotune":             # the stages at 15:45's proportions (0.1, 1.1, 66 of 228 s)
                f = 1 - (c["until"] - time.time()) * self.speed / 228.0
                return AUTOTUNE_STAGES[0 if f < 0.005 else 1 if f < 0.29 else 2]
            return st["result_current"]
        if item.startswith("Bench ") and item[6:] in st["bench"]:
            return st["bench"][item[6:]]
        for k, it in ITEMS.items():
            if item == it:
                return st[k]
        raise DDEError(f"request {item!r}", "NOTPROCESSED")

    def poke(self, item: str, value: str) -> None:
        st = self._state()
        self._answering(st, f"poke {item!r}")
        for k, it in ITEMS.items():
            if item == it:
                st[k] = f"{float(value):.6f}" if k == "resolution" else (value.upper() if k == "preview" else value)
                self._save(st)
                return
        if item in ("Bench Gain", "Bench Velocity", "Bench HighCutoff", "Bench LowCutoff"):
            st["bench"][item[6:]] = f"{float(value):.6f}"
            self._save(st)
            return
        raise DDEError(f"poke {item!r}", "NOTPROCESSED")

    def execute(self, command: str) -> None:
        st = self._state()
        self._answering(st, f"execute {command!r}")
        m = re.fullmatch(r'\[(CollectSample|CollectBackground)(?: "([^"]*)")?((?: \w+)*)\]', command)
        if m:
            if st["collecting"]:
                raise DDEError(f"execute {command!r}", "NOTPROCESSED")
            what = "spectrum" if m.group(1) == "CollectSample" else "background"
            if what == "spectrum" and not st["background"]:
                st["result_error"] = "no background"
                self._save(st)
                raise DDEError(f"execute {command!r}", "NOTPROCESSED")
            scans, res = int(float(st["scans"])), float(st["resolution"])
            secs = (5.0 + scans * 2.875 / res) / self.speed
            st["collecting"] = {"what": what, "title": m.group(2) or what, "scans": scans, "resolution": res,
                                "format": st["format"], "time": time.strftime("%a %b %d %H:%M:%S %Y"),
                                "until": time.time() + secs, "preview": st["preview"] == "TRUE",
                                "into_collect_window": what == "spectrum" and bool(st.get("collect_window"))}
            st["result_error"] = "OK"
            self._save(st)
            return
        if command == "[DisplayBackground]" and st["background"]:
            b = st["background"]
            st["selected"] = {"title": f"Background, {b['time']}", "scans": b["scans"], "resolution": b["resolution"],
                              "format": "Single Beam", "time": b["time"], "single_beam": True,
                              "sample": b.get("sample", False)}
            st["window"] = st["window"] + [st["selected"]["title"]]
            st["result_error"] = "OK"
            self._save(st)
            return
        if command == "[AutoTune Polling]":
            if st["collecting"]:
                raise DDEError(f"execute {command!r}", "NOTPROCESSED")
            st["collecting"] = {"what": "autotune", "until": time.time() + 228.0 / self.speed, "preview": False}
            st["result_current"], st["result_error"] = AUTOTUNE_STAGES[0], "OK"
            self._save(st)
            return
        if command == "[Display]":                   # nothing to move: accepted all the same (2026-12-11 17:34)
            if st["invisible"]:
                st["selected"], st["invisible"] = st["invisible"], None
                st["window"] = st["window"] + [st["selected"]["title"]]
            st["result_error"] = "OK"
            self._save(st)
            return
        if command == "[DeleteSelectedSpectra]" and st["selected"]:
            t = st["selected"]["title"]
            st["window"] = [w for i, w in enumerate(st["window"]) if not (w == t and i == st["window"].index(t))]
            st["selected"], st["result_error"] = None, "OK"
            self._save(st)
            return
        if command == "[StopCollect]":
            c = st["collecting"]
            if c and c["what"] == "autotune":     # Result Current keeps the stage (22:03); the range left at 5500
                st["bench"]["HighCutoff"] = "5500.000000"                   # (22:29)
            elif c and c["what"] == "spectrum":   # the Collect Sample window stays, paused, Add greyed (22:10)
                st["collect_window"] = True
            st["collecting"], st["result_error"] = None, "OK"
            self._save(st)
            return
        if command == "[CloseWindow]":            # the active window: Collect Sample if open (22:08), else Window1
            if st.get("collect_window"):
                st["collect_window"] = False
            else:
                st["window"], st["selected"] = [], None
            st["result_error"] = "OK"
            self._save(st)
            return
        m = re.fullmatch(r'\[Export "([^"]+)"\]', command)
        if m and st["selected"]:
            self._export(Path(m.group(1)), st["selected"], st["background"] or {})
            st["result_error"] = "OK"
            self._save(st)
            return
        st["result_error"] = "Error"
        self._save(st)
        raise DDEError(f"execute {command!r}", "NOTPROCESSED")

    @staticmethod
    def _export(path: Path, s: dict, bkg: dict) -> None:
        n = int(3600 / (0.1205 * s["resolution"])) + 1
        x = np.linspace(4000.0, 400.0, n)
        a = sum(h * np.exp(-((x - c) / w) ** 2) for c, h, w in ((2917, 0.3, 15), (2849, 0.2, 12), (1730, 0.5, 10),
                                                               (1465, 0.15, 8), (1170, 0.35, 20)))
        a = a + np.random.default_rng(0).normal(0, 1e-3, n)
        if s.get("single_beam"):                    # a background: the source and the optics, times what is on it
            sb = 15 * np.exp(-((x - 1400) / 900) ** 2) + 4 * np.exp(-((x - 2800) / 400) ** 2) + 0.1
            noise = np.random.default_rng(int(time.time() * 1e3) % 2**32).normal(0, 2e-4, n)
            y = sb * 10 ** (-(a if s.get("sample") else 0) - noise)
        else:
            y = a if s["format"] == "Absorbance" else 100 * 10 ** (-a)
        if path.suffix.lower() == ".csv":
            with open(path, "wb") as fh:         # binary: CRLF as OMNIC writes it (in text mode Windows doubled it)
                np.savetxt(fh, np.column_stack([x[::-1], y[::-1]]), fmt="%e", delimiter=",", newline="\r\n")
            return
        hist = (f"Collect Sample\n\t Background collected on {bkg.get('time')} (simulated);\n\t Final format:\t"
                f"{s['format']}\n\t Resolution:\t {s['resolution']:.3f} from 400.0000 to 4000.0000\n")
        ifg = None
        if s.get("single_beam"):                    # its interferogram: OMNIC's centerburst at 1525 of 25926 points,
            i = np.arange(25926) - 1525             # 1.002 clean, 0.912 with the film on (16:06-16:24)
            ifg = (0.912 if s.get("sample") else 1.002) * (np.exp(-(i / 3.0) ** 2) * np.cos(i / 1.7)
                                                         - 0.56 * np.exp(-((i - 8) / 2.0) ** 2))
        spa.write(path, s["title"], 4000.0, 400.0, y, s["scans"], bkg.get("scans", s["scans"]), hist, ifg=ifg)
