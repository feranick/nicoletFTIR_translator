"""Offline ScienceScripts .h5 reference library discovery, search, peak F1 + HQI matching, and overlay plots."""
from __future__ import annotations

import json
import os
from pathlib import Path

import h5py
import numpy as np
import pytest

from lab_translator import plotpage

from conftest import until
from test_requests import answer_each, ended

from ftir_translator import api, cli, config, references as REF, spa


def _synth_curve(x: np.ndarray, bands: list[tuple[float, float, float]], noise_seed: int | None = None) -> np.ndarray:
    y = np.zeros_like(x, dtype=float)
    for center, height, width in bands:
        y += height * np.exp(-((x - center) / width) ** 2)
    if noise_seed is not None:
        y += np.random.default_rng(noise_seed).normal(0, 1e-3, x.size)
    return y


def _make_rruff_h5(path: Path) -> Path:
    """Create a small RRUFF-schema IR library (peaks in group attrs, x/y curves, including a descending-x and a %T entry)."""
    x = np.linspace(400.0, 4000.0, 1801, dtype=np.float32)
    with h5py.File(path, "w") as f:
        f.attrs["Format"] = "rruff-ir-library"
        f.attrs["Version"] = 1
        sp = f.create_group("spectra")

        # 1. Quartz-like mineral (strong 1085, 795, 778, 695 cm-1)
        y_q = _synth_curve(x, [(1085, 0.85, 25), (795, 0.45, 14), (695, 0.30, 12)]).astype(np.float32)
        g = sp.create_group("Quartz__R040031")
        g.create_dataset("x", data=x, compression="gzip")
        g.create_dataset("y", data=y_q, compression="gzip")
        g.attrs["name"] = "Quartz"
        g.attrs["rruff_id"] = "R040031"
        g.attrs["url"] = "https://rruff.info/R040031"
        g.attrs["quality"] = "RAW"
        g.attrs["peaks"] = np.array([695.0, 795.0, 1085.0], dtype=np.float32)

        # 2. Calcite-like mineral stored in DESCENDING x and %Transmittance (downward bands at 1420, 875, 712 cm-1)
        y_c_abs = _synth_curve(x, [(1420, 0.90, 28), (875, 0.55, 12), (712, 0.35, 10)])
        y_c_t = (100.0 * 10.0 ** (-y_c_abs)).astype(np.float32)
        g2 = sp.create_group("Calcite__R040070")
        g2.create_dataset("x", data=x[::-1], compression="gzip")
        g2.create_dataset("y", data=y_c_t[::-1], compression="gzip")
        g2.attrs["name"] = "Calcite"
        g2.attrs["rruff_id"] = "R040070"
        g2.attrs["quality"] = "RAW"
        g2.attrs["peaks"] = np.array([712.0, 875.0, 1420.0], dtype=np.float32)

        # 3. Busy distracting mineral containing Quartz's peaks PLUS many extra strong bands
        y_busy = _synth_curve(x, [(695, 0.3, 12), (795, 0.4, 14), (1085, 0.5, 20),
                                  (1350, 0.8, 18), (1550, 0.7, 20), (1680, 0.85, 16),
                                  (2850, 0.6, 20), (3400, 0.9, 45)]).astype(np.float32)
        g3 = sp.create_group("BusyMineral__R999999")
        g3.create_dataset("x", data=x, compression="gzip")
        g3.create_dataset("y", data=y_busy, compression="gzip")
        g3.attrs["name"] = "BusyMineral"
        g3.attrs["rruff_id"] = "R999999"
        g3.attrs["peaks"] = np.array([695.0, 795.0, 1085.0, 1350.0, 1550.0, 1680.0, 2850.0, 3400.0], dtype=np.float32)

        f.attrs["Count"] = 3
    return path


def _make_openspecy_group_h5(path: Path) -> Path:
    """Create a small OpenSpecy-schema group library (peaks + intensities datasets + x/y curves)."""
    x = np.linspace(400.0, 4000.0, 1801, dtype=np.float32)
    with h5py.File(path, "w") as f:
        f.attrs["source"] = "OpenSpecy"
        f.attrs["technique"] = "ftir"
        f.attrs["license"] = "CC-BY-4.0"
        sp = f.create_group("spectra")

        # PET-like polymer matching SimPort's synthetic bands (2917, 2849, 1730, 1465, 1170 cm-1)
        pet_bands = [(2917, 0.30, 15), (2849, 0.20, 12), (1730, 0.50, 10), (1465, 0.15, 8), (1170, 0.35, 20)]
        y_pet = _synth_curve(x, pet_bands).astype(np.float32)
        g = sp.create_group("pet_001")
        g.create_dataset("x", data=x, compression="gzip")
        g.create_dataset("y", data=y_pet, compression="gzip")
        # Include one weak 2% noise peak (under 5% floor_frac) to verify intensities dataset is loaded and applied!
        g.create_dataset("peaks", data=np.array([900.0, 1170.0, 1465.0, 1730.0, 2849.0, 2917.0], dtype=np.float32))
        g.create_dataset("intensities", data=np.array([2.0, 70.0, 30.0, 100.0, 40.0, 60.0], dtype=np.float32))
        g.attrs["name"] = "Polyethylene terephthalate (PET)"
        g.attrs["rruff_id"] = "OS-PET-1"
        g.attrs["collection"] = "FLOPP"
        g.attrs["source"] = "OpenSpecy"
        g.attrs["url"] = "https://openspecy.org"

        # Polystyrene-like polymer (distinct bands: 3026, 2923, 1601, 1493, 1452, 756, 698 cm-1)
        ps_bands = [(3026, 0.35, 12), (2923, 0.40, 15), (1601, 0.25, 10), (1493, 0.45, 10),
                    (1452, 0.50, 10), (756, 0.65, 14), (698, 0.90, 14)]
        y_ps = _synth_curve(x, ps_bands).astype(np.float32)
        g2 = sp.create_group("ps_001")
        g2.create_dataset("x", data=x, compression="gzip")
        g2.create_dataset("y", data=y_ps, compression="gzip")
        g2.create_dataset("peaks", data=np.array([698.0, 756.0, 1452.0, 1493.0, 1601.0, 2923.0, 3026.0], dtype=np.float32))
        g2.create_dataset("intensities", data=np.array([100.0, 72.0, 56.0, 50.0, 28.0, 44.0, 39.0], dtype=np.float32))
        g2.attrs["name"] = "Polystyrene (PS)"
        g2.attrs["rruff_id"] = "OS-PS-1"
        g2.attrs["collection"] = "FLOPP"
        g2.attrs["source"] = "OpenSpecy"
    return path


def _make_flat_h5(path: Path) -> Path:
    """Create a flat peaks-only ScienceScripts library (peaks_all, inten_all, offsets, string columns)."""
    with h5py.File(path, "w") as f:
        f.attrs["schema"] = "flat"
        f.attrs["source"] = "CustomFlat"
        f.attrs["license"] = "CC0"
        f.create_dataset("peaks_all", data=np.array([720.0, 1463.0, 2848.0, 2916.0, 1085.0, 795.0], dtype=np.float32))
        f.create_dataset("inten_all", data=np.array([45.0, 60.0, 85.0, 100.0, 100.0, 55.0], dtype=np.float32))
        f.create_dataset("offsets", data=np.array([0, 4, 6], dtype=np.uint32))
        f.create_dataset("name", data=np.array([b"Polyethylene (HDPE)", b"Silica gel"], dtype="S24"))
        f.create_dataset("id", data=np.array([b"FLAT-1", b"FLAT-2"], dtype="S8"))
        f.create_dataset("formula", data=np.array([b"(C2H4)n", b"SiO2"], dtype="S8"))
    return path


@pytest.fixture()
def libs_dir(tmp_path, monkeypatch):
    d = tmp_path / "libraries"
    d.mkdir()
    _make_rruff_h5(d / "rruff_ir_library.h5")
    _make_openspecy_group_h5(d / "openspecy_ftir.h5")
    monkeypatch.setenv("FTIRT_LIBRARIES", str(d))
    REF._CACHE.clear()
    return d


def test_list_and_search_libraries_all_three_schemas(libs_dir):
    _make_flat_h5(libs_dir / "custom_flat.h5")
    listed = api.references()
    assert listed["ok"] and listed["total_spectra"] == 7
    schemas = {lib["file"]: lib["schema"] for lib in listed["libraries"]}
    assert schemas == {"rruff_ir_library.h5": "rruff", "openspecy_ftir.h5": "library", "custom_flat.h5": "flat"}
    by_file = {lib["file"]: lib for lib in listed["libraries"]}
    assert by_file["openspecy_ftir.h5"]["has_intensities"] is True
    assert by_file["openspecy_ftir.h5"]["license"] == "CC-BY-4.0"
    assert by_file["custom_flat.h5"]["has_curves"] is False and by_file["custom_flat.h5"]["has_intensities"] is True

    # Search across all libraries and filtered to one library
    q = api.references(query="polyethylene")
    assert q["ok"] and q["total_matches"] == 2
    names = {m["name"] for m in q["matches"]}
    assert "Polyethylene terephthalate (PET)" in names and "Polyethylene (HDPE)" in names

    q2 = api.references(query="quartz", library="rruff")
    assert q2["ok"] and q2["total_matches"] == 1 and q2["matches"][0]["id"] == "R040031"


def test_detect_peaks_masks_diamond_and_handles_descending_and_transmittance():
    x = np.linspace(4000.0, 400.0, 14935)                     # dense descending Nicolet-like axis (~0.24 cm-1)
    # Real bands at 1085, 795, 695 + strong diamond artifact at 2150 + low-edge noise at 500
    a = _synth_curve(x, [(1085, 0.8, 22), (795, 0.45, 14), (695, 0.30, 12),
                         (2150, 0.95, 30), (500, 0.90, 15)], noise_seed=42)
    pos, _, _ = REF.detect_peaks(x, a, mask_diamond=True)
    assert len(pos) == 3
    assert all(abs(p - e) < 4.0 for p, e in zip(pos, [695.0, 795.0, 1085.0]))

    # With diamond unmasked, 2150 cm-1 appears
    pos_all, _, _ = REF.detect_peaks(x, a, mask_diamond=False)
    assert any(abs(p - 2150.0) < 5.0 for p in pos_all)


def test_one_to_one_peak_matching_and_exclusive_f1():
    # Two measured peaks near a single reference peak must NOT both match that one reference peak.
    pm = REF.match_peaks([1726.0], [100.0], [1720.0, 1732.0], tolerance_cm1=12.0, range_cm1=(650.0, 4000.0))
    assert pm["matched"] == 1 and pm["recall"] == 50.0

    # Weak reference peak below 5% floor_frac is ignored by exclusive precision when intensities are present.
    pm2 = REF.match_peaks([900.0, 1170.0, 1730.0], [2.0, 70.0, 100.0], [1170.0, 1730.0],
                          tolerance_cm1=12.0, range_cm1=(650.0, 4000.0), floor_frac=0.05)
    assert pm2["considered_ref"] == 2 and pm2["unexplained_ref"] == 0 and pm2["peak_f1"] == 100.0

    # Extra strong reference peaks lower exclusive F1 even at 100% recall.
    pm_clean = REF.match_peaks([695.0, 795.0, 1085.0], None, [695.0, 795.0, 1085.0],
                               tolerance_cm1=12.0, range_cm1=(650.0, 4000.0))
    pm_busy = REF.match_peaks([695.0, 795.0, 1085.0, 1350.0, 1550.0, 1680.0, 2850.0, 3400.0], None,
                              [695.0, 795.0, 1085.0], tolerance_cm1=12.0, range_cm1=(650.0, 4000.0))
    assert pm_clean["recall"] == pm_busy["recall"] == 100.0
    assert pm_clean["peak_f1"] > pm_busy["peak_f1"] and pm_busy["unexplained_ref"] == 5


def test_match_spectrum_end_to_end_with_overlay_plot_and_transmittance(chat_answers, libs_dir):
    # Collect a background + both Absorbance and %Transmittance spectra via the simulated FTIR (PET-like bands).
    r = api.run_studies({
        "bkg": {"kind": "background"},
        "pet_abs": {"kind": "spectrum", "title": "PET abs", "format": "absorbance"},
        "pet_t": {"kind": "spectrum", "title": "PET %T", "format": "transmittance"},
    }, order=["bkg", "pet_abs", "pet_t"], wait_s=0, inline=True)
    answer_each(r["request"], ["yes", "yes", "yes"])
    st = until(ended(r["request"]))
    assert st["state"] == "finished", st

    for study in ("pet_abs", "pet_t"):
        out = api.match_spectrum(r["request"], study)
        assert out["ok"] and out["candidates"], out
        top = out["candidates"][0]
        assert top["name"] == "Polyethylene terephthalate (PET)" and top["hqi"] > 95.0 and top["peak_f1"] == 100.0
        assert top["unexplained_ref_peaks"] == 0              # 2% noise peak ignored via intensities dataset
        assert "not a confirmed material identification" in out["reporting"]
        assert out["match_plot_file"] == f"{study}/match.html"
        g = api.get_file(r["request"], out["match_plot_file"])
        assert g["ok"] and g["kind"] == "html" and g["bytes"] <= 512 * 1024
        f = api.STORE.find(r["request"])
        assert plotpage.problems(f / out["match_plot_file"]) == []


def test_match_handles_descending_transmittance_reference_and_atr_correction(tmp_path, libs_dir):
    # Measure a Calcite-like spectrum (matching the descending-x %Transmittance Calcite reference in rruff_ir_library.h5)
    x = np.linspace(4000.0, 400.0, 3601)
    y_calcite = _synth_curve(x, [(1420, 0.90, 28), (875, 0.55, 12), (712, 0.35, 10)], noise_seed=7)
    p = tmp_path / "calcite.spa"
    spa.write(p, "calcite", 4000.0, 400.0, y_calcite, 32, 32,
              "Collect Sample\n\t Final format:\tAbsorbance\n\t Resolution:\t 1.000\n")
    out = api.match_file(p, libraries=["rruff"])
    assert out["ok"] and out["candidates"][0]["name"] == "Calcite" and out["candidates"][0]["hqi"] > 95.0

    # ATR-distorted Quartz spectrum (multiplied by 1000/nu): atr_correction=True should raise HQI toward 100%.
    y_q_trans = _synth_curve(x, [(1085, 0.85, 25), (795, 0.45, 14), (695, 0.30, 12)])
    y_q_atr = y_q_trans * (1000.0 / x)
    p_atr = tmp_path / "quartz_atr.spa"
    spa.write(p_atr, "quartz atr", 4000.0, 400.0, y_q_atr, 32, 32,
              "Collect Sample\n\t Final format:\tAbsorbance\n\t Resolution:\t 1.000\n")
    raw_res = api.match_file(p_atr, libraries=["rruff"], atr_correction=False)
    corr_res = api.match_file(p_atr, libraries=["rruff"], atr_correction=True)
    assert corr_res["candidates"][0]["name"] == "Quartz"
    assert corr_res["candidates"][0]["hqi"] > raw_res["candidates"][0]["hqi"]
    assert corr_res["candidates"][0]["hqi"] > 99.0


def test_flat_library_and_explicit_peaks_overlay_and_cache(tmp_path, monkeypatch):
    d = tmp_path / "flat_only"
    d.mkdir()
    flat_path = _make_flat_h5(d / "custom_flat.h5")
    monkeypatch.setenv("FTIRT_LIBRARIES", str(d))
    REF._CACHE.clear()

    x = np.linspace(4000.0, 400.0, 1801)
    y = _synth_curve(x, [(2916, 0.9, 15), (2848, 0.75, 12), (1463, 0.5, 10), (720, 0.35, 10)])
    p = tmp_path / "hdpe.spa"
    spa.write(p, "hdpe", 4000.0, 400.0, y, 32, 32, "Collect Sample\n\t Final format:\tAbsorbance\n")

    plot_out = tmp_path / "hdpe_match.html"
    out = api.match_file(p, peaks=[720, 1463, 2848, 2916], plot_out=plot_out)
    assert out["ok"] and out["candidates"][0]["name"] == "Polyethylene (HDPE)"
    assert out["candidates"][0]["peak_f1"] == 100.0 and "hqi" not in out["candidates"][0]
    assert plot_out.is_file() and plotpage.problems(plot_out) == []

    # Cache hit when file is unchanged; invalidates when mtime/size changes.
    lib1 = REF.load_library(flat_path)
    lib2 = REF.load_library(flat_path)
    assert lib1 is lib2
    st = flat_path.stat()
    os.utime(flat_path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert REF.load_library(flat_path) is not lib1


def test_match_spectrum_respects_facility_ownership_and_missing_libraries(chat_answers, monkeypatch, tmp_path):
    r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
    answer_each(r["request"], ["yes"])
    assert until(ended(r["request"]))["state"] == "finished"

    # Empty libraries directory gives clear guidance
    empty_dir = tmp_path / "no_libs"
    empty_dir.mkdir()
    monkeypatch.setenv("FTIRT_LIBRARIES", str(empty_dir))
    miss = api.match_spectrum(r["request"], "bkg")
    assert not miss["ok"] and "FTIRT_LIBRARIES" in miss["errors"][0]

    # Facility PC: another account's request is refused
    monkeypatch.setattr(api.config, "facility_active", lambda: True)
    monkeypatch.setattr(api, "current_user", lambda: "someone-else")
    refused = api.match_spectrum(r["request"], "bkg")
    assert not refused["ok"] and "another account's" in refused["errors"][0]


def test_cli_refs_and_match(tmp_path, libs_dir, capsys):
    assert cli.main(["refs"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["total_spectra"] == 5

    assert cli.main(["refs", "--query", "quartz"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["matches"][0]["name"] == "Quartz"

    x = np.linspace(4000.0, 400.0, 1801)
    y = _synth_curve(x, [(1085, 0.85, 25), (795, 0.45, 14), (695, 0.30, 12)])
    p = tmp_path / "q.spa"
    spa.write(p, "quartz sample", 4000.0, 400.0, y, 32, 32, "Collect Sample\n\t Final format:\tAbsorbance\n")
    assert cli.main(["match", str(p), "--no-plot"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["candidates"][0]["name"] == "Quartz" and "match_plot_file" not in out


def test_shared_all_users_library_folder_discovered_in_single_and_facility_modes(monkeypatch):
    monkeypatch.delenv("FTIRT_LIBRARIES", raising=False)
    REF._CACHE.clear()
    # Shared folder (C:\ProgramData\ftirt\libraries on Windows, $FTIRT_FACILITY/libraries here) is searched first
    # even in single mode (before `ftirt admin init` creates facility.json), followed by per-account home/libraries.
    assert not config.facility_active()
    shared = config.shared_library_dir()
    personal = config.home() / "libraries"
    assert shared == config.facility_dir() / "libraries"
    assert config.library_paths() == [shared, personal]

    shared.mkdir(parents=True)
    personal.mkdir(parents=True)
    _make_rruff_h5(shared / "rruff_ir_library.h5")
    _make_openspecy_group_h5(personal / "openspecy_ftir.h5")
    # Simulate an admin's duplicate pre-init copy in personal home: shared copy wins without double-counting.
    _make_rruff_h5(personal / "rruff_ir_library.h5")

    listed = api.references()
    assert listed["ok"] and listed["total_spectra"] == 5
    files = [lib["file"] for lib in listed["libraries"]]
    assert files == ["rruff_ir_library.h5", "openspecy_ftir.h5"]
    found = REF.discover_files()
    assert found[0].resolve() == (shared / "rruff_ir_library.h5").resolve()
    assert found[1].resolve() == (personal / "openspecy_ftir.h5").resolve()

    # Still identical when facility mode is active.
    monkeypatch.setattr(config, "facility_active", lambda: True)
    assert config.library_paths() == [shared, personal]

    # When no facility_dir exists (POSIX without FTIRT_FACILITY), falls back cleanly to home/libraries.
    monkeypatch.delenv("FTIRT_FACILITY", raising=False)
    monkeypatch.setattr(config, "facility_dir", lambda: None)
    assert config.shared_library_dir() is None
    assert config.library_paths() == [personal]


def test_unreadable_library_file_does_not_hide_good_libraries(libs_dir, monkeypatch):
    bad = libs_dir / "locked.h5"
    bad.write_bytes(b"placeholder")
    real_load = REF.load_library

    def flaky(p):
        if Path(p).name == "locked.h5":
            raise PermissionError("access denied")
        return real_load(p)

    monkeypatch.setattr(REF, "load_library", flaky)
    listed = api.references()
    assert listed["ok"] and listed["total_spectra"] == 5
    assert any("locked.h5" in e and "permission denied" in e for e in listed["errors"])
