"""Phase 1 — Multimodal ingestion & retrieval pipeline.

    PDF  -> PyMuPDF text per page  -> chunks ---------------------\
         -> embedded/vector images -> gpt-4o-mini Vision summary --+-> embeddings -> ChromaDB
    URL  -> trafilatura/BS4 text   -> chunks ---------------------/
    Text -> chunks ------------------------------------------------/

    search(query) -> cross-lingual expansion (hi/hinglish -> en + variants)
                  -> multi-query vector search -> Reciprocal-Rank-Fusion -> top-k with citations
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from pathlib import Path

from ..core.config import CHAT_MODEL, IMAGE_DIR, QUERY_EXPANSION, TOP_K, UPLOAD_DIR, VISION_CONCURRENCY
from ..core.llm import describe_image, embed_texts, get_openai, token_limit
from ..core.security import to_relative, validate_session_id
from ..ingestion.chunker import split_text
from ..ingestion.pdf_loader import load_pdf
from ..ingestion.web_loader import fetch_url
from . import vector_store

log = logging.getLogger("pipeline")


def _new_source_id() -> str:
    return uuid.uuid4().hex[:10]


def _base_meta(source_id: str, name: str, stype: str, **extra) -> dict:
    meta = {
        "source_id": source_id,
        "source_name": name[:200],
        "source_type": stype,
        "page_number": -1,
        "chunk_type": "text",
        "image_path": "",
        "file_path": "",
        "url": "",
        "added_at": int(time.time()),
    }
    meta.update(extra)
    return meta


async def _index(session_id: str, source_id: str, texts: list[str], metas: list[dict]) -> int:
    if not texts:
        return 0
    for i, m in enumerate(metas):
        m["chunk_index"] = i
    embeddings = await embed_texts(texts)
    ids = [f"{source_id}:{i}" for i in range(len(texts))]
    return await asyncio.to_thread(vector_store.add_chunks, session_id, ids, texts, embeddings, metas)


# --------------------------------------------------------------------------- PDF
async def ingest_pdf(session_id: str, file_path: str | Path, source_name: str | None = None) -> dict:
    validate_session_id(session_id)
    pdf_path = Path(file_path).resolve()
    source_id = _new_source_id()
    name = source_name or pdf_path.name
    image_dir = IMAGE_DIR / session_id

    content = await asyncio.to_thread(load_pdf, pdf_path, image_dir, source_id)
    rel_pdf = to_relative(pdf_path) if str(pdf_path).startswith(str(UPLOAD_DIR)) else ""

    texts: list[str] = []
    metas: list[dict] = []
    for page in content.pages:
        for chunk in split_text(page.text):
            texts.append(chunk)
            metas.append(_base_meta(source_id, name, "pdf", page_number=page.page_number, file_path=rel_pdf))

    # Vision summaries for extracted figures, bounded concurrency
    sem = asyncio.Semaphore(VISION_CONCURRENCY)

    async def summarise(img):
        async with sem:
            try:
                return await describe_image(img.path, context=img.page_context)
            except Exception as exc:  # one bad image must not fail the whole PDF
                log.warning("vision failed for %s: %s", img.path, exc)
                return ""

    summaries = await asyncio.gather(*(summarise(img) for img in content.images))
    n_images = 0
    for img, summary in zip(content.images, summaries):
        if not summary:
            continue
        n_images += 1
        label = "Diagram/figure" if img.kind == "embedded" else "Page graphic (vector diagram/chart)"
        texts.append(f"[{label} on page {img.page_number} of {name}]\n{summary}")
        metas.append(
            _base_meta(
                source_id, name, "pdf",
                page_number=img.page_number, chunk_type="image",
                image_path=to_relative(img.path), file_path=rel_pdf,
            )
        )

    if not texts:
        raise ValueError("No extractable text or images found in this PDF (scanned without OCR?).")
    total = await _index(session_id, source_id, texts, metas)
    return {
        "source_id": source_id,
        "source_name": name,
        "source_type": "pdf",
        "pages": content.page_count,
        "text_chunks": total - n_images,
        "image_chunks": n_images,
    }


# --------------------------------------------------------------------------- URL
async def ingest_url(session_id: str, url: str) -> dict:
    validate_session_id(session_id)
    web = await fetch_url(url)

    if web.kind == "pdf":  # URL pointed at a PDF -> reuse the PDF pipeline
        dest_dir = UPLOAD_DIR / session_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{uuid.uuid4().hex[:8]}_{Path(web.title).name or 'document.pdf'}"
        dest.write_bytes(web.pdf_bytes)
        result = await ingest_pdf(session_id, dest, web.title)
        result["url"] = web.url
        return result

    source_id = _new_source_id()
    chunks = split_text(web.text)
    metas = [_base_meta(source_id, web.title, "url", url=web.url) for _ in chunks]
    total = await _index(session_id, source_id, chunks, metas)
    return {
        "source_id": source_id,
        "source_name": web.title,
        "source_type": "url",
        "url": web.url,
        "text_chunks": total,
        "image_chunks": 0,
        "characters": len(web.text),
    }


# --------------------------------------------------------------------------- Raw text
async def ingest_text(session_id: str, text: str, title: str | None = None) -> dict:
    validate_session_id(session_id)
    if not text.strip():
        raise ValueError("Text is empty.")
    source_id = _new_source_id()
    name = (title or text.strip().splitlines()[0])[:80] or "Pasted text"
    chunks = split_text(text)
    metas = [_base_meta(source_id, name, "text") for _ in chunks]
    total = await _index(session_id, source_id, chunks, metas)
    return {"source_id": source_id, "source_name": name, "source_type": "text", "text_chunks": total, "image_chunks": 0}


# --------------------------------------------------------------------------- Cross-lingual search
EXPANSION_PROMPT = """You rewrite search queries for a retrieval system whose documents are mostly in ENGLISH.
The user query may be in English, Hindi (Devanagari) or Hinglish (Hindi in Latin script mixed with English).

Return JSON with:
  "language": one of "en", "hi", "hinglish", "other"
  "english": a faithful English translation of the query (same as the query if already English).
             Keep technical terms, acronyms, names, numbers and code exactly.
  "variants": 2 short alternative English search queries (synonyms / key phrases) that would match relevant passages.
Only output JSON."""


async def expand_query(query: str) -> dict:
    if not QUERY_EXPANSION:
        return {"language": "unknown", "english": query, "variants": []}
    try:
        resp = await get_openai().chat.completions.create(
            model=CHAT_MODEL,
            temperature=0,
            **token_limit(250),
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": EXPANSION_PROMPT}, {"role": "user", "content": query}],
        )
        raw = (resp.choices[0].message.content or "{}").strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)  # some models fence JSON
        data = json.loads(raw)
        return {
            "language": str(data.get("language", "unknown")),
            "english": str(data.get("english") or query),
            "variants": [str(v) for v in (data.get("variants") or [])][:3],
        }
    except Exception as exc:
        log.warning("query expansion failed: %s", exc)
        return {"language": "unknown", "english": query, "variants": []}


async def search(session_id: str, query: str, top_k: int = TOP_K) -> dict:
    validate_session_id(session_id)
    top_k = max(1, min(int(top_k), 15))
    if await asyncio.to_thread(vector_store.count, session_id) == 0:
        return {"query": query, "results": [], "note": "The knowledge base is empty. Ask the user to add a PDF, URL or text."}

    exp = await expand_query(query)
    queries: list[str] = []
    for q in [query, exp["english"], *exp["variants"]]:
        q = q.strip()
        if q and q.lower() not in {x.lower() for x in queries}:
            queries.append(q)

    embeddings = await embed_texts(queries)
    ranked_lists = await asyncio.to_thread(vector_store.query, session_id, embeddings, top_k * 2)

    # Reciprocal Rank Fusion across the original + translated + expanded queries
    fused: dict[str, dict] = {}
    for ranked in ranked_lists:
        for rank, hit in enumerate(ranked):
            entry = fused.setdefault(hit["id"], {**hit, "rrf": 0.0, "best_distance": hit["distance"]})
            entry["rrf"] += 1.0 / (60 + rank)
            entry["best_distance"] = min(entry["best_distance"], hit["distance"])

    top = sorted(fused.values(), key=lambda h: h["rrf"], reverse=True)[:top_k]
    results = []
    for h in top:
        m = h["metadata"]
        results.append(
            {
                "chunk_id": h["id"],
                "source_id": m.get("source_id"),
                "source_name": m.get("source_name"),
                "source_type": m.get("source_type"),
                "page_number": m.get("page_number", -1),
                "chunk_type": m.get("chunk_type", "text"),
                "image_path": m.get("image_path", ""),
                "file_path": m.get("file_path", ""),
                "url": m.get("url", ""),
                "score": round(1 - h["best_distance"], 4),
                "text": h["text"],
            }
        )
    return {
        "query": query,
        "detected_language": exp["language"],
        "expanded_queries": queries,
        "results": results,
    }
