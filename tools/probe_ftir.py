#!/usr/bin/env python3
"""probe_ftir.py - discovery probe for the Thermo Nicolet iS5 and its software (OMNIC or OMNIC Paradigm).
Step 6 of NEW_TRANSLATOR.md: which control surface the PC has, then read one value, set one value and read it back.

Needs: Windows, Python 3.8+. `session` uses the standard library only; `dde-read` and `dde-set` need pywin32
(`py -m pip install pywin32`). Nothing here collects a spectrum, aligns, calibrates or touches the bench.

Results go to ~/ftir_probe/<time>_<command>/result.json, zipped beside it: send back the zip. No user names,
passwords or licence details are recorded.

  session            Where this Python runs (Windows session, SSH or not, elevation, bitness), the Thermo software
                     installed (OMNIC, OMNIC Paradigm, its SDK: names, versions, folders, from the registry), which of
                     it is running and in which session, and whether pywin32 and pythonnet import. Read only. Seconds.
  dde-read [--items "Group Name" ...]
                     Connects to OMNIC by DDE (service OMNIC, topic Spectra) and requests each item (default: a few
                     Collect parameters and MenuStatus CollectSample), keeping every answer and error. Read only.
                     OMNIC must be running in the same desktop session as this Python (not over SSH).
  dde-set --item "Collect NumScans" --value 8
                     Reads the item, pokes the value after you type `set`, reads it back, puts the first value back and
                     reads that back too. A setting only: nothing is collected or moved.

Round P1 at the FTIR PC (OMNIC open as for a normal measurement, nothing collecting), in a console on the PC's desktop:
  P1.1  py probe_ftir.py session
  P1.2  py probe_ftir.py session        (again, over SSH: shows what a chat over SSH would see)
  P1.3  py probe_ftir.py dde-read       (if P1.1 found OMNIC)
  P1.4  py probe_ftir.py dde-set --item "Collect NumScans" --value 8
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

THERMO_WORDS = ("omnic", "paradigm", "thermo", "nicolet")
DEFAULT_ITEMS = ["Collect NumScans", "Collect Resolution", "Collect FinalFormat", "Collect BackgroundHandling",
                 "Collect NumDataPts", "MenuStatus CollectSample"]
OUT: dict = {}


def say(msg: str) -> None:
    print(msg, flush=True)


def keep(key: str, fn):
    """Runs fn, keeps its value or its error under key, with the time it took."""
    t0 = time.time()
    try:
        OUT[key] = {"ok": True, "value": fn()}
    except Exception as e:  # noqa: BLE001 - every answer kept, errors too
        OUT[key] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:400]}
    OUT[key]["s"] = round(time.time() - t0, 3)
    say(f"{key}: {json.dumps(OUT[key]['value'])[:200] if OUT[key]['ok'] else OUT[key]['error']}")
    return OUT[key]


# ---------------------------------------------------------------------------------------------------- session ---

def _where() -> dict:
    d = {"python": sys.version.split()[0], "bits": struct.calcsize("P") * 8, "executable": sys.executable,
         "platform": platform.platform(), "pc": platform.node(), "ssh": bool(os.environ.get("SSH_CONNECTION"))}
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        sid = ctypes.c_ulong()
        k32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
        d["session_id"] = sid.value
        d["console_session_id"] = k32.WTSGetActiveConsoleSessionId()
        d["admin"] = bool(ctypes.windll.shell32.IsUserAnAdmin())
    return d


def _installed() -> list[dict]:
    """Thermo software from the registry's uninstall keys (64- and 32-bit views): name, version, folder."""
    import winreg
    found = []
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for path in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            try:
                key = winreg.OpenKey(root, path)
            except OSError:
                continue
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                    name = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                except OSError:
                    continue
                if not any(w in name.lower() for w in THERMO_WORDS):
                    continue
                entry = {"name": name, "view": "32-bit" if "WOW6432" in path else "64-bit"}
                for v, k in (("DisplayVersion", "version"), ("Publisher", "publisher"),
                             ("InstallLocation", "folder"), ("InstallDate", "installed")):
                    try:
                        entry[k] = str(winreg.QueryValueEx(sub, v)[0])
                    except OSError:
                        pass
                if entry not in found:
                    found.append(entry)
    return sorted(found, key=lambda e: e["name"])


def _running() -> list[dict]:
    """Processes whose image name looks like Thermo's, with their session (tasklist, no /V: no user names)."""
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=30).stdout
    rows = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 5 and any(w in parts[0].lower() for w in THERMO_WORDS):
            rows.append({"image": parts[0], "pid": int(parts[1]), "session_name": parts[2],
                         "session": int(parts[3]), "memory": parts[4]})
    return rows


def _imports() -> dict:
    res = {}
    for mod in ("win32ui", "dde", "win32com.client", "clr"):
        try:
            __import__(mod)
            res[mod] = "imports"
        except Exception as e:  # noqa: BLE001
            res[mod] = f"{type(e).__name__}: {e}"[:200]
    return res


def cmd_session(_args) -> None:
    keep("where", _where)
    keep("installed", _installed)
    keep("running", _running)
    keep("imports", _imports)
    w, run = OUT["where"].get("value") or {}, OUT["running"].get("value") or []
    other = sorted({p["session"] for p in run} - {w.get("session_id")})
    if run and other:
        say(f"note: Thermo processes run in session(s) {other}, this Python in session {w.get('session_id')}: "
            "DDE and COM reach only the session they run in")


# ------------------------------------------------------------------------------------------------------- DDE ---

class Omnic:
    """A DDE conversation with OMNIC (service OMNIC, topic Spectra), through pywin32."""

    def __init__(self):
        import win32ui  # noqa: F401 - pywin32's dde needs it loaded first
        import dde
        self.server = dde.CreateServer()
        self.server.Create("ftirtprobe")
        self.conv = dde.CreateConversation(self.server)
        self.conv.ConnectTo("OMNIC", "Spectra")

    def get(self, item: str) -> str:
        return str(self.conv.Request(item)).rstrip("\x00").strip()

    def set(self, item: str, value: str) -> None:
        self.conv.Poke(item, str(value))

    def close(self) -> None:
        try:
            self.server.Destroy()
        except Exception:  # noqa: BLE001
            pass


def _open() -> Omnic | None:
    box: dict = {}

    def go():
        box["omnic"] = Omnic()
        return "connected"
    return box.get("omnic") if keep("connect", go)["ok"] else None


def cmd_dde_read(args) -> None:
    keep("where", _where)
    omnic = _open()
    if omnic is None:
        return
    try:
        for item in args.items or DEFAULT_ITEMS:
            keep(f"get {item}", lambda item=item: omnic.get(item))
    finally:
        omnic.close()


def cmd_dde_set(args) -> None:
    keep("where", _where)
    omnic = _open()
    if omnic is None:
        return
    try:
        first = keep("before", lambda: omnic.get(args.item))
        if not first["ok"]:
            return
        say(f"{args.item} is {first['value']!r}; it will be set to {args.value!r}, read back, and put back.")
        if input("Type set to go on: ").strip() != "set":
            OUT["answer"] = "not set"
            return
        keep("set", lambda: omnic.set(args.item, args.value))
        keep("after", lambda: omnic.get(args.item))
        keep("put back", lambda: omnic.set(args.item, first["value"]))
        keep("after put back", lambda: omnic.get(args.item))
        OUT["read_back_matches"] = OUT["after"].get("value") == str(args.value)
        OUT["put_back_matches"] = OUT["after put back"].get("value") == first["value"]
    finally:
        omnic.close()


# ------------------------------------------------------------------------------------------------------ main ---

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("session")
    r = sub.add_parser("dde-read")
    r.add_argument("--items", nargs="+", help='DDE items, e.g. "Collect NumScans"')
    s = sub.add_parser("dde-set")
    s.add_argument("--item", required=True)
    s.add_argument("--value", required=True)
    args = ap.parse_args()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = Path.home() / "ftir_probe" / f"{stamp}_{args.cmd}"
    folder.mkdir(parents=True, exist_ok=True)
    OUT["probe"] = {"command": " ".join(sys.argv[1:]), "when": datetime.datetime.now().astimezone().isoformat(
        timespec="seconds")}
    try:
        {"session": cmd_session, "dde-read": cmd_dde_read, "dde-set": cmd_dde_set}[args.cmd](args)
    except KeyboardInterrupt:
        OUT["interrupted"] = True
    finally:
        (folder / "result.json").write_text(json.dumps(OUT, indent=2, default=str), encoding="utf-8")
        zipped = shutil.make_archive(str(folder), "zip", folder)
        say(f"written: {folder / 'result.json'}\nsend back: {zipped}")


if __name__ == "__main__":
    main()
