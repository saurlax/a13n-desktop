import {
  Button, Input, createElement as h, useEffect, useHostActions, useHostContext, useRef, useState, useWorkbenchTab,
} from "@a13n/harness-ui";

const paths = {
  back: "M15 5l-7 7 7 7",
  forward: "M9 5l7 7-7 7",
  reload: "M20 11a8 8 0 1 0-2 6 M20 5v6h-6",
  stop: "M6 6l12 12M6 18L18 6",
};

// HUI unmounts inactive panels. Only removal of the corresponding tab
// from its tablist ends the native page's lifetime.
const watched = new Map();

function watchTab(slot, bridge, key) {
  const id = slot.closest('[role="tabpanel"]')?.getAttribute("aria-labelledby");
  const tab = id && document.getElementById(id);
  const list = tab?.closest('[role="tablist"]');
  if (!list) return;
  watched.get(key)?.disconnect();
  const observer = new MutationObserver(() => {
    if (list.contains(tab)) return;
    observer.disconnect();
    watched.delete(key);
    bridge.release(key);
  });
  observer.observe(list, { childList: true });
  watched.set(key, observer);
}

function trackBrowser(slot, bridge, key, thread) {
  let visible = false;
  let previous;
  let toastViewport;
  let toastLeft;

  function moveNotifications() {
    const toast = document.querySelector('[data-slot="toast-viewport"]');
    if (toast !== toastViewport) {
      restoreNotifications();
      toastViewport = toast;
      toastLeft = toast?.style.left;
    }
    if (!toast) return;

    const available = slot.getBoundingClientRect().left;
    const width = toast.getBoundingClientRect().width;
    const gap = 12;
    const center = available / 2;
    // HUI centers notifications. Keep them beside the native view when
    // there is enough room for the complete notification.
    toast.style.left = width && available >= width + 2 * gap && window.innerWidth / 2 + width / 2 > available
      ? String(Math.floor(center)) + "px" : toastLeft;
  }

  function restoreNotifications() {
    if (toastViewport) toastViewport.style.left = toastLeft;
  }

  function sync() {
    const { left, top, right, bottom } = slot.getBoundingClientRect();
    const next = visible && right > left && bottom > top
      ? [left, top, right, bottom] : [0, 0, 0, 0];
    if (next.some((v, i) => v !== previous?.[i])) {
      bridge.position(key, thread, ...next);
      previous = next;
    }
  }

  // During a split drag HUI disables pointer events on the pane. Its pixels
  // remain visible, so track occlusion independently of pointer hit testing.
  const visibility = new IntersectionObserver(entries => {
    const entry = entries.at(-1);
    visible = entry.isVisible && entry.intersectionRatio >= 0.99;
    moveNotifications();
    sync();
  }, { trackVisibility: true, delay: 100, threshold: 0.99 });
  function resize() {
    moveNotifications();
    sync();
  }

  const size = new ResizeObserver(resize);
  visibility.observe(slot);
  size.observe(slot);
  window.addEventListener("resize", resize);

  return () => {
    visibility.disconnect();
    size.disconnect();
    window.removeEventListener("resize", resize);
    restoreNotifications();
    bridge.position(key, "", 0, 0, 0, 0);
  };
}

export function BrowserTab() {
  const { language, activeThreadId } = useHostContext();
  const { instanceKey: key = "default", setTitle } = useWorkbenchTab();
  const { openWorkbenchTab } = useHostActions();
  const zh = language.startsWith("zh");
  const slot = useRef(null);
  const [bridge, setBridge] = useState(null);
  const [state, setState] = useState({ url: "" });
  const [draft, setDraft] = useState(null);
  const [invalid, setInvalid] = useState(false);

  useEffect(() => {
    window.a13nQtBrowser.then(setBridge);
  }, []);

  useEffect(() => {
    if (!bridge) return;
    function receive(id, next) {
      if (id !== key) return;
      setState(next);
      setTitle(next.title || next.url);
    }
    bridge.changed.connect(receive);
    watchTab(slot.current, bridge, key);
    bridge.activate(key);
    const stopTracking = trackBrowser(slot.current, bridge, key, activeThreadId ?? "");
    return () => {
      stopTracking();
      bridge.changed.disconnect(receive);
    };
  }, [bridge, key, activeThreadId, setTitle]);

  useEffect(() => {
    if (!bridge) return;
    function open(id, instanceKey) {
      if (id === key) openWorkbenchTab({ appId: "a13n-desktop", tabId: "browser", instanceKey });
    }
    bridge.newTab.connect(open);
    return () => bridge.newTab.disconnect(open);
  }, [bridge, key, openWorkbenchTab]);

  function action(name, label, enabled = true) {
    return h(Button, {
      type: "button", variant: "ghost", size: "icon-sm",
      "aria-label": label, title: label, disabled: !bridge || !enabled,
      onClick: () => {
        setDraft(null);
        setInvalid(false);
        bridge.command(key, name);
      },
    }, h("svg", {
      width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true,
    }, h("path", { d: paths[name] })));
  }

  async function submit(event) {
    event.preventDefault();
    const ok = await bridge.navigate(key, draft ?? state.url);
    setInvalid(!ok);
    if (ok) setDraft(null);
  }

  return h("div", { style: { height: "100%", display: "flex", flexDirection: "column" } },
    h("form", {
      onSubmit: submit, style: { display: "flex", alignItems: "center", gap: 2, padding: "6px 8px" },
    },
      action("back", zh ? "后退" : "Back", !!state.back),
      action("forward", zh ? "前进" : "Forward", !!state.forward),
      state.loading ? action("stop", zh ? "停止加载" : "Stop loading")
        : action("reload", zh ? "刷新" : "Reload", !!state.url),
      h(Input, {
        style: { flex: 1, minWidth: 0, marginLeft: 4 }, size: "sm", variant: "soft",
        "aria-label": zh ? "网址" : "Address", "aria-invalid": invalid,
        placeholder: zh ? "输入网址" : "Enter URL", value: draft ?? state.url,
        disabled: !bridge, autoComplete: "off", spellCheck: false,
        onFocus: e => e.target.select(),
        onChange: e => { setDraft(e.target.value); setInvalid(false); },
        onKeyDown: e => {
          if (e.key === "Escape") { setDraft(null); setInvalid(false); }
        },
      }),
    ),
    invalid && h("small", { role: "alert", style: { padding: "0 12px 6px" } },
      zh ? "请输入有效的 HTTP 或 HTTPS 网址" : "Enter a valid HTTP or HTTPS URL"),
    h("div", { ref: slot, "data-desktop-browser": "", style: { flex: 1, minHeight: 0 } }),
  );
}
