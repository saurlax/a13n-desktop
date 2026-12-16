"""Run with uv run --locked --with PySide6==6.12.1 prototypes/qt_browser.py."""

import argparse
import sys
from pathlib import Path

from platformdirs import user_data_path
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QLineEdit, QSplitter, QVBoxLayout, QWidget

from a13n_desktop.runtime import serve


def create_window(url: str, browser_profile: QWebEngineProfile) -> QSplitter:
    window = QSplitter()
    window.setWindowTitle("a13n Desktop · Qt WebEngine")
    window.resize(1440, 880)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

    # Qt's default profile is off the record. Keep HUI out of the browser profile.
    workbench = QWebEngineView()
    window.addWidget(workbench)
    workbench.load(QUrl(url))

    panel = QWidget()
    layout = QVBoxLayout(panel)
    address = QLineEdit()
    address.setPlaceholderText("Enter an HTTP or HTTPS URL")
    browser = QWebEngineView(browser_profile, panel)
    layout.addWidget(address)
    layout.addWidget(browser)
    window.addWidget(panel)
    window.setSizes([840, 600])

    def navigate():
        target = QUrl.fromUserInput(address.text().strip())
        if target.scheme() in ("http", "https") and target.host():
            browser.load(target)
        else:
            address.selectAll()

    address.returnPressed.connect(navigate)
    browser.urlChanged.connect(lambda target: address.setText(target.toDisplayString()))
    return window


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--profile", type=Path, default=user_data_path("a13n-desktop") / "qt-preview"
    )
    root = parser.parse_args().profile.resolve()
    app = QApplication([sys.argv[0]])
    with serve(root) as (url, child):
        profile = QWebEngineProfile("browser")
        profile.setPersistentStoragePath(str(root / "browser" / "storage"))
        profile.setCachePath(str(root / "browser" / "cache"))
        window = create_window(url, profile)

        def check_server():
            if child.poll() is not None:
                window.close()

        monitor = QTimer(window)
        monitor.timeout.connect(check_server)
        monitor.start(500)
        window.show()
        result = app.exec()
        del profile  # Flush Chromium storage before releasing the Desktop profile lock.
        if child.poll() is not None:
            raise SystemExit(f"HUI exited unexpectedly ({child.returncode}).")
        return result


if __name__ == "__main__":
    sys.exit(main())
