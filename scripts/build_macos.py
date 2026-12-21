"""Build a local macOS app with uv's relocatable CPython distribution."""

import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from bundle_runtime import bundle_runtime

ROOT = Path(__file__).resolve().parents[1]
NAME = "a13n Desktop"


def cache_path(version: str) -> str:
    return f"Library/Caches/com.github.saurlax.a13n-desktop/pycache/{version}"


def build_icon(iconset: Path, resources: Path) -> None:
    svg = QSvgRenderer(str(ROOT / "src/a13n_desktop/app-icon.svg"))
    if not svg.isValid():
        raise ValueError("Invalid application icon")
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            pixels = size * scale
            image = QImage(pixels, pixels, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            with QPainter(image) as painter:
                svg.render(painter)
            path = iconset / f"icon_{size}x{size}{suffix}.png"
            if not image.save(str(path)):
                raise OSError(f"Cannot write {path}")
    subprocess.run(["iconutil", "-c", "icns", "-o", resources / "AppIcon.icns", iconset], check=True)


def trim_qt(pyside: Path) -> None:
    # QtWebEngineWidgets imports QtPrintSupport even though our code doesn't.
    bindings = {
        "QtCore", "QtGui", "QtNetwork", "QtPrintSupport", "QtSvg", "QtWebChannel",
        "QtWebEngineCore", "QtWebEngineWidgets", "QtWidgets",
    }
    for item in pyside.iterdir():
        if item.name in {"Qt", "support"} or item.suffix in {".py", ".dylib"}:
            continue
        if item.suffix == ".so" and item.name.split(".")[0] in bindings:
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()

    qt = pyside / "Qt"
    for directory in ("libexec", "metatypes", "qml"):
        shutil.rmtree(qt / directory)
    # Plugins load at runtime and are not visible in the Mach-O link graph.
    for plugin in (qt / "plugins").iterdir():
        if plugin.name not in {
            "iconengines", "imageformats", "networkinformation", "platforms",
            "position", "styles", "tls",
        }:
            shutil.rmtree(plugin)

    lib = qt / "lib"
    pending = [*pyside.glob("*.so"), *pyside.glob("*.dylib"), *qt.glob("plugins/*/*.dylib")]
    frameworks = set()
    while pending:
        links = subprocess.check_output(["otool", "-L", *pending], text=True)
        required = set(re.findall(r"@rpath/(Qt\w+)\.framework/", links)) - frameworks
        frameworks.update(required)
        pending = [lib / f"{name}.framework/Versions/A/{name}" for name in required]
    for framework in lib.glob("*.framework"):
        if framework.stem not in frameworks:
            shutil.rmtree(framework)
    # The FFmpeg libraries belong to the unused Qt Multimedia backend.
    for prefix in ("libavcodec", "libavformat", "libavutil", "libswresample", "libswscale"):
        for dylib in lib.glob(f"{prefix}.*.dylib"):
            dylib.unlink()

    # The wheel duplicates the framework's Resources directory at both paths.
    engine = lib / "QtWebEngineCore.framework"
    shutil.rmtree(engine / "Resources")
    (engine / "Resources").symlink_to("Versions/A/Resources")


def thin_binaries(lib: Path) -> None:
    arch = platform.machine()
    for path in lib.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix not in {".so", ".dylib"} and not os.access(path, os.X_OK):
            continue
        with path.open("rb") as binary:
            if binary.read(4) != b"\xca\xfe\xba\xbe":  # Universal Mach-O
                continue
        # Replace the staged file without modifying uv's shared cache.
        output = path.with_name(path.name + ".thin")
        subprocess.run(["lipo", path, "-thin", arch, "-output", output], check=True)
        output.replace(path)


def build(stage: Path) -> Path:
    app = stage / f"{NAME}.app"
    contents = app / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"
    macos.mkdir(parents=True)
    resources.mkdir()
    build_icon(stage / "AppIcon.iconset", resources)

    # HUI runs via sys.executable -m, so ship a working interpreter alongside Qt.
    python = Path(sys.executable).resolve()
    env = stage / "env"
    build_env = os.environ.copy()
    build_env.pop("VIRTUAL_ENV", None)
    build_env["UV_PROJECT_ENVIRONMENT"] = str(env)
    subprocess.run(
        [
            "uv", "sync", "--quiet", "--locked", "--no-dev", "--no-editable",
            "--reinstall-package", "a13n-desktop", "--python", python,
        ],
        cwd=ROOT, env=build_env, check=True,
    )
    shutil.copy2(python, macos / NAME)
    lib = contents / "lib"
    stdlib = f"python{sys.version_info.major}.{sys.version_info.minor}"
    # uv's macOS interpreter embeds CPython. The Qt app doesn't ship Tk or pip.
    base_lib = Path(sys.base_prefix) / "lib"
    shutil.copytree(
        base_lib / stdlib, lib / stdlib, symlinks=True,
        ignore=shutil.ignore_patterns(
            "site-packages", "__pycache__", "idlelib", "ensurepip", "tkinter", "_tkinter.*.so",
        ),
    )
    if "libpython" in subprocess.check_output(["otool", "-L", python], text=True):
        shutil.copy2(base_lib / f"lib{stdlib}.dylib", lib)
    packages = lib / stdlib / "site-packages"
    (env / "lib" / stdlib / "site-packages").rename(packages)
    shutil.rmtree(packages / "PyObjCTest")
    trim_qt(packages / "PySide6")
    version = bundle_runtime(packages)
    # Apple's version fields are numeric. Keep the PEP 440 version for updates and caches.
    release = re.match(r"\d+(?:\.\d+){0,2}", version)[0]
    short_version = release + ".0" * (2 - release.count("."))
    build_number = subprocess.check_output(["git", "rev-list", "--count", "HEAD"], cwd=ROOT, text=True).strip()
    (contents / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundlePackageType": "APPL",
        "CFBundleIdentifier": "com.github.saurlax.a13n-desktop",
        "CFBundleName": NAME,
        "CFBundleDisplayName": NAME,
        "CFBundleExecutable": "launch",
        "CFBundleIconFile": "AppIcon.icns",
        "CFBundleShortVersionString": short_version,
        "CFBundleVersion": build_number,
        "A13nDesktopVersion": version,
    }))

    thin_binaries(lib)
    launcher = macos / "launch"
    launcher.write_text(
        '#!/bin/sh\n'
        'export PYTHONNOUSERSITE=1\n'
        f'cache="$HOME/{cache_path(version)}"\n'
        f'exec "$(dirname "$0")/{NAME}" -I -X "pycache_prefix=$cache" -c "from a13n_desktop.cli import main; main()" "$@"\n'
    )
    launcher.chmod(0o755)
    subprocess.run(["codesign", "--force", "--sign", "-", app], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    return app


if __name__ == "__main__":
    if sys.platform != "darwin":
        raise SystemExit("Build on macOS with uv run --managed-python --python 3.13")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dist) as tmp:
        app = build(Path(tmp))
        output = dist / app.name
        if output.exists():
            shutil.rmtree(output)
        app.rename(output)
        print(output)
