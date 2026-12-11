# The FTIR's vendor documents

What Thermo provides for driving the Nicolet iS5 and its software. They stay out of the Python package; what ftirt
concluded from them is in [../../planning.md](../../planning.md), section 1.

| File | What it is | Status |
|---|---|---|
| *(to come)* | the OMNIC Macros\Basic reference (its commands, and how a macro reads and writes files) and OMNIC's DDE command reference, for OMNIC 9.13 / Macros\Basic 10 (this iS5, planning.md 1.0) | awaited (2026-12-11) |
| *(to come)* | the co-developer's PowerShell probe (menu item by label, `WM_COMMAND` to `omnic32.exe`) and the macros it ran | goes to `../../tools/` and `../discovery/` |

Public Thermo documents found while surveying the control surface (2026-12-11), not copied here; add a copy only
where its terms allow:

| Document | Where |
|---|---|
| OMNIC DDE Commands & Parameters (OMNIC and Atlµs commands, syntax, Invoke / Auto / Polling) | a copy at mmrc.caltech.edu, `FTIR/Nicolet/OMNIC DDE Commands & Parameters.pdf` |
| OMNIC Macros\Pro User's Guide (OmTalk, the OMNIC DDE application, Visual Basic examples) | a copy at mmrc.caltech.edu, `FTIR/Nicolet/Nicolet manuals/MacrosPro User's Guide.pdf` |
| OMNIC Macros User Guide, 269-230700 Rev A | Thermo Knowledge Base, OMNIC Suite Operator Manuals |
| TN 50768 / TN 9365: OMNIC Software, Macro Programming and Dynamic Data Exchange | Thermo Knowledge Base, FT-IR Application Notes |
| Getting Started Controlling OMNIC with Python (pywin32; the attached PDF) | Thermo Knowledge Base, OMNIC Family Knowledge |
| OMNIC Paradigm SDK Guide (Theory of Operation, API Reference `ParadigmLib`, Python / C# / VB.NET guides) | Thermo Knowledge Base, OMNIC Paradigm SDK Guide (the SDK is sold separately) |

Probe results from the instrument PC (`tools/probe_ftir.py`) go to `../discovery/`, one folder per round, with user
names removed before the commit.
