"""Turning dropped-in files into plain text."""

from __future__ import annotations

import io
import re
from pathlib import PurePath

SUPPORTED = {".pdf", ".pptx", ".docx", ".txt", ".md", ".markdown"}


class IngestError(Exception):
    """A problem with the file that the student can act on."""


def title_from_filename(filename: str) -> str:
    stem = PurePath(filename).stem
    stem = re.sub(r"[_\-]+", " ", stem)
    return re.sub(r"\s+", " ", stem).strip()[:200] or "Untitled"


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise IngestError("This PDF is password-protected. Remove the password and try again.")
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[Page {number}]\n{text}")
    except PdfReadError as exc:
        raise IngestError("This PDF couldn't be read. It may be damaged.") from exc
    if not pages:
        raise IngestError(
            "No text was found in this PDF. It looks like scanned images; "
            "export it with text (or run OCR) and try again."
        )
    return "\n\n".join(pages)


def _pptx(data: bytes) -> str:
    from pptx import Presentation

    def shape_text(shape) -> list[str]:
        out = []
        if shape.shape_type == 6 and hasattr(shape, "shapes"):  # group
            for child in shape.shapes:
                out.extend(shape_text(child))
        if shape.has_text_frame:
            text = shape.text_frame.text.strip()
            if text:
                out.append(text)
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    out.append(" | ".join(cells))
        return out

    try:
        deck = Presentation(io.BytesIO(data))
    except Exception as exc:  # python-pptx raises several unrelated types on bad files
        raise IngestError("This PowerPoint file couldn't be opened. Is it a .pptx?") from exc
    slides = []
    for number, slide in enumerate(deck.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            parts.extend(shape_text(shape))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Speaker notes: {notes}")
        if parts:
            slides.append(f"[Slide {number}]\n" + "\n".join(parts))
    if not slides:
        raise IngestError("No text was found on these slides. They may be images only.")
    return "\n\n".join(slides)


def _docx(data: bytes) -> str:
    from docx import Document

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise IngestError("This Word file couldn't be opened. Is it a .docx?") from exc
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    if not parts:
        raise IngestError("This Word file has no text in it.")
    return "\n".join(parts)


def _plain(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise IngestError("This text file uses an encoding that couldn't be read.")


def extract_text(filename: str, data: bytes) -> str:
    """The readable text of an uploaded file, with page or slide markers kept."""
    suffix = PurePath(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise IngestError(
            f"{suffix or 'This file type'} isn't supported yet. Use PDF, PowerPoint (.pptx), "
            "Word (.docx) or plain text."
        )
    if suffix == ".pdf":
        text = _pdf(data)
    elif suffix == ".pptx":
        text = _pptx(data)
    elif suffix == ".docx":
        text = _docx(data)
    else:
        text = _plain(data)
    text = _clean(text)
    if len(text) < 80:
        raise IngestError("There's too little text here to make study material from.")
    return text


def split_text(text: str, limit: int) -> list[str]:
    """Split into pieces of at most ``limit`` characters, at page, slide or paragraph breaks."""
    if len(text) <= limit:
        return [text]
    blocks = re.split(r"\n\n(?=\[(?:Page|Slide) \d+\])", text)
    if len(blocks) == 1:
        blocks = text.split("\n\n")
    pieces: list[str] = []
    for block in blocks:
        while len(block) > limit:  # a single oversized block: cut at a line or sentence end
            cut = max(block.rfind("\n", 0, limit), block.rfind(". ", 0, limit) + 1)
            if cut <= limit // 2:
                cut = limit
            pieces.append(block[:cut])
            block = block[cut:].lstrip()
        if block:
            pieces.append(block)
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 2 > limit:
            chunks.append(current)
            current = piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


_WEEK = re.compile(r"(?<![a-z])(?:week|wk|w)[\s._-]*0*(\d{1,2})(?!\d)", re.IGNORECASE)


def week_from_name(name: str) -> int | None:
    """Pick the week out of names like "Week_4-gluteal.pdf" or "MSK wk12 notes"."""
    match = _WEEK.search(name or "")
    if not match:
        return None
    week = int(match.group(1))
    return week if 1 <= week <= 60 else None
