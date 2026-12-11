# ftirt: planning

What is decided, what is next, and what was found at the instrument (with the date and the request id), newest last.

## 1. The control surface

### 1.1 What the iS5's software offers (survey of Thermo's public documents, 2026-12-11)

The Nicolet iS5 is run by one of two Thermo programs, and each has its own way in. Which one this iS5 runs, at which
version, decides ftirt's surface (question Q1). In GUIDE.md's order:

| Order | Surface | Software | What it offers | What it costs |
|---|---|---|---|---|
| 1. SDK | **OMNIC Paradigm SDK** (`ParadigmLib`, a .NET assembly; Python through pythonnet) | OMNIC Paradigm (2.x) | `OpenConnection` / `CloseConnection`; `GetStatus` (instrument, software versions, database); `GetNamedParamsList`, `ImportParameterSettingsFile` (.expx); `StartBackgroundMeasurement` / `StartSampleMeasurement` (named parameter set, title, progress and end callbacks); `CancelCollectInProgress`; `GetInterferograms`; processing (baseline, advanced ATR); `AlignSpectrometer`, `CalibrateLaser`; workflow packages. Every call returns `ParadigmResult` (`Success`, `Msg`, `RetVal`) | sold separately; its version must match Paradigm's (both upgraded together); **the Paradigm client must not run beside it** (an instrument command started in the client blocks the SDK's); no custom parameters, only named sets (made in the client or imported from .expx); workflows must not prompt; results go to Paradigm's database |
| 2. Scripting | **OMNIC's DDE interface** (service `OMNIC`, topic `Spectra`), the same command set Macros\Basic and Macros\Pro use | OMNIC (9.x) | commands in brackets (`[CollectSample "title" Auto Polling]`), several per Execute; parameters read and set by item (`Collect NumScans`, `Collect Resolution`, `Collect FinalFormat`, `Collect BackgroundHandling`...; groups Collect, Bench, Search, Series); `Auto` skips the operator's prompts, `Polling` returns at once while `MenuStatus CollectSample` reads "Disabled" until the collection ends; `StopCollect`; `Export <file>`, the format by its extension (.CSV, .JDX...); `LoadParameters` / `SaveParameters`; `ExperimentSetup`; `AutoTune`; answers in `Result Current` | OMNIC stays in charge of the bench (like LabSpec for ls6t); DDE reaches only an OMNIC in the **same desktop session**: over SSH (session 0) it cannot (dsxt met the same with UI Automation: its planning.md, "Needs the desktop session"), so a bridge in the desktop session, as dsxt's and ls6t's. Thermo also documents driving OMNIC from Python through COM with pywin32 ("Getting Started Controlling OMNIC with Python"): to compare with DDE once that document is here |
| 3. UI | OMNIC's or Paradigm's windows by UI Automation | either | anything a person can do | dsxt's cost (discovery, a profile of controls per version, slow reads); only if 1 and 2 fail |

A second source, either way: **the spectra's own files** (OMNIC's .SPA, Paradigm's export) record the conditions they
were collected with (resolution, scans, gain, background...): read them back to report what was really done, with an
established reader (to choose when the files are in hand: Q6).

What moves on an iS5: nothing a person sees. The interferometer's mirror moves at every scan, inside the bench; there is
no stage. What a person must allow is what the chat cannot see: **a sample on the ATR crystal or in the compartment,
and an empty, clean one for a background** (a background replaces OMNIC's current one). Alignment, laser calibration,
diagnostics, the bench's own settings and the purge are a person's alone: ftirt never calls them (to confirm with the
instrument's owner: Q5).

### 1.2 Questions before building (for the documents to come and the PC)

| # | Question | Answered by |
|---|---|---|
| Q1 | Which software runs this iS5, at which version: OMNIC 9.x, OMNIC Paradigm 2.x, or both installed? | probe P1.1 (`session`), the PC |
| Q2 | If Paradigm: is the SDK licensed, or can it be? Its version must match Paradigm's | the vendor, the facility |
| Q3 | If OMNIC: DDE, COM, or both? Which parameters can be read back after a set (P1.4), and what does `StopCollect` stop? | the API documents, probes P1.3-P1.4 |
| Q4 | Does the software run in the desktop session of the account ftirt runs as, and does it stay open (logon, lock, Remote Desktop)? | probes P1.1 and P1.2 |
| Q5 | The accessory (ATR: which crystal; transmission), the detector, the usual parameters (resolution, scans, range, format), and what users may change | the instrument's owner |
| Q6 | The file a measurement leaves (.SPA, .CSV, Paradigm's export) and what its header holds | a measurement by hand, then its file |

### 1.3 Probes (`tools/probe_ftir.py`; results in `docs/discovery/`)

Written 2026-12-11, not yet run. Each records every answer and error to `~/ftir_probe/<time>_<command>/`, zipped.

| Round | What | Passed when |
|---|---|---|
| P1.1 | `session` on the PC's desktop: the Thermo software installed and running, its session, pywin32 and pythonnet | the software and its version are named (Q1); the session numbers are known (Q4) |
| P1.2 | `session` over SSH | it shows which session a chat over SSH runs in, against the software's |
| P1.3 | `dde-read` (if OMNIC): the default Collect items and `MenuStatus CollectSample` | each answers with the value OMNIC's Experiment Setup shows |
| P1.4 | `dde-set --item "Collect NumScans" --value 8`: set, read back, put back | `read_back_matches` and `put_back_matches` true, and Experiment Setup shows the first value again |
| P2 | Paradigm SDK (if Q1-Q2 say so): `OpenConnection`, `GetStatus`, `GetNamedParamsList`, `CloseConnection` | written when the SDK's documents are here |

## 2. The study kinds

TEMPLATE: the kinds a person will ask for, their keys and units, which need the go-ahead.

## 3. Phases at the instrument

TEMPLATE: each phase written down before it is run (GUIDE.md, section 7).
