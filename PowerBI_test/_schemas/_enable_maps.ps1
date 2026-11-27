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
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
}
"@

function Get-MainWindow {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if (-not $proc) { return $null }
    $ae = [System.Windows.Automation.AutomationElement]
    $tree = [System.Windows.Automation.TreeScope]
    return $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
}

function Invoke-Element($el) {
    try {
        $p = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $p.Invoke(); return $true
    } catch {
        try {
            $s = $el.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
            $s.Select(); return $true
        } catch { return $false }
    }
}

function Find-ByRegex($root, $regex) {
    $ae = [System.Windows.Automation.AutomationElement]
    $tree = [System.Windows.Automation.TreeScope]
    $all = $root.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($e in $all) {
        try { if ($e.Current.Name -match $regex) { return $e } } catch { }
    }
    return $null
}

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
$hwnd = $proc.MainWindowHandle
[Win32Fg]::ShowWindow($hwnd, 3) | Out-Null
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 2
$win = Get-MainWindow
if (-not $win) { Write-Host 'main window not found'; exit 1 }
Write-Host ('window: ' + $win.Current.Name)

# --- open Options: Fil -> Alternativer og innstillinger -> Alternativer ---
$filTab = Find-ByRegex $win '^Fil$'
if (-not $filTab) { Write-Host 'Fil tab not found'; exit 1 }
Invoke-Element $filTab | Out-Null
Start-Sleep -Seconds 2
Write-Host 'Fil opened'

$alt = Find-ByRegex $win 'Alternativer og innstillinger|Alternativer og'
if (-not $alt) {
    Write-Host 'options item not found; listing candidates:'
    $ae = [System.Windows.Automation.AutomationElement]
    $tree = [System.Windows.Automation.TreeScope]
    $all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($e in $all) {
        try { if ($e.Current.Name -match 'Alternativ|Innstilling') { Write-Host ('  [' + $e.Current.ControlType.ProgrammaticName + '] ' + $e.Current.Name) } } catch { }
    }
    exit 1
}
Invoke-Element $alt | Out-Null
Start-Sleep -Seconds 2
Write-Host ('clicked: ' + $alt.Current.Name)

$optItem = Find-ByRegex $win '^Alternativer$'
if (-not $optItem) { Write-Host 'Alternativer submenu item not found'; exit 1 }
Invoke-Element $optItem | Out-Null
Write-Host 'clicked Alternativer - waiting for dialog'
Start-Sleep -Seconds 4

# --- options dialog ---
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$dlgCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)
$wins = $ae::RootElement.FindAll($tree::Children, $dlgCond)
$dlg = $null
foreach ($w in $wins) {
    try {
        if ($w.Current.ProcessId -eq $proc.Id -and $w.Current.Name -match 'Alternativ') { $dlg = $w; break }
    } catch { }
}
if (-not $dlg) {
    Write-Host 'options dialog not found; windows:'
    foreach ($w in $wins) {
        try { if ($w.Current.ProcessId -eq $proc.Id) { Write-Host ('  ' + $w.Current.Name) } } catch { }
    }
    exit 1
}
Write-Host ('dialog: ' + $dlg.Current.Name)

# find the map checkbox
$chkCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::CheckBox)
$checks = $dlg.FindAll($tree::Descendants, $chkCond)
$mapChk = $null
$found = @()
foreach ($c in $checks) {
    try {
        $found += $c.Current.Name
        if ($c.Current.Name -match 'Kart') { $mapChk = $c }
    } catch { }
}
Write-Host ('checkboxes: ' + ($found -join ' | '))
if (-not $mapChk) { Write-Host 'map checkbox not found'; exit 1 }
Write-Host ('map checkbox: ' + $mapChk.Current.Name + ' state=' + $mapChk.Current.ToggleState)
$tp = $mapChk.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
$tp.Toggle()
Start-Sleep -Seconds 1
Write-Host ('after toggle: ' + $mapChk.Current.ToggleState)

# click OK
$okBtn = Find-ByRegex $dlg '^OK$'
if ($okBtn) { Invoke-Element $okBtn | Out-Null; Write-Host 'OK clicked' } else { Write-Host 'OK button not found' }
Start-Sleep -Seconds 6

# --- screenshot ---
Start-Sleep -Seconds 3
[Win32Fg]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Seconds 2
$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'
$i = 0
foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
    $bounds = $s.Bounds
    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $path = Join-Path $preview ("map_enabled" + $i + ".png")
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "saved $path"
    $i++
}
