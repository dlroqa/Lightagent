Warning: fs was declared with const; use let for reassignable variables.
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
        self.assertIn("selected=\"choices['cli'].selected\"", SOURCE)

    def test_desktop_is_not_path_discovered(self):
        self.assertIn('bundle-owned lightagent-sidecar', SOURCE)
        self.assertNotIn('which lightagent', SOURCE)
        self.assertNotIn('command -v lightagent', SOURCE)

    def test_unsigned_distribution_is_explicit_and_requires_checksums(self):
        self.assertIn('unsigned macOS packages', SOURCE)
        self.assertIn('SHA256SUMS', SOURCE)
        self.assertIn('mode: unsigned', SOURCE)
        self.assertNotIn('notarytool submit', SOURCE)


if __name__ == '__main__':
    unittest.main()
