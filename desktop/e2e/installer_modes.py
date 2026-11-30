Warning: fs was declared with const; use let for reassignable variables.
"""Exercise the user-visible installer modes against real installed binaries.

Usage:
  python installer_modes.py <out-dir> cli-only <lightagent-cli>
  python installer_modes.py <out-dir> desktop-and-cli <lightagent-cli> <desktop-app>

The installer itself is deliberately outside this runner: every platform has
its own native installer.  A packaging job installs its selected components,
then supplies the command paths that installation exposed.  This runner proves
the product contract after installation:

* CLI-only has a functioning CLI/TUI runtime and no desktop binary is needed;
* desktop-and-cli starts the installed desktop host and uses the same
  LIGHTAGENT_HOME that the user-facing CLI seeded; and
* neither mode needs a separate bootstrap install or a PATH-discovered desktop
  sidecar.

It writes installer-mode.json and exits non-zero on a failed assertion.  The
caller owns install, upgrade and uninstall.  Existing native installer smoke
tests own those lifecycle operations; this runner is intentionally reusable
for each of their selected component combinations.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, "run.py")
USER_DATA = os.path.join(HERE, "user_data.py")


def invoke(args, env, timeout=900):
    try:
        done = subprocess.run(args, env=env, text=True, capture_output=True,
                              timeout=timeout)
        return {"ok": done.returncode == 0, "exit": done.returncode,
                "tail": ((done.stdout or "") + (done.stderr or ""))[-900:]}
    except (OSError, subprocess.SubprocessError) as error:
        return {"ok": False, "error": repr(error)}


def load_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def user_data(action, cli, baseline, key, env):
    result = os.path.join(os.path.dirname(baseline), f"{key}.json")
    command = [sys.executable, USER_DATA, action, cli, baseline]
    if action == "verify":
        command += [key, "after the selected installer mode ran", result]
    outcome = invoke(command, env)
    if action == "verify":
        report = load_json(result) or {}
        outcome["report"] = report
        outcome["ok"] = outcome["ok"] and bool(report.get("ok"))
    return outcome


def desktop_ready(out, desktop, env):
    target = os.path.join(out, "desktop-ready")
    os.makedirs(target, exist_ok=True)
    outcome = invoke([sys.executable, RUN, target, "ready", "--", desktop], env,
                     timeout=300)
    report = load_json(os.path.join(target, "e2e-ready.json")) or {}
    outcome["report"] = {key: report.get(key) for key in
                         ("milestones_s", "missing", "key_leaks", "runtime_survived_host_termination")}
    outcome["ok"] = (outcome["ok"] and bool(report) and not report.get("missing")
                     and not report.get("key_leaks"))
    return outcome


def main(argv):
    if len(argv) not in (4, 5) or argv[2] not in ("cli-only", "desktop-and-cli"):
        raise SystemExit(__doc__.strip())
    out, mode, cli = argv[1:4]
    desktop = argv[4] if len(argv) == 5 else None
    if mode == "desktop-and-cli" and not desktop:
        raise SystemExit("desktop-and-cli requires an installed desktop application path")
    if mode == "cli-only" and desktop:
        raise SystemExit("cli-only must not receive a desktop application path")
    if not os.path.isfile(cli):
        raise SystemExit(f"installed CLI does not exist: {cli}")
    if desktop and not os.path.isfile(desktop):
        raise SystemExit(f"installed desktop application does not exist: {desktop}")

    os.makedirs(out, exist_ok=True)
    home_root = tempfile.mkdtemp(prefix="la-installer-mode-", dir=out)
    home = os.path.join(home_root, "lightagent")
    env = dict(os.environ, LIGHTAGENT_HOME=home, E2E_REQUIRE_NO_ORPHAN="1")
    baseline = os.path.join(home_root, "baseline.json")
    result = {"mode": mode, "cli": os.path.basename(cli), "desktop": os.path.basename(desktop) if desktop else None,
              "home_isolated": True, "checks": {}}
    result["checks"]["cli_version"] = invoke([cli, "--version"], env, timeout=60)
    result["checks"]["seed_shared_home"] = user_data("seed", cli, baseline, "seed", env)
    if mode == "desktop-and-cli" and result["checks"]["seed_shared_home"]["ok"]:
        result["checks"]["desktop_uses_shared_home"] = desktop_ready(out, desktop, env)
    result["checks"]["cli_reads_shared_home"] = user_data("verify", cli, baseline,
                                                             "verify", env)
    result["ok"] = all(check.get("ok") for check in result["checks"].values())
    with open(os.path.join(out, "installer-mode.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print("### installer mode")
    print(f"- {mode}: " + ", ".join(f"{name}={'ok' if item.get('ok') else 'FAILED'}"
                                      for name, item in result["checks"].items()))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
