Warning: fs was declared with const; use let for reassignable variables.
# Lightagent installer modes

The public desktop installer contract has two modes.  They are product
components, not two unrelated copies of Lightagent:

| Mode | Installs | Does not install |
| --- | --- | --- |
| CLI/TUI only | the user-facing `lightagent` command | a desktop host, WebView assets, or a desktop sidecar |
| Desktop + CLI/TUI | the desktop host and a user-facing `lightagent` command | a runtime selected from `PATH` by the desktop host |

The desktop host always launches the exact `lightagent-sidecar` placed beside
it in its own package.  It must never use the command installed for a terminal
user.  The terminal command and the sidecar are built from the same release
commit and version, but they are independently located intentionally: a PATH
change must not alter the host's authority or runtime.

Both modes use the same normal Lightagent home (`LIGHTAGENT_HOME` when set,
otherwise the platform default).  Installing, upgrading, or removing either
component must not delete profiles, sessions, configuration, credentials, or
other user data in that home.

## Windows

Tauri's generated NSIS installer installs one desktop application
unconditionally.  Its supported `installerHooks` run before or after that
operation; they cannot turn the generated installer into a safe component
selector.  Therefore a Windows release which advertises these modes must use
one of the following, and test it as a first-class artifact:

1. a maintained custom NSIS template with a CLI component and a Desktop
   component; or
2. a WiX MSI Feature tree with equivalent components.

A hook-only implementation is not a valid substitute.  In particular, it
must not copy a second `lightagent.exe` beside the desktop sidecar or make the
desktop host resolve the runtime from PATH.

The Windows installer acceptance suite must cover each mode, a CLI-only to
Desktop + CLI upgrade, component-specific removal, and an upgrade over an
existing shared home.  It must assert the installed terminal command's
version, the desktop sidecar's version, and preservation of the same
Lightagent home.

## Native package parity

macOS and Linux use different native package mechanisms, but must implement
the same contract.  A macOS drag-and-drop DMG cannot express a trustworthy
component choice; use a signed Distribution `.pkg` or distinct packages.
Linux native packages should expose `lightagent-cli` and `lightagent-desktop`
components, with the latter depending on the former.  AppImage remains a
self-contained Desktop + CLI distribution; a CLI-only archive remains
separate.
