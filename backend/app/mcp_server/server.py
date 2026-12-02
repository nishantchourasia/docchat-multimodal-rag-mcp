"""Phase 2 — MCP server exposing RAG + Vision tools.

Run standalone (e.g. for MCP Inspector / Claude Desktop):
    python -m app.mcp_server.server                       # stdio (default)
    python -m app.mcp_server.server --transport streamable-http --port 8765

The FastAPI backend spawns this module over stdio and acts as the MCP client.
All ChromaDB reads/writes happen in THIS process (single writer -> no DB lock contention).

`session_id` is a parameter on every tool because the app is zero-login: each browser gets an
anonymous id and its own Chroma collection. The FastAPI agent hides this parameter from the LLM
and injects it itself, so the model cannot read another session's data.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError:  # mcp 2.x renamed FastMCP -> MCPServer (same decorator API)
    from mcp.server.mcpserver import MCPServer as FastMCP

from ..core.llm import describe_image
from ..core.security import resolve_data_path, validate_session_id
from ..indexer import pipeline, vector_store

logging.basicConfig(level=logging.INFO, stream=sys.stderr)  # stdout is reserved for JSON-RPC
log = logging.getLogger("mcp-server")

mcp = FastMCP(
    "doc-knowledge",
    instructions=(
        "Multimodal knowledge base over user-supplied PDFs, web pages, pasted text and images. "
        "Use search_knowledge_base before answering document questions and cite sources."
    ),
)


def _ok(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _err(exc: Exception) -> str:
    log.warning("tool error: %s: %s", type(exc).__name__, exc)
    return json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False)


# ----------------------------------------------------------------------------- LLM-facing tools
@mcp.tool()
async def search_knowledge_base(query: str, session_id: str = "default0000", top_k: int = 6) -> str:
    """Semantic search over every indexed PDF page, web article, pasted text and PDF diagram description.
    Works cross-lingually: Hindi / Hinglish queries are translated and expanded to match English documents.
    Returns ranked passages with source_name, page_number, chunk_type ('text' or 'image') and image_path."""
    try:
        return _ok(await pipeline.search(session_id, query, top_k))
    except Exception as exc:
        return _err(exc)


@mcp.tool()
async def ingest_url_source(url: str, session_id: str = "default0000") -> str:
    """Fetch a web article / documentation page (or a direct PDF link), extract the readable text,
    chunk it and add it to the knowledge base so it can be searched immediately."""
    try:
        return _ok({"status": "indexed", **(await pipeline.ingest_url(session_id, url))})
    except Exception as exc:
        return _err(exc)


@mcp.tool()
async def analyze_visual(image_path: str, question: str, session_id: str = "default0000") -> str:
    """Inspect an image in detail with GPT-4o-mini Vision: a user-uploaded image or a diagram extracted
    from a PDF (use the image_path returned by search_knowledge_base). Reads labels, numbers, arrows."""
    try:
        validate_session_id(session_id)
        path = resolve_data_path(image_path, session_id)
        answer = await describe_image(path, question=question, detail="high", max_tokens=900)
        return _ok({"image_path": image_path, "question": question, "analysis": answer})
    except Exception as exc:
        return _err(exc)


# ----------------------------------------------------------------------------- App/admin tools
@mcp.tool()
async def ingest_pdf_file(file_path: str, session_id: str = "default0000", source_name: str = "") -> str:
    """Index an uploaded PDF: page text chunks + Vision descriptions of embedded diagrams/charts."""
    try:
        validate_session_id(session_id)
        path = resolve_data_path(file_path, session_id)
        return _ok({"status": "indexed", **(await pipeline.ingest_pdf(session_id, path, source_name or None))})
    except Exception as exc:
        return _err(exc)


@mcp.tool()
async def ingest_raw_text(text: str, session_id: str = "default0000", title: str = "") -> str:
    """Chunk and index raw pasted text."""
    try:
        return _ok({"status": "indexed", **(await pipeline.ingest_text(session_id, text, title or None))})
    except Exception as exc:
        return _err(exc)


@mcp.tool()
async def list_sources(session_id: str = "default0000") -> str:
    """List all sources indexed in this session's knowledge base."""
    try:
        return _ok({"sources": vector_store.list_sources(session_id)})
    except Exception as exc:
        return _err(exc)


@mcp.tool()
async def delete_source(source_id: str, session_id: str = "default0000") -> str:
    """Remove one source (all of its chunks) from the knowledge base."""
    try:
        vector_store.delete_source(session_id, source_id)
        return _ok({"status": "deleted", "source_id": source_id})
    except Exception as exc:
        return _err(exc)


@mcp.tool()
async def clear_session(session_id: str = "default0000") -> str:
    """Delete this session's entire knowledge base."""
    try:
        vector_store.clear_session(session_id)
        return _ok({"status": "cleared"})
    except Exception as exc:
        return _err(exc)


def main() -> None:
    parser = argparse.ArgumentParser(description="Doc knowledge MCP server")
    parser.add_argument("--transport", choices=["stdio", "sse", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run()
        return
    try:  # mcp 2.x: host/port are run() kwargs
        mcp.run(args.transport, host=args.host, port=args.port)
    except TypeError:  # mcp 1.x: host/port live on settings
        mcp.settings.host, mcp.settings.port = args.host, args.port
        mcp.run(args.transport)


if __name__ == "__main__":
    main()
