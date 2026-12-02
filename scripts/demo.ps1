# Demo used for the README GIF: make a clean and a damaged episode,
# check both, then replay the damaged one.
#
# Run from the repository root with the virtual environment active:
#   .\scripts\demo.ps1
# If PowerShell blocks the script:
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1

function Show-Step($text) {
    Write-Host ""
    Write-Host "> $text" -ForegroundColor Cyan
    Start-Sleep -Seconds 1
}

Clear-Host
Remove-Item -Recurse -Force data\demo -ErrorAction SilentlyContinue

Show-Step "robosync generate data\demo\good --duration 10"
robosync generate data\demo\good --duration 10

Show-Step 'robosync generate data\demo\bad --duration 10 --drop-frames "100,101,102" --clock-jump-at 5 --clock-jump-ms=-1500'
robosync generate data\demo\bad --duration 10 --drop-frames "100,101,102" --clock-jump-at 5 --clock-jump-ms=-1500
Start-Sleep -Seconds 2

Show-Step "robosync report data\demo\good"
robosync report data\demo\good
Write-Host "exit code: $LASTEXITCODE" -ForegroundColor Yellow
Start-Sleep -Seconds 4

Show-Step "robosync report data\demo\bad"
robosync report data\demo\bad
Write-Host "exit code: $LASTEXITCODE" -ForegroundColor Yellow
Start-Sleep -Seconds 5

Show-Step "robosync replay data\demo\bad --speed 3 --streams event"
robosync replay data\demo\bad --speed 3 --streams event
Start-Sleep -Seconds 2
