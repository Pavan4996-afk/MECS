import pytest

from mecs.app import build_main_window
from mecs.config import load_settings
from mecs.infrastructure.vault import Vault
from mecs.ui.security_dialogs import (
    ArchivePasswordDialog,
    ChangePasswordDialog,
    CreatePasswordDialog,
    RecoveryKeyDialog,
    UnlockDialog,
    lockout_seconds,
)


def test_lockout_grows_after_repeated_failures():
    assert [lockout_seconds(n) for n in (0, 2, 3, 4, 5, 20)] == [0, 0, 5, 10, 20, 300]


def test_create_password_requires_match_and_length(qtbot):
    d = CreatePasswordDialog()
    qtbot.addWidget(d)
    assert not d.create_button.isEnabled()
    d.first.setText("short")
    d.second.setText("short")
    assert not d.create_button.isEnabled()
    assert "10 characters" in d.message.text()
    d.first.setText("long enough password")
    d.second.setText("long enough passwor")
    assert not d.create_button.isEnabled()
    assert "do not match" in d.message.text()
    d.second.setText("long enough password")
    assert d.create_button.isEnabled() and d.password() == "long enough password"


def test_backup_choice_only_offered_when_old_data_exists(qtbot):
    fresh = CreatePasswordDialog(legacy=False)
    old = CreatePasswordDialog(legacy=True)
    qtbot.addWidget(fresh)
    qtbot.addWidget(old)
    assert fresh.delete_backups() is False
    assert old.delete_backups() is True
    old.backups.setChecked(False)
    assert old.delete_backups() is False


def test_recovery_key_needs_confirmation_and_cannot_be_dismissed(qtbot):
    d = RecoveryKeyDialog("ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ23-4567")
    qtbot.addWidget(d)
    d.show()
    assert not d.continue_button.isEnabled()
    d.reject()  # Esc / close before confirming: ignored, the key stays on screen
    assert d.isVisible()
    d.saved.setChecked(True)
    assert d.continue_button.isEnabled()
    d.reject()
    assert not d.isVisible()


def test_unlock_accepts_right_password(qtbot):
    d = UnlockDialog(try_password=lambda p: p == "right password", try_recovery=lambda k: False)
    qtbot.addWidget(d)
    d.secret.setText("right password")
    d.submit()
    assert d.result() == d.DialogCode.Accepted and not d.used_recovery


def test_unlock_reports_wrong_password_and_locks_out(qtbot):
    d = UnlockDialog(try_password=lambda p: p == "right password", try_recovery=lambda k: False)
    qtbot.addWidget(d)
    for _ in range(3):
        d.secret.setText("nope")
        d.submit()
    assert "Wrong password" in d.message.text() and "5 s" in d.message.text()
    assert not d.unlock_button.isEnabled()  # 5-second back-off started
    d.secret.setText("right password")
    d.submit()  # ignored during the back-off
    assert d.result() != d.DialogCode.Accepted


def test_unlock_with_recovery_key(qtbot):
    d = UnlockDialog(try_password=lambda p: False, try_recovery=lambda k: k == "KEY-1234")
    qtbot.addWidget(d)
    d.switch.click()
    d.secret.setText("KEY-1234")
    d.submit()
    assert d.result() == d.DialogCode.Accepted and d.used_recovery


def test_change_password_dialog_validation(qtbot):
    d = ChangePasswordDialog()
    qtbot.addWidget(d)
    d.first.setText("new password 123")
    d.second.setText("new password 123")
    assert not d.ok_button.isEnabled()  # current password still empty
    d.current.setText("old password 123")
    assert d.ok_button.isEnabled()


def test_archive_password_dialog(qtbot):
    export = ArchivePasswordDialog(confirm=True)
    qtbot.addWidget(export)
    export.first.setText("archive password 1")
    assert not export.ok_button.isEnabled()
    export.second.setText("archive password 1")
    assert export.ok_button.isEnabled()
    opening = ArchivePasswordDialog(confirm=False)
    qtbot.addWidget(opening)
    opening.first.setText("anything")
    assert opening.ok_button.isEnabled()


# ---- main window: lock, idle timer, Security section ------------------------ #


@pytest.fixture
def secured(qapp, qtbot, tmp_path):
    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    window = build_main_window(qapp, settings, vault)
    qtbot.addWidget(window)
    return window, vault, settings


def test_idle_timer_is_armed_for_ten_minutes(secured):
    window, _, _ = secured
    assert window._idle_timer.isActive()
    assert window._idle_timer.interval() == 10 * 60 * 1000


def test_lock_hides_case_data_and_unlocks_with_password(secured, monkeypatch):
    window, _, _ = secured
    seen = {}

    def fake_exec(dialog):
        seen["hidden"] = not window.centralWidget().isVisible()
        dialog.secret.setText("correct horse battery")
        dialog.submit()  # real password check against the vault
        return dialog.result()

    monkeypatch.setattr("mecs.ui.main_window.UnlockDialog.exec", fake_exec)
    window.show()
    window.lock()
    assert seen["hidden"]  # nothing readable while the lock screen is up
    assert not window.is_locked and window.centralWidget().isVisible()
    assert window._idle_timer.isActive()


def test_closing_the_lock_screen_quits(secured, monkeypatch):
    window, _, _ = secured
    monkeypatch.setattr("mecs.ui.main_window.UnlockDialog.exec", lambda self: 0)
    window.show()
    window.lock()
    assert window.is_locked and not window.centralWidget().isVisible()
    assert not window.isVisible()  # the window closed instead of staying stuck


def test_security_section_reports_status(secured):
    window, _, _ = secured
    page = window.workspace.widget(window._module_pages["Settings"])
    page.refresh()
    assert page.security_storage.text().startswith("Encrypted (AES-256-GCM)")
    assert page.security_audit.text().startswith("Intact")
    assert "10 minutes" in page.security_lock.text()


def test_change_password_from_settings(secured, monkeypatch):
    window, _, settings = secured
    page = window.workspace.widget(window._module_pages["Settings"])

    def fill(dialog):
        dialog.current.setText("correct horse battery")
        dialog.first.setText("a brand new password")
        dialog.second.setText("a brand new password")
        return dialog.DialogCode.Accepted

    monkeypatch.setattr("mecs.ui.settings_view.ChangePasswordDialog.exec", fill)
    page._on_change_password_clicked()
    assert "Password changed" in page.security_status.text()
    assert Vault.unlock(settings.vault_path, "a brand new password")


def test_change_password_with_wrong_current_password(secured, monkeypatch):
    window, _, settings = secured
    page = window.workspace.widget(window._module_pages["Settings"])

    def fill(dialog):
        dialog.current.setText("not my password")
        dialog.first.setText("a brand new password")
        dialog.second.setText("a brand new password")
        return dialog.DialogCode.Accepted

    monkeypatch.setattr("mecs.ui.settings_view.ChangePasswordDialog.exec", fill)
    page._on_change_password_clicked()
    assert "wrong" in page.security_status.text()
    assert Vault.unlock(settings.vault_path, "correct horse battery")  # unchanged


# ---- "Forgot password?" --------------------------------------------------------- #
def test_login_screen_offers_forgot_password(qtbot):
    d = UnlockDialog(try_password=lambda p: False, try_recovery=lambda k: False)
    qtbot.addWidget(d)
    assert d.switch.text() == "FORGOT PASSWORD?"
    d.switch.click()
    assert d.title_label.text() == "FORGOT PASSWORD"
    assert "recovery key" in d.intro.text().lower()
    assert d.unlock_button.text() == "CONTINUE"
    assert "Recovery key" in d.secret.placeholderText()
    d.secret.setText("WRONG-KEY")
    d.submit()
    assert "Wrong recovery key" in d.message.text()
    d.switch.click()  # back to the password
    assert d.switch.text() == "FORGOT PASSWORD?" and d.unlock_button.text() == "UNLOCK"
    assert d.title_label.text() == "UNLOCK MECS"


def _forgot_flow(monkeypatch, module, recovery, new_password):
    """Click Forgot password?, type the recovery key, then choose a new password."""

    def unlock_exec(dialog):
        dialog.switch.click()
        dialog.secret.setText(recovery)
        dialog.submit()
        return dialog.result()

    def new_password_exec(dialog):
        assert dialog.create_button.text() == "SAVE PASSWORD"
        dialog.first.setText(new_password)
        dialog.second.setText(new_password)
        return dialog.DialogCode.Accepted

    monkeypatch.setattr(f"{module}.UnlockDialog.exec", unlock_exec)
    monkeypatch.setattr(f"{module}.CreatePasswordDialog.exec", new_password_exec)


def test_forgot_password_at_startup(qapp, tmp_path, monkeypatch):
    import mecs.app as app_mod
    from mecs.infrastructure.vault import WrongPassword

    settings = load_settings(tmp_path / "data")
    _, recovery = Vault.create(settings.vault_path, "forgotten password", n=2**14)
    _forgot_flow(monkeypatch, "mecs.app", recovery, "my new password 1")
    vault = app_mod.obtain_vault(settings)
    assert vault is not None
    assert Vault.unlock(settings.vault_path, "my new password 1")
    with pytest.raises(WrongPassword):
        Vault.unlock(settings.vault_path, "forgotten password")
    services, _ = app_mod.open_services(settings, vault)
    actions = [e["action"] for e in services.audit.entries()]
    assert "password_reset_with_recovery_key" in actions


def test_wrong_recovery_key_at_startup_does_not_open(qapp, tmp_path, monkeypatch):
    import mecs.app as app_mod

    settings = load_settings(tmp_path / "data")
    Vault.create(settings.vault_path, "my password 12", n=2**14)

    def unlock_exec(dialog):
        dialog.switch.click()
        dialog.secret.setText("AAAA-BBBB-CCCC-DDDD-EEEE-FFFF-GGGG-HHHH")
        dialog.submit()
        return dialog.result()

    monkeypatch.setattr("mecs.app.UnlockDialog.exec", unlock_exec)
    assert app_mod.obtain_vault(settings) is None
    assert Vault.unlock(settings.vault_path, "my password 12")  # nothing changed


def test_forgot_password_on_the_lock_screen(qapp, qtbot, tmp_path, monkeypatch):
    settings = load_settings(tmp_path / "data")
    vault, recovery = Vault.create(settings.vault_path, "forgotten password", n=2**14)
    window = build_main_window(qapp, settings, vault)
    qtbot.addWidget(window)
    _forgot_flow(monkeypatch, "mecs.ui.main_window", recovery, "my new password 2")
    window.show()
    window.lock()
    assert not window.is_locked and window.centralWidget().isVisible()
    assert Vault.unlock(settings.vault_path, "my new password 2")
    page = window.workspace.widget(window._module_pages["Settings"])
    actions = [e["action"] for e in page._services.audit.entries()]
    assert "password_reset_with_recovery_key" in actions


# ---- password needed to create or delete a case --------------------------------- #
def test_confirm_password_dialog(qtbot):
    from mecs.ui.security_dialogs import ConfirmPasswordDialog

    d = ConfirmPasswordDialog(lambda p: p == "right password", "delete the case “X”")
    qtbot.addWidget(d)
    assert "delete the case “X”" in d.intro.text()
    assert d.unlock_button.text() == "CONFIRM" and d.switch.text() == "CANCEL"
    d.secret.setText("wrong")
    d.submit()
    assert "Wrong password" in d.message.text() and d.result() != d.DialogCode.Accepted
    d.secret.setText("right password")
    d.submit()
    assert d.result() == d.DialogCode.Accepted


def test_cancel_button_rejects(qtbot):
    from mecs.ui.security_dialogs import ConfirmPasswordDialog

    d = ConfirmPasswordDialog(lambda p: True, "create a new case")
    qtbot.addWidget(d)
    d.show()
    d.switch.click()
    assert d.result() == d.DialogCode.Rejected and not d.isVisible()


def _type_password(monkeypatch, password):
    def fake_exec(dialog):
        dialog.secret.setText(password)
        dialog.submit()
        return dialog.result()

    monkeypatch.setattr("mecs.ui.main_window.ConfirmPasswordDialog.exec", fake_exec)


def test_new_case_needs_the_password(secured, monkeypatch):
    window, _, _ = secured
    asked = []

    def get_text(*_a, **_k):
        asked.append(1)
        return ("Operation Atlas", True)

    monkeypatch.setattr("mecs.ui.main_window.QInputDialog.getText", get_text)
    _type_password(monkeypatch, "wrong password")
    window._on_new_case()
    assert asked == []  # the name is never even asked for
    assert window._services.list_investigations() == []

    _type_password(monkeypatch, "correct horse battery")
    window._on_new_case()
    assert [i.name for i in window._services.list_investigations()] == ["Operation Atlas"]
    actions = [e["action"] for e in window._services.audit.entries()]
    assert "create_investigation" in actions


def test_new_case_cancelled_at_password(secured, monkeypatch):
    window, _, _ = secured
    monkeypatch.setattr("mecs.ui.main_window.ConfirmPasswordDialog.exec", lambda self: 0)
    monkeypatch.setattr(
        "mecs.ui.main_window.QInputDialog.getText",
        lambda *a, **k: pytest.fail("name asked without the password"),
    )
    window._on_new_case()
    assert window._services.list_investigations() == []


def test_delete_case_needs_the_password(secured, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    window, _, _ = secured
    window.add_investigation("Case to delete")
    monkeypatch.setattr(
        "mecs.ui.main_window.QMessageBox.question",
        lambda *a, **k: QMessageBox.StandardButton.Yes,
    )
    _type_password(monkeypatch, "wrong password")
    window._on_delete_case()
    assert [i.name for i in window._services.list_investigations()] == ["Case to delete"]

    _type_password(monkeypatch, "correct horse battery")
    window._on_delete_case()
    assert window._services.list_investigations() == []


def test_delete_case_declined_never_asks_for_password(secured, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    window, _, _ = secured
    window.add_investigation("Keep me")
    monkeypatch.setattr(
        "mecs.ui.main_window.QMessageBox.question",
        lambda *a, **k: QMessageBox.StandardButton.Cancel,
    )
    monkeypatch.setattr(
        "mecs.ui.main_window.ConfirmPasswordDialog.exec",
        lambda self: pytest.fail("password asked after the user said no"),
    )
    window._on_delete_case()
    assert [i.name for i in window._services.list_investigations()] == ["Keep me"]
