$ErrorActionPreference = 'Continue'
$bin = 'C:\Program Files\WindowsApps\Microsoft.MicrosoftPowerBIDesktop_2.159.1231.0_x64__8wekyb3d8bbwe\bin'
$modelDir = 'F:\MyRepository\OsloSchools\PowerBI\Report.SemanticModel\definition'

$candidates = @(
    'Microsoft.AnalysisServices.Server.Tabular.dll',
    'Microsoft.AnalysisServices.Server.Core.dll',
    'Microsoft.PowerBI.Tabular.dll'
)
$type = $null
foreach ($c in $candidates) {
    $p = Join-Path $bin $c
    try {
        $asm = [System.Reflection.Assembly]::LoadFrom($p)
        $t = $asm.GetType('Microsoft.AnalysisServices.Tabular.TmdlSerializer', $false)
        Write-Host "Loaded $c -> type found: $([bool]$t)"
        if ($t) { $type = $t; break }
    } catch {
        Write-Host "Load failed for $c : $($_.Exception.GetType().Name): $($_.Exception.Message)"
    }
}

if (-not $type) { Write-Host 'TMDL serializer type not found in candidates'; exit 1 }

$methods = $type.GetMethods([System.Reflection.BindingFlags]'Public,Static') |
    Where-Object { $_.Name -like '*Deserialize*' }
Write-Host '--- Deserialize methods ---'
$methods | ForEach-Object { $_.ToString() }

$stringMethods = $methods | Where-Object {
    $_.GetParameters().Count -ge 1 -and $_.GetParameters()[0].ParameterType -eq [string]
}
if (-not $stringMethods) { Write-Host 'No string-parameter Deserialize methods'; exit 1 }
$m = $stringMethods | Select-Object -First 1
Write-Host "--- invoking $($m.ToString()) on $modelDir ---"
try {
    $params = @($modelDir)
    for ($i = 1; $i -lt $m.GetParameters().Count; $i++) {
        $params += $null
    }
    $db = $m.Invoke($null, $params)
    Write-Host 'TMDL PARSE OK'
    Write-Host ('Tables: ' + (($db.Model.Tables | ForEach-Object { $_.Name }) -join ', '))
    Write-Host ('Relationships: ' + $db.Model.Relationships.Count)
} catch {
    Write-Host ('TMDL PARSE FAIL: ' + $_.Exception.GetType().FullName)
    $e = $_.Exception
    while ($e) { Write-Host ('  ' + $e.Message); $e = $e.InnerException }
    exit 1
}
