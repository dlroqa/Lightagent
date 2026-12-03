; Lightagent's outer Windows installer.  This is intentionally separate from
; Tauri's NSIS template: Tauri owns installation of the desktop bundle, while
; this package owns the user-visible component choice.
;
; Required makensis definitions (provided by package-windows-components.sh):
;   CLI_PAYLOAD     matching lightagent.exe
;   DESKTOP_SETUP   matching Tauri NSIS setup executable
;   OUTFILE         output setup executable
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"

!ifndef CLI_PAYLOAD
!error "CLI_PAYLOAD must name lightagent.exe"
!endif
!ifndef DESKTOP_SETUP
!error "DESKTOP_SETUP must name the matching Tauri NSIS installer"
!endif
!ifndef OUTFILE
!error "OUTFILE must name the unified installer output"
!endif

Name "Lightagent"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\\Lightagent"
RequestExecutionLevel user
Unicode true

Var DesktopSelected
Var RemoveMode

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; CLI/TUI is always installed.  The desktop component is selected by default,
; but can be deselected for a genuine CLI-only installation.
Section "Lightagent CLI and TUI (required)" SecCli
  SectionIn RO
  SetOutPath "$INSTDIR\\cli"
  File /oname=lightagent.exe "${CLI_PAYLOAD}"
  ; A launcher is installed beside the executable. The release smoke test
  ; invokes this file explicitly; PATH integration is deliberately not faked
  ; by changing a user's PATH without their approval.
  FileOpen $0 "$INSTDIR\\cli\\lightagent.cmd" w
  ; NSIS uses $\" for a literal quote in a command argument; a backslash
  ; would split FileWrite into extra parameters during native compilation.
  FileWrite $0 "@echo off$\r$\n$\"%~dp0lightagent.exe$\" %*$\r$\n"
  FileClose $0
  WriteUninstaller "$INSTDIR\\Uninstall-Lightagent.exe"
SectionEnd

Section /o "Lightagent Desktop" SecDesktop
  SetOutPath "$PLUGINSDIR"
  File /oname=lightagent-desktop-setup.exe "${DESKTOP_SETUP}"
  ; The inner Tauri installer owns the desktop host and its private sidecar.
  ; It receives a private directory so it cannot discover or replace the CLI.
  ; Keep the native setup invocation in a generated .ps1 file.  Passing it
  ; through `-Command` reduced it to a bare "&" on the Windows runner, while
  ; launching it directly via nsExec returned `error` before the child began.
  ; `-File` has one simple path argument, so neither parser has to preserve a
  ; nested command expression or a PowerShell variable.  NSIS can clean its
  ; plugin directory before PowerShell resolves a -File argument, so stage the
  ; short-lived launcher in the already-created outer installation directory.
  FileOpen $2 "$INSTDIR\run-desktop-setup.ps1" w
  FileWrite $2 "& $\"$PLUGINSDIR\lightagent-desktop-setup.exe$\" /S /D=$INSTDIR\desktop$\r$\n"
  FileClose $2
  nsExec::ExecToStack 'powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$INSTDIR\run-desktop-setup.ps1"'
  Pop $0
  Pop $1
  Delete "$INSTDIR\run-desktop-setup.ps1"
  ; Capture the nested-launch result in the selected installation directory.
  ; The outer setup is normally silent, so this is the durable evidence used
  ; by the release smoke test if the child setup fails on a native runner.
  FileOpen $2 "$INSTDIR\\desktop-install-diagnostic.txt" w
  FileWrite $2 "nested_setup_exit=$0$\r$\nnested_setup_output=$1$\r$\n"
  FileClose $2
  IfFileExists "$INSTDIR\\desktop\\lightagent-desktop.exe" +3 0
    Abort "The desktop component did not install its host (nested exit $0)."
  StrCpy $DesktopSelected "1"
SectionEnd

Function .onInit
  ; Default to the complete Desktop + CLI/TUI mode, retaining a CLI-only opt-out.
  SectionGetFlags ${SecDesktop} $0
  IntOp $0 $0 | ${SF_SELECTED}
  SectionSetFlags ${SecDesktop} $0
  ; CI and enterprise deployment tools need a non-interactive way to prove the
  ; same CLI-only choice that the Components page exposes.  It only controls
  ; the optional desktop section; CLI/TUI remains read-only and required.
  ${GetParameters} $1
  ${GetOptions} $1 "/CLI_ONLY" $2
  ${IfNot} ${Errors}
    SectionGetFlags ${SecDesktop} $0
    IntOp $0 $0 & ~${SF_SELECTED}
    SectionSetFlags ${SecDesktop} $0
  ${EndIf}
FunctionEnd

Section "Uninstall"
  ; The default is a complete uninstall. These explicit modes let managed
  ; installs remove one public component without deleting the other.  Do this
  ; in the uninstall section instead of un.onInit: NSIS can hand off a running
  ; uninstaller before its section executes, which loses callback-held state.
  StrCpy $RemoveMode ""
  ; Read the raw command line here.  GetParameters can omit switches when
  ; NSIS has already processed silent-uninstaller startup arguments.
  ${GetOptions} $CMDLINE "/REMOVE_DESKTOP_ONLY" $1
  ${IfNot} ${Errors}
    StrCpy $RemoveMode "desktop"
  ${EndIf}
  ${GetOptions} $CMDLINE "/REMOVE_CLI_ONLY" $1
  ${IfNot} ${Errors}
    ${If} $RemoveMode == "desktop"
      Abort "Choose only one component removal mode."
    ${EndIf}
    StrCpy $RemoveMode "cli"
  ${EndIf}
  ; Temporary CI evidence: write outside $INSTDIR, since a complete uninstall
  ; removes that directory before the smoke harness can inspect it.
  FileOpen $2 "$LOCALAPPDATA\\lightagent-uninstall-diagnostic.txt" w
  FileWrite $2 "parameters=$CMDLINE$\r$\nremove_mode=$RemoveMode$\r$\n"
  FileClose $2
  ; The desktop component was installed in a private child directory.  If it
  ; exists, give its own Tauri uninstaller the chance to clean up first.
  ${If} $RemoveMode != "cli"
    IfFileExists "$INSTDIR\\desktop\\uninstall.exe" 0 +3
      ExecWait '"$INSTDIR\\desktop\\uninstall.exe" /S' $0
      ${If} $0 != 0
        Abort "The desktop component could not be removed (exit $0)."
      ${EndIf}
    ; Tauri's uninstaller can legitimately retain its own executable during
    ; its self-removal handoff.  This manager owns the private component
    ; directory, so remove that directory after the child has exited rather
    ; than leaving a successful-but-incomplete desktop removal behind.
    RMDir /r "$INSTDIR\\desktop"
  ${EndIf}
  ${If} $RemoveMode != "desktop"
    Delete "$INSTDIR\\cli\\lightagent.exe"
    Delete "$INSTDIR\\cli\\lightagent.cmd"
    RMDir "$INSTDIR\\cli"
  ${EndIf}
  ; Retain this manager while the other component is still installed.
  ${If} $RemoveMode == ""
    Delete "$INSTDIR\\Uninstall-Lightagent.exe"
    RMDir "$INSTDIR"
  ${EndIf}
  ; Never delete %USERPROFILE%\\.lightagent: profiles, sessions, credentials
  ; and configuration belong to the user, not an install component.
SectionEnd
