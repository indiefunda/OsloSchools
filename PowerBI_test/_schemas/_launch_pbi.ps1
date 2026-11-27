$ErrorActionPreference = 'Continue'
$pbip = 'F:\MyRepository\OsloSchools\PowerBI\Report.pbip'
$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'
New-Item -ItemType Directory -Force -Path $preview | Out-Null

Write-Host '=== existing PBIDesktop processes ==='
Get-Process PBIDesktop -ErrorAction SilentlyContinue | Select-Object Id, MainWindowTitle | Format-Table

Write-Host '=== launching pbip ==='
Start-Process -FilePath $pbip
Start-Sleep -Seconds 5

$deadline = (Get-Date).AddSeconds(210)
$titles = @()
while ((Get-Date) -lt $deadline) {
    $p = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if ($p) {
        if ($titles -notcontains $p.MainWindowTitle) { $titles += $p.MainWindowTitle; Write-Host ("title: " + $p.MainWindowTitle) }
        if ($p.MainWindowTitle -match 'Report') { break }
    }
    Start-Sleep -Seconds 3
}
Write-Host '=== settling ==='
Start-Sleep -Seconds 10

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$i = 0
foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
    $bounds = $s.Bounds
    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $path = Join-Path $preview ("screen" + $i + ".png")
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "saved $path"
    $i++
}
Write-Host '=== final window state ==='
Get-Process PBIDesktop -ErrorAction SilentlyContinue | Select-Object Id, MainWindowTitle | Format-Table
