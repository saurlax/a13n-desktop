"""Identify the desktop host before HUI mounts and preserve system window controls."""

import json
from urllib.parse import urlsplit

import webview


def preload_script(url: str, platform: str, titlebar: dict[str, int]) -> str:
    origin = urlsplit(url)
    host = json.dumps({"platform": platform, "titlebar": titlebar})
    return (
        f"if (window === window.top && location.origin === {json.dumps(origin.scheme + '://' + origin.netloc)}) "
        f"window.a13nDesktop = {host};"
    )


def prepare_mac(window: webview.Window, url: str) -> None:
    webview.settings["DRAG_REGION_SELECTOR"] = "[data-window-drag]"
    webview.settings["DRAG_REGION_DIRECT_TARGET_ONLY"] = True

    def before_show():
        import AppKit
        import WebKit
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
        script = preload_script(url, "darwin", {"height": 38, "insetLeft": 84})
        preload = (
            WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
                script, WebKit.WKUserScriptInjectionTimeAtDocumentStart, True
            )
        )
        view.configuration().userContentController().addUserScript_(preload)

    window.events.before_show += before_show


def open_windows_workbench(window: webview.Window, url: str) -> None:
    # pywebview starts its first navigation inside WebView2 initialization.
    # Start on a blank document so registration completes before HUI runs.
    if not window.events.loaded.wait(30):
        raise TimeoutError("WebView2 did not finish initialization.")
    from System import Func, Object

    view = window.native.webview
    # Windows retains the system caption and Snap Layouts outside the web content.
    script = preload_script(url, "win32", {"height": 44})
    task = view.Invoke(
        Func[Object](
            lambda: view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(script)
        )
    )
    # This worker can wait while the WinForms UI thread processes the registration.
    task.GetAwaiter().GetResult()
    window.load_url(url)
