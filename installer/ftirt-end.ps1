# ftirt-end.ps1 - run by ftirt-setup (and the uninstaller) before it replaces ftirt's files: ends ftirt's own processes,
# so nobody has to find which app keeps ftirt running. dsxt-end.ps1 is the model (from phnt's, 2026-12-01: the Claude app on another
# computer over SSH, an old server left by a dropped connection).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File ftirt-end.ps1 -InstDir <install folder> [-RunnerWaitS 60]
#
# 0. The request to end, which needs no access to the processes: `python\ftirt-exit` (lifecycle.py). Every ftirt
#    process started before it ends by itself within a second or two: the bridge (its heartbeat says stopped), the
#    MCP server, the windows at the PC; also when this account cannot see or end them (processes Windows' SSH
#    server started elevated). A runner treats it as STOP.
# 1. A request not finished gets STOP (its folder's cancel.json, as `ftirt cancel` and the STOP window) and up to
#    RunnerWaitS s to stop: the runner stops between steps, puts OMNIC's settings back (scans, resolution, format,
#    preview; a collection is stopped) and releases the instrument. A runner is never ended before it was asked to stop.
# 2. Then every process whose executable is THIS installation's Python (python.exe or pythonw.exe) ends. Found through
#    Win32_Process (CIM), which reads the path of processes in other logon sessions too (over SSH). Up to 10 s.
#    Nothing else is touched: not OMNIC, not other Pythons.
# 3. Exit code 0: none left and python.exe free; 2: some could not be ended, or python.exe is still in use: the
#    installer then offers to end them as an administrator (this script again, elevated), or shows its Retry message.

param(
    [Parameter(Mandatory = $true)][string]$InstDir,
    [int]$RunnerWaitS = 60
)

$ErrorActionPreference = 'Continue'
function Say([string]$m) { Write-Output "ftirt: $m" }

$FINAL = @('finished', 'stopped', 'refused', 'failed')
$pyExes = @('python\python.exe', 'python\pythonw.exe') | ForEach-Object {
    try { [IO.Path]::GetFullPath((Join-Path $InstDir $_)).ToLowerInvariant() } catch { $null }
} | Where-Object { $_ }

function Get-FtirtProcesses {
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and ($pyExes -contains $_.ExecutablePath.ToLowerInvariant()) }
}

function Read-Json([string]$path) {
    try { if (Test-Path -LiteralPath $path) { return (Get-Content -LiteralPath $path -Raw | ConvertFrom-Json) } } catch { }
    return $null
}

function Get-State([string]$folder) {
    $s = Read-Json (Join-Path $folder 'state.json')
    if ($s) { return [string]$s.state } else { return '' }
}

function Test-Running([string]$folder) {
    # labt's runner keeps its pid in runner.json (requests.py), the state in state.json
    $s = Read-Json (Join-Path $folder 'state.json')
    if (-not $s -or ($FINAL -contains [string]$s.state)) { return $false }
    $r = Read-Json (Join-Path $folder 'runner.json')
    $procId = if ($r -and $r.pid) { $r.pid } elseif ($s.pid) { $s.pid } else { $null }
    if (-not $procId) { return $false }
    return [bool](Get-Process -Id ([int]$procId) -ErrorAction SilentlyContinue)
}

function Test-Free {
    $exe = Join-Path $InstDir 'python\python.exe'
    if (-not (Test-Path -LiteralPath $exe)) { return $true }
    try { $f = [IO.File]::Open($exe, 'Open', 'ReadWrite', 'None'); $f.Close(); return $true } catch { return $false }
}

function Wait-Free([int]$seconds) {
    $t0 = Get-Date
    do {
        if (Test-Free) { return $true }
        Start-Sleep -Milliseconds 500
    } while (((Get-Date) - $t0).TotalSeconds -lt $seconds)
    return (Test-Free)
}

# ---- 0. the request to end, read by ftirt's processes themselves
if (Test-Path -LiteralPath (Join-Path $InstDir 'python')) {
    $exitFile = Join-Path $InstDir 'python\ftirt-exit'
    try {
        Set-Content -LiteralPath $exitFile -Value ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -Encoding ascii
        Say "asked ftirt's processes to end ($exitFile)"
    } catch { Say "could not write $exitFile : $_" }
}

# ---- 1. requests not finished: asked to stop first (every account's ftirt_runs: the runner may be another's)
$folders = New-Object System.Collections.Generic.List[string]
function Add-Folder([string]$f) {
    if ($f -and (Test-Path -LiteralPath (Join-Path $f 'request.json'))) { $folders.Add($f) }
}
$outs = @()
if ($env:FTIRT_OUT) { $outs += $env:FTIRT_OUT }
$outs += Join-Path $env:USERPROFILE 'ftirt_runs'
Get-ChildItem -LiteralPath (Split-Path $env:PUBLIC -Parent) -Directory -ErrorAction SilentlyContinue |
    ForEach-Object { $outs += Join-Path $_.FullName 'ftirt_runs' }
foreach ($p in Get-FtirtProcesses) {                       # runners of this installation, wherever FTIRT_OUT points
    $cl = [string]$p.CommandLine
    if ($cl -match 'run-request\s+"?([^"]+?)"?\s*$') { Add-Folder $Matches[1].Trim() }
}
foreach ($o in ($outs | Select-Object -Unique)) {
    if (Test-Path -LiteralPath $o) {
        Get-ChildItem -LiteralPath $o -Directory -Filter 'run_*' -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending | Select-Object -First 20 | ForEach-Object { Add-Folder $_.FullName }
    }
}
$folders = @($folders | Select-Object -Unique | Where-Object { Test-Running $_ })

if ($folders.Count -gt 0) {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    foreach ($f in $folders) {
        Say "STOP for the request $(Split-Path $f -Leaf) (state $(Get-State $f)), as ftirt cancel does"
        $json = @{ by = 'the ftirt installer (an update)'; time = $now; user = $env:USERNAME; pid = $PID } | ConvertTo-Json -Compress
        try {
            [IO.File]::WriteAllText((Join-Path $f 'cancel.json'), $json, (New-Object System.Text.UTF8Encoding $false))
        } catch { Say "could not ask it to stop: $_" }
    }
    $t0 = Get-Date
    do {
        $left = @($folders | Where-Object { Test-Running $_ })
        if ($left.Count -eq 0) { break }
        Start-Sleep -Milliseconds 500
    } while (((Get-Date) - $t0).TotalSeconds -lt $RunnerWaitS)
    foreach ($f in $folders) {
        $st = Get-State $f
        if ($FINAL -contains $st) { Say "request $(Split-Path $f -Leaf) ended ($st)" }
        else { Say "request $(Split-Path $f -Leaf) did not stop within $RunnerWaitS s (state $st): its runner is ended next" }
    }
}

# ---- 2. every process of this installation's Python that this account can see
$procs = @(Get-FtirtProcesses)
if ($procs.Count -gt 0) {
    Start-Sleep -Seconds 3                 # step 0's processes end by themselves within ~2 s
    $procs = @(Get-FtirtProcesses)
}
if ($procs.Count -eq 0) {
    Say "no ftirt process this account can see is running from $InstDir"
    if (Wait-Free 10) { Say "python.exe is free"; exit 0 }
    Say "python.exe is still in use by a process this account cannot inspect (elevated, or another user's)"
    exit 2
}
foreach ($p in $procs) {
    $what = ([string]$p.CommandLine) -replace '^.*?python(w)?\.exe"?\s*', ''
    if ($what.Length -gt 90) { $what = $what.Substring(0, 90) + '...' }
    Say "ending ftirt process $($p.ProcessId) ($what)"
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
$t0 = Get-Date
do {
    $left = @(Get-FtirtProcesses)
    if ($left.Count -eq 0) { break }
    Start-Sleep -Milliseconds 300
} while (((Get-Date) - $t0).TotalSeconds -lt 10)
if ($left.Count -gt 0) {
    foreach ($p in $left) { Say "could not end process $($p.ProcessId) (another Windows user's, or an elevated one?)" }
    exit 2
}
Say "ended $($procs.Count) ftirt process(es)"
if (Wait-Free 10) { exit 0 }
Say "python.exe is still in use by a process this account cannot see (elevated, or another user's)"
exit 2
