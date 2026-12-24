"""The installer's Python side (winsetup install, the marker an update leaves, the guides' links) and its NSIS script
(compiled where makensis is installed: GitHub's Windows runner, a developer's computer)."""
import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lab_translator import winsetup as W

from ftir_translator import winsetup

ROOT = Path(__file__).resolve().parents[1]


def test_install_writes_the_entry_with_ftirt_mcp_on_the_path(tmp_path, monkeypatch):
    added = []
    monkeypatch.setattr(W, "add_to_path", lambda d, machine=False, log=None: added.append((Path(d), machine)) or True)
    py = tmp_path / "python" / "python.exe"
    log = W.Log(tmp_path / "install.log")
    code = winsetup.install(py, tmp_path / "bin", on_path=True, compile_=False, log=log)
    assert code in (0, 2)                                    # 2: a warning (no Tk, no OMNIC here)
    assert added == [(tmp_path / "bin", True)]               # every account's PATH
    text = (tmp_path / "connect.txt").read_text(encoding="utf-8")
    assert '"ftirt-mcp"' in text and "Start > ftirt > ftirt session" in text
    log_text = (tmp_path / "install.log").read_text(encoding="utf-8")
    assert "the MCP server loads" in log_text
    # the release workflow's check (installer job), when Tk loads: its line must match (2026.12.11.46 did not)
    import re
    tk = [ln for ln in log_text.splitlines() if "tkinter" in ln]
    assert not tk or "no tkinter" in tk[0] or re.search(r"tkinter .*session window .*can open", tk[0]), tk


def test_without_the_path_the_entry_names_the_python(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "add_to_path", lambda *a, **k: pytest.fail("PATH changed unasked"))
    py = tmp_path / "python" / "pythonw.exe"
    winsetup.install(py, tmp_path / "bin", on_path=False, compile_=False, log=W.Log(None))
    text = (tmp_path / "connect.txt").read_text(encoding="utf-8")
    assert "python.exe -m ftir_translator.mcp_server" in text and "pythonw" not in text


def test_an_update_in_progress_ends_ftirt_at_once(tmp_path, monkeypatch):
    """ftirt-installing beside the Python's folder: importing the package ends the process (exit 75)."""
    (tmp_path / "python").mkdir()
    marker = tmp_path / "ftirt-installing"
    marker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "python"))
    import ftir_translator
    with pytest.raises(SystemExit) as e:
        importlib.reload(ftir_translator)
    assert e.value.code == 75
    os.utime(marker, (0, 0))                                  # older than 15 minutes: a setup that did not finish
    importlib.reload(ftir_translator)


def test_labt_s_guides_travel_with_the_setup(tmp_path):
    """labt 2026.12.19.4: the administrator's guide (labt's lab_translator/guides) goes in the setup beside ftirt's
    guides, with ftirt's name, prefix and port; the Start menu has it for administrators."""
    sys.path.insert(0, str(ROOT / "installer"))
    import build_installer as B
    (tmp_path / "ADMIN_GUIDE.md").write_text("# Admin\n<!-- labt only: x -->\n`<tool>` names any\n<!-- /labt only -->\n"
                                             "`<tool> admin` `<PREFIX>_FACILITY` port `<port>`\n", encoding="utf-8")
    src = dict(B.guide_sources(tmp_path))
    assert list(src)[:len(B.DOCS)] == list(B.DOCS) and "ADMIN_GUIDE.md" in src
    assert src["ADMIN_GUIDE.md"] == "# Admin\n`ftirt admin` `FTIRT_FACILITY` port `8913`\n"
    assert "ADMIN_GUIDE.md" not in dict(B.guide_sources(tmp_path / "none"))      # an older labt: left out
    assert B.doc_links_to_repo('<a href="ADMIN_GUIDE.html#x">a</a>', ver="V") == '<a href="ADMIN_GUIDE.html#x">a</a>'
    assert "ADMIN_GUIDE.md" in dict(B.guide_sources())                           # the pinned labt has it
    nsi = (ROOT / "installer" / "ftirt.nsi").read_text(encoding="utf-8")
    assert '"$SMPROGRAMS\\ftirt\\ftirt guide for administrators.lnk" "$INSTDIR\\docs\\ADMIN_GUIDE.html"' in nsi


def test_the_guides_link_repository_files_at_this_tag():
    sys.path.insert(0, str(ROOT / "installer"))
    import build_installer as B
    html = B.doc_links_to_repo('<a href="planning.md#x">p</a> <a href="INSTALL.html">i</a>', ver="2026.12.11.43")
    assert "nicoletFTIR_translator/blob/2026.12.11.43/planning.md#x" in html and 'href="INSTALL.html"' in html
    links = {"tools/read_sops.ps1": "/blob/V/tools/read_sops.ps1", "docs/commands.json#k": "/blob/V/docs/commands.json#k",
             "./tests/data/x.json": "/blob/V/tests/data/x.json", "examples/": "/tree/V/examples", "./": "/tree/V"}
    for link, to in links.items():  # labt 2026.12.18.3: every relative link that is not a shipped guide
        assert B.doc_links_to_repo(f'<a href="{link}">x</a>', ver="V") == f'<a href="{B.REPO}{to}">x</a>', link
    for link in ("#section", "README.html#a", "./README.html#a", "INSTALL.md", "./INSTALL.md",
                 "https://example.org/a.json", "mailto:x@example.org", "/abs", "../outside.md"):
        assert B.doc_links_to_repo(f'<a href="{link}">x</a>', ver="V") == f'<a href="{link}">x</a>', link


@pytest.mark.skipif(not shutil.which("makensis"), reason="NSIS not installed here")
def test_the_nsis_script_compiles(tmp_path):
    st = tmp_path / "stage"
    for d in ("python", "bin", "docs", "examples"):
        (st / d).mkdir(parents=True)
    for f in ("python/python.exe", "python/pythonw.exe", "docs/INSTALL.html"):
        (st / f).write_text("", encoding="utf-8")
    for f in (ROOT / "installer" / "bin").iterdir():
        shutil.copy2(f, st / "bin" / f.name)
    out = tmp_path / "ftirt-setup-test.exe"
    p = subprocess.run(["makensis", "-V2", "-WX", "-DVERSION=2026.12.11.43", f"-DSTAGE={st}", f"-DOUTFILE={out}",
                        str(ROOT / "installer" / "ftirt.nsi")], capture_output=True, text=True,
                       encoding="locale", errors="replace")   # makensis writes in the system's own encoding
    assert p.returncode == 0, p.stdout + p.stderr
    assert out.stat().st_size > 50_000


def test_the_session_is_on_every_accounts_desktop():
    """labt 2026.12.15.4's template: the session on the common desktop, removed by the uninstaller; $DESKTOP is the
    common one because .onInit sets SetShellVarContext all."""
    nsi = (ROOT / "installer" / "ftirt.nsi").read_text(encoding="utf-8")
    assert 'CreateShortcut "$DESKTOP\\ftirt session.lnk"' in nsi and 'Delete "$DESKTOP\\ftirt session.lnk"' in nsi
    init = nsi[nsi.index("Function .onInit"):]
    assert "SetShellVarContext all" in init[:init.index("FunctionEnd")]


def test_the_setups_firewall_lines_are_labts_commands():
    """labt 2026.12.18.2: the setup's firewall section runs exactly what the admin page shows (tls.firewall_commands,
    the setup's two Pythons), in order; the uninstaller deletes the rule and the programs' rules."""
    import re
    from lab_translator import tls
    nsi = (ROOT / "installer" / "ftirt.nsi").read_text(encoding="utf-8")
    sec = nsi[nsi.index('Section "Open port 8913'):]
    sec = sec[:sec.index("SectionEnd")]
    lines = re.findall(r"nsExec::ExecToLog '([^']+)'", sec)
    progs = [r"$INSTDIR\python\pythonw.exe", r"$INSTDIR\python\python.exe"]
    assert lines == tls.firewall_commands("ftirt session", 8913, progs)
    un = nsi[nsi.index('Section "Uninstall"'):]
    for cmd in tls.firewall_commands("ftirt session", 8913, progs)[:3]:
        assert cmd in un


def test_the_installer_creates_the_shared_all_users_libraries_folder():
    """Shared offline reference libraries live in C:\\ProgramData\\ftirt\\libraries: created by the installer with
    Administrators/SYSTEM full control and Users read/execute, without creating facility.json, and kept on uninstall."""
    nsi = (ROOT / "installer" / "ftirt.nsi").read_text(encoding="utf-8")
    core = nsi[nsi.index('Section "ftirt (required)"'):nsi.index('Section "Add ftirt')]
    assert 'CreateDirectory "$COMMONPROGRAMDATA\\ftirt\\libraries"' in core
    assert '*S-1-5-32-544:(OI)(CI)F *S-1-5-18:(OI)(CI)F *S-1-5-32-545:(OI)(CI)RX' in core
    assert 'icacls "$COMMONPROGRAMDATA\\ftirt\\libraries\\*" /reset /T /C /Q' in core
    un = nsi[nsi.index('Section "Uninstall"'):]
    assert 'RMDir /r "$COMMONPROGRAMDATA' not in un

