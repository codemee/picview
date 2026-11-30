"""Windows toolbar caption with native resize borders and Snap Layout hit testing."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QToolButton, QWidget


def enabled():
    return sys.platform == "win32" and QApplication.platformName() == "windows"


def application_icon_pixmap(size, device_pixel_ratio):
    # Use the same raster asset shipped in desktop bundles, including offscreen
    # smoke checks where the native Windows caption itself is disabled.
    icon = QIcon(str(Path(__file__).parent / "assets" / "picview-icon.png"))
    return icon.pixmap(QSize(size, size), device_pixel_ratio)


class CaptionButton(QToolButton):
    def __init__(self, chrome, kind, action):
        super().__init__(chrome.window)
        self.chrome, self.kind = chrome, kind
        self.native_hover = False
        self.setFixedSize(46, 42)
        self.clicked.connect(action)
        self.setAccessibleName(kind)
        self.setToolTip(kind if kind != "Maximize" else "")

    def paintEvent(self, event):
        painter = QPainter(self)
        hover = self.underMouse() or self.native_hover
        dark = self.palette().window().color().lightness() < 128
        hover_color = QColor("#c42b1c") if self.kind == "Close" else QColor("#3a3a3a" if dark else "#e5e5e5")
        if hover:
            painter.fillRect(self.rect(), hover_color)
        painter.setPen(QPen(QColor("white") if hover and self.kind == "Close" else self.palette().windowText().color(), 1))
        x, y = self.width() // 2, self.height() // 2
        if self.kind == "Minimize":
            painter.drawLine(x - 5, y, x + 5, y)
        elif self.kind == "Close":
            painter.drawLine(x - 5, y - 5, x + 5, y + 5)
            painter.drawLine(x + 5, y - 5, x - 5, y + 5)
        elif self.chrome.window.isMaximized():
            painter.drawRect(x - 3, y - 5, 8, 8)
            painter.fillRect(x - 5, y - 3, 8, 8, hover_color if hover else self.palette().window().color())
            painter.drawRect(x - 5, y - 3, 8, 8)
        else:
            painter.drawRect(x - 5, y - 5, 10, 10)


class WindowDragArea(QObject):
    """Start a native move only after a press becomes an actual drag."""
    def __init__(self, window, toggle_maximized):
        super().__init__(window)
        self.window = window
        self.toggle_maximized = toggle_maximized
        self.press_position = None

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
            self.press_position = None
            self.toggle_maximized()
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.press_position = event.globalPosition().toPoint()
            return True
        if event.type() == QEvent.Type.MouseMove and self.press_position is not None:
            if not event.buttons() & Qt.MouseButton.LeftButton:
                self.press_position = None
                return False
            distance = (event.globalPosition().toPoint() - self.press_position).manhattanLength()
            if distance >= QApplication.startDragDistance():
                self.press_position = None
                self.window.windowHandle().startSystemMove()
            return True
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            pressed = self.press_position is not None
            self.press_position = None
            return pressed
        return False


class WindowsChrome(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.hwnd = None
        self.pressed = False
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        signatures = {
            "DefWindowProcW": ([wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t),
            "GetWindowLongPtrW": ([wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t),
            "SetWindowLongPtrW": ([wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t),
            "SetWindowPos": ([wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT], wintypes.BOOL),
            "GetWindowRect": ([wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            "ScreenToClient": ([wintypes.HWND, ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
            "GetCursorPos": ([ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
            "GetDpiForWindow": ([wintypes.HWND], wintypes.UINT),
            "GetSystemMetricsForDpi": ([ctypes.c_int, wintypes.UINT], ctypes.c_int),
            "IsZoomed": ([wintypes.HWND], wintypes.BOOL),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.user, name)
            function.argtypes, function.restype = args, result
        # Keep Qt's native frame accounting. FramelessWindowHint makes Qt use
        # the outer window size even though WM_NCCALCSIZE retains resize borders.
        window.installEventFilter(self)
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.check_hover)

    def mount(self, host, tool):
        # A separate fixed area keeps caption controls out of toolbar overflow.
        outer = host.parentWidget().layout()
        index = outer.indexOf(host)
        outer.removeWidget(host)
        title_row = QWidget(host.parentWidget())
        title_row.setFixedHeight(42)
        title_layout = QHBoxLayout(title_row)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(0)
        self.app_icon = QLabel(title_row)
        self.app_icon.setFixedSize(24, 24)
        self.app_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.app_icon.setPixmap(application_icon_pixmap(24, self.window.devicePixelRatioF()))
        self.app_icon.setAccessibleName("PicView")
        self.app_icon.setToolTip("PicView")
        self.app_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        title_layout.addWidget(self.app_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        title_layout.addWidget(host, 1, Qt.AlignmentFlag.AlignVCenter)
        outer.insertWidget(index, title_row)
        self.minimize_button = CaptionButton(self, "Minimize", self.window.showMinimized)
        self.maximize_button = CaptionButton(self, "Maximize", self.toggle_maximized)
        self.close_button = CaptionButton(self, "Close", self.window.close)
        for button in (self.minimize_button, self.maximize_button, self.close_button):
            title_layout.addWidget(button)
        self.drag_area = WindowDragArea(self.window, self.toggle_maximized)
        for widget in (title_row, host, tool):
            widget.installEventFilter(self.drag_area)

    def install(self):
        hwnd = int(self.window.winId())
        if self.hwnd == hwnd:
            return
        self.hwnd = hwnd
        # WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
        style = self.user.GetWindowLongPtrW(hwnd, -16) | 0x00CF0000
        self.user.SetWindowLongPtrW(hwnd, -16, style)
        self.user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0037)

    def toggle_maximized(self):
        self.window.showNormal() if self.window.isMaximized() else self.window.showMaximized()
        self.maximize_button.update()

    def refresh_labels(self):
        zh = self.window.lang == "zh"
        for button, en, chinese in (
            (self.minimize_button, "Minimize", "最小化"),
            (self.maximize_button, "Restore" if self.window.isMaximized() else "Maximize",
             "還原" if self.window.isMaximized() else "最大化"),
            (self.close_button, "Close", "關閉"),
        ):
            button.setAccessibleName(chinese if zh else en)
            if button is not self.maximize_button: button.setToolTip(button.accessibleName())
            button.update()

    def eventFilter(self, watched, event):
        if watched is self.window:
            if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "maximize_button"):
                self.refresh_labels()
            return False
        return False

    def over_maximize(self, x, y):
        if not hasattr(self, "maximize_button") or not self.maximize_button.isVisible():
            return False
        point = wintypes.POINT(x, y)
        self.user.ScreenToClient(self.hwnd, ctypes.byref(point))
        scale = self.window.devicePixelRatioF()
        position = self.maximize_button.mapTo(self.window, QPoint())
        return (position.x() * scale <= point.x < (position.x() + self.maximize_button.width()) * scale
                and position.y() * scale <= point.y < (position.y() + self.maximize_button.height()) * scale)

    def check_hover(self):
        point = wintypes.POINT()
        self.user.GetCursorPos(ctypes.byref(point))
        hover = self.over_maximize(point.x, point.y)
        self.maximize_button.native_hover = hover
        self.maximize_button.update()
        if not hover:
            self.timer.stop()
            self.pressed = False

    def native_event(self, event_type, message):
        if bytes(event_type) not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return None
        msg = wintypes.MSG.from_address(int(message))
        if self.window.isFullScreen():
            return None
        if msg.message == 0x0083:  # WM_NCCALCSIZE
            if msg.wParam:
                # rgrc[0] is the first RECT in NCCALCSIZE_PARAMS.
                rect = wintypes.RECT.from_address(msg.lParam)
                top = rect.top
                self.user.DefWindowProcW(msg.hWnd, msg.message, msg.wParam, msg.lParam)
                if self.user.IsZoomed(msg.hWnd):
                    dpi = self.user.GetDpiForWindow(msg.hWnd)
                    top += self.user.GetSystemMetricsForDpi(33, dpi) + self.user.GetSystemMetricsForDpi(92, dpi)
                rect.top = top
            return True, 0
        if msg.message == 0x0084 and self.hwnd:  # WM_NCHITTEST; signed screen coordinates
            x = ctypes.c_short(msg.lParam & 0xffff).value
            y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
            if not self.user.IsZoomed(msg.hWnd):
                rect = wintypes.RECT()
                self.user.GetWindowRect(msg.hWnd, ctypes.byref(rect))
                scale = self.user.GetDpiForWindow(msg.hWnd) / 96
                edge, corner = round(6 * scale), round(12 * scale)
                left, right = x < rect.left + edge, x >= rect.right - edge
                top, bottom = y < rect.top + edge, y >= rect.bottom - edge
                near_left, near_right = x < rect.left + corner, x >= rect.right - corner
                near_top, near_bottom = y < rect.top + corner, y >= rect.bottom - corner
                if (left and near_top) or (top and near_left): return True, 13
                if (right and near_top) or (top and near_right): return True, 14
                if (left and near_bottom) or (bottom and near_left): return True, 16
                if (right and near_bottom) or (bottom and near_right): return True, 17
                if left: return True, 10
                if right: return True, 11
                if top: return True, 12
                if bottom: return True, 15
            return True, 9 if self.over_maximize(x, y) else 1
        if msg.message == 0x00A0 and msg.wParam == 9:  # WM_NCMOUSEMOVE / HTMAXBUTTON
            self.maximize_button.native_hover = True
            self.maximize_button.update()
            self.timer.start()
            # Let Windows process the hover to display Snap Layouts.
            return True, self.user.DefWindowProcW(msg.hWnd, msg.message, msg.wParam, msg.lParam)
        if msg.message == 0x00A1 and msg.wParam == 9:
            self.pressed = True
            return True, 0
        if msg.message == 0x00A2 and msg.wParam == 9:
            if self.pressed:
                self.pressed = False
                QTimer.singleShot(0, self, self.toggle_maximized)
            return True, 0
        return None
