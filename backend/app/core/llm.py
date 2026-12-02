"""Shared OpenAI helpers: async client, batched embeddings, vision description."""
from __future__ import annotations

import base64
import mimetypes
from functools import lru_cache
from pathlib import Path

from openai import AsyncOpenAI

from .config import API_KEY, BASE_URL, EMBED_MODEL, LLM_PROVIDER, VISION_MODEL


@lru_cache(maxsize=1)
def get_openai() -> AsyncOpenAI:
    if not API_KEY:
        raise RuntimeError(f"API key for provider '{LLM_PROVIDER}' is not set. Add it to backend/.env")
    # free-tier keys hit per-minute limits (429); the SDK retries with exponential backoff
    return AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=5)


def token_limit(n: int) -> dict:
    """OpenAI: cap output tokens. Gemini thinking models count hidden reasoning tokens against max_tokens,
    which can yield empty answers, so no cap is sent there."""
    return {} if LLM_PROVIDER == "gemini" else {"max_tokens": n}


async def embed_texts(texts: list[str], batch_size: int = 96) -> list[list[float]]:
    """Embed texts with the configured embedding model, batching to stay under request limits."""
    client = get_openai()
    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = [t[:8000] or " " for t in texts[i : i + batch_size]]
        resp = await client.embeddings.create(model=EMBED_MODEL, input=batch)
        data = resp.data
        if all(d.index is not None for d in data):  # Gemini's compat endpoint leaves index empty
            data = sorted(data, key=lambda d: d.index)
        out.extend(d.embedding for d in data)
    return out


def image_to_data_url(path: str | Path) -> str:
    path = Path(path)
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{b64}"


INDEX_PROMPT = (
    "You are indexing a figure extracted from a document so it can be found by semantic search later.\n"
    "Describe it precisely in English (80-200 words):\n"
    "1) what kind of visual it is (chart, flowchart, architecture diagram, table, photo, equation, screenshot...),\n"
    "2) ALL readable text, labels, axis titles, legend entries and numbers,\n"
    "3) the key relationships, trends, steps or comparisons it conveys.\n"
    "Do not speculate beyond what is visible. No preamble."
)


async def describe_image(
    path: str | Path,
    question: str | None = None,
    context: str = "",
    detail: str = "auto",
    max_tokens: int = 500,
) -> str:
    """gpt-4o-mini Vision. Without `question` -> indexing summary; with -> answer the question."""
    client = get_openai()
    if question:
        prompt = (
            "Inspect this image carefully and answer the question. Read every label, number and "
            "arrow that is relevant. If something is not visible, say so.\n\n"
            f"Question: {question}"
        )
    else:
        prompt = INDEX_PROMPT
    if context:
        prompt += f"\n\nSurrounding text from the same page (for context):\n{context[:1500]}"

    resp = await client.chat.completions.create(
        model=VISION_MODEL,
        temperature=0.1,
        **token_limit(max_tokens),
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_to_data_url(path), "detail": detail}},
                ],
            }
        ],
    )
    return (resp.choices[0].message.content or "").strip()
