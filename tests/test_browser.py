"""Authorization boundaries for the Desktop-only Harness tool."""

import os
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from a13n_harness.environment.models import EnvironmentAction
from a13n_harness_ui.app_plugin_types import AttachTarget

from a13n_desktop.plugin.tools import rules
from a13n_desktop.plugin.tools.browser import desktop_browser


class BrowserAccessTests(IsolatedAsyncioTestCase):
    def test_attachment_is_limited_to_qt_owner_conversations(self):
        with patch.dict(os.environ, clear=True):
            self.assertEqual(rules(), ())
            os.environ["A13N_QT_BROWSER_FD"] = "10"
            rule, = rules()
        target = dict(
            host="webui", ingress="owner_browser", purpose="conversation",
            role="ordinary", thread_id="a", root_thread_id="a",
            source_kind="agent", source_id="local",
        )
        self.assertTrue(rule.selector.matches(AttachTarget(**target)))
        for change in (
            {"ingress": "guest_prompt"}, {"host": "cli"}, {"role": "subagent"},
            {"ingress": "connector"}, {"purpose": "bot"}, {"role": "worker"},
        ):
            self.assertFalse(rule.selector.matches(AttachTarget(**(target | change))))

    async def test_only_interactive_local_execution_reaches_the_browser(self):
        mount = SimpleNamespace(name="thread-files", permission_ceiling=SimpleNamespace())
        environment = SimpleNamespace(snapshot=SimpleNamespace(mounts=[mount]))
        deps = SimpleNamespace(environment=environment, thread_id="a")
        ctx = SimpleNamespace(deps=deps)
        with patch("a13n_desktop.plugin.tools.browser.browser_client") as client:
            send = client.return_value.request = AsyncMock(return_value="ok")
            for provider, shell, unattended in (
                ("local_envd", True, False),
                ("direct_local", False, False),
                ("direct_local", True, True),
            ):
                mount.provider_type = provider
                mount.permission_ceiling.operations = {EnvironmentAction.SHELL_EXEC} if shell else set()
                deps.unattended = unattended
                self.assertIn("Full Control", await desktop_browser(ctx, "observe"))
            send.assert_not_awaited()
            deps.unattended = False
            self.assertEqual(await desktop_browser(ctx, "observe"), "ok")
            send.assert_awaited_once_with("a", "observe", "", "")
