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
function Shot($name) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if (-not $proc) { Write-Host 'no window'; return }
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
function Find-All($root, $regex, $typeRegex) {
    $ae = [System.Windows.Automation.AutomationElement]
    $tree = [System.Windows.Automation.TreeScope]
    $all = $root.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $out = @()
    foreach ($e in $all) {
        try { if ($e.Current.Name -match $regex -and $e.Current.ControlType.ProgrammaticName -match $typeRegex) { $out += $e } } catch { }
    }
    return $out
}
function Activate($el) {
    try { $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); return 'invoke' } catch { }
    try { $el.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select(); return 'select' } catch { }
    return 'none'
}

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'window not found'; exit 1 }

# list page tabs
$tabs = Find-All $win '' 'TabItem'
Write-Host 'page tabs:'
foreach ($t in $tabs) { try { Write-Host ('  - ' + $t.Current.Name) } catch { } }

foreach ($name in @('Resultater', 'Trivsel og mobbing')) {
    $hit = $null
    foreach ($t in $tabs) { try { if ($t.Current.Name -eq $name) { $hit = $t; break } } catch { } }
    if ($hit) {
        $how = Activate $hit
        Write-Host ("activated $name via $how")
        Start-Sleep -Seconds 8
        Shot ('page_' + ($name -replace ' ', '_'))
    } else { Write-Host "tab not found: $name" }
}

# back to page 1
$p1 = $null
foreach ($t in $tabs) { try { if ($t.Current.Name -eq 'Skolekart') { $p1 = $t; break } } catch { } }
if ($p1) { Activate $p1 | Out-Null; Start-Sleep -Seconds 6; Shot 'page1_final' }

$alive = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
Write-Host ('alive: ' + [bool]$alive)
$newest = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop" -Filter 'FrownSnapShot*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Write-Host ('newest frown: ' + $newest.LastWriteTime)
Write-Host 'done'
