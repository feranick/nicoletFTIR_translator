# ftirt-shell.ps1 - a PowerShell window with the ftirt commands (Start menu: "ftirt PowerShell"; installed by ftirt-setup)
$bin = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:Path = "$bin;" + $env:Path
Set-Location $HOME
$host.UI.RawUI.WindowTitle = "ftirt"
Write-Host "ftirt (ftir-translator)" -ForegroundColor Cyan
& "$bin\ftirt.cmd" --version
Write-Host ""
Write-Host "  ftirt session                   the bridge in a window, where OMNIC runs (Start > ftirt > ftirt session)"
Write-Host "  ftirt bridge                    the same bridge in this console instead (Ctrl+C ends it)"
Write-Host "  ftirt instrument                OMNIC now (read only): reachable, busy, settings"
Write-Host "  ftirt format                    the study format"
Write-Host "  ftirt run FILE / study-status ID / confirm ID yes|no / cancel ID"
Write-Host "  ftirt admin                     a facility PC: the admin page (elevated)"
Write-Host "  ftirt connect                   the Claude app's entry for another computer (ftirt-mcp over SSH)"
Write-Host "  ftirt --help                    every command"
Write-Host ""
Write-Host "Guides: $bin\..\docs   Examples: $bin\..\examples   Connect from another computer: $bin\..\connect.txt"
Write-Host "Your profile: $HOME\ftirt   Results: $HOME\ftirt_runs"
Write-Host ""
