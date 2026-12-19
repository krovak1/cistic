; Soubor musí zůstat v UTF-8 s BOM – bez něj NSIS na Windows čte text jako windows-1252 a z „Čistič“ je „ÄŒistiÄ“.
; Instalátor Čističe pro Windows (64bit).  makensis -DVER=1.6.0 -DSRC=<složka s Cistic.exe> -DOUT=<soubor.exe> cistic.nsi
Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "x64.nsh"
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\Cistic"

Name "Čistič ${VER}"
OutFile "${OUT}"
InstallDir "$PROGRAMFILES64\Cistic"
InstallDirRegKey HKLM "${REG}" "InstallLocation"
RequestExecutionLevel admin
ManifestDPIAware true
VIProductVersion "${VER}.0"
VIAddVersionKey /LANG=0 "ProductName" "Čistič"
VIAddVersionKey /LANG=0 "FileDescription" "Instalátor aplikace Čistič"
VIAddVersionKey /LANG=0 "FileVersion" "${VER}"
VIAddVersionKey /LANG=0 "LegalCopyright" "GPL-3.0-or-later"

!define MUI_ICON "cistic.ico"
!define MUI_UNICON "cistic.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION RunApp
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Czech"
!insertmacro MUI_LANGUAGE "English"

LangString S_APP ${LANG_CZECH} "Čistič"
LangString S_APP ${LANG_ENGLISH} "Čistič"
LangString S_DESK ${LANG_CZECH} "Ikona na ploše"
LangString S_DESK ${LANG_ENGLISH} "Desktop icon"
LangString S_64 ${LANG_CZECH} "Čistič vyžaduje 64bitové Windows 10 nebo 11."
LangString S_64 ${LANG_ENGLISH} "Čistič requires 64-bit Windows 10 or 11."

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "$(S_64)" /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd
Function un.onInit
  SetRegView 64
FunctionEnd

; Aplikaci spustí Průzkumník, aby neběžela s právy správce po instalátoru.
Function RunApp
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\Cistic.exe"'
FunctionEnd

; Verze 1.6.0 sestavená na Windows vytvořila zástupce s rozbitým názvem.
!macro REMOVE_BROKEN_LINKS
  Delete "$SMPROGRAMS\ÄŒisti*.lnk"
  Delete "$DESKTOP\ÄŒisti*.lnk"
!macroend

!macro CLOSEAPP
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM Cistic.exe'
  Pop $0
  Sleep 400
!macroend

Section "$(S_APP)" SEC_APP
  SectionIn RO
  SetShellVarContext all
  !insertmacro CLOSEAPP
  !insertmacro REMOVE_BROKEN_LINKS
  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Čistič.lnk" "$INSTDIR\Cistic.exe"
  WriteRegStr HKLM "${REG}" "DisplayName" "Čistič"
  WriteRegStr HKLM "${REG}" "DisplayVersion" "${VER}"
  WriteRegStr HKLM "${REG}" "Publisher" "Marek Chromý"
  WriteRegStr HKLM "${REG}" "DisplayIcon" "$INSTDIR\Cistic.exe"
  WriteRegStr HKLM "${REG}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${REG}" "URLInfoAbout" "https://github.com/krovak1/cistic"
  WriteRegStr HKLM "${REG}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${REG}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKLM "${REG}" "NoModify" 1
  WriteRegDWORD HKLM "${REG}" "NoRepair" 1
  SectionGetSize ${SEC_APP} $0
  WriteRegDWORD HKLM "${REG}" "EstimatedSize" $0
SectionEnd

Section "$(S_DESK)" SEC_DESK
  SetShellVarContext all
  CreateShortcut "$DESKTOP\Čistič.lnk" "$INSTDIR\Cistic.exe"
SectionEnd

Section "Uninstall"
  SetShellVarContext all
  !insertmacro CLOSEAPP
  !insertmacro REMOVE_BROKEN_LINKS
  nsExec::Exec '"$SYSDIR\schtasks.exe" /Delete /F /TN "Cistic - planovane cisteni"'
  Pop $0
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "Cistic"
  ; maže se jen to, co nainstaloval instalátor – ne celá zvolená složka
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\Cistic.exe"
  Delete "$INSTDIR\cistic-cli.exe"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Čistič.lnk"
  Delete "$DESKTOP\Čistič.lnk"
  DeleteRegKey HKLM "${REG}"
SectionEnd
