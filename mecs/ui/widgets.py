"""Small shared UI helpers so every view uses one visual vocabulary."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QListView,
    QPushButton,
    QStyledItemDelegate,
)


def motion_enabled() -> bool:
    """Whether UI animations should run.

    Off under the headless ``offscreen`` platform (tests / screenshot renders):
    animations there only risk teardown crashes and never get seen. Also acts
    as a single reduced-motion switch for the whole console.
    """
    if QApplication.instance() is None:
        return False
    return QApplication.platformName() != "offscreen"


def heading(text: str) -> QLabel:
    """Panel title: uppercase, tracked, silver — the brutalist section label."""
    label = QLabel(text.upper())
    label.setProperty("role", "h1")
    return label


def caption(text: str) -> QLabel:
    """Muted caption under a heading or beside a control."""
    label = QLabel(text)
    label.setProperty("role", "caption")
    return label


def mark_primary(button: QPushButton) -> QPushButton:
    """Mark the one main action of a view (accent-tinted button)."""
    button.setProperty("primary", True)
    return button


def styled_combo(combo: QComboBox | None = None, visible_items: int = 12) -> QComboBox:
    """A combo box whose list drops down *below* it as a styled list.

    macOS otherwise shows its native menu: it jumps over the box, adds scroll
    arrows and ignores the theme. A plain list view + item delegate lets the
    stylesheet's ``::item`` padding apply, and ``combobox-popup: 0`` (in the
    theme) keeps the list under the box.
    """
    combo = combo or QComboBox()
    combo.setView(QListView())
    combo.setItemDelegate(QStyledItemDelegate(combo))
    combo.setMaxVisibleItems(visible_items)
    return combo
