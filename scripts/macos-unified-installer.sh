#!/usr/bin/env bash
# Build the macOS installer with the two supported install modes:
#
#   CLI only           installs /usr/local/bin/lightagent
#   Desktop + CLI      installs that command and /Applications/Lightagent.app
#
# The desktop host continues to use its bundle-owned lightagent-sidecar.  The
# command-line binary is a separately installed copy from the *same build*;
# it is never used as a desktop sidecar discovered from PATH.
#
# This project distributes unsigned macOS packages. The release workflow must
# publish a SHA256SUMS entry for this file and release notes must say it is
# unsigned; this script never implies otherwise.
set -euo pipefail

usage() {
  cat <<'EOF'
usage: scripts/macos-unified-installer.sh --app APP --cli BIN --version VERSION --out DIR

APP is a staged Lightagent.app; BIN is the matching lightagent executable.
The resulting Lightagent-VERSION-macos-ARCH-unified.pkg always installs the CLI.
The installer UI defaults to also installing the Desktop application, which
the user may deselect for CLI-only installation.
EOF
}

app="" cli="" version="" out=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --app) app=${2:?}; shift ;;
    --cli) cli=${2:?}; shift ;;
    --version) version=${2:?}; shift ;;
    --out) out=${2:?}; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

[ "$(uname -s)" = Darwin ] || { echo "macOS packaging must run on macOS" >&2; exit 2; }
[ -d "$app" ] || { echo "missing app bundle: $app" >&2; exit 2; }
[ -x "$cli" ] || { echo "missing executable CLI: $cli" >&2; exit 2; }
[ -n "$version" ] && [ -n "$out" ] || { usage >&2; exit 2; }

# The x86_64 and arm64 CI runners both produce a selectable macOS package.
# Keep their release asset names distinct: the checksums job merges artifacts
# into one directory, where a shared filename would silently overwrite one.
arch=$(uname -m)
case "$arch" in
  arm64|x86_64) ;;
  *) echo "unsupported macOS architecture: $arch" >&2; exit 2 ;;
esac

for command in pkgbuild productbuild; do command -v "$command" >/dev/null || { echo "missing macOS packaging command: $command" >&2; exit 2; }; done

work=$(mktemp -d "${TMPDIR:-/tmp}/lightagent-pkg.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir -p "$out" "$work/cli-root/usr/local/bin" "$work/app-root" "$work/resources"
cp "$cli" "$work/cli-root/usr/local/bin/lightagent"
cp -R "$app" "$work/app-root/Lightagent.app"

cli_pkg="$work/lightagent-cli.pkg"
desktop_pkg="$work/lightagent-desktop.pkg"
pkgbuild --root "$work/cli-root" --identifier dev.lightagent.cli --version "$version" --install-location / "$cli_pkg"
# A component package made directly from an app bundle is relocatable by
# default. During CI it finds the build-tree copy of the same bundle and
# updates that copy, leaving a receipt but no /Applications app. Package the
# explicit destination root instead and mark this app non-relocatable, so a
# selected desktop choice always writes precisely /Applications/Lightagent.app.
cat > "$work/desktop-components.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
  <dict>
    <key>RootRelativeBundlePath</key>
    <string>Lightagent.app</string>
    <key>BundleIsRelocatable</key>
    <false/>
    <key>BundleIsVersionChecked</key>
    <false/>
    <key>BundleHasStrictIdentifier</key>
    <true/>
    <key>BundleOverwriteAction</key>
    <string>upgrade</string>
  </dict>
</array>
</plist>
EOF
plutil -lint "$work/desktop-components.plist" >/dev/null
pkgbuild --root "$work/app-root" --component-plist "$work/desktop-components.plist" --identifier dev.lightagent.desktop --version "$version" --install-location /Applications "$desktop_pkg"
# A receipt alone is not enough: assert the component package really carries
# the desktop host before embedding it in the selectable distribution.
payload_files="$work/desktop-payload-files.txt"
pkgutil --payload-files "$desktop_pkg" | tee "$payload_files"
grep -Eq '^(\./)?Lightagent\.app/Contents/MacOS/(Lightagent|lightagent-desktop)$' "$payload_files" || {
  echo "desktop component package does not contain its host executable" >&2
  cat "$payload_files" >&2
  exit 1
}

cat > "$work/Distribution.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="1">
  <title>Lightagent</title>
  <options customize="always" require-scripts="false"/>
  <choices-outline>
    <line choice="cli"/>
    <line choice="desktop"/>
  </choices-outline>
  <choice id="cli" title="Lightagent CLI and TUI" description="The lightagent command-line and terminal interface." start_selected="true" start_enabled="true" start_visible="true">
    <pkg-ref id="dev.lightagent.cli"/>
  </choice>
  <choice id="desktop" title="Lightagent Desktop" description="The graphical desktop app. Requires the selected CLI/TUI component." start_selected="true" start_enabled="true" start_visible="true">
    <pkg-ref id="dev.lightagent.desktop"/>
  </choice>
  <pkg-ref id="dev.lightagent.cli" version="$version" onConclusion="none">$(basename "$cli_pkg")</pkg-ref>
  <pkg-ref id="dev.lightagent.desktop" version="$version" onConclusion="none">$(basename "$desktop_pkg")</pkg-ref>
</installer-gui-script>
EOF
cp "$cli_pkg" "$desktop_pkg" "$work/resources/"
result="$out/lightagent-$version-macos-$arch-unified.pkg"
productbuild --distribution "$work/Distribution.xml" --package-path "$work/resources" "$result"

echo "created $result"
echo "mode: unsigned; publish only with a matching SHA256SUMS entry"
