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

