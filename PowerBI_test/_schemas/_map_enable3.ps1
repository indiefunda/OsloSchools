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
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr hWnd);
}
"@
$MOUSEEVENTF_LEFTDOWN = 2
$MOUSEEVENTF_LEFTUP = 4
$MOUSEEVENTF_WHEEL = 0x0800

$script:dpiScale = 1.0

function Click-El($el) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    $x = [int](($r.X + $r.Width / 2) * $script:dpiScale)
    $y = [int](($r.Y + $r.Height / 2) * $script:dpiScale)
    [Win32Fg]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 200
    [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTDOWN, 0, 0, 0, [UIntPtr]::Zero)
    [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTUP, 0, 0, 0, [UIntPtr]::Zero)
    return $true
}
function Wheel-At($el, $times) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    $x = [int](($r.X + $r.Width / 2) * $script:dpiScale)
    $y = [int](($r.Y + $r.Height / 2) * $script:dpiScale)
    [Win32Fg]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 150
    for ($i = 0; $i -lt $times; $i++) {
        [Win32Fg]::mouse_event($MOUSEEVENTF_WHEEL, 0, 0, [int]-120, [UIntPtr]::Zero)
        Start-Sleep -Milliseconds 120
    }
    return $true
}
function Invoke-El($el) {
    try { $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); return 'invoke' } catch { }
    try { $el.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select(); return 'select' } catch { }
    try { $el.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle(); return 'toggle' } catch { }
    return 'none'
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
$deadline = (Get-Date).AddSeconds(200)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'report never opened'; exit 1 }
Write-Host 'report opened'
Start-Sleep -Seconds 14
$hwnd = $proc.MainWindowHandle
[Win32Fg]::ShowWindow($hwnd, 3) | Out-Null
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 2
$dpi = [Win32Fg]::GetDpiForWindow($hwnd)
$script:dpiScale = $dpi / 96.0
Write-Host ('dpi=' + $dpi + ' scale=' + $script:dpiScale)

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'window not found'; exit 1 }

# 1) Fil tab - invoke
$filTabs = Find-All-Matching $win '^Fil$' 'TabItem'
if (-not $filTabs) { Write-Host 'Fil tab not found'; exit 1 }
$res = Invoke-El $filTabs[0]
Write-Host ('Fil: ' + $res)
Start-Sleep -Seconds 3

# 2) Alternativer og innstillinger - exact, allow spaces
$altItems = Find-All-Matching $win '^\s*Alternativer og innstillinger\s*$' '.'
if (-not $altItems) {
    $altItems = Find-All-Matching $win 'Alternativer og innstillinger' 'ListItem|Button'
}
if (-not $altItems) {
    Write-Host 'options menu item not found'
    $cand = Find-All-Matching $win 'Alternativ' '.'
    foreach ($c in $cand) { try { Write-Host ('  [' + $c.Current.ControlType.ProgrammaticName + '] ' + $c.Current.Name) } catch { } }
    Shot 'opt_notfound_'
    exit 1
}
$res = Invoke-El $altItems[0]
Write-Host ('alt: ' + $res + ' on ' + $altItems[0].Current.Name)
Start-Sleep -Seconds 3

# 3) Alternativer submenu
$subItems = Find-All-Matching $win '^\s*Alternativer\s*$' 'MenuItem|ListItem|Button'
if (-not $subItems) { Write-Host 'submenu not found'; Shot 'submenu_notfound_'; exit 1 }
$res = Invoke-El $subItems[0]
Write-Host ('sub: ' + $res)
Start-Sleep -Seconds 5
Shot 'options2_'

# 4) scroll dialog content until map checkbox appears
$chk = $null
for ($round = 0; $round -lt 16 -and -not $chk; $round++) {
    $checks = Find-All-Matching $win 'Kart' 'CheckBox'
    if ($checks) { $chk = $checks[0]; break }
    $anchor = $null
    $t = Find-All-Matching $win 'Sikkerhet|Tidsintelligens|DAX-virkem|Bakgrunnsdata' 'Text|Group'
    if ($t) { $anchor = $t[0] }
    if (-not $anchor) { Write-Host 'no anchor for scrolling'; break }
    Wheel-At $anchor 4 | Out-Null
    Start-Sleep -Milliseconds 900
}
if (-not $chk) {
    Write-Host 'checkbox still not found'
    $allChecks = Find-All-Matching $win '' 'CheckBox'
    Write-Host ('checkboxes found: ' + $allChecks.Count)
    foreach ($c in $allChecks) { try { Write-Host ('  - ' + $c.Current.Name) } catch { } }
    Shot 'nocheck_'
    exit 1
}
Write-Host ('checkbox: ' + $chk.Current.Name + ' state=' + $chk.Current.ToggleState)
$chk.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle()
Start-Sleep -Seconds 1
Write-Host ('after toggle: ' + $chk.Current.ToggleState)

# 5) OK
$oks = Find-All-Matching $win '^\s*OK\s*$' 'Button'
if ($oks) {
    $res = Invoke-El $oks[0]
    Write-Host ('OK: ' + $res)
} else {
    Write-Host 'OK not found'
}
Start-Sleep -Seconds 6
Shot 'after_ok_'

# 6) refresh now if present
$refs = Find-All-Matching $win '^Oppdater n' 'Button'
if ($refs.Count -gt 0) { Invoke-El $refs[0] | Out-Null; Write-Host 'refresh clicked'; Start-Sleep -Seconds 45 }
Shot 'final_map_'
Write-Host 'done'
