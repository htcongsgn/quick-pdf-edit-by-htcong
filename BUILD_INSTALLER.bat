@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title Build Quick PDF Edit by HTCONG V2.10 - Open Source NSIS Release

echo ============================================================
echo  Quick PDF Edit by HTCONG V2.10 - OPEN SOURCE RELEASE BUILDER
echo ============================================================
echo.

echo [0/7] Compliance pre-check...
findstr /C:"REPLACE_WITH_PUBLIC_GITHUB_REPOSITORY_URL" "%CD%\SOURCE_CODE_URL.txt" >nul 2>nul
if not errorlevel 1 (
  echo [STOP] SOURCE_CODE_URL.txt still contains the placeholder.
  echo.
  echo Create a PUBLIC source repository first, then replace the placeholder
  echo with the real repository URL. The release builder intentionally stops
  echo here so a binary cannot be published without a source-code location.
  echo.
  pause
  exit /b 10
)

set "BUILDROOT=%LOCALAPPDATA%\HTCONG\QPE210Build"
set "VENV=%BUILDROOT%\venv"
set "PYIWORK=%TEMP%\QPE210_pyi_work"
set "PYISPEC=%TEMP%\QPE210_pyi_spec"
set "PYINSTALLER_CONFIG_DIR=%TEMP%\QPE210_pyi_config"
if not exist "%BUILDROOT%" mkdir "%BUILDROOT%" >nul 2>nul

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python launcher ^(py^) was not found.
  echo Install Python 3.12 from python.org and enable PATH.
  pause
  exit /b 1
)

echo [1/7] Preparing Python 3.12 build environment...
if not exist "%VENV%\Scripts\python.exe" (
  py -3.12 -m venv "%VENV%"
  if errorlevel 1 (
    echo Python 3.12 was not found; trying the default Python installation.
    py -m venv "%VENV%"
    if errorlevel 1 goto :build_error
  )
)
set "PY=%VENV%\Scripts\python.exe"
set "PYINSTALLER=%VENV%\Scripts\pyinstaller.exe"
"%PY%" --version

echo [2/7] Installing EXACT pinned dependencies...
"%PY%" -m pip install --upgrade pip
if errorlevel 1 goto :build_error
"%PY%" -m pip install --no-cache-dir -r "%CD%\requirements.txt"
if errorlevel 1 goto :build_error

echo [3/7] Collecting dependency license files...
if exist "%CD%\legal\third_party_collected" rmdir /s /q "%CD%\legal\third_party_collected"
"%PY%" "%CD%\tools\collect_licenses.py"
if errorlevel 1 goto :build_error

echo [4/7] Building ONEDIR application...
if exist "%CD%\dist" rmdir /s /q "%CD%\dist"
if exist "%CD%\build" rmdir /s /q "%CD%\build"
if exist "%PYIWORK%" rmdir /s /q "%PYIWORK%"
if exist "%PYISPEC%" rmdir /s /q "%PYISPEC%"
mkdir "%PYIWORK%" >nul 2>nul
mkdir "%PYISPEC%" >nul 2>nul

"%PYINSTALLER%" ^
  --noconfirm ^
  --clean ^
  --onedir ^
  --windowed ^
  --noupx ^
  --name "Quick PDF Edit by HTCONG" ^
  --icon "%CD%\assets\icon.ico" ^
  --add-data "%CD%\assets;assets" ^
  --add-data "%CD%\LICENSE.txt;." ^
  --add-data "%CD%\SOURCE_CODE_URL.txt;." ^
  --add-data "%CD%\legal;legal" ^
  --collect-all pymupdf ^
  --version-file "%CD%\version_info.txt" ^
  --workpath "%PYIWORK%" ^
  --specpath "%PYISPEC%" ^
  --distpath "%CD%\dist" ^
  "%CD%\main.py"
if errorlevel 1 goto :build_error

if not exist "%CD%\dist\Quick PDF Edit by HTCONG\Quick PDF Edit by HTCONG.exe" goto :build_error

copy /Y "%CD%\LICENSE.txt" "%CD%\dist\Quick PDF Edit by HTCONG\LICENSE.txt" >nul
copy /Y "%CD%\SOURCE_CODE_URL.txt" "%CD%\dist\Quick PDF Edit by HTCONG\SOURCE_CODE_URL.txt" >nul
xcopy /E /I /Y "%CD%\legal" "%CD%\dist\Quick PDF Edit by HTCONG\legal" >nul
if errorlevel 1 goto :build_error
echo [5/7] Locating NSIS...
call :find_nsis
if not defined MAKENSIS (
  echo NSIS not found. Trying winget installation...
  where winget >nul 2>nul
  if not errorlevel 1 (
    winget install --id NSIS.NSIS -e --source winget --accept-package-agreements --accept-source-agreements
    timeout /t 3 /nobreak >nul
    call :find_nsis
  )
)
if not defined MAKENSIS (
  echo [ERROR] NSIS could not be found.
  echo Install NSIS, then run BUILD_INSTALLER.bat again.
  pause
  exit /b 2
)
echo       Found: %MAKENSIS%

echo [6/7] Building single NSIS Setup EXE...
if not exist "%CD%\installer_output" mkdir "%CD%\installer_output" >nul 2>nul
if exist "%CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10.exe" del /q "%CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10.exe"
"%MAKENSIS%" /V2 "%CD%\installer\QuickPDFEdit_V2.10.nsi"
if errorlevel 1 goto :build_error
if not exist "%CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10.exe" goto :build_error

echo [7/7] Generating SHA-256 checksum...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f='%CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10.exe'; $h=(Get-FileHash -Algorithm SHA256 $f).Hash; ('SHA256  '+$h+'  '+[IO.Path]::GetFileName($f)) | Set-Content -Encoding ASCII '%CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10_SHA256.txt'"

echo.
echo ============================================================
echo  BUILD SUCCESSFUL - V2.10 OPEN SOURCE RELEASE
 echo ============================================================
echo Installer:
echo   %CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10.exe
echo SHA-256:
echo   %CD%\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10_SHA256.txt
echo.
echo IMPORTANT: publish/tag the exact source as v2.10 together with the binary.
start "" "%CD%\installer_output"
pause
exit /b 0

:find_nsis
set "MAKENSIS="
for /f "delims=" %%I in ('where makensis.exe 2^>nul') do if not defined MAKENSIS set "MAKENSIS=%%I"
if not defined MAKENSIS if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%ProgramFiles%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%LOCALAPPDATA%\Programs\NSIS\makensis.exe" set "MAKENSIS=%LOCALAPPDATA%\Programs\NSIS\makensis.exe"
exit /b 0

:build_error
echo.
echo [ERROR] Build failed. Review messages above.
echo To reset the build environment, delete:
echo   %BUILDROOT%
echo then run BUILD_INSTALLER.bat again.
pause
exit /b 1
