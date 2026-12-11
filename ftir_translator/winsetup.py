"""winsetup.py: what the Windows installer runs after copying the files (labt's helpers; GUIDE.md, "The installer").

  python -m ftir_translator.winsetup check      every import the installed commands need, logged

`ftirt connect` (cli.py): the Claude app's MCP entry for another computer, ftirt-mcp started here over SSH (as phnt's
`phnt connect` and dsxt's connect.txt), with the command that checks it: printed and written to ~\\ftirt\\connect.txt.
"""
from __future__ import annotations

import getpass
import json
import socket
import sys
from pathlib import Path

from lab_translator import winsetup as W

MODULES = ["lab_translator", "ftir_translator", "mcp", "numpy"]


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
            "session where OMNIC runs (`ftirt bridge start`). Quit the Claude app completely and open it again; the\n"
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


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["check"]:
        log = W.Log()
        return W.exit_code(check(log), log)
    print(__doc__)
    return 2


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
