"""dde.py: a DDE client on Windows' DDEML, through ctypes: what ftirt uses to talk to OMNIC (planning.md 1.4).

The same calls as `tools/dde_check.ps1`'s C#, which passed at the instrument (P1.3-P1.13, 2026-12-11), and its
lessons:
  - one conversation kept open for many requests (a conversation per request crashed the client after 40-50 s);
  - requests and pokes carry CF_TEXT in the system's ANSI code page; an execute string goes in the client's own
    character set, here Unicode (DdeInitializeW): Windows converts it for OMNIC (ANSI bytes arrived garbled and OMNIC
    refused the command);
  - DDE does not cross Windows sessions: this works only in OMNIC's desktop session (not over SSH).
A DDEML instance belongs to the thread that made it: make and use a Client in one thread.
"""
from __future__ import annotations

import ctypes
import sys

CF_TEXT = 1
XTYP_REQUEST, XTYP_POKE, XTYP_EXECUTE = 0x20B0, 0x4090, 0x4050
APPCMD_CLIENTONLY = 0x10
CP_WINUNICODE = 1200
ERRORS = ("ADVACKTIMEOUT", "BUSY", "DATAACKTIMEOUT", "DLL_NOT_INITIALIZED", "DLL_USAGE", "EXECACKTIMEOUT",
          "INVALIDPARAMETER", "LOW_MEMORY", "MEMORY_ERROR", "NOTPROCESSED", "NO_CONV_ESTABLISHED", "POKEACKTIMEOUT",
          "POSTMSG_FAILED", "REENTRANCY", "SERVER_DIED", "SYS_ERROR", "UNADVACKTIMEOUT", "UNFOUND_QUEUE_ID")


class DDEError(RuntimeError):
    """A DDE call failed; .code is DDEML's error name (NO_CONV_ESTABLISHED, NOTPROCESSED...)."""

    def __init__(self, what: str, code: str):
        super().__init__(f"{what}: DDE error {code}")
        self.code = code


_USER32 = None


def _user32():
    global _USER32
    if _USER32 is not None:
        return _USER32
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32")
    P = ctypes.c_void_p
    sig = {
        "DdeInitializeW": ([ctypes.POINTER(w.DWORD), P, w.DWORD, w.DWORD], w.UINT),
        "DdeCreateStringHandleW": ([w.DWORD, w.LPCWSTR, ctypes.c_int], P),
        "DdeFreeStringHandle": ([w.DWORD, P], w.BOOL),
        "DdeConnect": ([w.DWORD, P, P, P], P),
        "DdeDisconnect": ([P], w.BOOL),
        "DdeClientTransaction": ([P, w.DWORD, P, P, w.UINT, w.UINT, w.DWORD, ctypes.POINTER(w.DWORD)], P),
        "DdeGetData": ([P, P, w.DWORD, w.DWORD], w.DWORD),
        "DdeFreeDataHandle": ([P], w.BOOL),
        "DdeGetLastError": ([w.DWORD], w.UINT),
        "DdeUninitialize": ([w.DWORD], w.BOOL),
    }
    for name, (args, res) in sig.items():
        fn = getattr(u, name)
        fn.argtypes, fn.restype = args, res
    _USER32 = u
    return u


CALLBACK = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t) \
    if sys.platform == "win32" else None


class Client:
    """One DDE conversation with a server's topic (OMNIC, Spectra), kept open until close()."""

    def __init__(self, service: str = "OMNIC", topic: str = "Spectra", timeout_ms: int = 5000):
        if sys.platform != "win32":
            raise DDEError("DDE is Windows only", "NOT_WINDOWS")
        from ctypes import wintypes as w
        self.u = _user32()
        self.timeout_ms = timeout_ms
        self._cb = CALLBACK(lambda *a: None)        # DDEML calls it for a client's own events; kept referenced
        self._id = w.DWORD(0)
        if self.u.DdeInitializeW(ctypes.byref(self._id), self._cb, APPCMD_CLIENTONLY, 0) != 0:
            raise DDEError("DdeInitialize", "DLL_USAGE")
        self._hsz: dict[str, int] = {}
        self.conv = self.u.DdeConnect(self._id, self._h(service), self._h(topic), None)
        if not self.conv:
            err = self._err()
            self._free()
            raise DDEError(f"no conversation with {service} | {topic}", err)

    def _h(self, s: str):
        if s not in self._hsz:
            self._hsz[s] = self.u.DdeCreateStringHandleW(self._id, s, CP_WINUNICODE)
        return self._hsz[s]

    def _err(self) -> str:
        e = self.u.DdeGetLastError(self._id)
        return ERRORS[e - 0x4000] if 0x4000 <= e <= 0x4011 else f"0x{e:04X}"

    def request(self, item: str) -> str:
        """An item's value (CF_TEXT), as the server writes it."""
        from ctypes import wintypes as w
        res = w.DWORD(0)
        h = self.u.DdeClientTransaction(None, 0, self.conv, self._h(item), CF_TEXT, XTYP_REQUEST, self.timeout_ms,
                                        ctypes.byref(res))
        if not h:
            raise DDEError(f"request {item!r}", self._err())
        try:
            n = self.u.DdeGetData(h, None, 0, 0)
            buf = ctypes.create_string_buffer(n)
            self.u.DdeGetData(h, buf, n, 0)
        finally:
            self.u.DdeFreeDataHandle(h)
        return buf.raw.split(b"\0", 1)[0].decode("mbcs", "replace").strip()

    def poke(self, item: str, value: str) -> None:
        from ctypes import wintypes as w
        data = str(value).encode("mbcs") + b"\0"
        res = w.DWORD(0)
        h = self.u.DdeClientTransaction(data, len(data), self.conv, self._h(item), CF_TEXT, XTYP_POKE,
                                        self.timeout_ms, ctypes.byref(res))
        if not h:
            raise DDEError(f"poke {item!r}", self._err())

    def execute(self, command: str, timeout_ms: int = 10000) -> None:
        """A command string (e.g. '[StopCollect]'), in Unicode: Windows converts it for an ANSI server."""
        from ctypes import wintypes as w
        data = (command + "\0").encode("utf-16-le")
        res = w.DWORD(0)
        h = self.u.DdeClientTransaction(data, len(data), self.conv, None, 0, XTYP_EXECUTE, timeout_ms,
                                        ctypes.byref(res))
        if not h:
            raise DDEError(f"execute {command!r}", self._err())

    def _free(self) -> None:
        for h in self._hsz.values():
            self.u.DdeFreeStringHandle(self._id, h)
        self._hsz.clear()
        self.u.DdeUninitialize(self._id)

    def close(self) -> None:
        if getattr(self, "conv", None):
            self.u.DdeDisconnect(self.conv)
            self.conv = None
            self._free()
