Unicode True
Name "Quick PDF Edit by HTCONG"
OutFile "..\dist\Quick PDF Edit by HTCONG\Quick PDF Edit by HTCONG.exe"
RequestExecutionLevel user
Icon "..\assets\icon.ico"
SilentInstall silent
AutoCloseWindow true
VIProductVersion "2.10.0.0"
VIAddVersionKey "ProductName" "Quick PDF Edit by HTCONG"
VIAddVersionKey "FileDescription" "Quick PDF Edit by HTCONG"
VIAddVersionKey "FileVersion" "2.10.0.0"
VIAddVersionKey "LegalCopyright" "Copyright 2026 HTCONG"
Section
  SetOutPath "$EXEDIR"
  ClearErrors
  ExecWait '"$EXEDIR\_qpe210\pythonw.exe" -B "$EXEDIR\_qpe210\start_app.py"' $0
  IfErrors failed
  SetErrorLevel $0
  Quit
  failed:
  MessageBox MB_ICONSTOP "Quick PDF Edit could not start. Please reinstall the application."
  SetErrorLevel 1
SectionEnd
