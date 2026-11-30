Warning: fs was declared with const; use let for reassignable variables.
#!/usr/bin/env bash
# Split a Tauri-produced Linux desktop package into the two public install
# modes:
#
#   lightagent-cli      terminal UI / CLI only
#   lightagent-desktop  desktop host and its private, version-matched sidecar
#                       (depends on lightagent-cli at exactly this version)
#
# The desktop host deliberately does not execute /usr/bin/lightagent.  Its
# sidecar is private to the desktop package, so a PATH change or a partially
# upgraded CLI cannot change the runtime the host starts.  Both packages carry
# artifacts from the same build and use the same user state (~/.lightagent).
#
# Usage:
#   package-linux-components.sh <tauri-desktop.deb> <lightagent-binary> [web-dir] [out-dir]
#
# The script is intentionally a post-bundle step.  Tauri owns the desktop
# layout; dpkg-deb owns the component metadata.  It is run on the release
# runner where dpkg-deb is available, not on end-user machines.
set -euo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 4 ]; then
  echo "usage: $0 <tauri-desktop.deb> <lightagent-binary> [web-dir] [out-dir]" >&2
  exit 64
fi

desktop_deb="$1"
cli_binary="$2"
web_dir="${3:-frontend/dist}"
out_dir="${4:-dist-linux-components}"

for required in "$desktop_deb" "$cli_binary"; do
  [ -f "$required" ] || { echo "missing input: $required" >&2; exit 1; }
done
[ -d "$web_dir" ] || { echo "missing Web UI directory: $web_dir" >&2; exit 1; }
command -v dpkg-deb >/dev/null || { echo "dpkg-deb is required" >&2; exit 1; }

version="$(dpkg-deb -f "$desktop_deb" Version)"
arch="$(dpkg-deb -f "$desktop_deb" Architecture)"
maintainer="$(dpkg-deb -f "$desktop_deb" Maintainer 2>/dev/null || true)"
description="$(dpkg-deb -f "$desktop_deb" Description 2>/dev/null || true)"
[ -n "$version" ] && [ -n "$arch" ] || { echo "could not read desktop package metadata" >&2; exit 1; }

work="$(mktemp -d "${TMPDIR:-/tmp}/lightagent-linux-components.XXXXXX")"
trap 'rm -rf "$work"' EXIT
mkdir -p "$out_dir"

# Build the CLI-only package.  Keep the Web UI beside the executable for
# operators who choose `lightagent serve --web-root /usr/lib/lightagent/web`.
cli_root="$work/cli"
mkdir -p "$cli_root/DEBIAN" "$cli_root/usr/bin" "$cli_root/usr/lib/lightagent"
install -m 0755 "$cli_binary" "$cli_root/usr/bin/lightagent"
cp -R "$web_dir" "$cli_root/usr/lib/lightagent/web"
cat > "$cli_root/DEBIAN/control" <<EOF
Package: lightagent-cli
Version: $version
Section: utils
Priority: optional
Architecture: $arch
Maintainer: ${maintainer:-Lightagent maintainers}
Description: Lightagent terminal UI and command-line harness
 The terminal UI and command-line runtime. It shares profiles, sessions,
 configuration and credentials with the optional Lightagent desktop package.
EOF
dpkg-deb --build --root-owner-group "$cli_root" "$out_dir/lightagent-cli_${version}_${arch}.deb" >/dev/null

# Repackage the Tauri desktop .deb under a separate component name and pin it
# to the CLI built in this same release.  The private sidecar stays in this
# package; it is not replaced by /usr/bin/lightagent.
desktop_root="$work/desktop"
dpkg-deb -R "$desktop_deb" "$desktop_root"
control="$desktop_root/DEBIAN/control"
sed -i 's/^Package: .*/Package: lightagent-desktop/' "$control"
if grep -q '^Depends:' "$control"; then
  sed -i "s/^Depends: \(.*\)$/Depends: \1, lightagent-cli (= $version)/" "$control"
else
  printf 'Depends: lightagent-cli (= %s)\n' "$version" >> "$control"
fi
dpkg-deb --build --root-owner-group "$desktop_root" "$out_dir/lightagent-desktop_${version}_${arch}.deb" >/dev/null

printf '%s\n' "$out_dir/lightagent-cli_${version}_${arch}.deb" "$out_dir/lightagent-desktop_${version}_${arch}.deb"
