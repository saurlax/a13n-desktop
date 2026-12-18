"""Open the a13n Desktop workbench."""

import argparse
from pathlib import Path

from platformdirs import user_data_path


def run(profile: Path, *, on_start=None) -> None:
    from .qt_browser import run as run_qt

    run_qt(profile, on_start=on_start)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", type=Path, default=user_data_path("a13n-desktop") / "hui"
    )
    parser.add_argument("--update", action="store_true", help="Update the packaged Desktop and HUI")
    args = parser.parse_args()
    if args.update:
        from .update import main as update

        return update()
    run(args.profile.resolve())
