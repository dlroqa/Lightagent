#!/usr/bin/env python3
"""Static contract test for the selectable Windows installer source."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WindowsComponentsContract(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / "installer/windows/lightagent-unified.nsi").read_text()
        self.script = (ROOT / "scripts/package-windows-components.sh").read_text()
        self.tauri = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text())

    def test_has_real_component_selection(self):
        self.assertIn("MUI_PAGE_COMPONENTS", self.template)
        self.assertIn('Section "Lightagent CLI and TUI (required)"', self.template)
        self.assertIn('Section /o "Lightagent Desktop"', self.template)
        self.assertIn("SectionSetFlags ${SecDesktop}", self.template)

    def test_desktop_keeps_a_private_sidecar_install(self):
        self.assertIn('/D=$INSTDIR\\\\desktop', self.template)
        self.assertIn("The inner Tauri installer owns the desktop host and its private sidecar", self.template)
        self.assertNotIn("lightagent-sidecar.exe\" /S /D=$INSTDIR\\\\cli", self.template)

    def test_fails_closed_and_preserves_user_data(self):
        self.assertIn('makensis is required', self.script)
        self.assertIn('cygpath -w', self.script)
        self.assertIn('native paths rather than', self.script)
        self.assertIn('Abort "The desktop component could not be installed', self.template)
        self.assertIn("Never delete %USERPROFILE%", self.template)

    def test_supports_component_specific_removal(self):
        self.assertIn('"/REMOVE_DESKTOP_ONLY"', self.template)
        self.assertIn('"/REMOVE_CLI_ONLY"', self.template)
        self.assertIn('StrCpy $RemoveMode "desktop"', self.template)
        self.assertIn('StrCpy $RemoveMode "cli"', self.template)

    def test_launcher_uses_nsi_quote_escaping(self):
        self.assertIn('FileWrite $0 "@echo off$\\r$\\n$\\\"%~dp0lightagent.exe$\\\" %*$\\r$\\n"', self.template)
        self.assertNotIn('\\"%~dp0lightagent.exe\\"', self.template)

    def test_desktop_installer_uses_the_supported_windows_webview_runtime(self):
        mode = self.tauri["bundle"]["windows"]["webviewInstallMode"]
        # Windows 10 version 1803+ ships WebView2.  Do not nest the offline
        # WebView2 setup inside the selectable installer: it does not finish
        # in a silent hosted session, which leaves the desktop component
        # installation blocked indefinitely.
        self.assertEqual(mode, {"type": "skip"})


if __name__ == "__main__":
    unittest.main()
