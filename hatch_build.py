"""Build the macOS process entry point with the system AppKit SDK."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class MacLauncher(BuildHookInterface):
    def initialize(self, version, build_data):
        if sys.platform != "darwin":
            return
        xcrun = ["xcrun", "--sdk", "macosx"]
        sdk = subprocess.check_output([*xcrun, "--show-sdk-version"], text=True).strip()
        if int(sdk.split(".")[0]) < 26:
            raise RuntimeError(f"Select Xcode or Command Line Tools with macOS SDK 26 or newer (found {sdk}).")

        self.output = TemporaryDirectory()
        source = Path(self.root) / "src/a13n_desktop/native/launcher.c"
        binary = Path(self.output.name) / "a13n-desktop"
        subprocess.run([
            *xcrun, "clang", "-mmacosx-version-min=14.0", "-arch", "arm64", "-arch", "x86_64",
            str(source), "-o", str(binary),
        ], check=True)
        build_data["pure_python"] = False
        build_data["tag"] = "py3-none-macosx_14_0_universal2"
        key = "force_include_editable" if version == "editable" else "force_include"
        build_data[key][str(binary)] = "a13n_desktop/native/a13n-desktop"

    def finalize(self, version, build_data, artifact_path):
        if sys.platform == "darwin":
            self.output.cleanup()
