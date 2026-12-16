"""Attach the local browser only to owner conversations in the Qt launcher."""

import os

from a13n_harness_ui.app_plugin_types import AttachRule, AttachSelector


def rules() -> tuple[AttachRule, ...]:
    if "A13N_QT_BROWSER_FD" not in os.environ:
        return ()

    from .browser import BrowserFactory

    return (
        AttachRule(
            attachment_id="browser",
            factory=BrowserFactory,
            selector=AttachSelector(
                hosts=frozenset({"webui"}),
                ingresses=frozenset({"owner_browser"}),
                purposes=frozenset({"conversation"}),
                roles=frozenset({"ordinary", "coordinator"}),
            ),
        ),
    )
