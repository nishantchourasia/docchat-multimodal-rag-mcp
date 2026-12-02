"""Phase 3 — FastAPI backend (MCP client + cross-lingual agent + SSE streaming).

Zero-login: the browser generates a random session id (localStorage) and sends it as
`X-Session-Id`. Each session maps to its own ChromaDB collection and upload folder.

Run:  uvicorn app.api.main:app --reload --port 8000   (from backend/)
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..agent.agent import ChatAgent
from ..agent.mcp_client import MCPToolClient, MCPToolError
from ..core.config import API_KEY, CHAT_MODEL, CORS_ORIGINS, EMBED_MODEL, IMAGE_DIR, LLM_PROVIDER, MAX_UPLOAD_MB, UPLOAD_DIR
from ..core.security import resolve_data_path, to_relative, validate_session_id

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")

mcp_client = MCPToolClient()
agent = ChatAgent(mcp_client)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not API_KEY:
        log.warning("No API key for provider %s - set it in backend/.env", LLM_PROVIDER)
    log.info("LLM provider=%s chat=%s embed=%s", LLM_PROVIDER, CHAT_MODEL, EMBED_MODEL)
    await mcp_client.start()
    yield
    await mcp_client.stop()


app = FastAPI(title="DocChat — Multimodal Knowledge Q&A", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------------------------------------------- helpers
def session_dep(x_session_id: str = Header(...)) -> str:
    try:
        return validate_session_id(x_session_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


async def call_tool(name: str, args: dict) -> dict:
    try:
        return await mcp_client.call(name, args)
    except MCPToolError as exc:
        raise HTTPException(422, str(exc)) from exc


def _safe_name(name: str) -> str:
    name = Path(name or "file").name
    return re.sub(r"[^\w.\- ()ऀ-ॿ]", "_", name)[:120] or "file"


async def _save_upload(upload: UploadFile, dest: Path) -> None:
    limit = MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    with dest.open("wb") as fh:
        while chunk := await upload.read(1024 * 1024):
            written += len(chunk)
            if written > limit:
                fh.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File exceeds {MAX_UPLOAD_MB} MB")
            fh.write(chunk)


# ----------------------------------------------------------------------------- schemas
class UrlIn(BaseModel):
    url: str = Field(..., max_length=2048)


class TextIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2_000_000)
    title: str | None = None


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatIn(BaseModel):
    message: str = Field("", max_length=8000)
    language: Literal["auto", "english", "hindi", "hinglish"] = "auto"
    history: list[HistoryItem] = []
    image_paths: list[str] = []


# ----------------------------------------------------------------------------- routes
@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "provider": LLM_PROVIDER,
        "chat_model": CHAT_MODEL,
        "embed_model": EMBED_MODEL,
        "api_key_set": bool(API_KEY),
        "mcp_tools": list(mcp_client.tools),
    }


@app.post("/api/ingest/pdf")
async def ingest_pdf(file: UploadFile = File(...), sid: str = Depends(session_dep)):
    if not (file.filename or "").lower().endswith(".pdf") and file.content_type != "application/pdf":
        raise HTTPException(400, "Please upload a PDF file.")
    dest_dir = UPLOAD_DIR / sid
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex[:8]}_{_safe_name(file.filename)}"
    await _save_upload(file, dest)
    return await call_tool(
        "ingest_pdf_file",
        {"file_path": to_relative(dest), "session_id": sid, "source_name": file.filename or dest.name},
    )


@app.post("/api/ingest/url")
async def ingest_url(body: UrlIn, sid: str = Depends(session_dep)):
    return await call_tool("ingest_url_source", {"url": body.url, "session_id": sid})


@app.post("/api/ingest/text")
async def ingest_text(body: TextIn, sid: str = Depends(session_dep)):
    return await call_tool("ingest_raw_text", {"text": body.text, "title": body.title or "", "session_id": sid})


@app.post("/api/upload/image")
async def upload_image(file: UploadFile = File(...), sid: str = Depends(session_dep)):
    ext = Path(file.filename or "").suffix.lower() or ".png"
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        raise HTTPException(400, "Supported images: png, jpg, webp, gif")
    dest_dir = UPLOAD_DIR / sid
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"chat_{uuid.uuid4().hex[:10]}{ext}"
    await _save_upload(file, dest)
    rel = to_relative(dest)
    return {"image_path": rel, "url": f"/api/files/{rel}"}


@app.get("/api/sources")
async def sources(sid: str = Depends(session_dep)):
    return await call_tool("list_sources", {"session_id": sid})


@app.delete("/api/sources/{source_id}")
async def delete_source(source_id: str, sid: str = Depends(session_dep)):
    return await call_tool("delete_source", {"source_id": source_id, "session_id": sid})


@app.delete("/api/session")
async def clear_session(sid: str = Depends(session_dep)):
    result = await call_tool("clear_session", {"session_id": sid})
    for root in (UPLOAD_DIR, IMAGE_DIR):
        shutil.rmtree(root / sid, ignore_errors=True)
    return result


@app.get("/api/files/{path:path}")
async def files(path: str):
    """Serves extracted diagrams, chat images and uploaded PDFs (for citation previews / page links).
    Paths contain the unguessable session id + random file ids."""
    try:
        p = resolve_data_path(path)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(404, "Not found") from exc
    return FileResponse(p)


@app.post("/api/chat")
async def chat(body: ChatIn, sid: str = Depends(session_dep)):
    if not body.message.strip() and not body.image_paths:
        raise HTTPException(400, "Empty message")

    async def event_stream():
        async for event in agent.run(
            sid,
            body.message,
            [h.model_dump() for h in body.history],
            body.language,
            body.image_paths,
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
