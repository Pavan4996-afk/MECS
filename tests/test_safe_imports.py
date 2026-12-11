import zipfile

import pytest

import mecs.infrastructure.importers as imp
from mecs.infrastructure.importers import DocxImporter


class FakeEmbedder:
    def encode(self, texts):
        return [[0.0] * 3 for _ in texts]


def _services(tmp_path):
    from mecs.app import _services_on_session
    from mecs.infrastructure.db import Base, create_db_engine, make_session_factory

    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return _services_on_session(make_session_factory(engine)(), embedder=FakeEmbedder())


def test_oversized_file_is_refused_before_it_is_read(tmp_path, monkeypatch):
    import mecs.application.use_cases as uc

    monkeypatch.setattr(uc, "MAX_EVIDENCE_BYTES", 10)
    services = _services(tmp_path)
    inv = services.create_investigation("Case")
    f = tmp_path / "big.txt"
    f.write_text("x" * 100)
    with pytest.raises(ValueError, match="too large"):
        services.import_evidence(inv.id, f)
    assert services.list_evidence(inv.id) == []


def test_normal_file_still_imports(tmp_path):
    services = _services(tmp_path)
    inv = services.create_investigation("Case")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired the money.")
    assert services.import_evidence(inv.id, f).filename == "memo.txt"


def test_docx_zip_bomb_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(imp, "MAX_DOCX_UNCOMPRESSED", 1000)
    bomb = tmp_path / "bomb.docx"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * 5000)  # compresses to a few bytes
    assert bomb.stat().st_size < 1000
    with pytest.raises(ValueError, match="too large"):
        DocxImporter().extract(bomb)


def test_zip_bomb_that_lies_about_its_size_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(imp, "MAX_DOCX_UNCOMPRESSED", 1000)
    bomb = tmp_path / "liar.docx"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * 5000)
    data = bytearray(bomb.read_bytes())
    # forge the declared uncompressed size (5000) down to 10 in both zip headers
    real, fake = (5000).to_bytes(4, "little"), (10).to_bytes(4, "little")
    assert data.count(real) == 2
    bomb.write_bytes(bytes(data).replace(real, fake))
    with pytest.raises((ValueError, zipfile.BadZipFile)):
        DocxImporter().extract(bomb)


def test_real_docx_still_imports(tmp_path):
    from docx import Document

    path = tmp_path / "memo.docx"
    doc = Document()
    doc.add_paragraph("Reyes wired funds to Arden LLC.")
    doc.save(path)
    assert "Reyes wired funds" in DocxImporter().extract(path)


def test_huge_image_is_refused_before_decoding(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setattr(imp, "MAX_IMAGE_PIXELS", 1_000_000)
    p = tmp_path / "big.png"
    Image.new("L", (3000, 3000)).save(p)
    with pytest.raises(ValueError, match="too large"):
        imp.ImageImporter().extract(p)


def test_pdf_with_too_many_pages_is_refused(tmp_path, monkeypatch):
    from pypdf import PdfWriter

    monkeypatch.setattr(imp, "MAX_PDF_PAGES", 3)
    p = tmp_path / "long.pdf"
    writer = PdfWriter()
    for _ in range(5):
        writer.add_blank_page(width=72, height=72)
    with open(p, "wb") as fh:
        writer.write(fh)
    with pytest.raises(ValueError, match="too many pages"):
        imp.PdfImporter().extract(p)


def test_refused_file_shows_a_message_instead_of_crashing(tmp_path, qtbot, monkeypatch):
    import mecs.application.use_cases as uc
    from mecs.ui.evidence_view import EvidenceView

    monkeypatch.setattr(uc, "MAX_EVIDENCE_BYTES", 10)
    services = _services(tmp_path)
    inv = services.create_investigation("Case")
    big = tmp_path / "big.txt"
    big.write_text("x" * 100)
    view = EvidenceView(services)
    qtbot.addWidget(view)
    view.set_investigation(inv.id)
    monkeypatch.setattr(
        "mecs.ui.evidence_view.QFileDialog.getOpenFileName", lambda *a, **k: (str(big), "")
    )
    view._on_import()  # must not raise
    assert "Could not import big.txt" in view.status.text()
    assert "too large" in view.status.text()
