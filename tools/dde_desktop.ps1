# dde_desktop.ps1 - runs dde_check.ps1 in OMNIC's desktop session from an SSH shell (session 0, where DDE cannot
# reach OMNIC: planning.md, P1.2). It registers a one-off Task Scheduler task with an Interactive logon for this
# account, so the task runs in the session where this account is logged on (OMNIC's), runs it, streams its output
# here, and removes the task. The bridge will be started the same way, at logon.
# It takes dde_check.ps1's parameters. Anything that sets, collects or exports needs -Yes: no one can type at the
# task's window, so the command line is the go-ahead.
#   powershell -ExecutionPolicy Bypass -File .\dde_desktop.ps1
#   powershell -ExecutionPolicy Bypass -File .\dde_desktop.ps1 -Collect "ftirt P1.10" -Watch 900 -Yes
# Ctrl+C here stops the streaming only: the task (and a collection) runs on; StopCollect stops a collection.
[CmdletBinding()]
param([string[]]$Items, [string]$Item, [string]$Value, [string]$Collect, [string]$Export, [string]$Exec,
      [double]$Watch, [double]$StopAfter, [switch]$Yes, [switch]$AnsiExec, [double]$Poll, [switch]$OneConv, [switch]$Keep, [int]$TimeoutS = 1800)

if (($Item -or $Collect -or $Export -or $Exec) -and -not $Yes) {
    "This sets, collects or exports in OMNIC, and no one can type at the task's window: add -Yes to go ahead."
    return
}
$check = Join-Path $PSScriptRoot "dde_check.ps1"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$dir = Join-Path $env:TEMP "ftirt_dde"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$clix = Join-Path $dir "$stamp.xml"
$log = Join-Path $dir "$stamp.log"
$runner = Join-Path $dir "$stamp.ps1"

$params = @{}
foreach ($k in $PSBoundParameters.Keys) {
    if ($k -eq "TimeoutS") { continue }
    $v = $PSBoundParameters[$k]
    if ($v -is [System.Management.Automation.SwitchParameter]) { $v = [bool]$v }
    $params[$k] = $v
}
$params | Export-Clixml -Path $clix
"`$p = Import-Clixml -Path '$clix'; & '$check' @p *> '$log'" | Set-Content -Encoding UTF8 -Path $runner

$name = "ftirt_dde_$stamp"
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$runner`""
$principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds $TimeoutS) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $name
"(running in $me's desktop session as task $name; its output follows)"

$shown = 0
$t0 = Get-Date
function Show-New {
    if (Test-Path $log) {
        $lines = @(Get-Content -Path $log)
        if ($lines.Count -gt $script:shown) {
            $lines[$script:shown..($lines.Count - 1)]
            $script:shown = $lines.Count
        }
    }
}
do {
    Start-Sleep -Milliseconds 700
    Show-New
    $state = (Get-ScheduledTask -TaskName $name).State
} while ($state -eq "Running" -or $state -eq "Queued" -or ((Get-Date) - $t0).TotalSeconds -lt 3)
Show-New
$info = Get-ScheduledTaskInfo -TaskName $name
if ($shown -eq 0) {
    "(no output: the task ended with result 0x{0:X}; is $me logged on at the PC's desktop, where OMNIC runs?)" -f $info.LastTaskResult
}
Unregister-ScheduledTask -TaskName $name -Confirm:$false
