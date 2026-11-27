$ErrorActionPreference = 'Continue'
$pbip = 'F:\MyRepository\OsloSchools\PowerBI\Report.pbip'
$preview = 'F:\MyRepository\OsloSchools\PowerBI\_preview'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Fg {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}
"@

Get-Process PBIDesktop -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
Start-Process -FilePath $pbip
$deadline = (Get-Date).AddSeconds(180)
$proc = $null
while ((Get-Date) -lt $deadline) {
    $proc = Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Seconds 3
}
if (-not $proc) { Write-Host 'app never opened'; exit 1 }
Write-Host ('window: ' + $proc.MainWindowTitle)
Start-Sleep -Seconds 25
[Win32Fg]::ShowWindow($proc.MainWindowHandle, 3) | Out-Null
[Win32Fg]::SetForegroundWindow($proc.MainWindowHandle) | Out-Null
Start-Sleep -Seconds 3
$i = 0
foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
    $bounds = $s.Bounds
    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bmp.Save((Join-Path $preview ("test_after_fix" + $i + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    $i++
}
Write-Host 'screenshot saved'
Write-Host ('title now: ' + (Get-Process PBIDesktop -ErrorAction SilentlyContinue | Select-Object -First 1).MainWindowTitle)
