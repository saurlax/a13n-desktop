"""HUI discovers this metadata without importing the desktop GUI."""

from importlib.metadata import version

from a13n_harness_ui.app_plugin_types import AppPluginDefinition, FrontendAssets

definition = AppPluginDefinition(
    app_id="a13n-desktop",
    name="a13n Desktop",
    version=version("a13n-desktop"),
    runtime_ref="a13n_desktop.plugin.tools:rules",
    web_ref="a13n_desktop.plugin.backend:backend",
    frontend=FrontendAssets(package="a13n_desktop.plugin", directory="static", entry="index.js"),
)
