"""Windows integrated titlebar, native Snap/resize plumbing, and UI-thread helpers."""

from __future__ import annotations

import ctypes
import json
from ctypes import wintypes
from urllib.parse import urlsplit

import webview

WINDOWS_TITLEBAR_HEIGHT = 38
WINDOWS_CAPTION_BUTTON_WIDTH = 46
WINDOWS_TITLEBAR_INSET_RIGHT = WINDOWS_CAPTION_BUTTON_WIDTH * 3
WINDOWS_TITLEBAR = {
    "layout": "standalone",
    "height": WINDOWS_TITLEBAR_HEIGHT,
    "insetLeft": 0,
    "insetRight": WINDOWS_TITLEBAR_INSET_RIGHT,
}

_WM_SIZE = 0x0005
_WM_NCDESTROY = 0x0082
_WM_NCCALCSIZE = 0x0083
_WM_NCHITTEST = 0x0084

_HTCLIENT = 1
_HTCAPTION = 2
_HTTOP = 12
_HTTOPLEFT = 13
_HTTOPRIGHT = 14

_SM_CXFRAME = 32
_SM_CYFRAME = 33
_SM_CXPADDEDBORDER = 92

_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020

_SUBCLASS_ID = 0xA13D


class _NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]


_SUBCLASSPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    ctypes.c_size_t,
    ctypes.c_ssize_t,
    ctypes.c_size_t,
    ctypes.c_size_t,
)

_comctl32 = ctypes.windll.comctl32
_user32 = ctypes.windll.user32

_comctl32.SetWindowSubclass.argtypes = [
    wintypes.HWND,
    _SUBCLASSPROC,
    ctypes.c_size_t,
    ctypes.c_size_t,
]
_comctl32.SetWindowSubclass.restype = wintypes.BOOL
_comctl32.RemoveWindowSubclass.argtypes = [
    wintypes.HWND,
    _SUBCLASSPROC,
    ctypes.c_size_t,
]
_comctl32.RemoveWindowSubclass.restype = wintypes.BOOL
_comctl32.DefSubclassProc.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    ctypes.c_size_t,
    ctypes.c_ssize_t,
]
_comctl32.DefSubclassProc.restype = ctypes.c_ssize_t

_user32.GetDpiForWindow.argtypes = [wintypes.HWND]
_user32.GetDpiForWindow.restype = wintypes.UINT
_user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
_user32.GetSystemMetricsForDpi.restype = ctypes.c_int
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.IsZoomed.argtypes = [wintypes.HWND]
_user32.IsZoomed.restype = wintypes.BOOL
_user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
_user32.SetWindowPos.restype = wintypes.BOOL

# Keep strong references to active Win32 subclass callbacks until WM_NCDESTROY.
_SUBCLASS_REFS: dict[int, _SUBCLASSPROC] = {}


def _frame_metrics(hwnd: int) -> tuple[int, int, float]:
    dpi = _user32.GetDpiForWindow(hwnd) or 96
    padded = _user32.GetSystemMetricsForDpi(_SM_CXPADDEDBORDER, dpi)
    frame_x = _user32.GetSystemMetricsForDpi(_SM_CXFRAME, dpi) + padded
    frame_y = _user32.GetSystemMetricsForDpi(_SM_CYFRAME, dpi) + padded
    return frame_x, frame_y, dpi / 96.0


def invoke_on_ui(window: webview.Window, callback) -> None:
    """Run callback on the WinForms UI thread."""
    from System import Action

    form = window.native
    if form.InvokeRequired:
        form.Invoke(Action(callback))
    else:
        callback()


def set_windows_on_top(window: webview.Window, on_top: bool) -> None:
    """Update TopMost on the WinForms UI thread to avoid cross-thread deadlocks."""
    invoke_on_ui(window, lambda: setattr(window, "on_top", on_top))


def perform_window_action(window: webview.Window, action: str) -> None:
    """Execute a native Windows caption button action on the UI thread."""
    import System.Windows.Forms as WinForms

    def _run() -> None:
        form = window.native
        if action == "minimize":
            form.WindowState = WinForms.FormWindowState.Minimized
        elif action == "toggleMaximize":
            form.WindowState = (
                WinForms.FormWindowState.Normal
                if form.WindowState == WinForms.FormWindowState.Maximized
                else WinForms.FormWindowState.Maximized
            )
        elif action == "close":
            form.Close()

    invoke_on_ui(window, _run)


def _overlay_script(url: str) -> str:
    origin = urlsplit(url)
    expected_origin = json.dumps(origin.scheme + "://" + origin.netloc)
    return f"""
(() => {{
  if (window !== window.top || location.origin !== {expected_origin}) return;
  const BTN_WIDTH = {WINDOWS_CAPTION_BUTTON_WIDTH};
  const DEFAULT_HEIGHT = {WINDOWS_TITLEBAR_HEIGHT};
  let maximized = false;
  let maxBtn = null;
  let maxSvg = null;

  function applyState() {{
    if (!maxBtn || !maxSvg) return;
    maxBtn.setAttribute("aria-label", maximized ? "Restore" : "Maximize");
    maxBtn.title = maximized ? "Restore" : "Maximize";
    maxSvg.innerHTML = maximized
      ? '<path d="M3.5 1.5h5v5m-7-3h5v5h-5z" fill="none" stroke="currentColor" stroke-width="1"/>'
      : '<rect x="1.5" y="1.5" width="7" height="7" fill="none" stroke="currentColor" stroke-width="1"/>';
  }}

  window.__a13nDesktopWinUpdate = (patch) => {{
    if (patch && typeof patch.maximized === "boolean") {{
      maximized = patch.maximized;
      applyState();
    }}
  }};

  function sendAction(action) {{
    if (!window.pywebview?.state) return;
    window.pywebview.state.windowAction = {{
      id: crypto.randomUUID(),
      action,
    }};
  }}

  function mount() {{
    if (document.getElementById("a13n-win-caption-host")) return;
    const host = document.createElement("div");
    host.id = "a13n-win-caption-host";
    host.style.cssText =
      "position:fixed;top:0;right:0;z-index:2147483647;pointer-events:none;";
    const shadow = host.attachShadow({{ mode: "open" }});
    const style = document.createElement("style");
    style.textContent = `
      .bar {{
        display: flex;
        align-items: stretch;
        height: var(--desktop-titlebar-height, ${{DEFAULT_HEIGHT}}px);
        width: ${{BTN_WIDTH * 3}}px;
        color: var(--a13n-text, #1f2328);
        pointer-events: auto;
        user-select: none;
      }}
      button {{
        appearance: none;
        border: 0;
        margin: 0;
        padding: 0;
        width: ${{BTN_WIDTH}}px;
        height: 100%;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: transparent;
        color: inherit;
        cursor: default;
        outline: none;
        app-region: no-drag;
        -webkit-app-region: no-drag;
        transition: background-color 80ms ease, color 80ms ease;
      }}
      button:hover {{
        background: color-mix(in srgb, currentColor 9%, transparent);
      }}
      button:active {{
        background: color-mix(in srgb, currentColor 15%, transparent);
      }}
      button.close:hover {{
        background: #c42b1c;
        color: #ffffff;
      }}
      button.close:active {{
        background: #b22719;
        color: #ffffff;
      }}
      svg {{
        width: 10px;
        height: 10px;
        display: block;
      }}
    `;

    const bar = document.createElement("div");
    bar.className = "bar";

    const minBtn = document.createElement("button");
    minBtn.type = "button";
    minBtn.setAttribute("aria-label", "Minimize");
    minBtn.title = "Minimize";
    minBtn.innerHTML =
      '<svg viewBox="0 0 10 10" aria-hidden="true"><line x1="0" y1="5" x2="10" y2="5" stroke="currentColor" stroke-width="1"/></svg>';
    minBtn.addEventListener("click", () => sendAction("minimize"));

    maxBtn = document.createElement("button");
    maxBtn.type = "button";
    maxSvg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    maxSvg.setAttribute("viewBox", "0 0 10 10");
    maxSvg.setAttribute("aria-hidden", "true");
    maxBtn.appendChild(maxSvg);
    maxBtn.addEventListener("click", () => sendAction("toggleMaximize"));

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "close";
    closeBtn.setAttribute("aria-label", "Close");
    closeBtn.title = "Close";
    closeBtn.innerHTML =
      '<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1 1L9 9M9 1L1 9" stroke="currentColor" stroke-width="1.1"/></svg>';
    closeBtn.addEventListener("click", () => sendAction("close"));

    bar.append(minBtn, maxBtn, closeBtn);
    shadow.append(style, bar);
    (document.body || document.documentElement).appendChild(host);
    applyState();
  }}

  if (document.readyState === "loading") {{
    document.addEventListener("DOMContentLoaded", mount, {{ once: true }});
  }} else {{
    mount();
  }}
}})();
"""


def prepare_windows(window: webview.Window) -> None:
    """Install a Win32 frame subclass before the window is shown."""

    def before_show() -> None:
        form = window.native
        hwnd = form.Handle.ToInt64()
        ui_state = {"maximized": bool(_user32.IsZoomed(hwnd))}

        def push_maximized_state() -> None:
            core = getattr(getattr(form, "webview", None), "CoreWebView2", None)
            if core is None:
                return
            payload = json.dumps({"maximized": ui_state["maximized"]})
            # Fire-and-forget on the UI thread; never block WndProc.
            core.ExecuteScriptAsync(f"window.__a13nDesktopWinUpdate?.({payload});")

        @_SUBCLASSPROC
        def proc(h, msg, wparam, lparam, uid, refdata):
            if msg == _WM_NCCALCSIZE and wparam != 0:
                params = ctypes.cast(lparam, ctypes.POINTER(_NCCALCSIZE_PARAMS)).contents
                orig_top = params.rgrc[0].top
                _comctl32.DefSubclassProc(h, msg, wparam, lparam)
                if _user32.IsZoomed(h):
                    _, frame_y, _ = _frame_metrics(h)
                    params.rgrc[0].top = orig_top + frame_y
                else:
                    params.rgrc[0].top = orig_top
                return 0

            if msg == _WM_NCHITTEST:
                hit = _comctl32.DefSubclassProc(h, msg, wparam, lparam)
                if hit != _HTCLIENT:
                    return hit
                x = ctypes.c_short(lparam & 0xFFFF).value
                y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
                rect = wintypes.RECT()
                if not _user32.GetWindowRect(h, ctypes.byref(rect)):
                    return _HTCLIENT
                frame_x, frame_y, scale = _frame_metrics(h)
                zoomed = bool(_user32.IsZoomed(h))
                if not zoomed and y < rect.top + frame_y:
                    if x < rect.left + frame_x * 2:
                        return _HTTOPLEFT
                    if x >= rect.right - frame_x * 2:
                        return _HTTOPRIGHT
                    return _HTTOP
                top = rect.top + (frame_y if zoomed else 0)
                tb_height = round(WINDOWS_TITLEBAR_HEIGHT * scale)
                if top <= y < top + tb_height:
                    return _HTCAPTION
                return _HTCLIENT

            if msg == _WM_SIZE:
                res = _comctl32.DefSubclassProc(h, msg, wparam, lparam)
                zoomed = bool(_user32.IsZoomed(h))
                if ui_state["maximized"] != zoomed:
                    ui_state["maximized"] = zoomed
                    push_maximized_state()
                return res

            if msg == _WM_NCDESTROY:
                _comctl32.RemoveWindowSubclass(h, proc, _SUBCLASS_ID)
                _SUBCLASS_REFS.pop(hwnd, None)
                return _comctl32.DefSubclassProc(h, msg, wparam, lparam)

            return _comctl32.DefSubclassProc(h, msg, wparam, lparam)

        _SUBCLASS_REFS[hwnd] = proc
        _comctl32.SetWindowSubclass(hwnd, proc, _SUBCLASS_ID, 0)
        _user32.SetWindowPos(
            hwnd,
            0,
            0,
            0,
            0,
            0,
            _SWP_FRAMECHANGED
            | _SWP_NOMOVE
            | _SWP_NOSIZE
            | _SWP_NOZORDER
            | _SWP_NOACTIVATE,
        )

    window.events.before_show += before_show


def open_windows_workbench(
    window: webview.Window, url: str, preload_host_script: str
) -> None:
    """Enable WebView2 non-client regions, inject desktop metadata + caption controls, and load HUI."""
    # pywebview starts its first navigation inside WebView2 initialization.
    # Start on a blank document so registration completes before HUI runs.
    if not window.events.loaded.wait(30):
        raise TimeoutError("WebView2 did not finish initialization.")
    from System import Func, Object

    view = window.native.webview
    script = preload_host_script + "\n" + _overlay_script(url)

    def configure():
        view.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
        return view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(script)

    task = view.Invoke(Func[Object](configure))
    # This worker can wait while the WinForms UI thread processes the registration.
    task.GetAwaiter().GetResult()
    window.load_url(url)
