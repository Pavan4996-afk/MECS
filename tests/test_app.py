import pytest

from mecs.app import build_main_window
from mecs.config import load_settings
from mecs.infrastructure.vault import Vault
from mecs.ui.main_window import MainWindow
from mecs.ui.reports_view import ReportsView
from mecs.ui.settings_view import SettingsView


@pytest.fixture
def window(qapp, qtbot, tmp_path):
    """A window on a throwaway encrypted vault — never the user's ~/.mecs."""
    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    w = build_main_window(qapp, settings, vault)
    qtbot.addWidget(w)
    return w


def test_build_main_window_returns_window_and_sets_stylesheet(qapp, window):
    assert isinstance(window, MainWindow)
    assert "#000000" in qapp.styleSheet()


def test_reports_module_is_wired_to_reports_view(window):
    assert "Reports" in window._module_pages
    page = window.workspace.widget(window._module_pages["Reports"])
    assert isinstance(page, ReportsView)


def test_settings_module_is_wired_to_settings_view(window):
    assert "Settings" in window._module_pages
    page = window.workspace.widget(window._module_pages["Settings"])
    assert isinstance(page, SettingsView)


def test_window_data_lives_only_in_the_vault(qapp, qtbot, tmp_path):
    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    w = build_main_window(qapp, settings, vault)
    qtbot.addWidget(w)
    w.add_investigation("Operation Kestrel", "secret")
    files = {p.name for p in settings.data_dir.iterdir()}
    assert "mecs.sqlite" not in files and "audit.log" not in files
    for path in settings.data_dir.rglob("*"):
        if path.is_file():
            assert b"Kestrel" not in path.read_bytes(), path


def test_unhandled_errors_show_a_message_instead_of_aborting(monkeypatch):
    import mecs.app as app_mod

    shown = []
    monkeypatch.setattr(app_mod.QMessageBox, "critical", lambda *a: shown.append(a[2]))
    try:
        raise RuntimeError("disk full")
    except RuntimeError as exc:
        app_mod._report_unhandled(type(exc), exc, exc.__traceback__)
    assert "disk full" in shown[0] and "safe" in shown[0]


def test_fresh_install_adopts_the_bundled_model(qapp, tmp_path, monkeypatch):
    """New computer: models copied from the zip, no old data. First-launch setup
    must sign them, or the app would refuse its own trained model."""
    import mecs.app as app_mod
    from mecs.ml.registry import ModelRegistry

    settings = load_settings(tmp_path / "data")
    model = settings.data_dir / "models" / "20260710T153911567214"
    model.mkdir(parents=True)
    (model / "model.joblib").write_bytes(b"bundled model")

    def accept_with_password(dialog):
        dialog.first.setText("correct horse battery")
        dialog.second.setText("correct horse battery")
        return dialog.DialogCode.Accepted

    monkeypatch.setattr(app_mod.CreatePasswordDialog, "exec", accept_with_password)
    monkeypatch.setattr(app_mod.RecoveryKeyDialog, "exec", lambda self: 1)
    vault = app_mod.obtain_vault(settings)
    assert vault is not None and settings.vault_path.exists()
    key = vault.subkey("model-integrity")
    registry = ModelRegistry(settings.data_dir / "models", trust_key=key)
    assert registry.is_trusted("20260710T153911567214")
