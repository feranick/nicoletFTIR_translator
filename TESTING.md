# ftirt: tests at the instrument

One row per test, run with the maintainer at the iS5's PC (`brkrspc-ftir`); results go in `planning.md` section 3
and `CHANGELOG.md`, with the date and the request id. `<user>` and `<pc>` are the Windows account and the PC's name
as used over SSH; `<py>` is the Python that has ftirt (until the installer, step 9:
`C:\Users\<user>\AppData\Local\Programs\Python\Python314\python.exe`; over SSH, `ftirt` is `<py> -m
ftir_translator.cli`). The tests in `tests/` run anywhere on the simulator (`pytest`); these need the instrument.
The bridge runs at the PC throughout (`ftirt bridge start`): DDE does not cross Windows sessions.

## Phase 1: reading (passed, 2026.12.11.20-.27, except A4)

| Test | Steps | Expected | Result |
|---|---|---|---|
| A1 | At the PC: `ftirt instrument` | reachable, not busy; scans, resolution, format, preview as Expt Set's Collect tab shows them | passed 15:35 (`planning.md` section 3, "First read") |
| A2 | `dde_check.ps1 -Items` on the Bench group | the values of Expt Set's Bench tab | passed 15:41 (section 2.0); the Bench tab at 16:57 shows the same (DTGS KBr, KBr, IR, gain 1, velocity 0.4747, aperture 100, 4000-400) |
| A3 | Over SSH: `ssh <user>@<pc> "<py> -m ftir_translator.cli instrument"` | the same as A1, through the bridge (SSH is session 0) | passed 16:17 (section 3, "the bridge on the PC") |
| A4 | OMNIC closed: `ftirt instrument` | not reachable, and why; nothing started (a status read never starts OMNIC) | passed 17:41 (the reason says POSTMSG_FAILED: to say OMNIC is not running) |

## Phase 2: settings without a collection (passed)

| Test | Steps | Expected | Result |
|---|---|---|---|
| B1 | `dde_check.ps1 -Item "Collect NumScans" -Value 16`, read back, put back | set, read back exactly, put back | passed (P1.4) |
| B2 | Preview: `Collect SurveyScan` FALSE, then TRUE | Expt Set's "Preview data collection" follows | passed (P1.13) |
| B3 | Any request, then `ftirt instrument` | OMNIC's scans, resolution, format and preview as before the request (`restored`) | passed with every request since 15:58 |

## Phase 3: the first collections, a person at the PC (passed, except C6)

| Test | Steps | Expected | Result |
|---|---|---|---|
| C1 | `ftirt run examples/studies.json`; `ftirt confirm` each go-ahead | a background, then "PET film": `.spa` and `.csv`, `reliable`, the file's header read back | passed 15:58, `20261211_155831_514_55e4` |
| C2 | A go-ahead answered `no` | that study skipped, the request goes on and ends with the set-up put back | passed 16:18, `20261211_161814_834_9bc7` |
| C3 | OMNIC closed, then a request | ftirt starts OMNIC, reports its start-up dialog (Smart Accessory Change) until a person answers it, then collects | passed 15:58 (section 2.1b) |
| C4 | The checks: a background with the film on, then a clean one and a spectrum; a spectrum with nothing on the crystal | the film background flagged (`background_change` over 0.02), the clean one the new reference, the PET spectrum reliable; the empty spectrum flagged flat | passed 16:43 `20261211_164302_517_6f95`, 16:51 `20261211_165111_551_233c`; flat 16:22 `20261211_162246_210_f16a` |
| C5 | STOP during a collection: `ftirt cancel <request>` about 30 s into a spectrum | OMNIC idle within seconds (`[StopCollect]`), the request `stopped`, the set-up put back; what OMNIC keeps of a stopped collection noted | passed 17:26 from the chat, `20261211_172447_746_c9e6` (the partial stays, selected); **the next spectrum failed to export** (17:29): .39 |
| C6 | After C5, another spectrum; then Window1 | exported, its own title, `reliable`; no backgrounds left in Window1 | **failed with .39** 17:51 (`20261211_174913_145_67c1`): the new collection went into the stopped spectrum's place; to fix |

## Phase 4: a chat in single mode, over SSH (2026.12.11.37, .38)

D1-D4 **passed** 2026-12-11 17:06-17:12 (.38); D5 and D6 passed 17:17-17:25 from a chat (an answer from the chat refused while chat answers are off): `winsetup check` "the MCP server loads" (labt .21, numpy 2.5.5);
the check from the Mac returned the instrument (reachable, idle) with no password asked; the entry in the Mac's Claude app,
`ftirt` running and its tools answering (Nicola: "ftirt works fine"). .37's quoted Python path was a PowerShell parse error
(the PC's SSH shell): .38. dsxt's entry, for comparison: the PC's full name and `dsxt-mcp` on the PATH (its installer).

The Claude app on the Mac starts `ftirt-mcp` on the PC over SSH, as for dsxt, ls6t and phnt.

| Test | Steps | Expected |
|---|---|---|
| D1 | At the PC: `ftirt` is installed with the MCP extra: `<py> -m ftir_translator.winsetup check` (if `mcp` is missing: `<py> -m pip install -e ".[mcp]"` in the clone) | "the MCP server loads" |
| D2 | At the PC: `ftirt connect` (`--user`, `--host`: the names the Mac uses, if not this account's and the PC's own) | the check command and the Claude app's entry, printed and written to `~\ftirt\connect.txt` (as `phnt connect`) |
| D3 | From the Mac: the check from D2 (`ssh -T -x -o BatchMode=yes <user>@<pc> '<py> -m ftir_translator.cli instrument'`; the PC's SSH shell is PowerShell: .37's quoted path was a parse error, .38) | the instrument's JSON with no password asked (the Mac's key in `C:\ProgramData\ssh\administrators_authorized_keys` for an administrator account) |
| D4 | The entry from D2 in the Mac's Claude app (Settings > Developer > Edit Config, beside the others), the app quit and opened again, a new chat; ask "what is the FTIR set to?" | the ftirt tools listed; `instrument` answers as A1 |
| D5 | Ask for the study format, then a request that breaks a rule (a title with `"`, 512 scans) | the kinds and limits; the request refused with the reasons |
| D6 | Ask for a background and a PET spectrum; answer each go-ahead at the PC (`ftirt confirm`, or the chat if `operator.chat_answers` is on); for C5, ask the chat to stop the spectrum about 30 s in | the chat reports the questions and the results, the warnings in words; STOP as C5 |
| D7 | OMNIC closed, then a request from the chat | as C3, the start-up dialog reported in the chat |

D7 **passed** 17:41-17:48 (.39, `20261211_174138_920_b9e4`); A4 passed at 17:41 (the reason's wording to improve).

## Phase 5: the installer and the facility (step 9; 2026.12.11.43)

"Remote" says whether the test can be run over Remote Desktop with nobody at the instrument (no sample to place):
OMNIC runs in the desktop session RDP shows.

E0 and E2 **passed** 2026-12-11 18:55-18:59 (2026.12.11.44, over RDP): installed with the Claude app closed, all
good; installed again with the Claude app running and connected (its ftirt-mcp over SSH): the setup ended the
connections and installed correctly, as dsxt's and phnt's do.

| Test | Steps | Expected | Remote |
|---|---|---|---|
E3 **passed** 2026-12-12 00:45-00:55 (2026.12.11.49, over RDP): the setup again with "Start the session at log-in";
Windows restarted, `ferralis` logged in (RDP), nothing started: the session window was open (but as a full window,
not minimized: fixed in 2026.12.12.50), the chat reached ftirt through its bridge at once ("OMNIC is not running"), and
a `diagnostics` request started OMNIC there; OMNIC's "Smart Accessory Change" dialog (answered over RDP: Diamond)
named in the request's stage while it waited, then the study ran (111 s in all). The bench as before the restart.

E4 **passed** 2026-12-11 21:10-21:39 (2026.12.11.47-.48, over RDP): after `ftirt admin init`, ftirt session is labt's
window (the line, code, fingerprint and QR code; the FTIR; STOP; End session) hosting the bridge. With .47 the whole
desktop slowed down while it was open; .48 fixed it (normal with OMNIC open and closed, 21:39).

| E0 | The release's `ftirt-setup-<version>.exe` on the PC, after INSTALL.md's "From a pip install to the installer" (`ftirt bridge remove`, the Claude app quit, `pip uninstall ftir-translator`); defaults kept | installed with warnings at most (`install.log`: "the MCP server loads", "tkinter ... can open", OMNIC's path); the Start menu; `ftirt instrument` reachable in ftirt PowerShell | yes |
| E3b | (2026.12.12.2, labt 2026.12.12.2) The setup over .51 or 2026.12.12.1 (the session at log-in kept ticked); restart; log in (RDP) | the facility window minimized at log-in, hosting the bridge ("the bridge: in this window"); OMNIC closed: "cannot be reached", which clears within 10 s of opening OMNIC; a request from the chat with its go-ahead answered in the window, STOP from the window; End session stops the bridge after a running request | yes |
| E0b | (.46) The update over .44: Start > ftirt > ftirt session | no `ftirt bridge` shortcut left (Start menu, Startup); the window: Bridge idle, OMNIC reachable, Request none; a request from the chat shows in it with its go-ahead question, STOP stops it; End session (with no request) closes it and `ftirt instrument` says the bridge is not running; a second ftirt session brings the first forward | yes |
| E1 | From the Mac: `ssh -T -x -o BatchMode=yes <user>@<pc>.mit.edu ftirt instrument`; the Claude app's entry changed to `connect.txt`'s (`ftirt-mcp`); "what is the FTIR set to?" in a new chat | the instrument's JSON, no password; the tools answer as in D4 | yes |
| E2 | Run the setup again over a running bridge and a chat's ftirt-mcp | both end (the heartbeat says stopped), the update installs, the bridge starts again from the last page | yes |
| E3 | The setup again with "Start the session at log-in" ticked; reboot the PC, log in (RDP) | ftirt session is running, minimized, before anyone starts it: `ftirt instrument` from the Mac answers. Without it: `ftirt bridge start` from the Mac (SSH) opens it | yes |
| E4 | `ftirt admin init` (elevated, or the installer's facility section); then End session and start ftirt session again (now labt's window) | `C:\ProgramData\ftirt` with the policy (this account an admin), the certificate, `live\background_reference.spa`; `ftirt instrument` reachable through `live\bridge` | yes |
| E5 | The admin page (`ftirt admin --ssh <user>@<pc>` from the Mac): allow a second account, kinds background and spectrum; also list `alignment` for it | the policy saved; the second account's `study_format` shows background and spectrum only; an `alignment` study refused ("the instrument admin's only") | yes |
| E6 | Log in at the PC as the second account (RDP), Start > ftirt > ftirt session; pair a chat on the Mac with the window's line (labt-client) | paired; the window shows "the bridge: in this window" (or "another (pid)" while another account's session serves); a background request's go-ahead answered in the window (Yes); STOP from the window during a collection | a collection: someone at the crystal, or an empty-crystal background |
| E7 | End session with a request running; then the first account's own SSH entry while the second's session is open | the request runs on and puts OMNIC back; the bridge hosted by the window stops after it; the admin's request refused, naming whose session it is | yes |

## Phase 7: plot pages and the view window (2026.12.17.1, labt 2026.12.17.5)

| # | How | Passes if | Remote |
|---|---|---|---|
| G1 | A background and a spectrum from the chat, then "show me the spectrum" | the result names plot_file; the chat fetches it with get_file and shows the page as returned (an artifact), not a plot of its own; the page's readout, zoom, marks and peaks work; its meta names the points shown | yes (the cover) |
| G2 | Start > ftirt > ftirt view, during and after G1 | the newest spectrum (or background) drawn, its request and study in the heading; while a collection runs, its note says so; a second ftirt view brings the first to the front | yes |
| G3 | A new chat: "what does the spectrum show?" | it reports values from the result or the page, with no cause or link of its own (the reporting note) | yes |

## Phase 6: the admin's kinds (2026.12.11.43; planning.md 2.3)

F1-F4 and F6 **passed** 2026-12-11 21:46-22:29 (2026.12.11.48, over RDP, the ATR's cover in place of the crystal;
planning.md section 3 has the readings). F1: every bench item read, as the tab shows them; the signal 0.9866
against the tab's 0.97, "low" as OMNIC's own. F2: gain 2 set and shown (Max 1.95), then 1; OMNIC's lists: Gain
Autogain, 1, 2, 4, 8; Optical velocity 0.4747 only (the profile's velocities now [0.4747]); Resolution 1 (0.8-32).
F3: AutoTune's four stages, 217 s; the signal after it 1.00 (the tab). F4: STOP 80 s in; OMNIC idle at once, Result
Current unchanged; but the bench was left out of alignment (a collection stalled at 4/32, the range 5500) until a
full alignment (22:23-22:27, 234 s). F6: `[StopCollect]` leaves the Collect Sample window open (preview on: in
preview; off: paused, Add greyed); DDE's `[Add]` is Process > Add (refused); `[CloseWindow]` closes the window and
the next collection is a spectrum of its own: ftirt's STOP from 2026.12.11.49. Found on the way, fixed in .49: the
studies ran sorted by name (`order`); diagnostics showed the older reference and no verdict at gain 2; the first
background after an alignment flagged as having bands.

| Test | Steps | Expected | Remote |
|---|---|---|---|
| F1 | A chat (the admin's SSH entry): a `diagnostics` study; then Expt Set's Bench tab | the bench values as the tab shows them (gain 1, velocity 0.4747, aperture 100, DTGS KBr, KBr, IR, 4000-400); no `not_read` (else: the item names to fix); the signal from the reference background near the tab's Max (0.97-1.00) with its verdict | yes |
| F2 | `bench` with gain 2; the Bench tab; `diagnostics`; then `bench` with gain 1 | read back 2, the tab shows 2; back to 1. The tab's Gain and Optical velocity lists noted (the profile's bench.gains, bench.velocities to match them) | yes |
| F3 | `alignment` (go-ahead: nothing on the crystal), then a background and `diagnostics` | the stages as at 15:45 (Initializing, Maximizing laser signal, Fine interferogram alignment, complete), about 228 s; NumScans back to 32; the signal after it | yes, the crystal known empty |
| F4 | `alignment`, then STOP from the chat after about 60 s | what Result Current says ("Auto alignment stopped"?) and whether OMNIC is idle within 15 s; if not: how AutoTune is stopped (a person at the PC) | yes |
| F5 | Probe, a person at the PC: `dde_check.ps1 -Items "MenuStatus LaserAdjustment"`, then Diagnostic tab > Laser Verification... by hand, noting what it asks for | what laser verification needs (a standard in the beam? a dialog?); then whether `[LaserAdjustment]` opens the same; where "Last verified" is kept | no: a person decides each step |
| F6 | The C6 fix's probe (planning.md section 3, 17:57): `dde_check.ps1 -Collect "stop probe" -StopAfter 10`, `-Items "MenuStatus Add;MenuStatus CollectSample"`, `-Exec "[Add]"`, then the Window menu | the partial added to Window1, the Collect Sample window closed; then a collection after it a new spectrum | yes (an empty crystal) |
F5's read-only part 2026-12-12 01:01-01:07: laser verification needs the iD7 out of the sample compartment (OMNIC:
"Remove the accessory and sample"), and its DDE command (`LaserAdjustment`) is Disabled with the accessory in: a
person's job at the PC, not a kind (planning.md section 3). E3 again with 2026.12.12.50 (01:15): minimized.

F7-F9 **passed** 2026-12-12 00:27-00:42 (2026.12.11.49, over RDP, the cover in; every go-ahead answered in the chat).
F9: after OMNIC's restart the range 4000-400, no range warning; a background (98.3 s) the new reference; signal 0.948.
F7: a spectrum STOPped 34.2 s in: "not kept ...; closed 'OMNIC - [Collect Sample]'"; the next spectrum reliable,
its own title, 4000-400 (flagged flat: the cover against the cover, span 0.0146): **C6 passes**. F8: an alignment
STOPped 74.4 s in: the bench "may now be out of alignment", and **the range put back over DDE: 5500 -> 4000**
(Bench HighCutoff poked and read back: a stopped AutoTune does set 5500); a background then refused in 0.6 s ("A full
alignment must run first"), no question asked; a full alignment (221 s), then a background: "the first background
after an alignment: now the reference"; signal 0.9845, no range warning.

| F7 | (.49) C6 again: a background, then a spectrum STOPped from the chat about 30 s in, then a spectrum | the stopped one "not kept; closed 'OMNIC - [Collect Sample]'"; no Collect Sample window left; the next spectrum reliable, its own title (C6 passes) | yes (the cover) |
| F8 | (.49) An alignment STOPped from the chat; then a background request; then an alignment and a background | the stop says the bench may be out of alignment, the range put back (4000); the background refused ("A full alignment must run first"); after the alignment the background is "the first background after an alignment: now the reference"; `diagnostics` without a range warning | yes |
| F9 | (.49) Restart OMNIC (default.exp again: 4000-400), a background, `diagnostics` | no `range_warning`; Collect Status without "the background spectral range is not good" | yes |
