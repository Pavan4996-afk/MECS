"""The screens between launching MECS and seeing any case data, plus the
password dialogs used later (change password, archive password)."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mecs.infrastructure.vault import password_problem
from mecs.ui.widgets import caption, heading, mark_primary


def lockout_seconds(failures: int) -> int:
    """No wait for the first two mistakes, then 5 s doubling, at most 5 minutes."""
    return 0 if failures < 3 else min(5 * 2 ** (failures - 3), 300)


def _copy_to_clipboard(text: str) -> None:
    clipboard = QGuiApplication.clipboard()
    if clipboard is not None:
        clipboard.setText(text)


def _password_field(placeholder: str) -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setPlaceholderText(placeholder)
    field.setMinimumHeight(34)
    return field


class _SecurityDialog(QDialog):
    """Shared frame: heading, explanation, a message line for errors."""

    def __init__(self, title: str, intro: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("MECS")
        self.setModal(True)
        self.setFixedWidth(540)  # fixed width lets wrapped text size the height
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(28, 24, 28, 24)
        self.body.setSpacing(12)
        self.title_label = heading(title)
        self.body.addWidget(self.title_label)
        self.intro = caption(intro)
        self.intro.setWordWrap(True)
        self.body.addWidget(self.intro)
        self.body.addSpacing(4)
        self.message = QLabel("")
        self.message.setObjectName("placeholder")
        self.message.setWordWrap(True)

    def showEvent(self, event):  # noqa: N802 — fit the height to the wrapped text
        super().showEvent(event)
        self.adjustSize()


class CreatePasswordDialog(_SecurityDialog):
    """First launch (or after a recovery-key unlock): choose the password."""

    def __init__(self, parent: QWidget | None = None, legacy: bool = False,
                 reset: bool = False) -> None:
        super().__init__(
            "Choose a new password" if reset else "Protect your cases",
            "Recovery key accepted. Choose a new password for MECS. Your recovery key "
            "keeps working, so keep it somewhere safe."
            if reset
            else "Choose a password. All case data is encrypted with it. Without the "
            "password, or the recovery key shown next, nobody can open the data — "
            "including you.",
            parent,
        )
        self.first = _password_field("Password (at least 10 characters)")
        self.second = _password_field("Type the password again")
        self.backups = QCheckBox("Delete the old unencrypted copies (recommended)")
        self.backups.setChecked(True)
        self.backups.setVisible(legacy)
        self.create_button = mark_primary(QPushButton("SAVE PASSWORD" if reset else "CREATE"))
        self.create_button.setEnabled(False)
        self.create_button.clicked.connect(self.accept)
        for widget in (self.first, self.second, self.backups, self.message):
            self.body.addWidget(widget)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.create_button)
        self.body.addLayout(row)
        self.first.textChanged.connect(self._check)
        self.second.textChanged.connect(self._check)
        self.second.returnPressed.connect(self._submit)

    def _check(self) -> None:
        problem = password_problem(self.first.text()) if self.first.text() else ""
        if problem is None and self.first.text() != self.second.text():
            problem = "The two passwords do not match." if self.second.text() else ""
        self.message.setText(problem or "")
        self.create_button.setEnabled(problem is None)

    def _submit(self) -> None:
        if self.create_button.isEnabled():
            self.accept()

    def password(self) -> str:
        return self.first.text()

    def delete_backups(self) -> bool:
        return not self.backups.isHidden() and self.backups.isChecked()


class RecoveryKeyDialog(_SecurityDialog):
    """Shows the recovery key once; can only be closed after confirming it is saved."""

    def __init__(self, recovery_key: str, parent: QWidget | None = None) -> None:
        super().__init__(
            "Save your recovery key",
            "If you forget your password, this key is the only way back in. Write it "
            "down or print it and keep it somewhere safe, away from this computer. "
            "It is shown only once.",
            parent,
        )
        self.key_label = QLabel(recovery_key)
        self.key_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.key_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.key_label.setStyleSheet(
            "font-size: 14px; font-weight: 700; letter-spacing: 1px; color: #ffffff;"
            "border: 1px solid #333333; padding: 14px 8px;"
        )
        copy = QPushButton("COPY KEY")
        copy.clicked.connect(lambda: _copy_to_clipboard(recovery_key))
        key_row = QVBoxLayout()
        key_row.setSpacing(8)
        key_row.addWidget(self.key_label)
        copy_row = QHBoxLayout()
        copy_row.addStretch(1)
        copy_row.addWidget(copy)
        key_row.addLayout(copy_row)
        self.saved = QCheckBox("I have saved the recovery key somewhere safe")
        self.continue_button = mark_primary(QPushButton("CONTINUE"))
        self.continue_button.setEnabled(False)
        self.saved.toggled.connect(self.continue_button.setEnabled)
        self.continue_button.clicked.connect(self.accept)
        self.body.addLayout(key_row)
        self.body.addWidget(self.saved)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.continue_button)
        self.body.addLayout(row)

    def reject(self) -> None:  # Esc / window close: only once the key is saved
        if self.saved.isChecked():
            super().reject()


class UnlockDialog(_SecurityDialog):
    """Password (or recovery key) before any case data is shown."""

    def __init__(
        self,
        try_password: Callable[[str], bool],
        try_recovery: Callable[[str], bool],
        parent: QWidget | None = None,
        title: str = "Unlock MECS",
    ) -> None:
        super().__init__(title, self._PASSWORD_INTRO, parent)
        self._try_password, self._try_recovery = try_password, try_recovery
        self._failures = 0
        self._recovery_mode = False
        self._title = title
        self.used_recovery = False
        self.secret = _password_field("Password")
        self.secret.returnPressed.connect(self.submit)
        self.unlock_button = mark_primary(QPushButton("UNLOCK"))
        self.unlock_button.clicked.connect(self.submit)
        self.switch = QPushButton("FORGOT PASSWORD?")
        self.switch.clicked.connect(self._toggle_mode)
        self.body.addWidget(self.secret)
        self.body.addWidget(self.message)
        row = QHBoxLayout()
        row.addWidget(self.switch)
        row.addStretch(1)
        row.addWidget(self.unlock_button)
        self.body.addLayout(row)

    _PASSWORD_INTRO = "Enter your password to open your cases."
    _RECOVERY_INTRO = (
        "Forgot your password? Enter the recovery key you saved when you set up "
        "MECS. You will then choose a new password."
    )

    def _toggle_mode(self) -> None:
        self._recovery_mode = not self._recovery_mode
        recovering = self._recovery_mode
        self.secret.clear()
        self.message.setText("")
        self.title_label.setText(("Forgot password" if recovering else self._title).upper())
        self.intro.setText(self._RECOVERY_INTRO if recovering else self._PASSWORD_INTRO)
        self.secret.setEchoMode(
            QLineEdit.EchoMode.Normal if recovering else QLineEdit.EchoMode.Password
        )
        self.secret.setPlaceholderText(
            "Recovery key, e.g. ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ23-4567"
            if recovering
            else "Password"
        )
        self.switch.setText("BACK TO PASSWORD" if recovering else "FORGOT PASSWORD?")
        self.unlock_button.setText("CONTINUE" if recovering else "UNLOCK")
        self.secret.setFocus()
        self.adjustSize()

    def submit(self) -> None:
        if not self.unlock_button.isEnabled() or not self.secret.text():
            return
        check = self._try_recovery if self._recovery_mode else self._try_password
        if check(self.secret.text()):
            self.used_recovery = self._recovery_mode
            self.accept()
            return
        self._failures += 1
        self.secret.clear()
        wait = lockout_seconds(self._failures)
        what = "recovery key" if self._recovery_mode else "password"
        self.message.setText(f"Wrong {what}." + (f" Try again in {wait} s." if wait else ""))
        if wait:
            self.unlock_button.setEnabled(False)
            self.secret.setEnabled(False)
            QTimer.singleShot(wait * 1000, self._end_lockout)

    def _end_lockout(self) -> None:
        self.unlock_button.setEnabled(True)
        self.secret.setEnabled(True)
        self.secret.setFocus()


class ChangePasswordDialog(_SecurityDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            "Change password",
            "Enter your current password, then the new one twice. Your recovery key "
            "keeps working.",
            parent,
        )
        self.current = _password_field("Current password")
        self.first = _password_field("New password (at least 10 characters)")
        self.second = _password_field("Type the new password again")
        self.ok_button = mark_primary(QPushButton("CHANGE"))
        self.ok_button.setEnabled(False)
        self.ok_button.clicked.connect(self.accept)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        for widget in (self.current, self.first, self.second, self.message):
            self.body.addWidget(widget)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok_button)
        self.body.addLayout(row)
        for field in (self.current, self.first, self.second):
            field.textChanged.connect(self._check)

    def _check(self) -> None:
        problem = password_problem(self.first.text()) if self.first.text() else ""
        if problem is None and self.first.text() != self.second.text():
            problem = "The new passwords do not match." if self.second.text() else ""
        self.message.setText(problem or "")
        self.ok_button.setEnabled(problem is None and bool(self.current.text()))


class ArchivePasswordDialog(_SecurityDialog):
    """Password for one exported archive (confirm=True when exporting)."""

    def __init__(self, confirm: bool, parent: QWidget | None = None) -> None:
        super().__init__(
            "Archive password" if confirm else "Open encrypted archive",
            "The archive is encrypted with this password. Share it with the recipient "
            "separately from the file."
            if confirm
            else "Enter the password this archive was exported with.",
            parent,
        )
        self._confirm = confirm
        self.first = _password_field("Archive password")
        self.second = _password_field("Type it again")
        self.second.setVisible(confirm)
        self.ok_button = mark_primary(QPushButton("EXPORT" if confirm else "OPEN"))
        self.ok_button.setEnabled(False)
        self.ok_button.clicked.connect(self.accept)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        for widget in (self.first, self.second, self.message):
            self.body.addWidget(widget)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok_button)
        self.body.addLayout(row)
        self.first.textChanged.connect(self._check)
        self.second.textChanged.connect(self._check)

    def _check(self) -> None:
        if not self._confirm:
            self.ok_button.setEnabled(bool(self.first.text()))
            return
        problem = password_problem(self.first.text()) if self.first.text() else ""
        if problem is None and self.first.text() != self.second.text():
            problem = "The passwords do not match." if self.second.text() else ""
        self.message.setText(problem or "")
        self.ok_button.setEnabled(problem is None)

    def password(self) -> str:
        return self.first.text()


class ConfirmPasswordDialog(UnlockDialog):
    """"Is it really you?" before a sensitive action (creating or deleting a case).
    Same password check and wrong-password back-off as the unlock screen."""

    def __init__(
        self, verify: Callable[[str], bool], action: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(verify, lambda _key: False, parent, title="Confirm your password")
        self.intro.setText(f"Enter your password to {action}.")
        self.unlock_button.setText("CONFIRM")
        self.switch.setText("CANCEL")  # no recovery here: this only confirms identity
        self.switch.clicked.disconnect()
        self.switch.clicked.connect(self.reject)
