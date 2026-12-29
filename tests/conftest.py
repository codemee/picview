import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from picview.qt_app import ImagePane, use_system_palette


CONFIRM_UNSAVED = ImagePane.confirm_unsaved


@pytest.fixture(autouse=True)
def restore_qt_state(monkeypatch):
    """Keep one test's theme, held mouse button and windows from affecting the next.

    Depends on monkeypatch so cleanup runs while the test's settings paths are still patched.
    """
    app = QApplication.instance()
    palette = QPalette(app.palette()) if app else None
    yield
    app = QApplication.instance()
    if app is None:
        return
    # QTest.mouseDClick and unfinished drags leave the button pressed for the whole process.
    if QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
        QTest.mouseRelease(QWidget(), Qt.MouseButton.LeftButton)
    # Hide rather than close: closeEvent would save settings.
    for widget in app.topLevelWidgets():
        if widget.isVisible():
            widget.hide()
    if palette is None:
        palette = QPalette()
    if app.palette() != palette:
        app.setPalette(palette)
        use_system_palette(app)


@pytest.fixture(autouse=True)
def allow_legacy_edit_navigation(monkeypatch):
    """Existing view tests navigate freely; dialog behavior has dedicated tests."""
    monkeypatch.setattr(ImagePane, "confirm_unsaved", lambda self: True)


@pytest.fixture
def real_unsaved_checks(monkeypatch, allow_legacy_edit_navigation):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(ImagePane, "confirm_unsaved", CONFIRM_UNSAVED)
    monkeypatch.setattr(ImagePane, "ask_unsaved_changes", lambda self: QMessageBox.StandardButton.Discard)
