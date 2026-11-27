$ErrorActionPreference = 'Continue'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Fg {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
}
"@

function Click-Rect($el) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    $x = [int]($r.X + $r.Width / 2)
    $y = [int]($r.Y + $r.Height / 2)
    [Win32Fg]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 200
    [Win32Fg]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero)
    [Win32Fg]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero)
    return $true
}
function Shot($name) {
    $i = 0
    foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
        $bounds = $s.Bounds
        $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
        $bmp.Save((Join-Path 'F:\MyRepository\OsloSchools\PowerBI\_preview' ($name + $i + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose()
        $i++
    }
    Write-Host "shot: $name"
}

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
$hwnd = $proc.MainWindowHandle
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 1

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
Write-Host ('elements: ' + $all.Count)

# find security nav item
$sec = $null
foreach ($e in $all) {
    try { if ($e.Current.Name -eq 'Sikkerhet') { Write-Host ('found Sikkerhet [' + $e.Current.ControlType.ProgrammaticName + ']'); $sec = $e; break } } catch { }
}
if (-not $sec) {
    Write-Host 'Sikkerhet not found; listing candidates:'
    foreach ($e in $all) {
        try { $n = $e.Current.Name; if ($n -match 'Sikker|Kart|Globalt|Gjeldende') { Write-Host ('  [' + $e.Current.ControlType.ProgrammaticName + '] ' + $n) } } catch { }
    }
    exit 1
}
Click-Rect $sec | Out-Null
Start-Sleep -Seconds 2
Shot 'security_'

# find map checkbox
$all2 = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$chk = $null
foreach ($e in $all2) {
    try {
        if ($e.Current.ControlType.ProgrammaticName -match 'CheckBox' -and $e.Current.Name -match 'Kart') {
            Write-Host ('found checkbox: ' + $e.Current.Name + ' state=' + $e.Current.ToggleState)
            $chk = $e; break
        }
    } catch { }
}
if (-not $chk) { Write-Host 'map checkbox not found'; Shot 'no_checkbox_'; exit 1 }
$tp = $chk.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
$tp.Toggle()
Start-Sleep -Seconds 1
Write-Host ('after toggle: ' + $chk.Current.ToggleState)
Shot 'toggled_'

# OK
$ok = $null
foreach ($e in $all2) {
    try { if ($e.Current.Name -eq 'OK' -and $e.Current.ControlType.ProgrammaticName -match 'Button') { $ok = $e; break } } catch { }
}
if ($ok) { Click-Rect $ok | Out-Null; Write-Host 'OK clicked' } else { Write-Host 'OK not found' }
Start-Sleep -Seconds 5
Shot 'final_'
