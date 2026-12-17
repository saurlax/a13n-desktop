"""Exercise HUI's authenticated plugin loader and the native pin state on macOS and Windows."""

import json
import sys
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.parse import parse_qs

from a13n_desktop.cli import run


def native_pinned(window):
    if sys.platform == "win32":
        import ctypes

        hwnd = ctypes.c_void_p(int(window.winId()))
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        return bool(style & 0x00000008)  # WS_EX_TOPMOST
    from PySide6.QtCore import Qt

    return bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)


def qt_script(window, script):
    from PySide6.QtCore import QEventLoop, QTimer

    from a13n_desktop.qt_browser import WorkbenchPage

    loop = QEventLoop()
    values = []

    def receive(value):
        values.append(value)
        loop.quit()

    window.findChild(WorkbenchPage).runJavaScript(script, 0, receive)
    QTimer.singleShot(5000, loop, loop.quit)
    loop.exec()
    if not values:
        raise TimeoutError("Qt WebEngine did not respond")
    return values[0]


def check_mac_titlebar(window):
    import AppKit

    from a13n_desktop.qt_browser import Titlebar

    native = window.findChild(Titlebar).native_window()
    assert native.titleVisibility() == AppKit.NSWindowTitleHidden
    center = qt_script(window, """
        parseFloat(getComputedStyle(document.documentElement)
          .getPropertyValue('--desktop-titlebar-height')) / 2
    """)
    inset = qt_script(window, "window.a13nDesktop.titlebar.insetLeft")
    for kind in (AppKit.NSWindowCloseButton, AppKit.NSWindowMiniaturizeButton, AppKit.NSWindowZoomButton):
        button = native.standardWindowButton_(kind)
        rect = button.convertRect_toView_(button.bounds(), None)
        top_center = native.frame().size.height - rect.origin.y - rect.size.height / 2
        assert abs(top_center - center) < 0.5, (top_center, center)
        assert rect.origin.x + rect.size.width < inset


def check_windows_titlebar(window):
    from PySide6.QtCore import Qt

    flags = window.windowHandle().flags()
    buttons = Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint
    assert flags & buttons == buttons
    assert flags & Qt.WindowType.CustomizeWindowHint
    assert not flags & Qt.WindowType.WindowTitleHint


def check_host_browser_disabled(window):
    from a13n_desktop.qt_browser import WorkbenchPage

    server = window.findChild(WorkbenchPage).server
    key = parse_qs(server.fragment)["api_key"][0]
    connection = HTTPConnection(server.netloc, timeout=5)
    try:
        connection.request("GET", "/api/browser", headers={"Authorization": f"Bearer {key}"})
        response = connection.getresponse()
        assert response.status == 200
        state = json.load(response)
        assert state["configuration"]["mode"] == state["status"] == "disabled"
    finally:
        connection.close()


def check_browser_tabs(window):
    from a13n_desktop.qt_browser import BrowserBridge

    bridge = window.findChild(BrowserBridge)
    bridge.activate("first")
    first = bridge.browser
    bridge.position("first", "chat", 10, 10, 210, 110)
    assert first.isVisible()
    bridge.activate("second")
    second = bridge.browser
    assert second is not first and first.isHidden()
    assert second.page().profile() == first.page().profile()
    assert not bridge.thread
    bridge.position("second", "chat", 10, 10, 210, 110)
    # A delayed cleanup from the previous panel must not hide the new page.
    bridge.position("first", "", 0, 0, 0, 0)
    assert second.isVisible() and bridge.thread == "chat"
    bridge.activate("first")
    assert bridge.browser is first and second.isHidden()
    bridge.release("second")
    assert bridge.browser is first and "second" not in bridge.tabs
    bridge.release("first")
    assert bridge.browser is None and not bridge.thread


def check(window):
    try:
        def run_js(script):
            return qt_script(window, script)

        if sys.platform == "win32":
            check_windows_titlebar(window)
        assert "pydantic_ai" not in sys.modules, "The Qt launcher imported the agent runtime"
        assert not window.windowIcon().pixmap(32, 32).isNull()
        wait_for(lambda: run_js("!!window.a13nQtBrowser"))
        assert run_js("window.a13nDesktop?.platform") == sys.platform
        layout = "standalone" if sys.platform == "win32" else "integrated"
        assert run_js("window.a13nDesktop?.titlebar?.layout") == layout
        wait_for(
            lambda: run_js("""
              document.querySelector('[data-harness-region="shell"]')?.dataset.titlebarLayout
            """) == layout
        )
        wait_for(
            lambda: run_js("""
          window.pluginUrl = performance.getEntriesByType("resource").find(({name}) =>
            name.includes("/a13n-desktop/assets/") && name.endsWith("/index.js"))?.name
        """)
        )
        run_js("""
          import(window.pluginUrl).then(({default: app}) => {
            window.hasLocalBrowser = app.workbenchTabs?.some(t => t.id === "browser" && t.singleton === false);
            window.testToggle = app.exports.find(e => e.capability === "window.togglePin").handler;
          })
        """)
        wait_for(lambda: run_js("typeof window.testToggle === 'function'"))
        assert run_js("window.hasLocalBrowser") is True
        check_host_browser_disabled(window)
        check_browser_tabs(window)
        for pinned in (True, False):
            run_js(
                "window.result = null; window.testToggle().then(v => window.result = v)"
            )
            wait_for(
                lambda expected=pinned: (
                    run_js("window.result") is expected
                    and native_pinned(window) is expected
                )
            )
            if sys.platform == "darwin":
                check_mac_titlebar(window)
            elif sys.platform == "win32":
                check_windows_titlebar(window)
        results.append(True)
    finally:
        window.close()


def wait_for(predicate):
    deadline = monotonic() + 15
    while not predicate():
        if monotonic() > deadline:
            raise TimeoutError(
                "Desktop plugin or native window did not reach the expected state"
            )
        sleep(0.1)


results = []
with TemporaryDirectory() as profile:
    root = Path(profile)
    run(root, on_start=check)
if not results:
    raise SystemExit("Window test failed")
print("HUI rendered the desktop titlebar, loaded the plugin and the native window pinned and unpinned.")
