"""Central configuration. Both the FastAPI process and the MCP server process import this,
so they always agree on where data lives."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]  # .../backend
load_dotenv(BASE_DIR / ".env", override=True)  # .env wins over stale shell exports


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Provider: "openai" or "gemini". Gemini is used through its OpenAI-compatible endpoint,
# so the rest of the code (AsyncOpenAI client, tool calling, vision, embeddings) is unchanged.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini" if GEMINI_API_KEY and not OPENAI_API_KEY else "openai").lower()

if LLM_PROVIDER == "gemini":
    API_KEY = GEMINI_API_KEY
    BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    _chat, _embed = "gemini-3.5-flash-lite", "gemini-embedding-001"  # 2.5-flash is closed to new keys
else:
    API_KEY = OPENAI_API_KEY
    BASE_URL = os.getenv("LLM_BASE_URL") or None
    _chat, _embed = "gpt-4o-mini", "text-embedding-3-small"

CHAT_MODEL = os.getenv("CHAT_MODEL", _chat)
VISION_MODEL = os.getenv("VISION_MODEL", CHAT_MODEL)
EMBED_MODEL = os.getenv("EMBED_MODEL", _embed)

DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data")).resolve()
CHROMA_DIR = DATA_DIR / "chroma"
UPLOAD_DIR = DATA_DIR / "uploads"   # user PDFs + chat images:  uploads/<session>/...
IMAGE_DIR = DATA_DIR / "images"     # images extracted from PDFs: images/<session>/...
for _d in (CHROMA_DIR, UPLOAD_DIR, IMAGE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Chunking (characters)
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 800))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", 150))

# PDF image extraction
MAX_IMAGES_PER_PDF = int(os.getenv("MAX_IMAGES_PER_PDF", 40))
MIN_IMAGE_SIDE = int(os.getenv("MIN_IMAGE_SIDE", 120))        # px; skip icons/bullets
MIN_IMAGE_BYTES = int(os.getenv("MIN_IMAGE_BYTES", 1000))
RENDER_VECTOR_DIAGRAMS = _bool("RENDER_VECTOR_DIAGRAMS", True)
VISION_CONCURRENCY = int(os.getenv("VISION_CONCURRENCY", 4))

# Retrieval
TOP_K = int(os.getenv("TOP_K", 6))
QUERY_EXPANSION = _bool("QUERY_EXPANSION", True)

# Agent
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", 4))
MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", 12))

# API
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", 50))
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
ALLOW_PRIVATE_URLS = _bool("ALLOW_PRIVATE_URLS", False)  # SSRF guard for URL ingestion
