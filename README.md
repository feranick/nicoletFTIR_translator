# ftirt: the FTIR for LLM-based tools

ftirt (ftir_translator) lets a chat run studies on the FTIR (Thermo Nicolet iS5 FTIR): it writes `{name: study}`,
ftirt checks it against the limits a person set, runs it one request at a time with a person's go-ahead before
anything moves, and reports what it read back. On a shared facility PC it runs on labt (lab_translator): each
account's limits, usage, sessions paired from the user's own computer, the admin page.

The FTIR is a Thermo Nicolet iS5 run by OMNIC 9.13 with an iD7 ATR (diamond). ftirt drives OMNIC through OMNIC's own
DDE interface (no macros): it collects backgrounds and sample spectra, each after a person's go-ahead, and reports
what OMNIC's exported `.spa` says was collected, with two checks (a flat spectrum: nothing on the crystal?; a
background against the last clean one: something on it?). A small bridge in OMNIC's desktop session, in the
window of `ftirt session`, lets ftirt reach OMNIC from SSH and from facility users' chats. For the instrument's admin: `diagnostics` (the bench, the
interferogram's signal), `alignment` (OMNIC's AutoTune) and `bench` (gain, velocity). Not yet: laser verification.

## Install

On the instrument PC: the release's `ftirt-setup-<version>.exe` ([INSTALL.md](INSTALL.md)): for every account, its
own Python, `ftirt` and `ftirt-mcp` on the PATH, the Start menu; **ftirt session** runs the bridge in a window where
OMNIC runs; from another computer the Claude app starts `ftirt-mcp` over SSH (`connect.txt`).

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
| the bridge, at the PC | `ftirt session` (a window; on a facility PC labt's, where a user's chat pairs) |
| a facility user's chat | `ftirt session` at the PC, then labt-client pairs (labt's USER_GUIDE) |
| local reference libraries | copy ScienceScripts `.h5` files (e.g. `rruff_ir_library.h5`, `openspecy_ftir.h5`) into `C:\ProgramData\ftirt\libraries` (all users on Windows, created by the installer) or `~/ftirt/libraries` (or set `FTIRT_LIBRARIES`); `ftirt refs` / `ftirt match` |
| the command line | `ftirt --help` |
| the simulator | `FTIRT_MODE=sim` |

## Reference libraries and spectral matching

When local [ScienceScripts](https://github.com/feranick/ScienceScripts) `.h5` libraries (such as `rruff_ir_library.h5`
for minerals and `openspecy_ftir.h5` for polymers and organics) are placed in `C:\ProgramData\ftirt\libraries\`
(Windows, all accounts) or `~/ftirt/libraries`, a chat can search and match collected spectra offline — just ask in
plain words:

- *"What FTIR reference libraries are installed?"* (lists libraries via `references`)
- *"Search the FTIR libraries for polyethylene terephthalate."* (searches metadata via `references`)
- *"Match that spectrum against the FTIR reference libraries and show me the overlay plot."* (runs `match_spectrum` and
  displays `<study>/match.html` via `get_file`)
- *"Check recent FTIR jobs and match the sample spectrum from the latest run."*

Optional tweaks you can mention in the prompt: **ATR correction** (`"with ATR correction enabled"`, helpful when
comparing iD7 diamond ATR spectra against transmission libraries such as RRUFF), **one library only** (`"only
OpenSpecy"` / `"only RRUFF"`), **a wavenumber window** (`"between 800 and 1800 cm⁻¹"`), **peak-F1 ranking** (`"rank by
peak F1 instead of HQI"`), **manual peak positions**, or **keeping the 1900–2300 cm⁻¹ diamond band unmasked**. Scores
reflect similarity against the installed libraries only, not confirmed material identifications.

## Documents

`INSTALL.md` (the installer, SSH, a facility PC), `TESTING.md` (the tests at the instrument), `GUIDE.md` (how to
build ftirt for the instrument), `CHANGELOG.md`, `planning.md`.

Generated from labt's translator template (labt 2026.12.10.20); `copier update` brings its later changes.
