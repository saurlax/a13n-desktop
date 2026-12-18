"""Compile an Inno Setup installer from the local Windows bundle."""

import argparse
import shutil
import struct
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory
from build_windows import NAME, ROOT, icon_resources

CACHE_SUBDIR = r"a13n-desktop\a13n-desktop\Cache\pycache"


def bundle_architecture(executable: Path) -> tuple[str, str]:
    with executable.open("rb") as binary:
        binary.seek(0x3C)
        pe_offset, = struct.unpack("<I", binary.read(4))
        binary.seek(pe_offset)
        signature, machine = struct.unpack("<4sH", binary.read(6))
    architectures = {0x8664: ("x64", "x64compatible"), 0xAA64: ("arm64", "arm64")}
    if signature != b"PE\0\0" or machine not in architectures:
        raise ValueError(f"Unsupported Windows executable: {executable}")
    return architectures[machine]


def write_setup_icon(path: Path) -> None:
    *images, (_, _, directory) = icon_resources()
    entries = bytearray(directory[:6])
    offset = 6 + 16 * len(images)
    for index, (_, _, data) in enumerate(images):
        entry = 6 + 14 * index
        entries += directory[entry:entry + 12] + struct.pack("<I", offset)
        offset += len(data)
    path.write_bytes(entries + b"".join(data for _, _, data in images))


def build(compiler: Path, dist: Path) -> Path:
    bundle = dist / NAME
    executable = bundle / f"{NAME}.exe"
    runtime = bundle / "runtime"
    packages = runtime / "Lib/site-packages/seed"
    version = next(
        (package.version for package in distributions(name="a13n-desktop", path=[packages])),
        None,
    )
    if not executable.is_file() or version is None:
        raise SystemExit("Build the portable app with scripts/build_windows.py first.")
    arch, allowed = bundle_architecture(executable)
    filename = f"a13n-desktop-{version}-windows-{arch}-setup"
    with TemporaryDirectory(dir=dist) as temporary:
        stage = Path(temporary)
        icon = stage / "setup.ico"
        write_setup_icon(icon)
        cache_config = stage / "a13n_desktop_cache.pth"
        cache_config.write_text(
            'import os, sys; sys.pycache_prefix = sys.pycache_prefix or '
            f'os.path.join(os.environ["LOCALAPPDATA"], {CACHE_SUBDIR!r})\n',
            encoding="utf-8",
        )
        subprocess.run(
            [
                compiler, "/Qp", f"/O{stage}", f"/F{filename}", f"/DAppVersion={version}",
                f"/DAppArchitecture={allowed}", f"/DBundleDir={bundle}", f"/DSetupIcon={icon}",
                f"/DCacheConfig={cache_config}", f"/DCacheSubdir={CACHE_SUBDIR}",
                ROOT / "scripts/windows_installer.iss",
            ],
            check=True,
        )
        return (stage / f"{filename}.exe").replace(dist / f"{filename}.exe")


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Build the installer on Windows.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", type=Path, help="Path to the Inno Setup command-line compiler")
    args = parser.parse_args()
    compiler = args.iscc or shutil.which("ISCC.exe")
    if compiler is None:
        parser.error("Install Inno Setup and put ISCC.exe on PATH or pass --iscc.")
    print(build(Path(compiler).resolve(strict=True), ROOT / "dist"))


if __name__ == "__main__":
    main()
