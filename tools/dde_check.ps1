# dde_check.ps1 - ftirt probes P1.3 and P1.4: OMNIC 9's own DDE (service OMNIC, topic Spectra), without Macros\Pro.
# Windows PowerShell 5.1, nothing to install. Run it on the FTIR PC's desktop (not over SSH), OMNIC open and idle,
# PowerShell started the same way as OMNIC (as administrator only if OMNIC is). planning.md 1.3 says what counts as
# passed. Save it as a file and run it (a pasted script runs line by line):
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1
#       P1.3, read only: the session's DDE servers and a few Collect items (or -Items "Collect NumScans;Collect Resolution")
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1 -Item "Collect NumScans" -Value 8
#       P1.4: reads the item, sets it after you type `set`, reads it back, puts the first value back, reads that.
#       A setting only: nothing is collected or run.
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1 -Collect "ftirt P1.10" [-Watch 180] [-StopAfter S]
#       P1.10 / P1.12: COLLECTS A SAMPLE SPECTRUM (a person at the PC, the sample in place) after you type `go`:
#       [CollectSample "<title>" Auto Polling], then MenuStatus CollectSample and Result Error watched until the
#       collection ends (or -Watch seconds); with -StopAfter, [StopCollect] is sent that many seconds in.
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1 -Export C:\Users\<you>\ftir_probe\p1_11.csv
#       P1.11: [Export "<file>"] of OMNIC's selected spectrum (the format by the extension: .csv, .spa, .jdx...).
#   -Exec "<command>": any other OMNIC DDE command, after you type `go`; a CollectSample or CollectBackground is
#       watched as with -Collect; so is AutoTune (alignment), whose progress shows in Result Current. Through -File, double quotes inside it are lost: use titles without spaces.
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1 -Poll 120 [-OneConv]
#       Read only: MenuStatus CollectSample and Result Current every 0.5 s for that many seconds, each call logged to
#       ~/ftir_probe/<time>_poll.log as it is made. Without -OneConv a conversation per request (as -Collect's watch
#       up to 2026.12.11.9: PowerShell died of heap corruption after 40-50 s, twice); with -OneConv one conversation
#       for the whole run.
#   -Keep (with -Item -Value): set and read back, but do not put the first value back (e.g. Collect SurveyScan,
#       which is Preview data collection, left False for a collection; set it back with another -Item -Value).
#   -AnsiExec: send a command in OMNIC's code page instead of Unicode (the 2026.12.11.6 way, refused at P1.10).
#   -Yes: no typed `set` / `go` (the command line is the go-ahead); dde_desktop.ps1 uses it from SSH.
[CmdletBinding()]
param([string[]]$Items = @("Collect NumScans", "Collect Resolution", "Collect FinalFormat", "Collect BackgroundHandling",
                           "Collect NumDataPts", "MenuStatus CollectSample", "Result Error"),
      [string]$Item, [string]$Value, [string]$Collect, [string]$Export, [string]$Exec,
      [double]$Watch = 180, [double]$StopAfter = 0, [switch]$Yes, [switch]$AnsiExec, [double]$Poll = 0, [switch]$OneConv, [switch]$Keep)

if (-not ("OmnicDde" -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class OmnicDde {
    public delegate IntPtr Callback(uint t, uint f, IntPtr c, IntPtr a, IntPtr b, IntPtr d, UIntPtr x1, UIntPtr x2);

    [StructLayout(LayoutKind.Sequential)] struct Qos { public uint Length; public int Imp; public byte Track; public byte Eff; }
    [StructLayout(LayoutKind.Sequential)] struct Ctx { public uint cb, wFlags, wCountryID; public int iCodePage; public uint dwLangID, dwSecurity; public Qos qos; }
    [StructLayout(LayoutKind.Sequential)] struct ConvInfo {
        public uint cb; public UIntPtr hUser; public IntPtr hConvPartner, hszSvcPartner, hszServiceReq, hszTopic, hszItem;
        public uint wFmt, wType, wStatus, wConvst, wLastError; public IntPtr hConvList; public Ctx ConvCtxt; public IntPtr hwnd, hwndPartner;
    }

    [DllImport("user32.dll")] static extern uint DdeInitializeW(ref uint id, Callback cb, uint cmd, uint res);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr DdeCreateStringHandleW(uint id, string s, int cp);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern uint DdeQueryStringW(uint id, IntPtr hsz, StringBuilder s, uint n, int cp);
    [DllImport("user32.dll")] static extern IntPtr DdeConnect(uint id, IntPtr svc, IntPtr topic, IntPtr ctx);
    [DllImport("user32.dll")] static extern IntPtr DdeConnectList(uint id, IntPtr svc, IntPtr topic, IntPtr prev, IntPtr ctx);
    [DllImport("user32.dll")] static extern IntPtr DdeQueryNextServer(IntPtr list, IntPtr prev);
    [DllImport("user32.dll")] static extern uint DdeQueryConvInfo(IntPtr conv, uint qid, ref ConvInfo info);
    [DllImport("user32.dll")] static extern bool DdeDisconnectList(IntPtr list);
    [DllImport("user32.dll")] static extern IntPtr DdeClientTransaction(byte[] data, uint len, IntPtr conv, IntPtr item, uint fmt, uint type, uint timeout, out uint res);
    [DllImport("user32.dll")] static extern uint DdeGetData(IntPtr h, byte[] buf, uint len, uint off);
    [DllImport("user32.dll")] static extern bool DdeFreeDataHandle(IntPtr h);
    [DllImport("user32.dll")] static extern uint DdeGetLastError(uint id);
    [DllImport("user32.dll")] static extern bool DdeDisconnect(IntPtr c);
    [DllImport("user32.dll")] static extern bool DdeUninitialize(uint id);
    [DllImport("user32.dll")] static extern bool DdeFreeStringHandle(uint id, IntPtr hsz);

    static Callback cb = delegate(uint t, uint f, IntPtr c, IntPtr a, IntPtr b, IntPtr d, UIntPtr x1, UIntPtr x2) { return IntPtr.Zero; };
    static uint id;

    static IntPtr Hsz(string s) { return DdeCreateStringHandleW(id, s, 1200); }
    static string Str(IntPtr h) { StringBuilder sb = new StringBuilder(256); DdeQueryStringW(id, h, sb, 256, 1200); return sb.ToString(); }

    public static string Err() {
        uint e = DdeGetLastError(id);
        string[] names = { "ADVACKTIMEOUT", "BUSY", "DATAACKTIMEOUT", "DLL_NOT_INITIALIZED", "DLL_USAGE", "EXECACKTIMEOUT",
            "INVALIDPARAMETER", "LOW_MEMORY", "MEMORY_ERROR", "NOTPROCESSED", "NO_CONV_ESTABLISHED", "POKEACKTIMEOUT",
            "POSTMSG_FAILED", "REENTRANCY", "SERVER_DIED", "SYS_ERROR", "UNADVACKTIMEOUT", "UNFOUND_QUEUE_ID" };
        string n = (e >= 0x4000 && e <= 0x4011) ? names[e - 0x4000] : "";
        return "DDE error 0x" + e.ToString("X4") + (n.Length > 0 ? " " + n : "");
    }

    public static bool Init() { return DdeInitializeW(ref id, cb, 0x10, 0) == 0; }      // APPCMD_CLIENTONLY

    // One conversation kept open for many requests, as Thermo's Word, Excel and VB examples do; its string handles
    // made once and freed at the end (P1.10's crashes: one conversation per request, handles never freed).
    static IntPtr oneConv = IntPtr.Zero, oneSvc = IntPtr.Zero, oneTopic = IntPtr.Zero;
    static Dictionary<string, IntPtr> items = new Dictionary<string, IntPtr>();
    public static string Open(string svc, string topic) {
        oneSvc = Hsz(svc); oneTopic = Hsz(topic);
        oneConv = DdeConnect(id, oneSvc, oneTopic, IntPtr.Zero);
        return oneConv == IntPtr.Zero ? "no conversation (" + Err() + ")" : "ok";
    }
    public static string Get(string item) {
        if (oneConv == IntPtr.Zero) return "no conversation (Open first)";
        IntPtr hi;
        if (!items.TryGetValue(item, out hi)) { hi = Hsz(item); items[item] = hi; }
        uint res;
        IntPtr h = DdeClientTransaction(null, 0, oneConv, hi, 1, 0x20B0, 5000, out res);
        if (h == IntPtr.Zero) return "refused (" + Err() + ")";
        uint n = DdeGetData(h, null, 0, 0);
        byte[] b = new byte[n];
        DdeGetData(h, b, n, 0);
        DdeFreeDataHandle(h);
        return "= '" + Encoding.Default.GetString(b).TrimEnd('\0').Trim() + "'";
    }
    public static void Close() {
        if (oneConv != IntPtr.Zero) DdeDisconnect(oneConv);
        oneConv = IntPtr.Zero;
        foreach (IntPtr h in items.Values) DdeFreeStringHandle(id, h);
        items.Clear();
        if (oneSvc != IntPtr.Zero) DdeFreeStringHandle(id, oneSvc);
        if (oneTopic != IntPtr.Zero) DdeFreeStringHandle(id, oneTopic);
        oneSvc = IntPtr.Zero; oneTopic = IntPtr.Zero;
    }
    public static void Done() { DdeUninitialize(id); }

    public static List<string> Servers() {
        List<string> r = new List<string>();
        IntPtr list = DdeConnectList(id, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
        if (list == IntPtr.Zero) { r.Add("(none: " + Err() + ")"); return r; }
        IntPtr c = IntPtr.Zero;
        while ((c = DdeQueryNextServer(list, c)) != IntPtr.Zero) {
            ConvInfo ci = new ConvInfo();
            ci.cb = (uint)Marshal.SizeOf(typeof(ConvInfo));
            if (DdeQueryConvInfo(c, 0xFFFFFFFF, ref ci) != 0) r.Add(Str(ci.hszSvcPartner) + " | " + Str(ci.hszTopic));
            else r.Add("(a server whose names could not be read: " + Err() + ")");
        }
        DdeDisconnectList(list);
        return r;
    }

    public static string Request(string svc, string topic, string item) {
        IntPtr conv = DdeConnect(id, Hsz(svc), Hsz(topic), IntPtr.Zero);
        if (conv == IntPtr.Zero) return "no conversation (" + Err() + ")";
        uint res;
        IntPtr h = DdeClientTransaction(null, 0, conv, Hsz(item), 1, 0x20B0, 5000, out res);      // CF_TEXT, XTYP_REQUEST
        string v;
        if (h == IntPtr.Zero) v = "refused (" + Err() + ")";
        else {
            uint n = DdeGetData(h, null, 0, 0);
            byte[] b = new byte[n];
            DdeGetData(h, b, n, 0);
            DdeFreeDataHandle(h);
            v = "= '" + Encoding.Default.GetString(b).TrimEnd('\0').Trim() + "'";
        }
        DdeDisconnect(conv);
        return v;
    }
    public static string Poke(string svc, string topic, string item, string value) {
        IntPtr conv = DdeConnect(id, Hsz(svc), Hsz(topic), IntPtr.Zero);
        if (conv == IntPtr.Zero) return "no conversation (" + Err() + ")";
        byte[] data = Encoding.Default.GetBytes(value + "\0");
        uint res;
        IntPtr h = DdeClientTransaction(data, (uint)data.Length, conv, Hsz(item), 1, 0x4090, 5000, out res);   // XTYP_POKE
        string v = h == IntPtr.Zero ? "refused (" + Err() + ")" : "ok";
        DdeDisconnect(conv);
        return v;
    }
    // An execute string goes in the client's own character set: Unicode here (DdeInitializeW); Windows converts it
    // for an ANSI server such as OMNIC. ansi: the bytes as OMNIC's code page (refused by OMNIC 9.13: P1.10, 13:35).
    public static string Execute(string svc, string topic, string command, uint timeoutMs, bool ansi) {
        IntPtr conv = DdeConnect(id, Hsz(svc), Hsz(topic), IntPtr.Zero);
        if (conv == IntPtr.Zero) return "no conversation (" + Err() + ")";
        byte[] data = ansi ? Encoding.Default.GetBytes(command + "\0") : Encoding.Unicode.GetBytes(command + "\0");
        uint res;
        IntPtr h = DdeClientTransaction(data, (uint)data.Length, conv, IntPtr.Zero, 0, 0x4050, timeoutMs, out res);   // XTYP_EXECUTE
        string v = h == IntPtr.Zero ? "refused (" + Err() + ")" : "ok";
        DdeDisconnect(conv);
        return v;
    }
}
'@
}

$Items = @($Items | ForEach-Object { $_ -split ';' } | Where-Object { $_ })      # -Items "a;b;c" through -File
if (-not [OmnicDde]::Init()) { "DdeInitialize failed"; return }
$me = Get-Process -Id $PID
"This PowerShell: session $($me.SessionId), $([IntPtr]::Size * 8)-bit, $((Get-Date).ToString('s'))"
$om = Get-Process omnic32 -ErrorAction SilentlyContinue
if ($om) { $om | ForEach-Object { "OMNIC: omnic32.exe pid $($_.Id), session $($_.SessionId), $($_.MainWindowTitle)" } } else { "OMNIC: omnic32.exe is not running in any session this account can see" }
if ($om -and -not ($om | Where-Object { $_.SessionId -eq $me.SessionId })) {
    "OMNIC runs in session $(($om | ForEach-Object { $_.SessionId }) -join ', '), this PowerShell in session $($me.SessionId) (over SSH?): DDE does not cross sessions. Run it in a PowerShell window on OMNIC's desktop."
    [OmnicDde]::Done(); return
}

function Get-Omnic([string]$i) { [OmnicDde]::Request("OMNIC", "Spectra", $i) }

if ($Poll -gt 0) {
    $logDir = Join-Path $HOME "ftir_probe"
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $t0 = Get-Date
    $logFile = Join-Path $logDir ("{0}_poll{1}.log" -f $t0.ToString("yyyyMMdd_HHmmss"), $(if ($OneConv) { "_oneconv" } else { "" }))
    "  polling for $Poll s, $(if ($OneConv) { 'one conversation' } else { 'a conversation per request' }); calls logged to $logFile"
    if ($OneConv) {
        $o = [OmnicDde]::Open("OMNIC", "Spectra")
        "  open: $o"
        if ($o -ne "ok") { [OmnicDde]::Done(); return }
    }
    $k = 0; $lastShown = -10
    while (((Get-Date) - $t0).TotalSeconds -lt $Poll) {
        $el = ((Get-Date) - $t0).TotalSeconds
        $k++
        Add-Content -Path $logFile -Value ("{0:N1} s  #{1} request MenuStatus" -f $el, $k)
        $st = if ($OneConv) { [OmnicDde]::Get("MenuStatus CollectSample") } else { Get-Omnic "MenuStatus CollectSample" }
        Add-Content -Path $logFile -Value ("{0:N1} s  #{1} MenuStatus {2}; request Result Current" -f $el, $k, $st)
        $rc = if ($OneConv) { [OmnicDde]::Get("Result Current") } else { Get-Omnic "Result Current" }
        Add-Content -Path $logFile -Value ("{0:N1} s  #{1} Result Current {2}" -f $el, $k, $rc)
        if ($el - $lastShown -ge 5) { "{0,7:N1} s  poll {1}: MenuStatus {2}   Result Current {3}" -f $el, $k, $st, $rc; $lastShown = $el }
        Start-Sleep -Milliseconds 500
    }
    if ($OneConv) { [OmnicDde]::Close() }
    "{0,7:N1} s  done: {1} polls, {2} requests, no crash" -f ((Get-Date) - $t0).TotalSeconds, $k, (2 * $k)
} elseif ($Collect -or $Export -or $Exec) {
    if ($Collect) { $cmd = "[CollectSample `"$Collect`" Auto Polling]" }
    elseif ($Export) { $cmd = "[Export `"$Export`"]" }
    else { $cmd = $Exec }
    $idle = Get-Omnic "MenuStatus CollectSample"
    ""; "  MenuStatus CollectSample before: $idle"
    if ($idle -ne "= 'Enabled'") { "OMNIC is not idle (or does not answer): nothing sent"; [OmnicDde]::Done(); return }
    if (-not $Yes -and (Read-Host "Send $cmd to OMNIC? Type go or set") -notin @("go", "set")) { "not sent"; [OmnicDde]::Done(); return }
    $t0 = Get-Date
    "  execute: " + [OmnicDde]::Execute("OMNIC", "Spectra", $cmd, 10000, [bool]$AnsiExec) + "  ({0:N2} s)" -f ((Get-Date) - $t0).TotalSeconds
    "  Result Error: " + (Get-Omnic "Result Error") + "   (where OMNIC keeps a command's error: Macros\Basic guide, ch. 9)"
    if ($Collect -or $cmd -match 'Collect(Sample|Background)|AutoTune') {
        # every poll goes to a log file as it happens (a crash still leaves the last call there), and a line is
        # printed at each change and every 5 s
        $logDir = Join-Path $HOME "ftir_probe"
        New-Item -ItemType Directory -Force -Path $logDir | Out-Null
        $logFile = Join-Path $logDir ("{0}_collect.log" -f $t0.ToString("yyyyMMdd_HHmmss"))
        "  polls logged to $logFile (one conversation for the watch: P1.10's crashes)"
        $o = [OmnicDde]::Open("OMNIC", "Spectra")
        if ($o -ne "ok") { "  open: $o"; [OmnicDde]::Done(); return }
        $last = ""; $busy = $false; $stopped = $false; $lastShown = -10
        while (((Get-Date) - $t0).TotalSeconds -lt $Watch) {
            $el = ((Get-Date) - $t0).TotalSeconds
            Add-Content -Path $logFile -Value ("{0:N1} s  request MenuStatus" -f $el)
            $st = [OmnicDde]::Get("MenuStatus CollectSample")
            Add-Content -Path $logFile -Value ("{0:N1} s  MenuStatus {1}; request Result Error" -f $el, $st)
            $rc = [OmnicDde]::Get("Result Error")
            $cur = [OmnicDde]::Get("Result Current")
            Add-Content -Path $logFile -Value ("{0:N1} s  Result Error {1}; Result Current {2}" -f $el, $rc, $cur)
            $now = "MenuStatus $st   Result Error $rc   Result Current $cur"
            if ($now -ne $last -or $el - $lastShown -ge 5) { "{0,7:N1} s  {1}" -f $el, $now; $last = $now; $lastShown = $el }
            if ($st -eq "= 'Disabled'") { $busy = $true }
            elseif ($busy -and $st -eq "= 'Enabled'") { "{0,7:N1} s  the collection ended" -f $el; break }
            if ($StopAfter -gt 0 -and -not $stopped -and $el -ge $StopAfter) {
                $ts = Get-Date
                Add-Content -Path $logFile -Value ("{0:N1} s  execute [StopCollect]" -f $el)
                "{0,7:N1} s  StopCollect: {1} ({2:N2} s)" -f $el, [OmnicDde]::Execute("OMNIC", "Spectra", "[StopCollect]", 10000, [bool]$AnsiExec), ((Get-Date) - $ts).TotalSeconds
                $stopped = $true
            }
            Start-Sleep -Milliseconds 500
        }
        [OmnicDde]::Close()
        "{0,7:N1} s  watch over" -f ((Get-Date) - $t0).TotalSeconds
        if (-not $busy) { "  MenuStatus never read Disabled: the collection may not have started (a dialog in OMNIC?)" }
    }
} elseif ($Item) {
    if (-not $Value) { "give -Value with -Item"; [OmnicDde]::Done(); return }
    $before = [OmnicDde]::Request("OMNIC", "Spectra", $Item)
    ""; "  $Item before: $before"
    if (-not $before.StartsWith("= '")) { [OmnicDde]::Done(); return }
    $first = $before.Substring(3, $before.Length - 4)
    if (-not $Yes -and (Read-Host "It will be set to '$Value' and read back$(if ($Keep) { ' (kept)' } else { ", then put back to '$first'" }). Type set or go to go on") -notin @("set", "go")) {
        "not set"; [OmnicDde]::Done(); return
    }
    "  set '$Value': " + [OmnicDde]::Poke("OMNIC", "Spectra", $Item, $Value)
    $after = [OmnicDde]::Request("OMNIC", "Spectra", $Item)
    "  read back: $after"
    if ($Keep) { "  kept (-Keep): it was '$first'"; [OmnicDde]::Done(); return }
    "  put back '$first': " + [OmnicDde]::Poke("OMNIC", "Spectra", $Item, $first)
    $final = [OmnicDde]::Request("OMNIC", "Spectra", $Item)
    "  read back: $final"
    ""; "read_back_matches: $($after -eq "= '$Value'")   put_back_matches: $($final -eq $before)"
    "(read_back_matches may be False only because OMNIC writes the number its own way, e.g. 8 as 8.000000: compare by eye)"
} else {
    ""; "DDE servers answering in this session (service | topic):"
    [OmnicDde]::Servers() | Sort-Object -Unique | ForEach-Object { "  $_" }
    ""; "OMNIC | Spectra:"
    foreach ($i in $Items) { "  $i " + [OmnicDde]::Request("OMNIC", "Spectra", $i) }
}
[OmnicDde]::Done()
