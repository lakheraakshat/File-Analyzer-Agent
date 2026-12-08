from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import pagesizes

UPLOAD_DIR = (Path(__file__).resolve().parent / "uploads").resolve()
VALID_TITLE_STYLES = {"Title", "Heading1", "Heading2", "BodyText", "Normal"}


def _resolve_upload_path(raw_path: str) -> Path:
    """Resolve a path or filename strictly inside UPLOAD_DIR."""
    candidate = Path(raw_path.strip())
    if not candidate.is_absolute():
        candidate = UPLOAD_DIR / candidate.name
    resolved = candidate.resolve()
    if resolved.parent != UPLOAD_DIR:
        raise ValueError("Access denied: file must be inside the uploads folder.")
    return resolved


def _resolve_pagesize(page_size: str) -> tuple[float, float]:
    """Resolve a page size string such as 'A4', 'LETTER', 'LEGAL', or 'A4 landscape'."""
    parts = page_size.strip().upper().replace("-", " ").replace("_", " ").split()
    name = parts[0] if parts else "A4"
    orientation = parts[1] if len(parts) > 1 else ""

    size = getattr(pagesizes, name, None)
    if not isinstance(size, tuple):
        raise ValueError(
            f"Unsupported pageSize '{page_size}'. Use e.g. A4, A3, A5, LETTER, LEGAL, or TABLOID."
        )

    if orientation == "LANDSCAPE":
        return pagesizes.landscape(size)
    if orientation == "PORTRAIT":
        return pagesizes.portrait(size)
    return size


def _resolve_title_style(title_style: str) -> str:
    """Validate a ReportLab stylesheet name for the document title."""
    cleaned = title_style.strip()
    if cleaned in VALID_TITLE_STYLES:
        return cleaned
    return "Title"


def _build_output_filename(file_name: str, ext: str) -> str:
    """Combine base filename and extension without duplicating the extension."""
    clean_ext = ext.strip().lstrip(".").lower()
    base_name = Path(file_name.strip()).name
    if base_name.lower().endswith(f".{clean_ext}"):
        return base_name
    return f"{base_name}.{clean_ext}"


def _escape_pdf_text(text: str) -> str:
    """Escape XML special characters and preserve line breaks for ReportLab Paragraph."""
    return escape(text).replace("\r\n", "\n").replace("\n", "<br/>")
