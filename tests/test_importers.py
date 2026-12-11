import shutil

import pytest

from mecs.domain.entities import EvidenceType
from mecs.infrastructure.importers import build_default_registry

_HAS_TESSERACT = shutil.which("tesseract") is not None
_HAS_POPPLER = shutil.which("pdftoppm") is not None


def _draw_text_image(path, text: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (640, 160), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=64)
    except TypeError:  # older Pillow without size arg
        font = ImageFont.load_default()
    draw.text((20, 40), text, fill="black", font=font)
    img.save(str(path))


def test_txt_import(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("Reyes met Okafor", encoding="utf-8")
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.TXT
    assert "Reyes met Okafor" in text


def test_pdf_import(tmp_path):
    from pypdf import PdfWriter

    p = tmp_path / "doc.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with open(p, "wb") as fh:
        writer.write(fh)
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.PDF
    assert isinstance(text, str)


def test_csv_import(tmp_path):
    p = tmp_path / "txns.csv"
    p.write_text("name,amount\nReyes,500\nOkafor,750\n", encoding="utf-8")
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.CSV
    assert "Reyes" in text
    assert "amount" in text
    assert "750" in text


def test_json_import(tmp_path):
    p = tmp_path / "case.json"
    p.write_text(
        '{"subject": "Reyes", "contacts": ["Okafor", "Voss"], "amount": 500}',
        encoding="utf-8",
    )
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.JSON
    assert "Reyes" in text
    assert "Okafor" in text
    assert "Voss" in text
    assert "500" in text


def test_docx_import(tmp_path):
    from docx import Document

    p = tmp_path / "memo.docx"
    doc = Document()
    doc.add_paragraph("Reyes wired funds to Arden LLC.")
    doc.add_paragraph("Meeting in Geneva on 9 June 2026.")
    doc.save(str(p))
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.DOCX
    assert "Reyes wired funds to Arden LLC." in text
    assert "Geneva" in text


def test_image_importer_supports_png_without_binary():
    # supports() must not need the tesseract binary
    from pathlib import Path

    from mecs.infrastructure.importers import ImageImporter

    assert ImageImporter().supports(Path("scan.PNG")) is True
    assert ImageImporter().supports(Path("note.txt")) is False


@pytest.mark.skipif(not _HAS_TESSERACT, reason="tesseract binary not installed")
def test_image_ocr_extracts_text(tmp_path):
    p = tmp_path / "scan.png"
    _draw_text_image(p, "INVOICE 12345")
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.IMAGE
    upper = text.upper()
    assert "INVOICE" in upper or "12345" in upper


@pytest.mark.skipif(
    not (_HAS_TESSERACT and _HAS_POPPLER), reason="tesseract/poppler not installed"
)
def test_scanned_pdf_falls_back_to_ocr(tmp_path):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (640, 200), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=64)
    except TypeError:
        font = ImageFont.load_default()
    draw.text((20, 60), "SCANNED REPORT", fill="black", font=font)
    pdf_path = tmp_path / "scanned.pdf"
    img.save(str(pdf_path), "PDF")  # image-only PDF (no embedded text layer)

    etype, text = build_default_registry().extract(pdf_path)
    assert etype is EvidenceType.PDF
    assert "SCANNED" in text.upper() or "REPORT" in text.upper()


def test_unsupported_type_raises(tmp_path):
    p = tmp_path / "x.xyz"
    p.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        build_default_registry().extract(p)


def test_json_lines_read_as_sentences_without_list_indexes(tmp_path):
    p = tmp_path / "bank.json"
    p.write_text(
        '{"bank": "Coastal Bank", "findings": ["Reyes wired 500 dollars.", "Reyes hid it"]}',
        encoding="utf-8",
    )
    _, text = build_default_registry().extract(p)
    assert text.splitlines() == [
        "bank: Coastal Bank.",
        "Reyes wired 500 dollars.",
        "Reyes hid it.",
    ]


def test_csv_rows_are_separate_sentences(tmp_path):
    p = tmp_path / "txns.csv"
    p.write_text("name,paid_by\nReyes,Arden_Ltd\n", encoding="utf-8")
    _, text = build_default_registry().extract(p)
    # Header underscores become spaces; data cells are left exactly as written.
    assert text.splitlines() == ["name, paid by.", "Reyes, Arden_Ltd."]
