"""Loaded by the bundled interpreter before Desktop or HUI imports."""

import os
import platform
import site
import sys
from pathlib import Path
from uuid import UUID

native = Path(__file__).parent
windows = sys.platform == "win32"
uv = native / ("uv.exe" if windows else "uv")
data = Path(os.environ["LOCALAPPDATA"]) if windows else Path.home() / "Library/Application Support"
library = "Lib" if windows else f"lib/python{sys.version_info.major}.{sys.version_info.minor}"
relative = Path(library) / "site-packages"


def selected():
    marker = root / "active"
    return marker.read_text(encoding="ascii") if marker.exists() else "seed"


def activate(version):
    global root, generation, packages, lease
    root = data / "a13n-desktop" / "updates" / f"{version}-{platform.machine()}"
    generation = sys._xoptions.get("desktop_env") or selected()
    packages = native / "seed" if generation == "seed" else root / UUID(generation).hex / relative
    site.addsitedir(str(packages))
    if generation != "seed":
        # Multiple profiles and their HUI children can outlive a later update.
        from filelock import FileLock

        lease = FileLock(root / generation / f"use-{os.getpid()}.lock")
        lease.acquire(timeout=0)
