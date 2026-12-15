"""Open the authenticated workbench in the operating system's WebView."""

import argparse
from pathlib import Path
from threading import Event, Lock, Thread
from urllib.parse import urlsplit

import webview
from platformdirs import user_data_path

from .runtime import serve


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=user_data_path("a13n-desktop") / "hui")
    args = parser.parse_args()
    run(args.profile.resolve())


def run(profile: Path, *, on_start=None) -> None:
    with serve(profile) as (url, child):
        origin = urlsplit(url)
        window = webview.create_window("a13n Desktop", url, width=1280, height=840)

        # pywebview's exposed functions require dynamic JS evaluation, blocked by HUI's CSP.
        pin_lock = Lock()

        def handle_pin(event, key, value):
            if event != "change" or key != "pinRequest" or not isinstance(value, str):
                return
            with pin_lock:
                current = urlsplit(window.get_current_url() or "")
                if (current.scheme, current.netloc) != (origin.scheme, origin.netloc):
                    return
                window.on_top = not window.on_top
                window.state.pinResult = {"id": value, "pinned": window.on_top}

        window.state += handle_pin
        closed = Event()
        window.events.closed += closed.set

        def monitor() -> None:
            child.wait()
            if not closed.is_set():
                window.destroy()

        Thread(target=monitor, daemon=True).start()
        webview.start(on_start, (window,))
        if child.poll() is not None:
            raise SystemExit(f"HUI exited unexpectedly ({child.returncode}).")
