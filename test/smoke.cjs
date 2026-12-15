// Exercise the installed HUI CLI, its authenticated App Plugin loader and native IPC.
const { app, dialog } = require("electron");
const assert = require("node:assert/strict");
const { writeFileSync } = require("node:fs");
const { join } = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");

const profile = process.argv[2];
app.setPath("userData", profile);
dialog.showErrorBox = (title, detail) => console.error(title, detail);
app.once("browser-window-created", (_, win) => {
  const contents = win.webContents;
  const loaded = new Promise((resolve) => {
    contents.session.webRequest.onCompleted((details) => {
      const path = new URL(details.url).pathname;
      if (path.startsWith("/api/app-plugins/a13n-desktop/assets/") &&
          path.endsWith("/index.js") && details.statusCode === 200) resolve(path);
    });
  });
  contents.once("did-finish-load", async () => {
    try {
      const path = await Promise.race([
        loaded,
        delay(15000, null, { ref: false }),
      ]);
      assert.ok(path, "HUI did not load the Desktop App Plugin");
      for (const pinned of [true, false]) {
        const result = await contents.executeJavaScript(`
          import(${JSON.stringify(path)}).then(({ default: plugin }) =>
            plugin.exports.find(item => item.capability === "window.togglePin").handler()
          )
        `);
        assert.equal(result, pinned);
        assert.equal(win.isAlwaysOnTop(), pinned);
      }
      writeFileSync(join(profile, "passed"), "ok");
      console.log("Desktop App Plugin toggled the native window twice.");
    } catch (error) {
      console.error(error);
    } finally {
      app.quit();
    }
  });
});

require("../main.cjs");
