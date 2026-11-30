Warning: fs was declared with const; use let for reassignable variables.
#!/usr/bin/env python3
"""Static contract checks for scripts/package-linux-components.sh.

The release job exercises the actual packages.  These checks protect the
critical component contract without pretending a local source checkout is a
Debian installation.
"""
from pathlib import Path


root = Path(__file__).resolve().parents[1]
script = (root / "scripts" / "package-linux-components.sh").read_text(encoding="utf-8")
need = [
    "Package: lightagent-cli",
    "Package: lightagent-desktop",
    "lightagent-cli (= $version)",
    '"$cli_root/usr/bin/lightagent"',
    "dpkg-deb -R",
    "private sidecar stays in this",
]
missing = [item for item in need if item not in script]
if missing:
    raise SystemExit("missing Linux component-package contract: " + ", ".join(missing))
print("Linux CLI/desktop component package contract: ok")
