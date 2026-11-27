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
$MOUSEEVENTF_LEFTDOWN = 0x0002
$MOUSEEVENTF_LEFTUP = 0x0004

function Click-Rect($el) {
    try {
        $r = $el.Current.BoundingRectangle
        if ($r.IsEmpty) { return $false }
        $x = [int]($r.X + $r.Width / 2)
        $y = [int]($r.Y + $r.Height / 2)
        [Win32Fg]::SetCursorPos($x, $y) | Out-Null
        Start-Sleep -Milliseconds 150
        [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTDOWN, 0, 0, 0, [UIntPtr]::Zero)
        [Win32Fg]::mouse_event($MOUSEEVENTF_LEFTUP, 0, 0, 0, [UIntPtr]::Zero)
        return $true
    } catch { return $false }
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
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'window not found'; exit 1 }

# click Fil tab
$filTab = Find-ByRegex $win '^Fil$'
if (-not $filTab) { Write-Host 'Fil tab not found'; exit 1 }
Click-Rect $filTab | Out-Null
Start-Sleep -Seconds 2
Write-Host 'Fil clicked - backstage elements:'

$all = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($e in $all) {
    try {
        $n = $e.Current.Name
        if ($n -and $n.Length -lt 60) {
            $ct = $e.Current.ControlType.ProgrammaticName
            if ($ct -match 'MenuItem|ListItem|Button|Text' -and $n -match 'Alternativ|Innstilling|Ny$|Aapne|Lagre|Importer|Eksporter|Del|Publiser|Hjelp|Lukk') {
                Write-Host ('  [' + $ct + '] ' + $n)
            }
        }
    } catch { }
}
