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


def test_a_session_hosts_the_bridge_when_none_runs(env):
    """`ftirt session` (facility_session): a user's session window serves the bridge in their desktop when no other
    serves its folder, and stops it with the session; while another serves, it hosts none."""
    from ftir_translator import facility_session as FS
    b = FS.host_bridge()
    assert b is not None
    over = instrument.OmnicBridge()
    until(lambda: over.client.alive()[0])
    assert FS._bridge_row() == ["the bridge", "in this window"]
    assert FS.host_bridge() is None                        # a second window: the first one's bridge serves
    FS.end_hosted()
    assert over.client.heartbeat()["state"] == "stopped" and not FS.HOSTED
    other = instrument.make_bridge()
    other.serve_in_background(poll=0.01)
    until(lambda: over.client.alive()[0])
    assert FS.host_bridge() is None and FS._bridge_row()[1].startswith("another")
    other.stop_and_wait()
    assert FS._bridge_row() == ["the bridge", "not running"]


def test_ftirt_session_runs_the_bridge_and_shows_it(env, chat_answers):
    """`ftirt session` (session.py, as dsxt's): the bridge in a thread of the window's process; what the window shows
    comes from plain functions (no display needed); a second session sees the first; End stops the bridge."""
    from ftir_translator import session as SE
    s = SE.Session()
    assert s.other() is None and s.start()
    over = instrument.OmnicBridge()
    until(lambda: over.client.alive()[0])
    hb = over.client.heartbeat()
    assert hb["kind"] == "session"
    s2 = SE.Session()
    assert s2.other() is None            # the same process: a second process sees it (pid check), as in dsxt
    until(lambda: (over.client.heartbeat().get("instrument") or {}).get("reachable"))
    rows = dict(SE.lines(SE.snapshot(s.folder)))
    assert rows["Bridge"].startswith(("idle", "answering")) and rows["OMNIC"].startswith("reachable")
    assert rows["Request"] == "none"
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    until(lambda: api.study_status(r["request"]).get("awaiting_confirmation"))
    rows = dict(SE.lines(SE.snapshot(s.folder)))
    assert r["request"] in rows["Request"] and "Waiting for a go-ahead" in rows["Request"]
    answer_each(r["request"], ["yes"])
    until(ended(r["request"]))
    s.ask_other_to_raise()
    assert s.raise_asked() and not s.raise_asked()
    s.set_on_top(False)
    assert s.on_top() is False
    assert s.stop_when_free() and over.client.heartbeat()["state"] == "stopped"


def test_the_session_window_never_waits_on_the_bridge(env, monkeypatch):
    """labt's window calls Panel.view every second on its own thread: it reads the bridge's heartbeat only (2026-12-11
    21:25: waiting on the bridge, whose DDE broadcast waited on this window, slowed the whole desktop)."""
    from ftir_translator import facility_session as FS
    monkeypatch.setattr(instrument, "connect", lambda: pytest.fail("Panel.view called the instrument"))
    rows = dict(FS.Panel().view()["rows"])
    assert rows["the FTIR"].startswith("not known") and rows["the bridge"] == "not running"
    b = FS.host_bridge()
    try:
        until(lambda: dict(FS.Panel().view()["rows"])["the FTIR"].startswith("reachable"))
        assert dict(FS.Panel().view()["rows"])["the bridge"] == "in this window"
    finally:
        FS.end_hosted()
    assert b is not None


def test_the_log_in_shortcuts_minimized_reaches_labts_window(monkeypatch):
    """E3 (2026-12-12 00:53): at log-in the facility session opened as a full window: labt's sessionui.main takes no
    'minimized', and Tk ignores the shortcut's SW_SHOWMINIMIZED. The panel iconifies the window at its first view."""
    from ftir_translator import facility_session as FS
    seen = []
    monkeypatch.setattr(FS, "_iconify", lambda: seen.append(1))
    p = FS.Panel(minimized=True)
    p.view()
    p.view()
    FS.Panel().view()
    assert seen == [1]

