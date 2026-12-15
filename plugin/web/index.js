import { Button, createElement, defineApp, useHostContext } from "@a13n/harness-ui";

function WindowSettings() {
  const { language } = useHostContext();
  return createElement(
    Button,
    { onClick: () => window.a13nDesktop.togglePin() },
    language.startsWith("zh") ? "切换窗口置顶" : "Toggle always on top",
  );
}

export default defineApp(window.a13nDesktop ? {
  settings: [{
    id: "window",
    label: { en: "Desktop window", "zh-CN": "桌面窗口" },
    component: WindowSettings,
  }],
  exports: [{
    capability: "window.togglePin",
    majorVersion: 1,
    handler: () => window.a13nDesktop.togglePin(),
  }],
} : {});
