$ErrorActionPreference = 'Continue'
$src = 'F:\MyRepository\OsloSchools\PowerBI'
$dst = 'F:\MyRepository\OsloSchools\PowerBI_test'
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

# fresh copy without caches
if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
robocopy $src $dst /E /XD .pbi /NFL /NDL /NJH /NJS | Out-Null
Write-Host "copied to $dst"

Get-Process PBIDesktop -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowTitle -like '*test*' } |
    Stop-Process -Force -ErrorAction SilentlyContinue

Start-Process -FilePath (Join-Path $dst 'Report.pbip')
$deadline = (Get-Date).AddSeconds(240)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue |
        Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'app never opened'; exit 1 }
Write-Host ('opened: ' + $proc.MainWindowTitle)
Start-Sleep -Seconds 25

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children,
    (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$hit = $null
foreach ($e in $all) {
    try {
        if ($e.Current.Name -match '^Oppdater' -and $e.Current.ControlType.ProgrammaticName -match 'Button') {
            $hit = $e; break
        }
    } catch { }
}
if ($hit) {
    Write-Host ('refresh via: ' + $hit.Current.Name)
    try { $hit.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() } catch { Write-Host 'invoke failed' }
} else { Write-Host 'no refresh button found' }

Start-Sleep -Seconds 120

# collect dialogs of this process and their text
$wins = $ae::RootElement.FindAll($tree::Children,
    (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Window)))
Write-Host '--- windows / dialogs ---'
foreach ($w in $wins) {
    try {
        if ($w.Current.ProcessId -eq $proc.Id -and $w.Current.Name) {
            Write-Host ('WINDOW: ' + $w.Current.Name)
            $texts = $w.FindAll($tree::Descendants,
                (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,
                    [System.Windows.Automation.ControlType]::Text)))
            $n = 0
            foreach ($t in $texts) {
                try {
                    if ($t.Current.Name) { Write-Host ('   T: ' + $t.Current.Name); $n++ }
                } catch { }
                if ($n -gt 20) { break }
            }
        }
    } catch { }
}

$newest = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop" -Filter 'FrownSnapShot*' |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
Write-Host ('newest frown: ' + $newest.LastWriteTime)
Write-Host ('alive: ' + [bool](Get-Process PBIDesktop -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowTitle }))
