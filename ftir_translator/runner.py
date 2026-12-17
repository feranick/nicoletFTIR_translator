"""runner.py: one request, in its own process (`ftirt run-request <folder>`), started detached by api.run_studies.

In order: take the instrument (labt's lock: one request at a time, whoever's), read OMNIC as it is (its settings,
for `restore`; refused while it is busy), then each study in turn: its go-ahead (each collection's own: one sample
on the crystal at a time; no yes, that collection is skipped), the collection with STOP looked for while it runs;
and, however it ended, put the settings back, let go of the instrument and write the end (state.json, the usage
line). The heartbeat (runner.json) says it is alive. A study's result is what was read back from OMNIC.
"""
from __future__ import annotations

import sys
import threading
import time
import traceback
from pathlib import Path

from lab_translator import goahead, procs
from lab_translator import requests as R
from lab_translator.lifecycle import Lifecycle
from lab_translator.lock import InstrumentLock

from . import config, instrument, profile, studies as S
from .omnic import OmnicError

LIFE = Lifecycle("ftirt")
HEARTBEAT_S = 5.0


class Refused(Exception):
    """The request cannot start (nothing was done)."""


def _collect(what: str):
    def run(inst, name: str, study: dict, prof: dict, folder: Path, stopped) -> dict:
        s = S.resolved(name, study, prof)
        s["flat_absorbance"] = float(prof["collect"].get("flat_absorbance", 0.02))
        s["background_change"] = float(prof["collect"].get("background_change", 0.02))
        return inst.collect(what, s, folder, name, stopped)
    return run


def _diagnostics(inst, name, study, prof, folder, stopped) -> dict:
    return inst.diagnostics(prof)


def _alignment(inst, name, study, prof, folder, stopped) -> dict:
    return inst.align(prof, stopped, progress=lambda msg: R.set_state(folder, stage=msg))


def _bench(inst, name, study, prof, folder, stopped) -> dict:
    return inst.set_bench({k: study[k] for k in ("gain", "velocity") if k in study})


def with_plot_page(f: Path, name: str, res: dict) -> dict:
    """A result with "plot": {"title", "unit", "x_label", "series", "meta"?} gets its interactive page (labt's
    plotpage, 2026.12.17.5) in the study's folder, named in the result as plot_file (relative to the request's folder:
    get_file serves it to the chat); the data are in the page, not in result.json."""
    if not isinstance(res, dict) or not isinstance(res.get("plot"), dict):
        return res
    from lab_translator import plotpage
    from . import __version__
    out = {k: v for k, v in res.items() if k != "plot"}
    p = res["plot"]
    meta = {"instrument": "Thermo Nicolet iS5 FTIR", "request": R.request(f).get("id", f.name), "study": name,
            "written": time.strftime("%Y-%m-%d %H:%M:%S"), **(p.get("meta") or {})}
    try:
        plotpage.write(Path(f) / name / "plot.html", p.get("title") or name, p.get("unit") or "",
                       p.get("x_label") or "", p.get("series") or [], meta, y_label=p.get("y_label") or "",
                       tool="ftirt " + __version__)
    except (OSError, ValueError, TypeError) as ex:    # the spectrum stands without its page
        out["plot_error"] = f"the plot page was not written: {ex}"
        return out
    out["plot_file"] = f"{name}/plot.html"
    return out


KIND_RUNNERS = {"background": _collect("background"), "spectrum": _collect("spectrum"),
                "diagnostics": _diagnostics, "alignment": _alignment, "bench": _bench}


def _heartbeat(f: Path, done: threading.Event) -> None:
    while not done.is_set():
        R.heartbeat(f)
        done.wait(HEARTBEAT_S)


def run(folder) -> dict:
    """Runs the request in `folder` to its end; returns its final state."""
    f = Path(folder)
    req, studies = R.request(f), R.studies(f)
    order = req.get("order") or list(studies)
    prof = profile.load()
    stopped = lambda: R.cancelled(f) is not None or LIFE.exit_requested()      # noqa: E731
    done = threading.Event()
    threading.Thread(target=_heartbeat, args=(f, done), daemon=True).start()
    lock = InstrumentLock(config.lock_path())
    t0, acquisition, state, error, before, inst, answers = time.monotonic(), 0.0, "failed", None, {}, None, {}
    try:
        R.set_state(f, state="running", stage="taking the instrument", studies=len(order))
        busy = lock.take(req["id"], {"tool": "ftirt"})
        if busy:
            raise Refused(f"the FTIR is busy with request {busy.get('request')} ({busy.get('user')}, since "
                          f"{busy.get('since')}): wait, or cancel it")
        if not config.simulated() and not prof.get("reviewed"):
            raise Refused("the profile was not reviewed by a person: `ftirt profile show`, then "
                          "`ftirt profile set reviewed true`")
        inst = instrument.connect()
        R.set_state(f, stage="OMNIC running?")
        up = inst.ensure_running(prof, progress=lambda msg: R.set_state(f, stage=msg))
        if up.get("error"):
            raise Refused(f"the FTIR cannot be reached: {up['error']}")
        if up.get("started"):
            R.set_state(f, omnic_started={"seconds": up.get("seconds")})
        st = inst.status()
        if not st.get("reachable"):
            raise Refused(f"the FTIR cannot be reached: {st.get('why')}")
        if st.get("busy"):
            d = st.get("dialogs")
            raise Refused(f"OMNIC shows the dialog {', '.join(repr(x) for x in d)}: answer it at the PC, then run "
                          "the request again" if d else
                          "OMNIC is busy (a collection or a preview at the PC): wait until it is idle")
        before = st
        state = "finished"
        for i, name in enumerate(order):
            if stopped():
                state = "stopped"
                for rest in order[i:]:              # every study has a result: these were never started (labt .22)
                    R.write_result(f, rest, {"complete": False, "skipped": "STOP before it started"})
                break
            s = studies[name]
            bs = instrument.bench_state()
            if s.get("kind") in ("background", "spectrum") and bs.get("alignment") == "stopped":
                why = (f"the last alignment was stopped ({bs.get('when')}): the bench may be out of alignment (a "
                       "collection stalled after one, 2026-12-11 22:15). A full alignment must run first (the "
                       "instrument admin's kind alignment)")
                R.write_result(f, name, {"complete": False, "error": why})
                for rest in order[i + 1:]:
                    R.write_result(f, rest, {"complete": False, "skipped": "not started: the request ended before"})
                state, error = "failed", f"{name}: {why}"
                break
            if s.get("kind") in S.GO_AHEAD_KINDS:
                R.set_state(f, stage="waiting for the go-ahead", study=name, study_index=i + 1)
                go = goahead.ask(f, S.question_text(name, s, prof), wait_s=prof["operator"]["answer_wait_min"] * 60,
                                 stopped=lambda _f: LIFE.exit_requested())
                answers[name] = {k: go.get(k) for k in ("answer", "answered_in", "waited_s")}
                R.set_state(f, go_ahead=answers)
                if go.get("answer") != "yes":
                    why = {"no": "the person said no", "none": "no answer in time",
                           "stopped": "STOP while waiting"}.get(go.get("answer"), "no go-ahead")
                    R.write_result(f, name, {"complete": False, "skipped": why})
                    if go.get("answer") == "stopped" or stopped():
                        state = "stopped"
                        for rest in order[i + 1:]:
                            R.write_result(f, rest, {"complete": False, "skipped": "STOP before it started"})
                        break
                    continue
            R.set_state(f, stage="running", study=name, study_index=i + 1)
            t = time.monotonic()
            try:
                res = with_plot_page(f, name, KIND_RUNNERS[s["kind"]](inst, name, s, prof, f, stopped))
                R.write_result(f, name, {"complete": True, "seconds": round(time.monotonic() - t, 2), **res})
            except instrument.Stopped as ex:
                R.write_result(f, name, {"complete": False, "stopped": str(ex),
                                         "seconds": round(time.monotonic() - t, 2)})
                for rest in order[i + 1:]:
                    R.write_result(f, rest, {"complete": False, "skipped": "STOP before it started"})
                state = "stopped"
                break
            except OmnicError as ex:            # this collection failed; OMNIC said why: the request ends there
                R.write_result(f, name, {"complete": False, "error": str(ex),
                                         "seconds": round(time.monotonic() - t, 2)})
                for rest in order[i + 1:]:
                    R.write_result(f, rest, {"complete": False, "skipped": "not started: the request ended before"})
                state, error = "failed", f"{name}: {ex}"
                break
            finally:
                acquisition += time.monotonic() - t
    except Refused as ex:
        state, error = "refused", str(ex)
    except Exception as ex:  # noqa: BLE001 - the request ends; the set-up is still put back
        state, error = "failed", f"{type(ex).__name__}: {ex}"
        traceback.print_exc()
    finally:
        restored = None
        if inst is not None and before:
            try:
                restored = inst.restore(before)
            except Exception as ex:  # noqa: BLE001
                restored = {"error": f"{type(ex).__name__}: {ex}"}
        lock.release(req["id"])
        stop = R.cancelled(f)
        R.set_state(f, state=state, stage=None, error=error, restored=restored,
                    stopped_from=(stop or {}).get("by"), seconds=round(time.monotonic() - t0, 1))
        done.set()
        try:
            from .facility import FAC
            FAC.record_usage(FAC.request_usage(f, {**req, "studies": studies}, state, acquisition_s=acquisition))
        except Exception:  # noqa: BLE001 - usage never fails a request
            pass
    return R.state(f)


def spawn(f) -> str:
    """The runner in its own process, detached: it outlives the MCP call (and the SSH session) that started it."""
    pkg_parent = Path(__file__).resolve().parents[1]
    return procs.spawn_detached([sys.executable, "-m", "ftir_translator.cli", "run-request", str(f)], f,
                                pythonpath=pkg_parent)
