#!/usr/bin/env bash
# Build the Windows selectable installer from the already-tested Tauri NSIS
# desktop setup and the exact same-build lightagent.exe.
#
# Usage: package-windows-components.sh <tauri-nsis-setup.exe> <lightagent.exe> [out-dir]
set -euo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo "usage: $0 <tauri-nsis-setup.exe> <lightagent.exe> [out-dir]" >&2
  exit 64
fi

desktop_setup="$1"
cli="$2"
out_dir="${3:-dist-windows-components}"
for input in "$desktop_setup" "$cli"; do
  [ -f "$input" ] || { echo "missing input: $input" >&2; exit 1; }
done
case "$(basename "$cli")" in lightagent.exe) ;; *) echo "CLI payload must be named lightagent.exe" >&2; exit 1;; esac
case "$(basename "$desktop_setup")" in *.exe) ;; *) echo "desktop setup must be an .exe" >&2; exit 1;; esac

template="installer/windows/lightagent-unified.nsi"
[ -f "$template" ] || { echo "missing NSIS template: $template" >&2; exit 1; }
command -v makensis >/dev/null || { echo "makensis is required to build the selectable Windows installer" >&2; exit 1; }

mkdir -p "$out_dir"
version="$("$cli" --version | awk 'NR==1 {print $2}')"
[ -n "$version" ] || { echo "could not determine CLI version" >&2; exit 1; }
out="$out_dir/lightagent-$version-windows-unified-setup.exe"

# Passing absolute paths makes the build independent of the Tauri target
# directory. On GitHub's Windows runners this script is executed by Git Bash,
# while makensis is a native process: pass Windows-native paths rather than
# MSYS-style/forward-slash paths, which NSIS reports as absent despite Bash
# having verified the payload.
native_path() {
  local parent absolute
  parent="$(cd "$(dirname "$1")" && pwd -P)"
  absolute="$parent/$(basename "$1")"
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -w "$absolute"
  else
    printf '%s\n' "$absolute"
  fi
}

# makensis exits non-zero for a malformed template or payload.
makensis \
  -DCLI_PAYLOAD="$(native_path "$cli")" \
  -DDESKTOP_SETUP="$(native_path "$desktop_setup")" \
  -DOUTFILE="$(native_path "$out")" \
  "$template" >/dev/null
[ -s "$out" ] || { echo "NSIS did not create $out" >&2; exit 1; }
printf '%s\n' "$out"
