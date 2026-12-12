"""checks.py: what a spectrum's own data says about how it was collected (GUIDE.md: read back, never assume).

A check gives a warning, with its reason, when the result may be fine but a person should look: a request is
answered from SSH or a chat, and nobody sees the crystal (2026-12-11 16:27: a "yes" given with no sample on it).

  flat_spectrum   no band rises above `flat_absorbance` (the profile's, 0.02) between 650 and 4000 cm-1, outside
                  diamond's own band (1900-2300 cm-1) and the noisy edge below 650: was the sample on the crystal?
  background_change  a new background against the last clean one, as absorbance (-log10 new/reference): its range
                  over `background_change` (0.02) says something was on the crystal. Calibrated 2026-12-11: two clean
                  backgrounds 18 min apart 0.003; one with the sample left on 0.21 (planning.md section 3)
"""
from __future__ import annotations

import numpy as np

WINDOW = (650.0, 4000.0)            # cm-1: the edge below 650 is noise on this iS5 (DTGS KBr, diamond)
DIAMOND = (1900.0, 2300.0)          # diamond's own absorption: not the sample's


def absorbance(y, final_format: str | None) -> np.ndarray:
    """The spectrum as absorbance (a %Transmittance one converted)."""
    y = np.asarray(y, dtype=float)
    if final_format and "transmittance" in final_format.lower():
        return -np.log10(np.clip(y, 1e-3, None) / 100.0)
    return y


def span(x, y, final_format: str | None) -> float:
    """The absorbance's range (0.5th to 99.5th percentile) where the sample's bands are."""
    x, a = np.asarray(x, dtype=float), absorbance(y, final_format)
    keep = (x >= WINDOW[0]) & (x <= WINDOW[1]) & ~((x >= DIAMOND[0]) & (x <= DIAMOND[1]))
    if keep.sum() < 10:
        return float("nan")
    lo, hi = np.percentile(a[keep], [0.5, 99.5])
    return float(hi - lo)


def flat_warning(s: float, threshold: float = 0.02) -> str | None:
    """A warning when a precomputed absorbance span stays under the threshold, else None."""
    if np.isfinite(s) and s < threshold:
        return (f"the spectrum is flat (absorbance range {s:.3f} between 650 and 4000 cm-1, under {threshold:g}): "
                "was the sample on the crystal, the pressure arm down?")
    return None


def flat_spectrum(x, y, final_format: str | None, threshold: float = 0.02) -> str | None:
    """A warning when nothing in the spectrum rises above the threshold, else None."""
    return flat_warning(span(x, y, final_format), threshold)


def background_change(x, y, x_ref, y_ref) -> float | None:
    """The new background's absorbance against the reference (its range, as `span`), or None when they cannot be
    compared (another resolution or range)."""
    x, y, x_ref, y_ref = (np.asarray(v, dtype=float) for v in (x, y, x_ref, y_ref))
    if len(x) != len(x_ref) or abs(x[0] - x_ref[0]) > 1 or abs(x[-1] - x_ref[-1]) > 1:
        return None
    a = -np.log10(np.clip(y, 1e-6, None) / np.clip(y_ref, 1e-6, None))
    return span(x, a, "Absorbance")


def background_warning(change: float | None, threshold: float = 0.02, reference: str = "") -> str | None:
    if change is not None and np.isfinite(change) and change > threshold:
        return (f"this background has bands against the last clean one{f' ({reference})' if reference else ''}: "
                f"absorbance range {change:.3f}, over {threshold:g}. Was something on the crystal? Collect the "
                "background again with the crystal clean before any spectrum")
    return None
