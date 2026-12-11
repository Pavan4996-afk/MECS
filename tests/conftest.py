"""Shared test configuration.

Forces Qt's offscreen platform so the suite runs headless and deterministically,
and lets pytest-qt own the single QApplication instance (tests must use the
``qapp`` / ``qtbot`` fixtures rather than creating a QApplication directly).
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
