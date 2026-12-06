import io

import pytest

from app import ingest

BODY = "The superior gluteal nerve supplies gluteus medius, gluteus minimus and tensor fasciae latae. " * 3


def test_plain_text():
    assert "gluteus medius" in ingest.extract_text("notes.txt", BODY.encode())


def test_unsupported_type():
    with pytest.raises(ingest.IngestError, match="isn't supported"):
        ingest.extract_text("scan.png", b"\x89PNG")


def test_too_short():
    with pytest.raises(ingest.IngestError, match="too little"):
        ingest.extract_text("notes.txt", b"hello")


def test_pptx_keeps_slide_order_and_notes():
    from pptx import Presentation

    deck = Presentation()
    for n in (1, 2):
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = f"Slide title {n}"
        slide.placeholders[1].text = BODY
    deck.slides[0].notes_slide.notes_text_frame.text = "Remember Trendelenburg."
    buf = io.BytesIO()
    deck.save(buf)
    text = ingest.extract_text("lecture.pptx", buf.getvalue())
    assert text.index("[Slide 1]") < text.index("[Slide 2]")
    assert "Speaker notes: Remember Trendelenburg." in text


def test_docx():
    from docx import Document

    doc = Document()
    doc.add_paragraph(BODY)
    buf = io.BytesIO()
    doc.save(buf)
    assert "tensor fasciae latae" in ingest.extract_text("notes.docx", buf.getvalue())


def test_pdf_without_text_is_explained():
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(ingest.IngestError, match="scanned"):
        ingest.extract_text("scan.pdf", buf.getvalue())


def test_title_from_filename():
    assert ingest.title_from_filename("MSK_week-4  lecture.pdf") == "MSK week 4 lecture"


def test_split_text_keeps_everything_and_respects_the_limit():
    pages = [f"[Page {n}]\n" + ("word " * 300).strip() for n in range(1, 9)]
    text = "\n\n".join(pages)
    chunks = ingest.split_text(text, 4000)
    assert len(chunks) > 1
    assert all(len(c) <= 4000 for c in chunks)
    assert "\n\n".join(chunks) == text
    assert all(c.startswith("[Page") for c in chunks)


def test_split_text_handles_one_huge_block():
    text = "x" * 10_000
    chunks = ingest.split_text(text, 3000)
    assert all(len(c) <= 3000 for c in chunks)
    assert "".join(chunks) == text
