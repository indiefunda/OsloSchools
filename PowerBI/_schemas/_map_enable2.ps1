$ErrorActionPreference = 'Continue'
$pbip = 'F:\MyRepository\OsloSchools\PowerBI\Report.pbip'
$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Fg {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT pt);
    public struct POINT { public int X; public int Y; }
}
"@
$MOUSEEVENTF_LEFTDOWN = 2
$MOUSEEVENTF_LEFTUP = 4
$MOUSEEVENTF_WHEEL = 0x0800

function Click-Rect($el) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    [Win32Fg]::SetCursorPos([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2)) | Out-Null
    Start-Sleep -Milliseconds 200
    [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTDOWN, 0, 0, 0, [UIntPtr]::Zero)
    [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTUP, 0, 0, 0, [UIntPtr]::Zero)
    return $true
}
function Wheel-Rect($el, $times) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    [Win32Fg]::SetCursorPos([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2)) | Out-Null
    Start-Sleep -Milliseconds 200
    for ($i = 0; $i -lt $times; $i++) {
        [Win32Fg]::mouse_event($MOUSEEVENTF_WHEEL, 0, 0, [int]-120, [UIntPtr]::Zero)
        Start-Sleep -Milliseconds 120
    }
    return $true
}
function Shot($name) {
    $i = 0
    foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
        $bounds = $s.Bounds
        $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
        $bmp.Save((Join-Path $preview ($name + $i + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose()
        $i++
    }
    Write-Host "shot: $name"
}
function Find-All-Matching($root, $regex, $typeRegex) {
    $ae = [System.Windows.Automation.AutomationElement]
    $tree = [System.Windows.Automation.TreeScope]
    $all = $root.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $out = @()
    foreach ($e in $all) {
        try {
            $n = $e.Current.Name
            $ct = $e.Current.ControlType.ProgrammaticName
            if ($n -match $regex -and ($ct -match $typeRegex)) { $out += $e }
        } catch { }
    }
    return $out
}

# clean start
Get-Process PBIDesktop -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
Start-Process -FilePath $pbip
$deadline = (Get-Date).AddSeconds(180)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'report never opened'; exit 1 }
Write-Host 'report opened'
Start-Sleep -Seconds 12
$hwnd = $proc.MainWindowHandle
[Win32Fg]::ShowWindow($hwnd, 3) | Out-Null
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 2

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'window not found'; exit 1 }

# Fil tab
$filTabs = Find-All-Matching $win '^Fil$' 'TabItem'
if (-not $filTabs) { Write-Host 'Fil tab not found'; exit 1 }
Click-Rect $filTabs[0] | Out-Null
Write-Host 'Fil clicked'
Start-Sleep -Seconds 2

# Alternativer og innstillinger (exact match only - the map error text also contains these words)
$altItems = Find-All-Matching $win '^Alternativer og innstillinger$' 'Button|Text|MenuItem|ListItem'
if (-not $altItems) { Write-Host 'alternativer item not found'; exit 1 }
Write-Host 'clicking: ' + $altItems[0].Current.Name
Click-Rect $altItems[0] | Out-Null
Start-Sleep -Seconds 2

# submenu Alternativer
$subItems = Find-All-Matching $win '^Alternativer$' 'Button|Text|MenuItem|ListItem'
if (-not $subItems) { Write-Host 'submenu item not found'; exit 1 }
Write-Host 'clicking sub: ' + $subItems[0].Current.Name
Click-Rect $subItems[0] | Out-Null
Start-Sleep -Seconds 5
Shot 'options_open_'

# find the map checkbox; scroll until found
$chk = $null
for ($round = 0; $round -lt 14 -and -not $chk; $round++) {
    $checks = Find-All-Matching $win 'Kart' 'CheckBox'
    if ($checks) { $chk = $checks[0]; break }
    # scroll: find any scrollable element inside the dialog area (Text in dialog)
    $texts = Find-All-Matching $win 'Typeidentifisering|Bakgrunnsdata|Parallell innlastning|Tidsintelligens|DAX-virkem' 'Text'
    if ($texts) { Wheel-Rect $texts[0] 3 | Out-Null } else { Write-Host 'dialog text not found for scrolling' }
    Start-Sleep -Milliseconds 700
}
if (-not $chk) {
    Write-Host 'map checkbox still not found'
    $checks2 = Find-All-Matching $win '' 'CheckBox'
    Write-Host ('all checkboxes (' + $checks2.Count + '):')
    foreach ($c in $checks2) { try { Write-Host ('  - ' + $c.Current.Name) } catch { } }
    Shot 'no_checkbox_'
    exit 1
}
Write-Host ('found checkbox: ' + $chk.Current.Name + ' state=' + $chk.Current.ToggleState)
$chk.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle()
Start-Sleep -Seconds 1
Write-Host ('after toggle: ' + $chk.Current.ToggleState)
Shot 'toggled_'

# OK button
$oks = Find-All-Matching $win '^OK$' 'Button'
if ($oks) { Click-Rect $oks[0] | Out-Null; Write-Host 'OK clicked' } else { Write-Host 'OK not found'; exit 1 }
Start-Sleep -Seconds 5
Shot 'options_closed_'

# refresh if the refresh-now button exists, else screenshot
$refs = Find-All-Matching $win '^Oppdater n' 'Button'
if ($refs.Count -gt 0) {
    Click-Rect $refs[0] | Out-Null
    Write-Host 'refresh now clicked'
    Start-Sleep -Seconds 40
}
Shot 'map_enabled_'
Write-Host 'done'
