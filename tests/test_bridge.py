"""OMNIC through labt's desktop-session bridge: the bridge serves the simulated OMNIC's verbs (as `ftirt bridge`
does OMNIC's, by DDE, in its desktop session); requests run through its folder as they would from SSH."""
import pytest
from lab_translator import bridge as B

from ftir_translator import api, config, instrument
from conftest import until
from test_requests import answer_each, ended


@pytest.fixture()
def bridged(env, monkeypatch):
    sim = instrument.Simulated()
    b = B.Bridge("ftirt", instrument.bridge_verbs(sim), config.bridge_dir(), version="test",
                 info=lambda: instrument.bridge_info(sim), mode="sim")
    b.serve_in_background(poll=0.01)
    over = instrument.OmnicBridge()
    until(lambda: over.client.alive()[0])
    monkeypatch.setattr(instrument, "connect", lambda: over)          # the runner and api: through the bridge
    yield b, over, sim
    b.stop_and_wait()


def test_status_and_a_request_through_the_bridge(bridged, chat_answers):
    b, over, sim = bridged
    st = api.instrument()["instrument"]
    assert st["reachable"] and st["settings"]["scans"] == 32
    r = api.run_studies({"bkg": {"kind": "background"}, "film": {"kind": "spectrum", "title": "PET film"}},
                        wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished" and st["results"]["film"]["reliable"], st
    assert st["restored"]["preview"] is True
    log = (b.dir / "bridge.log").read_text()
    for verb in ("status", "apply", "start", "busy", "export"):
        assert f" {verb} ok " in log, verb
    b.heartbeat()
    assert over.client.heartbeat()["instrument"]["reachable"] is True


def test_stop_through_the_bridge(bridged, chat_answers, monkeypatch):
    b, over, sim = bridged
    monkeypatch.setenv("FTIRT_SIM_SPEED", "2")
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    until(lambda: sim.omnic().busy())
    assert api.cancel(r["request"], by="test")["ok"]
    st = until(ended(r["request"]), timeout=10)
    assert st["state"] == "stopped" and not sim.omnic().busy() and " stop ok " in (b.dir / "bridge.log").read_text()


def test_the_bridge_starts_omnic(bridged, chat_answers):
    b, over, sim = bridged
    sim.omnic().p.close()
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    assert until(ended(r["request"]))["state"] == "finished"
    assert " launch ok " in (b.dir / "bridge.log").read_text() and sim.omnic().p.running()


def test_a_refusal_in_omnic_comes_back_as_its_reason(bridged, chat_answers):
    b, over, sim = bridged
    r = api.run_studies({"s": {"kind": "spectrum"}}, wait_s=0, inline=True)      # no background in this OMNIC
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "failed" and "OMNIC refused [CollectSample" in st["results"]["s"]["error"]


def test_no_bridge_refuses_saying_how_to_start_it(env, monkeypatch):
    over = instrument.OmnicBridge()
    monkeypatch.setattr(instrument, "connect", lambda: over)
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "refused" and "ftirt bridge start" in st["error"]
