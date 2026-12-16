# a13n Desktop

[![Runtime](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/downloads/)

a13n Desktop runs [a13n Harness UI](https://github.com/converge-ai-labs/agent-foundation/tree/main/packages/a13n-harness-ui) in a native window on macOS and Windows. It starts a local HUI server and lets you keep the window above other apps through the bundled [Desktop plugin](src/a13n_desktop/__init__.py).

## Getting started

Install [uv](https://docs.astral.sh/uv/) and run the following commands from the repository root. Building from source on macOS requires Xcode or Command Line Tools with macOS SDK 26 or newer. Check the selected SDK with `xcrun --sdk macosx --show-sdk-version`. The macOS wheel includes a universal launcher for Apple silicon and Intel.

```sh
uv tool install --python 3.13 .
a13n-desktop
```

On first launch, configure a model and an agent in HUI Settings. To keep the window above other apps, select **Toggle always on top** in the Desktop window plugin settings.

On macOS, open the right panel and choose **+ → Local browser**. Repeat this from the top tab bar to open another page. Tabs share site data in the Desktop profile and keep their own navigation history and page state. While a local browser tab is visible, the active chat’s interactive local Full Control agent can read and operate the page, including signed-in sites. The agent follows the selected local browser tab. Select a different kind of tab or collapse the panel to stop access. HUI’s **Browser** tab uses its own separate runtime.

Closing the window stops the local HUI server and can interrupt active runs.

## Configuration

By default, a13n Desktop stores settings and data in a separate profile under your system’s application data directory. To use a different profile, run `a13n-desktop --profile ./my-profile`. Only one instance can use a profile at a time.

Keep HUI logging at `INFO` or more verbose. The launcher waits for the server’s `WebUI ready.` message before opening the window.

## Development

| Command | Purpose |
| --- | --- |
| `uv run a13n-desktop` | Launch from source |
| `uv run python tests/smoke.py` | Run the desktop smoke test in a temporary profile |
| `uv build --wheel` | Build the Python distribution with the plugin assets |

## Technical references

- [HUI App Plugin contract](https://github.com/converge-ai-labs/agent-foundation/blob/main/spec/a13n-harness-ui/15-app-plugins.md)
- [a13n-pet App Plugin example](https://github.com/saurlax/a13n-pet)
- [Qt WebEngine for macOS](https://doc.qt.io/qt-6/qtwebengine-index.html)
- [pywebview for Windows](https://github.com/r0x0r/pywebview)
