"""A request from start to end on the simulated OMNIC: validation, the go-ahead before each collection, the
collection and its read-back, STOP, OMNIC's settings put back, one request at a time."""
import json
from pathlib import Path

from lab_translator.lock import InstrumentLock

from ftir_translator import api, cli, config, instrument, omnic, spa
from conftest import until

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "studies.json"


def ended(req):
    return lambda: (lambda s: s if s["state"] in ("finished", "stopped", "failed", "refused") else None)(
        api.study_status(req))


def asked(req, not_id=None):
    return lambda: (lambda q: q if q and q["question_id"] != not_id else None)(
        api.study_status(req).get("awaiting_confirmation"))


def sim():
    return instrument.Simulated().omnic()


def answer_each(req, answers):
    """Answers each go-ahead in turn (the person's answers, given in the chat where the profile allows it). A request
    that ends without asking, or a wait that runs out, fails with the request's state: "timed out" alone said nothing
    (Windows CI, 2026-12-19, test_bridge)."""
    last = None
    for i, a in enumerate(answers):
        try:
            q = until(lambda: asked(req, last)() or ended(req)())
        except AssertionError:
            raise AssertionError(f"no go-ahead {i + 1} of {len(answers)} within the wait; the request now: "
                                 f"{api.study_status(req)}") from None
        assert "question_id" in q, f"the request ended before go-ahead {i + 1} of {len(answers)}: {q}"
        assert api.confirm(req, a, q["question_id"])["ok"]
        last = q["question_id"]


def test_validation_says_the_fix():
    assert api.validate_request(json.loads(EXAMPLES.read_text(encoding="utf-8")))["ok"]
    v = api.validate_request({"a": {"kind": "spectrum", "scans": 0}, "b": {"kind": "background", "resolution": 3},
                              "c": {"kind": "map"}, "d": {"kind": "spectrum", "speed": 2},
                              "e": {"kind": "spectrum", "title": 'x"]; [Export "c:\\a.spa'},
                              "f": {"kind": "spectrum", "format": "reflectance"},
                              "g": {"kind": "spectrum", "scans": 999}, "h": {"kind": "spectrum", "scans": 256}})
    assert not v["ok"]
    text = " ".join(v["errors"])
    for part in ("a: scans: a whole number", "b: resolution 3: one of 0.8, 1, 2, 4, 8, 16, 32", "c: kind 'map'",
                 "d: unknown keys speed", "e: title", "without quotes, brackets, semicolons", "f: format",
                 "g: scans 999 is over 256", "h: about 12.3 min is over the longest study (10 min)"):
        assert part in text, part
    assert not api.validate_request({})["ok"]
    est = api.validate_request({"s": {"kind": "spectrum"}})["studies"]["s"]["estimate_s"]
    assert est == 97.0                                                  # OMNIC's 1:32 + 5 s at 32 scans, 1 cm-1


def test_a_background_then_a_spectrum_each_after_its_go_ahead(chat_answers):
    o = sim()
    assert o.settings() == {"scans": 32, "resolution": 1.0, "format": "Absorbance", "preview": True}
    r = api.run_studies({"bkg": {"kind": "background"},
                         "film": {"kind": "spectrum", "title": "PET film", "scans": 16, "resolution": 4,
                                  "format": "transmittance"}}, wait_s=0, inline=True)
    q1 = until(asked(r["request"]))
    assert "background" in q1["question"] and "clean and empty" in q1["question"]
    assert api.confirm(r["request"], "yes", q1["question_id"])["ok"]
    q2 = until(asked(r["request"], q1["question_id"]))                  # a go-ahead of its own for the sample
    assert '"PET film"' in q2["question"] and "16 scans at 4 cm-1" in q2["question"]
    assert api.confirm(r["request"], "yes", q2["question_id"])["ok"]
    st = until(ended(r["request"]))
    assert st["state"] == "finished", st
    film = st["results"]["film"]
    assert film["complete"] and film["reliable"], film
    assert film["file"]["title"] == "PET film" and film["file"]["scans"] == 16
    assert film["file"]["resolution"] == 4.0 and film["file"]["final_format"] == "%Transmittance"
    assert film["settings"]["preview"] is False                         # Preview off while it collected
    folder = api.STORE.find(r["request"])
    assert spa.read(folder / film["files"]["spa"])["title"] == "PET film"
    assert (folder / film["files"]["csv"]).read_text(encoding="utf-8").count("\n") == film["file"]["points"]
    assert st["restored"] == {"scans": 32, "resolution": 1.0, "format": "Absorbance", "preview": True}
    assert o.settings()["preview"] is True and set(st["go_ahead"]) == {"bkg", "film"}


def test_no_skips_that_collection_only(chat_answers):
    r = api.run_studies({"bkg": {"kind": "background"}, "a": {"kind": "spectrum"}, "b": {"kind": "spectrum"}},
                        wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "no", "yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished"
    assert st["results"]["a"]["skipped"] == "the person said no" and st["results"]["b"]["complete"]


def test_the_chat_answers_only_if_allowed():
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    q = until(asked(r["request"]))
    refused = api.confirm(r["request"], "yes", q["question_id"])                # chat answers are off by default
    assert not refused["ok"] and "off on this instrument" in refused["errors"][0]
    assert cli.main(["confirm", r["request"], "no"]) == 0                       # the person, at the PC
    st = until(ended(r["request"]))
    assert st["results"]["bkg"]["skipped"] == "the person said no"


def test_a_spectrum_without_a_background_fails_saying_so(chat_answers):
    r = api.run_studies({"s": {"kind": "spectrum"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "failed" and "background" in st["results"]["s"]["error"]
    assert st["restored"]["preview"] is True


def test_stop_during_a_collection(chat_answers, monkeypatch):
    monkeypatch.setenv("FTIRT_SIM_SPEED", "2")                                  # 97 s in about 48 s
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    until(lambda: sim().busy())
    assert api.cancel(r["request"], by="test")["ok"]
    st = until(ended(r["request"]), timeout=10)
    assert st["state"] == "stopped" and st["stopped_from"] == "test" and not st["results"]["bkg"]["complete"]
    assert not sim().busy() and st["restored"]["preview"] is True


def test_a_busy_omnic_is_refused():
    o = sim()
    o.start("background", None)                                         # Preview on: it waits, as OMNIC does
    assert o.busy()
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "refused" and "busy" in st["error"]
    o.stop()


def test_a_spectrum_that_differs_from_what_was_asked_is_unreliable(tmp_path):
    class Fake:
        def display(self):
            pass

        def export(self, path):
            if path.suffix == ".spa":
                spa.write(path, "old one", 4000, 400, [0.0] * 10, 64, 64,
                          "Collect Sample\n\t Final format:\tAbsorbance\n\t Resolution:\t 4.000 from 400 to 4000\n")
            else:
                path.write_text("", encoding="utf-8")
    out = instrument.FTIR()._read_back(Fake(), {"title": "new", "scans": 32, "resolution": 1.0,
                                               "format": "absorbance"}, tmp_path, "s")
    assert not out["reliable"]
    why = " ".join(out["unreliable_because"])
    assert "titled 'old one'" in why and "64 scans in the file, 32 asked" in why and "resolution 4" in why


def test_one_request_at_a_time():
    lk = InstrumentLock(config.lock_path())
    assert lk.take("someone_else") is None
    try:
        r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
        assert not r["ok"] and "busy with request someone_else" in r["errors"][0]
    finally:
        lk.release("someone_else")


def test_the_runner_in_its_own_process():
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0)
    assert r["ok"] and "detached" in r["runner"]
    q = until(asked(r["request"]), timeout=60)
    assert cli.main(["confirm", r["request"], "yes"]) == 0
    st = until(ended(r["request"]), timeout=60)
    assert st["state"] == "finished" and st["results"]["bkg"]["complete"], st
    assert q["question_id"]


def test_the_command_line(capsys):
    assert cli.main(["validate", str(EXAMPLES)]) == 0
    assert cli.main(["profile", "set", "limits.scans_max", "16"]) == 0
    assert cli.main(["validate", str(EXAMPLES)]) == 1                          # 32 scans are now too many
    capsys.readouterr()
    assert cli.main(["status"]) == 0 and '"ftirt"' in capsys.readouterr().out


def test_the_simulator_waits_in_preview_like_omnic():
    o = sim()
    o.p.execute('[CollectBackground "b" Auto Polling]')                 # Preview on (OMNIC's default here)
    assert o.busy() and o.busy()                                        # it would wait for Start Collection
    o.stop()
    assert not o.busy()
    assert omnic.Omnic._value("preview", False) == "FALSE"


def test_the_instrument_says_why_it_cannot_be_reached_here(monkeypatch):
    monkeypatch.setenv("FTIRT_MODE", "instrument")
    st = instrument.connect().status()                  # through the bridge, which has never run here
    assert st["reachable"] is False and "ftirt bridge start" in st["why"]
    monkeypatch.setenv("FTIRT_BRIDGE", "off")
    st = instrument.connect().status()                  # by DDE from here: not Windows (or OMNIC not running)
    assert st["reachable"] is False and ("DDE" in st["why"] or "OMNIC is not running" in st["why"])   # Windows: no OMNIC


def test_a_request_starts_omnic_when_it_is_closed(chat_answers):
    sim().p.close()
    st = api.instrument()["instrument"]
    assert st["reachable"] is False and "does not answer" in st["why"]
    assert not sim().p.running()                                        # a status read starts nothing
    r = api.run_studies({"bkg": {"kind": "background"}, "s": {"kind": "spectrum"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished" and st["results"]["s"]["reliable"], st
    assert api.STORE.find(r["request"]) and sim().p.running()
    from lab_translator import requests as R
    assert R.state(api.STORE.find(r["request"]))["omnic_started"]["seconds"] >= 0


def test_omnic_is_not_started_when_the_profile_says_so():
    from ftir_translator import profile
    profile.set_value("omnic.start", False)
    sim().p.close()
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "refused" and "omnic.start" in st["error"] and not sim().p.running()


def test_omnic_s_dialog_at_start_is_reported_and_waited_for(chat_answers):
    from lab_translator import requests as R
    o = sim()
    o.p.close()
    st = o.p._state()
    st["next_start_dialog"] = "Smart Accessory Change"
    o.p._save(st)
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    f = api.STORE.find(r["request"])
    until(lambda: "Smart Accessory Change" in (R.state(f).get("stage") or ""))       # said, not answered by ftirt
    assert until(lambda: api.instrument()["instrument"].get("dialogs")) == ["Smart Accessory Change"]
    o.p.answer_dialog()                                                                # the person, at the PC
    answer_each(r["request"], ["yes"])
    assert until(ended(r["request"]))["state"] == "finished"


def test_a_dialog_not_answered_in_time_refuses_saying_which(monkeypatch):
    from ftir_translator import profile
    profile.set_value("omnic.start_wait_s", 0.5)
    o = sim()
    o.p.close()
    st = o.p._state()
    st["next_start_dialog"] = "Smart Accessory Change"
    o.p._save(st)
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "refused" and "'Smart Accessory Change' was not answered" in st["error"]


def test_after_a_stop_the_collect_window_is_closed_and_the_next_spectrum_is_its_own(chat_answers, monkeypatch):
    """C6 / F6 (2026-12-11 22:08-22:22): [StopCollect] leaves OMNIC's Collect Sample window open with the partial, and
    the next collection went into it. ftirt closes it ([CloseWindow], only when it is in front); the partial is not
    kept (DDE has no Add for it), and the next spectrum is a spectrum of its own."""
    from conftest import until
    from ftir_translator import instrument
    monkeypatch.setenv("FTIRT_SIM_SPEED", "40")          # the first spectrum lasts long enough to be stopped
    r = api.run_studies({"bkg": {"kind": "background"}, "s1": {"kind": "spectrum", "title": "first", "scans": 256,
                                                                  "resolution": 2}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes"])
    until(lambda: api.study_status(r["request"]).get("study") == "s1"
          and api.study_status(r["request"]).get("stage") == "running")
    api.cancel(r["request"])
    st = until(ended(r["request"]))
    why = st["results"]["s1"]["stopped"]
    assert st["state"] == "stopped" and not st["results"]["s1"]["complete"]
    assert "not kept" in why and "closed 'OMNIC - [Collect Sample]'" in why
    port = instrument.Simulated().omnic().p
    assert not port._state()["collect_window"]
    monkeypatch.setenv("FTIRT_SIM_SPEED", "1000")
    r2 = api.run_studies({"s2": {"kind": "spectrum", "title": "second"}}, wait_s=0, inline=True)
    answer_each(r2["request"], ["yes"])
    res = until(ended(r2["request"]))["results"]["s2"]
    assert res["reliable"] and res["file"]["title"] == "second"


def test_c6_as_it_was_when_the_collect_window_stays(chat_answers, monkeypatch):
    """The simulator as OMNIC was at 17:57: with the stopped one's Collect Sample window left open, the next
    spectrum goes into it and the export is not the new spectrum (what C6 found)."""
    from conftest import until
    from ftir_translator import instrument
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    until(ended(r["request"]))
    port = instrument.Simulated().omnic().p
    st = port._state()
    st["collect_window"], st["selected"] = True, {"title": "old", "scans": 3, "resolution": 1.0,
                                                  "format": "Absorbance", "time": "x"}
    port._save(st)
    monkeypatch.setattr(instrument.Omnic, "close_collect_window", lambda self: "not closed (the test)")
    r = api.run_studies({"s": {"kind": "spectrum", "title": "new"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    res = until(ended(r["request"]))["results"]["s"]
    assert not res["reliable"] and "not the new one" in " ".join(res["unreliable_because"])


def test_order_runs_the_studies_as_given_and_is_checked(chat_answers):
    """21:50: {F2_diag_at_gain2, F2_gain1, F2_diag_after} ran sorted by name; `order` says how they run."""
    from conftest import until
    v = api.validate_request({"a": {"kind": "diagnostics"}, "b": {"kind": "diagnostics"}}, ["b", "x"])
    assert not v["ok"] and "order: missing a" in " ".join(v["errors"]) and "no study named x" in " ".join(v["errors"])
    r = api.run_studies({"a_diag": {"kind": "diagnostics"}, "z_gain2": {"kind": "bench", "gain": 2},
                         "b_diag": {"kind": "diagnostics"}}, order=["a_diag", "z_gain2", "b_diag"], wait_s=0,
                        inline=True)
    st = until(ended(r["request"]))
    assert st["results"]["a_diag"]["bench"]["values"]["gain"] == 1.0
    assert st["results"]["b_diag"]["bench"]["values"]["gain"] == 2.0


def test_backgrounds_read_by_the_check_leave_omnics_window(chat_answers):
    from conftest import until
    from ftir_translator import instrument
    r = api.run_studies({"b1": {"kind": "background"}, "b2": {"kind": "background"},
                         "s": {"kind": "spectrum", "title": "kept"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes", "yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished", st
    assert instrument.Simulated().omnic().p._state()["window"] == ["kept"]


def test_a_held_background_file_is_written_again_and_never_fails_the_request(chat_answers, monkeypatch):
    """Windows CI, 2026-12-19: this file's test above ended "failed". ftirt replaced the kept background with a bare
    os.replace, which Windows refuses while another process (an antivirus scan, the indexer) holds the file. Now
    labt's store writes it and tries again; and a background that cannot be kept at all leaves its study complete."""
    import os
    from lab_translator import store
    real, held = os.replace, []

    def replace_once_held(src, dst):
        if Path(dst).suffix == ".spa" and not held:
            held.append(dst)
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        return real(src, dst)
    monkeypatch.setattr(store.os, "replace", replace_once_held)
    r = api.run_studies({"b": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished" and held, st
    assert config.background_last().exists() and "not done" not in st["results"]["b"]["background_check"]

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(instrument, "_put_background", full)
    r = api.run_studies({"b": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    res = st["results"]["b"]
    assert st["state"] == "finished" and res["complete"] and res["files"]["spa"], st
    assert res["background_check"].startswith("not done: the background could not be kept") and "plot_file" in res


def test_every_study_a_stop_kept_from_starting_has_a_result(chat_answers):
    """labt 2026.12.10.22: STOP right after a request started left its studies with no result at all (the template's
    flaky test); each now says why it did not run."""
    r = api.run_studies({"b1": {"kind": "background"}, "b2": {"kind": "background"}, "s": {"kind": "spectrum"}},
                        wait_s=0, inline=True)
    q = until(asked(r["request"]))
    api.cancel(r["request"])
    st = until(ended(r["request"]))
    assert st["state"] == "stopped" and set(st["results"]) == {"b1", "b2", "s"}, st
    assert st["results"]["b2"] == {"complete": False, "skipped": "STOP before it started"}
    assert st["results"]["s"]["skipped"] == "STOP before it started"
    assert q


def test_omnics_dialog_is_a_warning_at_the_top(monkeypatch):
    """labt's template 2026.12.14.1 (instront): what the operator reads first lists the instrument's warnings, then
    the dialogs; they also stay under `instrument`."""
    from ftir_translator import instrument
    monkeypatch.setattr(instrument.Simulated, "status", lambda self: {
        "reachable": True, "simulated": True, "busy": False, "warnings": ["the range is 5500-400"],
        "dialogs": ["Smart Accessory Change"]})
    out = api.instrument()
    assert out["warnings"][0] == "the range is 5500-400"
    assert "Smart Accessory Change" in out["warnings"][1]
    assert out["instrument"]["dialogs"] == ["Smart Accessory Change"]
    monkeypatch.setattr(instrument.Simulated, "status", lambda self: {"reachable": True, "simulated": True})
    assert "warnings" not in api.instrument()



def test_every_instrument_and_status_answer_carries_the_reporting_note(chat_answers):
    """labt 2026.12.16.1 (duettat's C3): the note travels with the values, ftirt's own line after labt's."""
    from lab_translator import reporting
    from ftir_translator import studies
    note = reporting.note(studies.REPORTING)
    assert api.instrument()["reporting"] == note and note.startswith(reporting.NOTE) and "verdict" in note
    r = api.run_studies({"d": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["reporting"] == note


def test_null_title_still_validates_spectrum_name_against_dde_injection():
    """Explicit title: null on a spectrum falls back to the study's name in resolved(), so name must still pass TITLE."""
    v = api.validate_request({'x"]; [StopCollect]': {"kind": "spectrum", "title": None}})
    assert not v["ok"] and any("without quotes, brackets, semicolons" in e for e in v["errors"]), v
    assert api.validate_request({"good_name": {"kind": "spectrum", "title": None}})["ok"]
    assert api.validate_request({"good_bkg": {"kind": "background", "title": None}})["ok"]
