$ErrorActionPreference = 'Continue'
$pbip = 'F:\MyRepository\OsloSchools\PowerBI_test\Report.pbip'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W {
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, UIntPtr e);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr d, uint f);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
}
"@
function ClickEl($el, $scale) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    [W]::SetCursorPos([int](($r.X + $r.Width / 2) * $scale), [int](($r.Y + $r.Height / 2) * $scale)) | Out-Null
    Start-Sleep -Milliseconds 250
    [W]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero)
    [W]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero)
    return $true
}
function Shot($proc, $name) {
    $rect = New-Object W+RECT
    [W]::GetWindowRect($proc.MainWindowHandle, [ref]$rect) | Out-Null
    $w = $rect.Right - $rect.Left; $h = $rect.Bottom - $rect.Top
    if ($w -le 0 -or $h -le 0) { return }
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [W]::PrintWindow($proc.MainWindowHandle, $hdc, 2) | Out-Null
    $g.ReleaseHdc($hdc); $g.Dispose()
    $bmp.Save("F:\MyRepository\OsloSchools\PowerBI\_preview\$name.png",
              [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Host "shot: $name"
}

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) {
    Start-Process -FilePath $pbip
    $deadline = (Get-Date).AddSeconds(240)
    while ((Get-Date) -lt $deadline) {
        $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue |
            Where-Object { $_.MainWindowTitle } | Select-Object -First 1
        if ($proc) { break }
        Start-Sleep -Seconds 3
    }
}
if (-not $proc) { Write-Host 'no window'; exit 1 }
Write-Host ('window: ' + $proc.MainWindowTitle)
Start-Sleep -Seconds 30

$scale = [W]::GetDpiForWindow($proc.MainWindowHandle) / 96.0
Write-Host ('dpi scale: ' + $scale)
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children,
    (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$targets = @()
foreach ($e in $all) {
    try {
        if ($e.Current.Name -match '^Oppdater n') { $targets += $e }
    } catch { }
}
Write-Host ('refresh-now candidates: ' + $targets.Count)
if ($targets.Count -gt 0) {
    ClickEl $targets[0] $scale | Out-Null
    Write-Host 'clicked refresh-now'
} else {
    foreach ($e in $all) {
        try { if ($e.Current.Name -eq 'Oppdater' -and $e.Current.ControlType.ProgrammaticName -match 'Button') { $targets += $e } } catch { }
    }
    Write-Host ('ribbon refresh candidates: ' + $targets.Count)
    if ($targets.Count -gt 0) { ClickEl $targets[0] $scale | Out-Null; Write-Host 'clicked ribbon refresh' }
}
Start-Sleep -Seconds 150
Shot $proc 'refresh_test'
# dialog text
$wins = $ae::RootElement.FindAll($tree::Children,
    (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Window)))
foreach ($w in $wins) {
    try {
        if ($w.Current.ProcessId -eq $proc.Id -and $w.Current.Name -match 'Oppdater|Last inn|Feil') {
            Write-Host ('DIALOG: ' + $w.Current.Name)
            $texts = $w.FindAll($tree::Descendants,
                (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,
                    [System.Windows.Automation.ControlType]::Text)))
            foreach ($t in $texts) { try { if ($t.Current.Name) { Write-Host ('   ' + $t.Current.Name) } } catch { } }
        }
    } catch { }
}
$newest = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop" -Filter 'FrownSnapShot*' |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
Write-Host ('newest frown: ' + $newest.LastWriteTime)
