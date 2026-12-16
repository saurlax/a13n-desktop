"""Launch the GUI with the SDK linked into Desktop, keeping the active Python environment."""

import ctypes
import os
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path


def ensure_appkit_sdk() -> None:
    if ctypes.CDLL(None).dyld_get_program_sdk_version() >> 16 >= 26:
        return

    launcher = distribution("a13n-desktop").locate_file("a13n_desktop/native/a13n-desktop")
    library = Path(sysconfig.get_config_var("LIBDIR")) / sysconfig.get_config_var("LDLIBRARY")
    os.execv(launcher, [launcher, library, sys.executable, *sys.orig_argv[1:]])
