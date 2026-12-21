# a13n Desktop

[![Runtime](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/downloads/)

a13n Desktop runs [a13n Harness UI](https://github.com/converge-ai-labs/agent-foundation/tree/main/packages/a13n-harness-ui) in a native window on macOS and Windows. It starts a local HUI server and lets you keep the window above other apps through the bundled [Desktop plugin](src/a13n_desktop/plugin/__init__.py).

## Getting started

Install the macOS arm64 package or Windows x64 setup executable from a [GitHub release](https://github.com/saurlax/a13n-desktop/releases). Both installers include Python, Qt, uv and an offline copy of Desktop and HUI.

For a source installation, install [uv](https://docs.astral.sh/uv/) and run the following commands from the repository root.

```sh
uv tool install --python 3.13 .
a13n-desktop
```

On first launch, configure a model and an agent in HUI Settings. To keep the window above other apps, select **Toggle always on top** in the Desktop window plugin settings.

Open the right panel and choose **+ → Local browser**. Repeat this from the top tab bar to open another page. Tabs share site data in the Desktop profile and keep their own navigation history and page state. While a local browser tab is visible, the active chat’s interactive local Full Control agent can read and operate the page, including signed-in sites. The agent follows the selected local browser tab. Select a different kind of tab or collapse the panel to stop access. HUI’s separate **Browser** runtime starts disabled for new Desktop profiles and profiles with the original empty configuration. To enable it, select **Auto** in HUI’s browser settings and restart Desktop. Desktop preserves your choice.

Closing the window stops the local HUI server and can interrupt active runs.

## Updates

In a packaged app, choose **Settings → Desktop window → Update Desktop and HUI** and confirm the native prompt. Keep the window open until the result appears. Restart Desktop after a successful update. You can also run `"$HOME/Applications/a13n Desktop.app/Contents/MacOS/launch" --update` on macOS or `& ".\runtime\python.exe" -I -m a13n_desktop.update` from the Windows installation directory.

The bundled uv copies the current application into a staging environment, resolves compatible wheels from PyPI and checks dependencies, verifies imports, and precompiles Python modules before switching the next launch. Qt and Python stay in the bundle. Updates apply to all profiles of the same installer version and architecture. A failed check leaves the active environment intact. A subsequent update removes unused environments for that installer version. Download a new installer for changes to Python, Qt, uv, the bootstrap or native resources.

After quitting all copies of Desktop, you can remove obsolete installer versions under `~/Library/Application Support/a13n-desktop/updates/` or `%LOCALAPPDATA%\a13n-desktop\updates\`. Keep the current version's directory. HUI data migrations may require the newer code.

For a PyPI installation, use `uv tool install --python 3.13 --prerelease-package a13n-desktop=allow a13n-desktop` and `uv tool upgrade --prerelease-package a13n-desktop=allow a13n-desktop`. Source installations use the local checkout.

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

### Build a per-user macOS installer

On macOS with Xcode Command Line Tools, run the following command to build the app and installer together.

```sh
uv run --locked --managed-python --python 3.13 scripts/build_macos_installer.py
```

Quit a13n Desktop and open `dist/a13n-desktop-<version>-macos-<arch>.pkg`. The installer places the app in `~/Applications` and uses the bundled Python interpreter to compile bytecode into the current user's versioned cache. Moving the app or clearing the cache causes Python to rebuild missing entries on demand.

To uninstall, remove `~/Applications/a13n Desktop.app`. You can also delete `~/Library/Caches/com.github.saurlax.a13n-desktop/pycache/`. Profiles and conversations live in the separate application data directory.

### Build a local Windows app

On Windows, use uv-managed CPython to bundle the interpreter, locked dependencies, and native application icon for the current architecture. Quit the previous build before rebuilding.

```powershell
uv run --locked --managed-python --python 3.13 scripts/build_windows.py
& ".\dist\a13n Desktop\a13n Desktop.exe"
```

Keep the `runtime` folder next to the executable when moving the app. The bundle runs without uv or the source checkout and keeps the Qt DLLs required by the workbench, WebEngine, and the selected plugins.

### Build a Windows installer

Install [Inno Setup](https://jrsoftware.org/inno-setup), then build the Windows bundle and installer. With `ISCC.exe` on `PATH`, run the following commands.

```powershell
uv run --locked --managed-python --python 3.13 scripts/build_windows.py --for-installer
uv run --locked --managed-python --python 3.13 scripts/build_windows_installer.py
```

Use `--iscc "C:\path\to\ISCC.exe"` if the compiler is outside `PATH`. The script creates `dist/a13n-desktop-<version>-windows-<arch>-setup.exe`.

Setup compiles Python bytecode into the user's cache after copying the files. It installs for the current user under `%LOCALAPPDATA%\Programs\a13n Desktop` by default and adds a Start menu shortcut. Uninstall from **Settings → Apps → Installed apps**. User profiles and conversations stay in the desktop data directory.

## Releases

Publish a GitHub release with a new `v` tag on the release commit, for example `v0.0.0.dev0` followed by `v0.0.0.dev1` on a later commit. Mark development releases as pre-releases. Hatch reads the version from Git through `hatch-vcs`. The tag `v0.0.0.dev0` produces Python version `0.0.0.dev0` without a version bump in the repository.

The same release triggers [publish.yml](.github/workflows/publish.yml) to publish the wheel and source distribution to PyPI and [runtime.yml](.github/workflows/runtime.yml) to attach macOS arm64 and Windows x64 installers. Both workflows verify the built versions against the tag. The macOS bundle uses the numeric release portion for its display version and the Git commit count for its build number.

Check that the locked HUI version is at least as recent as the version deployed to users. Each new installer starts with its own offline snapshot. Manual workflow runs build artifacts without publishing. Branch pushes and pull requests also verify Python distributions. Pushing a tag alone does not publish.

Configure a [PyPI Trusted Publisher](https://docs.pypi.org/trusted-publishers/) for `a13n-desktop` with owner `saurlax`, repository `a13n-desktop`, workflow `publish.yml` and GitHub environment `pypi`. Use a pending publisher for the first release. Only the publishing job requests an OIDC token. The native installers are unsigned.

## Technical references

- [HUI App Plugin contract](https://github.com/converge-ai-labs/agent-foundation/blob/main/spec/a13n-harness-ui/15-app-plugins.md)
- [a13n-pet App Plugin example](https://github.com/saurlax/a13n-pet)
- [Qt WebEngine](https://doc.qt.io/qt-6/qtwebengine-index.html)
