"""ChromaDB wrapper. One collection per anonymous browser session (zero-login isolation).

Chunk metadata schema (Chroma metadata values cannot be None):
    source_id    str   short id of the ingested source
    source_name  str   file name / page title
    source_type  str   pdf | url | text
    page_number  int   1-based page for PDFs, -1 otherwise
    chunk_type   str   text | image
    image_path   str   path relative to DATA_DIR ("" for text chunks)
    file_path    str   uploaded PDF path relative to DATA_DIR ("" otherwise)
    url          str   original URL ("" otherwise)
    chunk_index  int
"""
from __future__ import annotations

import hashlib
import threading
from collections import defaultdict
from functools import lru_cache

import chromadb
from chromadb.config import Settings

from ..core.config import CHROMA_DIR, EMBED_MODEL
from ..core.security import validate_session_id

_lock = threading.Lock()


@lru_cache(maxsize=1)
def _client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))


# Embedding dimensions differ per model (OpenAI 1536 vs Gemini 3072), so each model gets its own collection.
_MODEL_TAG = hashlib.sha1(EMBED_MODEL.encode()).hexdigest()[:6]


def _name(session_id: str) -> str:
    return f"s_{validate_session_id(session_id)}_{_MODEL_TAG}"


def _collection(session_id: str):
    return _client().get_or_create_collection(name=_name(session_id), metadata={"hnsw:space": "cosine"})


def add_chunks(session_id: str, ids: list[str], texts: list[str], embeddings: list[list[float]], metadatas: list[dict]) -> int:
    if not ids:
        return 0
    col = _collection(session_id)
    with _lock:
        for i in range(0, len(ids), 500):
            col.upsert(
                ids=ids[i : i + 500],
                documents=texts[i : i + 500],
                embeddings=embeddings[i : i + 500],
                metadatas=metadatas[i : i + 500],
            )
    return len(ids)


def count(session_id: str) -> int:
    return _collection(session_id).count()


def query(session_id: str, query_embeddings: list[list[float]], n_results: int) -> list[list[dict]]:
    """Returns, per query embedding, a ranked list of {id, text, metadata, distance}."""
    col = _collection(session_id)
    total = col.count()
    if total == 0:
        return [[] for _ in query_embeddings]
    res = col.query(
        query_embeddings=query_embeddings,
        n_results=min(n_results, total),
        include=["documents", "metadatas", "distances"],
    )
    out = []
    for qi in range(len(query_embeddings)):
        out.append(
            [
                {"id": i, "text": d, "metadata": m, "distance": dist}
                for i, d, m, dist in zip(res["ids"][qi], res["documents"][qi], res["metadatas"][qi], res["distances"][qi])
            ]
        )
    return out


def list_sources(session_id: str) -> list[dict]:
    col = _collection(session_id)
    if col.count() == 0:
        return []
    metas = col.get(include=["metadatas"])["metadatas"]
    agg: dict[str, dict] = {}
    pages: dict[str, set] = defaultdict(set)
    for m in metas:
        sid = m["source_id"]
        s = agg.setdefault(
            sid,
            {
                "source_id": sid,
                "source_name": m.get("source_name", ""),
                "source_type": m.get("source_type", ""),
                "url": m.get("url", ""),
                "file_path": m.get("file_path", ""),
                "text_chunks": 0,
                "image_chunks": 0,
                "added_at": m.get("added_at", 0),
            },
        )
        s["text_chunks" if m.get("chunk_type") == "text" else "image_chunks"] += 1
        if m.get("page_number", -1) > 0:
            pages[sid].add(m["page_number"])
    for sid, s in agg.items():
        s["pages"] = len(pages[sid])
    return sorted(agg.values(), key=lambda s: s["added_at"])


def delete_source(session_id: str, source_id: str) -> None:
    with _lock:
        _collection(session_id).delete(where={"source_id": source_id})


def clear_session(session_id: str) -> None:
    with _lock:
        try:
            _client().delete_collection(_name(session_id))
        except Exception:
            pass
