from mecs.ui.main_window import MODULES, MainWindow
from mecs.ui.theme import load_stylesheet


def test_main_window_builds_rail_from_modules(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert window.windowTitle() == "MECS"
    assert window.rail.count() == len(MODULES)
    # rail labels are displayed uppercase (Obsidian Monolith brutalist style)
    assert window.rail.item(0).text() == "EVIDENCE"


def test_stylesheet_loads_and_has_theme_color():
    css = load_stylesheet()
    assert "#000000" in css  # obsidian void background


def test_close_event_stops_worker_threads(qtbot):
    """Closing the app must stop background workers gracefully — destroying a
    live QThread aborts the whole process (SIGABRT on macOS)."""
    window = MainWindow()
    qtbot.addWidget(window)
    calls: list[bool] = []

    class FakeWorkerView:
        def _cleanup_thread(self) -> None:
            calls.append(True)

    window._worker_views = [FakeWorkerView()]
    window.close()
    assert calls == [True]
