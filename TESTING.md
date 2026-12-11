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

## Phase 5: the facility (step 9)

| Test | Steps | Expected |
|---|---|---|
| E1 | At the PC, as an administrator: `ftirt admin init` | `C:\ProgramData\ftirt` with the policy (this account an admin, nobody allowed), the certificate; the profile and `background_reference.spa` copied in (the reference into `live\`) |
| E2 | `ftirt bridge remove`, `ftirt bridge start`; `ftirt instrument` | reachable: the bridge now serves `C:\ProgramData\ftirt\live\bridge` |
| E3 | `ftirt admin`: the "For users" section; the firewall rule it names for TCP 8913, once | the address, the fingerprint, the rule present |
| E4 | `ftirt session` at the PC; its line typed in a chat on the Mac (labt-client) | paired; the user tools; a request answered in the session window (Yes / No, STOP) |
| E5 | A second account (a user in the policy) with its own session, while the first holds the instrument | refused with who holds it; the policy's kinds and limits applied |
