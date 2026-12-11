"""The MCP entry for another computer (as dsxt's connect.txt)."""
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
    text = (tmp_path / "connect.txt").read_text()
    assert text.strip() in out and "ftirt bridge start" in text
    entry = json.loads(text[text.index("{"):])["mcpServers"]["ftirt"]
    assert entry["args"][6] == "me@pc" and entry["args"][7].endswith("-m ftir_translator.mcp_server")
    assert "ssh -T -x -o BatchMode=yes me@pc '" in text and "-m ftir_translator.cli instrument'" in text


def test_a_path_with_spaces_is_quoted_for_the_ssh_servers_shell():
    exe = r"C:\Program Files\Python314\python.exe"
    assert winsetup.quote_exe(r"C:\Python314\python.exe", "powershell") == r"C:\Python314\python.exe"
    assert winsetup.quote_exe(exe, r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe") == f'& "{exe}"'
    assert winsetup.quote_exe(exe, "cmd") == f'"{exe}"'
    assert winsetup.remote_command(exe, False, shell="powershell") == f'& "{exe}" -m ftir_translator.mcp_server'


def test_the_host_is_the_pcs_full_name(monkeypatch):
    monkeypatch.setattr(winsetup.socket, "getfqdn", lambda: "brkrspc-ftir.mit.edu")
    assert winsetup.this_host() == "brkrspc-ftir.mit.edu"
    monkeypatch.setattr(winsetup.socket, "getfqdn", lambda: "brkrspc-ftir")
    monkeypatch.setattr(winsetup.socket, "gethostname", lambda: "brkrspc-ftir")
    assert winsetup.this_host() == "brkrspc-ftir"
