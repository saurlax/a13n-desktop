"""Open the a13n Desktop workbench."""

import argparse
import os
import sys
from pathlib import Path

from platformdirs import user_cache_path, user_data_path

from . import definition


def _launch_macos() -> None:
    # macOS uses the executable name for both Launch Services and the process list.
    if Path(sys.orig_argv[0]).name == definition.name:
        return
    python = Path(sys.executable).resolve()
    stat = python.stat()
    directory = user_cache_path("a13n-desktop") / f"{stat.st_dev}-{stat.st_ino}"
    directory.mkdir(parents=True, exist_ok=True)
    launcher = directory / definition.name
    try:
        launcher.hardlink_to(python)
    except FileExistsError:
        if not launcher.samefile(python):
            raise
    # Preserve the venv for imports and for the separate HUI child.
    env = {**os.environ, "__PYVENV_LAUNCHER__": sys.executable}
    os.execve(launcher, [str(launcher), *sys.orig_argv[1:]], env)


def run(profile: Path, *, on_start=None) -> None:
    from .qt_browser import run as run_qt

    run_qt(profile, on_start=on_start)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", type=Path, default=user_data_path("a13n-desktop") / "hui"
    )
    args = parser.parse_args()
    if sys.platform == "darwin":
        _launch_macos()
    run(args.profile.resolve())
