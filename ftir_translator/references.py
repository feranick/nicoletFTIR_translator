"""references.py: offline FTIR reference-library search and spectral matching on ScienceScripts .h5 libraries.

Reads consolidated HDF5 libraries built by ScienceScripts (https://github.com/feranick/ScienceScripts):
  - RRUFF infrared (`rruff-ir-library`: /spectra/<id> with x, y datasets and `peaks` attribute)
  - Open Specy / ROD / COD group libraries (/spectra/<id> with `peaks`, optional `intensities`, optional `x`, `y`)
  - Flat peaks-only libraries (`peaks_all`, `offsets`, optional `inten_all`, parallel string metadata columns)

Everything runs locally with numpy + lazy h5py (no scipy, no network calls, never imported at ftirt-mcp start).
Matching combines two stages:
  1. One-to-one peak matching (recall and exclusive F1 over observable reference bands inside the active window,
     masking the iD7 diamond ATR artifact 1900-2300 cm-1 and the noisy edge below 650 cm-1 by default).
  2. Full-curve Hit Quality Index (Pearson correlation + 1st-derivative correlation over the overlap region, with
     optional ATR 1/nu intensity correction) when the library stores x/y curves.

Results report similarity scores against installed libraries only — never a confirmed material identification.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np

from . import checks, config

DEFAULT_TOLERANCE_CM1 = 12.0
DEFAULT_FLOOR_FRAC = 0.05
DEFAULT_MIN_PROMINENCE = 0.04
DEFAULT_MIN_SEP_CM1 = 8.0
DEFAULT_MAX_PEAKS = 40
HQI_EXHAUSTIVE_MAX = 1500      # libraries with <= this many curve entries get full HQI across every entry
HQI_SHORTLIST = 150            # larger libraries shortlist by peak score first, then compute HQI on top candidates
HQI_STEP_CM1 = 2.0
PLOT_OVERLAY_MAX = 3           # top matched references overlaid on match.html beside the measured spectrum

_CACHE: dict[str, tuple[tuple[int, int], dict]] = {}    # resolved path -> ((size, mtime_ns), loaded library dict)


def _h5py():
    try:
        import h5py
    except ImportError as ex:
        raise RuntimeError("h5py is required to read .h5 reference libraries (pip install h5py)") from ex
    return h5py


def _decode(val) -> str:
    if val is None:
        return ""
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8").rstrip("\x00").strip()
        except UnicodeDecodeError:
            return val.decode("latin1").rstrip("\x00").strip()
    if isinstance(val, np.ndarray):
        if val.ndim == 0:
            return _decode(val.item())
        return _decode(val.tolist())
    if isinstance(val, (list, tuple)):
        return _decode(val[0]) if val else ""
    return str(val).rstrip("\x00").strip()


def _entry_readable(grp, names=("peaks",)) -> bool:
    for nm in names:
        if nm not in grp:
            continue
        try:
            _ = grp[nm][:1]
        except (OSError, ValueError, KeyError):
            return False
    return True


def _flat_is_flat(f) -> bool:
    if "peaks_all" in f and "offsets" in f:
        return True
    return _decode(f.attrs.get("schema", "")).lower() == "flat"


def _flat_string_col(f, name: str, count: int) -> list[str] | None:
    if name not in f:
        return None
    raw = f[name][:]
    out = [_decode(v) for v in raw]
    return out if len(out) == count else None


def sniff_schema(path: Path) -> str | None:
    """Return 'flat' | 'rruff' | 'library' | None for an HDF5 file."""
    h5py = _h5py()
    try:
        with h5py.File(path, "r") as f:
            if _flat_is_flat(f):
                return "flat"
            if "spectra" not in f:
                return None
            fmt = _decode(f.attrs.get("Format", f.attrs.get("format", ""))).lower()
            if "rruff" in fmt:
                return "rruff"
            sp = f["spectra"]
            for nm in list(sp.keys())[:8]:
                g = sp[nm]
                if "peaks" in g:
                    return "library"
                if "peaks" in g.attrs and "x" in g:
                    return "rruff"
            return "library"
    except (OSError, ValueError, KeyError):
        return None


def discover_files(paths=None) -> list[Path]:
    """All existing .h5 / .hdf5 library files found in `paths` (default: config.library_paths()).

    When searching the default paths (shared all-users folder + account home), duplicate filenames already found in
    an earlier folder are skipped so a library copied into the shared folder (e.g. by `ftirt admin init`) is not
    loaded twice."""
    using_defaults = paths is None and not os.environ.get("FTIRT_LIBRARIES", "").strip()
    raw = list(paths) if paths is not None else config.library_paths()
    found: list[Path] = []
    seen: set[str] = set()
    seen_names: set[str] = set()
    for item in raw:
        p = Path(item).expanduser()
        cands: list[Path] = []
        try:
            if p.is_file() and p.suffix.lower() in (".h5", ".hdf5"):
                cands = [p]
            elif p.is_dir():
                cands = sorted(c for c in p.iterdir() if c.is_file() and c.suffix.lower() in (".h5", ".hdf5"))
        except OSError:
            continue
        for c in cands:
            try:
                key = str(c.resolve())
            except OSError:
                key = str(c)
            if key in seen:
                continue
            if using_defaults and c.name.lower() in seen_names:
                continue
            seen.add(key)
            seen_names.add(c.name.lower())
            found.append(c)
    return found


def load_library(path) -> dict:
    """Load one ScienceScripts .h5 library (flat, RRUFF, or group schema), cached by (path, size, mtime_ns)."""
    p = Path(path)
    st = p.stat()
    try:
        ckey = str(p.resolve())
    except OSError:
        ckey = str(p)
    stamp = (st.st_size, st.st_mtime_ns)
    hit = _CACHE.get(ckey)
    if hit is not None and hit[0] == stamp:
        return hit[1]

    h5py = _h5py()
    entries: list[dict] = []
    damaged = 0
    has_curves = False
    has_intensities = False

    with h5py.File(p, "r") as f:
        if _flat_is_flat(f):
            schema = "flat"
            file_source = _decode(f.attrs.get("source", f.attrs.get("Source", ""))) or "Library"
            technique = _decode(f.attrs.get("technique", ""))
            lic = _decode(f.attrs.get("license", ""))
            peaks_all = np.asarray(f["peaks_all"][:], dtype=float)
            inten_all = np.asarray(f["inten_all"][:], dtype=float) if "inten_all" in f else None
            offs = np.asarray(f["offsets"][:], dtype=np.int64)
            n = max(0, int(offs.size) - 1)
            groups = _flat_string_col(f, "group", n)
            names = _flat_string_col(f, "name", n)
            forms = _flat_string_col(f, "formula", n)
            ids = _flat_string_col(f, "id", n)
            urls = _flat_string_col(f, "url", n)
            has_intensities = inten_all is not None and inten_all.size > 0
            for i in range(n):
                lo, hi = int(offs[i]), int(offs[i + 1])
                ident = (ids[i] if ids else str(i)) or str(i)
                pk = peaks_all[lo:hi]
                it = inten_all[lo:hi] if inten_all is not None else None
                entries.append({
                    "group": (groups[i] if groups else "") or ident,
                    "name": (names[i] if names else "") or ident,
                    "id": ident,
                    "source": file_source,
                    "formula": forms[i] if forms else "",
                    "collection": "",
                    "url": urls[i] if urls else "",
                    "peaks": pk,
                    "intensities": it,
                    "has_curve": False,
                    "lib_file": p.name,
                    "lib_path": str(p),
                })
        elif "spectra" in f:
            fmt = _decode(f.attrs.get("Format", f.attrs.get("format", "")))
            schema = "rruff" if "rruff" in fmt.lower() else "library"
            default_src = "RRUFF" if schema == "rruff" else "Library"
            file_source = _decode(f.attrs.get("source", "")) or default_src
            technique = _decode(f.attrs.get("technique", "")) or ("ftir" if schema == "rruff" else "")
            lic = _decode(f.attrs.get("license", ""))
            sp = f["spectra"]
            for gname in sp:
                g = sp[gname]
                if not _entry_readable(g, ("peaks", "intensities")):
                    damaged += 1
                    continue
                a = g.attrs
                try:
                    if "peaks" in g:
                        pk = np.asarray(g["peaks"][:], dtype=float)
                    elif "peaks" in a:
                        pk = np.atleast_1d(np.asarray(a["peaks"], dtype=float))
                    else:
                        pk = np.empty(0, dtype=float)
                    if "intensities" in g:
                        it = np.asarray(g["intensities"][:], dtype=float)
                    elif "intensities" in a:
                        it = np.atleast_1d(np.asarray(a["intensities"], dtype=float))
                    else:
                        it = None
                except (OSError, ValueError, KeyError):
                    damaged += 1
                    continue
                if pk.size:
                    good = np.isfinite(pk)
                    if it is not None and it.size == pk.size:
                        good = good & np.isfinite(it)
                        it = it[good]
                    else:
                        it = None
                    pk = pk[good]
                else:
                    it = None
                if it is not None and it.size > 0:
                    has_intensities = True
                curve = "x" in g and "y" in g
                if curve:
                    has_curves = True
                source = _decode(a.get("source", "")) or file_source
                sid = (_decode(a.get("rruff_id", "")) or _decode(a.get("rod_id", ""))
                       or _decode(a.get("cod_id", "")) or gname)
                entries.append({
                    "group": gname,
                    "name": _decode(a.get("name", gname)) or gname,
                    "id": sid,
                    "source": source,
                    "formula": _decode(a.get("formula", "")),
                    "collection": _decode(a.get("collection", "")) or _decode(a.get("quality", "")),
                    "url": _decode(a.get("url", "")),
                    "peaks": pk,
                    "intensities": it,
                    "has_curve": curve,
                    "lib_file": p.name,
                    "lib_path": str(p),
                })
        else:
            raise ValueError(f"{p.name} is not a ScienceScripts reference library (no /spectra group or flat index)")

    lib = {
        "file": p.name,
        "path": str(p),
        "schema": schema,
        "source": file_source,
        "technique": technique,
        "license": lic,
        "count": len(entries),
        "has_curves": has_curves,
        "has_intensities": has_intensities,
        "damaged": damaged,
        "entries": entries,
    }
    _CACHE[ckey] = (stamp, lib)
    return lib


def _library_matches_filter(lib_path: Path, lib: dict, wanted: list[str]) -> bool:
    hay = f"{lib_path.name} {lib_path.stem} {lib.get('source', '')} {lib.get('schema', '')}".lower()
    return any(w.strip().lower() in hay for w in wanted if str(w).strip())


def load_libraries(paths=None, names: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """Load discovered libraries, optionally filtered by `names` (filename, stem, or source substrings)."""
    files = discover_files(paths)
    libs: list[dict] = []
    errors: list[str] = []
    for p in files:
        try:
            lib = load_library(p)
        except PermissionError as ex:
            hint = (f" (copy the file into {p.parent} rather than moving it, or as Administrator run: "
                    f'icacls "{p}" /reset)') if os.name == "nt" else ""
            errors.append(f"{p.name}: permission denied{hint} ({ex})")
            continue
        except Exception as ex:  # noqa: BLE001 - one bad file must not hide good libraries
            errors.append(f"{p.name}: {ex}")
            continue
        if names and not _library_matches_filter(p, lib, names):
            continue
        libs.append(lib)
    return libs, errors


def _lib_summary(lib: dict) -> dict:
    out = {
        "file": lib["file"],
        "source": lib["source"],
        "count": lib["count"],
        "schema": lib["schema"],
        "has_curves": lib["has_curves"],
        "has_intensities": lib["has_intensities"],
    }
    if lib.get("technique"):
        out["technique"] = lib["technique"]
    if lib.get("license"):
        out["license"] = lib["license"]
    if lib.get("damaged"):
        out["damaged_skipped"] = lib["damaged"]
    return out


def list_libraries(paths=None) -> dict:
    """Summary of all discovered local .h5 reference libraries."""
    dirs = [str(p) for p in (paths if paths is not None else config.library_paths())]
    try:
        _h5py()
    except RuntimeError as ex:
        return {"ok": False, "library_dirs": dirs, "libraries": [], "errors": [str(ex)]}
    libs, errors = load_libraries(paths=paths)
    return {
        "ok": True,
        "library_dirs": dirs,
        "libraries": [_lib_summary(lib) for lib in libs],
        "total_spectra": sum(lib["count"] for lib in libs),
        **({"errors": errors} if errors else {}),
    }


def search_references(query: str, library: str | None = None, limit: int = 20, paths=None) -> dict:
    """Substring search across installed local .h5 libraries by name, ID, formula, collection, or source."""
    q = str(query or "").strip().lower()
    if not q:
        return list_libraries(paths=paths)
    limit = max(1, min(int(limit or 20), 100))
    names = [library] if library else None
    libs, errors = load_libraries(paths=paths, names=names)
    hits: list[dict] = []
    total_matches = 0
    for lib in libs:
        for e in lib["entries"]:
            hay = f"{e['name']} {e['id']} {e['formula']} {e['collection']} {e['source']}".lower()
            if q not in hay:
                continue
            total_matches += 1
            if len(hits) < limit:
                pk = e["peaks"]
                hits.append({
                    "name": e["name"],
                    "id": e["id"],
                    "source": e["source"],
                    "library": e["lib_file"],
                    **({"formula": e["formula"]} if e["formula"] else {}),
                    **({"collection": e["collection"]} if e["collection"] else {}),
                    **({"url": e["url"]} if e["url"] else {}),
                    "n_peaks": int(pk.size),
                    "peaks_cm1": [round(float(v), 1) for v in pk[:15]],
                })
    return {
        "ok": True,
        "query": query,
        "libraries_searched": [_lib_summary(lib) for lib in libs],
        "total_matches": total_matches,
        "matches": hits,
        **({"errors": errors} if errors else {}),
    }


# ------------------------------------------------------------------ spectral helpers (pure numpy)

def _sorted_finite(x, y) -> tuple[np.ndarray, np.ndarray]:
    xa = np.asarray(x, dtype=float).ravel()
    ya = np.asarray(y, dtype=float).ravel()
    n = min(xa.size, ya.size)
    xa, ya = xa[:n], ya[:n]
    good = np.isfinite(xa) & np.isfinite(ya)
    xa, ya = xa[good], ya[good]
    if xa.size > 1 and (xa[0] > xa[-1] or np.any(np.diff(xa) < 0)):
        order = np.argsort(xa, kind="stable")
        xa, ya = xa[order], ya[order]
    return xa, ya


def _ref_as_absorbance(y: np.ndarray) -> np.ndarray:
    """Convert unambiguous %Transmittance reference curves (e.g. a few RRUFF IR entries with 0..100 %T baseline)
    to absorbance so correlation and overlay match upward-pointing absorbance bands."""
    if y.size < 5:
        return y
    p05, med, p95 = np.percentile(y, [5.0, 50.0, 95.0])
    # Conservative: real IR absorbance rarely exceeds 10; %T sits near 50-100 with downward bands.
    if float(np.min(y)) >= -5.0 and p95 > 20.0 and (med - p05) > 2.0 * max(p95 - med, 1e-6):
        top = max(100.0, float(p95))
        return -np.log10(np.clip(y / top, 1e-3, 1.0))
    return y


def _active_mask(x: np.ndarray, range_cm1: tuple[float, float] | None, mask_diamond: bool) -> np.ndarray:
    lo, hi = range_cm1 if range_cm1 is not None else checks.WINDOW
    m = (x >= lo) & (x <= hi)
    if mask_diamond:
        m = m & ~((x >= checks.DIAMOND[0]) & (x <= checks.DIAMOND[1]))
    return m


def _boxcar(y: np.ndarray, width: int) -> np.ndarray:
    if width <= 1 or y.size < width:
        return y
    if width % 2 == 0:
        width += 1
    pad = width // 2
    yp = np.pad(y, pad, mode="edge")
    cs = np.concatenate(([0.0], np.cumsum(yp)))
    return (cs[width:] - cs[:-width]) / float(width)


def _side_minima(y: np.ndarray) -> np.ndarray:
    """For each i, minimum of y between i and the nearest strictly higher index L < i (O(N) monotonic stack)."""
    n = y.size
    out = np.empty(n, dtype=float)
    stack: list[tuple[float, float]] = []
    for i in range(n):
        v = float(y[i])
        cur_min = v
        while stack and stack[-1][0] <= v:
            _, prev_min = stack.pop()
            if prev_min < cur_min:
                cur_min = prev_min
        out[i] = cur_min
        stack.append((v, cur_min))
    return out


def detect_peaks(x, y, max_peaks: int = DEFAULT_MAX_PEAKS, min_prominence: float = DEFAULT_MIN_PROMINENCE,
                 min_sep_cm1: float = DEFAULT_MIN_SEP_CM1, range_cm1: tuple[float, float] | None = None,
                 mask_diamond: bool = True) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Detect prominent absorbance bands in pure numpy using exact O(N) topological prominence.

    Returns (positions_cm1, relative_heights, prominences), sorted ascending by wavenumber.
    """
    xa, ya = _sorted_finite(x, y)
    if xa.size < 5:
        empty = np.empty(0, dtype=float)
        return empty, empty, empty

    mask = _active_mask(xa, range_cm1, mask_diamond)
    if int(np.sum(mask)) < 5:
        empty = np.empty(0, dtype=float)
        return empty, empty, empty

    # Normalize on the active window only so artifacts outside it (e.g. diamond band) do not compress scale.
    y_active = ya[mask]
    lo_y, hi_y = float(np.min(y_active)), float(np.max(y_active))
    rng = hi_y - lo_y
    if rng <= 0:
        empty = np.empty(0, dtype=float)
        return empty, empty, empty

    # Estimate raw baseline noise from unsmoothed second differences so weak/noisy samples do not flood with noise peaks.
    d2 = np.diff((y_active - lo_y) / rng, n=2) if y_active.size >= 5 else np.empty(0, dtype=float)
    noise_sigma = (float(np.median(np.abs(d2))) / (0.6745 * np.sqrt(6.0))) if d2.size else 0.0
    eff_prom = max(float(min_prominence), 4.0 * noise_sigma)

    # Light smoothing suppresses single-sample noise without shifting real IR bands (FWHM >= 8 cm-1).
    dx = float(np.median(np.diff(xa))) if xa.size > 1 else 1.0
    if dx > 0 and dx < 0.5:
        ys = _boxcar(ya, max(3, int(round(2.0 / dx)) | 1))
    elif dx > 0 and dx <= 2.5 and ya.size >= 5:
        ys = np.convolve(np.pad(ya, 1, mode="edge"), np.array([0.25, 0.5, 0.25]), mode="valid")
    else:
        ys = ya

    yn = np.clip((ys - lo_y) / rng, 0.0, 1.5)
    # Local maxima (including flat plateaus: pick the plateau midpoint).
    cands: list[int] = []
    n = yn.size
    i = 1
    while i < n - 1:
        if yn[i] > yn[i - 1]:
            j = i
            while j + 1 < n - 1 and yn[j + 1] == yn[i]:
                j += 1
            if yn[j] > yn[j + 1]:
                mid = (i + j) // 2
                if mask[mid]:
                    cands.append(mid)
            i = j + 1
        else:
            i += 1
    if not cands:
        empty = np.empty(0, dtype=float)
        return empty, empty, empty

    # Compute exact left/right prominence minima in O(N) on the active-window-clipped signal.
    y_prom = np.where(mask, yn, 0.0)
    lmin = _side_minima(y_prom)
    rmin = _side_minima(y_prom[::-1])[::-1]

    cand_arr = np.asarray(cands, dtype=np.int64)
    proms = y_prom[cand_arr] - np.maximum(lmin[cand_arr], rmin[cand_arr])
    keep = proms >= eff_prom
    if not np.any(keep):
        empty = np.empty(0, dtype=float)
        return empty, empty, empty

    cand_arr = cand_arr[keep]
    proms = proms[keep]
    order = np.argsort(proms)[::-1]
    chosen: list[int] = []
    chosen_prom: list[float] = []
    sep = max(0.0, float(min_sep_cm1))
    for k in order:
        idx = int(cand_arr[k])
        xv = float(xa[idx])
        if all(abs(xv - float(xa[c])) >= sep for c in chosen):
            chosen.append(idx)
            chosen_prom.append(float(proms[k]))
            if len(chosen) >= max_peaks:
                break

    if not chosen:
        empty = np.empty(0, dtype=float)
        return empty, empty, empty

    pos = np.asarray([xa[c] for c in chosen], dtype=float)
    hts = np.asarray([min(1.0, max(0.0, (ya[c] - lo_y) / rng)) for c in chosen], dtype=float)
    prs = np.asarray(chosen_prom, dtype=float)
    srt = np.argsort(pos)
    return pos[srt], hts[srt], prs[srt]


# ------------------------------------------------------------------ Stage 1: one-to-one peak matching

def match_peaks(ref_peaks, ref_intensities, exp_peaks, tolerance_cm1: float = DEFAULT_TOLERANCE_CM1,
                range_cm1: tuple[float, float] | None = None, mask_diamond: bool = True,
                floor_frac: float = DEFAULT_FLOOR_FRAC) -> dict:
    """One-to-one closest-pair peak match (recall + exclusive precision/F1 over observable reference bands)."""
    ref = np.asarray(ref_peaks if ref_peaks is not None else [], dtype=float).ravel()
    exp = np.asarray(exp_peaks if exp_peaks is not None else [], dtype=float).ravel()
    tol = max(0.0, float(tolerance_cm1))
    if exp.size == 0 or ref.size == 0:
        return {
            "peak_f1": 0.0, "recall": 0.0, "precision": 0.0,
            "matched": 0, "query_count": int(exp.size), "considered_ref": 0, "unexplained_ref": 0,
            "mean_delta_cm1": tol, "matched_pairs": [], "have_intensities": False,
        }

    inten = None
    if ref_intensities is not None:
        arr = np.asarray(ref_intensities, dtype=float).ravel()
        if arr.size == ref.size and arr.size > 0 and np.any(np.isfinite(arr)):
            inten = arr
    have_int = inten is not None
    floor = float(np.nanmax(inten)) * float(floor_frac) if have_int else -np.inf

    # Observable reference bands: inside the measured window (excluding diamond if masked) and above floor.
    obs_mask = _active_mask(ref, range_cm1, mask_diamond) if range_cm1 is not None else np.ones(ref.size, dtype=bool)
    if have_int:
        obs_mask = obs_mask & np.isfinite(inten) & (inten >= floor)
    obs_idx = np.flatnonzero(obs_mask)

    # One-to-one greedy closest-pair assignment across ALL reference bands (for recall) and observable ones (precision).
    # First assign against observable reference bands so exclusive precision counts exact one-to-one coverage, then
    # allow any remaining unmatched query peaks to match weaker/out-of-floor reference bands if within tolerance.
    pairs: list[tuple[float, int, int, bool]] = []
    obs_set = set(int(j) for j in obs_idx)
    for i in range(exp.size):
        diffs = np.abs(ref - exp[i])
        near = np.flatnonzero(diffs <= tol)
        for j in near:
            j_int = int(j)
            pairs.append((float(diffs[j_int]), i, j_int, j_int in obs_set))
    pairs.sort(key=lambda t: (0 if t[3] else 1, t[0]))

    used_e: set[int] = set()
    used_r: set[int] = set()
    matched_pairs: list[dict] = []
    obs_explained = 0
    delta_sum = 0.0
    for d, i, j, is_obs in pairs:
        if i in used_e or j in used_r:
            continue
        used_e.add(i)
        used_r.add(j)
        delta_sum += d
        if is_obs:
            obs_explained += 1
        matched_pairs.append({
            "measured_cm1": round(float(exp[i]), 1),
            "ref_cm1": round(float(ref[j]), 1),
            "delta_cm1": round(float(exp[i] - ref[j]), 1),
        })
    matched_pairs.sort(key=lambda p: p["measured_cm1"])

    matched = len(used_e)
    unmatched = int(exp.size) - matched
    mean_delta = (delta_sum + unmatched * tol) / float(exp.size)
    recall = matched / float(exp.size)
    considered = int(obs_idx.size)
    precision = (obs_explained / float(considered)) if considered > 0 else 0.0
    f1 = (2.0 * recall * precision / (recall + precision)) if (recall + precision) > 0 else 0.0
    return {
        "peak_f1": round(f1 * 100.0, 2),
        "recall": round(recall * 100.0, 2),
        "precision": round(precision * 100.0, 2),
        "matched": matched,
        "query_count": int(exp.size),
        "considered_ref": considered,
        "unexplained_ref": max(0, considered - obs_explained),
        "mean_delta_cm1": round(mean_delta, 2),
        "matched_pairs": matched_pairs,
        "have_intensities": have_int,
    }


# ------------------------------------------------------------------ Stage 2: full-curve HQI

def _pearson_pct(a: np.ndarray, b: np.ndarray) -> float:
    ac = a - float(np.mean(a))
    bc = b - float(np.mean(b))
    den = float(np.linalg.norm(ac) * np.linalg.norm(bc))
    if den <= 0.0 or not np.isfinite(den):
        return 0.0
    r = float(np.dot(ac, bc)) / den
    return round(max(0.0, min(1.0, r)) * 100.0, 2)


def hqi_scores(x_meas: np.ndarray, y_meas: np.ndarray, x_ref: np.ndarray, y_ref: np.ndarray,
               range_cm1: tuple[float, float] | None = None, mask_diamond: bool = True,
               atr_correction: bool = False, step_cm1: float = HQI_STEP_CM1) -> tuple[float, float, list[float]] | None:
    """Full-curve Hit Quality Index: (pearson_hqi_pct, first_deriv_hqi_pct, [lo, hi]) over the overlapping window."""
    xm, ym = _sorted_finite(x_meas, y_meas)
    xr, yr = _sorted_finite(x_ref, y_ref)
    if xm.size < 10 or xr.size < 10:
        return None
    yr = _ref_as_absorbance(yr)

    lo = max(float(xm[0]), float(xr[0]))
    hi = min(float(xm[-1]), float(xr[-1]))
    if range_cm1 is not None:
        lo = max(lo, float(range_cm1[0]))
        hi = min(hi, float(range_cm1[1]))
    if hi - lo < 50.0:
        return None

    grid = np.arange(lo, hi + 0.5 * step_cm1, step_cm1, dtype=float)
    keep = _active_mask(grid, (lo, hi), mask_diamond)
    if int(np.sum(keep)) < 20:
        return None

    gm = np.interp(grid, xm, ym)
    gr = np.interp(grid, xr, yr)
    if atr_correction:
        # ATR penetration depth dp ~ 1/nu makes low-wavenumber bands stronger than transmission; multiply by nu.
        gm = gm * (grid / 1000.0)

    hqi = _pearson_pct(gm[keep], gr[keep])
    # First derivative reduces sensitivity to sloping baselines; smooth gently first to suppress noise amplification.
    dm = np.gradient(_boxcar(gm, 5), step_cm1)
    dr = np.gradient(_boxcar(gr, 5), step_cm1)
    hqi_deriv = _pearson_pct(dm[keep], dr[keep])
    return hqi, hqi_deriv, [round(lo, 1), round(hi, 1)]


def read_curve(entry: dict) -> tuple[np.ndarray, np.ndarray] | None:
    """Lazily read (x, y) for one reference entry (sorted ascending, absorbance). Returns None if peaks-only."""
    if not entry.get("has_curve"):
        return None
    h5py = _h5py()
    try:
        with h5py.File(entry["lib_path"], "r") as f:
            g = f["spectra"][entry["group"]]
            x, y = _sorted_finite(g["x"][:], g["y"][:])
            if x.size < 2:
                return None
            return x, _ref_as_absorbance(y)
    except (OSError, ValueError, KeyError):
        return None


def _synthesize_stick_curve(peaks: np.ndarray, intensities: np.ndarray | None,
                            lo: float, hi: float) -> tuple[np.ndarray, np.ndarray]:
    """Synthetic Gaussian profile from stored peak positions for overlaying peaks-only (--flat) libraries."""
    pk = np.asarray(peaks, dtype=float)
    pk = pk[(pk >= lo) & (pk <= hi)]
    grid = np.linspace(lo, hi, 1200)
    if pk.size == 0:
        return grid, np.zeros_like(grid)
    if intensities is not None and len(intensities) == len(peaks):
        it = np.asarray(intensities, dtype=float)[(np.asarray(peaks, dtype=float) >= lo)
                                                  & (np.asarray(peaks, dtype=float) <= hi)]
        mx = float(np.nanmax(it)) if it.size and np.any(np.isfinite(it)) else 1.0
        wts = np.where(np.isfinite(it), it / (mx or 1.0), 1.0)
    else:
        wts = np.ones(pk.size, dtype=float)
    y = np.zeros_like(grid)
    sigma = 10.0
    for c, w in zip(pk, wts):
        y += float(w) * np.exp(-0.5 * ((grid - float(c)) / sigma) ** 2)
    return grid, y


# ------------------------------------------------------------------ main matching entry point

def _normalize_range(range_cm1) -> tuple[float, float]:
    if range_cm1 is None:
        return checks.WINDOW
    if not isinstance(range_cm1, (list, tuple)) or len(range_cm1) != 2:
        raise ValueError("range_cm1 must be [low_cm1, high_cm1]")
    a, b = float(range_cm1[0]), float(range_cm1[1])
    if not (np.isfinite(a) and np.isfinite(b)) or a == b:
        raise ValueError("range_cm1 must have two distinct finite numbers")
    return (min(a, b), max(a, b))


def match_spectrum_arrays(
    x,
    y,
    final_format: str | None = None,
    *,
    name: str = "spectrum",
    libraries: list[str] | None = None,
    peaks: list[float] | None = None,
    range_cm1=None,
    tolerance_cm1: float = DEFAULT_TOLERANCE_CM1,
    exclusive: bool = True,
    mask_diamond: bool = True,
    atr_correction: bool = False,
    rank_by: str = "auto",
    top_n: int = 10,
    paths=None,
) -> tuple[dict, list[tuple[str, np.ndarray, np.ndarray]]]:
    """Match a measured FTIR spectrum against all discovered local .h5 reference libraries.

    Returns (result_dict, overlay_curves) where overlay_curves is [(label, x_ref, y_ref), ...] for match.html.
    """
    if rank_by not in ("auto", "hqi", "peak_f1", "recall"):
        raise ValueError("rank_by must be one of 'auto', 'hqi', 'peak_f1', 'recall'")
    tol = float(tolerance_cm1)
    if not np.isfinite(tol) or tol <= 0:
        raise ValueError("tolerance_cm1 must be a positive number")
    top_n = max(1, min(int(top_n or 10), 50))
    win = _normalize_range(range_cm1)

    libs, lib_errors = load_libraries(paths=paths, names=libraries)
    if not libs:
        dirs = [str(p) for p in (paths if paths is not None else config.library_paths())]
        msg = (f"no matching .h5 reference libraries found in {', '.join(dirs)}"
               + (f" for filter {libraries!r}" if libraries else "")
               + ": place ScienceScripts .h5 libraries (e.g. rruff_ir_library.h5, openspecy_ftir.h5) there "
                 "or set FTIRT_LIBRARIES")
        if lib_errors:
            msg += f" (errors: {'; '.join(lib_errors)})"
        return {"ok": False, "errors": [msg], "library_dirs": dirs}, []

    xa, ya_raw = _sorted_finite(x, y)
    ya = checks.absorbance(ya_raw, final_format)

    explicit_peaks = peaks is not None and len(peaks) > 0
    if explicit_peaks:
        q_peaks = np.sort(np.asarray([float(p) for p in peaks], dtype=float))
        if not np.all(np.isfinite(q_peaks)):
            raise ValueError("peaks must contain finite wavenumbers")
        q_hts = np.ones_like(q_peaks)
        q_proms = np.ones_like(q_peaks)
    else:
        q_peaks, q_hts, q_proms = detect_peaks(xa, ya, range_cm1=win, mask_diamond=mask_diamond)

    # Effective measured range intersected with requested window.
    if xa.size >= 2:
        eff_win = (max(win[0], float(xa[0])), min(win[1], float(xa[-1])))
        if eff_win[0] >= eff_win[1]:
            eff_win = win
    else:
        eff_win = win

    all_entries = [e for lib in libs for e in lib["entries"]]
    curve_entries = sum(1 for e in all_entries if e["has_curve"])
    can_hqi = (not explicit_peaks) and xa.size >= 20 and curve_entries > 0
    exhaustive_hqi = can_hqi and curve_entries <= HQI_EXHAUSTIVE_MAX

    # Stage 1: peak matching across every entry in memory.
    stage1: list[tuple[dict, dict]] = []
    for e in all_entries:
        pm = match_peaks(e["peaks"], e["intensities"], q_peaks, tolerance_cm1=tol,
                         range_cm1=eff_win, mask_diamond=mask_diamond)
        if pm["matched"] > 0 or (exhaustive_hqi and e["has_curve"]):
            stage1.append((e, pm))

    # Pre-sort Stage 1 to choose HQI shortlist when libraries are huge.
    stage1.sort(key=lambda t: (
        -(t[1]["peak_f1"] if exclusive else t[1]["recall"]),
        -t[1]["recall"],
        t[1]["mean_delta_cm1"],
        t[0]["name"],
    ))

    # Stage 2: full-curve HQI (exhaustive for small libraries <= 1500 curves; top HQI_SHORTLIST otherwise).
    hqi_map: dict[int, tuple[float, float, list[float]]] = {}
    if can_hqi:
        targets = stage1 if exhaustive_hqi else stage1[:HQI_SHORTLIST]
        # Group by lib_path so each HDF5 file is opened once instead of once per candidate.
        by_file: dict[str, list[tuple[int, dict]]] = {}
        for idx, (e, _) in enumerate(targets):
            if e["has_curve"]:
                by_file.setdefault(e["lib_path"], []).append((idx, e))
        h5py = _h5py()
        for lib_path, items in by_file.items():
            try:
                with h5py.File(lib_path, "r") as f:
                    sp = f["spectra"]
                    for idx, e in items:
                        try:
                            g = sp[e["group"]]
                            sc = hqi_scores(xa, ya, g["x"][:], g["y"][:], range_cm1=eff_win,
                                            mask_diamond=mask_diamond, atr_correction=atr_correction)
                            if sc is not None:
                                hqi_map[idx] = sc
                        except (OSError, ValueError, KeyError):
                            continue
            except OSError:
                continue

    # Decide ranking criterion.
    all_have_hqi = bool(can_hqi and all(lib["has_curves"] for lib in libs))
    eff_rank = rank_by
    if eff_rank == "auto":
        if all_have_hqi and hqi_map:
            eff_rank = "hqi"
        else:
            eff_rank = "peak_f1" if exclusive else "recall"

    ranked: list[tuple[tuple, dict, dict, tuple[float, float, list[float]] | None]] = []
    for idx, (e, pm) in enumerate(stage1):
        hqi_t = hqi_map.get(idx)
        hqi_val = hqi_t[0] if hqi_t is not None else -1.0
        if pm["matched"] == 0 and hqi_val <= 0.0:
            continue
        if eff_rank == "hqi":
            key = (-hqi_val, -(hqi_t[1] if hqi_t else -1.0), -pm["peak_f1"], pm["mean_delta_cm1"], e["name"])
        elif eff_rank == "recall":
            key = (-pm["recall"], -hqi_val, pm["mean_delta_cm1"], e["name"])
        else:
            key = (-pm["peak_f1"], -pm["recall"], -hqi_val, pm["mean_delta_cm1"], e["name"])
        ranked.append((key, e, pm, hqi_t))

    ranked.sort(key=lambda t: t[0])

    # Build top_n output records and load overlay curves for top PLOT_OVERLAY_MAX candidates.
    candidates: list[dict] = []
    overlays: list[tuple[str, np.ndarray, np.ndarray]] = []
    for _, e, pm, hqi_t in ranked[:top_n]:
        rec: dict = {
            "name": e["name"],
            "id": e["id"],
            "source": e["source"],
            "library": e["lib_file"],
            **({"formula": e["formula"]} if e["formula"] else {}),
            **({"collection": e["collection"]} if e["collection"] else {}),
            **({"url": e["url"]} if e["url"] else {}),
            "peak_f1": pm["peak_f1"],
            "recall": pm["recall"],
            "precision": pm["precision"],
            "matched_peaks": pm["matched"],
            "query_peaks": pm["query_count"],
            "unexplained_ref_peaks": pm["unexplained_ref"],
            "mean_delta_cm1": pm["mean_delta_cm1"],
            "matched_pairs": pm["matched_pairs"],
        }
        if hqi_t is not None:
            rec["hqi"] = hqi_t[0]
            rec["hqi_deriv"] = hqi_t[1]
            rec["overlap_cm1"] = hqi_t[2]
        candidates.append(rec)

        if len(overlays) < PLOT_OVERLAY_MAX and xa.size >= 2:
            label = f"{e['source']}: {e['name']}" + (f" ({e['id']})" if e["id"] else "")
            if hqi_t is not None:
                label += f" [HQI {hqi_t[0]:.0f}%]"
            else:
                label += f" [F1 {pm['peak_f1']:.0f}%]"
            curve = read_curve(e)
            if curve is not None:
                overlays.append((label, curve[0], curve[1]))
            elif e["peaks"].size > 0:
                sx, sy = _synthesize_stick_curve(e["peaks"], e["intensities"], eff_win[0], eff_win[1])
                overlays.append((label + " (peaks)", sx, sy))

    result: dict = {
        "ok": True,
        "spectrum": name,
        "libraries_searched": [_lib_summary(lib) for lib in libs],
        "total_references_searched": len(all_entries),
        "candidates_scored": len(ranked),
        "parameters": {
            "range_cm1": [round(eff_win[0], 1), round(eff_win[1], 1)],
            "diamond_masked": bool(mask_diamond),
            "tolerance_cm1": tol,
            "exclusive": bool(exclusive),
            "atr_correction": bool(atr_correction),
            "rank_by": eff_rank,
            "peaks_source": "user" if explicit_peaks else "auto",
        },
        "measured_peaks_cm1": [round(float(v), 1) for v in q_peaks],
        "candidates": candidates,
        **({"warnings": [f"library load skipped: {'; '.join(lib_errors)}"]} if lib_errors else {}),
    }
    return result, overlays


def _normalize_on_window(x: np.ndarray, y: np.ndarray, win: tuple[float, float],
                         mask_diamond: bool) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = _sorted_finite(x, y)
    m = (xs >= win[0]) & (xs <= win[1])
    if int(np.sum(m)) < 2:
        return xs, ys
    xs, ys = xs[m], ys[m]
    am = _active_mask(xs, win, mask_diamond)
    ref_y = ys[am] if int(np.sum(am)) >= 2 else ys
    lo, hi = float(np.min(ref_y)), float(np.max(ref_y))
    rng = hi - lo
    yn = (ys - lo) / rng if rng > 0 else np.zeros_like(ys)
    return xs, yn


def write_match_plot(out_path: Path, title: str, x_meas, y_meas, final_format: str | None,
                     overlays: list[tuple[str, np.ndarray, np.ndarray]], result: dict,
                     extra_meta: dict | None = None, tool: str = "") -> Path:
    """Write an interactive multi-series plot page overlaying the measured spectrum and top reference candidates."""
    from lab_translator import plotpage
    from . import instrument

    p = result["parameters"]
    win = (float(p["range_cm1"][0]), float(p["range_cm1"][1]))
    mask_d = bool(p["diamond_masked"])
    xm, ym = _sorted_finite(x_meas, checks.absorbance(y_meas, final_format))
    if p.get("atr_correction"):
        ym = ym * (xm / 1000.0)
    xm, ym = _normalize_on_window(xm, ym, win, mask_d)
    # Keep FTIR descending wavenumber order (high -> low) consistent with ftirt's spectrum plot pages.
    xs_m, ys_m, _ = instrument.plot_series(xm[::-1], ym[::-1], max_points=2000)
    series = [{"name": title, "x": xs_m, "y": ys_m}]

    for label, xr, yr in overlays:
        xr_n, yr_n = _normalize_on_window(xr, yr, win, mask_d)
        if xr_n.size < 2:
            continue
        xs_r, ys_r, _ = instrument.plot_series(xr_n[::-1], yr_n[::-1], max_points=2000)
        series.append({"name": label, "x": xs_r, "y": ys_r})

    libs_txt = ", ".join(f"{l['file']} ({l['count']})" for l in result["libraries_searched"])
    meta = {
        "instrument": "Thermo Nicolet iS5 FTIR",
        "libraries": libs_txt,
        "range (cm-1)": f"{win[0]:g}-{win[1]:g}" + (" (1900-2300 diamond masked)" if mask_d else ""),
        "rank_by": p["rank_by"],
        "tolerance (cm-1)": p["tolerance_cm1"],
        "atr_correction": p["atr_correction"],
        "written": time.strftime("%Y-%m-%d %H:%M:%S"),
        **(extra_meta or {}),
    }
    return plotpage.write(
        out_path,
        f"{title} — reference match",
        "normalized absorbance",
        "cm-1",
        series,
        meta,
        y_label="absorbance",
        tool=tool,
    )


def match_spa(
    spa_path: Path,
    *,
    name: str | None = None,
    libraries: list[str] | None = None,
    peaks: list[float] | None = None,
    range_cm1=None,
    tolerance_cm1: float = DEFAULT_TOLERANCE_CM1,
    exclusive: bool = True,
    mask_diamond: bool = True,
    atr_correction: bool = False,
    rank_by: str = "auto",
    top_n: int = 10,
    plot_path: Path | None = None,
    plot_rel: str | None = None,
    plot_meta: dict | None = None,
    paths=None,
) -> dict:
    """Read a .spa file, match it against installed local .h5 libraries, and optionally write match.html."""
    from . import __version__, spa

    h = spa.read(spa_path)
    title = h.get("title") or name or Path(spa_path).stem
    res, overlays = match_spectrum_arrays(
        h["x"], h["y"], h.get("final_format"),
        name=title, libraries=libraries, peaks=peaks, range_cm1=range_cm1,
        tolerance_cm1=tolerance_cm1, exclusive=exclusive, mask_diamond=mask_diamond,
        atr_correction=atr_correction, rank_by=rank_by, top_n=top_n, paths=paths,
    )
    if not res.get("ok"):
        return res
    res["file"] = {k: h[k] for k in ("title", "points", "x_first", "x_last", "resolution", "final_format")
                   if h.get(k) is not None}
    if plot_path is not None and overlays:
        try:
            write_match_plot(plot_path, title, h["x"], h["y"], h.get("final_format"),
                             overlays, res, extra_meta=plot_meta, tool="ftirt " + __version__)
            res["match_plot_file"] = plot_rel or str(plot_path)
        except (OSError, ValueError, TypeError) as ex:
            res["plot_error"] = f"the match plot page was not written: {ex}"
    return res
