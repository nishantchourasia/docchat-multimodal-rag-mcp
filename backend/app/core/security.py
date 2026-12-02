"""Input validation: session ids, file paths inside DATA_DIR, and URL (SSRF) checks."""
from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

from .config import ALLOW_PRIVATE_URLS, DATA_DIR

_SESSION_RE = re.compile(r"^[A-Za-z0-9]{8,48}$")
_ALLOWED_ROOTS = {"uploads", "images"}


def validate_session_id(session_id: str) -> str:
    if not session_id or not _SESSION_RE.match(session_id):
        raise ValueError("Invalid session id (expected 8-48 alphanumeric characters).")
    return session_id


def to_relative(path: Path) -> str:
    """Store paths relative to DATA_DIR (portable, and safe to show to the LLM/UI)."""
    return path.resolve().relative_to(DATA_DIR).as_posix()


def resolve_data_path(path_str: str, session_id: str | None = None) -> Path:
    """Resolve a user/LLM-supplied path and ensure it stays inside DATA_DIR/{uploads,images}/<session>/."""
    p = Path(path_str)
    p = (p if p.is_absolute() else DATA_DIR / p).resolve()
    try:
        parts = p.relative_to(DATA_DIR).parts
    except ValueError as exc:
        raise ValueError("Path is outside the data directory.") from exc
    if len(parts) < 3 or parts[0] not in _ALLOWED_ROOTS:
        raise ValueError("Path is not an uploaded or extracted file.")
    if session_id is not None and parts[1] != session_id:
        raise ValueError("File belongs to a different session.")
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {path_str}")
    return p


def _is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def validate_public_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only http(s) URLs are supported.")
    if not ALLOW_PRIVATE_URLS and not _is_public_host(parsed.hostname):
        raise ValueError("URL resolves to a private/internal address; refusing to fetch.")
    return url.strip()
