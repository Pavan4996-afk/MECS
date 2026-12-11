from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from mecs.ui.conclusion_view import ConclusionView
from mecs.ui.entities_view import EntitiesView
from mecs.ui.evidence_view import EvidenceView
from mecs.ui.graph_view import GraphView
from mecs.ui.icons import module_icon
from mecs.ui.reports_view import ReportsView
from mecs.ui.search_view import SearchView
from mecs.ui.security_dialogs import (
    ConfirmPasswordDialog,
    CreatePasswordDialog,
    UnlockDialog,
)
from mecs.ui.settings_view import SettingsView
from mecs.ui.timeline_view import TimelineView
from mecs.ui.widgets import motion_enabled, styled_combo

if TYPE_CHECKING:
    from mecs.application.services import Services
    from mecs.config import Settings
    from mecs.domain.entities import Investigation
    from mecs.infrastructure.encrypted_db import EncryptedDatabase
    from mecs.infrastructure.vault import Vault

MODULES: list[str] = [
    "Evidence",
    "Entities",
    "Graph",
    "Timeline",
    "Conclusion",
    "Reports",
    "Settings",
]


class CaseView(Protocol):
    """A workspace page scoped to the globally selected case."""

    def set_investigation(self, investigation_id: int | None) -> None: ...


class MainWindow(QMainWindow):
    def __init__(
        self,
        services: Services | None = None,
        models_root: Path | None = None,
        settings: Settings | None = None,
        vault: Vault | None = None,
        database: EncryptedDatabase | None = None,
        idle_minutes: int = 10,
    ) -> None:
        super().__init__()
        self._vault = vault
        self._database = database
        self.setWindowTitle("MECS")
        self.resize(1200, 760)
        self._services = services

        self.rail = QListWidget()
        self.rail.setObjectName("rail")
        self.rail.setFixedWidth(176)
        self.rail.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rail.setFrameShape(QFrame.Shape.NoFrame)
        self.rail.setIconSize(QSize(18, 18))
        # Display names are uppercase (brutalist), but routing keys stay
        # canonical (Title case) via the row index.
        for module in MODULES:
            self.rail.addItem(QListWidgetItem(module_icon(module), module.upper()))

        self.workspace = QStackedWidget()
        placeholder = QLabel("Select a module to begin.")
        placeholder.setObjectName("placeholder")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.workspace.addWidget(placeholder)

        # The case is global context: one selector in the top bar drives every
        # case-scoped page, so switching modules never changes which case you see.
        self.case_combo = styled_combo(visible_items=16)  # every case, no scrolling
        self.case_combo.setObjectName("caseSelector")
        self.case_combo.setMinimumWidth(180)
        self.case_combo.setMaximumWidth(340)
        self.case_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents  # fits the longest case name
        )
        self.new_case_button = QPushButton("+ NEW CASE")
        self.new_case_button.setObjectName("topbarAction")
        self.delete_case_button = QPushButton("DELETE CASE")
        self.delete_case_button.setObjectName("topbarDanger")
        self.search_box = QLineEdit()
        self.search_box.setObjectName("search")
        self.search_box.setPlaceholderText("SEARCH  //  EVIDENCE · ENTITIES · RELATIONSHIPS")

        self._module_pages: dict[str, int] = {}
        self._case_views: list[CaseView] = []
        # Views that own a background QThread. On close each must be stopped —
        # destroying a still-running QThread aborts the whole process.
        self._worker_views: list[object] = []
        self._settings_view: SettingsView | None = None
        self._search_index: int | None = None
        if services is not None:
            evidence_view = EvidenceView(services)
            evidence_view.data_changed.connect(self._broadcast_case)
            self._module_pages["Evidence"] = self.workspace.addWidget(evidence_view)
            entities_view = EntitiesView(services)
            self._module_pages["Entities"] = self.workspace.addWidget(entities_view)
            graph_view = GraphView(services)
            self._module_pages["Graph"] = self.workspace.addWidget(graph_view)
            timeline_view = TimelineView(services)
            self._module_pages["Timeline"] = self.workspace.addWidget(timeline_view)
            conclusion_view = ConclusionView(services)
            self._module_pages["Conclusion"] = self.workspace.addWidget(conclusion_view)
            reports_view = ReportsView(services)
            self._module_pages["Reports"] = self.workspace.addWidget(reports_view)
            self._case_views = [
                evidence_view,
                entities_view,
                graph_view,
                timeline_view,
                conclusion_view,
                reports_view,
            ]
            self._worker_views.append(graph_view)
            resolved_models_root = models_root or (Path.home() / ".mecs" / "models")
            if settings is not None:
                self._settings_view = SettingsView(
                    settings,
                    services,
                    resolved_models_root,
                    model_key=vault.subkey("model-integrity") if vault is not None else None,
                    vault=vault,
                    lock=self.lock,
                    idle_minutes=idle_minutes,
                )
                self._module_pages["Settings"] = self.workspace.addWidget(self._settings_view)
                self._worker_views.append(self._settings_view.models_panel)
            self.search_view = SearchView(services)
            self._search_index = self.workspace.addWidget(self.search_view)
            self.search_box.returnPressed.connect(self._on_search)
            self.case_combo.currentIndexChanged.connect(self._on_case_changed)
            self.new_case_button.clicked.connect(self._on_new_case)
            self.delete_case_button.clicked.connect(self._on_delete_case)
        else:
            self.search_box.setEnabled(False)
            self.case_combo.setEnabled(False)
            self.new_case_button.setEnabled(False)
            self.delete_case_button.setEnabled(False)

        self.rail.currentRowChanged.connect(self._on_module_changed)
        self.rail.setCurrentRow(0)

        topbar = QWidget()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(52)
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(18, 0, 18, 0)
        brand = QLabel("MECS")
        brand.setObjectName("brand")
        brand_dot = QLabel("▪")
        brand_dot.setObjectName("brandDot")
        topbar_layout.addWidget(brand)
        topbar_layout.addSpacing(2)
        topbar_layout.addWidget(brand_dot)
        topbar_layout.addSpacing(16)
        topbar_layout.addWidget(self.case_combo)
        topbar_layout.addSpacing(4)
        topbar_layout.addWidget(self.new_case_button)
        topbar_layout.addWidget(self.delete_case_button)
        topbar_layout.addStretch(1)
        self.search_box.setFixedHeight(32)
        self.search_box.setFixedWidth(420)
        topbar_layout.addWidget(self.search_box)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        body_layout.addWidget(self.rail)
        body_layout.addWidget(self.workspace, stretch=1)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(topbar)
        layout.addWidget(body, stretch=1)
        self.setCentralWidget(central)

        if services is not None:
            self.refresh_investigations()

        # ---- auto-lock: any input restarts the clock; idle → lock ---------------- #
        self.is_locked = False
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.setInterval(idle_minutes * 60 * 1000)
        self._idle_timer.timeout.connect(self.lock)
        if vault is not None:
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)  # removed automatically when the window goes
            self._idle_timer.start()
            lock_action = QAction("Lock", self)
            lock_action.setShortcut(QKeySequence("Ctrl+L"))  # ⌘L on macOS
            lock_action.triggered.connect(self.lock)
            self.addAction(lock_action)

    _ACTIVITY = frozenset(
        {
            QEvent.Type.KeyPress,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseMove,
            QEvent.Type.Wheel,
        }
    )

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:  # noqa: N802
        if event is not None and event.type() in self._ACTIVITY and not self.is_locked:
            self._idle_timer.start()
        return False

    def lock(self) -> None:
        """Hide every case and require the password before showing them again."""
        if self._vault is None or self.is_locked:
            return
        self.is_locked = True
        self._idle_timer.stop()
        central = self.centralWidget()
        if central is not None:
            central.setVisible(False)  # nothing readable behind the dialog
        vault = self._vault
        dialog = UnlockDialog(
            vault.verify_password, vault.verify_recovery, self, title="MECS is locked"
        )
        unlocked = dialog.exec() == QDialog.DialogCode.Accepted
        if unlocked and dialog.used_recovery:  # "Forgot password?": choose a new one
            choose = CreatePasswordDialog(self, reset=True)
            unlocked = choose.exec() == QDialog.DialogCode.Accepted
            if unlocked:
                vault.reset_password(choose.password())
                if self._services is not None:
                    self._services.audit.record("password_reset_with_recovery_key")
        if unlocked:
            if central is not None:
                central.setVisible(True)
            self.is_locked = False
            self._idle_timer.start()
        else:
            self.close()  # closing the lock screen quits MECS (data is saved on close)

    # ---- global case context ------------------------------------------------ #
    @property
    def current_investigation_id(self) -> int | None:
        data = self.case_combo.currentData()
        return int(data) if data is not None else None

    def refresh_investigations(self, select_id: int | None = None) -> None:
        """Refill the case selector, keeping (or setting) the selection."""
        if self._services is None:
            return
        investigations = self._services.list_investigations()
        target = select_id if select_id is not None else self.case_combo.currentData()
        self.case_combo.blockSignals(True)
        self.case_combo.clear()
        for inv in investigations:
            self.case_combo.addItem(inv.name, inv.id)
        index = self.case_combo.findData(target)
        if index < 0 and investigations:
            index = 0
        self.case_combo.setCurrentIndex(index)
        self.case_combo.blockSignals(False)
        self._broadcast_case()
        if self._settings_view is not None:
            self._settings_view.refresh_investigations()

    def add_investigation(self, name: str, description: str = "") -> Investigation:
        inv = self._services.create_investigation(name, description)  # type: ignore[union-attr]
        self.refresh_investigations(select_id=inv.id)
        return inv

    def closeEvent(self, event):  # noqa: N802
        """Stop every background worker before the widgets are torn down —
        a QThread destroyed while still running aborts the process (SIGABRT)."""
        for view in self._worker_views:
            cleanup = getattr(view, "_cleanup_thread", None)
            if callable(cleanup):
                cleanup()
        if self._database is not None:
            self._database.save()  # the final state is encrypted to disk
        super().closeEvent(event)

    def _broadcast_case(self) -> None:
        inv_id = self.current_investigation_id
        for view in self._case_views:
            view.set_investigation(inv_id)

    def _on_case_changed(self, _index: int) -> None:
        self._broadcast_case()

    def _confirm_password(self, action: str) -> bool:
        """Ask for the password before a sensitive action. Without a vault (tests
        that build a window on a plain database) there is nothing to confirm."""
        if self._vault is None:
            return True
        dialog = ConfirmPasswordDialog(self._vault.verify_password, action, self)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _on_new_case(self) -> None:
        if self._services is None or not self._confirm_password("create a new case"):
            return
        name, ok = QInputDialog.getText(self, "New case", "Case name:")
        if ok and name.strip():
            inv = self.add_investigation(name.strip())
            self._services.audit.record(
                "create_investigation", investigation_id=inv.id, name=inv.name
            )

    def _on_delete_case(self) -> None:
        inv_id = self.current_investigation_id
        if inv_id is None or self._services is None:
            return
        name = self.case_combo.currentText()
        confirm = QMessageBox.question(
            self,
            "Delete case",
            f"Delete the case “{name}” and all of its evidence, entities, and "
            "relationships?\nThis cannot be undone.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        if not self._confirm_password(f"delete the case “{name}”"):
            return
        self._services.delete_investigation(inv_id)
        self.refresh_investigations()

    # ---- navigation ---------------------------------------------------------- #
    def _show_page(self, index: int) -> None:
        """Switch workspace pages with a brief cross-fade so views don't snap."""
        if index == self.workspace.currentIndex():
            return
        self.workspace.setCurrentIndex(index)
        page = self.workspace.currentWidget()
        if page is None or not motion_enabled():
            return
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(170)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        # drop the effect once done so complex pages (the graph) render normally
        anim.finished.connect(lambda p=page: p.setGraphicsEffect(None))
        self._page_anim = anim
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def _on_module_changed(self, row: int) -> None:
        # Route by row so the uppercase display labels stay decoupled from the
        # canonical module keys. row < 0 means the rail was cleared (search view).
        if not (0 <= row < len(MODULES)):
            return
        self._show_page(self._module_pages.get(MODULES[row], 0))

    def _on_search(self) -> None:
        if self._search_index is None:
            return
        case_id = self.current_investigation_id
        scope = self.case_combo.currentText() if case_id is not None else ""
        self.search_view.run_search(self.search_box.text(), case_id, scope)
        self._show_page(self._search_index)
        self.rail.setCurrentRow(-1)
