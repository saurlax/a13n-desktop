"""Qt workbench and persistent local browser."""

import json
import socket
import sys
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from PySide6.QtCore import QEvent, QFile, QObject, QProcess, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalSocket, QTcpSocket
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QStackedLayout, QWidget

from .app_icon import load_app_icon
from .runtime import serve

if sys.platform == "darwin":
    import AppKit
    import objc
elif sys.platform == "win32":
    from ctypes import WinDLL, byref, c_short
    from ctypes.wintypes import HWND, MSG, POINT, RECT

    user32 = WinDLL("user32")


class WindowsWorkbench(QWidget):
    WM_NCHITTEST = 0x0084
    HTCLIENT = 1
    SM_CYCAPTION = 4
    SM_CXSIZEFRAME = 32
    SM_CXPADDEDBORDER = 92

    def nativeEvent(self, event_type, message):
        if event_type != b"windows_generic_MSG" or not self.isVisible() or self.isFullScreen():
            return super().nativeEvent(event_type, message)
        event = MSG.from_address(int(message))
        if event.message != self.WM_NCHITTEST:
            return super().nativeEvent(event_type, message)

        hwnd = HWND(event.hWnd)
        dpi = user32.GetDpiForWindow(hwnd)
        border = user32.GetSystemMetricsForDpi(self.SM_CXSIZEFRAME, dpi) + user32.GetSystemMetricsForDpi(
            self.SM_CXPADDEDBORDER, dpi
        )
        caption_height = border + user32.GetSystemMetricsForDpi(self.SM_CYCAPTION, dpi)
        # Qt sizes each of the three caption buttons at 1.5 title bar heights.
        button_area = 3 * (caption_height * 3 // 2)
        resize_border = 0 if self.isMaximized() else border
        cursor = POINT(c_short(event.lParam).value, c_short(event.lParam >> 16).value)
        bounds = RECT()
        user32.ScreenToClient(hwnd, byref(cursor))
        user32.GetClientRect(hwnd, byref(bounds))
        if resize_border <= cursor.y < caption_height and resize_border <= cursor.x < bounds.right - button_area:
            # Skip Qt's extra presses during hit testing in the page-owned caption area.
            return True, self.HTCLIENT
        return super().nativeEvent(event_type, message)


class WorkbenchPage(QWebEnginePage):
    """Keep the Desktop channel on the authenticated workbench origin."""

    def __init__(self, url, parent):
        super().__init__(parent)
        self.server = urlsplit(url)

    def acceptNavigationRequest(self, url, kind, main_frame):
        if not main_frame:
            return True
        return (url.scheme(), url.authority()) == (self.server.scheme, self.server.netloc)


class Titlebar(QObject):
    """Let Qt draw the Windows caption buttons above the workbench."""

    def __init__(self, window, page):
        super().__init__(window)
        self.window = window
        self.page = page
        self.splash_press = None

    def attach(self, splash):
        self.window.installEventFilter(self)
        self.sync()
        splash.installEventFilter(self)

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.window:
            if kind == QEvent.Type.WindowStateChange:
                self.sync()
            return False

        # The splash receives Qt mouse events before the web workbench is visible.
        left_button = Qt.MouseButton.LeftButton
        if kind == QEvent.Type.MouseMove and self.splash_press is not None:
            distance = (event.globalPosition() - self.splash_press).manhattanLength()
            if event.buttons() & left_button and distance >= QApplication.startDragDistance():
                self.splash_press = None
                self.drag()
                return True
        elif kind == QEvent.Type.MouseButtonRelease and event.button() == left_button:
            self.splash_press = None
        elif (
            kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)
            and event.button() == left_button
        ):
            point = event.position()
            left = self.metadata["insetLeft"]
            right = obj.width() - self.metadata["insetRight"]
            if left <= point.x() < right and 0 <= point.y() < self.metadata["height"]:
                if kind == QEvent.Type.MouseButtonDblClick:
                    self.splash_press = None
                    self.doubleClick()
                else:
                    self.splash_press = event.globalPosition()
                return True
        return False

    def metrics(self):
        # Qt sizes each of the three caption buttons at 1.5 title bar heights.
        top = self.window.windowHandle().safeAreaMargins().top()
        return "standalone", max(38, top), 0, max(138, round(top * 4.5))

    def sync(self):
        layout, height, left, right = self.metrics()
        self.metadata = dict(layout=layout, height=height, insetLeft=left, insetRight=right)
        self.page.runJavaScript(f"""
            if (window.a13nDesktop) {{
                Object.assign(window.a13nDesktop.titlebar, {json.dumps(self.metadata)});
                const style = document.documentElement.style;
                style.setProperty("--desktop-titlebar-height", "{height}px");
                style.setProperty("--desktop-titlebar-inset-left", "{left}px");
                style.setProperty("--desktop-titlebar-inset-right", "{right}px");
            }}
        """)

    @Slot()
    def drag(self):
        if not self.window.isFullScreen() and QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            self.window.windowHandle().startSystemMove()

    @Slot()
    def doubleClick(self):
        if not self.window.isFullScreen():
            if self.window.isMaximized():
                self.window.showNormal()
            else:
                self.window.showMaximized()


class MacTitlebar(Titlebar):
    def __init__(self, window, page):
        super().__init__(window, page)
        self.toolbar = AppKit.NSToolbar.alloc().initWithIdentifier_("Desktop")
        self.toolbar.setShowsBaselineSeparator_(False)
        page.loadFinished.connect(self.sync)

    def native_window(self):
        return objc.objc_object(c_void_p=int(self.window.winId())).window()

    def metrics(self):
        native = self.native_window()
        native.setTitleVisibility_(AppKit.NSWindowTitleHidden)
        native.setTitlebarAppearsTransparent_(True)
        if native.toolbar() != self.toolbar:
            native.setToolbarStyle_(AppKit.NSWindowToolbarStyleUnifiedCompact)
            native.setToolbar_(self.toolbar)
        fullscreen = self.window.isFullScreen()
        self.toolbar.setVisible_(not fullscreen)
        if fullscreen:
            self.inset = 0
        else:
            # Match the native button center and mirror its outer margin after zoom.
            close = native.standardWindowButton_(AppKit.NSWindowCloseButton)
            zoom = native.standardWindowButton_(AppKit.NSWindowZoomButton)
            first = close.convertRect_toView_(close.bounds(), None)
            last = zoom.convertRect_toView_(zoom.bounds(), None)
            self.height = 2 * (native.frame().size.height - AppKit.NSMidY(first))
            self.inset = AppKit.NSMaxX(last) + AppKit.NSMinX(first)
        return "integrated", self.height, self.inset, 0

    @Slot()
    def drag(self):
        if not self.window.isFullScreen() and AppKit.NSEvent.pressedMouseButtons() & 1:
            self.window.windowHandle().startSystemMove()

    @Slot()
    def doubleClick(self):
        if self.window.isFullScreen():
            return
        native = self.native_window()
        action = AppKit.NSUserDefaults.standardUserDefaults().stringForKey_("AppleActionOnDoubleClick")
        if action == "Minimize":
            native.performMiniaturize_(None)
        elif action != "None":
            native.performZoom_(None)


class BrowserBridge(QObject):
    changed = Signal(str, "QVariantMap")
    newTab = Signal(str, str)

    def __init__(self, profile, workbench):
        super().__init__(workbench)
        self.profile = profile
        self.workbench = workbench
        self.tabs = {}
        self.current = None
        self.thread = ""
        workbench.loadStarted.connect(self.reset)

    @property
    def browser(self):
        return self.tabs.get(self.current)

    def reset(self):
        for key in list(self.tabs):
            self.release(key)

    @Slot(str)
    def release(self, key):
        browser = self.tabs.pop(key, None)
        if browser is not None:
            if self.current == key:
                self.current = None
                self.thread = ""
            browser.hide()
            browser.deleteLater()

    def create_tab(self, key):
        browser = QWebEngineView(self.profile, self.workbench.window())
        browser.hide()
        self.tabs[key] = browser

        def update():
            if self.browser is browser:
                self.publish(key)

        def open_window(request):
            if self.browser is browser and browser.isVisible() and request.isUserInitiated():
                target = str(uuid4())
                request.openIn(self.create_tab(target).page())
                self.newTab.emit(key, target)

        browser.page().newWindowRequested.connect(open_window)
        browser.titleChanged.connect(update)
        browser.urlChanged.connect(update)
        browser.loadStarted.connect(update)
        browser.loadFinished.connect(update)
        for action in (QWebEnginePage.Back, QWebEnginePage.Forward):
            browser.pageAction(action).changed.connect(update)
        return browser

    @Slot(str)
    def activate(self, key):
        if self.current != key:
            if self.browser is not None:
                self.browser.hide()
            self.thread = ""
            self.current = key
        if key not in self.tabs:
            self.create_tab(key)
        self.publish(key)

    def publish(self, key):
        browser = self.tabs[key]
        history = browser.history()
        self.changed.emit(key, {
            "url": browser.url().toDisplayString(),
            "title": browser.title(),
            "back": history.canGoBack(),
            "forward": history.canGoForward(),
            "loading": browser.page().isLoading(),
        })

    @Slot()
    def updateDesktop(self):
        if "_desktop_runtime" not in sys.modules or getattr(self, "updater", None):
            return
        window = self.workbench.window()
        title = "a13n Desktop"
        self.updater = QProcess(self)
        if QMessageBox.question(
            window, title, "Download and install compatible Desktop and HUI updates from PyPI? "
            "Keep Desktop open until the update finishes.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            self.updater.deleteLater()
            self.updater = None
            return

        def finished(code):
            process = self.updater
            self.updater = None
            process.deleteLater()
            if code:
                message = bytes(process.readAllStandardError()).decode(errors="replace")
                QMessageBox.warning(window, title, message[-1200:] or process.errorString())
            else:
                QMessageBox.information(window, title, bytes(process.readAllStandardOutput()).decode())

        self.updater.finished.connect(finished)
        self.updater.errorOccurred.connect(
            lambda error: finished(1) if error == QProcess.ProcessError.FailedToStart else None
        )
        generation = sys.modules["_desktop_runtime"].generation
        args = ["-I", "-B", "-X", "utf8", "-X", f"desktop_env={generation}"]
        if sys.pycache_prefix:
            args.extend(["-X", f"pycache_prefix={sys.pycache_prefix}"])
        self.updater.start(sys.executable, [*args, "-m", "a13n_desktop.update"])

    @Slot(result=bool)
    def togglePin(self):
        window = self.workbench.window()
        flag = Qt.WindowType.WindowStaysOnTopHint
        if sys.platform == "win32":
            handle = window.windowHandle()
            pinned = not bool(handle.flags() & flag)
            handle.setFlag(flag, pinned)
        else:
            pinned = not bool(window.windowFlags() & flag)
            window.setWindowFlag(flag, pinned)
            window.show()
        window.findChild(Titlebar).sync()
        return pinned

    @Slot(str, str, result=bool)
    def navigate(self, key, address):
        if self.current != key:
            return False
        target = QUrl.fromUserInput(address.strip())
        if target.scheme() not in ("http", "https") or not target.host():
            return False
        self.browser.load(target)
        return True

    @Slot(str, str)
    def command(self, key, action):
        if self.current == key and action in ("back", "forward", "reload", "stop"):
            getattr(self.browser, action)()

    @Slot(str, str, float, float, float, float)
    def position(self, key, thread, left, top, right, bottom):
        if self.current != key:
            return
        self.thread = thread
        if right <= left or bottom <= top:
            self.browser.hide()
            return
        zoom = self.workbench.zoomFactor()
        x, y, r, b = (round(v * zoom) for v in (left, top, right, bottom))
        self.browser.setGeometry(x, y, r - x, b - y)
        if self.browser.isHidden():
            self.browser.show()
            self.browser.raise_()


class BrowserTools(QObject):
    """Serve only the inherited HUI connection. No listener or remote debugging."""

    def __init__(self, peer, bridge):
        super().__init__(bridge)
        self.bridge = bridge
        self.actions = Path(__file__).with_name("page_actions.js").read_text()
        self.pipe = QTcpSocket(self) if peer.family == socket.AF_INET else QLocalSocket(self)
        if not self.pipe.setSocketDescriptor(peer.detach()):
            raise RuntimeError(self.pipe.errorString())
        self.pipe.readyRead.connect(self.receive)

    def receive(self):
        while self.pipe.canReadLine():
            self.dispatch(json.loads(bytes(self.pipe.readLine())))

    def dispatch(self, request):
        bridge = self.bridge
        browser = bridge.browser

        def active():
            return (
                browser is not None
                and bridge.browser is browser
                and bridge.thread
                and bridge.thread == request["thread"]
                and browser.isVisible()
                and not browser.window().isMinimized()
            )

        def reply(result):
            if not active():
                result = "Open Local browser in the active chat to use this tool."
            response = {"id": request["id"], "result": result}
            self.pipe.write(json.dumps(response).encode() + b"\n")

        if not active() or monotonic() > request["deadline"]:
            reply("The request expired.")
        elif request["action"] == "navigate":
            ok = bridge.navigate(bridge.current, request["value"])
            reply("Navigation started." if ok else "Enter an HTTP or HTTPS URL.")
        elif browser.page().isLoading():
            reply("Page loading. Observe again when ready.")
        elif browser.url().scheme() not in ("http", "https"):
            reply("Navigate to an HTTP or HTTPS page first.")
        else:
            script = f"({self.actions})({json.dumps(request)})"
            browser.page().runJavaScript(script, QWebEngineScript.ApplicationWorld.value, reply)


def create_window(url: str, browser_profile: QWebEngineProfile, peer: socket.socket) -> tuple[QWidget, QWebEngineView]:
    window = WindowsWorkbench() if sys.platform == "win32" else QWidget()
    window.setWindowTitle("a13n Desktop")
    client_area = Qt.WindowType.ExpandedClientAreaHint | Qt.WindowType.NoTitleBarBackgroundHint
    if sys.platform == "win32":
        # QWidget adds WindowTitleHint whenever caption buttons are requested.
        # Set the flags before native creation without that normalization.
        window.overrideWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
            | client_area
        )
    else:
        window.setWindowFlags(window.windowFlags() | client_area)
    window.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
    window.resize(1440, 880)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    layout = QStackedLayout(window)
    layout.setContentsMargins(0, 0, 0, 0)
    splash = QLabel()
    splash.setAlignment(Qt.AlignmentFlag.AlignCenter)
    splash.setPixmap(window.windowIcon().pixmap(96, 96))
    layout.addWidget(splash)
    workbench = QWebEngineView()
    layout.addWidget(workbench)
    page = WorkbenchPage(url, workbench)
    workbench.setPage(page)
    channel = QWebChannel(page)
    bridge = BrowserBridge(browser_profile, workbench)
    BrowserTools(peer, bridge)
    channel.registerObject("browser", bridge)
    titlebar = MacTitlebar(window, page) if sys.platform == "darwin" else Titlebar(window, page)
    channel.registerObject("titlebar", titlebar)
    page.setWebChannel(channel)

    source = QFile(":/qtwebchannel/qwebchannel.js")
    if not source.open(QFile.ReadOnly):
        raise RuntimeError(source.errorString())
    script = QWebEngineScript()
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    window.show()
    titlebar.attach(splash)
    script.setSourceCode(
        bytes(source.readAll()).decode()
        + f"""
        window.a13nDesktop = {{
          packaged: {json.dumps("_desktop_runtime" in sys.modules)},
          platform: {json.dumps(sys.platform)}, titlebar: {json.dumps(titlebar.metadata)},
        }};
        """
        + """
        window.a13nQtBrowser = new Promise(resolve => {
          new QWebChannel(qt.webChannelTransport, ({objects}) => {
            resolve(objects.browser);
            let down;
            document.addEventListener("mousedown", event => {
              down = event.isTrusted && event.button === 0 &&
                event.target.matches("[data-window-drag]") ? event : null;
            }, true);
            document.addEventListener("mousemove", event => {
              if (!down || !event.isTrusted || !(event.buttons & 1)) return;
              if (Math.hypot(event.screenX - down.screenX, event.screenY - down.screenY) < 3) return;
              down = null;
              objects.titlebar.drag();
            }, true);
            document.addEventListener("mouseup", () => { down = null; }, true);
            document.addEventListener("dblclick", event => {
              if (event.isTrusted && event.button === 0 && event.target.matches("[data-window-drag]"))
                objects.titlebar.doubleClick();
            }, true);
          });
        });
        """
    )
    page.scripts().insert(script)
    workbench.loadFinished.connect(lambda ok: layout.setCurrentWidget(workbench))
    return window, workbench


def run(root: Path, *, on_start=None) -> None:
    app = QApplication([sys.argv[0]])
    svg = load_app_icon()
    icon = QPixmap(svg.defaultSize())
    icon.fill(Qt.GlobalColor.transparent)
    with QPainter(icon) as painter:
        svg.render(painter)
    app.setWindowIcon(QIcon(icon))
    peer, child_socket = socket.socketpair(socket.AF_INET if sys.platform == "win32" else socket.AF_UNIX)
    with peer, child_socket, serve(root, child_socket) as (url, child, ready):
        child_socket.close()
        profile = QWebEngineProfile("browser")
        profile.setPersistentStoragePath(str(root / "browser" / "storage"))
        profile.setCachePath(str(root / "browser" / "cache"))
        window, workbench = create_window(url, profile, peer)
        # A fresh Windows installation can spend over a minute importing HUI.
        deadline = monotonic() + (120 if sys.platform == "win32" else 60)
        loading = False
        error = None

        def check_server():
            nonlocal loading, error
            if child.poll() is not None:
                phase = "unexpectedly" if loading else "during startup"
                error = f"HUI exited {phase} ({child.returncode})."
                window.close()
            elif not loading and ready.is_set():
                loading = True
                monitor.setInterval(500)
                workbench.load(QUrl(url))
                if on_start:
                    QTimer.singleShot(0, window, lambda: on_start(window))
            elif not loading and monotonic() >= deadline:
                error = "Timed out waiting for HUI. Check the server log above."
                window.close()

        monitor = QTimer(window)
        monitor.timeout.connect(check_server)
        monitor.start(50)
        result = app.exec()
        del profile  # Flush Chromium storage before releasing the Desktop profile lock.
        if error:
            raise SystemExit(error)
        if result:
            raise SystemExit(result)
