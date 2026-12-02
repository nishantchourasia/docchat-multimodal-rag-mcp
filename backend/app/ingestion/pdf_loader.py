"""PyMuPDF (fitz) extraction: page-by-page text + embedded raster images + rendered vector diagrams."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 (bare `import fitz` prints a warning to stdout,
except ImportError:          # which would corrupt the MCP stdio JSON-RPC stream)
    import fitz

from ..core.config import (
    MAX_IMAGES_PER_PDF,
    MIN_IMAGE_BYTES,
    MIN_IMAGE_SIDE,
    RENDER_VECTOR_DIAGRAMS,
)


@dataclass
class PageText:
    page_number: int  # 1-based
    text: str


@dataclass
class ExtractedImage:
    page_number: int
    path: Path
    width: int
    height: int
    kind: str          # "embedded" | "vector_render"
    page_context: str  # text of the page, helps Vision understand the figure


@dataclass
class PDFContent:
    title: str
    page_count: int
    pages: list[PageText] = field(default_factory=list)
    images: list[ExtractedImage] = field(default_factory=list)


def _save_image(doc: fitz.Document, xref: int, info: dict, out_base: Path) -> Path:
    ext = (info.get("ext") or "png").lower()
    if ext in {"png", "jpg", "jpeg", "webp"}:
        path = out_base.with_suffix(f".{ext}")
        path.write_bytes(info["image"])
        return path
    # jbig2 / jpx / cmyk etc. -> normalise to RGB PNG so Vision can read it
    pix = fitz.Pixmap(doc, xref)
    if pix.n - pix.alpha >= 4:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    path = out_base.with_suffix(".png")
    pix.save(str(path))
    return path


def load_pdf(pdf_path: Path, image_dir: Path, source_id: str) -> PDFContent:
    image_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    content = PDFContent(title=(doc.metadata or {}).get("title") or pdf_path.stem, page_count=doc.page_count)
    seen_xrefs: set[int] = set()

    try:
        for page in doc:
            pno = page.number + 1
            text = page.get_text("text") or ""
            content.pages.append(PageText(pno, text))

            kept_on_page = 0
            for img in page.get_images(full=True):
                if len(content.images) >= MAX_IMAGES_PER_PDF:
                    break
                xref = img[0]
                if xref in seen_xrefs:  # logos repeated on every page
                    continue
                seen_xrefs.add(xref)
                try:
                    info = doc.extract_image(xref)
                except Exception:
                    continue
                if not info:
                    continue
                w, h = info.get("width", 0), info.get("height", 0)
                if min(w, h) < MIN_IMAGE_SIDE or len(info.get("image", b"")) < MIN_IMAGE_BYTES:
                    continue
                if max(w, h) / max(1, min(w, h)) > 8:  # rules / banners
                    continue
                path = _save_image(doc, xref, info, image_dir / f"{source_id}_p{pno}_x{xref}")
                content.images.append(ExtractedImage(pno, path, w, h, "embedded", text))
                kept_on_page += 1

            # Charts drawn with vector graphics have no raster image -> render the page snapshot.
            if (
                RENDER_VECTOR_DIAGRAMS
                and kept_on_page == 0
                and len(content.images) < MAX_IMAGES_PER_PDF
            ):
                try:
                    n_drawings = len(page.get_drawings())
                except Exception:
                    n_drawings = 0
                if n_drawings >= 40:
                    pix = page.get_pixmap(dpi=110)
                    path = image_dir / f"{source_id}_p{pno}_render.png"
                    pix.save(str(path))
                    content.images.append(
                        ExtractedImage(pno, path, pix.width, pix.height, "vector_render", text)
                    )
    finally:
        doc.close()
    return content
