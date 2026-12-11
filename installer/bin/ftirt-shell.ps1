# ftirt-shell.ps1 - a PowerShell window with the ftirt commands (Start menu: "ftirt PowerShell"; installed by ftirt-setup)
$bin = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:Path = "$bin;" + $env:Path
Set-Location $HOME
$host.UI.RawUI.WindowTitle = "ftirt"
Write-Host "ftirt (ftir-translator)" -ForegroundColor Cyan
& "$bin\ftirt.cmd" --version
Write-Host ""
Write-Host "  ftirt instrument                OMNIC now (read only): reachable, busy, settings"
Write-Host "  ftirt bridge                    the bridge in this console (Ctrl+C ends it); Start > ftirt > ftirt bridge runs it windowless"
Write-Host "  ftirt bridge start              the same, started in this account's desktop session (from SSH too)"
Write-Host "  ftirt format                    the study format"
Write-Host "  ftirt run FILE / study-status ID / confirm ID yes|no / cancel ID"
Write-Host "  ftirt session                   a facility PC: labt's session window (pairing, the go-ahead, STOP)"
Write-Host "  ftirt admin                     a facility PC: the admin page (elevated)"
Write-Host "  ftirt connect                   the Claude app's entry for another computer (ftirt-mcp over SSH)"
Write-Host "  ftirt --help                    every command"
Write-Host ""
Write-Host "Guides: $bin\..\docs   Examples: $bin\..\examples   Connect from another computer: $bin\..\connect.txt"
Write-Host "Your profile: $HOME\ftirt   Results: $HOME\ftirt_runs"
Write-Host ""
