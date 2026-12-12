$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $dir

# Stop old instance
Get-CimInstance Win32_Process -Filter "Name like 'python%.exe'" |
  Where-Object { $_.CommandLine -like '*main.py*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

# Prefer AutoClaw2 bundled pythonw (matching toolchain PySide6), fallback to PATH
$pythonw = "$env:LOCALAPPDATA\Programs\AutoClaw2\resources\vendor\python\pythonw.exe"
if (-not (Test-Path $pythonw)) {
    $pythonw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
}
if (-not $env:PYTHONUSERBASE) {
    $tc = "$env:APPDATA\AutoClaw-official\toolchain\python"
    if (Test-Path $tc) { $env:PYTHONUSERBASE = $tc }
}

if (Test-Path $pythonw) {
    Start-Process -FilePath $pythonw -ArgumentList "main.py" -WorkingDirectory $dir -WindowStyle Hidden
    Write-Host "Robot started (see desktop pet)."
} else {
    Write-Host "ERROR: pythonw.exe not found at $pythonw"
    exit 1
}

Start-Sleep -Seconds 2
