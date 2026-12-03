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
USER_DATA = os.path.join(HERE, "user_data.py")
LINUX = sys.platform.startswith("linux")
MACOS = sys.platform == "darwin"
WINDOWS = os.name == "nt"


def run(args, *, timeout=900, env=None):
    try:
        done = subprocess.run(args, text=True, capture_output=True, timeout=timeout, env=env)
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


def shared_home(out, cli):
    """Seed one home before the mode upgrade.  The per-mode runner is useful
    for product exercise, but has its own temporary home, so it cannot prove
    that the installer left an existing person's state alone."""
    root = tempfile.mkdtemp(prefix="la-unified-installer-home-", dir=out)
    home = os.path.join(root, "lightagent")
    baseline = os.path.join(root, "baseline.json")
    env = dict(os.environ, LIGHTAGENT_HOME=home, E2E_REQUIRE_NO_ORPHAN="1")
    seeded = run([sys.executable, USER_DATA, "seed", cli, baseline], timeout=1200, env=env)
    return {"env": env, "baseline": baseline, "seed": seeded}


def preserved(out, cli, state, key, description):
    result_path = os.path.join(out, f"{key}.json")
    outcome = run([sys.executable, USER_DATA, "verify", cli, state["baseline"],
                   key, description, result_path], timeout=1200, env=state["env"])
    try:
        with open(result_path, encoding="utf-8") as handle:
            outcome["report"] = json.load(handle)
    except (OSError, ValueError):
        outcome["report"] = None
    outcome["ok"] = outcome["ok"] and bool((outcome["report"] or {}).get("ok"))
    return outcome


def linux(out, artifacts):
    cli_deb = require_one(os.path.join(artifacts, "lightagent-cli_*.deb"))
    desktop_deb = require_one(os.path.join(artifacts, "lightagent-desktop_*.deb"))
    result = {"platform": "linux", "artifacts": [os.path.basename(cli_deb), os.path.basename(desktop_deb)]}
    cli = "/usr/bin/lightagent"
    desktop = "/usr/bin/lightagent-desktop"
    try:
        result["install_cli_only"] = run(["sudo", "apt-get", "install", "-y", os.path.abspath(cli_deb)])
        result["cli_only"] = mode(os.path.join(out, "cli-only"), "cli-only", cli)
        state = shared_home(out, cli)
        result["seed_shared_home"] = state["seed"]
        result["install_desktop"] = run(["sudo", "apt-get", "install", "-y", os.path.abspath(desktop_deb)])
        result["upgrade_preserves_shared_home"] = preserved(
            out, cli, state, "after-mode-upgrade", "after CLI-only to Desktop + CLI upgrade")
        result["desktop_and_cli"] = mode(
            os.path.join(out, "desktop-and-cli"), "desktop-and-cli", cli, desktop,
            ("xvfb-run", "-a", "-s", "-screen 0 1280x800x24", "dbus-run-session", "--"),
        )
        result["remove_desktop_only"] = run(["sudo", "apt-get", "remove", "-y", "lightagent-desktop"])
        result["cli_survives_desktop_removal"] = {
            "ok": os.path.isfile(cli) and not os.path.exists(desktop)
        }
        result["desktop_removal_preserves_shared_home"] = preserved(
            out, cli, state, "after-desktop-removal", "after removing only the desktop component")
    finally:
        result["uninstall"] = run(["sudo", "apt-get", "remove", "-y", "lightagent-cli"])
        result["removed"] = {"ok": not os.path.exists(cli) and not os.path.exists(desktop)}
    return result


def choice_file(out, selected):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "choices.plist")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('''<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><array><dict><key>choiceIdentifier</key><string>desktop</string><key>choiceAttribute</key><string>selected</string><key>attributeSetting</key><integer>{}</integer></dict></array></plist>\n'''.format(1 if selected else 0))
    return path


def macos_desktop_binary(result):
    """Return the packaged host, whose name follows the app product name.

    Tauri's macOS bundle may name the executable after its product name while
    other native packages use the Cargo binary name.  These are the only two
    supported names; accepting either verifies the installed bundle without
    accidentally treating its private sidecar as the desktop host.
    """
    macos = "/Applications/Lightagent.app/Contents/MacOS"
    candidates = [os.path.join(macos, name) for name in ("Lightagent", "lightagent-desktop")]
    found = [path for path in candidates if os.path.isfile(path) and os.access(path, os.X_OK)]
    if len(found) != 1:
        entries = []
        try:
            entries = sorted(os.listdir(macos))
        except OSError:
            pass
        result["desktop_host_diagnostic"] = {
            "app_exists": os.path.isdir("/Applications/Lightagent.app"),
            "macos_entries": entries,
            "receipt": run(["pkgutil", "--pkg-info", "dev.lightagent.desktop"], timeout=30),
            "receipt_files": run(["pkgutil", "--files", "dev.lightagent.desktop"], timeout=30),
            "app_tree": run(["find", "/Applications/Lightagent.app", "-maxdepth", "3", "-print"], timeout=30),
        }
        raise RuntimeError(
            f"expected one installed macOS desktop host, found {found}; "
            f"MacOS entries={entries}; diagnostic={result['desktop_host_diagnostic']}"
        )
    return found[0]


def macos(out, artifacts):
    pkg = require_one(os.path.join(artifacts, "lightagent-*-macos-unified.pkg"))
    result = {"platform": "macos", "artifacts": [os.path.basename(pkg)]}
    cli = "/usr/local/bin/lightagent"
    app_root = "/Applications/Lightagent.app"
    cli_only_choices = choice_file(os.path.join(out, "cli-only"), False)
    desktop_choices = choice_file(os.path.join(out, "desktop-and-cli"), True)
    try:
        result["install_cli_only"] = run(["sudo", "installer", "-pkg", pkg, "-target", "/", "-applyChoiceChangesXML", cli_only_choices])
        result["cli_only"] = mode(os.path.join(out, "cli-only"), "cli-only", cli)
        result["cli_only_has_no_desktop"] = {"ok": not os.path.exists(app_root)}
        desktop_receipt = run(["pkgutil", "--pkg-info", "dev.lightagent.desktop"], timeout=30)
        result["desktop_receipt_after_cli_only"] = {
            "ok": not desktop_receipt["ok"],
            "receipt_present": desktop_receipt["ok"],
            "probe": desktop_receipt,
        }
        state = shared_home(out, cli)
        result["seed_shared_home"] = state["seed"]
        # The default distribution selection is Desktop + mandatory CLI/TUI.
        result["desktop_choice_resolution"] = run([
            "installer", "-showChoicesAfterApplyingChangesXML", desktop_choices,
            "-pkg", pkg, "-target", "/",
        ])
        result["install_desktop"] = run(["sudo", "installer", "-pkg", pkg, "-target", "/", "-applyChoiceChangesXML", desktop_choices])
        result["upgrade_preserves_shared_home"] = preserved(
            out, cli, state, "after-mode-upgrade", "after CLI-only to Desktop + CLI upgrade")
        app = macos_desktop_binary(result)
        result["desktop_and_cli"] = mode(os.path.join(out, "desktop-and-cli"), "desktop-and-cli", cli, app)
        result["remove_desktop_only"] = run(["sudo", "rm", "-rf", app_root])
        result["cli_survives_desktop_removal"] = {"ok": os.path.isfile(cli) and not os.path.exists(app)}
        result["desktop_removal_preserves_shared_home"] = preserved(
            out, cli, state, "after-desktop-removal", "after removing only the desktop component")
        result["remove_cli_only"] = run(["sudo", "rm", "-f", cli])
    except Exception as error:
        result["fatal"] = repr(error)
    finally:
        result["uninstall"] = run(["sudo", "rm", "-f", cli])
        result["uninstall"]["desktop_remove"] = run(["sudo", "rm", "-rf", app_root])
        result["removed"] = {"ok": not os.path.exists(cli) and not os.path.exists(app_root)}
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
        state = shared_home(out, cli)
        result["seed_shared_home"] = state["seed"]
        result["install_desktop"] = run([setup, "/S", f"/D={root}"])
        diagnostic = os.path.join(root, "desktop-install-diagnostic.txt")
        if os.path.isfile(diagnostic):
            with open(diagnostic, encoding="utf-8", errors="replace") as handle:
                result["desktop_install_diagnostic"] = handle.read()[-4000:]
        result["upgrade_preserves_shared_home"] = preserved(
            out, cli, state, "after-mode-upgrade", "after CLI-only to Desktop + CLI upgrade")
        result["desktop_and_cli"] = mode(os.path.join(out, "desktop-and-cli"), "desktop-and-cli", cli, desktop)
        uninstaller = os.path.join(root, "Uninstall-Lightagent.exe")
        uninstall_diagnostic = os.path.join(os.environ["LOCALAPPDATA"], "lightagent-uninstall-diagnostic.txt")
        try:
            os.remove(uninstall_diagnostic)
        except FileNotFoundError:
            pass
        # NSIS consumes arguments after /S while it enables silent mode.  Put
        # the component selector first so un.onInit can see the requested
        # removal mode instead of falling back to a complete uninstall.
        result["remove_desktop_only"] = run([uninstaller, "/REMOVE_DESKTOP_ONLY", "/S"])
        if os.path.isfile(uninstall_diagnostic):
            with open(uninstall_diagnostic, encoding="utf-8", errors="replace") as handle:
                result["desktop_removal_diagnostic"] = handle.read()[-4000:]
        result["cli_survives_desktop_removal"] = {"ok": os.path.isfile(cli) and not os.path.exists(desktop)}
        result["desktop_removal_preserves_shared_home"] = preserved(
            out, cli, state, "after-desktop-removal", "after removing only the desktop component")
        result["remove_cli_only"] = run([uninstaller, "/REMOVE_CLI_ONLY", "/S"])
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
    result = {}
    try:
        result = linux(out, artifacts) if LINUX else macos(out, artifacts) if MACOS else windows(out, artifacts)
    except Exception as error:
        result["platform"] = sys.platform
        result["fatal"] = repr(error)
    checks = [value for value in result.values() if isinstance(value, dict) and "ok" in value]
    result["ok"] = not result.get("fatal") and bool(checks) and all(check["ok"] for check in checks)
    with open(os.path.join(out, "unified-installer-smoke.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
