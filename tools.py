from __future__ import annotations

from langchain.tools import tool
from pypdf import PdfReader
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from utils import (
    _build_output_filename,
    _escape_pdf_text,
    _resolve_pagesize,
    _resolve_title_style,
    _resolve_upload_path,
)


@tool
def read_file(path: str) -> str:
    """Read and return the text content of a file inside the uploads folder."""
    try:
        target = _resolve_upload_path(path)
    except ValueError as exc:
        return str(exc)

    if not target.is_file():
        return f"File doesn't exist: {target.name}"

    if target.suffix.lower() == ".pdf":
        reader = PdfReader(str(target))
        pages = [
            f"--- Page {idx + 1} ---\n{page.extract_text() or ''}"
            for idx, page in enumerate(reader.pages)
        ]
        text = "\n\n".join(pages).strip()
        return text or "No extractable text found in this PDF."

    return target.read_text(encoding="utf-8", errors="replace")


@tool
def write_file(
    fileName: str,
    ext: str,
    title: str,
    titleStyle: str,
    content: str,
    pageSize: str = "A4",
) -> str:
    """Create a new .pdf, .txt, .md, .csv, or .json file inside the uploads folder."""
    if not fileName.strip() or not title.strip() or not content.strip() or not ext.strip():
        return "FileName, Title, Content and ext are required"

    try:
        target = _resolve_upload_path(_build_output_filename(fileName, ext))
        resolved_pagesize = _resolve_pagesize(pageSize)
    except ValueError as exc:
        return str(exc)

    if target.exists():
        return "file Already exist"

    suffix = target.suffix.lower()
    if suffix == ".pdf":
        styles = getSampleStyleSheet()
        resolved_style = _resolve_title_style(titleStyle)
        story = [
            Paragraph(_escape_pdf_text(title), styles[resolved_style]),
            Spacer(1, 12),
            Paragraph(_escape_pdf_text(content), styles["BodyText"]),
        ]
        doc = SimpleDocTemplate(str(target), pagesize=resolved_pagesize)
        doc.build(story)
        return f"Flag: {target.name} created"

    if suffix in {".txt", ".md", ".csv", ".json"}:
        target.write_text(content, encoding="utf-8", errors="replace")
        return f"Flag: {target.name} created"

    return "Unsupported file type"


ALL_TOOLS = [read_file, write_file]
