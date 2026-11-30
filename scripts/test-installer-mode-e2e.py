Warning: fs was declared with const; use let for reassignable variables.
"""Static contract checks for the reusable installed-component acceptance runner."""

from pathlib import Path
import unittest


SOURCE = (Path(__file__).parents[1] / "desktop" / "e2e" / "installer_modes.py").read_text(encoding="utf-8")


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


if __name__ == "__main__":
    unittest.main()
