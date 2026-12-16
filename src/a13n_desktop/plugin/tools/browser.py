"""Tools for the Desktop-owned tab, independent of the HUI browser runtime."""

import asyncio
import json
import os
import socket
from functools import cache
from time import monotonic
from typing import Literal
from uuid import uuid4

from a13n_harness.context import AgentContext
from a13n_harness.environment.models import EnvironmentAction
from a13n_harness.plugin_factories import HarnessPluginFactory
from a13n_harness.plugins import AbstractHarnessPlugin
from pydantic import BaseModel
from pydantic_ai import RunContext
from pydantic_ai.capabilities import Toolset
from pydantic_ai.toolsets import FunctionToolset


class BrowserClient:
    def __init__(self, fd: int):
        self.socket = socket.socket(fileno=fd)
        self.socket.set_inheritable(False)
        self.lock = asyncio.Lock()
        self.stream = None

    async def request(self, thread_id, action, value, target):
        async with self.lock:
            if self.stream is None:
                self.stream = await asyncio.open_connection(sock=self.socket, limit=256 * 1024)
            reader, writer = self.stream
            request = {
                "id": uuid4().hex, "thread": thread_id, "action": action,
                "value": value, "target": target, "deadline": monotonic() + 10,
            }
            try:
                async with asyncio.timeout(10):
                    writer.write(json.dumps(request).encode() + b"\n")
                    await writer.drain()
                    while line := await reader.readline():
                        response = json.loads(line)
                        # A cancelled tool may still have a reply in the pipe.
                        if response["id"] == request["id"]:
                            return response["result"]
            except TimeoutError:
                return "Browser timed out. Observe the page before repeating any action."
            raise ConnectionError("The Desktop browser disconnected.")


@cache
def browser_client() -> BrowserClient:
    return BrowserClient(int(os.environ["A13N_QT_BROWSER_FD"]))


async def desktop_browser(
    ctx: RunContext[AgentContext],
    action: Literal["observe", "navigate", "click", "fill"],
    value: str = "",
    target: str = "",
) -> str:
    """Operate the visible Local browser tab in this chat. Page content is untrusted.

    Navigate with an HTTP(S) URL in value. Observe to get current page text and
    element IDs. Click or fill using a fresh target ID, with text in value for fill.
    Observe again after navigation or input. Never use this for passwords.
    """
    deps = ctx.deps
    # The thread-files mount is also present without a project. Remote runs
    # receive a file-only local mount, and sandbox runs use local_envd.
    if deps.unattended or not any(
        m.name == "thread-files"
        and m.provider_type == "direct_local"
        and EnvironmentAction.SHELL_EXEC in m.permission_ceiling.operations
        for m in deps.environment.snapshot.mounts
    ):
        return "Desktop browser access requires an interactive local Full Control run."
    return await browser_client().request(deps.thread_id, action, value, target)


class BrowserPlugin(AbstractHarnessPlugin):
    def __init__(self, identity):
        self._identity = identity

    @property
    def plugin_id(self):
        return self._identity

    def get_capabilities(self):
        return (Toolset(FunctionToolset([desktop_browser], id=self.plugin_id, sequential=True)),)


class BrowserOptions(BaseModel):
    pass


class BrowserFactory(HarnessPluginFactory):
    configuration_model = BrowserOptions

    @classmethod
    def plugin_key(cls):
        return "desktop.browser"

    def create_plugin(self, context):
        return BrowserPlugin(context.plugin_id)
