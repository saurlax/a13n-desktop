"""Prepare a wheel-only update without modifying the running application."""

import os
import re
import shutil
import subprocess
import sys
from importlib.metadata import distributions, version
from importlib.util import cache_from_source
from pathlib import Path
from uuid import uuid4

from filelock import FileLock, Timeout

PROJECTS = ("a13n-desktop", "a13n-harness-ui")


def remove_generation(directory: Path) -> None:
    if sys.pycache_prefix:
        # The mirrored cache is outside the generation's environment.
        cache = Path(cache_from_source(str(directory / "placeholder.py"))).parent
        if cache.is_dir():
            shutil.rmtree(cache)
    shutil.rmtree(directory)


def remove_unused(runtime):
    for directory in runtime.root.iterdir():
        if directory.name == runtime.generation or not re.fullmatch("[0-9a-f]{32}", directory.name):
            continue
        if not directory.is_dir() or directory.is_symlink():
            continue
        try:
            for lease in directory.glob("use-*.lock"):
                with FileLock(lease, timeout=0):
                    pass
        except Timeout:
            continue
        remove_generation(directory)


def prepare(runtime, stage: Path) -> str | None:
    # Ignore developer index overrides and project settings in the working directory.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("UV_")}
    env.pop("VIRTUAL_ENV", None)

    def uv(*args):
        subprocess.run(
            [runtime.uv, "--no-config", "--no-python-downloads", *args],
            env=env, cwd=runtime.root, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )

    uv("venv", "--python", sys.executable, stage)
    packages = stage / runtime.relative
    shutil.copytree(runtime.packages, packages, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))
    # Expose only Qt metadata to uv. The real libraries stay in the native bundle.
    constraints = stage / "native.txt"
    pins = [f"{dist.name}=={dist.version}" for dist in distributions(path=[runtime.native])]
    constraints.write_text("\n".join(pins), encoding="utf-8")
    metadata = list(runtime.native.glob("*.dist-info"))
    for directory in metadata:
        shutil.copytree(directory, packages / directory.name)

    current = {name: version(name) for name in PROJECTS}
    requirements = []
    for name, value in current.items():
        requirements.extend(["--upgrade-package", name, f"{name}>={value}"])
    uv("pip", "install", "--python", stage, "--only-binary", ":all:",
       "--prerelease-package", "a13n-desktop=allow", "-c", constraints.relative_to(runtime.root), *requirements)
    uv("pip", "check", "--python", stage)
    for directory in metadata:
        shutil.rmtree(packages / directory.name)
    target = {name: next(distributions(name=name, path=[packages])).version for name in PROJECTS}
    if current == target:
        return None
    subprocess.run([
        sys.executable, "-I", "-B", "-X", f"desktop_env={stage.name}", "-c",
        "from a13n_desktop import definition, qt_browser; from a13n_desktop.cli import main; "
        "from a13n_desktop.plugin.tools import rules; import a13n_harness_ui",
    ], check=True)
    interpreter = [sys.executable, "-I", "-S"]
    if sys.pycache_prefix:
        interpreter.extend(["-X", f"pycache_prefix={sys.pycache_prefix}"])
    subprocess.run([
        *interpreter, "-m", "compileall", "-q",
        "--invalidation-mode", "timestamp", "-x", r"[\\/](tests|__pycache__)[\\/]", str(packages),
    ], check=True)
    return f"Desktop {target[PROJECTS[0]]}, HUI {target[PROJECTS[1]]}"


def update(runtime) -> str:
    runtime.root.mkdir(parents=True, exist_ok=True)
    with FileLock(runtime.root / "update.lock", timeout=0):
        if runtime.selected() != runtime.generation:
            return "Restart Desktop to use the prepared update."
        remove_unused(runtime)
        stage = runtime.root / uuid4().hex
        try:
            result = prepare(runtime, stage)
            if not result:
                return "Desktop and HUI are up to date for this runtime."
            marker = runtime.root / "next"
            marker.write_text(stage.name, encoding="ascii")
            marker.replace(runtime.root / "active")
            return f"Installed {result}. Restart Desktop to apply."
        finally:
            if stage.exists() and runtime.selected() != stage.name:
                remove_generation(stage)


def main():
    if "_desktop_runtime" not in sys.modules:
        raise SystemExit("For uv tool installations, run uv tool upgrade a13n-desktop.")
    try:
        print(update(sys.modules["_desktop_runtime"]))
    except Timeout:
        raise SystemExit("Another update is in progress.") from None
    except subprocess.CalledProcessError as exc:
        raise SystemExit("Update failed. Check your connection or use the latest installer.") from exc
    except OSError as exc:
        raise SystemExit(f"Update failed: {exc}. Check your connection or use the latest installer.") from exc


if __name__ == "__main__":
    main()
