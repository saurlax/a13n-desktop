"""Manage a loopback HUI child using the launcher's Python environment."""

import os
import secrets
import socket
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread

from filelock import FileLock, Timeout


@contextmanager
def serve(profile: Path, browser: socket.socket) -> Iterator[tuple[str, subprocess.Popen[str], Event]]:
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = FileLock(profile / "desktop.lock")
    try:
        lock.acquire(timeout=0)
    except Timeout:
        raise SystemExit("This desktop profile is already in use.") from None
    try:
        config = profile / "a13n-harness-ui.yaml"
        # Older Desktop builds seeded an empty mapping. Preserve user settings.
        if not config.exists() or config.read_bytes() in (b"{}\n", b"{}\r\n"):
            config.write_text("browser:\n  mode: disabled\n", encoding="utf-8")
        port = 49152 + secrets.randbelow(16384)
        key = secrets.token_hex(32)
        windows = sys.platform == "win32"
        command = [sys.executable]
        if "_desktop_runtime" in sys.modules:
            command.extend(["-I", "-X", "utf8", "-X", f"desktop_env={sys.modules['_desktop_runtime'].generation}"])
        if sys.pycache_prefix:
            command.extend(["-X", f"pycache_prefix={sys.pycache_prefix}"])
        command.extend([
            "-m", "a13n_desktop.runtime" if windows else "a13n_harness_ui",
            "--config", str(config), "--data-root", str(profile / "data"),
            "--no-update-check", "webui", "--host", "127.0.0.1", "--port", str(port),
        ])
        browser_env = {} if windows else {"A13N_QT_BROWSER_FD": str(browser.fileno())}
        with subprocess.Popen(
            command,
            pass_fds=() if windows else (browser.fileno(),),
            env={
                **os.environ,
                **browser_env,
                "A13N_HARNESS_UI_API_KEY": key,
                "COLUMNS": "200",
                # Match the pipe reader even on Windows with a legacy code page.
                "PYTHONIOENCODING": "utf-8",
            },
            stdin=subprocess.PIPE if windows else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
        ) as child:
            started = Event()

            def read_output() -> None:
                assert child.stdout is not None
                for line in child.stdout:
                    print(line.rstrip().replace(key, "[redacted]"), file=sys.stderr)
                    # The CLI prints its URL before the server binds its port.
                    if "WebUI ready." in line:
                        started.set()

            reader = Thread(target=read_output, daemon=True)
            reader.start()
            try:
                if windows:
                    # Winsock duplicates a socket for a specific child PID.
                    with child.stdin:
                        child.stdin.buffer.write(browser.share(child.pid))
                yield f"http://127.0.0.1:{port}/#api_key={key}", child, started
            finally:
                if child.poll() is None:
                    child.terminate()
                child.wait()
                reader.join()
    finally:
        lock.release()


if __name__ == "__main__":
    # Restore the private socket before HUI loads the desktop plugin on Windows.
    with socket.fromshare(sys.stdin.buffer.read()) as browser:
        os.environ["A13N_QT_BROWSER_FD"] = str(browser.detach())
    from a13n_harness_ui.cli import main

    main()
