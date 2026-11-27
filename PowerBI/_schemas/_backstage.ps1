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
        $bmp.Save((Join-Path $preview ($name + $i + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose()
        $i++
    }
    Write-Host "shot: $name"
}

if (-not (Get-Process PBIDesktop -ErrorAction SilentlyContinue)) { Start-Process -FilePath $pbip }
$deadline = (Get-Date).AddSeconds(180)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'report window not found'; exit 1 }
Start-Sleep -Seconds 10
$hwnd = $proc.MainWindowHandle
[Win32Fg]::ShowWindow($hwnd, 3) | Out-Null
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 3

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
Write-Host ('window: ' + $win.Current.Name)

# click Fil
$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$filTab = $null
foreach ($e in $all) {
    try { if ($e.Current.Name -eq 'Fil' -and $e.Current.ControlType.ProgrammaticName -match 'TabItem') { $filTab = $e; break } } catch { }
}
if ($filTab) { Click-Rect $filTab | Out-Null; Write-Host 'Fil clicked' } else { Write-Host 'Fil tab not found' }
Start-Sleep -Seconds 3
Shot 'backstage_'

# enumerate now-visible elements
$all2 = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
Write-Host '--- elements after Fil ---'
foreach ($e in $all2) {
    try {
        $n = $e.Current.Name
        $ct = $e.Current.ControlType.ProgrammaticName
        if ($n -and $n.Length -lt 50 -and $ct -match 'Button|MenuItem|ListItem|Text') {
            Write-Host ('  [' + $ct + '] ' + $n)
        }
    } catch { }
}
