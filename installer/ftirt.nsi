; ftirt.nsi - the Windows installer of ftir-translator (ftirt). Built by installer/build_installer.py:
;   makensis /DVERSION=<version> /DSTAGE=<staged files> /DOUTFILE=<setup exe> ftirt.nsi
; STAGE holds python\ (the embeddable Python with every package in Lib\site-packages, and tkinter), bin\ (launchers),
; docs\, examples\. Per machine, as dsxt's (installer/dsxt.nsi in olympusDSX10_translator is the model): an
; administrator installs it in C:\Program Files\ftirt for every account; ftirt and ftirt-mcp on the machine's PATH
; (every account, SSH logins); the Start menu for every account (ftirt session: the bridge OMNIC's DDE needs, in a
; window, as dsxt's session, and on a facility PC labt's session window hosting it; ftirt PowerShell; the guides; the
; admin page, their guide and Uninstall for administrators only); optionally the session at log-in (off by default, as dsxt's).
; Each account keeps its own profile and results (~\ftirt, ~\ftirt_runs). Python does the rest
; (ftir_translator.winsetup): checks, precompiling, PATH, connect.txt. The Claude app runs on another computer and
; starts ftirt-mcp here over SSH. The session's port (8913, TCP) is opened for users' chats (an optional section), and
; the facility folder (C:\ProgramData\ftirt, made by `ftirt admin init`, an optional section) is kept on uninstall.

Unicode true
SetCompressor /SOLID lzma
ManifestDPIAware true

!ifndef VERSION
  !error "VERSION is not defined: build with installer/build_installer.py"
!endif
!ifndef STAGE
  !error "STAGE is not defined: build with installer/build_installer.py"
!endif
!ifndef OUTFILE
  !define OUTFILE "ftirt-setup-${VERSION}.exe"
!endif
!ifdef NSIS_WIN32_MAKENSIS
  !define STAGEFILES "${STAGE}\*"
!else
  !define STAGEFILES "${STAGE}/*"
!endif

!define APPNAME "ftir-translator (ftirt)"
!define PUBLISHER "Nicola Ferralis"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\ftirt"
!define PY "$INSTDIR\python\python.exe"

Name "${APPNAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$PROGRAMFILES64\ftirt"
InstallDirRegKey HKLM "Software\ftirt" "InstallDir"
RequestExecutionLevel admin
BrandingText "${APPNAME} ${VERSION}"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${VERSION}"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "${APPNAME} installer"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "LegalCopyright" "MIT license"

!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"

!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${APPNAME} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "This installs ftirt for every account on this PC: LLM apps collect backgrounds and spectra on the Thermo Nicolet iS5 through OMNIC's DDE interface, each after a person's go-ahead, with what OMNIC wrote read back and checked.$\r$\n$\r$\nIt goes to C:\Program Files\ftirt, with its own Python and every package. Each account keeps its own profile and results. OMNIC can stay open.$\r$\n$\r$\nftirt's running processes are ended for the update (a running request is stopped cleanly first, and OMNIC's settings put back)."
!define MUI_FINISHPAGE_TITLE "ftirt is installed"
!define MUI_FINISHPAGE_TEXT "Next steps:$\r$\n$\r$\n1. Start > ftirt > ftirt session, in the account where OMNIC runs (or tick 'the session at log-in'): its window runs the bridge.$\r$\n2. The Claude app on another computer: connect.txt has its entry (ftirt-mcp over SSH); an older entry naming python.exe -m ftir_translator.mcp_server must be replaced by it.$\r$\n3. A first look: Start > ftirt > ftirt PowerShell, then ftirt instrument."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Show how to connect from another computer"
!define MUI_FINISHPAGE_RUN_FUNCTION OpenConnect
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Show the installation guide"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION OpenGuide
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED

!define MUI_CUSTOMFUNCTION_ABORT FtirtAbort
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; ------------------------------------------------------------------------------------------------ helpers

; Opens a file through Explorer, a process of its own (ls6t, 2026-11-23: ExecShell from the installer, which exits
; right after, showed nothing)
!macro OpenWithExplorer path
  ${If} ${FileExists} "${path}"
    Exec '"$WINDIR\explorer.exe" "${path}"'
  ${EndIf}
!macroend

Function OpenConnect
  ${If} ${FileExists} "$INSTDIR\connect.txt"
    Exec '"$WINDIR\notepad.exe" "$INSTDIR\connect.txt"'
  ${EndIf}
FunctionEnd

Function OpenGuide
  !insertmacro OpenWithExplorer "$INSTDIR\docs\INSTALL.html"
FunctionEnd

; Shortcuts only administrators see: their permissions without Users (well-known SIDs: any Windows language)
!macro AdminsOnly LNK
  nsExec::Exec 'icacls "${LNK}" /inheritance:r /grant:r *S-1-5-32-544:F *S-1-5-18:F'
  Pop $0
!macroend

; ftirt's own processes end first (ftirt-end.ps1: a running request gets STOP and up to 60 s to stop and restore; then
; the bridge, the MCP servers the Claude app started over SSH, the windows at the PC from this folder end)
!macro EndFtirt
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    InitPluginsDir
    File "/oname=$PLUGINSDIR\ftirt-end.ps1" "ftirt-end.ps1"
    DetailPrint "Ending ftirt's running processes (a running request is stopped cleanly first)"
    nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\ftirt-end.ps1" -InstDir "$INSTDIR"'
    Pop $0
    DetailPrint "ftirt-end.ps1: exit code $0 (0: none left)"
  ${EndIf}
!macroend

; python.exe still in use after that: its files cannot be replaced. $2 = "1" while it is.
!macro FtirtLocked
  StrCpy $2 "0"
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    ClearErrors
    FileOpen $0 "$INSTDIR\python\python.exe" a
    ${If} ${Errors}
      StrCpy $2 "1"
    ${Else}
      FileClose $0
    ${EndIf}
  ${EndIf}
!macroend

; Up to 15 s of grace; still in use (processes this account cannot end, such as those Windows' SSH server started
; elevated): offer to run ftirt-end.ps1 again as an administrator (not in a silent install), then the Retry question.
!macro WaitUnlocked
  StrCpy $1 0
  ${Do}
    !insertmacro FtirtLocked
    ${If} $2 == "0"
    ${OrIf} $1 > 30
      ${ExitDo}
    ${EndIf}
    IntOp $1 $1 + 1
    Sleep 500
  ${Loop}
  ${If} $2 == "1"
  ${AndIfNot} ${Silent}
    MessageBox MB_YESNO|MB_ICONQUESTION "ftirt is still running from $INSTDIR in processes this Windows account cannot end: most likely the Claude app's connection over SSH, which Windows runs with administrator rights.$\r$\n$\r$\nEnd them as an administrator now? (Windows asks for permission.)" IDNO ftirt_no_elevate
    DetailPrint "Ending ftirt's processes as an administrator"
    ExecShellWait "runas" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" '-NoProfile -ExecutionPolicy Bypass -File "$PLUGINSDIR\ftirt-end.ps1" -InstDir "$INSTDIR" -RunnerWaitS 10' SW_SHOWMINIMIZED
    StrCpy $1 0
    ${Do}
      !insertmacro FtirtLocked
      ${If} $2 == "0"
      ${OrIf} $1 > 20
        ${ExitDo}
      ${EndIf}
      IntOp $1 $1 + 1
      Sleep 500
    ${Loop}
    ftirt_no_elevate:
  ${EndIf}
  ${Do}
    !insertmacro FtirtLocked
    ${If} $2 == "0"
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "An ftirt process from $INSTDIR could not be ended (another Windows user's, or one with administrator rights).$\r$\n$\r$\nEnd it (Task Manager, Details: python.exe from $INSTDIR\python), then press Retry." /SD IDCANCEL IDRETRY +2
    Abort "ftirt is still running: nothing was changed."
  ${Loop}
!macroend

; The previous version's folder moved aside, not deleted in place (phnt, 2026-12-02: a file deleted while something
; still has it open stays "delete pending" and the new one cannot be written); the old ones are deleted afterwards,
; and what cannot be yet at the next installation.
!macro MoveAside NAME
  ${If} ${FileExists} "$INSTDIR\${NAME}\*.*"
    StrCpy $1 0
    ${Do}
      ClearErrors
      Rename "$INSTDIR\${NAME}" "$INSTDIR\.old\${NAME}-$3"
      ${IfNot} ${Errors}
        ${ExitDo}
      ${EndIf}
      IntOp $1 $1 + 1
      ${If} $1 == 4
      ${OrIf} $1 == 12
        !insertmacro EndFtirt                       ; an ftirt started again meanwhile (the Claude app reconnecting)
      ${EndIf}
      ${If} $1 > 20
        DetailPrint "${NAME} could not be moved aside: deleted in place"
        RMDir /r "$INSTDIR\${NAME}"
        ${ExitDo}
      ${EndIf}
      Sleep 500
    ${Loop}
  ${EndIf}
!macroend

; While the files are replaced, ftirt-installing in the folder: an ftirt started meanwhile ends at once, on importing
; the package (ftir_translator/__init__.py). Removed when the files are in, and if the installation fails or is cancelled;
; ignored when older than 15 minutes.
Function RemoveMarker
  Delete "$INSTDIR\ftirt-installing"
FunctionEnd

Function .onInstFailed
  Call RemoveMarker
FunctionEnd

Function FtirtAbort                                  ; MUI's own .onUserAbort calls it (MUI_CUSTOMFUNCTION_ABORT)
  Call RemoveMarker
FunctionEnd

; ------------------------------------------------------------------------------------------------ sections

Section "ftirt (required)" SecCore
  SectionIn RO
  CreateDirectory "$INSTDIR"
  FileOpen $0 "$INSTDIR\ftirt-installing" w
  FileWrite $0 "ftirt ${VERSION} is being installed$\r$\n"
  FileClose $0
  !insertmacro EndFtirt
  !insertmacro WaitUnlocked
  SetOutPath "$INSTDIR"
  DetailPrint "Moving the previous version's program files aside (profiles and results are kept)"
  RMDir /r "$INSTDIR\.old"
  CreateDirectory "$INSTDIR\.old"
  System::Call "kernel32::GetTickCount() i .r3"
  !insertmacro MoveAside python
  !insertmacro MoveAside bin
  !insertmacro MoveAside docs
  !insertmacro MoveAside examples
  File /r "${STAGEFILES}"
  Call RemoveMarker
  RMDir /r "$INSTDIR\.old"                         ; what is still held stays until the next installation
  ; Shared all-users folder for offline ScienceScripts .h5 reference libraries: readable by every account,
  ; writable by Administrators/SYSTEM only; kept on upgrade and uninstall (does not create facility.json).
  CreateDirectory "$COMMONPROGRAMDATA\ftirt\libraries"
  nsExec::Exec 'icacls "$COMMONPROGRAMDATA\ftirt\libraries" /inheritance:r /grant:r *S-1-5-32-544:(OI)(CI)F *S-1-5-18:(OI)(CI)F *S-1-5-32-545:(OI)(CI)RX'
  Pop $0
  nsExec::Exec 'icacls "$COMMONPROGRAMDATA\ftirt\libraries\*" /reset /T /C /Q'
  Pop $0
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKLM "Software\ftirt" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "Software\ftirt" "Version" "${VERSION}"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINSTKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINSTKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${UNINSTKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegStr HKLM "${UNINSTKEY}" "URLInfoAbout" "https://github.com/feranick/nicoletFTIR_translator"
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKLM "${UNINSTKEY}" "EstimatedSize" "$0"
SectionEnd

Section "Add ftirt to every account's PATH" SecPath
SectionEnd

Section "Start menu for every account" SecMenu
  CreateDirectory "$SMPROGRAMS\ftirt"
  Delete "$SMPROGRAMS\ftirt\ftirt bridge.lnk"            ; 2026.12.11.43-.44: the bridge without a window
  CreateShortcut "$SMPROGRAMS\ftirt\ftirt session.lnk" "$INSTDIR\python\pythonw.exe" "-m ftir_translator.cli session" \
    "$INSTDIR\python\pythonw.exe" 0
  CreateShortcut "$SMPROGRAMS\ftirt\ftirt view.lnk" "$INSTDIR\python\pythonw.exe" "-m ftir_translator.cli view" \
    "$INSTDIR\python\pythonw.exe" 0
  CreateShortcut "$SMPROGRAMS\ftirt\ftirt PowerShell.lnk" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" \
    '-NoExit -NoLogo -ExecutionPolicy Bypass -File "$INSTDIR\bin\ftirt-shell.ps1"' "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" 0
  CreateShortcut "$SMPROGRAMS\ftirt\ftirt guides.lnk" "$INSTDIR\docs"
  CreateShortcut "$SMPROGRAMS\ftirt\Connect from another computer (SSH).lnk" "$INSTDIR\connect.txt"
  CreateShortcut "$SMPROGRAMS\ftirt\ftirt admin page.lnk" "$INSTDIR\bin\ftirt.cmd" "admin" "$INSTDIR\python\python.exe" 0
  !insertmacro AdminsOnly "$SMPROGRAMS\ftirt\ftirt admin page.lnk"
  CreateShortcut "$SMPROGRAMS\ftirt\ftirt guide for administrators.lnk" "$INSTDIR\docs\ADMIN_GUIDE.html"
  !insertmacro AdminsOnly "$SMPROGRAMS\ftirt\ftirt guide for administrators.lnk"
  CreateShortcut "$SMPROGRAMS\ftirt\Uninstall ftirt.lnk" "$INSTDIR\uninstall.exe"
  !insertmacro AdminsOnly "$SMPROGRAMS\ftirt\Uninstall ftirt.lnk"
SectionEnd

; The session on the common desktop (Public Desktop: SetShellVarContext all, in .onInit), so every account that logs
; on finds it there (labt 2026.12.15.4's template). The uninstaller removes it.
Section "Session on every account's desktop" SecDesktop
  CreateShortcut "$DESKTOP\ftirt session.lnk" "$INSTDIR\python\pythonw.exe" "-m ftir_translator.cli session" \
    "$INSTDIR\python\pythonw.exe" 0
SectionEnd

; Unticked by default (as dsxt's): the session then starts at every log-in of every account, minimized, in that
; account's desktop session (where OMNIC runs); its window runs the bridge. 2026.12.11.43-.44 had a windowless bridge
; at log-in instead: its shortcut is removed.
Section /o "Start the session at log-in (every account)" SecLogin
  CreateShortcut "$SMSTARTUP\ftirt session.lnk" "$INSTDIR\python\pythonw.exe" "-m ftir_translator.cli session --minimized" \
    "$INSTDIR\python\pythonw.exe" 0 SW_SHOWMINIMIZED
SectionEnd

Section "-old shortcuts" SecOld
  Delete "$SMSTARTUP\ftirt bridge.lnk"
SectionEnd

; The facility session (labt): users' chats reach the session's HTTPS port from their own computers. On every network
; category: a rule for domain and private networks never applied on a PC whose network Windows calls Public (innot's
; tester, 2026-12-17). Tied to this setup's Python (pythonw.exe: the shortcuts; python.exe: `ftirt session` in its
; shell), whose earlier inbound rules go first: a Cancel on Windows' own question about it adds a block rule, which wins
; over an allow rule; a rule for the program keeps Windows from asking again (labt 2026.12.18.2; tls.firewall_commands,
; which the admin page shows, and test_installer checks these lines against).
Section "Open port 8913 for users' chats (facility PC)" SecFirewall
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\pythonw.exe"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\python.exe"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name="ftirt session"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall add rule name="ftirt session" dir=in action=allow program="$INSTDIR\python\pythonw.exe" protocol=TCP localport=8913 profile=any'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall add rule name="ftirt session" dir=in action=allow program="$INSTDIR\python\python.exe" protocol=TCP localport=8913 profile=any'
  Pop $0
SectionEnd

Section "-setup" SecSetup
  StrCpy $1 "--compile"
  ${If} ${SectionIsSelected} ${SecPath}
    StrCpy $1 "$1 --path"
  ${EndIf}
  DetailPrint "Setting up (checks, precompiling, PATH, connect.txt): a minute or two"
  nsExec::ExecToLog '"${PY}" -m ftir_translator.winsetup install $1'
  Pop $0
  ${If} $0 == "1"
    MessageBox MB_OK|MB_ICONSTOP "The setup check failed: see the details above and $INSTDIR\install.log." /SD IDOK
    Abort "Setup check failed"
  ${ElseIf} $0 == "2"
    MessageBox MB_OK|MB_ICONEXCLAMATION "ftirt is installed, with warnings: see the details above (also in $INSTDIR\install.log)." /SD IDOK
  ${ElseIf} $0 != "0"
    MessageBox MB_OK|MB_ICONSTOP "The setup step could not run ($0): see $INSTDIR\install.log." /SD IDOK
    Abort "Setup step failed"
  ${EndIf}
SectionEnd

; Unticked: an admin's choice, once. `ftirt admin init` (labt) makes C:\ProgramData\ftirt from this account's ~\ftirt
; (the reviewed profile; the background reference into live\), the first policy (nobody allowed; this account an
; admin), the session's certificate and the folders' permissions. Nothing is changed when the folder exists.
Section /o "Make this a facility PC (ftirt admin init)" SecFacility
  ${If} ${FileExists} "$COMMONPROGRAMDATA\ftirt\facility.json"
    DetailPrint "The facility folder exists already ($COMMONPROGRAMDATA\ftirt): kept as it is"
  ${Else}
    DetailPrint "ftirt admin init: the facility folder, its policy and certificate"
    nsExec::ExecToLog '"${PY}" -m ftir_translator.cli admin init'
    Pop $0
    ${If} $0 != "0"
      MessageBox MB_OK|MB_ICONEXCLAMATION "ftirt admin init did not finish ($0): see the details above; it can be run again later (ftirt PowerShell, as an administrator)." /SD IDOK
    ${EndIf}
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore} "The ftirt commands, the session (the bridge in a window; on a facility PC, labt's session for users' chats), the admin page, the MCP server, a private Python with every package (numpy, mcp, labt, Tk), the guides and examples."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecPath} "ftirt and ftirt-mcp for every account, also over SSH (the Claude app's entry is then simply ftirt-mcp)."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMenu} "Every account: ftirt session, ftirt view (the newest spectrum), ftirt PowerShell, the guides, Connect from another computer. Administrators only: the admin page, their guide, Uninstall."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "ftirt session on the common desktop: every account that logs on to this PC sees it."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecLogin} "ftirt session starts minimized at every log-in, in the desktop where OMNIC runs. Off: start it from the Start menu when needed."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecFirewall} "A facility PC: the firewall lets users' chats reach ftirt session on TCP 8913 (every network: domain, private and public; this setup's Python only). Off: no one else can pair."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecFacility} "Once, by an administrator: ftirt admin init makes C:\ProgramData\ftirt (policy, usage, the session's certificate) from this account's profile. Kept as it is if it exists."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "ftirt needs 64-bit Windows (10 or 11)." /SD IDOK
    Abort
  ${EndIf}
  SetShellVarContext all
  SetRegView 64
FunctionEnd

; ------------------------------------------------------------------------------------------------ uninstall

Function un.onInit
  SetShellVarContext all
  SetRegView 64
FunctionEnd

Section "Uninstall"
  !insertmacro EndFtirt
  !insertmacro WaitUnlocked
  ${If} ${FileExists} "${PY}"
    DetailPrint "Removing the PATH entry"
    nsExec::ExecToLog '"${PY}" -m ftir_translator.winsetup uninstall'
    Pop $0
  ${EndIf}
  RMDir /r "$SMPROGRAMS\ftirt"
  Delete "$SMSTARTUP\ftirt bridge.lnk"
  Delete "$DESKTOP\ftirt session.lnk"
  Delete "$SMSTARTUP\ftirt session.lnk"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\bin"
  RMDir /r "$INSTDIR\docs"
  RMDir /r "$INSTDIR\examples"
  RMDir /r "$INSTDIR\.old"
  Delete "$INSTDIR\ftirt-installing"
  Delete "$INSTDIR\install.log"
  Delete "$INSTDIR\connect.txt"
  Delete "$INSTDIR\VERSION.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "${UNINSTKEY}"
  DeleteRegKey HKLM "Software\ftirt"
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name="ftirt session"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\pythonw.exe"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\python.exe"'
  Pop $0
  DetailPrint "Kept: every account's profile and results (~\ftirt, ~\ftirt_runs), shared libraries and any facility data (C:\ProgramData\ftirt)."
SectionEnd
