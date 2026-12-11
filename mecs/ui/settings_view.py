from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mecs.application.services import Services
from mecs.config import Settings
from mecs.domain.entities import Investigation
from mecs.infrastructure.vault import Vault, VaultCorrupted, WrongPassword, seal, unseal
from mecs.ml.registry import ModelRegistry, friendly_version
from mecs.ui.ml_workspace_view import MLWorkspaceView
from mecs.ui.security_dialogs import ArchivePasswordDialog, ChangePasswordDialog
from mecs.ui.widgets import caption, heading, styled_combo


def _dataset_text(manifest: dict[str, object]) -> str:
    """'78,717 examples · 55,100 for training · 11,811 for testing'."""
    def n(key: str) -> str:
        value = manifest.get(key)
        return f"{value:,}" if isinstance(value, int) else "?"
    text = f"{n('n_examples')} examples"
    if "n_train" in manifest:
        text += f" · {n('n_train')} for training · {n('n_test')} for testing"
    return text


def _field(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "field")
    return label


def _value(mono: bool = False) -> QLabel:
    label = QLabel("")
    label.setProperty("role", "value-mono" if mono else "value")
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setWordWrap(True)
    return label


class SettingsView(QWidget):
    """Application settings: environment facts, classifier selection, backup & recovery."""

    _FIELD_COLUMN_WIDTH = 150

    def __init__(
        self,
        settings: Settings,
        services: Services,
        models_root: Path,
        model_key: bytes | None = None,
        vault: Vault | None = None,
        lock: Callable[[], None] | None = None,
        idle_minutes: int = 10,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._services = services
        self._vault = vault
        self._idle_minutes = idle_minutes
        self._registry = ModelRegistry(models_root, trust_key=model_key)
        self._investigations: list[Investigation] = []

        # ---- value labels (filled by refresh) ------------------------------- #
        self._app_name = _value()
        self._log_level = _value()
        self._data_dir = _value(mono=True)
        self._db_path = _value(mono=True)
        self._inv_count = _value()
        self.security_storage = _value()
        self.security_audit = _value()
        self.security_model = _value()
        self.security_lock = _value()
        self._model_versions = _value()
        self._model_examples = _value()
        self._model_f1 = _value()

        # ---- security controls ----------------------------------------------- #
        self.lock_button = QPushButton("LOCK NOW")
        self.lock_button.setEnabled(lock is not None)
        if lock is not None:
            self.lock_button.clicked.connect(lock)
        self.change_password_button = QPushButton("CHANGE PASSWORD…")
        self.change_password_button.setEnabled(vault is not None)
        self.change_password_button.clicked.connect(self._on_change_password_clicked)
        self.security_status = QLabel("")
        self.security_status.setObjectName("placeholder")
        self.security_status.setVisible(False)
        security_row = QHBoxLayout()
        security_row.setSpacing(10)
        security_row.addStretch(1)
        security_row.addWidget(self.change_password_button)
        security_row.addWidget(self.lock_button)

        # ---- classifier controls -------------------------------------------- #
        self.model_combo = styled_combo()
        self.set_active_button = QPushButton("SET ACTIVE")
        self.set_active_button.clicked.connect(self._on_set_active_clicked)
        self.model_status = QLabel("")
        self.model_status.setObjectName("placeholder")
        self.model_status.setVisible(False)  # shown only when it has something to say
        model_row = QHBoxLayout()
        model_row.setSpacing(10)
        model_row.addWidget(self.model_combo, stretch=1)
        model_row.addWidget(self.set_active_button)

        # ---- models workspace (hidden by default, shown on demand) ---------- #
        self.models_toggle = QPushButton("SHOW")
        self.models_toggle.setCheckable(True)
        self.models_toggle.toggled.connect(self._on_models_toggled)
        self.models_panel = MLWorkspaceView(models_root, model_key=model_key)
        self.models_panel.setVisible(False)
        models_heading_row = QHBoxLayout()
        models_heading_row.setSpacing(10)
        models_heading_row.addWidget(heading("Models"))
        models_heading_row.addStretch(1)
        models_heading_row.addWidget(self.models_toggle)

        # ---- backup & recovery controls -------------------------------------- #
        self.investigation_combo = styled_combo()
        self.export_button = QPushButton("EXPORT SELECTED…")
        self.export_button.clicked.connect(self._on_export_clicked)
        self.import_button = QPushButton("IMPORT ARCHIVE…")
        self.import_button.clicked.connect(self._on_import_clicked)
        self.backup_status = QLabel("")
        self.backup_status.setObjectName("placeholder")
        backup_row = QHBoxLayout()
        backup_row.setSpacing(10)
        backup_row.addWidget(self.investigation_combo, stretch=1)
        backup_row.addWidget(self.export_button)
        backup_row.addWidget(self.import_button)

        # ---- assembly ---------------------------------------------------------- #
        content = QVBoxLayout()
        content.setSpacing(10)
        content.addWidget(heading("Settings"))
        content.addSpacing(6)
        content.addLayout(
            self._section(
                "Application",
                [
                    ("Name", self._app_name),
                    ("Log level", self._log_level),
                    ("Data directory", self._data_dir),
                    ("Encrypted store", self._db_path),
                ],
            )
        )
        content.addSpacing(14)
        content.addLayout(
            self._section(
                "Case data",
                [("Investigations", self._inv_count)],
            )
        )
        content.addSpacing(14)
        content.addLayout(
            self._section(
                "Security",
                [
                    ("Storage", self.security_storage),
                    ("Audit trail", self.security_audit),
                    ("Relation model", self.security_model),
                    ("Auto-lock", self.security_lock),
                ],
            )
        )
        content.addLayout(security_row)
        content.addWidget(self.security_status)
        content.addSpacing(14)
        content.addWidget(heading("Relation classifier"))
        content.addLayout(model_row)
        content.addWidget(self.model_status)
        content.addLayout(
            self._rows(
                [
                    ("Available versions", self._model_versions),
                    ("Dataset", self._model_examples),
                    ("Macro / micro F1", self._model_f1),
                ]
            )
        )
        content.addSpacing(14)
        content.addLayout(models_heading_row)
        content.addWidget(self.models_panel)
        content.addSpacing(14)
        content.addWidget(heading("Backup & recovery"))
        content.addWidget(
            caption("Export the selected case as a portable archive, or restore one.")
        )
        content.addLayout(backup_row)
        content.addWidget(self.backup_status)
        content.addStretch(1)

        content_box = QWidget()
        content_box.setLayout(content)
        content_box.setMaximumWidth(760)

        # The page scrolls; opening Models must never stretch the window
        # taller than the screen.
        page = QWidget()
        page_layout = QHBoxLayout(page)
        page_layout.setContentsMargins(18, 16, 18, 16)
        page_layout.addWidget(content_box, stretch=1)
        scroll = QScrollArea()
        scroll.setWidget(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.refresh()
        self.refresh_investigations()
        self.refresh_models()

    def _rows(self, rows: list[tuple[str, QLabel]]) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        grid.setColumnMinimumWidth(0, self._FIELD_COLUMN_WIDTH)
        grid.setColumnStretch(1, 1)
        for row, (name, value_label) in enumerate(rows):
            grid.addWidget(_field(name), row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value_label, row, 1)
        return grid

    def _section(self, title: str, rows: list[tuple[str, QLabel]]) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(8)
        box.addWidget(heading(title))
        box.addLayout(self._rows(rows))
        return box

    # ---- info panel -------------------------------------------------------- #
    def info_text(self) -> str:
        s = self._settings
        lines = [
            "Application",
            f"  Name: {s.app_name}",
            f"  Log level: {s.log_level}",
            "",
            "Storage",
            f"  Data directory: {s.data_dir}",
            f"  Encrypted store: {s.vault_path}",
            "",
            "Data",
            f"  Investigations: {len(self._services.list_investigations())}",
            "",
            "Security",
            f"  Storage: {self._storage_text()}",
            f"  Audit trail: {self._audit_text()}",
            f"  Relation model: {self._model_trust_text()}",
            "",
            "Relation classifier",
        ]
        report = self._registry.active_report()
        if report is None:
            lines.append("  No trained model yet. Run:  python -m mecs.ml.train")
        else:
            metrics = report["metrics"]
            manifest = report["manifest"]
            lines += [
                f"  Active model: {friendly_version(report['version'])}",
                f"  Available versions: {len(self._registry.versions())}",
                f"  Trained on: {manifest.get('n_examples', '?')} examples",
                f"  macro F1: {metrics.get('macro_f1', '?')}",
                f"  micro F1: {metrics.get('micro_f1', '?')}",
            ]
        return "\n".join(lines)

    def refresh(self) -> None:
        s = self._settings
        self._app_name.setText(s.app_name)
        self._log_level.setText(s.log_level)
        self._data_dir.setText(str(s.data_dir))
        self._db_path.setText(str(s.vault_path))
        self._inv_count.setText(str(len(self._services.list_investigations())))
        self.security_storage.setText(self._storage_text())
        self.security_audit.setText(self._audit_text())
        self.security_model.setText(self._model_trust_text())
        self.security_lock.setText(
            f"After {self._idle_minutes} minutes of inactivity · LOCK NOW or Ctrl+L any time"
            if self._vault is not None
            else "Off"
        )
        report = self._registry.active_report()
        if report is None:
            self._model_versions.setText("0")
            self._model_examples.setText("—")
            self._model_f1.setText("—")
            self._set_model_status("No trained model yet — train one in Models.")
        else:
            metrics = report["metrics"]
            manifest = report["manifest"]
            self._model_versions.setText(str(len(self._registry.versions())))
            self._model_examples.setText(_dataset_text(manifest))
            self._model_f1.setText(
                f"{metrics.get('macro_f1', '?')} / {metrics.get('micro_f1', '?')}"
            )

    # ---- security status ---------------------------------------------------- #
    def _storage_text(self) -> str:
        if self._vault is None:
            return "Not encrypted"
        return f"Encrypted (AES-256-GCM) · {self._settings.vault_path.name}"

    def _audit_text(self) -> str:
        audit = self._services.audit
        entries = getattr(audit, "entries", None)
        verify = getattr(audit, "verify", None)
        count = len(entries()) if callable(entries) else 0
        if not callable(verify):
            return f"{count} actions"
        bad = verify()
        return f"Intact · {count} actions" if bad is None else (
            f"ALTERED at entry {bad} — the record was changed outside MECS"
        )

    def _model_trust_text(self) -> str:
        active = self._registry.active_version()
        if active is None:
            return "No trained model"
        if self._registry.is_trusted(active):
            return "Verified"
        return "Not loaded — failed its integrity check"

    def _on_change_password_clicked(self) -> None:
        if self._vault is None:
            return
        dialog = ChangePasswordDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.security_status.setVisible(True)
        try:
            self._vault.change_password(dialog.current.text(), dialog.first.text())
        except WrongPassword:
            self.security_status.setText("The current password was wrong. Nothing changed.")
            return
        self._services.audit.record("change_password")
        self.security_status.setText("Password changed. Your recovery key still works.")
        self.refresh()

    def refresh_models(self) -> None:
        active = self._registry.active_version()
        self.model_combo.clear()
        for version in reversed(self._registry.versions()):  # most recent first
            self.model_combo.addItem(friendly_version(version), version)
        if active is not None:
            index = self.model_combo.findData(active)
            if index >= 0:
                self.model_combo.setCurrentIndex(index)
        self.set_active_button.setEnabled(self.model_combo.count() > 0)

    def _set_model_status(self, text: str) -> None:
        self.model_status.setText(text)
        self.model_status.setVisible(bool(text))

    def set_active_model(self, version: str) -> None:
        self._registry.set_active(version)
        self.refresh()
        self.refresh_models()
        self.models_panel.refresh()
        self._set_model_status(
            f"Active model set ({friendly_version(version)}). Restart to apply it to "
            "the live engine."
        )

    def refresh_investigations(self) -> None:
        self._investigations = self._services.list_investigations()
        self.investigation_combo.clear()
        for inv in self._investigations:
            self.investigation_combo.addItem(inv.name, inv.id)
        self.refresh()

    # ---- backup & recovery (testable, dialog-free) ------------------------- #
    def export_to(self, investigation_id: int, path: Path, password: str) -> Path:
        """Write the case as an encrypted ``.mecsx`` archive (its own password)."""
        archive = self._services.export_investigation(investigation_id)
        data = json.dumps(archive, ensure_ascii=False).encode("utf-8")
        path = Path(path)
        if path.suffix != ".mecsx":
            path = path.with_suffix(".mecsx")
        path.write_bytes(seal(data, password))
        return path

    def import_from(self, path: Path, password: str | None = None) -> Investigation:
        """Restore a case from ``.mecsx`` (password needed) or from a legacy
        unencrypted ``.json`` archive."""
        path = Path(path)
        if path.suffix == ".mecsx":
            if password is None:
                raise WrongPassword
            archive = json.loads(unseal(path.read_bytes(), password))
        else:
            archive = json.loads(path.read_text(encoding="utf-8"))
        restored = self._services.import_investigation_archive(archive)
        self.refresh()
        self.refresh_investigations()
        return restored

    # ---- handlers ---------------------------------------------------------- #
    def _on_models_toggled(self, checked: bool) -> None:
        self.models_toggle.setText("HIDE" if checked else "SHOW")
        self.models_panel.setVisible(checked)

    def _on_set_active_clicked(self) -> None:
        version = self.model_combo.currentData()
        if version is None:
            self._set_model_status("No trained model to select.")
            return
        self.set_active_model(version)

    def _on_export_clicked(self) -> None:
        inv_id = self.investigation_combo.currentData()
        if inv_id is None:
            self.backup_status.setText("No investigation to export.")
            return
        ask = ArchivePasswordDialog(confirm=True, parent=self)
        if ask.exec() != QDialog.DialogCode.Accepted:
            return
        name = self.investigation_combo.currentText().replace(" ", "_")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export investigation", f"{name}.mecsx", "MECS encrypted archive (*.mecsx)"
        )
        if not path_str:
            return
        written = self.export_to(inv_id, Path(path_str), ask.password())
        self.backup_status.setText(
            f"Exported {written.name} (encrypted). Share its password separately."
        )

    def _on_import_clicked(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Import investigation", "", "MECS archive (*.mecsx *.json)"
        )
        if not path_str:
            return
        path = Path(path_str)
        password: str | None = None
        if path.suffix == ".mecsx":
            ask = ArchivePasswordDialog(confirm=False, parent=self)
            if ask.exec() != QDialog.DialogCode.Accepted:
                return
            password = ask.password()
        else:
            QMessageBox.warning(
                self,
                "Unencrypted archive",
                "This archive is not encrypted: anyone who had the file could read "
                "it. It will be imported into your encrypted store.",
            )
        try:
            restored = self.import_from(path, password)
        except WrongPassword:
            self.backup_status.setText("Wrong archive password. Nothing was imported.")
            return
        except (VaultCorrupted, ValueError) as exc:
            self.backup_status.setText(f"Could not import {path.name}: {exc}")
            return
        self.backup_status.setText(f"Imported “{restored.name}”")
