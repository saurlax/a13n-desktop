# a13n Desktop

[![Runtime](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/downloads/)

a13n Desktop runs [a13n Harness UI](https://github.com/converge-ai-labs/agent-foundation/tree/main/packages/a13n-harness-ui) in a native window on macOS and Windows. The Python package includes the launcher and the HUI App Plugin.

## Getting started

Install [uv](https://docs.astral.sh/uv/) and run the following commands from the repository root.

```sh
uv tool install --python 3.13 .
a13n-desktop
```

On first launch, configure a model and an agent in HUI Settings. To keep the window above other apps, select **Toggle always on top** in the Desktop window plugin settings.

Closing the window stops the local HUI server and can interrupt active runs.

## Configuration

By default, a13n Desktop stores settings and data in a separate profile under your system’s application data directory. To use a different profile, run `a13n-desktop --profile ./my-profile`. Only one instance can use a profile at a time.

Keep HUI logging at `INFO` or more verbose. The launcher waits for the server’s `WebUI ready.` message before opening the window.

## Development

| Command | Purpose |
| --- | --- |
| `uv run a13n-desktop` | Launch from source |
| `uv run python tests/smoke.py` | Verify host injection, plugin loading and window pinning on macOS or Windows |
| `uv build --wheel` | Build the Python distribution with the plugin assets |

### Desktop titlebar

The launcher injects `window.a13nDesktop` before HUI starts. On macOS the 38px navigation row shares the titlebar with the native window buttons and reserves 84px on the left. On Windows the 38px top titlebar sits above the sidebar and workspace, reserves 138px on the right for minimize, maximize, and close controls, and keeps native borders, resizing, and window snapping.

The integrated navigation row requires [HUI with titlebar support](https://github.com/saurlax/agent-foundation/commit/a867dd979761cb21e1872a19cff2441fb093b834). The published HUI 0.62.0 package does not include this layout. To preview it, build the fork's WebUI and set `PYTHONPATH` to its prepared `packages/a13n-harness-ui` directory before launching Desktop.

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
