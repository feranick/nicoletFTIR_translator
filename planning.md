# ftirt: planning

What is decided, what is next, and what was found at the instrument (with the date and the request id), newest last.

## 1. The control surface

### 1.0 This iS5 (2026-12-11)

| | |
|---|---|
| Instrument | Nicolet iS5, firmware 3.02 (the Breakerspace iS5) |
| Software | **OMNIC 9.13.1256**, driver 9.13.1229 (OMNIC's About box); experiment `default.exp` (Transmission) open |
| Scripting | **OMNIC Macros\Basic** (its About box: version 10.0, 2016-09-21; the co-developer reports 10.1.8: to settle from the file's version, P1.1) |
| DDE | **OMNIC answers DDE itself, without Macros\Pro** (P1.3, 2026-12-11): service `OMNIC`, topic `Spectra` only (no `System` topic) |
| Not here | OMNIC Paradigm (so its SDK, 1.1's first row, does not apply); **Macros\Pro not confirmed**: OMNIC's DDE utility says it cannot find Macros\Pro, and the original quote lists Basic only |

What the co-developer found at the PC (2026-12-11, by hand and with a PowerShell probe; to be added to `tools/` and
`docs/discovery/`):

- **Macros\Basic drives the instrument**: scans collected and instrument settings changed by macros. OMNIC's *Preview
  data collection* setting can leave a macro waiting for *Start Collection*: ftirt must make the preview and the
  prompts explicit (set in its experiment, checked before each run).
- **A macro can be started from outside OMNIC, without Macros\Pro**: a message-only macro assigned to an OMNIC menu
  item; UI Automation saw the toolbar and the popup menu but not the item in a usable way; the Win32 menu did: the item
  found by its exact label, its command id looked up, `WM_COMMAND` sent to `omnic32.exe`'s window, and the macro's
  message appeared.
- **Next, by him**: the same route for one supervised ATR collection, checking that it leaves a new `.spa`, which
  prompts still need a person, and how the end can be seen; then two message macros swapped at the same path while
  OMNIC stays open, to see whether the menu item runs the replacement (a workflow chosen per run without touching the
  menu or restarting OMNIC).

### 1.1 What the iS5's software offers (survey of Thermo's public documents, 2026-12-11)

The Nicolet iS5 is run by one of two Thermo programs, and each has its own way in (this one runs OMNIC 9, 1.0).
In GUIDE.md's order:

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

### 1.2 Questions before building

| # | Question | Answered by |
|---|---|---|
| Q1 | Which software, at which version | **answered** (1.0): OMNIC 9.13.1256 with Macros\Basic; Paradigm and its SDK do not apply |
| Q2 | Paradigm SDK licence | does not apply |
| Q3 | **Answered for reading (P1.3, 2026-12-11): yes.** Was: does OMNIC itself answer DDE (service `OMNIC`, topic `Spectra`) without Macros\Pro?** The DDE server is documented as OMNIC's own (Word and Excel macros use it); Macros\Pro is a Visual Basic library on top of it, so the utility's "cannot find Macros\Pro" may be that utility's own need. If it answers: which parameters read back after a set, and what `StopCollect` stops | P1.3, P1.4; the Macros\Basic and DDE documents |
| Q4 | **Answered (2026-12-11): the bridge runs in OMNIC's desktop session (P1.2); UAC off, so no elevation question (1.3.1).** Was: OMNIC's session and rights: the bridge must run in OMNIC's desktop session (DDE and window messages do not cross sessions), and at OMNIC's integrity level or above (Windows' UIPI blocks most messages from a lower-integrity sender to an elevated window) | P1.1, P1.2; P1.6 (`post` result) |
| Q5 | **In part (2026-12-11): iD7 ATR, diamond, `iD7_ATR_Diamond KBr iS5.exp` (1.3.1).** The accessory (ATR: which crystal; transmission), the detector, the usual parameters (resolution, scans, range, format), and what users may change | the instrument's owner |
| Q6 | The `.spa` a collection leaves: where, its name, what its header holds (to report what was really collected) | P1.7, then the file |
| Q7 | Can ftirt write a macro file (text, or a format it can produce), and does the menu item run a file replaced while OMNIC stays open? | P1.8 (`macfile`); the co-developer's swap test |
| Q8 | How does the bridge see a collection end and a macro end: the `.spa` written, a file the macro writes last, OMNIC's dialogs closing, the Collect menu's grey state (MFC refreshes it only when the menu opens, so it may be old when read from outside) | P1.7, with `menus` during a collection |
| Q9 | **STOP from outside**: what stops a running macro and a running collection (a menu command, the collect dialog's Stop, `StopCollect` by DDE), how fast, and what OMNIC is left in | P1.9 (to write once P1.5 lists the menus) |
| Q10 | The prompts: Preview data collection, the background and sample prompts, "collect background" reminders; which ftirt's experiment turns off, which stay for a person | P1.7 (the dialogs' titles as they open) |
| Q11 | A person working in OMNIC at the same time: ftirt must not start while a dialog is open or a collection runs (the windows list shows dialogs) | P1.5-P1.7 |

### 1.3 Probes (`tools/probe_ftir.py`; results in `docs/discovery/`)

Written 2026-12-11, not yet run. Each records every answer and error to `~/ftir_probe/<time>_<command>/`, zipped. In a
console on the PC's desktop, OMNIC open as for a normal measurement, nothing collecting.

| Round | What | Passed when |
|---|---|---|
| P1.1 | `session`: the Thermo software installed (versions, folders) and running, its session, pywin32 | OMNIC and Macros\Basic versions named; OMNIC's session known |
| P1.2 **passed** | `session` (or `dde_check.ps1`) over SSH | it names the session a chat over SSH runs in, against OMNIC's |
| P1.3 **passed** | `tools/dde_check.ps1` (PowerShell, nothing to install; or `dde-read`): the DDE servers of OMNIC's session, OMNIC's `System` topic, the default Collect items and `MenuStatus CollectSample` | **decides the route (1.4)**: each answers with what Experiment Setup shows, or the connection is refused |
| P1.4 **passed** | `dde_check.ps1 -Item "Collect NumScans" -Value 8` (or `dde-set`) | `read_back_matches` and `put_back_matches` true, and Experiment Setup shows the first value again |
| P1.5 | `menus`: OMNIC's windows and menu bar, every item's command id and state | the macro's item is listed with its id; Collect's items are named |
| P1.6 | `invoke "<message macro's label>" --seconds 20` | the message appears; the probe sees its dialog open and close; `post.sent` true |
| P1.7 | `invoke "<ATR collect macro's label>" --seconds 300 --watch-dir <.spa folder>`, sample on the crystal, a person at the PC; then `menus` while a collection started in OMNIC runs | a new `.spa`; every prompt that opened is named with its time; whether the Collect menu's state changes from outside (Q8) |
| P1.8 | `macfile` on two saved macros that differ in one step | Q7: text or binary, and what changes between them |
| P1.10 **passed** | `dde_check.ps1 -Collect "ftirt P1.10"`, a fresh background collected by hand first, the sample in place, a person at the PC: `[CollectSample "<title>" Auto Polling]`, then `MenuStatus CollectSample` and `Result Current` watched | the collection starts with no dialog (Auto; Preview off or skipped), MenuStatus reads Disabled while it runs and Enabled at its end, a new spectrum titled "ftirt P1.10" in OMNIC; the time it took |
| P1.11 **passed** | `dde_check.ps1 -Export <folder>\p1_11.csv`, then `.spa` | the files are written and hold the spectrum; what the `.spa`'s header holds (Q6) |
| P1.13 **passed** | `-Item "Collect SurveyScan" -Value FALSE -Keep`, then `-Collect "ftirt P1.13"`, then `SurveyScan` back to TRUE | the collection starts with no Start Collection step, ends, and Preview is back on: the whole sequence of a ftirt study by DDE |
| P1.12 **passed (timing)** | `dde_check.ps1 -Collect "ftirt P1.12" -StopAfter 5` | `StopCollect` ends the collection within seconds; MenuStatus back to Enabled; what OMNIC keeps of the stopped spectrum; no dialog left open |
| P1.9 | STOP (route B only; to write after P1.5): during a collection started by P1.7's route, the stop that P1.5 or P1.3 offers | the collection stops within seconds; OMNIC is left idle, no dialog open |

### 1.3.1 Results

**P1.3, 2026-12-11 12:36, `tools/dde_check.ps1` (2026.12.11.4) pasted into PowerShell on the FTIR PC's desktop.**
PowerShell (64-bit) and `omnic32.exe` (pid 17824, "OMNIC - [Window1]") both in session 8. DDE servers of the session:
`OMNIC | Spectra`, `Folders | AppProperties`, `PROGMAN | PROGMAN`, `Shell | AppProperties` (OMNIC offers no `System`
topic: `NO_CONV_ESTABLISHED`). Requests on `OMNIC | Spectra`, OMNIC idle:

| Item | Answer |
|---|---|
| `Collect NumScans` | `32` |
| `Collect Resolution` | `1.000000` |
| `Collect FinalFormat` | `%Transmittance` |
| `Collect BackgroundHandling` | `AfterTime` |
| `Collect NumDataPts` | `25926` |
| `MenuStatus CollectSample` | `Enabled` (idle) |

To check against Experiment Setup (Q5). Pasted, the script ran line by line (its `else` on a line of its own failed,
harmlessly); from 2026.12.11.5 it is run as a file, and `-Item -Value` does P1.4.

**P1.3 again and P1.4, 2026-12-11 12:43, `dde_check.ps1` (2026.12.11.5) run as a file** from a PowerShell in `C:\Users\ferralis`, session 8: the same servers and values as above. P1.4 on `Collect NumScans`: `32`
read, `8` poked (`ok`), read back `8`, `32` poked back (`ok`), read back `32`: **read-back and put-back exact**, so
settings set by DDE are read back by DDE (Experiment Setup to look at as well). (Recorded first as non-elevated: not so, inferred from the prompt's folder only.) Nicola, 13:35: the
script works on the PC from an administrator PowerShell. Whether it also works from a non-administrator one, and
whether OMNIC is started as administrator, is still open (Q4: the bridge must run at OMNIC's level or above).

**P1.2, 2026-12-11 13:33, `dde_check.ps1` over SSH** (the 2026.12.11.5 copy, so `-Collect` was ignored and it read
only): this PowerShell in **session 0**, `omnic32.exe` (pid 15996, OMNIC restarted since 12:43) in session 8, its
window title not visible from session 0; no DDE server at all in session 0, every request `NO_CONV_ESTABLISHED`.
**DDE does not cross sessions: the bridge runs in OMNIC's desktop session** (Q4, 1.4), started at logon as dsxt's;
the MCP server and the runner, over SSH too, talk to the bridge. From 2026.12.11.7 `dde_check.ps1` says so and stops
when OMNIC is in another session, and refuses parameters it does not know (`[CmdletBinding()]`). Again at 13:34 with the
2026.12.11.6 copy (`-Collect`): `MenuStatus` not reachable, so nothing sent (the idle check held).

From SSH, `tools/dde_desktop.ps1` runs `dde_check.ps1` in OMNIC's desktop session: a one-off Task Scheduler task
with an Interactive logon for the same account (it runs in the session where that account is logged on), its output
streamed back to the SSH shell, the task removed at the end; `-Yes` is the go-ahead, since no one can type at the
task's window. If it works, it is also how the bridge starts (at logon) and how it can be restarted from SSH.

**Elevation and session, 2026-12-11 13:38** (`whoami /groups`, the PowerShell on OMNIC's desktop): High Mandatory
Level (elevated), in BUILTIN\Administrators; session 8 is a **Remote Desktop session** (REMOTE INTERACTIVE LOGON):
OMNIC lives in that RDP session (a disconnect keeps it, a log-off ends it). A non-elevated PowerShell could not be
opened: **UAC is off on this PC** (`EnableLUA` 0, 13:39), so everything this account starts runs elevated, OMNIC and
the bridge alike: they are always at the same level, and the bridge's logon task needs no "highest privileges".
**Q4 answered.**

**P1.10, first try, 2026-12-11 13:35**, on OMNIC's desktop: OMNIC idle (`MenuStatus CollectSample` Enabled);
`[CollectSample "ftirt P1.10" Auto Polling]` **refused at once** (`NOTPROCESSED`, 0.01 s), `Result Current` = `Error`,
nothing collected. The form follows the DDE manual (a title, Auto, Polling, all optional), so the refusal is OMNIC's
state or settings, or the form: to find with variants (no title; no Polling; no Auto) and with Experiment Setup's
*Preview data collection* and background handling (`AfterTime`) looked at.

**OMNIC at 13:40** (Nicola's screenshot): experiment **"iD7 ATR - Diamond"** (`iD7_ATR_Diamond KBr iS5.exp`): the
iD7 ATR accessory with a diamond crystal, KBr beamsplitter (Q5, in part). A background collected by hand at
13:28:33 shows a normal diamond-ATR single beam (diamond's band about 1900-2300 cm-1, CO2 near 2350, water vapour),
4000 to about 400 cm-1. P1.3 and P1.4 had read `default.exp` (Transmission), before OMNIC was restarted: this
experiment's Collect values are to read again.

**P1.3 with the iD7 experiment, 2026-12-11 13:41** (desktop, session 8, OMNIC pid 15996): NumScans `32`, Resolution
`1.000000`, FinalFormat **`Absorbance`**, BackgroundHandling `AfterTime`, NumDataPts `25926`, MenuStatus
CollectSample `Enabled`. To compare with Expt Set's Collect tab: whether `Collect Resolution` is in cm-1 (25926 points
for 4000-400 cm-1 is many even at 1 cm-1), and the preview and background-handling settings.

**Expt Set's Collect tab, 13:43** (`c:\my documents\omnic\param\iD7_ATR_Diamond KBr iS5.exp`, title "iD7 ATR -
Diamond"): 32 scans; resolution **1** (data spacing 0.121 cm-1: `Collect Resolution` is in cm-1); Absorbance;
correction None; automatic atmospheric suppression off; **Preview data collection on**; transmittance during preview
off; fixed Y limits off; save automatically off, **save interferograms on** (autosave base
`c:\my documents\omnic\autosave\0001.spa`); background **after 120 minutes** (64 background scans off). OMNIC's own
estimate: **1 min 32 s per collection** at these settings (the first timing for ftirt's estimates). DDE's reads match
the dialog. The background (13:28) was valid at P1.10's try (13:35), so Preview is the first suspect for the
refusal; next, the same command with Preview off (unticked, OK, not saved).

**P1.10, second try, 13:44**, Preview off for the session: refused the same way (`NOTPROCESSED`, 0.01 s, `Result
Current` Error): not Preview. The likely cause is the script's: requests and pokes carry CF_TEXT data, passed as is,
and worked; an **execute string goes in the client's own character set**, and the script opens DDE as a Unicode
client (`DdeInitializeW`) but sent ANSI bytes, so after Windows' conversion OMNIC got garbled text and refused it at
once. From 2026.12.11.8 `Execute` sends Unicode (format 0, as DDEML examples do); `-AnsiExec` keeps the old way to
compare.

**P1.10, third try, 2026-12-11 13:46** (2026.12.11.8, Unicode execute string), desktop session 8, **Preview on**
(re-ticked since 13:44), sample on the crystal: `[CollectSample "ftirt P1.10" Auto Polling]` **accepted** (`ok`, 0.15 s), no
dialog; `MenuStatus CollectSample` **Disabled at 0.2 s**, and OMNIC collecting (Nicola). `Result Current` still read
`Error`, likely the refused tries' result not yet replaced. **Route A holds for a collection: started from outside
by one DDE command, no macro, no prompt.** The ANSI string was the cause of both refusals.
**But `Auto` does not skip Preview** (Nicola's screenshot, 13:47): OMNIC's window "[Collect Sample]" in *Collect
Preview*, scanning continuously (1/1, 1.000 cm-1, Bkg Age 16 min) and waiting for **Start Collection**, with Stop
beside it; `MenuStatus CollectSample` reads Disabled during the preview, so it does not tell previewing from
collecting. The preview was nearly flat (about 0 absorbance; diamond's band and noise below 500 cm-1): little or no
sample in contact. **Decided by this: ftirt collects only with Preview off**: set off by DDE if OMNIC exposes it as a
Collect parameter (its name to find in the DDE manual), otherwise from ftirt's own copy of the experiment with
Preview off, loaded for the request and the user's experiment put back at its end; the bridge refuses to start a
collection while OMNIC shows "Collect Preview". Nicola pressed Start Collection (13:47); the
script then ended by about 13:48 with no further line, before its 300 s and without "the collection ended": every
path of its loop prints, and its exit code was **-1073740940 = 0xC0000374, heap corruption**: PowerShell
was killed in a DDE call during the collection or at its end (before Start Collection it had polled for over a
minute without harm). Suspects: a request answered while OMNIC is busy (a late or unexpected reply mishandled by the
P/Invoke code), or a message OMNIC sends at the end of a `Polling` collection to a conversation already closed. The
poll log tells which call; the bridge must in any case survive a DDE failure (its DDE work in a process of its own,
restarted, never the runner's). Windows' Application log (event 1000): **two** crashes of powershell.exe, both
`0xc0000374` in `ntdll.dll` at the same offset (0x112f75): 13:45:16, about 41 s into the 13:44:35 run (the second
refused try: OMNIC idle all along, never collecting), and 13:47:05, about 48 s into the 13:46:17 run (around Start
Collection). So **the polling, not the collection, is the cause**: after about 40-50 s at two requests every 0.5 s.
The script opened and closed a DDE conversation per request and never freed its string handles; Thermo's examples
keep one conversation for many requests. Test without collecting: `dde_check.ps1 -Poll 120` (a conversation per
request, expected to crash) against `-Poll 120 -OneConv` (one conversation, handles freed at the end).

**P1.10's spectrum** (Nicola's screenshot, 13:54): after Start Collection, a spectrum titled **"ftirt P1.10"** (the
title the DDE command gave) in OMNIC's window beside the 13:28:33 background: a collection started by DDE runs to its
end and is named by the command. Its absorbance is nearly flat (CO2 near 2350 cm-1, noise in diamond's band, a faint
broad band near 1000 cm-1, the rise below 500 cm-1): about an empty crystal, the sample barely in contact. **P1.10
passed but for seeing the end** (the script had crashed): to repeat with Preview off and the poll fixed.

**The poll, 13:51** (`-Poll 120 -OneConv`, OMNIC idle): one conversation for the run, **229 polls, 458 requests,
no crash** (past the 40-50 s where the per-request runs died). **Decided: the bridge keeps one DDE conversation
open** (reopened if OMNIC restarts), its string handles made once. `Result Current` read `Error` all along, 20 min
after the successful collection: not a status ftirt can use; `MenuStatus CollectSample` is the signal. From
2026.12.11.11 `-Collect`'s watch uses one conversation.

**P1.10 passed, 2026-12-11 14:10:59** (`-Collect "ftirt P1.10b"`, Preview off for the session, desktop session 8):
`[CollectSample "ftirt P1.10b" Auto Polling]` accepted (`ok`, 0.14 s), no dialog; `MenuStatus CollectSample`
Disabled from 0.2 s, **Enabled at 97.6 s** (OMNIC's estimate 1:32, so about 5 s more: processing); polled over one
conversation, no crash (log `~/ftir_probe/20261211_141059_collect.log` on the PC). For ftirt: a collection's time is
OMNIC's estimate plus about 5 s at these settings (32 scans, 1 cm-1).

**P1.11 passed, 2026-12-11 ~14:15** (`-Export` of "ftirt P1.10b", the selected spectrum): OMNIC's `Export` writes
both formats by the extension, `.csv` and its own `.spa` (files read in the chat, 2026-12-11):

- `p1_11.csv` (806,513 bytes): no header, CRLF, `x,y` per line in `%e` notation, wavenumber ascending
  399.9158-4000.001 cm-1, 29,870 rows, step 0.1205 cm-1; one row more than the `.spa`, starting 0.12 cm-1 lower.
- `p1_11.spa` (329,768 bytes): "Spectral Data File"; title `ftirt P1.10b`; key table at 0x120 (16-byte entries:
  key, offset, size) with keys 2 (spectral header: 29,869 points, 4000.001 to 400.036 cm-1, 32 scans, 32 background
  scans), 3 (the absorbances, float32, 29,869), 27 (history text: "Collect Sample", "Background collected on Fri Dec
  11 13:30:44 2026 (GMT-05:00)", final format Absorbance, "Resolution: 1.000 from 400.0363 to 4000.0010", validation
  wheel 0, attenuation screen wheel None, bench serial ASB2211387, sample compartment Main), 102 and 103 (103,704
  bytes each = 25,926 float32: **the interferograms**, sample and background, saved because *Save interferograms* is
  on), 100 and 101 (their 24-byte headers), 105, 106, 128 and two of 130 (not decoded yet).
- So `Collect NumDataPts` (25,926 by DDE) is the **interferogram's** length, not the spectrum's points.
- The history's background time (13:30:44) is not the 13:28:33 the background's title showed: a second background
  since, or the history records something else: to see.
- The absorbance is again nearly flat (at most 0.059, at the noise below 410 cm-1): the sample barely in contact.

**The `.spa` is ftirt's read-back**: title, points, range, scans, background scans, resolution, final format and the
background's time in the history, all from the file OMNIC wrote, beside DDE's reads of the settings. The reader:
an established library (spectrochempy's `read_omnic`) against a short reader of these keys, to choose for the
installer's size (Nicola's rule).

**P1.12, 2026-12-11 14:16:33** (`-Collect "ftirt P1.12" -StopAfter 5`, Preview off): accepted (`ok`, 0.14 s),
MenuStatus Disabled from 0.2 s; `[StopCollect]` sent at 5.5 s, accepted (`ok`, 0.14 s, on a conversation of its own
beside the watch's); **MenuStatus Enabled at 6.2 s: STOP by DDE takes effect in under a second.** What OMNIC keeps of
a stopped collection (a partial spectrum, none, a dialog): to see. So `Instrument.stop_now` is `[StopCollect]`.

**The Macros\Basic User's Guide (2307, `OMNIC_Macros_Basic_UG`, read 2026-12-11: chapter 9 and the Open Experiment
task in full; the rest searched for preview, experiment, LoadParameters, DDE, Result Error and prompt).** It does not
list OMNIC's DDE commands and parameters (it sends to the Macros\Pro User's Guide), but:

- Its *OMNIC DDE* task has a **Find** button that searches every parameter and command OMNIC knows, by part of the
  name: **how to find, on the PC, the parameter for Preview and the command that loads an experiment** (and their
  arguments).
- **Errors of a command sent without Invoke are kept in the parameter `Result Error`**, to read after it; `Result
  Current` is not that (it read `Error` all along). The bridge reads `Result Error` after each command.
- `Polling` returns at once and `MenuStatus CollectSample` stays Disabled until the collection is finished: the
  method found at P1.10, as documented.
- It says `Auto` goes with `Invoke`; `Auto` without `Invoke` worked here (P1.10): a difference to keep in mind.
- The *Open Experiment* task opens an experiment file with chosen parameter groups (Collect, Bench...); its DDE
  command (likely `LoadParameters`, from the DDE manual's list) to confirm with Find. A macro option, "Reset OMNIC
  Parameters When Macro Ends", puts OMNIC's parameters back: what ftirt's `restore` does by DDE.

**`SaveParameters` / `LoadParameters`, first test, 2026-12-11 14:28-14:32** (desktop, OMNIC restarted since: pid
17732): `[SaveParameters C:\Users\ferralis\ftir_probe\before.exp]` (Preview as found) and, after Preview was
unticked by hand, `[SaveParameters ...\ftirt_nopreview.exp]`: both `ok`; `[LoadParameters <file>]` of each: `ok`.
But both files are **identical and empty**: 560 bytes, "Spectral Data File" header, no title, no data keys (read in
the chat). **With a file name alone, `SaveParameters` saves no parameter group**, so the loads changed nothing:
Preview stayed unticked from the manual untick. `Result Current` read `None` after each command (it had read
`Error` after the refused ones). The groups (Collect, Bench, Search, Series in the DDE manual; "the groups you
select" in Macros\Basic's Open Experiment task) are to name in the command: next test with `Collect Bench`. **14:37: `[SaveParameters <file> Collect Bench]`: `ok`, `Result Error`
= `OK` (the clean answer to look for), but the files are again 560 bytes, both**: the groups are named otherwise, or
this command is not the one behind OMNIC's *Save Experiment As*. Next: ask OMNIC which experiment commands it knows
(MenuStatus has an entry per command, harmless to read) and try names for Preview's parameter; and the real `.exp`'s
size in `c:\my documents\omnic\param`.

**14:41-14:42** (read only): the real experiment files are **10-35 KB** (`iD7_ATR_Diamond KBr iS5.exp` 11,508 bytes,
`default.exp` 34,552): the 560-byte files are empty. MenuStatus answers for `ExperimentSetup`, `LoadParameters`,
`SaveParameters`; not for `OpenExperiment`, `SaveExperiment`, `SaveExperimentAs`, `OpenParameters`. None of
`Collect Preview`, `PreviewMode`, `PreviewData`, `PreviewCollection`, `UsePreview`, `ShowPreview`, `DataPreview`
exists. The DDE manual (Caltech copy) then gave both answers:

- **Preview is `Collect SurveyScan`** ("the state of the Preview Data Collection option", True or False; not the
  850 group's SurveyScan, a step-scan setting). **So ftirt turns Preview off by DDE** like any setting (P1.4), and
  puts it back at the end: no experiment file needed.
- `LoadParameters [<Filename>] [Series] [Search] [Collect] [Bench] [KeepBkg]` (no group: all) and `SaveParameters
  [<Filename>] [Series] [Search] [Collect] [Bench]` (no group: all; a new file gets all groups). Our commands
  followed it, yet OMNIC 9.13 wrote empty files: **`SaveParameters` does not work here as documented**. **ftirt
  does not rely on it**: `restore` writes back each setting it changed, read before the request (P1.4's way).
  `LoadParameters` of a real experiment file is untested (not needed now).

**`Collect SurveyScan` by DDE, 2026-12-11 14:44-14:47**: read `FALSE` (Preview off since the earlier tests);
poked `TRUE` (`ok`, read back `TRUE`), `FALSE` (`ok`, `FALSE`), `TRUE` (`ok`, `TRUE`): set and read back exactly,
OMNIC writing the value in capitals; left `TRUE`, as the facility had it. Still to see: a collection with
`SurveyScan` set `FALSE` by DDE goes without the preview (P1.13), and Expt Set shows what DDE set.

**P1.13, first try, 2026-12-11 14:47:56-14:53:23** (OMNIC pid 17732): `SurveyScan` poked `FALSE` (`ok`, read back
`FALSE`); `[CollectSample "ftirt P1.13" Auto Polling]` **refused at once** (`NOTPROCESSED`, 0.00 s; `Result Error`
`OK`); MenuStatus Enabled for the whole 300 s watch; `SurveyScan` put back `TRUE` (`ok`). Changed since P1.10 passed
(14:10, pid 15996): **OMNIC restarted** (maybe no background in memory, which `Auto` cannot prompt for), and the
**empty `.exp` files loaded** three times (14:29-14:32), which may have left collection settings odd. Next: reload
"iD7 ATR - Diamond", collect a background by hand, read the settings, then the same sequence. If it collects, the
bridge checks for a current background (and never loads an empty experiment) before a collection; if not, setting
`SurveyScan` by DDE is the cause.

**14:56** (OMNIC restarted again: pid 4720, window "[Collect Background]", a background collection running):
FinalFormat `%Transmittance` (`default.exp`'s, not the iD7 experiment's Absorbance: OMNIC came back with its default
experiment); MenuStatus CollectSample `Disabled`, so `-Collect` sent nothing (the idle check held). **`SurveyScan`
was poked `FALSE` and `TRUE` (`ok`, read back) while the background was being collected**, though the DDE manual
says collect parameters cannot be set during a collection: **OMNIC does not refuse it, so the bridge never sets
anything while MenuStatus reads busy.**

**P1.13 passed, 2026-12-11 14:59:42-15:03:22** (pid 4720, experiment "Default - Transmission" (`default.exp`), a
background collected by hand at 14:55:04 in this OMNIC): `SurveyScan` poked `FALSE` (read back `FALSE`);
`[CollectSample "ftirt P1.13" Auto Polling]` accepted (`ok`, 0.15 s, `Result Error` `OK`), **no preview, no dialog**;
MenuStatus Disabled from 0.2 s, **Enabled at 97.4 s**; a spectrum "ftirt P1.13" in OMNIC (flat about 100 %T: the
crystal empty); `SurveyScan` put back `TRUE`. **The whole sequence of a ftirt study works by DDE alone.** The 14:48
refusal came in an OMNIC just restarted, with no background collected and after the empty `.exp` loads; a background
collected in the fresh OMNIC cleared it. Which of the two caused it is not known: the bridge guards against both (no
empty experiment loaded; a current background checked before a collection). After a restart OMNIC opens
`default.exp` (Transmission, %Transmittance), not the facility's iD7 experiment: the bridge reads which experiment is
loaded and sets every parameter a study depends on. Next: the same command with Preview off, each poll logged to a file.

### 1.4 Direction: route A, decided 2026-12-11 (P1.3-P1.13 passed)

**What step 6 established, for step 7** (all on the iS5's PC, OMNIC 9.13.1256, by `tools/dde_check.ps1`):

| Need | How, by OMNIC's own DDE (service `OMNIC`, topic `Spectra`) | Probe |
|---|---|---|
| Where | a bridge in OMNIC's desktop session (session 8, an RDP session), started at logon; not over SSH; UAC off, so no elevation question | P1.2, Q4 |
| Connection | **one conversation kept open** (a conversation per request crashed the client after 40-50 s); string handles made once | P1.10 crash, -Poll |
| Read a setting | request `Collect <Parameter>` (NumScans, Resolution in cm-1, FinalFormat, BackgroundHandling, SurveyScan...) | P1.3 |
| Set a setting | poke the item, then read it back (exact; values as OMNIC writes them, e.g. `TRUE`); never while busy (OMNIC does not refuse) | P1.4, P1.13 |
| Preview off | `Collect SurveyScan` = `FALSE` for a collection, put back after | P1.13 |
| Collect | execute `[CollectSample "<title>" Auto Polling]`, the string as **Unicode** (ANSI arrived garbled); then `Result Error` (`OK`) | P1.10 |
| Busy / done | `MenuStatus CollectSample` Disabled while collecting, Enabled at the end (`Result Current` is no status) | P1.10, P1.13 |
| Stop | execute `[StopCollect]`: idle again within a second | P1.12 |
| Read back | `[Export "<file>.spa"]` (and `.csv`), then the `.spa`'s header and history: title, points, range, scans, background scans, resolution, format, background time | P1.11 |
| Timing | OMNIC's estimate plus about 5 s (1:32 + 5 s at 32 scans, 1 cm-1) | P1.10 |
| Not usable | `SaveParameters` (writes empty files on 9.13): `restore` writes back each setting changed, read before the request | 1.3.1 |

Open for step 7: whether a current background exists, and which experiment is loaded, by DDE (parameter names to
find); the bridge's language (Python with ctypes on Windows' DDEML, as `dde_check.ps1`'s C#, inside the installer's
Python); what a stopped collection leaves in OMNIC.

Was proposed:

Both routes keep GUIDE.md's shape: a **bridge in OMNIC's desktop session**, started at logon (as dsxt's), which the
runner and the session window talk to; nothing else reaches OMNIC; `Instrument` keeps its few verbs.

- **Route A, OMNIC's own DDE answers** (GUIDE tier 2 at its best): the bridge holds one DDE conversation. Settings are
  set and read back by item (GetOMNIC/SetOMNIC); a collection is `CollectSample "<title>" Auto Polling` (Auto: no
  prompts) with `MenuStatus CollectSample` watched to its end; `StopCollect` for STOP; `Export` of the spectrum to
  ftirt's folder. Macros\Basic is not needed for ftirt's own work.
- **Route B, no DDE** (as ls6t with LabSpec's scripts): one fixed OMNIC menu item, "ftirt", runs the macro at one fixed
  path. Per run, the bridge puts the run's macro there (written by ftirt if Q7 allows, otherwise one of a set of
  prebuilt macros copied in), looks up the item's command id by its label each time (ids change when menus are edited),
  posts `WM_COMMAND`, and follows the run by the files the macro writes (a marker at each step, the `.spa`, an export of
  the parameters it used); the `.spa`'s header is the read-back. STOP is whatever P1.9 finds.

Either way ftirt keeps its own experiment file (preview off, prompts off, its parameters), loads it at the start and
puts the person's experiment back at the end (`restore`), and refuses to start while OMNIC shows a dialog or collects.

## 2. The study kinds

Decided with Nicola, 2026-12-11 15:18 (proposal in the chat, his answers):

| Kind | What | Keys (units) | Go-ahead | Who |
|---|---|---|---|---|
| `background` | collect a background; it replaces OMNIC's current one | `scans` (count), `resolution` (cm-1), `title` | **yes**: "is the crystal clean and empty?" | users (default kinds) |
| `spectrum` | collect a sample spectrum, read back from the `.spa` OMNIC exports | `title`, `scans`, `resolution` (cm-1), `format` (`absorbance` or `transmittance`) | **yes**: "is the sample on the crystal, the pressure arm down?" | users (default kinds) |
| alignment, laser calibration, diagnostics, bench settings | **admin only** (Nicola: ftirt should do or help with them for the admin) | built 2026.12.11.43 as `diagnostics`, `alignment`, `bench` (section 2.3); laser verification still to probe | yes | the instrument's admin, never a facility user (labt's `kind_errors` hook refuses them to users whatever the policy) |

- **The go-ahead is asked before every collection**, not once per request: one sample on the crystal at a time, so a
  request with two samples needs a person between them (my reading of Nicola's "yes"; once per request is a small
  change if he meant that). The question names the study, its title, scans, resolution and time.
- **Resolutions: 0.8, 1, 2, 4, 8, 16, 32 cm-1**, OMNIC's Resolution list on this iS5 (Nicola's screenshot,
  2026-12-11 15:56). Expt Set's Collect tab showed what `ftirt instrument` read (32 scans, 1, %Transmittance, Preview
  on; Default experiment): phase 1's first check.
- **Defaults: resolution 1 cm-1, 32 scans** (the facility's iD7 experiment), format Absorbance; the profile holds
  them, with the resolutions allowed and the most scans. The admin may lower per account: the longest study, the
  most scans (labt `Limit`s).
- **Every collection** sets, by DDE and read back: Preview off (`Collect SurveyScan` FALSE), scans, resolution,
  format; collects with `Auto Polling`; follows `MenuStatus`; exports the `.spa` (and `.csv`) into the request's
  folder and reports what its header says (title, points, range, scans, background scans, resolution, format,
  background time) beside what was asked: a difference makes the result unreliable, with the reason. **`restore`
  writes back every setting it changed** (read before the request). It never sets anything while OMNIC is busy.
- **Time**: OMNIC's estimate at 1 cm-1 is 92 s for 32 scans (2.9 s a scan) plus about 5 s (P1.10, P1.13); other
  resolutions scaled by 1/resolution (the scan's length) until measured.
- **The `.spa` reader**: a short reader of the keys used (2 header, 3 data, 27 history; `ftir_translator/spa.py`)
  rather than spectrochempy's `read_omnic`, whose dependencies would weigh on the installer for three keys (Nicola's
  rule allows dropping a heavy library where its size is not worth it).

### 2.0 The admin's part: what OMNIC offers (read only, 2026-12-11 15:41, `dde_check.ps1 -Items`, pid 4720)

- **Commands this OMNIC has** (MenuStatus answers `Enabled`): `AutoTune` (alignment: Result Current ends "Auto
  alignment complete" or "Auto alignment stopped"; the DDE manual says Collect NumScans 1 first), `StartBenchAlign`,
  `LaserAdjustment`, `RestartServo`, `ExperimentSetup`, `GtDetector`, `GtBeamsplitter`; **not** `ResetBench`.
  Their syntax beyond AutoTune's is not in the copy of the manual read.
- **Bench settings, read by DDE**: Gain `1.000000`, Aperture `100.000000`, Velocity `0.474700`, Source `IR`,
  BeamSplitter `KBr`, BeamPath `FrontMain`, ADC `24`, HighCutoff `4000.000000`, LowCutoff `400.000000`,
  BidirectionalScan `0`, RapidScanState `0`, Detector `DTGS KBr`.
- Next, each with Nicola's yes and a person at the PC: `AutoTune` (NumScans 1, then put back), watched by
  `dde_check.ps1 -Exec "[AutoTune Polling]"`; the Diagnostic tab's readouts to name; then the others.
- **`AutoTune` by DDE, 2026-12-11 15:45:21-15:49:23** (Nicola at the PC): NumScans set 1 (read back), then
  `[AutoTune Polling]` accepted (`ok`, 0.08 s, `Result Error` OK); **Result Current reports the stages**:
  "Initializing bench alignment" (0.1 s), "Maximizing laser signal" (1.1-63.8 s), "Fine interferogram alignment"
  (66.4-222.9 s), **"Auto alignment complete" at 228.1 s**, with MenuStatus CollectSample Disabled throughout and
  Enabled at the end; NumScans back to 32. So **alignment is an admin kind**: NumScans 1 and back, AutoTune with
  Polling, its stages reported as it goes, the end by MenuStatus and "complete" or "stopped" in Result Current
  (about 4 min).

### 2.1 For labt: the desktop-session bridge (adopted from labt 2026.12.10.21: 2026.12.11.27)

ftirt needs what dsxt built for itself: a process in the instrument software's desktop session (DDE, like UI
Automation, does not cross sessions: P1.2), a file protocol for commands and answers (dsxt's `cmd_<seq>.json` /
`res_<seq>.json`), a heartbeat, and its start at logon (an Interactive scheduled task: `tools/dde_desktop.ps1`
shows it works from SSH). That is the same in every translator whose instrument software lives on a desktop, so by
GUIDE.md section 1 it belongs in labt (dsxt's `bridge.py` / `bridge_client.py` as the start), with each translator
giving only its verbs. **Proposed to labt's chat (2026-12-11)**; until labt has it, ftirt talks DDE directly when
it runs in OMNIC's session (`ftirt-mcp` or the CLI started on the PC's desktop), which phases 1-3 need, and says
what is missing when it runs elsewhere (over SSH).

**Adopted, 2026.12.11.27** (labt 2026.12.10.21's `lab_translator.bridge`, from dsxt's): `ftirt bridge` serves, in
OMNIC's desktop session, OMNIC's verbs and nothing lower (`instrument.bridge_verbs`: status, settings, busy,
dialogs, running (tier 0); apply, stop, export (1); start, launch (2)), with the heartbeat's view of OMNIC
(`bridge_info`); it holds the DDE conversation (one per thread, forgotten when OMNIC stops answering, so a restarted
OMNIC is found again) and starts OMNIC when a request finds it closed. Everything else (runner, MCP server, CLI, over
SSH too) reaches OMNIC through `OmnicBridge` (`Client("ftirt", folder).call`); a collection is still followed from
the runner (busy, stop), so STOP reaches OMNIC between polls. The folder: `~/ftirt/bridge`, or the facility's
`live\bridge` (shared by every account). `ftirt bridge start` starts it in OMNIC's session from SSH (labt's
`winsetup.start_in_desktop`: an Interactive scheduled task, `pythonw`, no window), `ftirt bridge at-logon` at each
log-in (`register_at_logon`; the installer's, step 9), `ftirt bridge remove`; it ends when the setup asks, after a
running request has put the set-up back (`end_when_free`). `FTIRT_BRIDGE=off`: DDE from the process itself, in
OMNIC's session (debugging). 26 tests (5 through a bridge serving the simulated OMNIC).

### 2.1b OMNIC started by ftirt (decided 2026-12-11 15:48, Nicola: "Start it would be good")

ftirt needs OMNIC open: its DDE server exists only while omnic32.exe runs, in a logged-on desktop session of the same
account (disconnecting Remote Desktop keeps it; logging off closes it). **A request that finds OMNIC closed starts
it** (2026.12.11.23): from the profile's `omnic.exe`, else the path ftirt last saw OMNIC run from (kept in
`~/ftirt/omnic_exe.json`), else Windows' App Paths, else `C:\Program Files (x86)\omnic\omnic32.exe` (where it
runs on the iS5's PC: Nicola, 15:51); then waits until it answers, idle (`omnic.start_wait_s`, 180 s),
or refuses the request saying why. A status read (`ftirt instrument`) never starts it. `omnic.start: false` turns
it off. A freshly started OMNIC opens `default.exp` and has no background: ftirt sets every parameter itself, and a
spectrum needs a background first (the chat's instructions say so). Running in another session: reported, nothing
started. To check at the PC: the path, OMNIC's start-up time, and any dialog it shows when it starts.

**First start by ftirt, 2026-12-11 15:58:31** (request `20261211_155831_514_55e4`, `ftirt run examples\studies.json`,
OMNIC closed): OMNIC came up in **about 8 s** and showed **"Smart Accessory Change"** ("Accessory inserted: ID7";
"Multiple experiments for accessory, select one": iD7 ATR - Diamond, `iD7_ATR_Diamond KBr iS5.exp`; OK, Cancel).
Open, it keeps OMNIC busy, so ftirt waited ("OMNIC running?") and touched nothing. **Decided with Nicola (16:00):**
(1) a person answers it, and ftirt says which dialog waits: it reads the titles of OMNIC's other windows, read only
(2026.12.11.26: the request's stage, `ftirt instrument`'s `dialogs`, the refusal when the wait ends); (2) to try:
configure OMNIC so it does not ask, with one experiment for the iD7 (several are registered:
`iD7_ATR_Diamond KBr iS5.exp`, `iD7_ATR_Diamond ZnSe iS5.exp`, `iD7_ATR_Ge.exp`, `iD7_ATR_ZnSe.exp`).

**Only the diamond crystal is used on this iD7** (Nicola, 2026-12-11 16:03): the Ge and ZnSe experiments are not
needed, so option (2) moves `iD7_ATR_Diamond ZnSe iS5.exp`, `iD7_ATR_Ge.exp` and `iD7_ATR_ZnSe.exp` out of
`C:\my documents\omnic\param` into `param\other_iD7` (moved, not deleted) and leaves `iD7_ATR_Diamond KBr iS5.exp`
alone. **If a Ge or ZnSe crystal is ever used:** move those files back; OMNIC then asks "Smart Accessory Change" again
at each start, which ftirt reports and waits for (a person answers it); and ftirt's studies would need the crystal
named (a key, its experiment's parameters and limits, the go-ahead's question naming the crystal to fit): not built,
since only diamond is used now.

### 2.2 Built (2026.12.11.20, on the simulator)

`dde.py`, `omnic.py`, `spa.py`, `instrument.py`, `studies.py`, `runner.py`, `profile.py`, `facility.py`: the kinds,
limits, go-ahead and read-back above; 17 tests on the simulated OMNIC (a test per kind and per limit, the go-ahead
before each collection, STOP during one, a busy OMNIC refused, a spectrum without a background failing with
OMNIC's reason, a read-back that differs marked unreliable, a title that would carry a DDE command refused). The
`.spa` reader read the P1.11 file as OMNIC wrote it (title, 29,869 points, 32 scans, 1 cm-1, Absorbance,
background 13:30:44). Not run on Windows yet: `dde.py` is the C# of `dde_check.ps1` in Python, to check at phase 1
(`ftirt instrument` on OMNIC's desktop). Open: the current background and the loaded experiment by DDE (names to
find), what a stopped collection leaves, the admin's kinds (alignment, laser calibration, diagnostics, bench:
their DDE commands to probe), the bridge (2.1). `.github/workflows/release.yml`'s client title and keywords are a
person's edit (GUIDE.md, pitfalls).

### 2.3 The admin's kinds (built 2026.12.11.43, on the simulator)

Nicola (15:41): ftirt should do or help with alignment, laser calibration, diagnostics and bench settings, for the
admin. Built as three kinds, never a facility user's (`facility._kind_errors`: refused whatever the policy lists;
`study_format` hides them from a user); in single mode (the PC's own account, its SSH entry) and for an admin they
are offered:

| Kind | What it does | Go-ahead | From |
|---|---|---|---|
| `diagnostics` | read only: OMNIC (reachable, busy, dialogs, settings), the Bench group (gain, velocity, aperture, source, beamsplitter, detector, beam path, ADC, cutoffs; an item OMNIC refuses is listed, not a failure), and the background check's reference: its interferogram (key 102) max, min, peak to peak, centerburst point, age, against OMNIC's acceptable range for gain 1 (the profile's `diagnostics.signal_range`, 1.0-9.8 from the Bench tab at 16:57) | no | 15:41 (Bench items), 16:06-16:24 (key 102: 1.00 clean, 0.91 film on), 16:57 (the Bench tab: Max 0.97, "Outside acceptable range: 1.0 - 9.8 (Gain:1)") |
| `alignment` | NumScans 1, `[AutoTune Polling]`, Result Current's stages into the request's stage as they change, idle at the end; "complete" or the request fails; NumScans put back by the request's restore | yes (nothing on the crystal, the arm up, the sample area closed) | 15:45-15:49 (228 s) |
| `bench` | Bench Gain and/or Velocity, each from the profile's `bench.gains` / `bench.velocities`, poked and read back; kept (the admin's choice) until OMNIC restarts and opens default.exp again | no (nothing moves) | 15:41 (values), 16:57 (the Bench tab: Gain and Optical velocity have dropdowns; Aperture has none) |

**To check at the instrument (TESTING.md phase 6):** the Bench item names (`Bench Gain`, `Bench Velocity`, ...: the
15:41 read used the group name and these); the lists against the Bench tab's dropdowns (gains 1, 2, 4, 8; velocities
0.1581 ... 1.8988 are OMNIC's usual ones, not yet seen on this iS5); whether `[StopCollect]` stops AutoTune (ftirt
sends it on STOP and reports what Result Current says); the signal verdict against the Bench tab's Max.
**Laser verification is not a kind:** `LaserAdjustment` answers Enabled in MenuStatus, but what it opens (a dialog,
a standard in the beam?) is not known; a probe with a person at the PC first (TESTING.md F5). The Diagnostic tab
(16:57) also shows *Reset Bench* (no DDE command: `ResetBench` refused), *Verify Smart Accessory*, and "Last
verified: Nov 23, 2026" for the laser (where OMNIC keeps that date: to find, then `diagnostics` can report it).
Also seen at 16:57: the bench is in `Default - Transmission` (Accessory None) while the iD7 ATR is on, so OMNIC's
range is the transmission one; the iD7 experiment (`iD7_ATR_Diamond KBr iS5.exp`) may set another gain or range.

### 2.4 The installer and the facility (step 9; 2026.12.11.43)

**The installer** (`installer/`, dsxt's model): `ftirt-setup-<version>.exe`, per machine in `C:\Program Files\ftirt`
with its own Python (python.org's embeddable 3.14), every package as Windows wheels (numpy, mcp, labt and theirs,
pywin32 for mcp), Tk copied from a full Python of the same version (labt's session window). `ftirt` and `ftirt-mcp`
on the machine's PATH; the Start menu for every account: ftirt bridge, ftirt session, ftirt PowerShell, the guides,
Connect from another computer; the admin page and Uninstall for administrators only. Sections, my choices marked:
- ~~the bridge at every log-in, on by default~~ (.43-.44; **replaced in .46**: Nicola, 19:03, "rather than running
  the bridge separately (and worse, asking in the installer) ... it should run within the session as in dsxt": the
  bridge now runs in `ftirt session`'s window, single mode too, and the installer offers "Start the session at log-in",
  off by default, as dsxt's; see 2.5);
- the firewall rule for 8913 (on, as dsxt's);
- **"Make this a facility PC (ftirt admin init)", off by default**: an admin's choice, once; kept when the folder
  exists;
- the last page shows connect.txt and the guide, as dsxt's (.43-.44 offered to start the bridge).
Before replacing files it ends ftirt's processes (`ftirt-end.ps1`: `python\ftirt-exit` first, which the bridge,
the MCP server and a runner watch through labt's Lifecycle; a running request gets STOP and 60 s to put OMNIC back;
then the installation's own Pythons), and an ftirt started meanwhile ends at once (`ftirt-installing`, checked on
importing the package). `winsetup install`: imports, the MCP server, Tk, OMNIC's path, precompiling, PATH, and
`connect.txt` with `ftirt-mcp` on the PATH and the PC's full name (as dsxt's entry). Built and compiled here
(cloud, 18.4 MB, without the real Python and Tk: python.org is not reachable from it); the release workflow's
`installer` job builds it on Windows with Tk, installs it silently, runs the simulator (the bridge, a status, the
examples with their go-aheads from the command line), updates it over a running bridge, uninstalls it, and attaches
it to the release (`installer/release.yml`, copied into `.github/workflows` by a person: GUIDE.md section 9).

**The facility:** `ftirt session` now hosts the bridge when none serves (as dsxt's session hosts its own): a user who
starts a session at the PC has the bridge in their own desktop, where their OMNIC runs; it ends with the session,
after a running request has put OMNIC back (labt's `end_when_free`). After `ftirt admin init` the bridge's folder is
`C:\ProgramData\ftirt\live\bridge` and the background reference `live\background_reference.spa` (shared: one
instrument); a bridge started before must be restarted. One limit seen in the design, not yet at the PC: two
accounts logged in at once (fast user switching), the first one's bridge serves, in its own desktop and its own
OMNIC; the session window shows whose bridge serves ("another (pid ...)").

### 2.5 The bridge in the session window (2026.12.11.46), and two notes for labt

**Decided (Nicola, 2026-12-11 19:03):** the bridge runs within the session, as in dsxt, not as a process of its own
(.43-.44 ran it windowless at log-in, a choice in the installer). `ftirt session` (session.py, from dsxt's) is the
bridge in a window in single mode: the bridge, OMNIC (reachable, busy, a dialog), the request with its go-ahead
question and STOP, the last steps, End session (a running request is stopped and puts OMNIC back first), Always on
top; one at a time (a second brings the first forward). On a facility PC `ftirt session` is labt's session window,
which hosts the same bridge (2.4). `ftirt bridge start` (SSH) now opens the session window, minimized, in the
account's desktop; `ftirt bridge` in a console stays for tests. The installer: no bridge shortcut; "Start the session
at log-in", off by default (as dsxt's); an update removes .43-.44's bridge shortcuts. Logging off ends the session and
its bridge, as it ends OMNIC (both live in the desktop session; DDE does not cross it): disconnect or lock instead.

**For labt (the template and GUIDE.md):**
1. **The bridge belongs in the session window, not beside it.** labt 2026.12.10.21's desktop-session bridge is
   started by `<tool> bridge start` / `at-logon` (scheduled tasks), and the template's GUIDE leaves where it runs to
   the translator; ftirt first ran it windowless at log-in, a choice in its installer, which Nicola rejected: a
   person at the PC should see the bridge, the request and STOP in one window, and End session ends both. dsxt's
   session.py (and now ftirt's) is the pattern: the bridge served in a thread of the session window
   (`Bridge.serve_in_background`, `kind="session"`), labt's facility session window hosting it the same way
   (`sessionui.main(..., close_extra=...)` to stop it with the session, `end_when_free` so a running request puts the
   instrument back first), `bridge start` over SSH opening that window rather than a bare bridge. Worth a generic
   session window in labt (the rows a translator fills: its instrument's line; the bridge's, the request's, STOP,
   End, Always on top are the same in every translator) and a section in GUIDE.md and the template.
2. **Build the infrastructure first, not last.** In ftirt the installer, the session window, the chat over SSH
   (`connect`), the facility pieces and the release workflow came after phases 1-4 were run by hand (PowerShell
   probes, a pip install, commands typed at the PC). Building them as soon as the template is generated was possible
   (dsxt's and phnt's are near drop-in: an afternoon here, most of it renaming) and would have been highly convenient:
   every test after that runs from a chat on the Mac or over RDP, an update is one setup that ends what runs and puts
   the instrument back, the session window shows the bridge and STOP at the PC, and the Windows CI found two
   platform bugs before the PC did. The template's step order (NEW_TRANSLATOR.md: installer and facility at step 9,
   after the phases) should put the installer, the session window and the SSH entry right after step 5, on the
   simulator, and run the phases through them.

**What labt did with them (2026-12-11 evening):** note 2 is in labt 2026.12.10.22 (the template ships the installer
and the bridge; NEW_TRANSLATOR.md step 6 the installer, step 7 the bridge), with the setup code ftirt and instront
had in common moved into labt's `winsetup`. 2026.12.10.22's template still ran the bridge on its own (a Start menu
entry, a log-in section); note 1 is labt's 2026.12.10.23, in progress (`bridge.Host`, the generic single-mode
session window `sessionui.single_main`). **ftirt, .46:** labt 2026.12.10.22 pinned; its `winsetup` helpers replace
ftirt's own copies; the runner's fix (every study a STOP kept from starting has a result). **Next, when labt .23 is
tagged:** ftirt's session.py gives way to `bridge.Host` and `sessionui.single_main` (ftirt keeps its OMNIC row).

### 2.6 Two more notes for labt (2026-12-11 21:50, 22:30)

1. **A request's order can be lost on the way from a chat.** `{F2_diag_at_gain2, F2_gain1, F2_diag_after}` reached
   ftirt as `{F2_diag_after, F2_diag_at_gain2, F2_gain1}` and ran in that order (alphabetical); ftirt keeps the order
   it receives, so the names were sorted between the chat and `ftirt-mcp` (the app, or the MCP transport: not
   found). Any translator whose studies depend on one another (a background before a spectrum, a move before an
   image) is exposed. ftirt 2026.12.11.49: `run_studies(studies, order=[...])`, checked (each name once), and
   study_format's conventions and the MCP instructions say to give it. Worth the same in labt's template
   (`requests.create` already stores an order) and in labt-client's `run_studies`.
3. **`sessionui.main` takes no "minimized"** (E3, 2026-12-12 00:53): a translator's log-in shortcut starts its session
   minimized (`--minimized`, and the shortcut's own SW_SHOWMINIMIZED, which Tk ignores); on a facility PC the
   translator hands over to labt's window and the flag is lost: a full window at every log-in. ftirt 2026.12.12.50
   iconifies the window at the panel's first `view()` (`tkinter._default_root`); a `minimized=` for
   `sessionui.main` would serve every translator (dsxt's and instront's log-in shortcuts too).
4. **labt 2026.12.10.23's template repeats the .48 slowdown** (2026-12-12 01:20, while ftirt moved onto it): the
   template's `session.Panel.rows` calls `instrument.connect().status()`, from `view()`, on the window's Tk thread,
   while the bridge serves in the same process. Its docstring says to read the heartbeat instead, but the code does
   not: a translator over DDE (ftirt's OMNIC) slows the whole desktop with it (section 3, 2026-12-11 21:25), and any
   translator waits behind a running verb. ftirt's `session.Panel.rows` reads the heartbeat (`omnic_text`); the
   template's should too. And .23's `sessionui.main` (the facility window) still takes no `minimized` (note 3).
2. **A Tk panel's `view()` must never wait** (the .48 slowdown, section 3): it runs on the window's thread every
   second; anything it shows comes from the heartbeat or a cache. Worth a line in `sessionui`'s docstring and in the
   template's facility_session.

## 3. Phases at the instrument

Each phase's tests are in [TESTING.md](TESTING.md) (as dsxt's): what to do, what to look at, what counts as passed,
and the result. Phases 1-3 passed (below; A4 and C5, STOP during a collection, still to run); phase 4, a chat over
SSH (`ftirt connect`, as `phnt connect`), and phase 5, the facility, next. The records below are in the order run.

**First read, 2026-12-11 15:35** (before the phases were written): `ftirt instrument` (2026.12.11.20, a `.venv` of
Python 3.14 on the FTIR PC, in OMNIC's desktop session): `reachable: true`, not simulated, `busy: false`, settings
32 scans, 1.0 cm-1, `%Transmittance`, Preview on (OMNIC in "Default - Transmission" since its restart). **`dde.py`
works on Windows at its first run.** On this PC PowerShell runs no scripts (`.venv\Scripts\activate` refused):
the environment's programs are called by their path.

**The first full request on the iS5, 2026-12-11 15:58:31-16:13** (`20261211_155831_514_55e4`, `examples\studies.json`,
2026.12.11.24-.26 by DDE from the process, before the bridge; Nicola at the PC, answers by `ftirt confirm`):
OMNIC started by ftirt (about 8 s; its Smart Accessory Change dialog answered by hand); **`bkg`: 97.2 s**, Preview
off, 32 scans, 1 cm-1 set and read back; **`film` ("PET film"): 96.1 s (estimate 97 s), `reliable: true`**: the
`.spa` holds title PET film, 29,869 points, 4000.001-400.0363 cm-1, 32 scans, 32 background scans, 1 cm-1, Absorbance,
background 16:08:15 (ftirt's, minutes before); absorbance 0.011-0.222 (the sample in contact); `film.spa` and
`film.csv` in the request's folder; OMNIC's settings put back (Default experiment: %Transmittance, Preview on); go-
aheads waited 381.7 s and 204.5 s (a person at the PC); 885 s in all. **The whole path works on the instrument**:
start, go-ahead per collection, collection, read-back, restore. The phases (step 8) to write and run through the
bridge next.

**The bridge on the iS5's PC, 2026-12-11 16:14-16:17** (2026.12.11.27-.29): `ftirt bridge start` from a desktop
PowerShell registered and started the task "ftirt bridge" (Running for WIN\ferralis; `pythonw -m
ftir_translator.cli bridge`, folder `C:\Users\ferralis\ftirt\bridge`); `ftirt instrument` on the desktop answered
through it (`bridge.log`: `status ok 0.01s from brkrspc-ftir`); **over SSH from Nicola's Mac**
(`ssh ferralis@brkrspc-ftir ...\Python314\Scripts\ftirt.exe instrument`): **`reachable: true`**, OMNIC's settings
read: what P1.2 could not do. Over SSH `ftirt` is not on the PATH (pip's Python314\Scripts is on the desktop's only):
the full path, or that folder on the account's PATH, until the installer (step 9) puts the commands on the
machine's PATH.

**A full request over SSH, through the bridge, 2026-12-11 16:18-16:27** (Nicola's Mac, `ssh ferralis@brkrspc-ftir
...\ftirt.exe run|confirm|study-status`): `20261211_161814_834_9bc7`: the background was collected with the sample
still on the crystal (the go-ahead answered "yes" from SSH without looking): its spectrum's go-ahead answered "no"
(skipped), the request ended, OMNIC's background spoiled until the next. **`20261211_162246_210_f16a`**: background
98.6 s (16:24:44), spectrum "PET film" 97.8 s, `reliable: true` (the `.spa`: 29,869 points, 32 scans, 1 cm-1,
Absorbance), settings put back, go-aheads answered in 21 s and 25 s, 244 s in all. **The path works from SSH end to
end.** But its absorbance is nearly flat (-0.037 to 0.011, against 0.22 at 16:13): **no sample on the crystal**
(Nicola, 16:27: the go-ahead answered "yes" from SSH, the sample not put on). Twice in ten minutes a remote "yes"
did not match the crystal: the reason for the two checks below. Each `ssh` line returns at once; the request runs on the PC by itself (Nicola took that
for "not running" at first).

Two checks to add (proposed to Nicola, 16:22 and 16:27): **a background compared with the last good one** (an empty
diamond-ATR single beam has a known shape; a sample on the crystal adds bands: the 16:18 mistake), and **a spectrum
with no band above a threshold flagged** (nothing in contact), each a warning in the result with its reason;
`answer_in`'s "(at the PC)" for the command line is wrong over SSH: to say "the command line, as this account".

**The flat-spectrum check, 2026.12.11.32** (Nicola: "Go ahead", 16:27): `checks.py`; a spectrum whose absorbance
spans less than the profile's `collect.flat_absorbance` (0.02) between 650 and 4000 cm-1, outside diamond's band
(1900-2300) and the noisy edge below 650, gets a warning in its result ("the spectrum is flat ...: was the sample on
the crystal, the pressure arm down?"), with `absorbance_span`; it stays `reliable` (an odd sample may be flat).
Calibrated on the P1.11 `.spa` (the sample barely in contact): span 0.035, not flagged; an empty crystal's noise:
about 0.005, flagged. `answer_in` now says "the command line, as this account: at the PC or over SSH". The
background check waits for a probe: OMNIC exporting the background itself (`[DisplayBackground]`, then `[Export]`).

**The background exported, 2026-12-11 16:29:58-16:30:03** (`dde_check.ps1 -Exec`, OMNIC pid 12568, the one ftirt
started at 15:58): `[DisplayBackground]` (`ok`, `Result Error` OK) put the current background in OMNIC's window,
selected; `[Export C:\...\bkg_export.spa]` (`ok`) wrote it: title "Background, Fri Dec 11 16:24:44 2026", 29,869
points, 4000.001-400.0363 cm-1, 32 scans, single beam 0.107-16.195 (as OMNIC's axis), history "Laser frequency
normalized ...". **So ftirt can export each background it collects and compare it.** OMNIC's window (Nicola's
screenshot) held the 16:18:59 background (the sample on the crystal) beside the clean 16:24:44 one: alike except
around 1000-1300 cm-1, where PET absorbs. To calibrate the check: that one and a clean one exported (asked).

**The background check calibrated, 2026-12-11** (the four backgrounds Nicola exported: 16:06, 16:18 with the PET
film left on, 16:23 and 16:24; each 29,869 points, 32 scans, 1 cm-1). Compared as absorbance, -log10(new/reference),
its range (0.5-99.5 percentile) between 650 and 4000 cm-1 outside diamond's 1900-2300 band:

| new vs reference | range | |
|---|---|---|
| 16:06 vs 16:24 (both clean, 18 min apart) | 0.0034 | clean |
| 16:23 vs 16:24 | 0.0 | the same background exported twice |
| 16:18 (film on) vs 16:24 | 0.209 | flagged; strongest at 1000-1150 cm-1 (0.23), PET's C-O bands |
| 16:18 vs 16:06 | 0.208 | flagged |

Leaving out the atmosphere (CO2, water) or smoothing changes neither much (clean 0.0016-0.002; film 0.203-0.208), so
the check uses the plain range. Threshold `collect.background_change` 0.02: six times the clean drift, a tenth of a
film's bands.

**The background check, 2026.12.11.34:** after each background, ftirt exports it (`[DisplayBackground]`, then
`[Export <request>/<name>.spa]`; the bridge verb `export_background`) and compares it with the last clean one,
`background_reference.spa` (a facility PC: `live\`, the instrument's, shared by every account; else `~/ftirt`). Over
the threshold: a warning in the result ("this background has bands against the last clean one ...: Was something on
the crystal? Collect the background again with the crystal clean before any spectrum"), `background_change`, and the
reference kept. Under it, or with no reference at these settings (another resolution or range): this background
becomes the reference. A warning, not a refusal, like the flat check: the go-ahead for the spectrum still comes from a
person, who now sees the warning first. A check that cannot run says why (`background_check: not done: ...`) and
fails nothing. Not yet run at the instrument: the next request's background is the first (it becomes the reference).

**The background check at the instrument, 2026-12-11 16:43-16:48** (request `20261211_164302_517_6f95`, 2026.12.11.34
through the bridge, restarted for the new verb with `ftirt bridge remove`, `ftirt bridge start`): two backgrounds, each
after a go-ahead from the command line. `clean` (crystal empty, 100.2 s): "no earlier background to compare at these
settings: now the reference". `film_on` (the PET film on, the pressure arm down, 98.6 s): `background_change` 0.489,
the warning ("Was something on the crystal? ..."), the reference kept. 301 s in all, OMNIC's settings put back
(%Transmittance, preview on). **Passed.** The film pressed down gives 0.49 against 0.21 at 16:18 (the film only laid
on): the 0.02 threshold leaves a wide margin either way. OMNIC's current background is now the film one: a clean one
collected after it (the check's second case, a clean background after a flagged one) is next.

**A clean background after the flagged one, then a spectrum, 2026-12-11 16:51-16:56** (request
`20261211_165111_551_233c`): `clean2` (the film off, 96.5 s) against the 16:45 reference: `background_change` 0.0072,
"clean: now the reference" (the film background had not replaced the reference). `film` ("PET film", pressed, 95.7 s):
`reliable`, absorbance range 0.474 (-0.057 to 0.613), no flat warning; the file's background time 16:53:10, the clean
one. 255 s in all. **Passed: both checks, at the instrument.** Clean drift was 0.0072 over 8 min (0.0034 over 18 min
at 16:06-16:24): still a third of the 0.02 threshold; worth watching over hours (the source, the room), but a wide
margin against a film's 0.2-0.5.

**For labt (2026.12.11.37):** `ftirt connect` (the Claude app's SSH entry for another computer and its check, written
to `connect.txt`) is the same in phnt (`connect.py`), dsxt (`winsetup.write_connect`) and now ftirt: every
translator needs it, so it belongs in labt's winsetup (`connect_entry(tool, module, on_path, python, target)`); until
then ftirt's own, modelled on phnt's (`ServerAliveInterval=30`, the check command).

**Phase 4, D1-D4, 2026-12-11 17:06-17:12** (`TESTING.md`): `python -m ftir_translator.winsetup check` on the PC: the
MCP server loads. `ftirt connect`'s check from the Mac (`ssh -T -x -o BatchMode=yes ferralis@brkrspc-ftir ...`) logged
in with the Mac's key and returned the instrument, reachable and idle, through the bridge. The PC's OpenSSH runs
commands in **PowerShell**: .37's quoted Python path followed by `-m` was a parse error; .38 leaves a path without
spaces bare (and uses `& "..."` in PowerShell when it has spaces). The entry in the Mac's Claude app (beside dsxt's,
ls6t's and phnt's) starts `ftirt-mcp` as the Python's module until the installer (step 9) puts `ftirt-mcp` on the
machine's PATH, as dsxt's does. Nicola, 17:12: "ftirt works fine". D5-D7 (rules, a request with STOP, OMNIC closed)
next, from that chat.

**Phase 4 from this chat, 2026-12-11 17:17-17:36** (`TESTING.md` D5, D6, C5):
- D5 passed: the format and limits as built (the chat worked out the scan ceilings from the estimate: 206 at 1 cm-1,
  165 at 0.8, 256 from 2); a study with a quoted title and 512 scans refused with both fixes (the time check runs
  once the other errors are fixed: by design).
- D6, `20261211_171926_877_2d2f`: background (0.0051 against the 16:53 reference: the new reference), then the film:
  reliable, absorbance range 0.454, 317 s, OMNIC's settings put back. An answer from the chat was refused (chat
  answers off): the refusal works; go-aheads answered at the PC.
- C5 passed, `20261211_172447_746_c9e6`: STOP from the chat 38.8 s into a spectrum; the request `stopped`, OMNIC idle,
  its settings put back. **What OMNIC keeps:** the partial spectrum, in its Collect Sample window frozen at 13/32
  scans, then in Window1, selected; no dialog.
- **Found: the next spectrum after a STOP failed**, `20261211_172651_236_8537`: collected (96 s), then `[Export]`
  refused, "This command cannot be used with the current number of selected spectra": OMNIC had made an empty
  Window2 active; Window1 held every spectrum and every background ftirt had displayed today, the stopped partial
  selected. The spectrum itself was not found. **Cause:** a spectrum collected over DDE goes to OMNIC's invisible
  window (InvisibleDDEWindow, Macros\Pro guide); `[Display]` moves it into the active window, selected (VT-IR
  Wizard, another OMNIC DDE tool, sends `[Display]` before each `[Export]`). ftirt had relied on OMNIC's selection.
  `[Display]` probed 17:34: accepted (`ok`); it had nothing to move by then, and `[Export]` wrote the selected
  partial (title "PET film STOP test"; the header says 32 scans: the scans asked, not done; the history says
  neither). Noise 3800-3950 cm-1: 3.83e-4 against 3.07e-4 for the 32-scan film (ratio 1.25: not conclusive).
- **2026.12.11.39:** `[Display]` before each spectrum's export; the exported title already must match (else
  `unreliable`); each background ftirt displays for its check leaves the window after its file is read
  (`[DeleteSelectedSpectra]`, only when the exported title starts with "Background"). The simulator now does what
  OMNIC did (the invisible window, the stopped partial selected). **To check at the instrument:** a normal spectrum
  (is it shown twice?), then STOP and a spectrum after it (exported, right title), and Window1 without backgrounds.
- Seen in Window1: the spectra titled "PET film" today are not all one material. 17:21's is polyethylene (CH2 at
  2915/2848, 1472/1463, 730/719; no carbonyl); the first, 15:58, is something else (broad 3300, strong near 1030).
  The ATR sees only the side touching the crystal.

**.39 at the instrument, 2026-12-11 17:41-17:52** (from the chat):
- **D7 passed**, `20261211_174138_920_b9e4`: OMNIC closed; a status read said not reachable (the reason is the
  bridge's stale conversation, "DDE error POSTMSG_FAILED": to say "OMNIC is not running"; A4 passed otherwise);
  the request started OMNIC and reported "Smart Accessory Change" until Nicola answered it; background (0.011
  against the 17:19 reference: the largest clean change yet, under 0.02), then "film D7": `[Display]`, then Export,
  its own title, reliable, range 0.422. **In the normal case `[Display]` shows the spectrum once** (Window1: "film D7"
  once).
- **C6 failed again**: STOP 40.3 s into "C6 to stop" (`20261211_174816_824_dbf2`), then "C6 after stop"
  (`20261211_174913_145_67c1`): collected 96 s, `[Display]` accepted, `[Export]` refused (no spectrum selected).
  OMNIC then: Window2 (new, empty) active; Window1 holds one background (17:43:24), "film D7", and **"C6 to stop" as
  a whole spectrum; no "C6 after stop"**. So after `[StopCollect]` OMNIC's next collection goes into the stopped
  spectrum's place under its old title (17:35's "PET film STOP test": 32 scans in its header, noise between 13 and
  32 scans') and leaves a new empty window active. `[StopCollect]` leaves OMNIC's collection open (its Collect Sample
  window showed Pause, 13/32), not ended. To find: how OMNIC ends a stopped collection (the GUI's Stop, a DDE
  command), or what ftirt does after a STOP so that the next collection is a new spectrum.

**OMNIC's own Stop, 2026-12-11 17:55** (Nicola, a manual collection, stopped at 2/32): the Collect Sample window
stays, the partial shown, the Pause button now **Continue**, and **"Add to Window1" with Add**. So Stop is a pause;
the collection ends when a person adds the partial (or, likely, closes the window). `[StopCollect]` leaves this same
state, which is why the next `[CollectSample]` went into the stopped spectrum (C6). **The fix:** after a STOP, ftirt
ends the paused collection as Add does (the partial kept in Window1, as a stopped study's record), then checks the
window is closed. To probe (reads, no dialogs): `MenuStatus` of candidate names for Add / Continue / ending a
collection, while a collection is paused.

**Probe while OMNIC's own Stop paused a manual collection, 17:56-17:57** (pid 14868): `MenuStatus Add` = Enabled,
`MenuStatus StopCollect` = Enabled, `MenuStatus CloseWindow` = Enabled; NOTPROCESSED (no such item): AddToWindow,
AddSpectrum, EndCollect, CancelCollect, AbortCollect, ContinueCollect, ResumeCollect, PauseCollect, CloseCollect.
`MenuStatus CollectSample` was **Disabled** in this paused state (after ftirt's `[StopCollect]` it read Enabled:
the two states may differ), so `dde_check.ps1 -Exec "[Add]"` sent nothing (its idle guard). **Next, at the PC:**
the state ftirt leaves: `dde_check.ps1 -Collect "stop probe" -StopAfter 10`, then `-Items "MenuStatus Add;MenuStatus
CollectSample"`, then `-Exec "[Add]"` and Window's list: the partial in Window1, the Collect Sample window closed,
then a collection after it as a new spectrum. If so, ftirt's STOP becomes `[StopCollect]` then `[Add]`, and C6 again.

**The installer at the PC, 2026-12-11 18:55-18:59** (2026.12.11.44, its release's `ftirt-setup`; the pip install
removed first: `ftirt bridge remove`, `pip uninstall ftir-translator`): installed with the Claude app closed: all
good (E0). Installed again with the Claude app running and connected: the setup ended the connections (ftirt-mcp
over SSH) and installed correctly (E2), as dsxt's and phnt's installers do. Next: E3 (a reboot: the bridge at
log-in), E4 (`ftirt admin init`), and phase 6 over RDP.

**E4 at the PC, 2026-12-11 21:10-21:25** (2026.12.11.47, over RDP): `ftirt admin init`, then ftirt session again: labt's
session window, as phnt's (the line with brkrspc-ftir...:8913, code, fingerprint, QR code; the FTIR; Yes / No; STOP;
End session), hosting the bridge. **But the whole desktop became slow while it was open** (windows slow to open; closing
it took seconds; after it, responsive again). Cause: labt's window polls `Panel.view()` every second on
its Tk thread; ftirt's view asked the bridge, in the same process, for OMNIC's status and waited up to 30 s; the bridge
opened a DDE conversation (a new one each time while OMNIC was closed); DdeConnect broadcasts WM_DDE_INITIATE to every
top-level window and waits for each, the session window included, which was waiting on the bridge; every other
program's DDE (Explorer opens files and programs by DDE) waited on that window too. **2026.12.11.48:** the view reads
the heartbeat only (no call to the bridge from the window's thread); no DDE conversation is opened while omnic32.exe is
not running in ftirt's session (psutil); psutil replaces `tasklist`. To check at the PC: the desktop's speed with the
session open, OMNIC closed and open. **For labt:** a translator's `view()` runs on the Tk thread every second, so it
must never wait on the instrument or the bridge; worth saying in sessionui's docstring and the template's
facility_session (instront's and dsxt's views to check too).

**F1-F4 and F6 at the PC, 2026-12-11 21:46-22:29** (2026.12.11.48, over RDP; the ATR's cover in place of the crystal,
which the go-ahead questions now name). Requests 20261211_214637_269_4ac2 (F1), _214648_015_b133 and _215036_758_9225
(F2), _215101_451_eb72 and _215457_948_abe5 (F3), _220058_238_b271 (F4), _222307_058_87ee (the full alignment after
it).
- **F1** (diagnostics): every bench item read (gain 1, velocity 0.4747, aperture 100, IR, KBr, DTGS KBr, FrontMain,
  ADC 24, 4000-400); the signal of the 17:44 background 0.9866 (centerburst 1525), "low"; the tab: Max 0.97,
  "Outside acceptable range: 1.0 - 9.8 (Gain:1)". Resolution reads 1.0: right (Expt Set "1.", its list 0.8, 1, 2,
  4, 8, 16, 32).
- **F2** (bench): gain 2 read back and shown on the tab, Max 1.95 (the gain is real); the tab's range line kept
  "(Gain:1)" and "Outside" (it is not refreshed: ftirt's verdict does not use it). Lists: Gain Autogain, 1, 2, 4, 8
  (the profile's 1, 2, 4, 8; Autogain not offered: backgrounds and spectra stay comparable); **Optical velocity
  0.4747 only** (the profile had seven from the manual: now [0.4747]). Then gain 1. Two findings: the three studies
  ran **sorted by name** (2.6), and the diagnostics at gain 2 had **no verdict** (it compared with the current gain,
  not the background's: now the background's, kept beside it).
- **F3** (alignment): 217 s; Initializing 0, Maximizing laser signal 1.5, Fine interferogram alignment 66.8,
  complete 217.2; NumScans back to 32. The background after it (21:55) **flagged "bands", 0.054** against the 17:44
  one, and diagnostics read only the old reference: an alignment changes the throughput, so the first background
  after one is now the reference without a comparison, and diagnostics reads the newest background (the reference's
  too when it differs). The tab after it: Max 1.00 (from 0.97). Low with the cover in; the real baseline with the
  crystal in, later. OMNIC's Collect Status meanwhile: "The background spectral range is not good" (below).
- **F4** (alignment STOPped from the chat, 80 s in): ftirt stopped, put the settings back, released the instrument;
  OMNIC idle, no alignment window, **Result Current unchanged** ("Fine interferogram alignment": OMNIC posts no
  "stopped"). **But the bench was left out of alignment:** after it a 32-scan collection stalled at 4/32 for 3 min
  and more (live peak 0.97: the scans were not accepted), and a spectrum against the 21:55 background sloped from
  75 % to 105-120 %; and the bench's **range was 5500-400** (default.exp 4000-400), which a full alignment did not
  put back; hence OMNIC's "the specified spectral range only partially overlaps the spectral range of the current
  background" (its Spectral Range Consistent check). A full alignment (22:23-22:27, 234 s) and a background set
  the collections right (98.7 s). **2026.12.11.49:** a stopped (or failed) alignment is recorded
  (`live\bench_state.json`), collections are refused until a full one has run, and the range read before an
  alignment is put back after it (Bench HighCutoff / LowCutoff poked: to verify at the PC, F8).
- **F6** (C6's probe, `dde_check.ps1`): `[StopCollect]` 10 s in, idle within 0.7 s. **Preview on:** OMNIC returns to
  the Collect Sample window in preview ("Start Collection", 1/1). **Preview off (as ftirt collects):** the Collect
  Sample window stays, paused at 3/32, "Add to Window1" with **Add greyed**; MenuStatus Add Disabled, CloseWindow
  and Display Enabled, CollectSample Enabled. **`[Add]` refused** (NOTPROCESSED, Result Error "This command cannot
  be used with the current number of selected spectra": DDE's Add is Process > Add). **`[CloseWindow]` closed the
  Collect Sample window** (Window1 in front again, no Window2); `[Display]` then showed nothing (the partial is
  lost); **the next collection was a spectrum of its own** in Window1. **2026.12.11.49:** ftirt's STOP is
  `[StopCollect]`, then `[CloseWindow]` when OMNIC's title names a Collect window (never otherwise: it closes the
  active window); the stopped spectrum is not kept, and the result says so. To check at the PC: F7 (C6 again).
- Also: `ftirt-mcp` had not started since 18:58: the Mac's entry still named the pip install's
  `python.exe -m ftir_translator.mcp_server` (INSTALL.md's step 4 not done): connect.txt and the finish page now say
  so. `operator.chat_answers` turned on (21:59): the go-ahead from the chat.

**F7-F9 and E3 at the PC, 2026-12-12 00:27-00:55** (2026.12.11.49, over RDP; the cover in; every go-ahead answered in
the chat, `operator.chat_answers`).
- **F9** (OMNIC restarted: default.exp): the range 4000-400 again, no range warning (request 20261212_002707_598_4ba1);
  a background (00:29, 98.3 s) became the reference (the one before was at 5500: nothing to compare); signal 0.948.
- **F7** (C6 again): a spectrum STOPped 34.2 s in: "not kept (OMNIC keeps a partial only by its own Add button);
  closed 'OMNIC - [Collect Sample]'" (ftirt read OMNIC's title and sent [CloseWindow]); the next spectrum
  (`F7_after`) reliable, its own title, 32 scans, 4000-400, against the 00:29 background; flagged flat (span 0.0146,
  the cover against the cover: the check works; and the noise is near its 0.02 limit: to calibrate, the noise series).
  **C6 passes.**
- **F8**: an alignment STOPped 74.4 s in: "The bench may now be out of alignment ...; the range put back:
  high_cutoff before 5500.0, read 4000.0, ok": **a stopped AutoTune sets the range to 5500**, and Bench HighCutoff is
  poked over DDE. A background then: refused in 0.6 s, no question ("A full alignment must run first"). A full
  alignment (221 s, the four stages, the range unchanged) and a background: "the first background after an
  alignment: now the reference"; diagnostics: signal 0.9845, no range warning.
- **E3**: the setup again with "Start the session at log-in"; Windows restarted; `ferralis` logged in over RDP and
  started nothing: the session window opened by itself, **as a full window** (labt's sessionui.main has no
  'minimized': 2.6, note 3; fixed in 2026.12.12.50); the chat reached ftirt through it ("OMNIC is not running"); a
  diagnostics request started OMNIC; its "Smart Accessory Change" dialog was named in the request's stage until
  answered at the PC (Diamond), then the study ran (111 s in all). Every start of OMNIC asks it: a request from the chat
  after OMNIC was closed waits for a person; whether OMNIC can skip it for the mounted accessory: to look at, at the PC.



**F5's read-only part, E3 again, labt 2026.12.10.23 (2026-12-12 01:01-01:20, over RDP).**
- **F5** (`dde_check.ps1`, nothing changed): the laser over DDE is `LaserAdjustment` only (`LaserVerification`,
  `VerifyLaser`, `CalibrateLaser`, `LaserCalibration`, `VerifySmartAccessory`, `ResetBench`: refused, unknown); it
  answered Enabled at 15:41 on 12-11 (Default - Transmission, Accessory None) and **Disabled** at 01:01 and 01:06
  (after "Smart Accessory Change" answered Diamond), while AutoTune, StartBenchAlign and CollectSample were
  Enabled. The bench has no laser item (`Bench LaserFrequency`, `Laser`, `LaserWavenumber`, `LaserVerified`,
  `LastLaserVerification`: refused). "Last verified: Nov 23, 2026": no file in OMNIC's folders (`C:\Program Files
  (x86)\omnic`, `C:\my documents\omnic`) written that day, and no text file there with the date: kept by the bench
  itself, most likely. The Diagnostic tab's **Laser Verification...** answered: "An accessory is in the sample
  compartment. Remove the accessory and sample. Then choose OK." (Cancelled.) **So laser verification is a person's
  job at the PC** (the iD7 out, then back, an alignment and a background after it), not a kind. What ftirt can
  watch: the laser frequency in each spectrum's history ("Laser frequency normalized ...": to look at).
- **E3 with 2026.12.12.50**: the setup again (the session at log-in ticked), Windows restarted, logged in over RDP:
  the session **minimized** (a taskbar button); the chat reached 2026.12.12.50 at once, "OMNIC is not running".
- **labt 2026.12.10.23** (`bridge.Host`, `sessionui.single_main`): ftirt 2026.12.12.51 moves onto them: its own
  single-mode window (session.py's Session and Tk code) is gone; `session.Panel` is what both windows show (the FTIR
  from the heartbeat, the request, its question, STOP); `instrument.host()` the bridge as a window hosts it; the
  facility window hosts it through the same Host. Under Xvfb: `ftirt session` (sim) serves the bridge (kind session),
  shows "reachable, idle", closes and stops it. At the PC: E3 and E4 again (the facility window, minimized at log-in,
  hosting the bridge), and E0b (the single mode, on a PC without the facility: not this one).

**labt 2026.12.12.1** (2026-12-12 01:33): labt took notes 3 and 4 of section 2.6: the template's `Panel.rows` reads the
bridge's heartbeat (the rule "a panel's view() never waits" written in sessionui, the template and GUIDE.md), and
`sessionui.main` takes `minimized=`. ftirt 2026.12.12.1 passes `--minimized` to it and drops its own iconify (.50-.51).
Still open for labt: note 1, `order` for `run_studies` in the template and labt-client (ftirt .49 has it).

**labt 2026.12.12.2** (instront's findings, 2026-12-12): ftirt 2026.12.12.2 starts the facility window's bridge right
after the session's refusals and re-checks the reach at once (`make_session`); labt re-checks every 10 s while it fails.
At the PC: the facility window with OMNIC closed shows "cannot be reached"; once OMNIC is open (by hand, or by a
request), the line clears within 10 s (E3b).

