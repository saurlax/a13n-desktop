"""Compile an Inno Setup installer from the local Windows bundle."""

import argparse
import shutil
import struct
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_windows import ARCHIVE_NAME, NAME, ROOT, icon_resources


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


def stage_bytecode(runtime: Path, destination: Path) -> None:
    cache_tag = subprocess.check_output(
        [runtime / "python.exe", "-IBS", "-c", "import sys; print(sys.implementation.cache_tag)"],
        text=True,
    ).strip()
    with ZipFile(runtime / "Lib" / ARCHIVE_NAME) as archive:
        for member in archive.infolist():
            source = PurePosixPath(member.filename)
            if (
                source.is_absolute()
                or ".." in source.parts
                or source.suffix != ".pyc"
                or any(":" in part or "\\" in part for part in source.parts)
            ):
                raise ValueError(f"Invalid bundled bytecode path: {source}")
            # A pycache_prefix mirrors source directories without __pycache__.
            target = destination.joinpath(*source.parts).with_suffix(f".{cache_tag}.pyc")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))


def build(compiler: Path, dist: Path) -> Path:
    bundle = dist / NAME
    executable = bundle / f"{NAME}.exe"
    runtime = bundle / "runtime"
    packages = runtime / "Lib/site-packages/seed"
    version = next(
        (package.version for package in distributions(name="a13n-desktop", path=[packages])),
        None,
    )
    if not executable.is_file() or version is None or not (runtime / "Lib" / ARCHIVE_NAME).is_file():
        raise SystemExit("Build the portable app with scripts/build_windows.py first.")
    arch, allowed = bundle_architecture(executable)
    filename = f"a13n-desktop-{version}-windows-{arch}-setup"
    with TemporaryDirectory(dir=dist) as temporary:
        stage = Path(temporary)
        icon = stage / "setup.ico"
        write_setup_icon(icon)
        bytecode = stage / "bytecode"
        stage_bytecode(runtime, bytecode)
        cache_config = stage / "a13n_desktop_cache.pth"
        cache_config.write_text(
            'import os, sys; sys.pycache_prefix = sys.pycache_prefix or '
            'os.path.join(os.environ["LOCALAPPDATA"], "a13n-desktop", "a13n-desktop", "Cache", "pycache")\n',
            encoding="utf-8",
        )
        subprocess.run(
            [
                compiler, "/Qp", f"/O{stage}", f"/F{filename}", f"/DAppVersion={version}",
                f"/DAppArchitecture={allowed}", f"/DBundleDir={bundle}", f"/DSetupIcon={icon}",
                f"/DCacheConfig={cache_config}", f"/DBytecodeDir={bytecode}",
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
