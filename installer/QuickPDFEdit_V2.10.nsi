Unicode True
!include "MUI2.nsh"

!define APP_NAME "Quick PDF Edit by HTCONG"
!define APP_VERSION "2.10"
!define APP_EXE "Quick PDF Edit by HTCONG.exe"
!define APP_PUBLISHER "HTCONG"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\QuickPDFEditByHTCONG"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "..\installer_output\QuickPDFEdit_by_HTCONG_Setup_v2.10.exe"
InstallDir "$LOCALAPPDATA\Programs\${APP_NAME}"
InstallDirRegKey HKCU "Software\HTCONG\QuickPDFEdit" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32
BrandingText "${APP_NAME} — Free & Open Source (AGPLv3)"
Icon "..\assets\icon.ico"
UninstallIcon "..\assets\icon.ico"

VIProductVersion "2.10.0.0"
VIAddVersionKey /LANG=1033 "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1033 "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=1033 "FileDescription" "${APP_NAME} Setup"
VIAddVersionKey /LANG=1033 "FileVersion" "2.10.0.0"
VIAddVersionKey /LANG=1033 "LegalCopyright" "Licensed under GNU AGPL v3.0 only"

!define MUI_ABORTWARNING
!define MUI_ICON "..\assets\icon.ico"
!define MUI_UNICON "..\assets\icon.ico"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\LICENSE.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${APP_NAME}"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

Section "Install" SEC_MAIN
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "..\dist\Quick PDF Edit by HTCONG\*.*"

  WriteRegStr HKCU "Software\HTCONG\QuickPDFEdit" "InstallDir" "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\License (AGPLv3).lnk" "$INSTDIR\LICENSE.txt"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\Third-Party Notices.lnk" "$INSTDIR\legal\THIRD_PARTY_NOTICES.txt"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\Uninstall.lnk" "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\HTCONG\QuickPDFEdit"
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\Uninstall.exe"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\SOURCE_CODE_URL.txt"
  RMDir /r "$INSTDIR\legal"
  Delete "$INSTDIR\assets\icon.png"
  Delete "$INSTDIR\assets\icon.ico"
  RMDir "$INSTDIR\assets"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\_qpe210"
  Delete "$INSTDIR\main.py"
  Delete "$INSTDIR\pdf_engine.py"
  Delete "$INSTDIR\image_insert.py"
  RMDir "$INSTDIR"
SectionEnd
