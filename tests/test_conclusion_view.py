from pathlib import Path

from PyQt6.QtCore import Qt

import mecs.app as app_mod
from mecs.domain.entities import Entity as DomainEntity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyEntityRepository
from mecs.ui.conclusion_view import ConclusionView


class FakeEmbedder:
    def encode(self, texts):
        return [[0.0, 0.0, 0.0] for _ in texts]


def _services(tmp_path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'v.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder()), session


def test_view_clears_without_case(qtbot, tmp_path):
    services, _ = _services(tmp_path)
    view = ConclusionView(services)
    qtbot.addWidget(view)
    view.set_investigation(None)
    assert not view.analyze_btn.isEnabled()
    assert view.table.rowCount() == 0


def test_analyze_renders_verdict_and_ranking(qtbot, tmp_path):
    services, session = _services(tmp_path)
    view = ConclusionView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case")
    text = (
        "Marcus Reyes wired cash to an offshore account. "
        "Reyes concealed the transfer. Reyes deleted the logs. "
        "Reyes siphoned the escrow funds."
    )
    f: Path = tmp_path / "memo.txt"
    f.write_text(text)
    evidence = services.import_evidence(inv.id, f)
    SqlAlchemyEntityRepository(session).add_many(
        [DomainEntity(None, inv.id, evidence.id, "Marcus Reyes", "PERSON", 0, 12)]
    )
    session.commit()

    view.set_investigation(inv.id)
    assert view.analyze_btn.isEnabled()
    view.analyze()
    verdict_text = view.verdict.toPlainText()
    assert "Marcus Reyes" in verdict_text
    assert view.table.rowCount() == 1
    # Selecting the person shows their findings in the detail pane.
    view.table.selectRow(0)
    assert "Incriminating language" in view.detail.toPlainText()


def test_conclusion_module_is_wired(qtbot, tmp_path):
    from mecs.ui.main_window import MODULES

    assert "Conclusion" in MODULES
    index = MODULES.index("Conclusion")
    assert MODULES[index - 1] == "Timeline" and MODULES[index + 1] == "Reports"


def test_models_is_not_a_rail_module(qtbot, tmp_path):
    from mecs.ui.main_window import MODULES

    assert "Models" not in MODULES


def test_settings_embeds_hidden_model_workspace(qtbot, tmp_path):
    from mecs.config import load_settings
    from mecs.ui.settings_view import SettingsView

    services, _ = _services(tmp_path)
    settings = load_settings(tmp_path / "data")
    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    assert view.models_panel.isHidden()          # hidden by default
    view.models_toggle.click()
    assert not view.models_panel.isHidden()      # accessible on demand
    view.models_toggle.click()
    assert view.models_panel.isHidden()


def _seeded_view(qtbot, tmp_path):
    services, session = _services(tmp_path)
    view = ConclusionView(services)
    qtbot.addWidget(view)
    inv = services.create_investigation("Case")
    text = (
        "Marcus Reyes wired cash to an offshore account. "
        "Reyes concealed the transfer. Reyes deleted the logs."
    )
    f = tmp_path / "memo.txt"
    f.write_text(text)
    evidence = services.import_evidence(inv.id, f)
    SqlAlchemyEntityRepository(session).add_many(
        [DomainEntity(None, inv.id, evidence.id, "Marcus Reyes", "PERSON", 0, 12)]
    )
    session.commit()
    view.set_investigation(inv.id)
    view.analyze()
    return view


def test_collapsed_view_is_a_detailed_summary(qtbot, tmp_path):
    view = _seeded_view(qtbot, tmp_path)
    assert view.details_visible is False
    assert view.detail.isHidden()                       # per-person pane hidden
    for col in (2, 3, 4):                               # table always complete
        assert not view.table.isColumnHidden(col)
    text = view.verdict.toPlainText()
    assert "MARCUS REYES" in text and "CONFIDENCE" in text and "LEAD" in text
    assert "WHY" in text and "incriminating sentence" in text
    assert "KEY EVIDENCE" in text and "memo.txt" in text  # quotes cite their file
    assert "ALL FINDINGS" not in text                     # full chain only on demand


def test_show_details_reveals_everything(qtbot, tmp_path):
    view = _seeded_view(qtbot, tmp_path)
    view.details_btn.click()
    assert view.details_visible is True
    assert not view.detail.isHidden()
    assert "ALL FINDINGS" in view.verdict.toPlainText()
    view.details_btn.click()                             # toggles back off
    assert view.details_visible is False
    assert "ALL FINDINGS" not in view.verdict.toPlainText()


def test_table_headers_are_left_aligned(qtbot, tmp_path):
    view = _seeded_view(qtbot, tmp_path)
    header = view.table.horizontalHeader()
    assert header.defaultAlignment() & Qt.AlignmentFlag.AlignLeft
    labels = [view.table.horizontalHeaderItem(c).text() for c in range(5)]
    assert labels == ["Rank", "Person", "Confidence", "Findings", "Top signal"]


def test_findings_show_plain_english_signals(qtbot, tmp_path):
    from mecs.ml.conclusion import Finding, PersonAssessment
    from mecs.ui.conclusion_view import _findings_html

    person = PersonAssessment(
        "Reyes", 55.0,
        (Finding("incriminating_language", 3.0, "Named in a sentence", "a.txt: ..."),),
    )
    html_text = _findings_html(person)
    assert "Incriminating language" in html_text
    assert "incriminating_language" not in html_text


def test_settings_scrolls_instead_of_growing_the_window(qtbot, tmp_path):
    from PyQt6.QtWidgets import QScrollArea

    from mecs.config import load_settings
    from mecs.ui.settings_view import SettingsView

    services, _ = _services(tmp_path)
    settings = load_settings(tmp_path / "data")
    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    view.resize(1000, 600)
    view.models_toggle.click()  # opening Models must not raise the minimum height
    assert view.findChild(QScrollArea) is not None
    assert view.minimumSizeHint().height() < 600


def test_top_signal_is_the_one_with_most_points():
    from mecs.ml.conclusion import Finding, PersonAssessment
    from mecs.ui.conclusion_view import _top_signal

    person = PersonAssessment(
        "Reyes", 90.0,
        (
            Finding("corroboration", 6.0, "Mentioned in 5 files", "x"),
            Finding("incriminating_language", 3.0, "wired", "a"),
            Finding("incriminating_language", 3.0, "hid", "b"),
            Finding("incriminating_language", 3.0, "forged", "c"),
        ),
    )
    assert _top_signal(person) == "incriminating_language"  # 9 points beats 6
