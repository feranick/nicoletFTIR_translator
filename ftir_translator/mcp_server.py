"""mcp_server.py: the MCP server: lets LLM-based tools run the FTIR's studies.

Tools: study_format, validate_studies, instrument, run_studies, study_status, confirm, cancel, jobs, get_file,
references, match_spectrum.

Run:  ftirt-mcp            (stdio: what a chat app starts, also over SSH)
      ftirt-mcp --http 8780 [--host 127.0.0.1]
A facility session (`ftirt session`) serves the same tools to paired chats (labt).
"""
from __future__ import annotations

import argparse
import functools
import inspect

from . import __version__, api

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError

# What the FTIR does, its kinds, and what the chat's LLM must never do on it (planning.md section 2).
INSTRUCTIONS = """ftirt collects infrared spectra on the FTIR (Thermo Nicolet iS5, OMNIC 9, an iD7 ATR accessory with a
diamond crystal): backgrounds and sample spectra, each read back from the file OMNIC writes.

Only these tools reach the instrument. Never use scripts, shell commands, UI automation, DDE or OMNIC's own files
yourself: they bypass ftirt's checks and the operator. If no tool does it, say so; do not look for a way.

Workflow: study_format once; instrument (report its warnings, and whether OMNIC is busy); write {name: study};
validate_studies and fix every error (each says the fix); run_studies with order (the names in the order they run:
the names may arrive sorted); study_status(request, wait_s=40) until it ends. A spectrum needs a current background:
put a background first unless the person says OMNIC has one.

The go-ahead: every collection waits for a person, who places or removes the sample: when study_status shows
awaiting_confirmation, show its question word for word and say where it can be answered (answer_in). Call confirm
only with the person's own answer, never your own, and only if answer_in lists the chat. A request with several
samples asks before each one. STOP: cancel, at once, whenever the person asks; never ask "are you sure" first. A
stopped collection is not kept (OMNIC keeps a partial spectrum only through its own Add button).
compacted in an answer: those lists are evenly spaced items of longer ones (shown of how many, the first and the last
among them), the full data in the request's results on the instrument PC: never present them as every value, nor
compute a result from them as if complete.

Reporting: each value by itself, as returned, under its own name and unit: no link between two values, no cause,
no "as expected" or "normal", no step in OMNIC that an answer does not give (every instrument and study_status answer
repeats this in `reporting`: follow it). An error or a refusal: ftirt's words, as returned; do not guess its cause.

Plot pages: a result's plot_file is an interactive page ftirt wrote of that spectrum (a readout of the nearest point,
zoom, marks with their differences, peaks above a threshold, the CSV of what is shown). When a result has one, offer
it; to show it, get_file(request, plot_file) and give the person the page exactly as returned (in the Claude app: an
artifact of that HTML). Do not draw a plot of these data of your own in its place, and never change the page: not a
number, a label or its script; the page checks its own data. A spectrum of more points than a page holds shows each
run of points' minimum and maximum (its meta says so and how many): say so if asked; every point is in the
spectrum's .csv on the instrument PC.

Results: each spectrum's result says what OMNIC's file holds (title, scans, resolution, format, range) and the
files written (.spa, .csv); when `reliable` is false, say why (unreliable_because) before using the spectrum, and
report every `warnings` entry to the person (a flat spectrum: nothing on the crystal?; a background with bands: the
crystal was not clean, so collect the background again before any spectrum).

Limits come from the profile a person reviewed; you cannot change them. On a shared facility PC (a session paired
through labt-client) the limits are this account's, set by the instrument's admin: a refusal says so and whom to
ask; never suggest a way around it.

The admin's kinds (diagnostics, alignment, bench) appear in study_format only for the instrument's admin; a user's
request for one is refused, whatever the policy. Run them only when the admin asks. diagnostics reads only (the bench
and the newest background's interferogram against OMNIC's acceptable range: report its verdict, and any range
warning). alignment is OMNIC's AutoTune (about 4 minutes, after a go-ahead: nothing on the crystal); report its stages
and that the next background shows the signal after it. A STOPPED alignment may leave the bench out of alignment:
say so; collections are then refused until a full alignment has run. bench sets gain and/or velocity, read back; say that the settings stay until
OMNIC is restarted. Laser verification is not available through ftirt.

Reference libraries (read only, offline): `references` lists or searches installed local ScienceScripts `.h5` libraries
(e.g. RRUFF IR minerals, Open Specy FT-IR polymers/organics); `match_spectrum(request, study)` compares a collected
`.spa` against them (peak F1 and full-curve HQI, masking the diamond ATR band 1900-2300 cm-1 by default) and writes an
overlay `match_plot_file` served by `get_file`. Candidates are similarity scores against the installed libraries only,
never a confirmed material identification: always report `libraries_searched`, scores and unexplained bands as returned."""

try:  # serverInfo.version: ftirt's own (labt 2026.12.18.1's template, duettat: it was "")
    server = _Server("ftirt", instructions=INSTRUCTIONS, version=__version__)
except TypeError:  # SDK 1.x: FastMCP takes no version; its low-level server does (else it gives mcp's own)
    server = _Server("ftirt", instructions=INSTRUCTIONS)
    server._mcp_server.version = __version__
USER_TOOLS = ("study_format", "validate_studies", "instrument", "run_studies", "study_status", "confirm", "cancel",
              "jobs", "get_file", "references", "match_spectrum")       # what a facility user's session serves (labt.sessions.MCPTools)


def _errors_said(fn):
    """A tool's failure with its text (SDK 2.x otherwise answers 'Error executing tool X' only)."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ToolError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ToolError(f"{fn.__name__} failed: {type(exc).__name__}: {exc}"[:2000]) from exc
    assert not inspect.iscoroutinefunction(fn)
    return wrapper


def tool(fn):
    return server.tool()(_errors_said(fn))


def _compacted(out: dict) -> dict:
    """Long lists cut to 30 evenly spaced items, said in `compacted` (labt's compact, 2026.12.12.5): the full data
    stays in the request's folder (each study's result.json) and in the CLI's answer at the PC. ftirt's results carry
    no spectrum (it is in the .spa and .csv files), so this guards against a list growing later."""
    from lab_translator import compact
    from . import studies
    f = api.STORE.find(out.get("request")) if isinstance(out, dict) and out.get("request") else None
    return compact.answer(out, full_in=str(f) if f else None, keep=studies.WHOLE_IN_CHAT, cut=studies.CUT_IN_CHAT)


def wait_cap(limit: float) -> float:
    """In a facility session a tool answers within labt's TOOL_WAIT_S (labt-client gives up after 70 s)."""
    from lab_translator import sessions
    return min(limit, sessions.TOOL_WAIT_S) if sessions.active() is not None else limit


@tool
def study_format(kind: str = "") -> dict:
    """The study format (the kinds, their keys and an example of each), this account's limits, which kinds need a
    person's go-ahead, and ftirt's status. Optional kind (e.g. 'spectrum' or 'background,spectrum') returns
    only those kinds. Read it first."""
    return api.study_format(kind=kind or None)


@tool
def validate_studies(studies: dict, order: list[str] | None = None) -> dict:
    """Static checks of {name: study}: {ok, studies: {name: {ok, kind, errors (each says the fix), estimate_s}},
    order, minutes, errors}. order: the names in the order they run (as run_studies')."""
    return api.validate_request(studies, order)


@tool
def instrument() -> dict:
    """The instrument now, read only: whether it can be reached, its state, and the request that holds it."""
    return api.instrument()


@tool
def run_studies(studies: dict, order: list[str] | None = None, wait_s: float = 40) -> dict:
    """Validate {name: study} and start the request in its own process; returns within wait_s (<= 45) with the
    request id and its progress (or awaiting_confirmation, or the refusal with every error). order: the names in the
    order they run; give it whenever the order matters (a background before a spectrum): the names may reach ftirt
    sorted alphabetically, and without order they run as they arrive."""
    return _compacted(api.run_studies(studies, wait_s=min(float(wait_s), wait_cap(45)), by="chat", order=order))


@tool
def study_status(request: str, wait_s: float = 40) -> dict:
    """Progress (state, stage, study i of n) or, once it ended, each study's result and what was put back.
    awaiting_confirmation when the go-ahead waits. Waits up to wait_s (<= 50) for a change."""
    return _compacted(api.study_status(request, wait_s=min(float(wait_s), wait_cap(50))))


@tool
def confirm(request: str, answer: str, question_id: str = "") -> dict:
    """The person's own answer (yes or no) to the go-ahead, only when awaiting_confirmation.answer_in lists the chat.
    Show the person the question word for word and call this only with the answer they gave: never answer for the
    person. In a facility session: this account's requests only."""
    return api.confirm(request, answer, question_id or None, by="chat")


@tool
def cancel(request: str) -> dict:
    """STOP a request: it stops at once, puts the set-up back and keeps what is done. No question first."""
    return api.cancel(request, by="the chat (cancel)")


@tool
def get_file(request: str, path: str) -> dict:
    """A file of a request's results, whole, as text: {text, path, kind, bytes}. A plot page (.html: the plot_file a
    result names), a .csv or a .json, at most 512 KB, only from that request's folder (path as the result gives it).
    Show a plot page to the person exactly as returned; never redraw it or change it."""
    return api.get_file(request, path)


@tool
def jobs() -> dict:
    """Recent requests (state, who, studies) and who holds the instrument."""
    return api.jobs()


@tool
def references(query: str = "", library: str = "", limit: int = 20) -> dict:
    """List installed local ScienceScripts .h5 FTIR reference libraries (when query is empty), or search them by
    compound/mineral name, ID, formula, or collection. Read only, offline."""
    return api.references(query=query or None, library=library or None, limit=limit)


@tool
def match_spectrum(
    request: str,
    study: str,
    libraries: list[str] | None = None,
    peaks: list[float] | None = None,
    range_cm1: list[float] | None = None,
    tolerance_cm1: float = 12.0,
    exclusive: bool = True,
    mask_diamond: bool = True,
    atr_correction: bool = False,
    rank_by: str = "auto",
    top_n: int = 10,
    write_plot: bool = True,
) -> dict:
    """Match a collected study's .spa spectrum against installed local .h5 reference libraries (peak F1 + full-curve
    HQI) and write an interactive overlay match.html (`match_plot_file`, served by get_file). Read only, offline;
    candidates are similarity scores against installed libraries only, not confirmed identifications."""
    return _compacted(api.match_spectrum(
        request, study, libraries=libraries, peaks=peaks, range_cm1=range_cm1,
        tolerance_cm1=tolerance_cm1, exclusive=exclusive, mask_diamond=mask_diamond,
        atr_correction=atr_correction, rank_by=rank_by, top_n=top_n, write_plot=write_plot,
    ))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="ftirt-mcp")
    ap.add_argument("--http", type=int, help="serve Streamable HTTP on this port instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)
    from .runner import LIFE
    LIFE.watch_exit()                           # the setup's request to end
    if a.http:
        server.settings.host, server.settings.port = a.host, a.http
        server.run(transport="streamable-http")
    else:
        LIFE.watch_parents()                    # over SSH: end with the connection that started it
        server.run()


if __name__ == "__main__":
    main()
