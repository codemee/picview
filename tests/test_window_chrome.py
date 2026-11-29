"""Exercise the native frame on Windows; offscreen Qt cannot test nonclient messages."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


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
    assert chrome.app_icon.size().width() == chrome.app_icon.size().height() == 32
    assert abs(chrome.app_icon.pixmap().deviceIndependentSize().height() - 32) < 1
    assert chrome.app_icon.y() == 5
    assert title_row.height() - chrome.app_icon.geometry().bottom() - 1 == 5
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
