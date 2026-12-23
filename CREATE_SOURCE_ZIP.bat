@echo off
setlocal
cd /d "%~dp0"
set "OUT=%CD%\QuickPDFEdit_by_HTCONG_v2.10_SOURCE.zip"
if exist "%OUT%" del /q "%OUT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$root=(Get-Location).Path; $tmp=Join-Path $env:TEMP 'QPE210_source_stage'; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Path $tmp | Out-Null; Get-ChildItem $root -Force | Where-Object {$_.Name -notin @('.git','.venv','dist','build','installer_output','__pycache__','QuickPDFEdit_by_HTCONG_v2.10_SOURCE.zip') -and $_.Extension -ne '.zip'} | Copy-Item -Destination $tmp -Recurse -Force; Compress-Archive -Path (Join-Path $tmp '*') -DestinationPath '%OUT%' -CompressionLevel Optimal; Remove-Item $tmp -Recurse -Force; Write-Host 'Created:' '%OUT%'"
pause
