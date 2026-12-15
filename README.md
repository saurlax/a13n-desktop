# a13n Desktop

[![Runtime](https://img.shields.io/badge/Electron-45.7.0-blue)](https://github.com/electron/electron/releases/tag/v45.7.0)

Run [a13n Harness UI](https://github.com/converge-ai-labs/agent-foundation/tree/main/packages/a13n-harness-ui) in an Electron window. The desktop app starts a local HUI server, loads its bundled WebUI, and supplies a native window control through a HUI App Plugin.

## Getting started

Install Node.js 22.12+ with npm and put a recent `a13n-harness-ui` CLI with App Plugin support on your PATH. If you use uv, run `uv tool install a13n-harness-ui`. From the checkout, run

```sh
npm ci
npm start
```

On first launch, configure a model and an agent in HUI Settings. The desktop profile starts empty. In the Desktop window plugin settings, click **Toggle always on top** to pin the window. Click again to release it.

Closing the window stops the local server and can interrupt active runs. This development build requires a separate HUI installation. It has been tested on macOS with Apple silicon.

## Configuration

The app keeps HUI configuration, data and the bundled plugin under Electron's user data directory. On macOS this is `~/Library/Application Support/a13n-desktop/`. It leaves the default HUI configuration alone. Python entry-point plugins installed alongside the CLI are still discoverable.

Each launch selects a random loopback port and generates a temporary API key. Startup waits for the CLI's `WebUI ready.` log message. Keep informational logging enabled. If the port is occupied, restart the app.

## Development

| Command | Purpose |
| --- | --- |
| `npm start` | Start the desktop app with the installed HUI CLI |
| `npm test` | Open a temporary desktop profile and verify the plugin can pin and unpin the native window. Requires a graphical session. |

The [App Plugin](plugin/web/index.js) exposes one versioned peer call to other frontend plugins in the same workbench. Its handler returns the new pinned state.

```js
const result = await context.peer.call("a13n-desktop", "window.togglePin", 1, null);
```

The [preload script](preload.cjs) exposes only the pin toggle. The [main process](main.cjs) checks the sender, frame and origin. All scripts in the trusted workbench share that capability. Ordinary browsers receive no desktop controls.

## Technical references

- [Harness UI App Plugin contract](https://github.com/converge-ai-labs/agent-foundation/blob/main/spec/a13n-harness-ui/15-app-plugins.md)
- [a13n-pet App Plugin example](https://github.com/saurlax/a13n-pet)
- [Electron process model](https://www.electronjs.org/docs/latest/tutorial/process-model)
