"""macOS title bar shared with the main toolbar.

The native title bar stays (traffic lights, resize, green button) but becomes
transparent, and Qt content extends under it. An empty unifiedCompact NSToolbar
lets AppKit place the traffic lights; their frames are never moved manually.
No PyObjC dependency is needed.
"""
from __future__ import annotations

import ctypes as c
import sys

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .window_chrome import WindowDragArea, application_icon_pixmap  # noqa: F401

# NSWindowToolbarStyleUnifiedCompact, from AppKit/NSWindow.h.
_UNIFIED_COMPACT = 4
_FULL_SIZE_CONTENT_VIEW = 1 << 15
_FULLSCREEN = 1 << 14


def enabled():
    return sys.platform == "darwin" and QGuiApplication.platformName() == "cocoa"


class _AppKit:
    def __init__(self):
        self.lib = c.CDLL("/usr/lib/libobjc.A.dylib")
        self.lib.objc_getClass.argtypes = [c.c_char_p]
        self.lib.objc_getClass.restype = c.c_void_p
        self.lib.sel_registerName.argtypes = [c.c_char_p]
        self.lib.sel_registerName.restype = c.c_void_p
        self._calls = {}

    def send(self, receiver, selector, *args, result=c.c_void_p, types=()):
        key = (result, types)
        if key not in self._calls:
            self._calls[key] = c.CFUNCTYPE(result, c.c_void_p, c.c_void_p, *types)(("objc_msgSend", self.lib))
        return self._calls[key](receiver, self.lib.sel_registerName(selector.encode()), *args)

    def window(self, owner):
        return self.send(int(owner.winId()), "window")  # QWidget's WId is an NSView.

    def configure(self, window):
        mask = self.send(window, "styleMask", result=c.c_ulong)
        self.send(window, "setStyleMask:", mask | _FULL_SIZE_CONTENT_VIEW, result=None, types=(c.c_ulong,))
        self.send(window, "setTitlebarAppearsTransparent:", True, result=None, types=(c.c_bool,))
        self.send(window, "setTitleVisibility:", 1, result=None, types=(c.c_long,))
        toolbar = self.send(self.lib.objc_getClass(b"NSToolbar"), "new")
        try:
            self.send(toolbar, "setShowsBaselineSeparator:", False, result=None, types=(c.c_bool,))
            self.send(window, "setToolbar:", toolbar, result=None, types=(c.c_void_p,))
            self.send(window, "setToolbarStyle:", _UNIFIED_COMPACT, result=None, types=(c.c_long,))
        finally:
            self.send(toolbar, "release", result=None)

    def fullscreen(self, window):
        return bool(self.send(window, "styleMask", result=c.c_ulong) & _FULLSCREEN)


class MacChrome(QObject):
    """Same interface as WindowsChrome, backed by the native title bar."""
    HEIGHT = 38
    LEFT_INSET = 70  # Traffic lights end near x=70 after the 8px root margin.

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.api = _AppKit()
        self._native_window = None
        # Qt 6.9+ must also know that content covers the title bar; set before show.
        if hasattr(Qt.WindowType, "ExpandedClientAreaHint"):
            window.setWindowFlag(Qt.WindowType.ExpandedClientAreaHint)
            window.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint)
            window.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        window.installEventFilter(self)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.sync)

    def mount(self, host, tool):
        outer = host.parentWidget().layout()
        index = outer.indexOf(host)
        outer.removeWidget(host)
        self.title_row = QWidget(host.parentWidget())
        # Match the compact native title bar so the toolbar centers on the traffic lights.
        host.setFixedHeight(self.HEIGHT)
        host.layout().setContentsMargins(10, 2, 10, 2)
        self.title_row.setFixedHeight(self.HEIGHT)
        row = QHBoxLayout(self.title_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.spacer = QWidget(self.title_row)
        self.spacer.setFixedSize(self.LEFT_INSET, 1)
        row.addWidget(self.spacer)
        row.addWidget(host, 1)
        outer.insertWidget(index, self.title_row)
        self.drag_area = WindowDragArea(self.window, self.toggle_maximized)
        for widget in (self.title_row, host, tool):
            widget.installEventFilter(self.drag_area)

    def toggle_maximized(self):
        self.window.showNormal() if self.window.isMaximized() else self.window.showMaximized()

    def install(self):
        self.sync()
        self.timer.start()

    def refresh_labels(self):
        pass

    def native_event(self, event_type, message):
        return None

    def sync(self):
        if not self.window.isVisible():
            return
        native = self.api.window(self.window)
        if not native:
            return
        if native != self._native_window:
            self.api.configure(native)
            self._native_window = native
        fullscreen = self.api.fullscreen(native)
        # The empty native toolbar auto-hides in fullscreen and can cover Qt
        # controls; it is only needed to position traffic lights otherwise.
        toolbar = self.api.send(native, "toolbar")
        if toolbar and self.api.send(toolbar, "isVisible", result=c.c_bool) == fullscreen:
            self.api.send(toolbar, "setVisible:", not fullscreen, result=None, types=(c.c_bool,))
        if hasattr(self, "spacer"):
            self.spacer.setFixedWidth(0 if fullscreen else self.LEFT_INSET)

    def eventFilter(self, watched, event):
        if watched is self.window:
            kind = event.type()
            if kind == QEvent.Type.Hide:
                self.timer.stop()
            elif kind in (QEvent.Type.WinIdChange, QEvent.Type.WindowStateChange):
                QTimer.singleShot(0, self.sync)
        return False
