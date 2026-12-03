#!/usr/bin/env python3
"""Static contract test for the selectable Windows installer source."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WindowsComponentsContract(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / "installer/windows/lightagent-unified.nsi").read_text()
        self.script = (ROOT / "scripts/package-windows-components.sh").read_text()
        self.workflow = (ROOT / ".github/workflows/release.yml").read_text()

    def test_has_real_component_selection(self):
        self.assertIn("MUI_PAGE_COMPONENTS", self.template)
        self.assertIn('Section "Lightagent CLI and TUI (required)"', self.template)
        self.assertIn('Section /o "Lightagent Desktop"', self.template)
        self.assertIn("SectionSetFlags ${SecDesktop}", self.template)

    def test_desktop_keeps_a_private_sidecar_install(self):
        self.assertIn('FileOpen $2 "$INSTDIR\\run-desktop-setup.ps1" w', self.template)
        self.assertIn('FileWrite $2 "& $\\\"$PLUGINSDIR\\lightagent-desktop-setup.exe$\\\" /S /D=$INSTDIR\\desktop', self.template)
        self.assertIn('powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File', self.template)
        self.assertIn('-File "$INSTDIR\\run-desktop-setup.ps1"', self.template)
        self.assertIn('Delete "$INSTDIR\\run-desktop-setup.ps1"', self.template)
        self.assertNotIn('powershell.exe -NoProfile -NonInteractive -Command', self.template)
        self.assertIn('desktop\\\\lightagent-desktop.exe', self.template)
        self.assertIn('desktop-install-diagnostic.txt', self.template)
        self.assertIn("The inner Tauri installer owns the desktop host and its private sidecar", self.template)
        self.assertNotIn("lightagent-sidecar.exe\" /S /D=$INSTDIR\\\\cli", self.template)

    def test_fails_closed_and_preserves_user_data(self):
        self.assertIn('makensis is required', self.script)
        self.assertIn('cygpath -w', self.script)
        self.assertIn('native paths rather than', self.script)
        self.assertIn('Abort "The desktop component did not install its host', self.template)
        self.assertIn("Never delete %USERPROFILE%", self.template)

    def test_supports_component_specific_removal(self):
        self.assertIn('"/REMOVE_DESKTOP_ONLY"', self.template)
        self.assertIn('"/REMOVE_CLI_ONLY"', self.template)
        self.assertIn('StrCpy $RemoveMode "desktop"', self.template)
        self.assertIn('StrCpy $RemoveMode "cli"', self.template)
        self.assertIn('RMDir /r "$INSTDIR\\\\desktop"', self.template)
        self.assertIn('remove_mode=$RemoveMode', self.template)
        self.assertIn('Delete "$INSTDIR\\\\uninstall-diagnostic.txt"', self.template)

    def test_launcher_uses_nsi_quote_escaping(self):
        self.assertIn('FileWrite $0 "@echo off$\\r$\\n$\\\"%~dp0lightagent.exe$\\\" %*$\\r$\\n"', self.template)
        self.assertNotIn('\\"%~dp0lightagent.exe\\"', self.template)

    def test_tauri_preflight_unregisters_before_deleting_its_probe(self):
        uninstall = 'export LIGHTAGENT_TAURI_UNINSTALLER="$(cygpath -w "$probe/uninstall.exe")"'
        cleanup = 'rm -rf "$probe"'
        self.assertIn(uninstall, self.workflow)
        self.assertIn('Start-Process -FilePath $uninstaller -ArgumentList @("/S")', self.workflow)
        self.assertLess(self.workflow.index(uninstall), self.workflow.rindex(cleanup))

if __name__ == "__main__":
    unittest.main()
