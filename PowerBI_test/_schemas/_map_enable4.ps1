$ErrorActionPreference = 'Continue'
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
$script:dpiScale = 1.5

function Click-El($el) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    $x = [int](($r.X + $r.Width / 2) * $script:dpiScale)
    $y = [int](($r.Y + $r.Height / 2) * $script:dpiScale)
    [Win32Fg]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 200
    [Win32Fg]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero)
    [Win32Fg]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero)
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

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
$hwnd = $proc.MainWindowHandle
$dpi = [Win32Fg]::GetDpiForWindow($hwnd)
$script:dpiScale = $dpi / 96.0
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 1
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'window not found'; exit 1 }

# 1) click Sikkerhet nav item
$sec = Find-All-Matching $win '^\s*Sikkerhet\s*$' 'ListItem|TreeItem|Button'
if (-not $sec) {
    Write-Host 'Sikkerhet nav not found; candidates:'
    $c = Find-All-Matching $win 'Sikkerhet' '.'
    foreach ($x in $c) { try { Write-Host ('  [' + $x.Current.ControlType.ProgrammaticName + '] ' + $x.Current.Name) } catch { } }
    exit 1
}
Write-Host 'clicking Sikkerhet (' + $sec[0].Current.ControlType.ProgrammaticName + ')'
$res = Invoke-El $sec[0]
if ($res -eq 'none') { Click-El $sec[0] | Out-Null; $res = 'click' }
Write-Host ('sikkerhet: ' + $res)
Start-Sleep -Seconds 3
Shot 'security2_'

# 2) find and toggle the map checkbox
$chk = $null
$checks = Find-All-Matching $win 'Kart' 'CheckBox'
foreach ($c in $checks) {
    try { Write-Host ('checkbox candidate: ' + $c.Current.Name + ' state=' + $c.Current.ToggleState) } catch { }
}
if ($checks) { $chk = $checks[0] }
if (-not $chk) {
    Write-Host 'map checkbox not found in security section'
    $allChecks = Find-All-Matching $win '' 'CheckBox'
    foreach ($c in $allChecks) { try { Write-Host ('  - ' + $c.Current.Name) } catch { } }
    Shot 'nocheck2_'
    exit 1
}
Write-Host ('toggling: ' + $chk.Current.Name)
$chk.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle()
Start-Sleep -Seconds 1
Write-Host ('state after toggle: ' + $chk.Current.ToggleState)
Shot 'toggled2_'

# 3) OK
$oks = Find-All-Matching $win '^\s*OK\s*$' 'Button'
if ($oks) { Invoke-El $oks[0] | Out-Null; Write-Host 'OK invoked' } else { Write-Host 'OK not found'; Click-El $chk | Out-Null }
Start-Sleep -Seconds 6
Shot 'okclosed_'

# 4) refresh if needed
$refs = Find-All-Matching $win '^Oppdater n' 'Button'
if ($refs.Count -gt 0) {
    Invoke-El $refs[0] | Out-Null
    Write-Host 'refresh invoked'
    Start-Sleep -Seconds 50
}
Shot 'page1_map_'

# 5) switch to page 2 and 3, screenshot each
$p2 = Find-All-Matching $win '^\s*Resultater\s*$' 'TabItem|ListItem|Button'
if ($p2) { $res = Invoke-El $p2[0]; if ($res -eq 'none') { Click-El $p2[0] | Out-Null }; Start-Sleep -Seconds 6; Shot 'page2_'; Write-Host ('page2: ' + $res) }
$p3 = Find-All-Matching $win 'Trivsel og mobbing' 'TabItem|ListItem|Button'
if ($p3) { $res = Invoke-El $p3[0]; if ($res -eq 'none') { Click-El $p3[0] | Out-Null }; Start-Sleep -Seconds 6; Shot 'page3_'; Write-Host ('page3: ' + $res) }
$p1 = Find-All-Matching $win '^\s*Skolekart\s*$' 'TabItem|ListItem|Button'
if ($p1) { $res = Invoke-El $p1[0]; if ($res -eq 'none') { Click-El $p1[0] | Out-Null }; Start-Sleep -Seconds 6; Shot 'page1_final_'; Write-Host ('page1: ' + $res) }
Write-Host 'done'
