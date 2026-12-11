from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from mecs.application.importers import ImporterRegistry
from mecs.domain.entities import EvidenceType


def _read_text(path: Path) -> str:
    """Decode UTF-8 (dropping a BOM); fall back to Windows-1252 rather than
    replacing bytes — 'errors=replace' turned 'José' into 'Jos�' and lost the
    name. cp1252 covers Latin-1 accents plus Windows smart quotes."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


class TxtImporter:
    evidence_type = EvidenceType.TXT

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".txt"

    def extract(self, path: Path) -> str:
        return _read_text(path)


_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}

# Limits that stop a crafted file from exhausting memory or CPU. Each is far
# above what real evidence needs, and each is checked before the costly work.
MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024  # a .docx is a zip: guard against zip bombs
MAX_PDF_PAGES = 2000
MAX_OCR_PAGES = 200  # scanned PDFs: OCR is slow, so only the first 200 pages
MAX_IMAGE_PIXELS = 80_000_000  # ~ a 10,000 × 8,000 photo


class PdfImporter:
    evidence_type = EvidenceType.PDF

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".pdf"

    def extract(self, path: Path) -> str:
        reader = PdfReader(str(path))
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(
                f"{path.name} has too many pages ({len(reader.pages)}; "
                f"the limit is {MAX_PDF_PAGES})"
            )
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages)
        if text.strip():
            return text
        # No embedded text -> scanned / image-only PDF: OCR each rasterised page.
        return _ocr_pdf(path)


class ImageImporter:
    evidence_type = EvidenceType.IMAGE

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() in _IMAGE_SUFFIXES

    def extract(self, path: Path) -> str:
        from PIL import Image

        with Image.open(path) as image:  # reads only the header, not the pixels
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError(f"{path.name} is too large an image ({width} × {height})")
            import pytesseract  # lazy: needs the tesseract binary

            return pytesseract.image_to_string(image).strip()


def _ocr_pdf(path: Path) -> str:
    import pytesseract  # lazy: needs the tesseract binary
    from pdf2image import convert_from_path  # lazy: needs poppler

    pages = convert_from_path(str(path), first_page=1, last_page=MAX_OCR_PAGES)
    return "\n".join(pytesseract.image_to_string(page).strip() for page in pages).strip()


class CsvImporter:
    evidence_type = EvidenceType.CSV

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".csv"

    def extract(self, path: Path) -> str:
        rows = list(csv.reader(io.StringIO(_read_text(path), newline="")))
        if rows:  # header row: "approved_by" reads as "approved by"
            rows[0] = [cell.replace("_", " ") for cell in rows[0]]
        # Each row is its own sentence, so a quote or timeline event shows one
        # row, not the whole file run together.
        return "\n".join(
            _as_sentence(", ".join(c.strip() for c in row)) for row in rows if any(row)
        )


def _as_sentence(line: str) -> str:
    """End a line with a full stop so sentence splitting keeps lines apart."""
    line = line.strip()
    return line if not line or line[-1] in ".!?" else line + "."


def _flatten_json(value: Any, prefix: str = "") -> list[str]:
    """One readable line per value. Dict keys label their values ("bank:
    Coastal Federal Bank."); items of a plain list are written as-is, without
    machine indexes like "findings[0]:" that a reader would see in quotes."""
    lines: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            lines.extend(_flatten_json(child, child_prefix))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            if isinstance(child, dict | list):
                lines.extend(_flatten_json(child, f"{prefix}[{index}]"))
            else:
                lines.extend(_flatten_json(child))
    else:
        lines.append(_as_sentence(f"{prefix}: {value}" if prefix else str(value)))
    return lines


class JsonImporter:
    evidence_type = EvidenceType.JSON

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".json"

    def extract(self, path: Path) -> str:
        data = json.loads(_read_text(path))
        return "\n".join(_flatten_json(data))


class DocxImporter:
    evidence_type = EvidenceType.DOCX

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".docx"

    def extract(self, path: Path) -> str:
        import zipfile

        from docx import Document  # lazy: heavy optional dependency

        # Count the bytes actually produced by decompression, not the sizes the
        # file claims (those can be forged), and stop as soon as the limit is hit.
        unpacked = 0
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                with archive.open(info) as member:
                    while chunk := member.read(1 << 20):
                        unpacked += len(chunk)
                        if unpacked > MAX_DOCX_UNCOMPRESSED:
                            raise ValueError(
                                f"{path.name} is too large once unpacked (possible zip bomb)"
                            )
        document = Document(str(path))
        return "\n".join(p.text for p in document.paragraphs)


def build_default_registry() -> ImporterRegistry:
    return ImporterRegistry(
        [
            TxtImporter(),
            PdfImporter(),
            CsvImporter(),
            JsonImporter(),
            DocxImporter(),
            ImageImporter(),
        ]
    )
