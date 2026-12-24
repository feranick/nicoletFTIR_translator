"""Guards labt's template carries since 2026.12.12.5: a light MCP server, long lists compacted in its answers."""
import subprocess
import sys

from conftest import until
from test_requests import ended

from ftir_translator import api, mcp_server, runner


def test_the_mcp_server_starts_without_omnic_or_numpy():
    """ftirt .7: ftirt-mcp starts over SSH each time the Claude app does; the MCP server, the API, the session window,
    the facility and the command line load neither the instrument module nor numpy. (The runner does: it is the
    request's own process, and runs OMNIC.)"""
    code = ("import sys; import ftir_translator.mcp_server, ftir_translator.api, ftir_translator.session, "
            "ftir_translator.facility, ftir_translator.facility_session, ftir_translator.cli; "
            "print(sorted(m for m in ('ftir_translator.instrument', 'ftir_translator.spa', "
            "'ftir_translator.references', 'numpy', 'h5py') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True,  # UTF-8 both ends
                         encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]", out.stdout


def test_long_lists_reach_the_chat_compacted(monkeypatch, chat_answers):
    """labt's compact: at most 30 items of a list in run_studies' and study_status' answers, said in `compacted`;
    the CLI's answer (api) whole."""
    def series(inst, name, study, prof, folder, stopped):
        return {"readings": [float(i) for i in range(500)]}
    monkeypatch.setitem(runner.KIND_RUNNERS, "diagnostics", series)
    r = api.run_studies({"d": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    until(ended(r["request"]))
    out = mcp_server._compacted(api.study_status(r["request"]))
    assert len(out["results"]["d"]["readings"]) == 30 and out["results"]["d"]["readings"][-1] == 499.0
    assert out["compacted"] == {"results.d.readings": {"shown": 30, "of": 500}}
    assert "result.json" in out["compacted_note"]
    assert len(api.study_status(r["request"])["results"]["d"]["readings"]) == 500


def test_tables_stay_whole_series_are_cut(monkeypatch, chat_answers):
    """labt 2026.12.12.6, CUT_IN_CHAT "series": a list of records with text (a table: every row counts) reaches the
    chat whole, whatever its length; a list of numbers is cut."""
    def both(inst, name, study, prof, folder, stopped):
        return {"stages": [{"s": float(i), "stage": f"stage {i}"} for i in range(80)],
                "values": [float(i) for i in range(500)]}
    monkeypatch.setitem(runner.KIND_RUNNERS, "diagnostics", both)
    r = api.run_studies({"d": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    until(ended(r["request"]))
    out = mcp_server._compacted(api.study_status(r["request"]))
    assert len(out["results"]["d"]["stages"]) == 80
    assert len(out["results"]["d"]["values"]) == 30
    assert out["compacted"] == {"results.d.values": {"shown": 30, "of": 500}}



def test_the_mcp_server_reports_its_version():
    """labt 2026.12.18.1 (duettat): serverInfo.version was "" (SDK 2.x's default). The answer to initialize, over
    stdio as the Claude app starts it, names ftirt's own __version__."""
    import json
    import threading
    import pytest
    pytest.importorskip("mcp")
    import ftir_translator
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-c",
                          "from ftir_translator.mcp_server import server; server.run()"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, encoding="utf-8")
    timer = threading.Timer(60, p.kill)        # a hung server ends; a daemon, cancelled below: pytest exits at once
    timer.daemon = True                        # (labt 2026.12.19.3: the template's waited 60 s at exit)
    timer.start()
    try:
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}})
            + "\n")
        p.stdin.flush()
        info = json.loads(p.stdout.readline())["result"]["serverInfo"]
    finally:
        timer.cancel()
        p.kill()
        p.wait()
        p.stdin.close()                         # no pipe left to the garbage collector (ResourceWarning)
        p.stdout.close()
    assert info["name"] == "ftirt" and info["version"] == ftir_translator.__version__


def test_unreachable_instrument_does_not_ask_for_dialogs(monkeypatch):
    """labt 2026.12.18.4: when status() says OMNIC is not reachable, api.instrument() asks for no dialogs (an extra
    round trip to a program that is not answering)."""
    from ftir_translator import instrument

    class Stub:
        def status(self):
            return {"reachable": False, "why": "OMNIC is not running"}

        def dialogs(self):
            raise AssertionError("dialogs() called while unreachable")
    monkeypatch.setattr(instrument, "connect", lambda: Stub())
    out = api.instrument()
    assert out["ok"] and out["instrument"]["reachable"] is False and not out.get("warnings")

