"""Static contract checks for the reusable installed-component acceptance runner."""

from pathlib import Path
import unittest


SOURCE = (Path(__file__).parents[1] / "desktop" / "e2e" / "installer_modes.py").read_text(encoding="utf-8")
SMOKE = (Path(__file__).parents[1] / "desktop" / "e2e" / "unified_installer_smoke.py").read_text(encoding="utf-8")


class InstallerModeE2eTests(unittest.TestCase):
    def test_both_public_modes_are_explicit(self):
        self.assertIn('"cli-only"', SOURCE)
        self.assertIn('"desktop-and-cli"', SOURCE)

    def test_cli_only_does_not_need_desktop(self):
        self.assertIn('cli-only must not receive a desktop application path', SOURCE)
        self.assertIn('if mode == "desktop-and-cli" and not desktop', SOURCE)

    def test_combined_mode_uses_one_explicit_home(self):
        self.assertIn('LIGHTAGENT_HOME=home', SOURCE)
        self.assertIn('desktop_uses_shared_home', SOURCE)
        self.assertIn('cli_reads_shared_home', SOURCE)

    def test_runner_uses_real_cli_data_and_desktop_e2e(self):
        self.assertIn('user_data.py', SOURCE)
        self.assertIn('run.py', SOURCE)
        self.assertIn('installer-mode.json', SOURCE)

    def test_outer_runner_proves_upgrade_and_component_removal_preserve_data(self):
        self.assertIn('upgrade_preserves_shared_home', SMOKE)
        self.assertIn('desktop_removal_preserves_shared_home', SMOKE)
        self.assertIn('lightagent-*-macos-*-unified.pkg', SMOKE)
        self.assertIn('remove_desktop_only', SMOKE)
        self.assertIn('cli_survives_desktop_removal', SMOKE)
        self.assertIn('[uninstaller, "/S", "/REMOVE_DESKTOP_ONLY", f"_?={root}"]', SMOKE)
        self.assertIn('[uninstaller, "/S", "/REMOVE_CLI_ONLY", f"_?={root}"]', SMOKE)
        self.assertIn('user_data.py', SMOKE)


if __name__ == "__main__":
    unittest.main()
