# a13n Desktop

[![Runtime](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/downloads/)

a13n Desktop runs [a13n Harness UI](https://github.com/converge-ai-labs/agent-foundation/tree/main/packages/a13n-harness-ui) in a native window on macOS and Windows. It starts a local HUI server and lets you keep the window above other apps through the bundled [Desktop plugin](src/a13n_desktop/plugin/__init__.py).

## Getting started

Install [uv](https://docs.astral.sh/uv/) and run the following commands from the repository root.

```sh
uv tool install --python 3.13 .
a13n-desktop
```

On first launch, configure a model and an agent in HUI Settings. To keep the window above other apps, select **Toggle always on top** in the Desktop window plugin settings.

Open the right panel and choose **+ → Local browser**. Repeat this from the top tab bar to open another page. Tabs share site data in the Desktop profile and keep their own navigation history and page state. While a local browser tab is visible, the active chat’s interactive local Full Control agent can read and operate the page, including signed-in sites. The agent follows the selected local browser tab. Select a different kind of tab or collapse the panel to stop access. HUI’s separate **Browser** runtime starts disabled for new Desktop profiles and profiles with the original empty configuration. To enable it, select **Auto** in HUI’s browser settings and restart Desktop. Desktop preserves your choice.

Closing the window stops the local HUI server and can interrupt active runs.

## Configuration

By default, a13n Desktop stores settings and data in a separate profile under your system’s application data directory. To use a different profile, run `a13n-desktop --profile ./my-profile`. Only one instance can use a profile at a time.

Keep HUI logging at `INFO` or more verbose. The window displays the app icon during startup and loads the workbench when the server logs `WebUI ready.`.

## Development

| Command | Purpose |
| --- | --- |
| `uv run a13n-desktop` | Launch from source |
| `uv run python tests/smoke.py` | Run the desktop smoke test in a temporary profile |
| `uv build --wheel` | Build the Python distribution with the plugin assets |

### Build a local macOS app

On macOS with Xcode Command Line Tools, use uv-managed CPython to bundle the interpreter, locked dependencies, and application icon for the current architecture. Quit the previous build before rebuilding.

```sh
uv run --locked --managed-python --python 3.13 scripts/build_macos.py
open "dist/a13n Desktop.app"
```

The build keeps native binaries for the current CPU architecture and bundles the Qt frameworks required by the selected bindings and plugins. When adding Qt features, update the binding and plugin lists in `scripts/build_macos.py` and run the smoke test with the bundled interpreter.

```sh
PYTHONDONTWRITEBYTECODE=1 "dist/a13n Desktop.app/Contents/MacOS/a13n Desktop" -IB tests/smoke.py
```

The app runs without uv or the source checkout. Python caches imported modules under `~/Library/Caches/com.github.saurlax.a13n-desktop/pycache/<version>/` for subsequent launches. This local build has no Developer ID signature or notarization.

### Build a local Windows app

On Windows, use uv-managed CPython to bundle the interpreter, locked dependencies, and native application icon for the current architecture. Quit the previous build before rebuilding.

```powershell
uv run --locked --managed-python --python 3.13 scripts/build_windows.py
& ".\dist\a13n Desktop\a13n Desktop.exe"
```

Keep the `runtime` folder next to the executable when moving the app. The bundle runs without uv or the source checkout and keeps the Qt DLLs required by the workbench, WebEngine, and the selected plugins.

### Build a Windows installer

Build the portable app first, then install [Inno Setup](https://jrsoftware.org/inno-setup). With `ISCC.exe` on `PATH`, run the following command.

```powershell
uv run --locked --managed-python --python 3.13 scripts/build_windows_installer.py
```

Use `--iscc "C:\path\to\ISCC.exe"` if the compiler is outside `PATH`. The script creates `dist/a13n-desktop-<version>-windows-<arch>-setup.exe`.

Setup installs for the current user under `%LOCALAPPDATA%\Programs\a13n Desktop` by default and adds a Start menu shortcut. Uninstall from **Settings → Apps → Installed apps**. User profiles and conversations stay in the desktop data directory.

## Technical references

- [HUI App Plugin contract](https://github.com/converge-ai-labs/agent-foundation/blob/main/spec/a13n-harness-ui/15-app-plugins.md)
- [a13n-pet App Plugin example](https://github.com/saurlax/a13n-pet)
- [Qt WebEngine](https://doc.qt.io/qt-6/qtwebengine-index.html)
