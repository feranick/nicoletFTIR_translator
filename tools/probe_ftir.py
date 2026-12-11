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
  menus              OMNIC's visible windows and its whole menu bar: every item's path, Win32 command id, grey and
                     check state. Read only.
  invoke LABEL [--path Top/Sub/Label] [--seconds 60] [--watch-dir DIR]
                     Finds ONE menu item by its label, shows it, and after you type `invoke` posts its WM_COMMAND to
                     OMNIC; then watches for --seconds: OMNIC's dialogs as they open and close, the Collect menu's grey
                     states, new or changed files in DIR. Whatever the item does happens: use it on the ftirt macro's
                     item only.
  macfile PATH...    What saved Macros\\Basic files are made of (text or binary, their strings): whether ftirt can
                     write one. Read only; runs on any computer.

Round P1 at the FTIR PC (OMNIC open as for a normal measurement, nothing collecting), in a console on the PC's desktop
(not over SSH, except P1.2); planning.md section 1.3 says what counts as passed:
  P1.1  py probe_ftir.py session
  P1.2  py probe_ftir.py session        (again, over SSH: shows what a chat over SSH would see)
  P1.3  py probe_ftir.py dde-read       (the decisive one: does OMNIC's own DDE answer without Macros\\Pro?)
  P1.4  py probe_ftir.py dde-set --item "Collect NumScans" --value 8      (if P1.3 answered)
  P1.5  py probe_ftir.py menus
  P1.6  py probe_ftir.py invoke "<the message macro's label>" --seconds 20
  P1.7  py probe_ftir.py invoke "<the ATR collect macro's label>" --seconds 300 --watch-dir <where the .spa goes>
        (sample on the crystal, a person at the PC; then `menus` again while a collection runs from OMNIC itself)
  P1.8  py probe_ftir.py macfile <two saved macros that differ in one step>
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


# ---------------------------------------------------------------------------------------- OMNIC's windows ---

MF_GRAYED, MF_DISABLED, MF_CHECKED, MF_SEPARATOR, MF_BYPOSITION = 0x1, 0x2, 0x8, 0x800, 0x400
WM_COMMAND = 0x0111


def _user32():
    import ctypes
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetMenu.argtypes, u.GetMenu.restype = [w.HWND], w.HMENU
    u.GetSubMenu.argtypes, u.GetSubMenu.restype = [w.HMENU, ctypes.c_int], w.HMENU
    u.GetMenuItemCount.argtypes, u.GetMenuItemCount.restype = [w.HMENU], ctypes.c_int
    u.GetMenuStringW.argtypes = [w.HMENU, w.UINT, w.LPWSTR, ctypes.c_int, w.UINT]
    u.GetMenuState.argtypes, u.GetMenuState.restype = [w.HMENU, w.UINT, w.UINT], w.UINT
    u.GetMenuItemID.argtypes, u.GetMenuItemID.restype = [w.HMENU, ctypes.c_int], w.UINT
    u.PostMessageW.argtypes, u.PostMessageW.restype = [w.HWND, w.UINT, w.WPARAM, w.LPARAM], w.BOOL
    u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    return u


def _omnic_windows() -> list[dict]:
    """omnic32.exe's visible top-level windows: the main one (it has the menu bar) and any dialog it shows."""
    import ctypes
    from ctypes import wintypes as w
    u = _user32()
    pids = {p["pid"] for p in _running() if p["image"].lower() == "omnic32.exe"}
    found = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _):
        pid = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and u.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(512)
            u.GetWindowTextW(hwnd, buf, 512)
            found.append({"hwnd": int(hwnd), "pid": pid.value, "title": buf.value, "menu": bool(u.GetMenu(hwnd))})
        return True
    u.EnumWindows(each, 0)
    return found


def _main_window() -> int:
    mains = [x for x in _omnic_windows() if x["menu"]]
    if len(mains) != 1:
        raise RuntimeError(f"expected one OMNIC main window in this session, found {len(mains)}: is OMNIC open here?")
    return mains[0]["hwnd"]


def _label(text: str) -> str:
    return text.split("\t")[0].replace("&", "").strip()


def _walk(u, hmenu, path=()) -> list[dict]:
    """Every item of a menu, by position: path, label, id (commands) or items (popups), greyed, checked."""
    import ctypes
    items = []
    for i in range(u.GetMenuItemCount(hmenu)):
        state = u.GetMenuState(hmenu, i, MF_BYPOSITION)
        if state & MF_SEPARATOR:
            continue
        buf = ctypes.create_unicode_buffer(256)
        u.GetMenuStringW(hmenu, i, buf, 256, MF_BYPOSITION)
        label = _label(buf.value)
        it = {"path": "/".join(path + (label,)), "greyed": bool(state & (MF_GRAYED | MF_DISABLED)),
              "checked": bool(state & MF_CHECKED)}
        sub = u.GetSubMenu(hmenu, i)
        if sub:
            it["items"] = _walk(u, sub, path + (label,))
        else:
            it["id"] = u.GetMenuItemID(hmenu, i)
        items.append(it)
    return items


def _flat(items) -> list[dict]:
    out = []
    for it in items:
        out += _flat(it["items"]) if "items" in it else [it]
    return out


def cmd_menus(_args) -> None:
    """Note: MFC programs refresh an item's grey state when its menu opens, so a state read from outside may be old
    (P1.6 checks it during a collection)."""
    keep("where", _where)
    keep("windows", _omnic_windows)
    u = _user32()
    keep("menus", lambda: _walk(u, u.GetMenu(_main_window())))


def cmd_invoke(args) -> None:
    keep("where", _where)
    u = _user32()
    hwnd = _main_window()
    flat = _flat(_walk(u, u.GetMenu(hwnd)))
    want = args.path or args.label
    hits = [it for it in flat if (it["path"] == want if args.path else it["path"].split("/")[-1] == want)]
    if len(hits) != 1:
        OUT["matches"] = [it["path"] for it in hits]
        say(f"{len(hits)} menu items match {want!r}: {OUT['matches'] or 'none'} (give --path Top/Sub/Label)")
        return
    item = hits[0]
    OUT["item"] = item
    say(f"found {item['path']} (command id {item['id']}{', greyed' if item['greyed'] else ''}).")
    if input("Type invoke to send it to OMNIC: ").strip() != "invoke":
        OUT["answer"] = "not sent"
        return
    seen_files = _files(args.watch_dir)
    t0 = time.time()
    keep("post", lambda: {"sent": bool(u.PostMessageW(hwnd, WM_COMMAND, item["id"], 0)),
                          "last_error": __import__("ctypes").get_last_error()})
    _watch(u, hwnd, args, seen_files, t0)


def _files(folder) -> dict:
    if not folder:
        return {}
    return {str(p): p.stat().st_mtime for p in Path(folder).rglob("*") if p.is_file()}


def _watch(u, hwnd, args, seen_files, t0) -> None:
    """For --seconds: OMNIC's windows (dialogs, prompts) as they appear and go, the Collect menu's grey states, and
    new or changed files in --watch-dir. Ctrl+C ends it early."""
    events, last_win, last_menu = [], None, None
    try:
        while time.time() - t0 < args.seconds:
            t = round(time.time() - t0, 2)
            wins = sorted(x["title"] for x in _omnic_windows())
            if wins != last_win:
                events.append({"t": t, "windows": wins})
                say(f"{t:7.2f} s windows: {wins}")
                last_win = wins
            menu = {it["path"]: it["greyed"] for it in _flat(_walk(u, u.GetMenu(hwnd))) if it["path"].startswith("Collect")}
            if menu != last_menu:
                changed = {k: v for k, v in menu.items() if (last_menu or {}).get(k) != v}
                events.append({"t": t, "collect_menu_greyed": changed})
                if last_menu is not None:
                    say(f"{t:7.2f} s Collect menu: {changed}")
                last_menu = menu
            now = _files(args.watch_dir)
            new = {p: m for p, m in now.items() if seen_files.get(p) != m}
            if new:
                events.append({"t": t, "files": sorted(new)})
                say(f"{t:7.2f} s files: {sorted(new)}")
                seen_files.update(new)
            time.sleep(0.5)
    except KeyboardInterrupt:
        events.append({"t": round(time.time() - t0, 2), "ended": "Ctrl+C"})
    OUT["events"] = events


def cmd_macfile(args) -> None:
    """What a saved Macros\\Basic file is made of: can ftirt write one? Read only; runs anywhere."""
    import re
    for name in args.paths:
        def look(name=name):
            b = Path(name).read_bytes()
            text = None
            for enc in ("utf-8", "utf-16"):
                try:
                    text = b.decode(enc)
                    break
                except UnicodeDecodeError:
                    pass
            ratio = sum(c.isprintable() or c in "\r\n\t" for c in text) / max(1, len(text)) if text else 0
            return {"bytes": len(b), "text": text[:4000] if ratio > 0.95 else None,
                    "head_hex": b[:256].hex(" "),
                    "strings": [s.decode("latin-1") for s in re.findall(rb"[\x20-\x7e]{4,}", b)][:300]}
        keep(f"file {Path(name).name}", look)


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
    sub.add_parser("menus")
    v = sub.add_parser("invoke")
    v.add_argument("label", nargs="?", help="the menu item's label, e.g. \"ftirt probe\"")
    v.add_argument("--path", help="Top/Sub/Label, when a label is in more than one menu")
    v.add_argument("--seconds", type=float, default=60, help="how long to watch afterwards (default 60)")
    v.add_argument("--watch-dir", help="a folder to watch for new or changed files (e.g. where the .spa goes)")
    m = sub.add_parser("macfile")
    m.add_argument("paths", nargs="+")
    args = ap.parse_args()
    if args.cmd == "invoke" and not (args.label or args.path):
        ap.error("invoke: give the label or --path")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = Path.home() / "ftir_probe" / f"{stamp}_{args.cmd}"
    folder.mkdir(parents=True, exist_ok=True)
    OUT["probe"] = {"command": " ".join(sys.argv[1:]), "when": datetime.datetime.now().astimezone().isoformat(
        timespec="seconds")}
    try:
        {"session": cmd_session, "dde-read": cmd_dde_read, "dde-set": cmd_dde_set, "menus": cmd_menus,
         "invoke": cmd_invoke, "macfile": cmd_macfile}[args.cmd](args)
    except KeyboardInterrupt:
        OUT["interrupted"] = True
    finally:
        (folder / "result.json").write_text(json.dumps(OUT, indent=2, default=str), encoding="utf-8")
        zipped = shutil.make_archive(str(folder), "zip", folder)
        say(f"written: {folder / 'result.json'}\nsend back: {zipped}")


if __name__ == "__main__":
    main()
