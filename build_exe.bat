@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

pyinstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "Quick PDF Edit by HTCONG" ^
  --icon "assets\icon.ico" ^
  --add-data "assets;assets" ^
  --collect-all pymupdf ^
  main.py

echo.
echo =====================================================
echo Build completed.
echo EXE: dist\Quick PDF Edit by HTCONG.exe
echo =====================================================
pause
