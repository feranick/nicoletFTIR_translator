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
import json
import os
import socket
import sys
from pathlib import Path

from lab_translator import winsetup as W

MODULES = ["lab_translator", "ftir_translator", "mcp", "numpy", "cryptography", "segno", "psutil"]


def check(log: W.Log | None = None) -> bool:
    log = log or W.Log()
    ok = W.check_imports(MODULES, log, also=["ftir_translator.mcp_server"])
    if ok:
        log("the MCP server loads")
    return ok


def ssh_shell() -> str:
    """The shell Windows' OpenSSH server runs a command in: HKLM\\SOFTWARE\\OpenSSH DefaultShell, else cmd. On the
    iS5's PC it is PowerShell (2026-12-11 17:08: a quoted path then `-m` was a parse error)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\OpenSSH") as k:
            return str(winreg.QueryValueEx(k, "DefaultShell")[0] or "cmd")
    except (ImportError, OSError):
        return "cmd"


def quote_exe(path, shell: str = "cmd") -> str:
    """The program's path as the SSH server's shell runs it: bare without spaces (cmd and PowerShell alike); with
    spaces quoted, and in PowerShell after `&` (a quoted string alone is not a command there)."""
    path = str(path)
    if " " not in path:
        return path
    return f'& "{path}"' if "powershell" in shell.lower() or "pwsh" in shell.lower() else f'"{path}"'


def remote_command(python: Path, on_path: bool, module: str = "ftir_translator.mcp_server",
                   shell: str | None = None) -> str:
    if on_path:
        return "ftirt-mcp" if module.endswith("mcp_server") else "ftirt"
    return f"{quote_exe(python, ssh_shell() if shell is None else shell)} -m {module}"


def this_host() -> str:
    """The PC's full name, as the other translators' entries name their PCs (dsxt: brkrspc-dsx.mit.edu): a short
    name resolves only where the Mac's DNS search list has the domain."""
    full = socket.getfqdn()
    return full if "." in full else socket.gethostname()


def connect_entry(on_path: bool, python: Path, target: str | None = None) -> dict:
    """The Claude app's MCP entry on another computer: SSH to this PC as this account and start ftirt-mcp. Until the
    installer puts ftirt-mcp on the machine's PATH (step 9), the Python that has ftirt runs the module: an SSH log-in
    does not see the account's own PATH entries (2026-12-11)."""
    target = target or f"{getpass.getuser()}@{this_host()}"
    return {"mcpServers": {"ftirt": {"command": "ssh", "args": [
        "-T", "-x", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30", target, remote_command(python, on_path)]}}}


def connect_text(entry: dict, python: Path | None = None, on_path: bool = False) -> str:
    args = entry["mcpServers"]["ftirt"]["args"]
    cli = remote_command(python, on_path, "ftir_translator.cli") if python else ""
    check = ("From the other computer's terminal, the check (the instrument's JSON, no password asked):\n"
             f"  ssh -T -x -o BatchMode=yes {args[-2]} '{cli} instrument'\n\n") if python else ""
    return ("ftirt from another computer (the Claude app on a Mac): the entry for its MCP settings\n"
            "(Claude desktop: Settings > Developer > Edit Config, claude_desktop_config.json; add \"ftirt\" beside the\n"
            "entries already there). The account is the one that ran this: use the name you log in with over SSH\n"
            "(OpenSSH Server on, your SSH key in that account's authorized_keys; an administrator account:\n"
            "C:\\ProgramData\\ssh\\administrators_authorized_keys). The bridge must run at the PC, in the desktop\n"
            "session where OMNIC runs (" + ("Start > ftirt > ftirt bridge, or at log-in" if on_path else
                                            "`ftirt bridge start`") + "). Quit the Claude app completely and open it again; the\n"
            "tools appear in chats started after that.\n\n" + check + json.dumps(entry, indent=2) + "\n")


def write_connect(folder: Path, text: str, log: W.Log) -> Path | None:
    p = Path(folder) / "connect.txt"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        log(f"how to connect from another computer: {p}")
        return p
    except OSError as exc:
        log.warn(f"connect.txt not written ({exc})")
        return None


# ---------------------------------------------------------------- the installer's steps (dsxt's winsetup)
def tk(log: W.Log) -> None:
    try:
        import tkinter
        log(f"tkinter {tkinter.TkVersion}: labt's session window (pairing, the go-ahead, STOP) can open")
    except Exception as exc:  # noqa: BLE001
        log.warn(f"no tkinter ({exc}): ftirt session cannot open its window; go-aheads are then `ftirt confirm`")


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


def precompile(python: Path, log: W.Log) -> None:
    import compileall
    import re
    site = Path(python).parent / "Lib" / "site-packages"
    log(f"precompiling {site}")
    compileall.compile_dir(str(site), quiet=1, rx=re.compile(r"[\\/](tests?|testing)[\\/]"), workers=0)


def install(python: Path, bindir: Path, on_path: bool, compile_: bool, log: W.Log) -> int:
    from . import __version__
    log(f"ftirt {__version__}: Python {sys.version.split()[0]} at {python}")
    if not check(log):
        log("the installed packages do not load: the installation is incomplete")
        return 1
    tk(log)
    omnic(log)
    if compile_:
        precompile(python, log)
    if on_path and not W.add_to_path(bindir, machine=True, log=log) and log.warnings:
        log("PATH: use the Start menu's 'ftirt PowerShell' meanwhile")
    py = python.with_name("python.exe") if python.name.lower() == "pythonw.exe" else python
    target = f"{getpass.getuser()}@{this_host()}"
    write_connect(bindir.parent, connect_text(connect_entry(on_path, py, target), py, on_path), log)
    return 2 if log.warnings else 0


def uninstall(bindir: Path, log: W.Log) -> int:
    W.remove_from_path(bindir, machine=True, log=log)
    log("kept: each account's profile and results (~\\ftirt, ~\\ftirt_runs) and the facility folder; remove the "
        "'ftirt' entry from the Claude app on the other computer yourself")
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


def connect(user: str | None = None, host: str | None = None, on_path: bool = False) -> str:
    """`ftirt connect`: the entry and the check, printed by the CLI and written to ~/ftirt/connect.txt."""
    from . import config
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    target = f"{user or getpass.getuser()}@{host or this_host()}"
    text = connect_text(connect_entry(on_path, python, target), python, on_path)
    write_connect(config.home(), text, W.Log())
    return text


if __name__ == "__main__":
    sys.exit(main())
