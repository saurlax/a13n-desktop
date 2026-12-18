import { BrowserTab } from "./browser.js";
import { Button, createElement, defineApp, useHostContext } from "@a13n/harness-ui";

function togglePin() {
  return window.a13nQtBrowser.then(bridge => bridge.togglePin());
}

function WindowSettings() {
  const { language } = useHostContext();
  return createElement(
    "div",
    null,
    createElement(Button, { onClick: togglePin },
      language.startsWith("zh") ? "切换窗口置顶" : "Toggle always on top"),
    window.a13nDesktop?.packaged && createElement(Button, {
      onClick: () => window.a13nQtBrowser.then(bridge => bridge.updateDesktop()),
    }, language.startsWith("zh") ? "更新 Desktop 和 HUI" : "Update Desktop and HUI"),
  );
}

export default defineApp(window.a13nQtBrowser ? {
  workbenchTabs: [{
    id: "browser",
    label: { en: "Local browser", "zh-CN": "本地浏览器" },
    icon: "compass",
    singleton: false,
    component: BrowserTab,
  }],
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
