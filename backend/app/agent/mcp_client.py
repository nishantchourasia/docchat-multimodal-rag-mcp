"""MCP client: FastAPI spawns the MCP server over stdio once at startup and keeps the session open.
Tool schemas are discovered dynamically via `list_tools` and converted to OpenAI function tools."""
from __future__ import annotations

import copy
import json
import logging
import os
import sys
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ..core.config import BASE_DIR

log = logging.getLogger("mcp-client")

HIDDEN_ARGS = {"session_id"}  # injected server-side, never chosen by the LLM


class MCPToolError(RuntimeError):
    pass


class MCPToolClient:
    def __init__(self) -> None:
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.tools: dict[str, Any] = {}

    async def start(self) -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_server.server"],
            cwd=str(BASE_DIR),
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()
        listed = await self.session.list_tools()
        self.tools = {t.name: t for t in listed.tools}
        log.info("MCP connected, tools: %s", ", ".join(self.tools))

    async def stop(self) -> None:
        if self._stack:
            await self._stack.aclose()

    def openai_tools(self, allow: set[str]) -> list[dict]:
        """Translate MCP tool definitions -> OpenAI function-calling schema (minus hidden args)."""
        out = []
        for name, tool in self.tools.items():
            if name not in allow:
                continue
            # mcp 1.x: tool.inputSchema  |  mcp 2.x: tool.input_schema
            raw = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
            schema = copy.deepcopy(raw or {"type": "object", "properties": {}})
            for arg in HIDDEN_ARGS:
                schema.get("properties", {}).pop(arg, None)
                if arg in schema.get("required", []):
                    schema["required"].remove(arg)
            out.append(
                {
                    "type": "function",
                    "function": {"name": name, "description": tool.description or "", "parameters": schema},
                }
            )
        return out

    async def call(self, name: str, arguments: dict) -> dict:
        if not self.session:
            raise MCPToolError("MCP session not started")
        result = await self.session.call_tool(name, arguments)
        text = "".join(getattr(c, "text", "") for c in result.content)
        if getattr(result, "is_error", False) or getattr(result, "isError", False):  # v2 | v1
            raise MCPToolError(text or f"Tool {name} failed")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}
        if isinstance(data, dict) and "error" in data:
            raise MCPToolError(data["error"])
        return data
