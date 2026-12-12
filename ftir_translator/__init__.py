"""ftirt: lets LLM-based tools run the FTIR (Thermo Nicolet iS5 FTIR), on labt (lab_translator).

See README.md and planning.md. The version is set here only.
"""
__version__ = "2026.12.11.46"           # YYYY.MM.DD.N; the tag the same


def _installing() -> bool:
    """ftirt's setup is replacing this installation's files (installer/ftirt.nsi writes ftirt-installing in the
    install folder for that minute): an ftirt started meanwhile ends at once, before loading anything that would hold
    a file the setup is writing (as dsxt and phnt: the Claude app starting its server again over SSH). A marker older
    than 15 minutes is a setup that did not finish: ignored."""
    import os
    import sys
    import time
    try:
        return time.time() - os.path.getmtime(os.path.join(os.path.dirname(sys.prefix), "ftirt-installing")) < 900
    except OSError:
        return False


if _installing():
    import sys as _sys
    if _sys.stderr:
        _sys.stderr.write("ftirt is being updated on this PC: try again in a minute\n")
    raise SystemExit(75)
