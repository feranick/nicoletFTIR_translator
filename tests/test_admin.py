"""The admin's kinds on the simulated OMNIC: diagnostics (read only), alignment (AutoTune, after a go-ahead), bench
(gain, velocity, read back); their validation; through the bridge too."""
import pytest
from lab_translator import bridge as B

from ftir_translator import api, config, instrument
from conftest import until
from test_requests import answer_each, ended


def _sim_port():
    return instrument.Simulated().omnic().p


def test_validation_of_the_admin_kinds():
    v = api.validate_request({"d": {"kind": "diagnostics"}, "a": {"kind": "alignment"},
                              "b": {"kind": "bench", "gain": 2, "velocity": 0.6329}})
    assert v["ok"], v
    assert v["studies"]["a"]["estimate_s"] == 240.0
    v = api.validate_request({"b1": {"kind": "bench"}, "b2": {"kind": "bench", "gain": 3},
                              "b3": {"kind": "bench", "velocity": 5}, "d": {"kind": "diagnostics", "x": 1}})
    text = " ".join(v["errors"])
    assert not v["ok"] and "gain, velocity or both" in text and "gain 3" in text and "velocity 5" in text
    assert "unknown keys x" in text


def test_diagnostics_reads_the_bench_and_the_reference_signal(chat_answers):
    r = api.run_studies({"d0": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    d = st["results"]["d0"]
    assert st["state"] == "finished" and d["omnic"]["reachable"]
    assert d["bench"]["values"]["gain"] == 1.0 and d["bench"]["values"]["detector"] == "DTGS KBr"
    assert d["signal"]["reference"] is None and "collect a clean background" in d["signal"]["why"]
    r = api.run_studies({"bkg": {"kind": "background"}, "d": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    sig = until(ended(r["request"]))["results"]["d"]["signal"]
    assert sig["max"] == pytest.approx(1.0, abs=0.01) and sig["centerburst_point"] == 1525
    assert sig["acceptable"] == [1.0, 9.8] and sig["verdict"].startswith("within")


def test_alignment_after_its_go_ahead_reports_its_stages(chat_answers, monkeypatch):
    monkeypatch.setenv("FTIRT_SIM_SPEED", "50")                # 228 s in about 4.6 s (each stage seen at 0.5 s)
    r = api.run_studies({"align": {"kind": "alignment"}}, wait_s=0, inline=True)
    q = until(lambda: api.study_status(r["request"]).get("awaiting_confirmation"))
    assert "align the bench" in q["question"] and "nothing on the crystal" in q["question"]
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    a = st["results"]["align"]
    assert st["state"] == "finished" and a["aligned"], st
    seen = [x["stage"] for x in a["stages"]]
    assert "Maximizing laser signal" in seen and seen[-1] == "Auto alignment complete"
    assert st["restored"]["scans"] == 32                       # NumScans 1 for AutoTune, then put back


def test_stop_during_the_alignment(chat_answers, monkeypatch):
    monkeypatch.setenv("FTIRT_SIM_SPEED", "20")                # 228 s in about 11 s
    r = api.run_studies({"align": {"kind": "alignment"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    until(lambda: "alignment:" in (api.study_status(r["request"]).get("stage") or ""))
    api.cancel(r["request"])
    st = until(ended(r["request"]))
    assert st["state"] == "stopped" and "Auto alignment stopped" in st["results"]["align"]["stopped"]
    assert not _sim_port()._state()["collecting"]


def test_bench_sets_and_reads_back(chat_answers):
    r = api.run_studies({"b": {"kind": "bench", "gain": 2, "velocity": 0.6329}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    b = st["results"]["b"]["bench"]
    assert st["state"] == "finished" and b["gain"]["read"] == 2.0 and b["gain"]["before"] == 1.0
    assert b["velocity"]["ok"] and "go_ahead" not in st or not st.get("go_ahead")     # nothing moves: no go-ahead
    assert _sim_port()._state()["bench"]["Gain"] == "2.000000"                        # kept: the admin's choice


def test_the_admin_kinds_through_the_bridge(chat_answers, monkeypatch):
    monkeypatch.setenv("FTIRT_SIM_SPEED", "200")
    sim = instrument.Simulated()
    b = B.Bridge("ftirt", instrument.bridge_verbs(sim), config.bridge_dir(), version="test",
                 info=lambda: instrument.bridge_info(sim), mode="sim")
    b.serve_in_background(poll=0.01)
    over = instrument.OmnicBridge()
    until(lambda: over.client.alive()[0])
    monkeypatch.setattr(instrument, "connect", lambda: over)
    try:
        r = api.run_studies({"d": {"kind": "diagnostics"}, "b": {"kind": "bench", "gain": 4},
                             "a": {"kind": "alignment"}}, wait_s=0, inline=True)
        answer_each(r["request"], ["yes"])
        st = until(ended(r["request"]), timeout=40)
        assert st["state"] == "finished", st
        assert st["results"]["d"]["bench"]["values"]["velocity"] == pytest.approx(0.4747)
        assert st["results"]["b"]["bench"]["gain"]["read"] == 4.0 and st["results"]["a"]["aligned"]
        log = (b.dir / "bridge.log").read_text()
        for verb in ("bench", "set_bench", "autotune", "result_current"):
            assert f" {verb} ok " in log, verb
    finally:
        b.stop_and_wait()
