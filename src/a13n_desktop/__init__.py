"""HUI discovers this metadata without importing the desktop GUI."""

from importlib.metadata import version

from a13n_harness_ui.app_plugin_types import AppPluginDefinition, FrontendAssets

definition = AppPluginDefinition(
    app_id="a13n-desktop",
    name="a13n Desktop",
    version=version("a13n-desktop"),
    frontend=FrontendAssets(package="a13n_desktop", directory="static", entry="index.js"),
)
