import { BrowserTab } from "./browser.js";
import { Button, createElement, defineApp, useHostContext } from "@a13n/harness-ui";

function togglePin() {
  if (window.a13nQtBrowser) return window.a13nQtBrowser.then(bridge => bridge.togglePin());
  const state = window.pywebview.state;
  const id = crypto.randomUUID();
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      state.removeEventListener("change", receive);
      reject(new Error("Desktop window did not respond"));
    }, 5000);
    function receive({ detail: { key, value } }) {
      if (key !== "pinResult" || value?.id !== id) return;
      clearTimeout(timer);
      state.removeEventListener("change", receive);
      resolve(value.pinned);
    }
    state.addEventListener("change", receive);
    state.pinRequest = id;
  });
}

function WindowSettings() {
  const { language } = useHostContext();
  return createElement(
    Button,
    { onClick: togglePin },
    language.startsWith("zh") ? "切换窗口置顶" : "Toggle always on top",
  );
}

const qtBrowser = {
  workbenchTabs: [{
    id: "browser",
    label: { en: "Local browser", "zh-CN": "本地浏览器" },
    icon: "compass",
    singleton: false,
    component: BrowserTab,
  }],
};

export default defineApp(window.pywebview?.state || window.a13nQtBrowser ? {
  ...(window.a13nQtBrowser ? qtBrowser : {}),
  settings: [{
    id: "window",
    label: { en: "Desktop window", "zh-CN": "桌面窗口" },
    component: WindowSettings,
  }],
  exports: [{
    capability: "window.togglePin",
    majorVersion: 1,
    handler: togglePin,
  }],
} : {});
