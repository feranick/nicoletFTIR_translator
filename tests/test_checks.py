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
        def export(self, path):
            if path.suffix == ".spa":
                spa.write(path, "s", 4000, 400, NOISE, 32, 32,
                          "Collect Sample\n\t Final format:\tAbsorbance\n\t Resolution:\t 1.000 from 400 to 4000\n")
            else:
                path.write_text("")
    out = instrument.FTIR()._read_back(Fake(), {"title": "s", "scans": 32, "resolution": 1.0,
                                               "format": "absorbance", "flat_absorbance": 0.02}, tmp_path, "s")
    assert out["reliable"] and "flat" in out["warnings"][0] and out["absorbance_span"] < 0.02
