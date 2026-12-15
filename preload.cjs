const { contextBridge, ipcRenderer } = require("electron");

if (process.isMainFrame) {
  contextBridge.exposeInMainWorld("a13nDesktop", {
    togglePin: () => ipcRenderer.invoke("desktop:toggle-pin"),
  });
}
