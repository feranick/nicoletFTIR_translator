# dde_check.ps1 - ftirt probes P1.3 and P1.4: OMNIC 9's own DDE (service OMNIC, topic Spectra), without Macros\Pro.
# Windows PowerShell 5.1, nothing to install. Run it on the FTIR PC's desktop (not over SSH), OMNIC open and idle,
# PowerShell started the same way as OMNIC (as administrator only if OMNIC is). planning.md 1.3 says what counts as
# passed. Save it as a file and run it (a pasted script runs line by line):
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1
#       P1.3, read only: the session's DDE servers and a few Collect items (or -Items "Collect NumScans","...")
#   powershell -ExecutionPolicy Bypass -File .\dde_check.ps1 -Item "Collect NumScans" -Value 8
#       P1.4: reads the item, sets it after you type `set`, reads it back, puts the first value back, reads that.
#       A setting only: nothing is collected or run.
param([string[]]$Items = @("Collect NumScans", "Collect Resolution", "Collect FinalFormat", "Collect BackgroundHandling",
                           "Collect NumDataPts", "MenuStatus CollectSample"),
      [string]$Item, [string]$Value)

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
}
'@

if (-not [OmnicDde]::Init()) { "DdeInitialize failed"; return }
$me = Get-Process -Id $PID
"This PowerShell: session $($me.SessionId), $([IntPtr]::Size * 8)-bit, $((Get-Date).ToString('s'))"
$om = Get-Process omnic32 -ErrorAction SilentlyContinue
if ($om) { $om | ForEach-Object { "OMNIC: omnic32.exe pid $($_.Id), session $($_.SessionId), $($_.MainWindowTitle)" } } else { "OMNIC: omnic32.exe is not running in any session this account can see" }

if ($Item) {
    if (-not $Value) { "give -Value with -Item"; [OmnicDde]::Done(); return }
    $before = [OmnicDde]::Request("OMNIC", "Spectra", $Item)
    ""; "  $Item before: $before"
    if (-not $before.StartsWith("= '")) { [OmnicDde]::Done(); return }
    $first = $before.Substring(3, $before.Length - 4)
    if ((Read-Host "It will be set to '$Value', read back and put back to '$first'. Type set to go on") -ne "set") {
        "not set"; [OmnicDde]::Done(); return
    }
    "  set '$Value': " + [OmnicDde]::Poke("OMNIC", "Spectra", $Item, $Value)
    $after = [OmnicDde]::Request("OMNIC", "Spectra", $Item)
    "  read back: $after"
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
