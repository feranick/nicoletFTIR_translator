"""Every test on the simulated instrument, in its own folders (no instrument, any computer)."""
import time

import pytest

from ftir_translator import profile


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("FTIRT_MODE", "sim")
    monkeypatch.setenv("FTIRT_SIM_SPEED", "1000")            # a 97 s collection in 0.1 s
    monkeypatch.setenv("FTIRT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FTIRT_OUT", str(tmp_path / "out"))
    monkeypatch.setenv("FTIRT_FACILITY", str(tmp_path / "facility"))      # not made: single mode
    monkeypatch.delenv("FTIRT_PROFILE", raising=False)
    monkeypatch.delenv("FTIRT_ACCESS", raising=False)
    monkeypatch.delenv("FTIRT_LIBRARIES", raising=False)
    from ftir_translator.facility import FAC
    FAC.clear_cache()
    return tmp_path


@pytest.fixture()
def chat_answers():
    profile.set_value("operator.chat_answers", True)


def until(f, timeout=20.0, every=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = f()
        if v:
            return v
        time.sleep(every)
    raise AssertionError("timed out")
