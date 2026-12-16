$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $dir

# Stop old instance
Get-CimInstance Win32_Process -Filter "Name like 'python%.exe'" |
  Where-Object { $_.CommandLine -like '*main.py*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

# Hardcoded pythonw path (confirmed Dec 16 2026)
$pythonw = "C:\Users\Administrator\AppData\Local\Programs\AutoClaw2\resources\vendor\python\pythonw.exe"

$tc = "C:\Users\Administrator\AppData\Roaming\AutoClaw-official\toolchain\python"
if (Test-Path $tc) { $env:PYTHONUSERBASE = $tc }

Start-Process -FilePath $pythonw -ArgumentList "main.py" -WorkingDirectory $dir -WindowStyle Hidden
Write-Host "Robot started (see desktop pet)."

Start-Sleep -Seconds 2
