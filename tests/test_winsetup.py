"""The MCP entry for another computer (as dsxt's connect.txt): labt's winsetup helpers (2026.12.10.22), with ftirt's
names and what must run at the PC first; their own cases (quoting for the SSH server's shell, the full host name)
are labt's tests."""
import json
from pathlib import Path

from ftir_translator import winsetup


def test_connect_entry_runs_the_module_until_the_installer_puts_ftirt_mcp_on_the_path():
    py = Path(r"C:\Users\me\AppData\Local\Programs\Python\Python314\python.exe")
    e = winsetup.connect_entry(False, py, target="me@pc")["mcpServers"]["ftirt"]
    assert e["command"] == "ssh" and e["args"][:6] == ["-T", "-x", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30"]
    assert e["args"][6] == "me@pc" and e["args"][7] == f"{py} -m ftir_translator.mcp_server"
    assert winsetup.connect_entry(True, py, target="me@pc")["mcpServers"]["ftirt"]["args"][7] == "ftirt-mcp"


def test_ftirt_connect_prints_and_writes_the_entry_and_its_check(tmp_path, monkeypatch, capsys):
    from ftir_translator import cli, config
    monkeypatch.setattr(config, "home", lambda: tmp_path)
    assert cli.main(["connect", "--user", "me", "--host", "pc"]) == 0
    out = capsys.readouterr().out
    text = (tmp_path / "connect.txt").read_text(encoding="utf-8")
    assert text.strip() in out and "ftirt bridge start" in text
    entry = json.loads(text[text.index('{\n  "mcpServers"'):])["mcpServers"]["ftirt"]
    assert entry["args"][6] == "me@pc" and entry["args"][7].endswith("-m ftir_translator.mcp_server")
    assert "ssh -T -x -o BatchMode=yes me@pc '" in text and "-m ftir_translator.cli instrument'" in text


def test_a_path_with_spaces_is_quoted_for_the_pcs_powershell():
    exe = Path(r"C:\Program Files\Python314\pythonw.exe")
    e = winsetup.connect_entry(False, exe, target="me@pc", shell="powershell")["mcpServers"]["ftirt"]
    assert e["args"][7] == r'& "C:\Program Files\Python314\python.exe" -m ftir_translator.mcp_server'


def test_connect_from_the_installed_setup_gives_ftirt_mcp(tmp_path, monkeypatch):
    """labt 2026.12.16.1 (duettat): `ftirt connect` from the installed setup prints `ftirt-mcp`, as the installer's
    connect.txt; a pip install the full python.exe form; --full-path / --on-path choose."""
    from lab_translator import winsetup as W
    from ftir_translator import cli
    monkeypatch.setenv("FTIRT_HOME", str(tmp_path / "home"))
    seen = []
    monkeypatch.setattr(W, "installed_on_path", lambda tool, *a, **k: seen.append(tool) or True)
    assert "ftirt-mcp" in winsetup.connect("me", "pc") and seen == ["ftirt"]
    monkeypatch.setattr(W, "installed_on_path", lambda tool, *a, **k: False)
    assert "ftir_translator.mcp_server" in winsetup.connect("me", "pc")
    assert "ftirt-mcp" in winsetup.connect("me", "pc", on_path=True)
    got = []
    monkeypatch.setattr(winsetup, "connect", lambda user, host, on_path: got.append(on_path) or "")
    for args in (["connect"], ["connect", "--full-path"], ["connect", "--on-path"]):
        cli.main(args)
    assert got == [None, False, True]
