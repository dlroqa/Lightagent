"""Install and exercise both public modes of the release installer.

Usage: python unified_installer_smoke.py <out-dir> <installer-dir>

Unlike the bundle smoke test, this drives the *outer*, selectable installer:
first its CLI/TUI-only choice and then its Desktop + CLI/TUI choice.  Each
choice is checked by installer_modes.py using only the command paths exposed
by that installation.  The script is deliberately run on the same native
runner which built the artifact; it is not a source-tree substitute for an
installer test.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
MODES = os.path.join(HERE, "installer_modes.py")
LINUX = sys.platform.startswith("linux")
MACOS = sys.platform == "darwin"
WINDOWS = os.name == "nt"


def run(args, *, timeout=900):
    try:
        done = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
        return {"ok": done.returncode == 0, "exit": done.returncode,
                "tail": ((done.stdout or "") + (done.stderr or ""))[-1200:]}
    except (OSError, subprocess.SubprocessError) as error:
        return {"ok": False, "error": repr(error)}


def require_one(pattern):
    matches = sorted(glob.glob(pattern))
    if len(matches) != 1:
        raise RuntimeError(f"expected exactly one {pattern}, found {matches}")
    return matches[0]


def mode(out, name, cli, desktop=None, wrap=()):
    args = [*wrap, sys.executable, MODES, out, name, cli]
    if desktop:
        args.append(desktop)
    result = run(args, timeout=1200)
    report_path = os.path.join(out, "installer-mode.json")
    try:
        with open(report_path, encoding="utf-8") as handle:
            result["report"] = json.load(handle)
    except (OSError, ValueError):
        result["report"] = None
    result["ok"] = result["ok"] and bool((result["report"] or {}).get("ok"))
    return result


def linux(out, artifacts):
    cli_deb = require_one(os.path.join(artifacts, "lightagent-cli_*.deb"))
    desktop_deb = require_one(os.path.join(artifacts, "lightagent-desktop_*.deb"))
    result = {"platform": "linux", "artifacts": [os.path.basename(cli_deb), os.path.basename(desktop_deb)]}
    cli = "/usr/bin/lightagent"
    desktop = "/usr/bin/lightagent-desktop"
    try:
        result["install_cli_only"] = run(["sudo", "apt-get", "install", "-y", os.path.abspath(cli_deb)])
        result["cli_only"] = mode(os.path.join(out, "cli-only"), "cli-only", cli)
        result["install_desktop"] = run(["sudo", "apt-get", "install", "-y", os.path.abspath(desktop_deb)])
        result["desktop_and_cli"] = mode(
            os.path.join(out, "desktop-and-cli"), "desktop-and-cli", cli, desktop,
            ("xvfb-run", "-a", "-s", "-screen 0 1280x800x24", "dbus-run-session", "--"),
        )
    finally:
        result["uninstall"] = run(["sudo", "apt-get", "remove", "-y", "lightagent-desktop", "lightagent-cli"])
        result["removed"] = {"ok": not os.path.exists(cli) and not os.path.exists(desktop)}
    return result


def choice_file(out):
    path = os.path.join(out, "cli-only-choices.plist")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('''<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><array><dict><key>choiceIdentifier</key><string>desktop</string><key>choiceAttribute</key><string>selected</string><key>attributeSetting</key><integer>0</integer></dict></array></plist>\n''')
    return path


def macos(out, artifacts):
    pkg = require_one(os.path.join(artifacts, "lightagent-*-macos-unified.pkg"))
    result = {"platform": "macos", "artifacts": [os.path.basename(pkg)]}
    cli = "/usr/local/bin/lightagent"
    app = "/Applications/Lightagent.app/Contents/MacOS/lightagent-desktop"
    choices = choice_file(out)
    try:
        result["install_cli_only"] = run(["sudo", "installer", "-pkg", pkg, "-target", "/", "-applyChoiceChangesXML", choices])
        result["cli_only"] = mode(os.path.join(out, "cli-only"), "cli-only", cli)
        # The default distribution selection is Desktop + mandatory CLI/TUI.
        result["install_desktop"] = run(["sudo", "installer", "-pkg", pkg, "-target", "/"])
        result["desktop_and_cli"] = mode(os.path.join(out, "desktop-and-cli"), "desktop-and-cli", cli, app)
    finally:
        result["uninstall"] = run(["sudo", "rm", "-f", cli])
        removed_app = run(["sudo", "rm", "-rf", "/Applications/Lightagent.app"])
        result["uninstall"]["desktop_remove"] = removed_app
        result["removed"] = {"ok": not os.path.exists(cli) and not os.path.exists(app)}
    return result


def windows(out, artifacts):
    setup = require_one(os.path.join(artifacts, "lightagent-*-windows-unified-setup.exe"))
    root = os.path.join(os.environ["LOCALAPPDATA"], "Lightagent-unified-e2e")
    cli = os.path.join(root, "cli", "lightagent.exe")
    desktop = os.path.join(root, "desktop", "lightagent-desktop.exe")
    result = {"platform": "windows", "artifacts": [os.path.basename(setup)]}
    shutil.rmtree(root, ignore_errors=True)
    try:
        result["install_cli_only"] = run([setup, "/S", "/CLI_ONLY", f"/D={root}"])
        result["cli_only"] = mode(os.path.join(out, "cli-only"), "cli-only", cli)
        uninstaller = os.path.join(root, "Uninstall-Lightagent.exe")
        result["between_modes_uninstall"] = run([uninstaller, "/S"])
        result["install_desktop"] = run([setup, "/S", f"/D={root}"])
        result["desktop_and_cli"] = mode(os.path.join(out, "desktop-and-cli"), "desktop-and-cli", cli, desktop)
    finally:
        uninstaller = os.path.join(root, "Uninstall-Lightagent.exe")
        result["uninstall"] = run([uninstaller, "/S"]) if os.path.isfile(uninstaller) else {"ok": True, "skipped": True}
        result["removed"] = {"ok": not os.path.exists(cli) and not os.path.exists(desktop)}
    return result


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__.strip())
    out, artifacts = map(os.path.abspath, argv[1:])
    os.makedirs(out, exist_ok=True)
    try:
        result = linux(out, artifacts) if LINUX else macos(out, artifacts) if MACOS else windows(out, artifacts)
    except Exception as error:
        result = {"platform": sys.platform, "fatal": repr(error)}
    checks = [value for value in result.values() if isinstance(value, dict) and "ok" in value]
    result["ok"] = not result.get("fatal") and bool(checks) and all(check["ok"] for check in checks)
    with open(os.path.join(out, "unified-installer-smoke.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
