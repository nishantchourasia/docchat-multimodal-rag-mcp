"""Fetch a URL and extract clean readable text (trafilatura, BeautifulSoup fallback).
If the URL points at a PDF, the raw bytes are returned so the PDF pipeline can handle it."""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
import trafilatura
from bs4 import BeautifulSoup

from ..core.security import validate_public_url

UA = "Mozilla/5.0 (compatible; DocChatbox/1.0; +https://localhost)"


@dataclass
class WebContent:
    kind: str          # "html" | "pdf"
    url: str
    title: str
    text: str = ""
    pdf_bytes: bytes = b""


async def _check_redirect(request: httpx.Request) -> None:
    # re-validate every hop so a public URL cannot redirect into the internal network
    validate_public_url(str(request.url))


def _bs4_extract(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"]):
        tag.decompose()
    main = soup.find("article") or soup.find("main") or soup.body or soup
    lines = [ln.strip() for ln in main.get_text("\n").splitlines()]
    return title, "\n".join(ln for ln in lines if ln)


async def fetch_url(url: str) -> WebContent:
    url = validate_public_url(url)
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(30.0),
        headers={"User-Agent": UA, "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.8"},
        event_hooks={"request": [_check_redirect]},
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()

    ctype = resp.headers.get("content-type", "").lower()
    if "application/pdf" in ctype or urlparse(str(resp.url)).path.lower().endswith(".pdf"):
        name = urlparse(str(resp.url)).path.rsplit("/", 1)[-1] or "document.pdf"
        return WebContent("pdf", str(resp.url), name, pdf_bytes=resp.content)

    html = resp.text
    text = trafilatura.extract(
        html, url=str(resp.url), include_tables=True, include_comments=False, favor_recall=True
    ) or ""
    meta = trafilatura.extract_metadata(html)
    title = (meta.title if meta and meta.title else "") or ""

    if len(text) < 200:  # trafilatura found little -> fall back to BeautifulSoup
        bs_title, bs_text = _bs4_extract(html)
        if len(bs_text) > len(text):
            text = bs_text
        title = title or bs_title

    if not text.strip():
        raise ValueError("Could not extract readable text from this URL (is it JavaScript-only?).")
    return WebContent("html", str(resp.url), title or urlparse(url).netloc, text=text)
