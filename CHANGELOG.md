# Changelog

| Version | What and why |
|---|---|
| 2026.12.11.1 | Generated from labt's translator template (labt 2026.12.10.20): runs on the simulated instrument with the placeholder kinds `wait` and `move`. |
| 2026.12.11.2 | Step 6 begun: `planning.md` section 1, the control surface from Thermo's public documents (the OMNIC Paradigm SDK; OMNIC's DDE, the same session as OMNIC; UI last), the questions Q1-Q6 and probe round P1; `docs/vendor/` for the API documents to come; `tools/probe_ftir.py` (`session`, `dde-read`, `dde-set`). Checklist steps 1-5 ticked. |
| 2026.12.11.3 | The FTIR's software known: OMNIC 9.13.1256 with Macros\Basic, no Paradigm, Macros\Pro not confirmed (`planning.md` 1.0, with the co-developer's findings: Macros\Basic drives the instrument; a macro started from outside by `WM_COMMAND` on its OMNIC menu item). Questions Q3-Q11, probe round P1.1-P1.9 and the two routes (1.4: OMNIC's own DDE if it answers, otherwise one menu item running the run's macro), decided by P1.3. `probe_ftir.py` gains `menus`, `invoke` (one menu item, then OMNIC's dialogs, the Collect menu and new files watched) and `macfile`. |
| 2026.12.11.4 | `tools/dde_check.ps1`: probe P1.3 in PowerShell, nothing to install: the DDE servers of OMNIC's desktop session, OMNIC's `System` and `Spectra` topics (the Collect items, `MenuStatus CollectSample`). Read only. |
| 2026.12.11.5 | P1.3 passed at the PC (2026-12-11): OMNIC 9.13 answers DDE itself, without Macros\Pro (service OMNIC, topic Spectra; the Collect items read back): route A (`planning.md` 1.3.1, 1.4). `tools/dde_check.ps1` runs as a file, `else` on the `if`'s line (pasted, it ran line by line), and does P1.4 (`-Item -Value`: set, read back, put back). |
