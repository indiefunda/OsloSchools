$ErrorActionPreference = 'Continue'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]

$proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
if (-not $proc) { Write-Host 'PBIDesktop not running'; exit 1 }
Write-Host ('process ' + $proc.Id + ' window: ' + $proc.MainWindowTitle)

$all = $ae::RootElement.FindAll($tree::Children, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($w in $all) {
    try {
        if ($w.Current.ProcessId -eq $proc.Id) {
            Write-Host ('WINDOW: ' + $w.Current.Name + ' [' + $w.Current.ControlType.ProgrammaticName + ']')
        }
    } catch { }
}

$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'main window not found'; exit 1 }

$els = $win.FindAll($tree::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
Write-Host ('descendants: ' + $els.Count)
$n = 0
foreach ($e in $els) {
    try {
        $name = $e.Current.Name
        if ($name -and ($name -match 'Oppdater|Alternativer|Kart|Fil$|Publiser|Hent data|Transform')) {
            Write-Host ('  [' + $e.Current.ControlType.ProgrammaticName + '] ' + $name)
            $n++
            if ($n -gt 80) { break }
        }
    } catch { }
}
