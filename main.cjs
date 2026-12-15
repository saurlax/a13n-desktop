const { app, BrowserWindow, dialog, ipcMain } = require("electron");
const { join } = require("node:path");
const { startRuntime } = require("./runtime.cjs");

let runtime;
let window;

async function launch() {
  runtime = startRuntime(app.getPath("userData"));
  await runtime.ready;
  runtime.child.once("close", () => {
    if (!runtime.child.killed) {
      dialog.showErrorBox("a13n Desktop", "Harness UI stopped unexpectedly. See the terminal for details.");
      app.quit();
    }
  });

  window = new BrowserWindow({
    width: 1280,
    height: 840,
    webPreferences: {
      preload: join(__dirname, "preload.cjs"),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  const contents = window.webContents;
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  contents.on("will-navigate", (event, url) => {
    if (new URL(url).origin !== runtime.origin) event.preventDefault();
  });
  ipcMain.handle("desktop:toggle-pin", (event) => {
    if (event.sender !== contents || event.senderFrame !== contents.mainFrame ||
        new URL(event.senderFrame.url).origin !== runtime.origin) {
      throw new Error("Untrusted desktop caller");
    }
    window.setAlwaysOnTop(!window.isAlwaysOnTop());
    return window.isAlwaysOnTop();
  });
  await window.loadURL(runtime.url);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => window?.show());
  app.on("window-all-closed", () => app.quit());
  app.on("will-quit", (event) => {
    const child = runtime?.child;
    if (!child?.pid || child.exitCode !== null || child.signalCode !== null) return;
    event.preventDefault();
    if (!child.killed) {
      child.once("close", () => app.quit());
      child.kill();
    }
  });
  app.whenReady().then(launch).catch((error) => {
    dialog.showErrorBox("Could not start a13n Desktop", error.message.replace(/#api_key=[a-f0-9]+/g, "#api_key=[redacted]"));
    app.quit();
  });
}
