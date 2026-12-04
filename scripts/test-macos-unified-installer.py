#!/usr/bin/env python3
"""Static contract tests for the macOS unified installer builder.

The builder itself must execute on macOS.  These tests protect the security
and component-selection contract on every CI platform.
"""
from pathlib import Path
import unittest


SOURCE = (Path(__file__).parent / "macos-unified-installer.sh").read_text()


class MacosUnifiedInstallerTests(unittest.TestCase):
    def test_has_two_user_visible_components(self):
        self.assertIn('choice="cli"', SOURCE)
        self.assertIn('choice="desktop"', SOURCE)
        self.assertIn('Lightagent CLI and TUI', SOURCE)
        self.assertIn('Lightagent Desktop', SOURCE)
        self.assertIn('id="desktop"', SOURCE)
        self.assertIn('start_selected="true"', SOURCE)

    def test_desktop_component_is_tied_to_its_choice(self):
        self.assertIn('<choice id="desktop"', SOURCE)
        self.assertIn('<pkg-ref id="dev.lightagent.desktop"/>', SOURCE)

    def test_desktop_uses_non_relocatable_application_component_packaging(self):
        self.assertIn('--root "$work/app-root"', SOURCE)
        self.assertIn('--component-plist "$work/desktop-components.plist"', SOURCE)
        self.assertIn('<key>BundleIsRelocatable</key>', SOURCE)
        self.assertIn('<false/>', SOURCE)
        self.assertIn('<string>Lightagent.app</string>', SOURCE)
        self.assertIn('--install-location /Applications', SOURCE)
        self.assertIn('updates that copy, leaving a receipt but no /Applications app', SOURCE)

    def test_desktop_is_not_path_discovered(self):
        self.assertIn('bundle-owned lightagent-sidecar', SOURCE)
        self.assertNotIn('which lightagent', SOURCE)
        self.assertNotIn('command -v lightagent', SOURCE)

    def test_unsigned_distribution_is_explicit_and_requires_checksums(self):
        self.assertIn('unsigned macOS packages', SOURCE)
        self.assertIn('SHA256SUMS', SOURCE)
        self.assertIn('mode: unsigned', SOURCE)
        self.assertNotIn('notarytool submit', SOURCE)

    def test_release_asset_name_preserves_the_native_architecture(self):
        self.assertIn('arch=$(uname -m)', SOURCE)
        self.assertIn('arm64|x86_64', SOURCE)
        self.assertIn('lightagent-$version-macos-$arch-unified.pkg', SOURCE)
        self.assertIn('shared filename would silently overwrite one', SOURCE)


if __name__ == '__main__':
    unittest.main()
