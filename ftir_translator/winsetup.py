"""winsetup.py: what the Windows installer does beyond copying files (installer/ftirt.nsi calls it; dsxt's model).

The installer puts a private Python (python.org's embeddable build, every dependency already in its
Lib/site-packages, tkinter added) in <install>/python and the launchers in <install>/bin, for every account
(C:\\Program Files\\ftirt). Then it runs, with that Python:

  python -m ftir_translator.winsetup install [--path] [--compile]
  python -m ftir_translator.winsetup uninstall
  python -m ftir_translator.winsetup check      every import the installed commands need, logged

install:   every package imports, the MCP server loads, tkinter works (labt's session window); OMNIC found where
           ftirt starts it; precompiles (--compile); adds <install>/bin to the machine's PATH (--path: every account,
           and SSH logins); writes <install>/connect.txt: how the Claude app on another computer starts ftirt-mcp here.
uninstall: removes the PATH entry. Each account's profile and results (~\\ftirt, ~\\ftirt_runs) and the facility
           folder (C:\\ProgramData\\ftirt) are kept.
Exit codes: 0 done, 1 failed, 2 done with warnings (the installer then asks to read its details).

`ftirt connect` (cli.py): the Claude app's MCP entry for another computer, ftirt-mcp started here over SSH (as phnt's
`phnt connect` and dsxt's connect.txt), with the command that checks it: printed and written to ~\\ftirt\\connect.txt.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from lab_translator import winsetup as W

MODULES = ["lab_translator", "ftir_translator", "mcp", "numpy", "h5py", "cryptography", "segno", "psutil"]


def check(log: W.Log | None = None) -> bool:
    log = log or W.Log()
    ok = W.check_imports(MODULES, log, also=["ftir_translator.mcp_server"])
    if ok:
        log("the MCP server loads")
    return ok


# The setup-side helpers ftirt and instront had in common are labt's (2026.12.10.22): W.ssh_shell, W.quote_exe,
# W.this_host, W.remote_command, W.connect_entry, W.connect_text, W.write_connect, W.check_tk, W.precompile.
NEEDS = ("The bridge must run at the PC, in the desktop session where OMNIC runs: Start > ftirt > ftirt session\n"
         "(or at log-in; from SSH: `ftirt bridge start`).\n"
         "An entry from before the installer (python.exe -m ftir_translator.mcp_server, a pip install) must be\n"
         "replaced by this one: it fails with \"No module named 'ftir_translator'\" and the app shows no ftirt tools\n"
         "(2026-12-11 21:45; the app's log: ~/Library/Logs/Claude/mcp-server-ftirt.log on a Mac).")


def connect_entry(on_path: bool, python: Path, target: str | None = None, shell: str | None = None) -> dict:
    return W.connect_entry("ftirt", "ftir_translator", python, on_path, target, shell=shell)


def connect_text(entry: dict, python: Path | None = None, on_path: bool = False, shell: str | None = None) -> str:
    return W.connect_text("ftirt", "ftir_translator", entry, python, on_path, needs=NEEDS, shell=shell)


# ---------------------------------------------------------------- the installer's steps (dsxt's winsetup)
def omnic(log: W.Log) -> None:
    """OMNIC where ftirt would start it (a warning when it is not there, never a failure)."""
    try:
        from . import instrument, profile
        exe = instrument._omnic_exe(profile.load())
        if exe and Path(exe).exists():
            log(f"OMNIC: {exe} (ftirt starts it from there when a request finds it closed)")
        else:
            log(f"OMNIC not found ({exe or 'no path'}): set the profile's omnic.exe to start it from ftirt")
    except Exception as exc:  # noqa: BLE001
        log(f"OMNIC not looked for ({type(exc).__name__}: {exc})")


def install(python: Path, bindir: Path, on_path: bool, compile_: bool, log: W.Log) -> int:
    from . import __version__
    log(f"ftirt {__version__}: Python {sys.version.split()[0]} at {python}")
    if not check(log):
        log("the installed packages do not load: the installation is incomplete")
        return 1
    W.check_tk(log, "the ftirt session window (the bridge, the request, STOP; a facility PC's pairing)",
               "the go-ahead is then `ftirt confirm`")
    omnic(log)
    if compile_:
        W.precompile(python, log)
    if on_path and not W.add_to_path(bindir, machine=True, log=log) and log.warnings:
        log("PATH: use the Start menu's 'ftirt PowerShell' meanwhile")
    py = W.console_python(python)
    target = f"{getpass.getuser()}@{W.this_host()}"
    W.write_connect(bindir.parent, connect_text(connect_entry(on_path, py, target), py, on_path), log)
    return 2 if log.warnings else 0


def uninstall(bindir: Path, log: W.Log) -> int:
    W.remove_from_path(bindir, machine=True, log=log)
    log("kept: each account's profile and results (~\\ftirt, ~\\ftirt_runs), shared libraries and any facility data "
        "(C:\\ProgramData\\ftirt); remove the 'ftirt' entry from the Claude app on the other computer yourself")
    return 2 if log.warnings else 0


ACTIONS = {"check": lambda a, python, bindir, log: 0 if check(log) else 1,
           "install": lambda a, python, bindir, log: install(python, bindir, a.path, a.compile, log),
           "uninstall": lambda a, python, bindir, log: uninstall(bindir, log)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="winsetup", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("action", choices=list(ACTIONS))
    ap.add_argument("--path", action="store_true", help="add the launchers' folder to the machine's PATH")
    ap.add_argument("--compile", action="store_true", help="precompile the packages")
    ap.add_argument("--python", help="the Python ftirt runs with (default: this one)")
    ap.add_argument("--bin", help="the launchers' folder (default: <python>/../bin)")
    a = ap.parse_args(argv)
    python = Path(a.python or sys.executable).resolve()
    bindir = Path(a.bin).resolve() if a.bin else python.parent.parent / "bin"
    log = W.Log(python.parent.parent / "install.log" if a.action != "check" else None)
    if a.action != "check" and os.name != "nt":
        log("winsetup install/uninstall are for Windows")
        return 1
    if a.action == "check":
        return W.exit_code(check(log), log)
    return ACTIONS[a.action](a, python, bindir, log)


def connect(user: str | None = None, host: str | None = None, on_path: bool | None = None) -> str:
    """`ftirt connect`: the entry and the check, printed by the CLI and written to ~/ftirt/connect.txt. on_path None:
    `ftirt-mcp` when this is the installed setup and its bin is on the PATH (as the installer's connect.txt), else
    this Python's full path (a pip install); True or False to choose (labt 2026.12.16.1)."""
    from . import config
    if on_path is None:
        on_path = W.installed_on_path("ftirt")
    python = W.console_python(sys.executable)
    target = f"{user or getpass.getuser()}@{host or W.this_host()}"
    text = connect_text(connect_entry(on_path, python, target), python, on_path)
    W.write_connect(config.home(), text, W.Log())
    return text


if __name__ == "__main__":
    sys.exit(main())
