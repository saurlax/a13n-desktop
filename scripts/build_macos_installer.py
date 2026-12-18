"""Build a per-user macOS installer with a precompiled CPython cache."""

import platform
import plistlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from build_macos import NAME, ROOT, build, cache_path


def stage_scripts(app: Path, scripts: Path, version: str) -> None:
    # Compile with the interpreter that will consume these files. Strip the
    # staging path from tracebacks and validate source hashes after upgrades.
    scripts.mkdir()
    contents = app / "Contents"
    cache = scripts.parent / "cache"
    subprocess.run([
        contents / "MacOS" / NAME, "-IBS", "-X", f"pycache_prefix={cache}",
        "-m", "compileall", "-q", "-f", "-s", contents, "--invalidation-mode", "checked-hash",
        contents / "lib",
    ], check=True)
    (cache / contents.relative_to("/") / "lib").rename(scripts / "bytecode")

    # CPython mirrors the absolute source path below pycache_prefix. The
    # installing user's home is only known when Installer runs this script.
    postinstall = scripts / "postinstall"
    postinstall.write_text(
        '#!/bin/sh\n'
        'set -eu\n'
        'test "$(id -u)" != 0\n'
        f'cache="$HOME/{cache_path(version)}"\n'
        f'lib="$HOME/Applications/{app.name}/Contents/lib"\n'
        'ditto "$(dirname "$0")/bytecode" "$cache$lib"\n'
    )
    postinstall.chmod(0o755)


def build_installer(stage: Path) -> Path:
    payload = stage / "payload"
    payload.mkdir()
    app = build(stage)
    app = app.rename(payload / app.name)
    subprocess.run([app / "Contents/MacOS" / NAME, "-IB", "-X", "desktop_env=seed", "-c",
                    "from a13n_desktop import definition, qt_browser"], check=True)
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    version = info["CFBundleVersion"]
    scripts = stage / "scripts"
    stage_scripts(app, scripts, version)

    # Never follow a matching bundle identifier to a portable copy elsewhere.
    components = stage / "components.plist"
    components.write_bytes(plistlib.dumps([{
        "RootRelativeBundlePath": app.name,
        "BundleIsRelocatable": False,
        "BundleIsVersionChecked": True,
        "BundleHasStrictIdentifier": True,
        "BundleOverwriteAction": "upgrade",
    }]))
    component = stage / "desktop.pkg"
    subprocess.run([
        "pkgbuild", "--root", payload, "--component-plist", components,
        "--install-location", "/Applications", "--scripts", scripts,
        "--identifier", info["CFBundleIdentifier"], "--version", version, component,
    ], check=True)

    distribution = stage / "distribution.xml"
    subprocess.run(["productbuild", "--synthesize", "--package", component, distribution], check=True)
    tree = ElementTree.parse(distribution)
    root = tree.getroot()
    ElementTree.SubElement(root, "title").text = NAME
    ElementTree.SubElement(root, "domains", enable_currentUserHome="true",
                           enable_localSystem="false", enable_anywhere="false")
    arch = platform.machine()
    root.find("options").set("hostArchitectures", arch)
    tree.write(distribution, encoding="utf-8", xml_declaration=True)
    output = stage / f"a13n-desktop-{version}-macos-{arch}.pkg"
    subprocess.run([
        "productbuild", "--distribution", distribution, "--package-path", stage, output,
    ], check=True)
    return output


if __name__ == "__main__":
    if sys.platform != "darwin":
        raise SystemExit("Build the macOS installer on macOS.")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dist) as tmp:
        package = build_installer(Path(tmp))
        print(package.replace(dist / package.name))
