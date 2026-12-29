while (-not ([System.IO.Ports.SerialPort]::GetPortNames() -contains 'COM5')) { Start-Sleep -Milliseconds 100 }
$port = New-Object System.IO.Ports.SerialPort COM5,115200,None,8,one
$port.Open()
Write-Host "Connected to COM5! Press Ctrl+C to exit." -ForegroundColor Green
try {
    while ($true) {
        if ($port.BytesToRead -gt 0) { Write-Host -NoNewline $port.ReadExisting() }
        Start-Sleep -Milliseconds 20
    }
} finally { $port.Close() }