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
}
"@

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
$hwnd = $proc.MainWindowHandle
[Win32Fg]::ShowWindow($hwnd, 9) | Out-Null
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 2

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'uia window not found'; exit 1 }

# click "Oppdater n..." (Refresh now) - ASCII-safe regex
$btnCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
$btns = $win.FindAll($tree::Descendants, $btnCond)
$hit = $null
foreach ($b in $btns) { if ($b.Current.Name -match '^Oppdater n') { $hit = $b; break } }
if (-not $hit) { Write-Host 'refresh-now button not found'; exit 1 }
Write-Host ('clicking: ' + $hit.Current.Name)
$inv = $hit.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
$inv.Invoke()

# wait for refresh: poll until the refresh-now button is gone (max ~150s)
$deadline = (Get-Date).AddSeconds(150)
$done = $false
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 5
    $still = $null
    foreach ($b in $btns) {
        try { if ($b.Current.Name -match '^Oppdater n') { $still = $b; break } } catch { }
    }
    if (-not $still) { $done = $true; break }
}
Write-Host ('refresh finished: ' + $done)
Start-Sleep -Seconds 6

# dialog texts + screenshot
$dlgCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)
$topWindows = $ae::RootElement.FindAll($tree::Children, $dlgCond)
Write-Host '--- windows of this process ---'
foreach ($w in $topWindows) {
    try { if ($w.Current.ProcessId -eq $proc.Id -and $w.Current.Name) { Write-Host ('  ' + $w.Current.Name) } } catch { }
}

$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'
$i = 0
foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
    $bounds = $s.Bounds
    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $path = Join-Path $preview ("refreshed" + $i + ".png")
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "saved $path"
    $i++
}
