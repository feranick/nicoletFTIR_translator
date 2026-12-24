"""api.py: one function per tool; the CLI and the MCP server are thin layers over these."""
from __future__ import annotations

import platform
import threading
import time

from lab_translator import goahead, reporting
from lab_translator import requests as R
from lab_translator.facility import current_user
from lab_translator.lock import InstrumentLock
from lab_translator.requests import RequestStore

from . import __version__, config, profile, studies as S

STORE = RequestStore(config.out_dir, tool="ftirt", version=__version__)


def _fac():
    from .facility import FAC
    return FAC


def _labt() -> str:
    from lab_translator import __version__ as v
    return v


def status() -> dict:
    prof = profile.load()
    return {"ftirt": __version__, "labt": _labt(), "python": platform.python_version(),
            "settings": config.settings(), "profile_reviewed": bool(prof.get("reviewed")),
            "facility": _fac().status()}


def study_format(kind: str | None = None) -> dict:
    fr = _fac().for_request({})                             # a facility user's: the account's limits & allowed kinds
    prof = fr["profile"]
    allowed = (fr.get("effective") or {}).get("kinds") if fr.get("mode") == "user" else None
    if allowed is not None:                                 # the admin's kinds are never a user's (facility.py)
        allowed = [k for k in allowed if k not in S.ADMIN_KINDS]
    go_ahead = [k for k in S.GO_AHEAD_KINDS if allowed is None or k in allowed]
    return {"format": S.describe(kind=kind, allowed_kinds=allowed), "limits": prof["limits"],
            "go_ahead_kinds": go_ahead, "status": status()}


def instrument() -> dict:
    from . import instrument as I
    try:
        st = I.connect().status()
    except Exception as ex:  # noqa: BLE001
        return {"ok": False, "errors": [str(ex)]}
    holder = InstrumentLock(config.lock_path()).holder()
    out = {"ok": True, "instrument": st, "busy_with": (holder or {}).get("request")}
    # the top level an operator reads (labt's template 2026.12.14.1, instront: a warning only under `instrument` went
    # unseen): status()'s own warnings, then OMNIC's dialogs; both also stay under `instrument`
    warnings = [str(w) for w in (st.get("warnings") or [])] if isinstance(st, dict) else []
    warnings += [f"OMNIC shows {d!r}: nothing that changes the FTIR runs until it is answered at the PC"
                 for d in ((st.get("dialogs") or []) if isinstance(st, dict) else [])]
    if warnings:
        out["warnings"] = warnings
    out["reporting"] = reporting.note(S.REPORTING)       # each value by itself (labt 2026.12.16.1)
    return out


def checked(studies, order=None) -> tuple[dict, list, dict]:
    """(validation, every error, the facility's view): the studies against the profile with this account's limits
    (a facility user's: the policy's, its refusals in the policy's words; single and admin: the profile's)."""
    fac = _fac()
    fr = fac.for_request(studies if isinstance(studies, dict) else {})
    v = S.validate(studies, fr["profile"], order)
    errors = (list(fr["errors"]) + [f"{n}: {e}" for n, es in fr["study_errors"].items() for e in es]
              + [e for r in v["studies"].values() for e in r["errors"]] + v["errors"])
    if fr["mode"] == "user" and errors:
        errors = fac.user_errors(errors, fr["user"], fr["profile"])
    return v, errors, fr


def validate_request(studies, order=None) -> dict:
    v, errors, fr = checked(studies, order)
    return {**v, "ok": not errors, "errors": errors, **({"access": fr["mode"]} if fr["mode"] != "single" else {})}


def _session_errors(fr: dict, v: dict) -> list:
    """Facility rules beyond the studies: an admin's requests wait while another account has a session; a session's
    requests end within it unless the account may run unsupervised."""
    if fr["mode"] == "single":
        return []
    from lab_translator import sessions
    from . import facility
    other = facility.other_session()
    if other and fr["mode"] == "admin":
        return [f"{other.get('display') or other.get('user')} has a session on the FTIR (until {other.get('until')}):"
                " end it from the admin page (ftirt admin) first, or wait for it to end"]
    s = sessions.active()
    if s is not None and not s.ended:
        why = s.check_request(float(v.get("minutes") or 0))
        if why:
            return [why]
    return []


def run_studies(studies, wait_s: float = 40, by: str = "chat", inline: bool = False, order=None) -> dict:
    """Validate, write the request folder, start its runner; return within wait_s with the progress so far. `order`:
    the studies' names in the order they run (else the order they came in)."""
    v, errors, fr = checked(studies, order)
    if errors:
        return {"ok": False, "started": False, "errors": errors, "validation": v}
    errors = _session_errors(fr, v)
    if errors:
        return {"ok": False, "started": False, "errors": errors}
    held = InstrumentLock(config.lock_path()).holder()
    if held:
        return {"ok": False, "started": False,
                "errors": [f"the FTIR is busy with request {held.get('request')}: wait, or cancel it"]}
    from lab_translator import sessions
    s = sessions.active()
    s = s if s is not None and not s.ended else None
    policy = _fac().policy_for_request() if fr["mode"] == "user" else None
    f = STORE.create(studies, v["order"], by, policy=policy, access=fr["mode"],
                     session={"id": s.id, "started_at": s.started, "user": s.user} if s else None,
                     extra={"mode": config.mode()})
    req_id = R.request(f)["id"]
    if s is not None:
        s.note_request(req_id)
    from . import runner
    if inline:          # tests: the runner in a thread of this process
        threading.Thread(target=runner.run, args=(f,), daemon=True).start()
        how = "in this process (inline)"
    else:
        how = runner.spawn(f)
    return {"ok": True, "started": True, "request": req_id, "runner": how, **study_status(req_id, wait_s=wait_s)}


def _answer_in(f) -> list:
    op = profile.load()["operator"]
    from .facility import session_window_open
    return [w for w in ("the session window at the PC" if session_window_open() else None,
                        f"ftirt confirm {R.request(f)['id']} yes|no (the command line, as this account: at the PC "
                        "or over SSH)",
                        "the chat (confirm, with the person's own answer)" if op.get("chat_answers") else None) if w]


def study_status(request: str, wait_s: float = 0) -> dict:
    """Results or progress; waits up to wait_s (<= 50) for the request to end or to ask its go-ahead."""
    f = STORE.find(request)
    if not f:
        return {"ok": False, "errors": [f"request {request!r} not found (jobs lists them)"]}
    end = time.monotonic() + min(float(wait_s or 0), 50)
    while True:
        st, q = R.state(f), goahead.pending(f)
        if st.get("state") in R.FINISHED or q or time.monotonic() >= end:
            break
        time.sleep(0.2)
    rq = R.request(f)
    out = {"ok": True, "request": rq["id"], **{k: st.get(k) for k in (
        "state", "stage", "study", "study_index", "studies", "error")}}
    if st.get("state") not in R.FINISHED and st.get("state") != "queued" and not R.runner_alive(f):
        out["warning"] = "the runner stopped answering (no heartbeat): it may have ended without writing its end"
    if q:
        out["awaiting_confirmation"] = {"question_id": q["id"], "question": q["text"], "answer_in": _answer_in(f)}
    if st.get("state") in R.FINISHED:
        out.update({k: st.get(k) for k in ("restored", "go_ahead", "stopped_from", "seconds")})
        out["results"] = {n: res for n in rq.get("order", []) if (res := R.result(f, n))}
    out["reporting"] = reporting.note(S.REPORTING)       # each value by itself (labt 2026.12.16.1)
    return out


def confirm(request: str, answer: str, question_id: str | None = None, by: str = "chat") -> dict:
    """The person's own answer to the go-ahead. From the chat only when the profile allows it (operator.chat_answers),
    and on a facility PC only for this account's own request."""
    f = STORE.find(request)
    if not f:
        return {"ok": False, "errors": [f"request {request!r} not found"]}
    if by == "chat":
        why = goahead.chat_refusal(bool(profile.load()["operator"].get("chat_answers")), R.request(f).get("user"),
                                   current_user(), config.facility_active())
        if why:
            return {"ok": False, "errors": [why]}
    return goahead.answer(f, question_id, answer, by)


def cancel(request: str, by: str = "chat") -> dict:
    """STOP: the runner stops at once (between and inside studies), puts the set-up back and keeps what is done."""
    f = STORE.find(request)
    if not f:
        return {"ok": False, "errors": [f"request {request!r} not found"]}
    if R.finished(f):
        return {"ok": True, "note": "the request had already ended", "state": R.state(f).get("state")}
    return {"ok": True, "stop": R.cancel(f, by)}


def _owned_request(request: str):
    """Request folder when it lives inside STORE.out_dir() and belongs to this account on a facility PC."""
    f = STORE.find(request)
    try:
        ours = f is not None and f.resolve().parent == STORE.out_dir().resolve()
    except OSError:
        ours = False
    if not ours:
        return None, {"ok": False, "errors": [f"request {request!r} not found (jobs lists them)"]}
    if config.facility_active() and str(R.request(f).get("user") or "").lower() != str(current_user() or "").lower():
        return None, {"ok": False, "errors": [f"request {request} is another account's: only your own requests' files"]}
    return f, None


def get_file(request: str, path: str) -> dict:
    """A file of a request's results, whole, as text: a plot page (.html, the plot_file a result names), a .csv or a
    .json, at most labt's OUTPUT_MAX_BYTES (512 KB); only from that request's own folder, and on a facility PC only
    this account's own request (labt 2026.12.17.3, as the template)."""
    f, err = _owned_request(request)
    if err:
        return err
    return R.read_output(f, path)


def references(query: str | None = None, library: str | None = None, limit: int = 20) -> dict:
    """Installed local ScienceScripts .h5 reference libraries, or a substring search across them (read only)."""
    from . import references as REF
    if query and str(query).strip():
        return REF.search_references(str(query), library=library or None, limit=limit)
    return REF.list_libraries()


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
    """Match a collected request study's .spa spectrum against installed local .h5 reference libraries (read only)."""
    f, err = _owned_request(request)
    if err:
        return err
    res = R.result(f, study) or {}
    spa_name = (res.get("files") or {}).get("spa")
    if not spa_name:
        return {"ok": False, "errors": [f"study {study!r} in request {request!r} has no .spa spectrum"]}
    spa_path = f / spa_name
    try:
        inside = spa_path.resolve().parent == f.resolve() and spa_path.is_file()
    except OSError:
        inside = False
    if not inside:
        return {"ok": False, "errors": [f"spectrum file {spa_name!r} not found in request {request!r}"]}
    from . import references as REF
    req_id = R.request(f).get("id", f.name)
    try:
        out = REF.match_spa(
            spa_path, name=study, libraries=libraries, peaks=peaks, range_cm1=range_cm1,
            tolerance_cm1=tolerance_cm1, exclusive=exclusive, mask_diamond=mask_diamond,
            atr_correction=atr_correction, rank_by=rank_by, top_n=top_n,
            plot_path=(f / study / "match.html") if write_plot else None,
            plot_rel=f"{study}/match.html" if write_plot else None,
            plot_meta={"request": req_id, "study": study},
        )
    except (OSError, ValueError, RuntimeError) as ex:
        return {"ok": False, "errors": [str(ex)]}
    if out.get("ok"):
        out["request"] = req_id
        out["study"] = study
        out["reporting"] = reporting.note(S.REFERENCES_REPORTING)
    return out


def match_file(
    path,
    libraries: list[str] | None = None,
    peaks: list[float] | None = None,
    range_cm1: list[float] | None = None,
    tolerance_cm1: float = 12.0,
    exclusive: bool = True,
    mask_diamond: bool = True,
    atr_correction: bool = False,
    rank_by: str = "auto",
    top_n: int = 10,
    plot_out=None,
) -> dict:
    """Match a standalone .spa file on disk against installed local .h5 reference libraries (CLI helper)."""
    from pathlib import Path
    from . import references as REF
    p = Path(path)
    if not p.is_file():
        return {"ok": False, "errors": [f"file not found: {p}"]}
    try:
        out = REF.match_spa(
            p, libraries=libraries, peaks=peaks, range_cm1=range_cm1,
            tolerance_cm1=tolerance_cm1, exclusive=exclusive, mask_diamond=mask_diamond,
            atr_correction=atr_correction, rank_by=rank_by, top_n=top_n,
            plot_path=Path(plot_out) if plot_out else None,
        )
    except (OSError, ValueError, RuntimeError) as ex:
        return {"ok": False, "errors": [str(ex)]}
    if out.get("ok"):
        out["reporting"] = reporting.note(S.REFERENCES_REPORTING)
    return out


def jobs(n: int = 10) -> dict:
    rows = []
    for f in STORE.recent(n):
        st, rq = R.state(f), R.request(f)
        rows.append({"request": rq.get("id"), "state": st.get("state"), "by": rq.get("by"), "user": rq.get("user"),
                     "studies": rq.get("order"), "created": rq.get("created")})
    return {"ok": True, "holder": InstrumentLock(config.lock_path()).holder(), "requests": rows}
