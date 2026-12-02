"""Cross-lingual RAG agent: OpenAI function-calling loop whose tools are MCP tools.

Yields UI events (serialised as SSE by the API):
    {"type": "tool_start", "id", "name", "args"}
    {"type": "tool_end",   "id", "name", "ok", "summary"}
    {"type": "citations",  "items": [...]}
    {"type": "sources_changed"}
    {"type": "token",      "text"}
    {"type": "error",      "message"}
    {"type": "done"}
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator

from ..core.config import CHAT_MODEL, MAX_HISTORY_MESSAGES, MAX_TOOL_ROUNDS
from ..core.llm import get_openai, image_to_data_url
from ..core.security import resolve_data_path
from .mcp_client import MCPToolClient
from .prompts import build_system_prompt

log = logging.getLogger("agent")

LLM_TOOLS = {"search_knowledge_base", "ingest_url_source", "analyze_visual"}


class CitationRegistry:
    """Gives every retrieved chunk a stable number [n] for the whole answer."""

    def __init__(self) -> None:
        self.items: list[dict] = []
        self._by_chunk: dict[str, int] = {}

    def register(self, hit: dict) -> int:
        key = hit.get("chunk_id") or f'{hit.get("source_id")}:{hit.get("text", "")[:50]}'
        if key not in self._by_chunk:
            n = len(self.items) + 1
            self._by_chunk[key] = n
            self.items.append(
                {
                    "id": n,
                    "source_id": hit.get("source_id"),
                    "source_name": hit.get("source_name"),
                    "source_type": hit.get("source_type"),
                    "page_number": hit.get("page_number", -1),
                    "chunk_type": hit.get("chunk_type", "text"),
                    "image_path": hit.get("image_path", ""),
                    "file_path": hit.get("file_path", ""),
                    "url": hit.get("url", ""),
                    "score": hit.get("score"),
                    "snippet": (hit.get("text") or "")[:400],
                }
            )
        return self._by_chunk[key]


def _format_search_for_llm(data: dict, registry: CitationRegistry) -> str:
    results = data.get("results", [])
    if not results:
        return data.get("note") or "No relevant passages found."
    lines = [f"Search queries used: {data.get('expanded_queries')}", ""]
    for hit in results:
        n = registry.register(hit)
        where = f'page {hit["page_number"]}' if hit.get("page_number", -1) > 0 else (hit.get("url") or hit.get("source_type"))
        kind = "IMAGE DESCRIPTION" if hit.get("chunk_type") == "image" else "text"
        extra = f' | image_path: {hit["image_path"]}' if hit.get("image_path") else ""
        lines.append(f'[{n}] "{hit["source_name"]}" · {where} · {kind}{extra}\n{hit["text"]}\n')
    return "\n".join(lines)


def _tool_summary(name: str, data: dict) -> str:
    if name == "search_knowledge_base":
        lang = data.get("detected_language")
        n = len(data.get("results", []))
        return f"{n} passages" + (f" · query lang: {lang}" if lang and lang not in {"en", "unknown"} else "")
    if name == "ingest_url_source":
        return f'indexed "{data.get("source_name", "")}" ({data.get("text_chunks", 0)} chunks)'
    if name == "analyze_visual":
        return "image analysed"
    return "done"


def _friendly_error(exc: Exception) -> str:
    status = getattr(exc, "status_code", None)
    if status == 429:
        return "The AI provider's rate limit was reached (free-tier keys allow only a few requests per minute). Wait a moment and try again."
    if status in (401, 403):
        return "The API key was rejected. Check the key in backend/.env."
    if status in (500, 502, 503, 504):
        return "The AI provider is temporarily unavailable. Please try again shortly."
    return str(exc)


class ChatAgent:
    def __init__(self, mcp: MCPToolClient) -> None:
        self.mcp = mcp

    async def _execute(self, session_id: str, call: dict, registry: CitationRegistry) -> tuple[str, dict]:
        name = call["name"]
        try:
            args = json.loads(call["arguments"] or "{}")
        except json.JSONDecodeError:
            args = {}
        if name not in LLM_TOOLS:
            return f"Unknown tool {name}", {"ok": False, "summary": "unknown tool"}
        args["session_id"] = session_id  # enforced server-side; the LLM never sees/sets it
        try:
            data = await self.mcp.call(name, args)
        except Exception as exc:
            log.warning("tool %s failed: %s", name, exc)
            return f"Tool error: {exc}", {"ok": False, "summary": str(exc)[:160]}

        if name == "search_knowledge_base":
            llm_text = _format_search_for_llm(data, registry)
        else:
            llm_text = json.dumps(data, ensure_ascii=False)
        return llm_text[:14000], {"ok": True, "summary": _tool_summary(name, data), "data": data}

    def _build_messages(self, session_id: str, message: str, history: list[dict], language: str, image_paths: list[str]) -> list[dict]:
        messages: list[dict] = [{"role": "system", "content": build_system_prompt(language)}]
        for h in history[-MAX_HISTORY_MESSAGES:]:
            if h.get("role") in {"user", "assistant"} and h.get("content"):
                messages.append({"role": h["role"], "content": str(h["content"])[:4000]})

        parts: list[dict] = []
        text = message.strip() or "Please describe the attached image(s)."
        valid_paths = []
        for p in image_paths[:4]:
            try:
                abs_path = resolve_data_path(p, session_id)
                parts.append({"type": "image_url", "image_url": {"url": image_to_data_url(abs_path), "detail": "auto"}})
                valid_paths.append(p)
            except Exception as exc:
                log.warning("skipping image %s: %s", p, exc)
        if valid_paths:
            text += "\n\n(Attached image paths for analyze_visual: " + ", ".join(valid_paths) + ")"
        messages.append({"role": "user", "content": [{"type": "text", "text": text}, *parts] if parts else text})
        return messages

    async def run(
        self,
        session_id: str,
        message: str,
        history: list[dict],
        language: str = "auto",
        image_paths: list[str] | None = None,
    ) -> AsyncIterator[dict]:
        client = get_openai()
        messages = self._build_messages(session_id, message, history, language, image_paths or [])
        tools = self.mcp.openai_tools(LLM_TOOLS)
        registry = CitationRegistry()

        try:
            for round_no in range(MAX_TOOL_ROUNDS + 1):
                last_round = round_no == MAX_TOOL_ROUNDS
                stream = await client.chat.completions.create(
                    model=CHAT_MODEL,
                    messages=messages,
                    tools=tools,
                    tool_choice="none" if last_round else "auto",
                    temperature=0.2,
                    stream=True,
                )
                content: list[str] = []
                calls: dict[int, dict] = {}
                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if delta.content:
                        content.append(delta.content)
                        yield {"type": "token", "text": delta.content}
                    for tc in delta.tool_calls or []:
                        idx = tc.index if tc.index is not None else len(calls)
                        slot = calls.setdefault(idx, {"id": "", "name": "", "arguments": "", "extra": {}})
                        # Gemini 3 attaches extra_content.google.thought_signature to each tool call;
                        # it must be echoed back on the next request or the API returns 400.
                        if getattr(tc, "model_extra", None):
                            slot["extra"].update(tc.model_extra)
                        if tc.id:
                            slot["id"] = tc.id
                        if tc.function and tc.function.name:
                            slot["name"] += tc.function.name
                        if tc.function and tc.function.arguments:
                            slot["arguments"] += tc.function.arguments

                if not calls:
                    break  # final answer streamed

                ordered = [calls[i] for i in sorted(calls)]
                for i, c in enumerate(ordered):
                    c["id"] = c["id"] or f"call_{round_no}_{i}"
                messages.append(
                    {
                        "role": "assistant",
                        "content": "".join(content) or None,
                        "tool_calls": [
                            {
                                "id": c["id"],
                                "type": "function",
                                "function": {"name": c["name"], "arguments": c["arguments"] or "{}"},
                                **c["extra"],
                            }
                            for c in ordered
                        ],
                    }
                )
                for c in ordered:
                    try:
                        shown_args = json.loads(c["arguments"] or "{}")
                    except json.JSONDecodeError:
                        shown_args = {}
                    yield {"type": "tool_start", "id": c["id"], "name": c["name"], "args": shown_args}

                results = await asyncio.gather(*(self._execute(session_id, c, registry) for c in ordered))
                for c, (llm_text, info) in zip(ordered, results):
                    messages.append({"role": "tool", "tool_call_id": c["id"], "content": llm_text})
                    yield {"type": "tool_end", "id": c["id"], "name": c["name"], "ok": info["ok"], "summary": info["summary"]}
                    if c["name"] == "ingest_url_source" and info["ok"]:
                        yield {"type": "sources_changed"}
                if registry.items:
                    yield {"type": "citations", "items": registry.items}
        except Exception as exc:
            log.exception("agent failure")
            yield {"type": "error", "message": _friendly_error(exc)}
        yield {"type": "done"}
