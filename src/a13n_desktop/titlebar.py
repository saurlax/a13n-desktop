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
