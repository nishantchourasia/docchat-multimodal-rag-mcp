"""Recursive character splitter (chunk_size=800, overlap=150) — no LangChain dependency.

Splits on the most meaningful boundary available (paragraph > line > sentence > word),
including the Hindi danda '।', then greedily merges pieces into overlapping chunks.
"""
from __future__ import annotations

import re

from ..core.config import CHUNK_OVERLAP, CHUNK_SIZE

SEPARATORS = ["\n\n", "\n", "। ", ". ", "? ", "! ", "; ", ", ", " ", ""]


def clean_text(text: str) -> str:
    text = text.replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"-\n(?=[a-z])", "", text)           # de-hyphenate PDF line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_recursive(text: str, seps: list[str], size: int) -> list[str]:
    if len(text) <= size:
        return [text]
    for i, sep in enumerate(seps):
        if sep == "":
            return [text[j : j + size] for j in range(0, len(text), size)]
        if sep in text:
            raw = text.split(sep)
            parts = [p + sep for p in raw[:-1]] + [raw[-1]]
            out: list[str] = []
            for p in parts:
                if not p:
                    continue
                out.extend([p] if len(p) <= size else _split_recursive(p, seps[i + 1 :], size))
            return out
    return [text]


def _merge(pieces: list[str], size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    window: list[str] = []
    length = 0
    for piece in pieces:
        if window and length + len(piece) > size:
            chunks.append("".join(window).strip())
            # keep a tail of the window (<= overlap chars) as the start of the next chunk
            while window and (length > overlap or length + len(piece) > size):
                length -= len(window.pop(0))
        window.append(piece)
        length += len(piece)
    if window:
        chunks.append("".join(window).strip())
    return [c for c in chunks if c]


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = clean_text(text)
    if not text:
        return []
    return _merge(_split_recursive(text, SEPARATORS, chunk_size), chunk_size, overlap)
