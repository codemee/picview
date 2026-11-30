"""Exercise titlebar drag interaction and native Windows frame messages."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from picview.qt_app import PALETTE
from picview.window_chrome import WindowDragArea
from test_tabs import browser


@pytest.fixture
def drag_area(browser, monkeypatch):
    window, _ = browser
    moves, maximized = [], []
    monkeypatch.setattr(window.windowHandle(), "startSystemMove", lambda: moves.append(True) or True)
    area = WindowDragArea(window, lambda: maximized.append(True))
    window.folder_toolbar.installEventFilter(area)
    yield window, area, moves, maximized
    window.folder_toolbar.removeEventFilter(area)


def test_blank_toolbar_click_keeps_button_hover_and_clicks(drag_area):
    window, area, moves, _ = drag_area
    host = window.folder_toolbar
    QTest.mouseClick(host, Qt.MouseButton.LeftButton, pos=QPoint(host.width() // 2, 17))
    assert not moves
    window.setFocus()
    QTest.mouseMove(window.open_button, window.open_button.rect().center())
    QTest.qWait(30)
    assert window.open_button.underMouse()
    assert window.open_button.grab().toImage().pixelColor(5, 5) == QColor(PALETTE["hover"])
    clicked = []
    window.open_button.clicked.disconnect()
    window.open_button.clicked.connect(lambda: clicked.append(True))
    QTest.mouseClick(window.open_button, Qt.MouseButton.LeftButton)
    assert clicked and not moves


def test_toolbar_move_requires_drag_threshold(drag_area):
    window, area, moves, _ = drag_area
    host = window.folder_toolbar
    start = QPoint(host.width() // 2, 17)
    QTest.mousePress(host, Qt.MouseButton.LeftButton, pos=start)
    assert not moves
    for distance, expected in ((QApplication.startDragDistance() - 1, 0),
                               (QApplication.startDragDistance(), 1),
                               (QApplication.startDragDistance() + 10, 1)):
        position = start + QPoint(distance, 0)
        event = QMouseEvent(QEvent.Type.MouseMove, QPointF(position),
                            QPointF(host.mapToGlobal(position)), Qt.MouseButton.NoButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(host, event)
        assert len(moves) == expected
    QTest.mouseRelease(host, Qt.MouseButton.LeftButton, pos=start)


def test_blank_toolbar_double_click_still_maximizes(drag_area):
    window, area, moves, maximized = drag_area
    host = window.folder_toolbar
    QTest.mouseDClick(host, Qt.MouseButton.LeftButton, pos=QPoint(host.width() // 2, 17))
    assert maximized == [True]
    assert not moves


@pytest.mark.skipif(sys.platform != "win32", reason="Windows native frame")
@pytest.mark.parametrize("scale_factor", ["1", "1.5"])
def test_native_toolbar_frame(tmp_path, scale_factor):
    script = r'''
import ctypes
from ctypes import wintypes
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from picview.qt_app import PicView

app = QApplication([])
window = PicView()
window.show()
QTest.qWait(150)
chrome = window.chrome
assert chrome is not None
user, hwnd = chrome.user, chrome.hwnd
user.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user.SendMessageW.restype = ctypes.c_ssize_t
user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

def assert_client_size():
    client = wintypes.RECT()
    user.GetClientRect(hwnd, ctypes.byref(client))
    scale = window.devicePixelRatioF()
    assert abs(window.width() * scale - client.right) <= 1
    assert abs(window.height() * scale - client.bottom) <= 1
    assert window.centralWidget().size() == window.size()

assert_client_size()

def hit(x, y):
    return user.SendMessageW(hwnd, 0x84, 0, (x & 65535) | ((y & 65535) << 16))

rect = wintypes.RECT()
user.GetWindowRect(hwnd, ctypes.byref(rect))
assert hit(rect.left + 1, (rect.top + rect.bottom) // 2) == 10
assert hit(rect.left + 1, rect.top + 1) == 13
assert hit(rect.right - 1, rect.bottom - 1) == 17
assert hit((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2) == 1
scale = window.devicePixelRatioF()
for width in (1100, 260):
    window.resize(width, 500)
    QTest.qWait(100)
    assert_client_size()
    button = chrome.maximize_button
    point = button.mapTo(window, button.rect().center())
    physical = wintypes.POINT(round(point.x() * scale), round(point.y() * scale))
    user.ClientToScreen(hwnd, ctypes.byref(physical))
    assert hit(physical.x, physical.y) == 9
    assert all(b.isVisible() for b in (chrome.minimize_button, button, chrome.close_button))
    assert chrome.app_icon.isVisible() and not chrome.app_icon.pixmap().isNull()
    assert window.folder_toolbar_host.height() == 42
    assert chrome.app_icon.parentWidget() is window.folder_toolbar_host.parentWidget()
    title_row = chrome.app_icon.parentWidget()
    assert title_row.height() == 42
    for caption in (chrome.minimize_button, button, chrome.close_button):
        assert caption.height() == title_row.height()
        assert caption.width() == 46
        assert caption.y() == 0
    assert chrome.app_icon.size().width() == chrome.app_icon.size().height() == 24
    assert abs(chrome.app_icon.pixmap().deviceIndependentSize().height() - 24) < 1
    assert chrome.app_icon.y() == 9
    assert title_row.height() - chrome.app_icon.geometry().bottom() - 1 == 9
    assert window.folder_toolbar_host.geometry().center().y() == chrome.app_icon.geometry().center().y()
    assert chrome.app_icon.mapTo(window, QPoint()).x() < window.open_button.mapTo(window, QPoint()).x()
    assert chrome.close_button.mapTo(window, QPoint()).x() + chrome.close_button.width() <= window.width()
    # Client starts at the top of the window, with no native caption above it.
    origin = wintypes.POINT(0, 0)
    user.ClientToScreen(hwnd, ctypes.byref(origin))
    user.GetWindowRect(hwnd, ctypes.byref(rect))
    assert origin.y == rect.top
chrome.maximize_button.click()
QTest.qWait(100)
assert window.isMaximized()
assert_client_size()
origin = wintypes.POINT(0, 0)
user.ClientToScreen(hwnd, ctypes.byref(origin))
user.GetWindowRect(hwnd, ctypes.byref(rect))
dpi = user.GetDpiForWindow(hwnd)
assert origin.y == rect.top + user.GetSystemMetricsForDpi(33, dpi) + user.GetSystemMetricsForDpi(92, dpi)
chrome.maximize_button.click()
QTest.qWait(100)
assert not window.isMaximized()
assert_client_size()
chrome.minimize_button.click()
QTest.qWait(100)
assert window.isMinimized()
window.showNormal()
QTest.qWait(100)
assert_client_size()
# Closing must pass through Qt's close event (including unsaved-edit prompts).
window.closeEvent = lambda event: event.ignore()
chrome.close_button.click()
assert window.isVisible()
window.closeEvent = lambda event: event.accept()
chrome.close_button.click()
assert not window.isVisible()
'''
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "QT_QPA_PLATFORM": "windows", "APPDATA": str(tmp_path),
           "QT_SCALE_FACTOR": scale_factor,
           "PYTHONPATH": str(root / "src")}
    result = subprocess.run([sys.executable, "-c", script], cwd=root, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
