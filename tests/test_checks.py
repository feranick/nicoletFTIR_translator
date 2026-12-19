"""checks.py: a spectrum's own data, read back (a flat one: nothing on the crystal)."""
import numpy as np

from ftir_translator import checks, instrument, spa

X = np.linspace(4000, 400, 29869)                         # this iS5 at 1 cm-1
NOISE = np.random.default_rng(1).normal(0, 1e-3, X.size)
BANDS = 0.2 * np.exp(-((X - 1715) / 10) ** 2) + 0.15 * np.exp(-((X - 1240) / 15) ** 2) + NOISE


def test_a_flat_spectrum_is_flagged_and_one_with_bands_is_not():
    assert "was the sample on the crystal" in checks.flat_spectrum(X, NOISE, "Absorbance")
    assert checks.flat_spectrum(X, BANDS, "Absorbance") is None
    assert checks.flat_spectrum(X, 100 * 10 ** (-NOISE), "%Transmittance")          # the same, in %T
    assert checks.flat_spectrum(X, 100 * 10 ** (-BANDS), "%Transmittance") is None


def test_diamond_s_band_and_the_noisy_edge_are_not_the_sample():
    a = NOISE + 0.3 * ((X > 1950) & (X < 2250)) + 0.3 * (X < 600)
    assert checks.flat_spectrum(X, a, "Absorbance")


def test_the_result_carries_the_warning(tmp_path):
    class Fake:
        def display(self):
            pass

        def export(self, path):
            if path.suffix == ".spa":
                spa.write(path, "s", 4000, 400, NOISE, 32, 32,
                          "Collect Sample\n\t Final format:\tAbsorbance\n\t Resolution:\t 1.000 from 400 to 4000\n")
            else:
                path.write_text("", encoding="utf-8")
    out = instrument.FTIR()._read_back(Fake(), {"title": "s", "scans": 32, "resolution": 1.0,
                                               "format": "absorbance", "flat_absorbance": 0.02}, tmp_path, "s")
    assert out["reliable"] and "flat" in out["warnings"][0] and out["absorbance_span"] < 0.02


def _set_sample(on: bool):
    from ftir_translator import instrument as I
    port = I.Simulated().omnic().p
    st = port._state()
    st["sample_on_crystal"] = on
    port._save(st)


def test_a_background_with_something_on_the_crystal_is_flagged(chat_answers):
    from conftest import until
    from test_requests import answer_each, ended
    from ftir_translator import api, config

    def background():
        r = api.run_studies({"bkg": {"kind": "background"}}, wait_s=0, inline=True)
        answer_each(r["request"], ["yes"])
        return until(ended(r["request"]))["results"]["bkg"]

    first = background()                                                   # no reference yet: it becomes one
    assert first["background_check"].startswith("no earlier background") and config.background_reference().exists()
    ref = config.background_reference().read_bytes()
    second = background()                                                  # clean again: the new reference
    assert second["background_check"] == "clean: now the reference" and second["background_change"] < 0.02
    _set_sample(True)                                                      # the 16:18 mistake: the sample left on
    bad = background()
    assert bad["background_change"] > 0.2 and "Was something on the crystal" in bad["warnings"][0]
    assert bad["background_check"] == "kept the last clean background as the reference"
    assert config.background_reference().read_bytes() != ref and spa.read(config.background_reference())
    _set_sample(False)


def test_background_change_against_a_reference():
    sb = 15 * np.exp(-((X - 1400) / 900) ** 2) + 0.1
    clean = sb * 10 ** (-NOISE)
    assert checks.background_change(X, clean, X, sb) < 0.02
    with_sample = sb * 10 ** (-BANDS)
    assert checks.background_change(X, with_sample, X, sb) > 0.1
    assert checks.background_change(X[::2], clean[::2], X, sb) is None                 # another resolution


def test_spa_write_with_interferogram_has_zero_terminator(tmp_path):
    """spa.write reserves a key-0 terminator entry after all directory blocks (including key 102)."""
    p = tmp_path / "bkg.spa"
    spa.write(p, "bkg", 4000.0, 400.0, np.ones(16), 4, 4, "hist", ifg=np.ones(8))
    raw = p.read_bytes()
    assert raw[spa.TABLE + 16 * 4] == 0
    assert spa.read(p)["points"] == 16 and len(spa.interferogram(p)) == 8
    title, ifg = spa.interferogram_info(p, raw=raw)
    assert title == "bkg" and len(ifg) == 8


def test_spa_read_rejects_truncated_header_and_data(tmp_path):
    import struct
    import pytest
    p = tmp_path / "good.spa"
    spa.write(p, "s", 4000.0, 400.0, np.ones(16), 4, 4, "hist")
    raw = bytearray(p.read_bytes())

    bad_data = bytearray(raw)
    struct.pack_into("<I", bad_data, spa.TABLE + 16 * 2 + 6, 8)     # key 3: 8 bytes instead of 16 * 4
    (tmp_path / "short_data.spa").write_bytes(bad_data)
    with pytest.raises(ValueError, match="truncated spectrum data"):
        spa.read(tmp_path / "short_data.spa")

    bad_head = bytearray(raw)
    struct.pack_into("<I", bad_head, spa.TABLE + 6, 20)             # key 2: 20 bytes (< 56)
    (tmp_path / "short_head.spa").write_bytes(bad_head)
    with pytest.raises(ValueError, match="truncated spectral header"):
        spa.read(tmp_path / "short_head.spa")


def test_bench_keys_reads_only_requested_items(tmp_path):
    from ftir_translator.omnic import Omnic, SimPort
    seen = []
    port = SimPort(tmp_path / "sim.json")
    orig = port.request
    port.request = lambda item: (seen.append(item), orig(item))[1]
    out = Omnic(port).bench(("high_cutoff", "low_cutoff"))
    assert seen == ["Bench HighCutoff", "Bench LowCutoff"]
    assert set(out["values"]) == {"high_cutoff", "low_cutoff"}


def test_api_import_is_lazy():
    import subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    code = "import sys; import ftir_translator.api; assert 'numpy' not in sys.modules"
    p = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=root, capture_output=True, text=True,
                       encoding="utf-8")                   # UTF-8 both ends (labt 2026.12.19.2)
    assert p.returncode == 0, p.stderr
