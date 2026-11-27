$ErrorActionPreference = 'Continue'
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

function Shot-Window($name) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if (-not $proc) { Write-Host 'no window'; return }
    $hwnd = $proc.MainWindowHandle
    $rect = New-Object WinCap+RECT
    [WinCap]::GetWindowRect($hwnd, [ref]$rect) | Out-Null
    $w = $rect.Right - $rect.Left
    $h = $rect.Bottom - $rect.Top
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [WinCap]::PrintWindow($hwnd, $hdc, 2) | Out-Null
    $g.ReleaseHdc($hdc)
    $g.Dispose()
    $bmp.Save(('F:\MyRepository\OsloSchools\PowerBI\_preview\' + $name + '.png'), [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Host "shot: $name"
}

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'uia window not found'; exit 1 }

# click refresh-now if present
$btnCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
$btns = $win.FindAll($tree::Descendants, $btnCond)
$hit = $null
foreach ($b in $btns) { try { if ($b.Current.Name -match '^Oppdater n') { $hit = $b; break } } catch { } }
if (-not $hit) { foreach ($b in $btns) { try { if ($b.Current.Name -eq 'Oppdater') { $hit = $b; break } } catch { } } }
if ($hit) {
    Write-Host ('refreshing via: ' + $hit.Current.Name)
    try { $hit.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() } catch { Write-Host ('invoke failed: ' + $_.Exception.Message) }
    Start-Sleep -Seconds 60
} else { Write-Host 'refresh button not found' }
Shot-Window 'map_refreshed'
Write-Host 'done'
