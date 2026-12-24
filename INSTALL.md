# Installing ftirt

ftirt runs on the Windows PC of the Thermo Nicolet iS5, next to OMNIC. The Claude app runs on another computer (a
Mac) and starts ftirt's MCP server on the instrument PC over SSH
([From another computer, over SSH](#from-another-computer-over-ssh)). OMNIC answers ftirt (its DDE interface) only
in its own desktop session, so a small **bridge** runs there, in the window of **ftirt session**, and passes on what
ftirt asks from any other session (an SSH login, a facility user's chat).

## The installer (recommended)

`ftirt-setup-<version>.exe` installs ftirt **for every account on the PC**. An administrator runs it. It needs no
network: it carries its own Python with every package (numpy, h5py, the MCP SDK, labt, Tk for labt's session window).

1. **Get it** from the repository's *Releases* page (built for every version tag, see
   [Building the installer](#building-the-installer)) and copy it to the instrument PC.
2. **The Claude app can stay open** on your other computer: the setup ends ftirt-mcp (the MCP server it started over
   SSH), the bridge and a running request (stopped first, OMNIC's settings put back). OMNIC can stay open.
3. **Run it** and accept Windows' administrator prompt. It is not code-signed, so SmartScreen may say *"Windows
   protected your PC"*: *More info > Run anyway*.
4. **Choose** (all but the last are on):
   - *Add ftirt to every account's PATH*: `ftirt` and `ftirt-mcp` in every terminal and over SSH;
   - *Start menu for every account*: **ftirt session**, **ftirt PowerShell**, the guides, *Connect from another
     computer*; *ftirt admin page*, *ftirt guide for administrators* and *Uninstall* for administrators only;
   - *Session on every account's desktop*: **ftirt session** on the common desktop (Public Desktop), for every
     account that logs on;
   - *Start the session at log-in (every account)*: off by default. On, ftirt session starts minimized at each
     log-in, in the desktop session where OMNIC runs;
   - *Open port 8913 for users' chats*: the facility session's port in Windows' firewall;
   - *Make this a facility PC (ftirt admin init)*: off by default; see [A facility PC](#a-facility-pc-users-with-their-own-chats-labt).
5. **At the end** it checks that every package loads, that the MCP server starts and that Tk works, looks for OMNIC
   (`C:\Program Files (x86)\omnic\omnic32.exe`, where ftirt starts it when a request finds it closed), precompiles,
   and writes `C:\Program Files\ftirt\connect.txt` (the Claude app's entry). Its log:
   `C:\Program Files\ftirt\install.log`.

Then, in the account where OMNIC runs: **Start > ftirt > ftirt session**, and `ftirt instrument` in *ftirt
PowerShell*.

**ftirt session** is the bridge in a window, with no console (as dsxt's): it shows the bridge (idle, or the verb it is
answering), OMNIC (reachable, busy, a dialog waiting), the request running with a **STOP** button (as `ftirt cancel`)
and its go-ahead question, and the last steps; **End session** (or closing the window) stops the bridge, asking first
when a request runs (it is stopped and puts OMNIC's settings back first). Only one runs at a time: starting it again
brings the running one to the front. From an SSH login, `ftirt bridge start` opens it (minimized) in this account's
desktop session, while the account is logged on at the PC. `ftirt bridge` in a console still works, for tests and
diagnosis. Logging off ends it, with OMNIC; disconnecting Remote Desktop or locking the screen does not. Each account
keeps its own profile and results (`%USERPROFILE%\ftirt`, `%USERPROFILE%\ftirt_runs`); the installer and the
uninstaller never touch them.

**Updating**: run the newer setup the same way. It ends ftirt's processes first (the bridge, the MCP servers the
Claude app started over SSH, a running request); an ftirt started while the files are replaced ends at once. If
Windows ran some of them with administrator rights (over SSH, for an administrator account), the setup offers to end
them as an administrator. Then start ftirt session again, and in the Claude app reconnect the ftirt connector (its MCP server was ended; the app itself is not). Updates go through the
setup and not pip: pip cannot replace files a running ftirt-mcp holds open (numpy's compiled modules).

**Uninstalling**: *Settings > Apps*, or Start > ftirt > Uninstall ftirt. The program files, the Start menu, the PATH
entry, the log-in shortcut and the firewall rule go; every account's profile and results, and the facility folder,
stay.

**From a pip install to the installer** (`pip install -e ".[mcp]"` in a clone, on the system Python, as until
2026.12.11.43):
1. End what runs from it: `ftirt bridge remove` (the scheduled task), and quit the Claude app on the Mac this last
   time (pip's files are held open by its ftirt-mcp). (Done on the iS5's PC, 2026-12-11.)
2. `python -m pip uninstall ftir-translator` (the dependencies can stay; the installer has its own).
3. Run `ftirt-setup-<version>.exe` from the release.
4. The Claude app's entry: `ftirt-mcp` over SSH, as in `connect.txt` (the installed one, on the machine's PATH). The
   entry that named the system Python (`python.exe -m ftir_translator.mcp_server`) must change.

The profile, the background reference and the results are the same files and stay. From then on, updates are the
setup (above).

## From another computer, over SSH

On the PC: *Settings > System > Optional features > OpenSSH Server*, started and set to Automatic; your Mac's public
key in `C:\Users\<user>\.ssh\authorized_keys` (for an administrator account:
`C:\ProgramData\ssh\administrators_authorized_keys`; step by step: the [administrator's guide](https://github.com/feranick/lab_translator/blob/main/lab_translator/guides/ADMIN_GUIDE.md),
section 5, installed beside this guide as ADMIN_GUIDE.html). Then the entry from `connect.txt` goes in the Claude app's MCP
settings on the Mac (*Settings > Developer > Edit Config*), beside the others:

```json
"ftirt": {"command": "ssh", "args": ["-T", "-x", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30",
          "<user>@<pc>", "ftirt-mcp"]}
```

Quit the app completely and open it again; the tools appear in chats started after that. `connect.txt` also has the
check to run from the Mac's terminal first (the instrument's JSON, no password asked). The bridge must run at the PC
(Start > ftirt > ftirt session, at log-in if chosen, or `ftirt bridge start` over SSH): an SSH session cannot reach
OMNIC's DDE, only the bridge's files.

## A facility PC: users with their own chats (labt)

ftirt uses labt ([lab_translator](https://github.com/feranick/lab_translator)), as dsxt, ls6t and phnt do, so that
other people can run the FTIR from their own chats, each within the limits an admin sets. The installer carries it;
nothing changes until an admin makes the facility folder.

1. **Once, as an elevated Administrator**: tick *Make this a facility PC* in the installer, or run `ftirt admin
   init` (PowerShell, *Run as administrator*). It makes `C:\ProgramData\ftirt` with this account's reviewed profile
   (users read it, cannot change it), the background check's reference, the first policy (nobody allowed yet; you an
   admin), the session's certificate and the folders' permissions. From then on every account's ftirt works with it:
   one request at a time, whoever's (the lock and the bridge's files are in its `live` folder), and a usage line per
   request and per session. **End and start ftirt session again** after it (the bridge's folder moves to
   `live\bridge`); from then on ftirt session is labt's session window, which hosts the same bridge.
2. **The admin page**: *Start > ftirt > ftirt admin page* (elevated, on the PC) or `ftirt admin --ssh <user>@<pc>`
   from your Mac (over SSH, nothing new listens on the PC). Allow accounts, the kinds each may run (`background` and
   `spectrum`; the admin's kinds, `diagnostics`, `alignment` and `bench`, are never a user's), and lower the limits
   (longest study, most scans). Usage per account, CSV. *For users*: the address users' computers reach this PC at.
   The line gives the PC's own name (`brkrspc-ftir.mit.edu`); if users' computers cannot reach the PC by that name
   (only by its IP, say, as on the Instron's PC), set the address they can reach there: the session's line and its
   certificate then carry it (saving it remakes the certificate, so its fingerprint is the one users' lines show).
3. **A user**, logged in at the PC: *Start > ftirt > ftirt session*. The window shows the line to pair a chat
   (address, code, fingerprint; also as a QR code), the FTIR and the request with its go-ahead (Yes / No) and STOP.
   It hosts the bridge, in the user's own desktop, where their OMNIC runs (another account's session serving it
   already: the window says so). Their chat needs
   **labt-client** once, from labt's [releases](https://github.com/feranick/lab_translator/releases/latest) (Claude
   desktop: `labt-client.mcpb`; other apps: `labt-client-setup.exe` or `install-labt-client.sh`), or the FTIR's own
   entry from **ftirt's** [releases](https://github.com/feranick/nicoletFTIR_translator/releases/latest)
   (`labt-client-ftirt.mcpb`, `labt-client-ftirt-setup.exe`, `install-labt-client-ftirt.sh`). labt's
   [user's guide](https://github.com/feranick/lab_translator/blob/main/USER_GUIDE.md) has the details. They type
   the line in the chat; the chat pairs and runs studies within their limits, the refusals saying so and whom to ask.
4. **End session**: the chat loses access at once; a request that is running runs on until it has put OMNIC's
   settings back. Leaving the PC: lock the screen, do not log off (OMNIC and the bridge end with the log-off).
5. **The go-ahead in the chat** (optional): by default each collection's go-ahead is answered only at the PC (the
   session window's Yes / No, or `ftirt confirm`). To let people answer it in their own chat as well, as an elevated
   Administrator: `ftirt profile set operator.chat_answers true` (`false` turns it off). It is the instrument's
   setting, for every account; each chat answers only its own account's request, and only with what the person
   typed. Turn it on only if whoever answers knows what is on the crystal.
6. **Your own SSH entry** (`ftirt-mcp`) stays the admin's way in. While someone else has a session its requests are
   refused, saying whose session it is: end it from the admin page first if you need the FTIR.

The installer opens TCP port 8913 in Windows' firewall for the users' chats, on every network (domain, private and
public: Windows may call the PC's network Public) and for the setup's own Python only (`pythonw.exe` for the shortcuts,
`python.exe` for `ftirt session` in its shell); it first deletes earlier inbound rules for those two programs, among
them the block rule Windows adds when its own question about them is cancelled (labt 2026.12.18.2). The admin page's
*For users* says what still stops users' chats, if anything, and the commands that fix it. A university network may
also need the port open between the users' computers and the PC.

The [administrator's guide](https://github.com/feranick/lab_translator/blob/main/lab_translator/guides/ADMIN_GUIDE.md) (*Start > ftirt > ftirt guide for administrators*) has the rest:
the admin page, users' accounts and limits, the certificate (its end date and when to renew it, labt 2026.12.19.5),
SSH.

## Local reference libraries (optional)

ftirt can search and match collected spectra offline against consolidated `.h5` FTIR libraries built by
[ScienceScripts](https://github.com/feranick/ScienceScripts) (`rruff_ir_library.h5` for minerals, `openspecy_ftir.h5`
for polymers and organics, or custom libraries in the same schema, including `--flat` peaks-only files). Libraries are
not bundled in the installer.

- **All users on Windows (recommended, single mode and facility PC alike):** place `.h5` files in
  `C:\ProgramData\ftirt\libraries\`. The installer creates this folder with read access for every Windows account
  (`Users: RX`) and write access for Administrators only, and keeps it across updates and uninstalls. **Copy** (rather
  than move from a private Desktop/Downloads folder on `C:`) `.h5` files into `C:\ProgramData\ftirt\libraries\` so
  they inherit all-users read permissions; if a file was moved there, reset its permissions from an elevated PowerShell
  with `icacls "C:\ProgramData\ftirt\libraries\*" /reset /T`.
- **Per-account / custom locations:** ftirt also checks `%USERPROFILE%\ftirt\libraries\` (`~/ftirt/libraries` on
  macOS/Linux) for personal libraries (shared libraries of the same filename take precedence), or set `FTIRT_LIBRARIES`
  to a specific `.h5` file, folder, or `;`-separated list.

Verify from the command line with `ftirt refs`, and match a collected spectrum with `ftirt match <request> <study>`.

**In a chat** (once connected to `ftirt` 2026.12.24.1 or later; start a new chat after upgrading), ask in plain words:

- *"What FTIR reference libraries are installed?"* or *"Search the FTIR libraries for polystyrene."* (`references`)
- *"Match that spectrum against the FTIR reference libraries and show me the overlay plot."* (`match_spectrum` +
  `get_file` for `match.html`)
- *"Match it with ATR correction enabled"* (useful against transmission libraries like RRUFF), *"match only against
  OpenSpecy"*, *"match only between 800 and 1800 cm⁻¹"*, *"rank by peak F1 instead of HQI"*, or *"match without masking
  the diamond band"*.

Candidates are similarity scores against the installed libraries only, never a confirmed material identification.

## Building the installer

`installer/build_installer.py` stages python.org's embeddable Python for 64-bit Windows, installs the package and its
dependencies into it as Windows wheels, adds Tk, the launchers, the guides and the examples, and runs NSIS on
`installer/ftirt.nsi`. It runs on macOS, Windows or Linux, with network access:

```bash
brew install makensis                    # macOS  (Windows: winget install NSIS.NSIS;  Linux: apt install nsis)
python3 installer/build_installer.py     # -> dist/ftirt-setup-<version>.exe and its .sha256
```

Built elsewhere than on Windows it has no Tk (no session window at the PC: the go-ahead is then `ftirt confirm`)
unless `--tk-from` names a Windows Python folder of the same version. `--no-nsis` stages the files only
(`build/installer/stage`); `--python 3.14.10` chooses the embeddable Python; `--sign "signtool sign /a /fd sha256
{file}"` signs the result if you have a code-signing certificate.

On GitHub, the `installer` job of `.github/workflows/release.yml` does this for every version tag on a clean Windows
machine: it builds the setup, installs it silently, checks it on the simulator (`FTIRT_MODE=sim`: a session and its
bridge, a status, the examples, a request with its go-aheads), installs it again over a running session, uninstalls
it, and
attaches the setup to the tag's release. *Actions > release > Run workflow* builds one by hand. dsxt's installer is
the model.

## From source (developers)

```
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
python installer/labt.py install                    # labt, the pinned version, from its tag on GitHub
pip install -e ".[mcp,test]"
FTIRT_MODE=sim ftirt instrument                     # the simulator
pytest
```
