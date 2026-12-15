"""Open the authenticated workbench in the operating system's WebView."""

import argparse
import sys
from pathlib import Path
from threading import Event, Lock, Thread
from urllib.parse import urlsplit

import webview
from platformdirs import user_data_path

from .runtime import serve
from .titlebar import (
    mac_titlebar_double_click,
    open_windows_workbench,
    perform_window_action,
    prepare_mac,
    prepare_windows,
    set_window_on_top,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", type=Path, default=user_data_path("a13n-desktop") / "hui"
    )
    args = parser.parse_args()
    run(args.profile.resolve())


def run(profile: Path, *, on_start=None) -> None:
    with serve(profile) as (url, child):
        origin = urlsplit(url)
        window = webview.create_window(
            "a13n Desktop",
            None if sys.platform == "win32" else url,
            width=1280,
            height=840,
            frameless=sys.platform == "darwin",
            easy_drag=False,
        )
        if sys.platform == "darwin":
            prepare_mac(window, url)
        elif sys.platform == "win32":
            prepare_windows(window)

        # pywebview's exposed functions require dynamic JS evaluation, blocked by HUI's CSP.
        request_lock = Lock()

        def handle_window_request(event, key, value):
            if event != "change":
                return
            is_pin = key == "pinRequest" and isinstance(value, str)
            is_mac_dblclick = (
                sys.platform == "darwin"
                and key == "titlebarDoubleClick"
                and isinstance(value, str)
            )
            is_win_action = (
                sys.platform == "win32"
                and key == "windowAction"
                and isinstance(value, dict)
                and isinstance(value.get("action"), str)
            )
            if not (is_pin or is_mac_dblclick or is_win_action):
                return
            with request_lock:
                current = urlsplit(str(window.get_current_url() or ""))
                if (current.scheme, current.netloc) != (origin.scheme, origin.netloc):
                    return
                if is_mac_dblclick:
                    mac_titlebar_double_click(window)
                    return
                if is_win_action:
                    perform_window_action(window, value["action"])
                    return
                pinned = not window.on_top
                set_window_on_top(window, pinned)
                window.state.pinResult = {"id": value, "pinned": pinned}

        window.state += handle_window_request
        closed = Event()
        window.events.closed += closed.set

        def monitor() -> None:
            child.wait()
            if not closed.is_set():
                window.destroy()

        Thread(target=monitor, daemon=True).start()
        startup_errors = []

        def start():
            if sys.platform == "win32":
                try:
                    open_windows_workbench(window, url)
                except Exception as error:  # noqa: BLE001 - re-raised on the main thread
                    # webview.start runs this callback on a worker thread.
                    startup_errors.append(error)
                    window.destroy()
                    return
            if on_start:
                on_start(window)

        webview.start(start)
        if startup_errors:
            raise startup_errors[0]
        if child.poll() is not None:
            raise SystemExit(f"HUI exited unexpectedly ({child.returncode}).")
