$ErrorActionPreference = 'Continue'
$pbip = 'F:\MyRepository\OsloSchools\PowerBI\Report.pbip'
$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinCap {
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdcBlt, uint nFlags);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
}
"@
function Shot($name) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
    if (-not $proc) { Write-Host 'no Report window'; return }
    $rect = New-Object WinCap+RECT
    [WinCap]::GetWindowRect($proc.MainWindowHandle, [ref]$rect) | Out-Null
    $w = $rect.Right - $rect.Left; $h = $rect.Bottom - $rect.Top
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [WinCap]::PrintWindow($proc.MainWindowHandle, $hdc, 2) | Out-Null
    $g.ReleaseHdc($hdc); $g.Dispose()
    $bmp.Save(('F:\MyRepository\OsloSchools\PowerBI\_preview\' + $name + '.png'), [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Host "shot: $name"
}

$existing = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
if (-not $existing) { Start-Process -FilePath $pbip; Write-Host 'launched' } else { Write-Host 'report already open' }
$deadline = (Get-Date).AddSeconds(200)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'no report window'; exit 1 }
Write-Host ('window: ' + $proc.MainWindowTitle)
Start-Sleep -Seconds 20

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'uia window not found'; exit 1 }

$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$cands = @()
foreach ($e in $all) {
    try {
        if ($e.Current.Name -match '^Oppdater') {
            $cands += ('[' + $e.Current.ControlType.ProgrammaticName + '] ' + $e.Current.Name)
        }
    } catch { }
}
Write-Host 'refresh candidates:'
$cands | Select-Object -First 12 | ForEach-Object { Write-Host ('  ' + $_) }

$clicked = $false
foreach ($e in $all) {
    try {
        if ($e.Current.Name -match '^Oppdater' -and -not $clicked) {
            try {
                $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
                Write-Host ('invoked: ' + $e.Current.Name)
                $clicked = $true
            } catch { }
        }
    } catch { }
}
if ($clicked) { Start-Sleep -Seconds 110 } else { Write-Host 'nothing invoked' }
Shot 'map_final'
$alive = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
Write-Host ('alive: ' + [bool]$alive)
$newest = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop" -Filter 'FrownSnapShot*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Write-Host ('newest frown: ' + $newest.LastWriteTime)
