// Runs in Qt's isolated application world. The page never receives the IPC channel.
({ action, value, target, id, thread }) => {
  const visible = element => element.isConnected &&
    element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) &&
    element.getClientRects().length > 0;
  if (action === "observe") {
    const elements = new Map();
    globalThis.desktopSnapshot = { thread, elements };
    const lines = [location.origin + location.pathname, document.title.slice(0, 256), document.body?.innerText.slice(0, 6000) ?? ""];
    const controls = document.querySelectorAll(
      'a[href], button, [role="button"], input, textarea, select',
    );
    for (const el of controls) {
      if (!visible(el) || el.matches(":disabled, input[type=password], input[type=file]")) continue;
      const ref = id.slice(0, 10) + "-" + elements.size;
      elements.set(ref, el);
      const label = el.ariaLabel || el.labels?.[0]?.innerText || el.innerText || el.placeholder || el.name || "";
      lines.push(`[${ref}] ${el.localName} ${label.slice(0, 100)}`);
      if (elements.size === 80) break;
    }
    return lines.join("\n").slice(0, 16000);
  }
  const snapshot = globalThis.desktopSnapshot;
  const el = snapshot?.thread === thread && snapshot.elements.get(target);
  if (!el || !visible(el) || el.matches(":disabled, input[type=password], input[type=file]"))
    return "Target unavailable. Observe again.";
  snapshot.elements.clear();
  el.scrollIntoView({ block: "nearest" });
  if (action === "click") {
    el.click();
    return "Clicked.";
  }
  if (action === "fill" && !el.readOnly &&
      (el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement &&
      ["text", "search", "email", "tel", "url", "number"].includes(el.type)))) {
    el.focus();
    el.value = value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return "Filled.";
  }
  return "Choose a writable text field.";
}
