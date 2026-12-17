"""Load the application artwork for the current platform."""

import sys
from pathlib import Path

from PySide6.QtSvg import QSvgRenderer


def load_app_icon() -> QSvgRenderer:
    svg = QSvgRenderer(str(Path(__file__).with_name("app-icon.svg")))
    if not svg.isValid():
        raise ValueError("Invalid application icon")
    if sys.platform == "win32":
        # Reduce the transparent border for Windows taskbar icon sizes.
        svg.setViewBox(svg.viewBoxF().adjusted(80, 80, -80, -80))
    return svg
