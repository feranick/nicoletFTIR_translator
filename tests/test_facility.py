"""On a facility PC (labt): the facility folder, a user's limits and kinds, a session over HTTPS, the client's tools."""
import json
import ssl
import urllib.request
from pathlib import Path

import pytest

from lab_translator import build_client, sessions

from ftir_translator import api, config, mcp_server
from ftir_translator.facility import FAC, INSTRUMENT

TOOLS = Path(__file__).resolve().parents[1] / "client_tools" / "ftirt.json"


@pytest.fixture()
def facility(env, monkeypatch):
    FAC.init()
    FAC.clear_cache()
    assert config.facility_active() and FAC.active()
    return FAC


def _as_admin(monkeypatch, pol, change):
    """The admin page's change, made here as the facility folder's owner (its admin on Linux and macOS)."""
    monkeypatch.delenv("FTIRT_ACCESS")
    FAC.save_policy(pol, change)
    monkeypatch.setenv("FTIRT_ACCESS", "user")
    FAC.clear_cache()


def test_a_user_runs_what_the_admin_allows(facility, monkeypatch):
    from lab_translator.facility import current_user
    monkeypatch.setenv("FTIRT_ACCESS", "user")
    FAC.clear_cache()
    st = api.study_format()["status"]["facility"]
    assert st["mode"] == "user" and not st["allowed"]                         # no account until the admin allows it
    assert not api.validate_request({"s": {"kind": "spectrum"}})["ok"]
    pol, _ = FAC.load_policy()
    pol["users"][current_user()] = {"allowed": True}
    _as_admin(monkeypatch, pol, "test: allowed")
    assert list(api.study_format()["format"]["kinds"]) == ["background", "spectrum"]     # the default kinds
    assert api.validate_request({"s": {"kind": "spectrum"}})["ok"]
    pol["users"][current_user()] = {"allowed": True, "kinds": ["background"]}
    _as_admin(monkeypatch, pol, "test: backgrounds only")
    assert list(api.study_format()["format"]["kinds"]) == ["background"]                 # policy-filtered kinds
    r = api.validate_request({"s": {"kind": "spectrum"}})
    assert not r["ok"] and "not allowed" in " ".join(r["errors"]) and "admin" in " ".join(r["errors"])
    pol["users"][current_user()] = {"allowed": True, "limits": {"scans_max": 16, "study_minutes_max": 0.5}}
    _as_admin(monkeypatch, pol, "test: capped")
    assert api.validate_request({"s": {"kind": "spectrum", "scans": 8}})["ok"]
    r = api.validate_request({"s": {"kind": "spectrum", "scans": 32}})                   # over the account's scans
    assert not r["ok"] and "16" in " ".join(r["errors"])
    r = api.validate_request({"s": {"kind": "spectrum", "scans": 16}})                   # 51 s: over its 0.5 min
    assert not r["ok"] and "0.5 min" in " ".join(r["errors"])


def test_admin_kinds_are_never_a_user_s(facility, monkeypatch):
    """Even listed in the user's policy kinds, alignment, bench and diagnostics are refused and not described."""
    from lab_translator.facility import current_user
    monkeypatch.setenv("FTIRT_ACCESS", "user")
    FAC.clear_cache()
    pol, _ = FAC.load_policy()
    pol["users"][current_user()] = {"allowed": True, "kinds": ["background", "spectrum", "alignment", "bench"]}
    _as_admin(monkeypatch, pol, "test: an admin kind listed for a user")
    assert list(api.study_format()["format"]["kinds"]) == ["background", "spectrum"]
    for k in ({"kind": "alignment"}, {"kind": "bench", "gain": 1}, {"kind": "diagnostics"}):
        r = api.validate_request({"a": k})
        assert not r["ok"] and "admin's only" in " ".join(r["errors"]), r


def test_the_lock_is_the_facility_s(facility):
    assert config.lock_path() == FAC.live_dir() / "sim_lock.json"
    assert config.bridge_dir() == FAC.live_dir() / "sim_bridge"
    for name in ("background_reference.spa", "background_reference.json", "background_last.spa",
                 "background_last.json", "bench_state.json", "sim_bench_state.json", "sim_bridge"):
        assert FAC.is_live(name), name


@pytest.fixture()
def session(facility, monkeypatch):
    monkeypatch.setattr(INSTRUMENT, "port", 0)
    monkeypatch.setattr(sessions, "END_ANSWER_S", 0.1)
    s = sessions.Session(FAC, network_host="127.0.0.1")
    s.serve_in_background()
    yield s
    if not s.ended:
        s.end("test over")
    s.close(wait=False)


def _rpc(s, method, params=None, token=None):
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    h = {"Content-Type": "application/json", "Host": f"127.0.0.1:{s.port}"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
    with urllib.request.urlopen(urllib.request.Request(f"https://127.0.0.1:{s.port}/mcp", data=body, headers=h),
                                context=ctx, timeout=20) as r:
        return json.loads(r.read())


def _call(s, name, args, token=None):
    res = _rpc(s, "tools/call", {"name": name, "arguments": args}, token)["result"]
    return res.get("isError", False), json.loads(res["content"][0]["text"])


def test_a_paired_chat_runs_the_tools(session):
    names = [t["name"] for t in _rpc(session, "tools/list")["result"]["tools"]]
    assert names[0] == "pair" and set(mcp_server.USER_TOOLS) <= set(names)
    tok = _call(session, "pair", {"code": session.code})[1]["token"]
    err, out = _call(session, "validate_studies", {"studies": {"b": {"kind": "background"}}}, tok)
    assert not err and out["ok"]
    err, out = _call(session, "study_format", {}, tok)
    assert not err and set(out["format"]["kinds"]) == {"background", "spectrum", "diagnostics", "alignment", "bench"}
    # this test's account is the facility's admin: labt's admin mode, every kind (a user's: test_admin_kinds_...)


def test_the_client_tool_list_is_current():
    """client_tools/ftirt.json is what labt-client-ftirt shows before pairing: regenerate it when the tools change
    (python -m lab_translator.build_client tools --instrument ftir_translator.facility:INSTRUMENT --out client_tools/ftirt.json)."""
    assert build_client.stale_tools(TOOLS, INSTRUMENT) == []


def test_the_windows_reach_clears_once_its_bridge_serves(facility, monkeypatch):
    """instront, 2026-12-12 (labt 2026.12.12.2): the session's first reach check ran before the window's bridge
    served, and "cannot be reached" stayed red. OMNIC is reached only through the bridge here, as at the PC; the
    window starts its bridge, then checks again at once."""
    import time
    from lab_translator.bridge import Client
    from ftir_translator import facility_session

    def through_the_bridge():
        ok, why = Client("ftirt", config.bridge_dir()).alive()
        return {"ok": True} if ok else {"ok": False, "error": why, "note": "the FTIR cannot be reached"}
    monkeypatch.setattr(INSTRUMENT, "reach_check", through_the_bridge)
    s = facility_session.make_session(serve=False)
    try:
        assert facility_session.HOSTED.get("host") is not None
        for _ in range(200):
            if s.reach and s.reach.get("ok"):
                break
            time.sleep(0.02)
        assert s.reach == {"ok": True}                    # at once: no wait for labt's next check
    finally:
        s.end("test")
        facility_session.end_hosted()
