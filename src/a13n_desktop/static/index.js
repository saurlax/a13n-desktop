import { Button, createElement, defineApp, useHostContext } from "@a13n/harness-ui";

function togglePin() {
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

export default defineApp(window.pywebview?.state ? {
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
