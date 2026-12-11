# ftirt: the FTIR for LLM-based tools

ftirt (ftir_translator) lets a chat run studies on the FTIR (Thermo Nicolet iS5 FTIR): it writes `{name: study}`,
ftirt checks it against the limits a person set, runs it one request at a time with a person's go-ahead before
anything moves, and reports what it read back. On a shared facility PC it runs on labt (lab_translator): each
account's limits, usage, sessions paired from the user's own computer, the admin page.

The FTIR is a Thermo Nicolet iS5 run by OMNIC 9.13 with an iD7 ATR (diamond). ftirt drives OMNIC through OMNIC's own
DDE interface (no macros): it collects backgrounds and sample spectra, each after a person's go-ahead, and reports
what OMNIC's exported `.spa` says was collected. Not yet: running from SSH (the desktop-session bridge, planning.md
2.1), the admin's alignment, laser calibration, diagnostics and bench settings.

## Install (development)

```
python installer/labt.py install
pip install -e ".[mcp,test]"
pytest -q tests                     # on the simulated instrument
```

## Use

| | |
|---|---|
| a chat on the instrument PC or over SSH | `ftirt-mcp` (stdio) |
| a facility user's chat | `ftirt session` at the PC, then labt-client pairs (labt's USER_GUIDE) |
| the command line | `ftirt --help` |
| the simulator | `FTIRT_MODE=sim` |

## Documents

`GUIDE.md` (how to build ftirt for the instrument), `CHANGELOG.md`, `planning.md`.

Generated from labt's translator template (labt 2026.12.10.20); `copier update` brings its later changes.
