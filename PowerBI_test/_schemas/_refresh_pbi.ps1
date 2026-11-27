$ErrorActionPreference = 'Continue'
$pbip = 'F:\MyRepository\OsloSchools\PowerBI\Report.pbip'
$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'
New-Item -ItemType Directory -Force -Path $preview | Out-Null

Start-Process -FilePath $pbip
Write-Host 'launched pbip'

# wait for the report window
$deadline = (Get-Date).AddSeconds(240)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Report' } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'report window never appeared'; Get-Process PBIDesktop -ErrorAction SilentlyContinue | Select-Object Id, MainWindowTitle | Format-Table; exit 1 }
Write-Host ('report window: ' + $proc.MainWindowTitle)
Start-Sleep -Seconds 8

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]

$win = $ae::RootElement.FindFirst($tree::Children, (New-Object System.Windows.Automation.PropertyCondition($ae::ProcessIdProperty, $proc.Id)))
if (-not $win) { Write-Host 'uia window not found'; exit 1 }

# find and click Oppdater (Refresh)
$btnCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
$btns = $win.FindAll($tree::Descendants, $btnCond)
$hit = $null
foreach ($b in $btns) { if ($b.Current.Name -eq 'Oppdater') { $hit = $b; break } }
if (-not $hit) { foreach ($b in $btns) { if ($b.Current.Name -match 'Oppdater|Refresh') { $hit = $b; break } } }
if ($hit) {
    Write-Host ('invoking: ' + $hit.Current.Name)
    try { $hit.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() } catch { Write-Host ('invoke failed: ' + $_.Exception.Message) }
    Write-Host 'refresh invoked - waiting 45s'
    Start-Sleep -Seconds 45
} else {
    Write-Host 'refresh button not found'
    $names = foreach ($b in $btns) { if ($b.Current.Name) { $b.Current.Name } }
    $names | Select-Object -First 80 | ForEach-Object { Write-Host ('  - ' + $_) }
}

# capture dialog texts + screenshot
$dlgCond = New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)
$topWindows = $ae::RootElement.FindAll($tree::Children, $dlgCond)
Write-Host '--- windows of this process ---'
foreach ($w in $topWindows) {
    try { if ($w.Current.ProcessId -eq $proc.Id -and $w.Current.Name) { Write-Host ('  ' + $w.Current.Name) } } catch { }
}

$i = 0
foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
    $bounds = $s.Bounds
    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $path = Join-Path $preview ("after_refresh" + $i + ".png")
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "saved $path"
    $i++
}
