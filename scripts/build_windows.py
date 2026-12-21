"""Build a local Windows app with uv's relocatable CPython distribution."""

import argparse
import os
import py_compile
import shutil
import struct
import subprocess
import sys
from collections.abc import Iterable
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter

from a13n_desktop.app_icon import load_app_icon
from bundle_runtime import bundle_runtime
from windows_bundle_imports import ARCHIVE_NAME

ROOT = Path(__file__).resolve().parents[1]
NAME = "a13n Desktop"
BINDINGS = {
    "QtCore", "QtGui", "QtNetwork", "QtPrintSupport", "QtSvg", "QtWebChannel",
    "QtWebEngineCore", "QtWebEngineWidgets", "QtWidgets",
}
PLUGINS = {
    "iconengines", "imageformats", "networkinformation", "platforminputcontexts",
    "platforms", "position", "styles", "tls",
}


def icon_resources() -> list[tuple[int, int, bytes]]:
    svg = load_app_icon()
    sizes = (16, 24, 32, 48, 64, 128, 256)
    group = struct.pack("<HHH", 0, 1, len(sizes))
    resources = []
    for resource_id, pixels in enumerate(sizes, start=1):
        image = QImage(pixels, pixels, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            svg.render(painter)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer, "PNG"):
            raise OSError("Cannot encode application icon")
        png = bytes(data)
        resources.append((3, resource_id, png))  # RT_ICON
        dimension = pixels % 256  # A zero byte represents 256 pixels.
        group += struct.pack("<BBBBHHIH", dimension, dimension, 0, 0, 1, 32, len(png), resource_id)
    resources.append((14, 1, group))  # RT_GROUP_ICON
    return resources


def update_resources(executable: Path, resources: Iterable[tuple[int, int | str, bytes]]) -> None:
    from ctypes import WinDLL, WinError, c_void_p, c_wchar_p, get_last_error
    from ctypes.wintypes import BOOL, DWORD, HANDLE, WORD

    kernel = WinDLL("kernel32", use_last_error=True)
    begin = kernel.BeginUpdateResourceW
    begin.argtypes = [c_wchar_p, BOOL]
    begin.restype = HANDLE
    update = kernel.UpdateResourceW
    update.argtypes = [HANDLE, c_void_p, c_void_p, WORD, c_void_p, DWORD]
    update.restype = BOOL
    end = kernel.EndUpdateResourceW
    end.argtypes = [HANDLE, BOOL]
    end.restype = BOOL

    handle = begin(str(executable), False)
    if not handle:
        raise WinError(get_last_error())
    try:
        for kind, name, data in resources:
            resource_name = c_wchar_p(name) if isinstance(name, str) else c_void_p(name)
            if not update(handle, kind, resource_name, 0, data, len(data)):
                raise WinError(get_last_error())
    except BaseException:
        end(handle, True)
        raise
    if not end(handle, False):
        raise WinError(get_last_error())


def pe_imports(path: Path) -> set[str]:
    # Resolve the import directory's virtual addresses through the PE section table.
    with path.open("rb") as binary:
        def read_at(offset: int, size: int) -> bytes:
            binary.seek(offset)
            return binary.read(size)

        pe, = struct.unpack("<I", read_at(0x3C, 4))
        section_count, = struct.unpack("<H", read_at(pe + 6, 2))
        optional_size, = struct.unpack("<H", read_at(pe + 20, 2))
        optional = read_at(pe + 24, optional_size)
        directory = 112 if optional[:2] == b"\x0b\x02" else 96
        sections = [
            struct.unpack_from("<III", read_at(pe + 24 + optional_size + 40 * index, 40), 12)
            for index in range(section_count)
        ]

        def offset(rva: int) -> int:
            return next(start + rva - base for base, size, start in sections if base <= rva < base + size)

        names = set()
        for entry, record_size, name_field in ((1, 20, 12), (13, 32, 4)):
            table, length = struct.unpack_from("<II", optional, directory + entry * 8)
            if not table:
                continue
            start = offset(table)
            for index in range(length // record_size):
                record = read_at(start + index * record_size, record_size)
                name, = struct.unpack_from("<I", record, name_field)
                if not name:
                    break
                names.add(read_at(offset(name), 256).split(b"\0", 1)[0].decode("ascii").lower())
        return names


def trim_qt(pyside: Path) -> None:
    for item in pyside.iterdir():
        if item.is_dir() and item.name not in {"plugins", "resources", "support", "translations"}:
            shutil.rmtree(item)
        if item.suffix == ".pyd" and item.stem.split(".")[0] not in BINDINGS:
            item.unlink()
        if item.suffix == ".exe" and item.name != "QtWebEngineProcess.exe":
            item.unlink()
    for plugin in (pyside / "plugins").iterdir():
        if plugin.is_dir() and plugin.name not in PLUGINS:
            shutil.rmtree(plugin)
    for debug_resource in (pyside / "resources").glob("*.debug.*"):
        debug_resource.unlink()

    dlls = {dll.name.lower(): dll for dll in pyside.glob("*.dll")}
    pending = [*pyside.glob("*.pyd"), *pyside.glob("*.exe"), *(pyside / "plugins").rglob("*.dll")]
    required = set()
    while pending:
        linked = (pe_imports(pending.pop()) & dlls.keys()) - required
        required.update(linked)
        pending.extend(dlls[name] for name in linked)
    # Non-Qt DLLs also include dynamically loaded graphics and runtime libraries.
    for name, dll in dlls.items():
        if name.startswith("qt6") and name not in required:
            dll.unlink()


def build_launcher(stage: Path, env: Path, app: Path, icons: list[tuple[int, int, bytes]]) -> None:
    # Install a build-only GUI entry point to get uv's native Windows launcher.
    wheel = stage / "a13n_launcher-0.0.0-py3-none-any.whl"
    info = "a13n_launcher-0.0.0.dist-info"
    files = {
        "METADATA": "Metadata-Version: 2.1\nName: a13n-launcher\nVersion: 0.0.0\n",
        "WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        "entry_points.txt": "[gui_scripts]\na13n-launcher = a13n_desktop.cli:main\n",
    }
    with ZipFile(wheel, "w") as archive:
        for name, content in files.items():
            archive.writestr(f"{info}/{name}", content)
        archive.writestr(f"{info}/RECORD", "".join(f"{info}/{name},,\n" for name in [*files, "RECORD"]))
    subprocess.run(
        ["uv", "pip", "install", "--quiet", "--no-deps", "--python", env / "Scripts/python.exe", wheel],
        check=True,
    )

    launcher = env / "Scripts/a13n-launcher.exe"
    with ZipFile(launcher) as archive:
        script = archive.read("__main__.py")
    executable = app / f"{NAME}.exe"
    shutil.copy2(launcher, executable)
    update_resources(executable, [*icons, (10, "UV_PYTHON_PATH", b"runtime\\pythonw.exe")])
    # Keep the entry point at the end of the PE so Python can import it as a zipapp.
    with ZipFile(executable, "a") as archive:
        if "__main__.py" not in archive.namelist():
            archive.writestr("__main__.py", script)
    shutil.rmtree(env / "Lib/site-packages" / info)


def bundle_bytecode(stage: Path, library: Path, packages: Path) -> None:
    native_modules = {
        extension.with_name(extension.name.split(".", 1)[0] + ".py")
        for extension in library.rglob("*.pyd")
    }
    bytecode = stage / "module.pyc"
    # Keep the source and resource paths usable by packages and plugins.
    # The archive avoids opening thousands of individual files on first launch.
    with ZipFile(library / ARCHIVE_NAME, "w", ZIP_DEFLATED, compresslevel=1) as archive:
        for source in sorted(library.rglob("*.py")):
            relative = source.relative_to(library)
            parent_parts = relative.parts[:-1]
            if (
                source in native_modules
                or not relative.stem.isidentifier()
                or not all(part.isidentifier() or part == "site-packages" for part in parent_parts)
                or {"tests", "__pycache__"}.intersection(parent_parts)
            ):
                continue
            py_compile.compile(
                str(source),
                cfile=str(bytecode),
                dfile=relative.as_posix(),
                doraise=True,
                optimize=0,
                invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
            )
            archive.write(bytecode, relative.with_suffix(".pyc").as_posix())
    shutil.copyfile(Path(__file__).with_name("windows_bundle_imports.py"), packages / "_a13n_bundle_imports.py")
    (packages / "a13n_bundle.pth").write_text(
        "import _a13n_bundle_imports; _a13n_bundle_imports.install(sitedir)\n",
        encoding="utf-8",
    )


def build(stage: Path, *, for_installer: bool = False) -> Path:
    app = stage / NAME
    runtime = app / "runtime"
    runtime.mkdir(parents=True)
    env = stage / "env"
    build_env = os.environ.copy()
    build_env.pop("VIRTUAL_ENV", None)
    build_env["UV_PROJECT_ENVIRONMENT"] = str(env)
    subprocess.run(
        [
            "uv", "sync", "--quiet", "--locked", "--no-dev", "--no-editable",
            "--reinstall-package", "a13n-desktop", "--python", sys.executable,
        ],
        cwd=ROOT, env=build_env, check=True,
    )

    # The bundled interpreter also hosts the HUI child via sys.executable -m.
    base = Path(sys.base_prefix)
    for binary in [base / "python.exe", base / "pythonw.exe", *base.glob("*.dll"), base / "LICENSE.txt"]:
        shutil.copy2(binary, runtime)
    shutil.copytree(
        base / "Lib", runtime / "Lib",
        ignore=shutil.ignore_patterns("site-packages", "__pycache__", "idlelib", "ensurepip", "test", "tkinter"),
    )
    shutil.copytree(base / "DLLs", runtime / "DLLs", ignore=shutil.ignore_patterns("_tkinter.pyd", "tcl*.dll", "tk*.dll"))
    icons = icon_resources()
    build_launcher(stage, env, app, icons)
    update_resources(runtime / "pythonw.exe", icons)
    packages = runtime / "Lib/site-packages"
    (env / "Lib/site-packages").rename(packages)
    trim_qt(packages / "PySide6")
    bundle_runtime(packages)
    if not for_installer:
        bundle_bytecode(stage, runtime / "Lib", packages)
    return app


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Build on Windows with uv run --managed-python --python 3.13")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--for-installer", action="store_true", help="Leave bytecode compilation to Setup")
    args = parser.parse_args()
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dist) as tmp:
        app = build(Path(tmp), for_installer=args.for_installer)
        output = dist / app.name
        if output.exists():
            if output.resolve().parent != dist.resolve():
                raise OSError(f"Cannot replace bundle outside {dist}")
            shutil.rmtree(output)
        app.rename(output)
        print(output)
