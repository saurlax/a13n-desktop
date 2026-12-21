"""Split the immutable Qt runtime from the offline application snapshot."""

import shutil
from importlib.metadata import distributions
from pathlib import Path


def bundle_runtime(packages: Path) -> str:
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv must be on PATH")
    seed = packages / "seed"
    seed_tmp = packages.rename(packages.with_name("desktop_seed"))
    packages.mkdir()
    seed_tmp.rename(seed)
    for item in seed.iterdir():
        if item.name.lower().startswith(("pyside6", "shiboken6")):
            item.rename(packages / item.name)
    version = next(distributions(name="a13n-desktop", path=[seed])).version
    shutil.copy2(uv, packages / ("uv" + Path(uv).suffix.lower()))
    shutil.copyfile(Path(__file__).with_name("_desktop_runtime.py"), packages / "_desktop_runtime.py")
    (packages / "desktop.pth").write_text(
        f"import _desktop_runtime; _desktop_runtime.activate({version!r})\n", encoding="utf-8",
    )
    return version
