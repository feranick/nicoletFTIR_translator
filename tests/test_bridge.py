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
    log = (b.dir / "bridge.log").read_text(encoding="utf-8")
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
    assert st["state"] == "stopped" and not sim.omnic().busy() and " stop ok " in (b.dir / "bridge.log").read_text(encoding="utf-8")


def test_the_bridge_starts_omnic(bridged, chat_answers):
    b, over, sim = bridged
    sim.omnic().p.close()
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    assert until(ended(r["request"]))["state"] == "finished"
    assert " launch ok " in (b.dir / "bridge.log").read_text(encoding="utf-8") and sim.omnic().p.running()


def test_a_refusal_in_omnic_comes_back_as_its_reason(bridged, chat_answers):
    b, over, sim = bridged
    r = api.run_studies({"s": {"kind": "spectrum"}, "after": {"kind": "background"}},
                        order=["s", "after"], wait_s=0, inline=True)       # no background in this OMNIC
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "failed" and "OMNIC refused [CollectSample" in st["results"]["s"]["error"]
    assert st["results"]["after"]["complete"] is False and "not started" in st["results"]["after"]["skipped"]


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
    h = FS.host_bridge()
    assert h is not None and h.serving()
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


def test_ftirt_session_hosts_the_bridge_one_at_a_time(env):
    """`ftirt session` on labt's bridge.Host (labt 2026.12.10.23; ftirt's own Session until 2026.12.12.50): the bridge
    in a thread of the window's process, kind session; a second one refused, naming the first; ending stops it."""
    h = instrument.host()
    assert h.start(poll=0.02)
    over = instrument.OmnicBridge()
    until(lambda: over.client.alive()[0])
    assert over.client.heartbeat()["kind"] == "session"
    second = instrument.host()
    assert not second.start() and "a session" in second.error
    assert h.end_when_free() and not h.serving() and over.client.heartbeat()["state"] == "stopped"


def test_the_panel_shows_the_request_its_question_and_answers_it(env, chat_answers):
    """What both windows show of ftirt (session.Panel): the FTIR from the heartbeat, the request, its go-ahead question
    with Yes, and labt's single-mode texts from it."""
    import time
    from lab_translator import sessionui
    from ftir_translator import session as SE
    h = instrument.host()
    assert h.start(poll=0.02)
    try:
        p = SE.Panel()
        until(lambda: dict(p.view()["rows"])["the FTIR"].startswith("reachable"))
        assert p.view()["request"] == {}
        r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
        q = until(lambda: p.view()["request"].get("question"))
        v = p.view()["request"]
        assert v["request"] == r["request"] and v["can_answer"] and v["can_stop"] and "background" in q
        t = sessionui.single_texts("ftirt", SE.TITLE, "1", {"state": "idle"}, p.view(), [], asked_at=time.time() - 5)
        assert t["yes"] and t["stop"] and t["request_line"].startswith(r["request"])
        p.answer(r["request"], True)
        assert until(ended(r["request"]))["state"] == "finished"
        assert p.view()["request"] == {}
    finally:
        h.end_when_free()


def test_stop_from_the_panel(env, chat_answers, monkeypatch):
    from ftir_translator import session as SE
    monkeypatch.setenv("FTIRT_SIM_SPEED", "20")
    p = SE.Panel()
    r = api.run_studies({"bkg": {"kind": "background", "scans": 128}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    until(lambda: api.study_status(r["request"]).get("stage") == "running")
    p.stop(r["request"])
    st = until(ended(r["request"]))
    assert st["state"] == "stopped" and st["stopped_from"] == SE.WHERE


def test_the_session_window_never_waits_on_the_bridge(env, monkeypatch):
    """labt's window calls Panel.view every second on its own thread: it reads the bridge's heartbeat only (2026-12-11
    21:25: waiting on the bridge, whose DDE broadcast waited on this window, slowed the whole desktop)."""
    import threading
    from ftir_translator import facility_session as FS, session as SE
    monkeypatch.setattr(instrument, "connect", lambda: pytest.fail("Panel.view called the instrument"))
    # nor OMNIC's object built some other way (instrument.OmnicDDE(), Simulated()): no FTIR.status on the window's
    # thread while view() runs; the bridge's own thread may (labt 2026.12.12.7's local() check, ftirt's form)
    in_view, status = threading.local(), instrument.FTIR.status

    def guarded_status(self, *a, **k):
        if getattr(in_view, "on", False):
            pytest.fail("Panel.view asked OMNIC (FTIR.status) on the window's thread")
        return status(self, *a, **k)
    monkeypatch.setattr(instrument.FTIR, "status", guarded_status)
    view = SE.Panel.view

    def marked_view(self):
        in_view.on = True
        try:
            return view(self)
        finally:
            in_view.on = False
    monkeypatch.setattr(SE.Panel, "view", marked_view)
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
    """E3 (2026-12-12 00:53): at log-in the facility session opened as a full window: labt's sessionui.main took no
    'minimized' until labt 2026.12.12.1; ftirt passes `--minimized` through to it."""
    from lab_translator import sessionui
    from ftir_translator import facility_session as FS
    seen = {}
    monkeypatch.setattr(FS.FAC, "active", lambda: True)
    monkeypatch.setattr(sessionui, "main", lambda factory, panel, close_extra=None, minimized=False:
                        seen.update(minimized=minimized, panel=type(panel).__name__) or 0)
    assert FS.main(minimized=True) == 0 and seen == {"minimized": True, "panel": "Panel"}
    assert FS.main() == 0 and seen["minimized"] is False
