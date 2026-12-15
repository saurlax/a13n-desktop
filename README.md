# a13n Desktop

[![Runtime](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/downloads/)

Open [a13n Harness UI](https://github.com/converge-ai-labs/agent-foundation/tree/main/packages/a13n-harness-ui) in a native desktop window. One Python package provides the launcher and the HUI App Plugin. It uses pywebview and the system WebView, with no Node.js build step.

## Getting started

On macOS with [uv](https://docs.astral.sh/uv/) installed, run these commands from the checkout.

```sh
uv tool install --python 3.13 .
a13n-desktop
```

The tool installs HUI and pywebview in the same Python environment. On first launch, configure a model and an agent in HUI Settings. Open the Desktop window plugin settings and click **Toggle always on top** to pin or release the window.

Closing the window stops the local HUI child process and can interrupt active runs. This version has been tested on Apple silicon with WKWebView. Other platforms require a [supported pywebview backend](https://pywebview.flowrl.com/guide/installation.html).

## Configuration

Use `a13n-desktop --profile /path/to/profile` to select a dedicated directory for settings and data. The macOS default is `~/Library/Application Support/a13n-desktop/hui/`. Only one launcher may use a profile at a time. Earlier desktop settings and the standard HUI profile are left untouched.

The launcher generates a temporary key and selects a random loopback port. Keep HUI informational logging enabled. The launcher waits for the child's post-bind `WebUI ready.` message.

## Development

| Command | Purpose |
| --- | --- |
| `uv run a13n-desktop` | Launch from source |
| `uv run python tests/smoke.py` | Check plugin loading and native pinning in a temporary macOS profile |
| `uv build --wheel` | Build the Python distribution with the plugin assets |

### App Plugin

HUI discovers [the plugin definition](src/a13n_desktop/__init__.py) through the package entry point. The desktop launcher and HUI run in separate processes.

| Module | Responsibility |
| --- | --- |
| [WebUI backend](src/a13n_desktop/plugin/backend.py) | Register owner routes and backend peer calls through `web_ref`. Both are currently empty. |
| [Agent tools](src/a13n_desktop/plugin/tools/__init__.py) | Select Harness runs through `runtime_ref`. The empty rule set attaches no tools. |
| [Native operations](src/a13n_desktop/native/) | Reserved for OS operations that can run without a window in the HUI process. |
| [Frontend](src/a13n_desktop/plugin/static/index.js) | Provide the window settings control and the frontend peer call in pywebview. |

The frontend uses shared pywebview state to exchange pin requests and results without dynamic code evaluation. The [launcher](src/a13n_desktop/cli.py) checks the current workbench origin. The frontend peer call returns the new pinned state.

```js
const result = await context.peer.call("a13n-desktop", "window.togglePin", 1, null);
```

## Technical references

- [HUI App Plugin contract](https://github.com/converge-ai-labs/agent-foundation/blob/main/spec/a13n-harness-ui/15-app-plugins.md)
- [a13n-pet App Plugin example](https://github.com/saurlax/a13n-pet)
- [pywebview](https://github.com/r0x0r/pywebview)
