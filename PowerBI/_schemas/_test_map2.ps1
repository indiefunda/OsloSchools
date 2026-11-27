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
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if (-not $proc) { Write-Host 'no window to capture'; return }
    $rect = New-Object WinCap+RECT
    [WinCap]::GetWindowRect($proc.MainWindowHandle, [ref]$rect) | Out-Null
    $w = $rect.Right - $rect.Left; $h = $rect.Bottom - $rect.Top
    if ($w -le 0 -or $h -le 0) { return }
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [WinCap]::PrintWindow($proc.MainWindowHandle, $hdc, 2) | Out-Null
    $g.ReleaseHdc($hdc); $g.Dispose()
    $bmp.Save(('F:\MyRepository\OsloSchools\PowerBI\_preview\' + $name + '.png'), [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Host "shot: $name"
}

Get-Process PBIDesktop -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
Start-Process -FilePath $pbip
$deadline = (Get-Date).AddSeconds(200)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'app never opened'; exit 1 }
Write-Host ('opened: ' + $proc.MainWindowTitle)
Start-Sleep -Seconds 18

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'uia window not found'; exit 1 }
$btnCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
$btns = $win.FindAll($tree::Descendants, $btnCond)
$hit = $null
foreach ($b in $btns) { try { if ($b.Current.Name -match '^Oppdater n') { $hit = $b; break } } catch { } }
if (-not $hit) { foreach ($b in $btns) { try { if ($b.Current.Name -eq 'Oppdater') { $hit = $b; break } } catch { } } }
if ($hit) {
    Write-Host ('refresh via: ' + $hit.Current.Name)
    try { $hit.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() } catch { Write-Host ('invoke failed: ' + $_.Exception.Message) }
    Start-Sleep -Seconds 80
} else { Write-Host 'no refresh button' }

$alive = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
Write-Host ('alive after refresh: ' + [bool]$alive)
$newest = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop" -Filter 'FrownSnapShot*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Write-Host ('newest frown: ' + $newest.Name + ' @ ' + $newest.LastWriteTime)
Shot 'map_test2'
Write-Host 'done'
