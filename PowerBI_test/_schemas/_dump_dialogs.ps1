$ErrorActionPreference = 'Continue'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]

$procs = Get-Process PBIDesktop -ErrorAction SilentlyContinue
Write-Host ('PBIDesktop processes: ' + @($procs).Count)
foreach ($p in $procs) { Write-Host ('  pid ' + $p.Id + ' title: ' + $p.MainWindowTitle) }

$wins = $ae::RootElement.FindAll($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)))
foreach ($w in $wins) {
    try {
        $name = $w.Current.Name
        $pid_ = $w.Current.ProcessId
        if ($pid_ -in @($procs | ForEach-Object { $_.Id })) {
            Write-Host ('WINDOW [' + $pid_ + '] ' + $name)
            if ($name -match 'Last inn|Load|Feil|Error') {
                $texts = $w.FindAll($tree::Descendants, (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Text)))
                foreach ($t in $texts) {
                    try { if ($t.Current.Name) { Write-Host ('   TEXT: ' + $t.Current.Name) } } catch { }
                }
            }
        }
    } catch { }
}
