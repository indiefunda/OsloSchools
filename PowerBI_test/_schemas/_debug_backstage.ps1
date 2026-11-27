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
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
}
"@
$MOUSEEVENTF_LEFTDOWN = 2
$MOUSEEVENTF_LEFTUP = 4

function Click-Rect($el) {
    $r = $el.Current.BoundingRectangle
    if ($r.IsEmpty) { return $false }
    [Win32Fg]::SetCursorPos([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2)) | Out-Null
    Start-Sleep -Milliseconds 200
    [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTDOWN, 0, 0, 0, [UIntPtr]::Zero)
    [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTUP, 0, 0, 0, [UIntPtr]::Zero)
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
[Win32Fg]::ShowWindow($hwnd, 3) | Out-Null
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 2
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'window not found'; exit 1 }

$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$filTab = $null
foreach ($e in $all) {
    try { if ($e.Current.Name -eq 'Fil' -and $e.Current.ControlType.ProgrammaticName -match 'TabItem') { $filTab = $e; break } } catch { }
}
if (-not $filTab) { Write-Host 'Fil tab not found'; exit 1 }
Click-Rect $filTab | Out-Null
Start-Sleep -Seconds 3
Shot 'backstage2_'

$all2 = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
Write-Host ('elements after Fil: ' + $all2.Count)
$seen = @{}
foreach ($e in $all2) {
    try {
        $n = $e.Current.Name
        $ct = $e.Current.ControlType.ProgrammaticName
        $r = $e.Current.BoundingRectangle
        if ($n -and $n.Length -lt 45 -and -not $seen.ContainsKey($n + '|' + $ct)) {
            $seen[$n + '|' + $ct] = $true
            $x = [int]$r.X; $y = [int]$r.Y
            $inLeft = ($x -ge 0 -and $x -lt 700 -and $y -ge 100 -and $y -lt 1300)
            if ($inLeft -or $n -match 'Alternativ|Innstilling|Sikker') {
                Write-Host ('  [' + $ct + '] (' + $x + ',' + $y + ') ' + $n)
            }
        }
    } catch { }
}
