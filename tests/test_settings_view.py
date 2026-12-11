from __future__ import annotations

from pathlib import Path

import mecs.app as app_mod
from mecs.config import load_settings
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.ml.registry import friendly_version
from mecs.ui.settings_view import SettingsView


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _services(db_path: Path):
    engine = create_db_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder())


def _stub_model(models_root: Path, version: str, macro_f1: float) -> None:
    vdir = models_root / version
    vdir.mkdir(parents=True)
    (vdir / "model.joblib").write_bytes(b"stub")
    (vdir / "metrics.json").write_text(
        f'{{"macro_f1": {macro_f1}, "micro_f1": {macro_f1}}}', encoding="utf-8"
    )
    (vdir / "manifest.json").write_text(
        f'{{"version": "{version}", "n_examples": 12000}}', encoding="utf-8"
    )


def test_settings_view_shows_paths_and_no_model(tmp_path: Path, qtbot):
    settings = load_settings(tmp_path / "data")
    services = _services(settings.db_path)
    models_root = tmp_path / "models"  # empty -> no model

    view = SettingsView(settings, services, models_root)
    qtbot.addWidget(view)
    view.refresh()

    text = view.info_text()
    assert str(settings.data_dir) in text
    assert str(settings.vault_path) in text  # the encrypted store, not a plaintext DB
    assert "No trained model" in text


def test_settings_view_shows_model_and_counts(tmp_path: Path, qtbot):
    settings = load_settings(tmp_path / "data")
    services = _services(settings.db_path)
    services.create_investigation("Case A")
    services.create_investigation("Case B")

    # write a minimal model report into the registry layout
    version = "20260630T000000000000"
    vdir = tmp_path / "models" / version
    vdir.mkdir(parents=True)
    (vdir / "model.joblib").write_bytes(b"stub")
    (vdir / "metrics.json").write_text('{"macro_f1": 0.81, "micro_f1": 0.79}', encoding="utf-8")
    (vdir / "manifest.json").write_text(
        '{"version": "20260630T000000000000", "n_examples": 78717}', encoding="utf-8"
    )

    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    view.refresh()

    text = view.info_text()
    assert friendly_version(version) in text  # shown as a date, not a raw id
    assert "0.81" in text
    assert "78717" in text
    assert "Investigations" in text and "2" in text


def test_settings_view_model_selection(tmp_path: Path, qtbot):
    settings = load_settings(tmp_path / "data")
    services = _services(settings.db_path)
    models_root = tmp_path / "models"
    _stub_model(models_root, "20260101T000000000000", 0.70)
    _stub_model(models_root, "20260202T000000000000", 0.90)

    view = SettingsView(settings, services, models_root)
    qtbot.addWidget(view)
    view.refresh_models()

    # both versions are listed
    assert view.model_combo.count() == 2
    # default active is the latest version
    assert friendly_version("20260202T000000000000") in view.info_text()

    # select the older version as active
    view.set_active_model("20260101T000000000000")
    from mecs.ml.registry import ModelRegistry

    assert ModelRegistry(models_root).active_version() == "20260101T000000000000"
    # the info panel now reflects the selected (active) model + its F1
    text = view.info_text()
    assert friendly_version("20260101T000000000000") in text
    assert "0.7" in text


def test_settings_view_backup_export_import_roundtrip(tmp_path: Path, qtbot):
    settings = load_settings(tmp_path / "data")
    services = _services(settings.db_path)
    inv = services.create_investigation("Backup Case", "to archive")
    f = tmp_path / "n.txt"
    f.write_text("Reyes met Okafor.", encoding="utf-8")
    services.import_evidence(inv.id, f)

    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    view.refresh_investigations()

    archive_path = view.export_to(inv.id, tmp_path / "case.mecsx", "archive password 1")
    assert archive_path.exists()
    raw = archive_path.read_bytes()
    assert b"Backup Case" not in raw and b"Okafor" not in raw  # encrypted

    # import into a separate database via a second view
    settings2 = load_settings(tmp_path / "data2")
    services2 = _services(settings2.db_path)
    view2 = SettingsView(settings2, services2, tmp_path / "models")
    qtbot.addWidget(view2)
    restored = view2.import_from(archive_path, "archive password 1")
    assert restored.name == "Backup Case"
    assert services2.list_evidence(restored.id)[0].content == "Reyes met Okafor."


def test_encrypted_archive_needs_the_right_password(tmp_path: Path, qtbot):
    import pytest

    from mecs.infrastructure.vault import WrongPassword

    settings = load_settings(tmp_path / "data")
    services = _services(settings.db_path)
    inv = services.create_investigation("Case", "")
    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    out = view.export_to(inv.id, tmp_path / "case.mecsx", "archive password 1")
    with pytest.raises(WrongPassword):
        view.import_from(out, "not the password")
    with pytest.raises(WrongPassword):
        view.import_from(out, None)


def test_old_unencrypted_archives_still_open(tmp_path: Path, qtbot):
    import json

    settings = load_settings(tmp_path / "data")
    services = _services(settings.db_path)
    inv = services.create_investigation("Legacy Case", "")
    archive = services.export_investigation(inv.id)
    legacy = tmp_path / "old.mecs.json"
    legacy.write_text(json.dumps(archive), encoding="utf-8")
    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    assert view.import_from(legacy).name == "Legacy Case"
