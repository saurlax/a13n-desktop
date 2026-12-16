"""Identify the desktop host before HUI mounts and preserve system window controls."""

import json
from urllib.parse import urlsplit

import webview


def preload_script(url: str, platform: str, titlebar: dict[str, int | str]) -> str:
    origin = urlsplit(url)
    host = json.dumps({"platform": platform, "titlebar": titlebar})
    return (
        f"if (window === window.top && location.origin === {json.dumps(origin.scheme + '://' + origin.netloc)}) "
        f"window.a13nDesktop = {host};"
    )


def mac_titlebar_double_click(window: webview.Window) -> None:
    import AppKit
    from PyObjCTools import AppHelper

    def apply():
        native = window.native
        if native.styleMask() & AppKit.NSWindowStyleMaskFullScreen:
            return
        action = AppKit.NSUserDefaults.standardUserDefaults().stringForKey_(
            "AppleActionOnDoubleClick"
        )
        if action == "Minimize":
            native.performMiniaturize_(None)
        elif action != "None":
            native.performZoom_(None)

    AppHelper.callAfter(apply)


def prepare_mac(window: webview.Window, url: str) -> None:
    webview.settings["DRAG_REGION_SELECTOR"] = "[data-window-drag]"
    webview.settings["DRAG_REGION_DIRECT_TARGET_ONLY"] = True

    def before_show():
        import AppKit
        import WebKit
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView

        native = window.native
        for kind in (
            AppKit.NSWindowCloseButton,
            AppKit.NSWindowMiniaturizeButton,
            AppKit.NSWindowZoomButton,
        ):
            native.standardWindowButton_(kind).setHidden_(False)
        toolbar = AppKit.NSToolbar.alloc().initWithIdentifier_("Desktop")
        toolbar.setShowsBaselineSeparator_(False)
        native.setToolbarStyle_(AppKit.NSWindowToolbarStyleUnifiedCompact)
        native.setToolbar_(toolbar)

        # pywebview installs the WKWebView as the content view only after navigation.
        view = BrowserView.instances[window.uid].webview
        inset_left = 84

        def sync_titlebar():
            # AppKit otherwise paints the empty toolbar over the WebView in full screen.
            fullscreen = bool(native.styleMask() & AppKit.NSWindowStyleMaskFullScreen)
            toolbar.setVisible_(not fullscreen)
            inset = 0 if fullscreen else inset_left
            view.evaluateJavaScript_completionHandler_(
                f"""
                if (window.a13nDesktop?.titlebar) {{
                    window.a13nDesktop.titlebar.insetLeft = {inset};
                    document.documentElement.style.setProperty(
                        "--desktop-titlebar-inset-left", "{inset}px"
                    );
                }}
                """,
                None,
            )

        def schedule_sync():
            AppHelper.callAfter(sync_titlebar)

        # On Cocoa these events include entering and leaving a full-screen Space.
        window.events.maximized += schedule_sync
        window.events.restored += schedule_sync
        window.events.loaded += schedule_sync

        script = preload_script(
            url, "darwin", {"layout": "integrated", "height": 38, "insetLeft": inset_left}
        )
        script += """
        if (window.a13nDesktop) {
            document.addEventListener("dblclick", event => {
                if (event.button === 0 && event.target.matches("[data-window-drag]")
                    && window.pywebview?.state) {
                    window.pywebview.state.titlebarDoubleClick = crypto.randomUUID();
                }
            });
        }
        """
        preload = (
            WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
                script, WebKit.WKUserScriptInjectionTimeAtDocumentStart, True
            )
        )
        view.configuration().userContentController().addUserScript_(preload)

    window.events.before_show += before_show


def prepare_windows(window: webview.Window) -> None:
    from .windows_titlebar import prepare_windows as _prepare_windows

    _prepare_windows(window)


def open_windows_workbench(window: webview.Window, url: str) -> None:
    from .windows_titlebar import WINDOWS_TITLEBAR
    from .windows_titlebar import open_windows_workbench as _open_windows_workbench

    _open_windows_workbench(window, url, preload_script(url, "win32", WINDOWS_TITLEBAR))


def set_window_on_top(window: webview.Window, on_top: bool) -> None:
    import sys

    if sys.platform == "win32":
        from .windows_titlebar import set_windows_on_top

        set_windows_on_top(window, on_top)
        return
    window.on_top = on_top


def perform_window_action(window: webview.Window, action: str) -> None:
    import sys

    if sys.platform == "win32":
        from .windows_titlebar import perform_window_action as _perform_window_action

        _perform_window_action(window, action)
