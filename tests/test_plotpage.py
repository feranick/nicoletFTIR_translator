"""Plot pages and the view window (labt 2026.12.17.5): a spectrum's page, get_file, viewer.collect()."""
import numpy as np
import pytest

from lab_translator import plotpage
from lab_translator import viewer as V

from conftest import until
from test_requests import answer_each, ended

from ftir_translator import api, instrument, viewer


def test_plot_series_keeps_every_band_top_and_bottom():
    x = np.linspace(4000, 400, 29869)
    y = 0.001 * np.sin(x / 7.0)
    y[12345], y[20000] = 1.234567, -0.5
    xs, ys, k = instrument.plot_series(x, y)
    assert k > 1 and len(xs) <= instrument.PLOT_MAX_POINTS + 2
    assert max(ys) == pytest.approx(1.234567) and min(ys) == pytest.approx(-0.5)
    assert all(a > b for a, b in zip(xs, xs[1:]))                       # still in x order, descending as OMNIC's
    xs2, ys2, k2 = instrument.plot_series(x[:500], y[:500])
    assert k2 == 1 and len(xs2) == 500


def test_a_spectrum_has_its_page_served_by_get_file(chat_answers):
    assert viewer.collect()["series"] == [] and not V.problems(viewer.collect())
    r = api.run_studies({"bkg": {"kind": "background"}, "s": {"kind": "spectrum", "title": "film"}},
                        order=["bkg", "s"], wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished", st
    for name in ("bkg", "s"):
        res = st["results"][name]
        assert "plot" not in res and res["plot_file"] == f"{name}/plot.html", res
        g = api.get_file(r["request"], res["plot_file"])
        assert g["ok"] and g["kind"] == "html" and g["bytes"] <= 512 * 1024
    f = api.STORE.find(r["request"])
    assert plotpage.problems(f / "s" / "plot.html") == []
    assert "film" in (f / "s" / "plot.html").read_text(encoding="utf-8")
    assert not api.get_file(r["request"], "../x.html")["ok"]
    assert not api.get_file(r["request"], st["results"]["s"]["files"]["spa"])["ok"]      # .spa: not for the chat
    assert not api.get_file("no-such-request", "s/plot.html")["ok"]
    d = viewer.collect()                                                                 # the view window: the newest
    assert V.problems(d) == [] and d["title"] == "film" and d["x_label"] == "cm-1" and 0 < d["points"] <= 4002
    assert r["request"] in d["note"]


def test_get_file_only_this_accounts_requests(chat_answers, monkeypatch):
    r = api.run_studies({"d": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    until(ended(r["request"]))
    monkeypatch.setattr(api.config, "facility_active", lambda: True)
    monkeypatch.setattr(api, "current_user", lambda: "someone-else")
    out = api.get_file(r["request"], "d/result.json")
    assert not out["ok"] and "another account's" in out["errors"][0]


def test_a_plot_page_error_keeps_the_study_result(chat_answers, monkeypatch):
    """labt 2026.12.18.7: a page that cannot be written leaves the acquired spectrum's result whole, with plot_error."""
    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(plotpage, "write", broken)
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    st = until(ended(r["request"]))
    res = st["results"]["bkg"]
    assert st["state"] == "finished" and res["complete"], st
    assert "plot_file" not in res and "plot" not in res and res["files"]["spa"]
    assert res["plot_error"] == "the plot page was not written: disk full"


def test_descending_spectrum_peaks_and_nearest(chat_answers):
    """labt 2026.12.18.4: OMNIC's descending wavenumbers (4000 -> 400 cm-1) find peaks and nearest points."""
    r = api.run_studies({"bkg": {"kind": "background"}, "s": {"kind": "spectrum", "title": "film"}},
                        order=["bkg", "s"], wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes"])
    assert until(ended(r["request"]))["state"] == "finished"
    d = viewer.collect()
    ser = V.series_of(d)
    assert ser[0]["x"][0] > ser[0]["x"][-1]
    view = V.full_view(ser)
    pks = V.peaks(ser, 0.25, view)
    assert pks and abs(pks[0]["x"] - 1730.0) < 5.0 and pks[0]["y"] > 0.45
    assert any(abs(k["x"] - 1170.0) < 5.0 for k in pks) and any(abs(k["x"] - 2917.0) < 5.0 for k in pks)
    j = V.nearest(ser[0], 1730.0)
    assert abs(ser[0]["x"][j] - 1730.0) < 5.0


def test_viewer_caches_spa_and_reports_background_and_running(chat_answers, monkeypatch):
    """viewer.collect() reads studies.json (live-collecting note and background's 'single beam' unit) and caches
    parsed .spa files and unchanged results across idle polls."""
    from pathlib import Path
    from ftir_translator import spa

    calls = []
    real_read = spa.read

    def counting_read(path):
        calls.append(Path(path).name)
        return real_read(path)

    monkeypatch.setattr(spa, "read", counting_read)

    # Running collection before any .spa exists: live note reported and cached while unchanged
    monkeypatch.setenv("FTIRT_SIM_SPEED", "20")
    r0 = api.run_studies({"b0": {"kind": "background", "scans": 128}}, wait_s=0, inline=True)
    answer_each(r0["request"], ["yes"])
    until(lambda: api.study_status(r0["request"]).get("stage") == "running")
    calls.clear()
    d0 = viewer.collect()
    assert d0["series"] == [] and f"{r0['request']}: collecting b0" in d0["note"]
    assert viewer.collect() is d0 and calls == []
    api.cancel(r0["request"])
    until(ended(r0["request"]))

    # Completed background: unit is 'single beam', parsed once, idle poll returns exact cached dict
    monkeypatch.setenv("FTIRT_SIM_SPEED", "1000")
    r1 = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r1["request"], ["yes"])
    assert until(ended(r1["request"]))["state"] == "finished"
    calls.clear()
    d1 = viewer.collect()
    assert d1["unit"] == "single beam" and calls == ["bkg.spa"]
    assert viewer.collect() is d1 and calls == ["bkg.spa"]

    # Running spectrum while prior background exists: note updates without re-reading bkg.spa
    monkeypatch.setenv("FTIRT_SIM_SPEED", "20")
    r2 = api.run_studies({"s": {"kind": "spectrum", "scans": 128}}, wait_s=0, inline=True)
    answer_each(r2["request"], ["yes"])
    until(lambda: api.study_status(r2["request"]).get("stage") == "running")
    calls.clear()
    d2 = viewer.collect()
    assert d2 is not d1 and f"{r2['request']}: collecting s" in d2["note"] and calls == []
    api.cancel(r2["request"])
    until(ended(r2["request"]))
    calls.clear()
    d3 = viewer.collect()
    assert "collecting s" not in d3["note"] and calls == []

    # New spectrum finishes: cache invalidates and reads the new .spa once
    monkeypatch.setenv("FTIRT_SIM_SPEED", "1000")
    r3 = api.run_studies({"s2": {"kind": "spectrum", "title": "film"}}, wait_s=0, inline=True)
    answer_each(r3["request"], ["yes"])
    assert until(ended(r3["request"]))["state"] == "finished"
    calls.clear()
    d4 = viewer.collect()
    assert d4["title"] == "film" and d4["unit"] == "Absorbance" and calls == ["s2.spa"]
    assert viewer.collect() is d4 and calls == ["s2.spa"]

