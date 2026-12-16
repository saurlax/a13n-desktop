"""Manage a loopback HUI child using the launcher's Python environment."""

import os
import secrets
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread

from filelock import FileLock, Timeout


@contextmanager
def serve(profile: Path, *, browser_fd: int | None = None) -> Iterator[tuple[str, subprocess.Popen[str]]]:
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = FileLock(profile / "desktop.lock")
    try:
        lock.acquire(timeout=0)
    except Timeout:
        raise SystemExit("This desktop profile is already in use.") from None
    try:
        config = profile / "a13n-harness-ui.yaml"
        if not config.exists():
            config.write_text("{}\n", encoding="utf-8")
        port = 49152 + secrets.randbelow(16384)
        key = secrets.token_hex(32)
        command = [
            sys.executable, "-m", "a13n_harness_ui",
            "--config", str(config), "--data-root", str(profile / "data"),
            "--no-update-check", "webui", "--host", "127.0.0.1", "--port", str(port),
        ]
        browser_env = {} if browser_fd is None else {"A13N_QT_BROWSER_FD": str(browser_fd)}
        with subprocess.Popen(
            command,
            pass_fds=() if browser_fd is None else (browser_fd,),
            env={
                **os.environ,
                **browser_env,
                "A13N_HARNESS_UI_API_KEY": key,
                "COLUMNS": "200",
                # Match the pipe reader even on Windows with a legacy code page.
                "PYTHONIOENCODING": "utf-8",
            },
            stdin=subprocess.DEVNULL,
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
                child.wait()
                started.set()

            reader = Thread(target=read_output, daemon=True)
            reader.start()
            try:
                if not started.wait(60):
                    raise SystemExit("Timed out waiting for HUI. Check the server log above.")
                if child.poll() is not None:
                    raise SystemExit(f"HUI exited during startup ({child.returncode}).")
                yield f"http://127.0.0.1:{port}/#api_key={key}", child
            finally:
                if child.poll() is None:
                    child.terminate()
                reader.join()
    finally:
        lock.release()
