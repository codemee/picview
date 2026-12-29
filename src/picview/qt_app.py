from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps
from PySide6.QtCore import QEvent, QEventLoop, QFileSystemWatcher, QLocale, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDrag, QIcon, QImage, QKeySequence, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap, QPalette, QRegion, QShortcut, QTransform
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QDoubleSpinBox, QSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QMainWindow,
    QMenu, QMessageBox, QPushButton, QProgressDialog, QProxyStyle, QRubberBand, QScrollArea, QScrollBar, QSlider, QSplitter, QStackedWidget, QStatusBar, QTabBar, QStyle, QStyleOptionSlider, QStyleOptionTab, QToolButton, QVBoxLayout, QWidget, QWidgetAction, QSizePolicy,
)

from . import __version__
from .application import PicViewApplication
from .crop import CropLabel
from .background import BackgroundColorMenu
from .editing import ANIMATED_FORMATS, FORMATS, SAVE_FILTERS, SPLICE_GAP, SPLICE_WAVE_COLOR, wave_geometry, mosaic_image, splice_image, transform_image, write_edits
from .instance import InstanceReceiver, forward_paths
from .about import AboutDialog
from .file_actions import clipboard_files, copy_file, show_properties
from .file_commands import (
    COPY_PATH_KEYS, CUT_KEYS, DELETE_KEYS, DELETE_PERMANENTLY_KEYS, FileCommands, NEW_FOLDER_KEYS, PROPERTIES_KEYS,
    REFRESH_KEYS, RENAME_KEYS,
)
from .settings import IMAGE_BACKGROUND_COLORS, load_settings, normalize_tab_state, save_settings
from . import shell_integration
from .svg import SvgDocument
from .raster import decoded_frame, frame_count
from .raster_view import RasterState, RasterView, VIRTUAL_IMAGE_PIXELS
from .network_io import is_network_path, scan_directory, LatestRequest, SCAN_POOL, IMAGE_POOL, decode_network_image, NetworkSvg
from .thumbnails import THUMBNAILS, file_version
from .system_menu import install_about_item, is_about_message
from . import mac_titlebar, window_chrome
from .utils import IMAGE_SUFFIXES, image_files, natural_key


IMAGE_BACKGROUND = "#e9edf2"
DARK_IMAGE_BACKGROUND = "#1c1729"
THUMBNAIL_SELECTED = "#6ec8ff"
PALETTE = {"surface": "#f4f7f8", "card": "#ffffff", "edge": "#c7d3d8", "accent": THUMBNAIL_SELECTED, "text": "#172a31", "muted": "#526a73", "pane": IMAGE_BACKGROUND,
           "thumbnail_card": "#f6f8fb", "thumbnail_edge": "#cbd3df",
           "pane_focus": "#add6ff",
           "focus": "#1677ff", "selection": THUMBNAIL_SELECTED, "selection_text": "#153047", "active_text": "#ffffff", "hover": "#e2e6ed", "pressed": "#d5dbe4", "warm": "#172a31"}
THEME_REVISION = 0
SLIDER_WIDTH = 160
TOOLBAR_HEIGHT = 42
THUMBNAIL_BASE_SIZE = 140
COMPARISON_TAB_MIME = "application/x-picview-tab"
COMPARISON_IMAGE_MIME = "application/x-picview-image"
COMPARISON_REORDER_MIME = "application/x-picview-compare-reorder"
THUMBNAIL_FILES_MIME = "application/x-picview-thumbnail-files"
DROP_DECODER = ThreadPoolExecutor(max_workers=2, thread_name_prefix="picview-drop")
DROP_FRAMES = {}
LOADING_OVERLAY = None
LOADING_CHECKPOINT_ACTIVE = False


def loading_checkpoint():
    global LOADING_CHECKPOINT_ACTIVE
    if LOADING_OVERLAY is not None and not LOADING_CHECKPOINT_ACTIVE:
        LOADING_CHECKPOINT_ACTIVE = True
        try:
            LOADING_OVERLAY.advance()
            LOADING_OVERLAY.repaint()
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 2)
        finally:
            LOADING_CHECKPOINT_ACTIVE = False


class ComparisonLoadingOverlay(QWidget):
    def __init__(self, parent, text):
        super().__init__(parent)
        self.text = text
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.advance)
        self.timer.start()

    def advance(self):
        self.angle = (self.angle + 7) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(PALETTE["card"])
        color.setAlpha(195)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(self.rect()), 12, 12)
        center = self.rect().center()
        painter.setPen(QPen(QColor(PALETTE["accent"]), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(QRectF(center.x() - 16, center.y() - 32, 32, 32), -self.angle * 16, 260 * 16)
        painter.setPen(QColor(PALETTE["text"]))
        painter.drawText(self.rect().adjusted(8, 40, -8, 0), Qt.AlignmentFlag.AlignCenter, self.text)


def start_tab_comparison_drag(widget, page):
    drag = QDrag(widget)
    data = QMimeData()
    data.setData(COMPARISON_TAB_MIME, str(id(page)).encode("ascii"))
    drag.setMimeData(data)
    drag.exec(Qt.DropAction.CopyAction, Qt.DropAction.CopyAction)


def shortcut_tooltip(text, *bindings):
    keys = []
    for binding in bindings:
        sequence = QKeySequence(binding)
        key = sequence.toString(QKeySequence.SequenceFormat.NativeText)
        if key and key not in keys:
            keys.append(key)
    return f"{text} ({' / '.join(keys)})" if keys else text


def set_widget_background(widget, color):
    palette = widget.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor(color))
    widget.setPalette(palette)
    widget.setAutoFillBackground(True)


def paint_card_background(widget):
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(PALETTE["card"]))
    painter.drawRoundedRect(QRectF(widget.rect()), 12, 12)
    if widget.property("inputFocused"):
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(PALETTE["pane_focus"]), 2))
        painter.drawRoundedRect(QRectF(widget.rect()).adjusted(1, 1, -1, -1), 11, 11)
    painter.end()


class PaneFocusOutline(QWidget):
    """Paint above a flush header without adding layout space or taking input."""
    def __init__(self, pane):
        super().__init__(pane)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(pane.rect())
        self.pane = pane
        self.state = None
        self.sync()
        pane.installEventFilter(self)

    def sync(self):
        """Show the outline for input focus, or the accent for a selected comparison pane."""
        selected = bool(getattr(self.pane, "comparison_selected", False))
        state = (selected, bool(self.pane.property("inputFocused")))
        if state == self.state: return
        self.state = state
        self.setVisible(any(state))
        self.update()

    def eventFilter(self, pane, event):
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(pane.rect())
        elif event.type() == QEvent.Type.DynamicPropertyChange and event.propertyName() == b"inputFocused":
            self.sync()
        if event.type() in (QEvent.Type.Show, QEvent.Type.ChildPolished,
                            QEvent.Type.LayoutRequest, QEvent.Type.DynamicPropertyChange):
            self.raise_()
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        selected = bool(getattr(self.pane, "comparison_selected", False))
        painter.setPen(QPen(QColor(PALETTE["accent" if selected else "pane_focus"]), 2))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 11, 11)


class ViewportInteraction(QObject):
    """Keep drag coordinates in screen space while the scrolled label moves."""
    def __init__(self, scroll, label, zoom, interacted=lambda: None, pan=True):
        super().__init__(scroll)
        self.scroll, self.label, self.zoom, self.interacted, self.pan = scroll, label, zoom, interacted, pan
        self.start = None
        scroll.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for widget in (scroll.viewport(), label): widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if (watched is self.label and (getattr(self.label, "crop_active", False) or getattr(self.label, "mosaic_active", False)
                                      or getattr(self.label, "splice_active", False))
                and event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)):
            if event.type() == QEvent.Type.MouseButtonPress:
                self.scroll.setFocus(Qt.FocusReason.MouseFocusReason)
                self.interacted()
            return False
        if event.type() == QEvent.Type.Wheel and event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            self.scroll.setFocus(Qt.FocusReason.MouseFocusReason)
            self.zoom(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.scroll.setFocus(Qt.FocusReason.MouseFocusReason)
            bars = self.scroll.horizontalScrollBar(), self.scroll.verticalScrollBar()
            if self.pan and any(bar.maximum() > bar.minimum() for bar in bars):
                self.start = event.globalPosition().toPoint()
                self.values = tuple(bar.value() for bar in bars)
                watched.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return True
        if self.start is not None:
            if event.type() == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                delta = event.globalPosition().toPoint() - self.start
                self.scroll.horizontalScrollBar().setValue(self.values[0] - delta.x())
                self.scroll.verticalScrollBar().setValue(self.values[1] - delta.y())
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                self.start = None
                watched.unsetCursor()
                self.interacted()
                return True
        return super().eventFilter(watched, event)


class ImageStatusLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.details = ""
        self.bottom_margin = 0
        self.setObjectName("imageStatusLabel")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def set_details(self, details, tooltip):
        self.details = details
        self.setToolTip(tooltip)
        self.setAccessibleName(details)
        self.refresh_text()

    def refresh_text(self):
        self.setText(self.fontMetrics().elidedText(self.details, Qt.TextElideMode.ElideMiddle, max(0, self.width())))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_text()

    def paintEvent(self, event):
        # Draw "  |  " dividers like toolbar separators instead of text glyphs.
        painter = QPainter(self)
        metrics = painter.fontMetrics()
        gap = metrics.horizontalAdvance("  |  ")
        line = QColor(PALETTE["edge"])
        line.setAlpha(110)
        x = 0
        # Center against the whole status bar, not this label's own box.
        bar = self.parentWidget()
        height = self.height()
        top = (bar.height() + self.bottom_margin - height) // 2 - self.y() if bar is not None else 0
        # Never shift below the label's own box, or the glyphs get clipped.
        top = min(top, height - metrics.height() - 2)
        for index, part in enumerate(self.text().split("  |  ")):
            if index:
                painter.setPen(line)
                mid = x + gap // 2
                center = top + height // 2
                painter.drawLine(mid, center - 9, mid, center + 8)
                x += gap
            painter.setPen(QColor(PALETTE["muted"]))
            painter.drawText(x, top, metrics.horizontalAdvance(part) + 2, height,
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, part)
            x += metrics.horizontalAdvance(part)
        painter.end()


def use_system_palette(app: QApplication) -> None:
    """Resolve surfaces and state colors, including the Unit-01 dark palette."""
    global THEME_REVISION
    pal = app.palette()
    dark = pal.color(QPalette.ColorRole.Window).lightness() < 128
    if dark: pal = themed_palette(pal, "dark")
    PALETTE.update({
        "surface": pal.color(QPalette.ColorRole.Window).name(),
        "card": pal.color(QPalette.ColorRole.Base).name(),
        "thumbnail_card": "#302344" if dark else "#f6f8fb",
        "thumbnail_edge": "#70568b" if dark else "#cbd3df",
        "edge": pal.color(QPalette.ColorRole.Mid).name(),
        "text": pal.color(QPalette.ColorRole.Text).name(),
        "muted": pal.color(QPalette.ColorRole.PlaceholderText).name(),
        "pane": DARK_IMAGE_BACKGROUND if dark else IMAGE_BACKGROUND,
        "accent": "#a5ef4b" if dark else THUMBNAIL_SELECTED,
        "pane_focus": "#806994" if dark else "#add6ff",
        "focus": "#a5ef4b" if dark else "#1677ff",
        "selection": "#3b2a53" if dark else THUMBNAIL_SELECTED,
        "selection_text": "#f0eaf8" if dark else "#153047",
        "active_text": "#17220c" if dark else "#ffffff",
        "hover": "#503c68" if dark else "#e2e6ed",
        "pressed": "#60477d" if dark else "#d5dbe4",
        "warm": "#ff9b45" if dark else pal.color(QPalette.ColorRole.Text).name(),
    })
    THEME_REVISION += 1


def themed_palette(system_palette: QPalette, mode: str) -> QPalette:
    palette = QPalette(system_palette)
    if mode == "system":
        return palette
    if mode == "dark":
        colors = {
            QPalette.ColorRole.Window: "#171321",
            QPalette.ColorRole.Base: "#251c36",
            QPalette.ColorRole.AlternateBase: "#302344",
            QPalette.ColorRole.Text: "#f0eaf8",
            QPalette.ColorRole.WindowText: "#f0eaf8",
            QPalette.ColorRole.Button: "#302344",
            QPalette.ColorRole.ButtonText: "#f0eaf8",
            QPalette.ColorRole.PlaceholderText: "#b7a7cf",
            QPalette.ColorRole.Mid: "#70568b",
            QPalette.ColorRole.ToolTipBase: "#302344",
            QPalette.ColorRole.ToolTipText: "#f0eaf8",
            QPalette.ColorRole.Link: "#a5ef4b",
        }
    else:
        colors = {
            QPalette.ColorRole.Window: "#f4f7fa",
            QPalette.ColorRole.Base: "#ffffff",
            QPalette.ColorRole.AlternateBase: "#e9edf2",
            QPalette.ColorRole.Text: "#172a31",
            QPalette.ColorRole.WindowText: "#172a31",
            QPalette.ColorRole.Button: "#ffffff",
            QPalette.ColorRole.ButtonText: "#172a31",
            QPalette.ColorRole.PlaceholderText: "#526a73",
            QPalette.ColorRole.Mid: "#c7d3d8",
        }
    colors[QPalette.ColorRole.Highlight] = "#a5ef4b" if mode == "dark" else THUMBNAIL_SELECTED
    colors[QPalette.ColorRole.HighlightedText] = "#17220c" if mode == "dark" else "#153047"
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    return palette

TEXT = {
    "en": {"open": "Open folder", "vertical": "Top / bottom", "horizontal": "Left / right", "lang": "中文", "theme_system": "Theme: follow system (click to switch)", "theme_light": "Theme: light (click to switch)", "theme_dark": "Theme: dark (click to switch)", "thumb": "Thumbnails", "max": "Maximize pane", "restore": "Restore panes", "rotate": "Rotate clockwise", "mh": "Mirror horizontally", "mv": "Mirror vertically", "fit": "Fit to pane", "full": "Full screen", "zoom": "Zoom", "edit_zoom": "Edit zoom", "edit_thumb": "Edit thumbnail size", "apply": "Apply", "empty": "Open a folder to view images"},
    "zh": {"open": "開啟資料夾", "vertical": "上下窗格", "horizontal": "左右窗格", "lang": "En", "theme_system": "配色：跟隨系統（點擊切換）", "theme_light": "配色：淺色（點擊切換）", "theme_dark": "配色：深色（點擊切換）", "thumb": "縮圖", "max": "最大化窗格", "restore": "還原窗格", "rotate": "順時針旋轉", "mh": "水平鏡射", "mv": "垂直鏡射", "fit": "符合窗格", "full": "全螢幕", "zoom": "縮放", "edit_zoom": "編輯顯示比例", "edit_thumb": "編輯縮圖大小", "apply": "套用", "empty": "開啟資料夾以檢視圖片"},
}

LANGUAGE_MODES = ("system", "zh", "en")
LANGUAGE_ICONS = {"system": "lang-system", "zh": "中", "en": "A"}
TEXT["en"].update({
    "about": "About PicView", "about_description": "Fast image viewing and multi-folder comparison.",
    "about_license": "GNU General Public License, version 3 or later",
    "about_style": "Interface style", "about_home": "Project home", "about_releases": "Releases and downloads",
    "about_license_full": "Full license text", "about_license_missing": "The license text is unavailable locally. Use the GNU GPL link above to read the terms.",
    "sort": "Sort thumbnails", "sort_method": "Sort by", "sort_direction": "Sort direction", "sort_natural": "Name (natural order)", "sort_modified": "Date modified",
    "sort_ascending": "Ascending (A–Z / oldest first)", "sort_descending": "Descending (Z–A / newest first)",
    "show_modified": "Show date modified", "show_subfolders": "Show subfolders", "folder_back": "Back to previous folder", "folder_up": "Parent folder", "folder_unavailable": "Cannot open folder: {folder}", "copy": "Copy", "properties": "Properties", "file_close": "Close",
    "file_name": "Name", "file_type": "Type", "file_location": "Location", "file_size": "Size",
    "modified": "Modified", "created": "Created", "dimensions": "Dimensions", "bytes": "bytes",
    "crop": "Crop image (drag edge or corner handles)",
    "mosaic": "Mosaic (drag a rectangle)",
    "splice": "Cut and join (drag to remove a row or column strip)",
    "splice_options": "Cut and join options", "splice_gap": "Gap width (px)", "splice_wave": "Draw two parallel wavy lines in the gap", "splice_amplitude": "Wave amplitude (px)", "splice_color": "Wave color", "splice_reset": "Restore defaults", "splice_color_title": "Choose wave color",
    "save_image": "Save image", "save_as": "Save image as", "save_error": "Could not save image:\n{error}",
    "unsaved_title": "Unsaved changes", "unsaved_message": "Save changes to {name}?",
    "dialog_save": "Save", "dialog_discard": "Discard", "dialog_cancel": "Cancel",
    "dialog_ok": "OK", "dialog_yes": "Yes", "dialog_no": "No",
    "flatten_message": "This format saves only the current animation frame. Continue?",
    "background": "Image background", "bg_default": "Default (follow theme)",
    "bg_white": "White", "bg_black": "Black", "bg_gray": "Gray", "bg_light_gray": "Light gray",
    "bg_cream": "Cream", "bg_blue": "Light blue", "bg_green": "Light green", "bg_pink": "Light pink",
    "bg_dark_gray": "Dark gray", "bg_slate": "Slate", "bg_dark_blue": "Dark blue", "bg_dark_green": "Dark green",
    "bg_dark_purple": "Dark purple", "bg_dark_red": "Dark red", "bg_dark_brown": "Dark brown", "bg_dark_teal": "Dark teal",
    "more_tools": "More tools",
    "compare": "Compare images", "compare_folder": "Drag a tab or thumbnail onto an image to compare", "compare_empty": "Drag a tab or thumbnail here to compare images", "image_tools": "Image tools",
    "compare_mode": "Comparison mode",
    "compare_loading": "Adding images to comparison…",
    "compare_close": "Remove from comparison", "compare_exit": "End comparison", "compare_too_small": "The image panes are too small for another comparison.",
    "cut": "Cut", "paste": "Paste", "paste_into_folder": "Paste into this folder", "delete": "Delete", "delete_permanently": "Delete permanently",
    "rename": "Rename", "new_folder": "New folder", "copy_path": "Copy path", "reveal": "Show in file manager", "refresh": "Refresh", "select_all": "Select all",
    "open_folder_item": "Open", "open_folder_tab": "Open in new tab", "item_count": "{count} items", "apply_to_rest": "Do this for the remaining conflicts",
    "files_pasted": "Copied here: {items}", "files_moved": "Moved here: {items}", "pasted_hidden": " ({count} not shown because they are not supported images)",
    "paste_empty": "There are no files on the clipboard to paste.", "paste_into_itself": "Cannot paste folder {name} into itself.",
    "files_trashed": "Moved to the Recycle Bin/Trash: {items}", "files_deleted": "Permanently deleted: {items}",
    "trash_failed": "Could not move to the Recycle Bin/Trash: {items}\nDelete permanently instead? This cannot be undone.",
    "confirm_delete": "Permanently delete {items}? This cannot be undone.",
    "confirm_extension": "Changing the file extension may make the file unusable or hide it from PicView. Change it anyway?",
    "invalid_name": "This name cannot be used: {name}", "name_exists": "The name {name} is already in use.", "folder_created": "Folder created: {name}",
    "file_conflict": "A file named {name} already exists in the destination folder.", "replace_file": "Replace", "keep_both": "Keep both", "skip_file": "Skip", "cancel_transfer": "Cancel",
    "sync_tools": "Apply image tools to every comparison pane",
    "drag_pane": "Drag this pane to a window edge to change the layout",
    "drag_toolbar": "Drag to move the full-screen toolbar",
    "settings": "Settings", "shell_integration": "File Explorer context menu", "finder_integration": "Finder Services menu",
    "shell_on": "On (click to turn off)", "shell_off": "Off (click to turn on)",
    "shell_open": "Open in PicView", "shell_unavailable": "Finder integration requires the packaged PicView.app",
    "shell_error": "Could not change File Explorer/Finder integration:\n{error}",
    "close_tab": "Close tab",
    "new_tab": "Open folder in a new tab", "tab_list": "Select tab", "empty_tab": "New tab", "folder_missing": "Folder unavailable; waiting for it to return", "duplicate_tab": "Duplicate tab",
    "image_deleted": "The image being viewed was deleted: {name}. Now viewing {next}.",
    "image_deleted_empty": "The image being viewed was deleted: {name}. No images remain in this folder.",
    "lang_system": "Language: follow system (click to switch)",
    "lang_zh": "Language: Chinese (click to switch)",
    "lang_en": "Language: English (click to switch)",
})
TEXT["zh"].update({
    "about": "關於 PicView", "about_description": "快速載圖與多資料夾比圖工具。",
    "about_license": "GNU General Public License 第 3 版或更新版本",
    "about_style": "介面樣式", "about_home": "專案首頁", "about_releases": "版本與下載",
    "about_license_full": "授權全文", "about_license_missing": "無法讀取本機授權文件，請使用上方 GNU GPL 連結閱讀條款。",
    "sort": "縮圖排序", "sort_method": "排序方式", "sort_direction": "排序方向", "sort_natural": "檔名（自然排序）", "sort_modified": "修改時間",
    "sort_ascending": "順向（A–Z／舊到新）", "sort_descending": "逆向（Z–A／新到舊）",
    "show_modified": "顯示修改日期時間", "show_subfolders": "顯示子資料夾", "folder_back": "返回上一個資料夾", "folder_up": "上一層資料夾", "folder_unavailable": "無法開啟資料夾：{folder}", "copy": "複製", "properties": "內容", "file_close": "關閉",
    "file_name": "檔名", "file_type": "類型", "file_location": "位置", "file_size": "大小",
    "modified": "修改時間", "created": "建立時間", "dimensions": "圖片尺寸", "bytes": "位元組",
    "crop": "裁切圖片（拖曳邊角控點）",
    "mosaic": "馬賽克（拖曳矩形範圍）",
    "splice": "裁剪接合（拖曳移除橫條或直條）",
    "splice_options": "裁剪接合選項", "splice_gap": "留白寬度（px）", "splice_wave": "在接合處畫兩條平行波浪線", "splice_amplitude": "波浪幅度（px）", "splice_color": "波浪線顏色", "splice_reset": "回復預設設定", "splice_color_title": "選擇波浪線顏色",
    "save_image": "存檔", "save_as": "另存新檔", "save_error": "無法儲存圖片：\n{error}",
    "unsaved_title": "尚未儲存的修改", "unsaved_message": "要儲存對「{name}」的修改嗎？",
    "dialog_save": "儲存", "dialog_discard": "不儲存", "dialog_cancel": "取消",
    "dialog_ok": "確定", "dialog_yes": "是", "dialog_no": "否",
    "flatten_message": "此格式只會儲存動畫的目前影格，是否繼續？",
    "background": "圖片背景色", "bg_default": "預設（跟隨主題）",
    "bg_white": "白色", "bg_black": "黑色", "bg_gray": "灰色", "bg_light_gray": "淺灰色",
    "bg_cream": "米色", "bg_blue": "淺藍色", "bg_green": "淺綠色", "bg_pink": "淺粉色",
    "bg_dark_gray": "深灰色", "bg_slate": "灰藍色", "bg_dark_blue": "深藍色", "bg_dark_green": "深綠色",
    "bg_dark_purple": "深紫色", "bg_dark_red": "深紅色", "bg_dark_brown": "深棕色", "bg_dark_teal": "深青色",
    "more_tools": "更多工具",
    "compare": "比圖", "compare_folder": "拖曳標籤或縮圖到單圖窗格進行比圖", "compare_empty": "拖曳標籤或縮圖到這裡進行比圖", "image_tools": "圖片工具",
    "compare_mode": "比圖模式",
    "compare_loading": "正在加入比圖…",
    "compare_close": "移出比圖", "compare_exit": "取消比圖", "compare_too_small": "單圖窗格太小，無法再加入比圖。",
    "cut": "剪下", "paste": "貼上", "paste_into_folder": "貼上到此資料夾", "delete": "刪除", "delete_permanently": "永久刪除",
    "rename": "重新命名", "new_folder": "新增資料夾", "copy_path": "複製路徑", "reveal": "在檔案總管中顯示", "refresh": "重新整理", "select_all": "全選",
    "open_folder_item": "開啟", "open_folder_tab": "在新標籤開啟", "item_count": "{count} 個項目", "apply_to_rest": "其餘同名項目也這樣處理",
    "files_pasted": "已複製到此處：{items}", "files_moved": "已搬移到此處：{items}", "pasted_hidden": "（其中 {count} 個不是支援的圖片，不會顯示）",
    "paste_empty": "剪貼簿中沒有可貼上的檔案。", "paste_into_itself": "無法將資料夾 {name} 貼到它自己裡面。",
    "files_trashed": "已移到資源回收筒：{items}", "files_deleted": "已永久刪除：{items}",
    "trash_failed": "無法移到資源回收筒：{items}\n要改為永久刪除嗎？此動作無法復原。",
    "confirm_delete": "確定要永久刪除 {items} 嗎？此動作無法復原。",
    "confirm_extension": "變更副檔名可能導致檔案無法使用，或不再顯示於 PicView。確定要變更嗎？",
    "invalid_name": "無法使用這個名稱：{name}", "name_exists": "已有相同名稱：{name}", "folder_created": "已新增資料夾：{name}",
    "file_conflict": "目標資料夾已有同名檔案：{name}", "replace_file": "取代", "keep_both": "保留兩者", "skip_file": "略過", "cancel_transfer": "取消",
    "sync_tools": "同步操作所有比圖窗格",
    "drag_pane": "拖曳窗格到視窗邊緣以調整版面",
    "drag_toolbar": "拖曳以移動全螢幕工具列",
    "settings": "設定", "shell_integration": "檔案總管右鍵選單", "finder_integration": "Finder 服務選單",
    "shell_on": "已開啟（點擊關閉）", "shell_off": "已關閉（點擊開啟）",
    "shell_open": "使用 PicView 開啟", "shell_unavailable": "Finder 整合需使用封裝版 PicView.app",
    "shell_error": "無法變更檔案總管／Finder 整合：\n{error}",
    "close_tab": "關閉標籤",
    "new_tab": "在新標籤開啟資料夾", "tab_list": "選取標籤", "empty_tab": "新標籤", "folder_missing": "資料夾不存在，等待重新連線", "duplicate_tab": "複製標籤",
    "image_deleted": "正在檢視的圖片已被刪除：{name}。已切換至 {next}。",
    "image_deleted_empty": "正在檢視的圖片已被刪除：{name}。資料夾中已沒有圖片。",
    "lang_system": "語言：跟隨系統（點擊切換）",
    "lang_zh": "語言：中文（點擊切換）",
    "lang_en": "語言：英文（點擊切換）",
})


def resolve_language(mode: str) -> str:
    if mode == "system":
        return "zh" if QLocale.system().language() == QLocale.Language.Chinese else "en"
    return mode


def qimage(image: Image.Image | QImage) -> QImage:
    if isinstance(image, QImage): return image.copy()
    image = image.convert("RGBA")
    return QImage(image.tobytes(), image.width, image.height, QImage.Format.Format_RGBA8888).copy()


def toolbar_hover_color():
    return PALETTE["hover"]


class IconButton(QToolButton):
    """Compact, frameless vector icon button."""
    def __init__(self, icon: str, tip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.kind = icon
        self.setToolTip(tip); self.setFixedSize(32, 32); self.setIconSize(QSize(20, 20))
        self.toggled.connect(lambda _checked: self.refresh_icon())
        self.refresh_icon()

    def set_kind(self, icon: str, tip: str) -> None:
        self.kind = icon; self.setToolTip(tip); self.refresh_icon()

    def set_swatch_color(self, color):
        self.setProperty("swatch_color", color)
        self.refresh_icon()

    def set_compact(self):
        self.setProperty("compact_toolbar", True)
        self.setFixedSize(20 if self.property("toolbar_dropdown") else 32, 32)
        self.refresh_icon()

    def set_dropdown(self):
        self.setProperty("toolbar_dropdown", True)
        self.setFixedSize(20, 32)
        self.refresh_icon()

    def refresh_icon(self) -> None:
        compact = self.property("compact_toolbar") is True
        radius, padding = (4, 2) if compact else (8, 4)
        if self.property("toolbar_dropdown"): padding = 0
        self.setStyleSheet(
            f"QToolButton{{background:transparent;border:0;border-radius:{radius}px;padding:{padding}px;}}"
            f"QToolButton:hover,QToolButton:checked{{background:{toolbar_hover_color()};}}"
            f"QToolButton:pressed,QToolButton:checked:hover{{background:{PALETTE['pressed']};}}"
            "QToolButton::menu-indicator{image:none;width:0;height:0;}")
        # Keep a 2x raster of the 24 px source artwork. Qt reduces it to the
        # button's 20 px icon size when the icon is displayed.
        pm = QPixmap(48, 48)
        pm.fill(Qt.GlobalColor.transparent)
        icon_color = QColor(PALETTE["text"])
        if self.kind == "rotate": icon_color = QColor(PALETTE["warm"])
        if self.kind == "mosaic": icon_color = QColor("#9a9a9a")
        if self.kind.startswith(("lang-", "theme-")) or self.kind in ("中", "A", "shell-integration"):
            icon_color = QColor(PALETTE["muted"])
        p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(2, 2)
        # Use a 1 px outline in the 24 px source artwork.
        stroke = 1.0
        p.setPen(QPen(icon_color, stroke))
        def line(x1, y1, x2, y2):
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        def polygon(*points):
            path = QPainterPath(QPointF(*points[0]))
            for point in points[1:]: path.lineTo(QPointF(*point))
            path.closeSubpath()
            p.drawPath(path)

        if self.kind in {"folder-back", "folder-up"}:
            p.setBrush(QColor("#ffca28"))
            p.setPen(QPen(QColor("#dba319"), stroke))
            polygon((3, 7), (9, 7), (11, 9), (21, 9), (21, 20), (3, 20))
            p.setPen(QPen(QColor("#654c00"), 1.4))
            if self.kind == "folder-back":
                line(7, 14, 18, 14); line(7, 14, 11, 11); line(7, 14, 11, 17)
            else:
                line(12, 10.5, 12, 18); line(12, 10.5, 8.5, 14); line(12, 10.5, 15.5, 14)
        elif self.kind == "subfolders":
            p.setBrush(QColor("#ffca28"))
            polygon((3, 7), (9, 7), (11, 9), (21, 9), (21, 19), (3, 19))
        elif self.kind == "folder":
            back = QPainterPath(QPointF(4, 19))
            back.lineTo(4, 6); back.quadTo(4, 5, 5, 5)
            back.lineTo(10, 5); back.lineTo(12, 8)
            back.lineTo(19, 8); back.quadTo(20, 8, 20, 9)
            back.lineTo(20, 11)
            p.drawPath(back)
            polygon((4, 19), (7, 11), (21, 11), (18, 19))
        elif self.kind.startswith("split"):
            p.drawRect(QRectF(4, 5, 16, 14))
            if self.kind == "split-v": line(12, 5.5, 12, 18.5)
            else: line(4.5, 12, 19.5, 12)
        elif self.kind == "rotate":
            p.drawArc(QRectF(4, 4, 16, 16), 40 * 16, 285 * 16)
            line(19.5, 4, 20.5, 10); line(20.5, 10, 14.5, 7)
        elif self.kind == "crop":
            line(7, 3, 7, 17); line(7, 17, 21, 17)
            line(3, 7, 17, 7); line(17, 7, 17, 21)
        elif self.kind == "mosaic":
            for row in range(3):
                for column in range(3):
                    color = QColor(icon_color)
                    color.setAlpha(80 + ((row + column * 2) % 3) * 80)
                    p.setBrush(color)
                    p.drawRect(QRectF(3 + column * 6, 3 + row * 6, 5, 5))
            p.setBrush(Qt.BrushStyle.NoBrush)
        elif self.kind == "splice":
            p.drawRect(QRectF(4, 2, 16, 4))
            p.drawRect(QRectF(4, 18, 16, 4))
            dashed = QPen(icon_color, stroke, Qt.PenStyle.DashLine)
            dashed.setDashPattern([2, 2])
            p.setPen(dashed)
            p.drawRect(QRectF(4, 8, 16, 8))
            p.setPen(QPen(icon_color, stroke))
            line(10, 12, 14, 12); line(12, 10, 12, 14)
        elif self.kind == "save":
            polygon((4, 3), (17, 3), (21, 7), (21, 21), (4, 21))
            p.drawRect(QRectF(8, 3, 8, 6)); p.drawRect(QRectF(8, 14, 9, 7))
        elif self.kind == "save-as":
            # Keep the overlap transparent so both disks read clearly on hover.
            p.save()
            p.setClipRegion(QRegion(0, 0, 24, 24).subtracted(QRegion(1, 7, 16, 16)))
            polygon((8, 2), (18, 2), (22, 6), (22, 16), (8, 16))
            p.drawRect(QRectF(11, 2, 6, 4)); p.drawRect(QRectF(11, 11, 8, 5))
            p.restore()
            polygon((2, 8), (12, 8), (16, 12), (16, 22), (2, 22))
            p.drawRect(QRectF(5, 8, 6, 4)); p.drawRect(QRectF(5, 17, 8, 5))
        elif self.kind in {"mirror-h", "mirror-v"}:
            p.setBrush(Qt.BrushStyle.NoBrush)
            # Longer, lighter marks survive the 48 -> 20 px reduction as dashes,
            # unlike Qt's default DashLine pattern, which becomes square dots.
            p.setPen(QPen(icon_color, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            if self.kind == "mirror-h":
                for start in (4, 8.5, 13, 17.5): line(12, start, 12, start + 2.5)
                p.setPen(QPen(icon_color, stroke))
                polygon((4, 19), (9, 6), (9, 19))
                polygon((20, 19), (15, 6), (15, 19))
            else:
                for start in (4, 8.5, 13, 17.5): line(start, 12, start + 2.5, 12)
                p.setPen(QPen(icon_color, stroke))
                polygon((6, 4), (19, 9), (6, 9))
                polygon((6, 20), (19, 15), (6, 15))
        elif self.kind in {"expand", "shrink"}:
            p.drawRect(QRectF(4, 4, 16, 16))
            if self.kind == "expand":
                line(10, 10, 5, 5); line(5, 5, 9, 5); line(5, 5, 5, 9)
                line(14, 14, 19, 19); line(19, 19, 15, 19); line(19, 19, 19, 15)
            else:
                line(5, 5, 10, 10); line(10, 10, 6, 10); line(10, 10, 10, 6)
                line(19, 19, 14, 14); line(14, 14, 18, 14); line(14, 14, 14, 18)
        elif self.kind == "fit":
            p.drawRect(QRectF(4, 4, 16, 16)); p.drawRect(QRectF(8, 9, 8, 6))
        elif self.kind == "background":
            color = self.property("swatch_color")
            if color:
                p.setBrush(QColor(color))
            else:
                p.fillRect(QRectF(4, 4, 8, 8), icon_color)
                p.fillRect(QRectF(12, 12, 8, 8), icon_color)
            p.drawRect(QRectF(4, 4, 16, 16))
        elif self.kind == "more":
            p.setBrush(icon_color)
            for x in (6, 12, 18): p.drawEllipse(QRectF(x - 1.2, 10.8, 2.4, 2.4))
        elif self.kind == "shell-integration":
            folder = QPainterPath(QPointF(4, 17))
            folder.lineTo(4, 7); folder.quadTo(4, 6, 5, 6)
            folder.lineTo(9, 6); folder.lineTo(11, 8)
            folder.lineTo(16, 8); folder.quadTo(17, 8, 17, 9)
            folder.lineTo(17, 17); folder.closeSubpath()
            p.drawPath(folder)
            menu = QPainterPath()
            menu.addRoundedRect(QRectF(10, 11, 11, 10), 1, 1)
            p.setBrush(QColor(PALETTE["card"]))
            p.drawPath(menu)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for y in (13.5, 16, 18.5):
                line(12, y, 19, y)
        elif self.kind == "sort-name":
            font = self.font(); font.setPixelSize(12); p.setFont(font)
            p.drawText(QRectF(2, 2, 9, 10), Qt.AlignmentFlag.AlignCenter, "A")
            p.drawText(QRectF(2, 12, 9, 10), Qt.AlignmentFlag.AlignCenter, "1")
            line(14, 7, 21, 7); line(14, 17, 19, 17)
        elif self.kind == "sort-date":
            p.drawEllipse(QRectF(4, 4, 16, 16))
            line(12, 7, 12, 12); line(12, 12, 17, 12)
        elif self.kind in ("sort-ascending", "sort-descending"):
            ascending = self.kind == "sort-ascending"
            # Draw letters as strokes so they remain legible without font fallback.
            a_y, z_y = (3, 13) if ascending else (13, 3)
            line(3, a_y + 7, 6, a_y); line(6, a_y, 9, a_y + 7)
            line(4.3, a_y + 4, 7.7, a_y + 4)
            line(3, z_y, 9, z_y); line(9, z_y, 3, z_y + 7); line(3, z_y + 7, 9, z_y + 7)
            line(17, 4, 17, 20)
            end, wing = (4, 8) if ascending else (20, 16)
            line(13, wing, 17, end); line(17, end, 21, wing)
        elif self.kind == "modified-visible":
            p.drawRoundedRect(QRectF(4, 6, 16, 14), 2, 2)
            line(4, 11, 20, 11); line(8, 4, 8, 8); line(16, 4, 16, 8)
            line(8, 14, 11, 14); line(8, 17, 16, 17)
        elif self.kind == "tab-list":
            p.setPen(QPen(QColor(PALETTE["muted"]), stroke))
            line(8, 10, 12, 14); line(12, 14, 16, 10)
        elif self.kind == "compare":
            p.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
            line(12, 5, 12, 19)
            for x in (3, 12):
                line(x + 1.5, 16, x + 4.5, 12)
                line(x + 4.5, 12, x + 7.5, 16)
                p.drawEllipse(QRectF(x + 2.5, 8, 1.5, 1.5))
        elif self.kind == "compare-exit":
            p.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
            line(12, 5, 12, 19)
            line(7, 9, 17, 15); line(17, 9, 7, 15)
        elif self.kind == "sync":
            p.drawRoundedRect(QRectF(3, 5, 7, 14), 1, 1)
            p.drawRoundedRect(QRectF(14, 5, 7, 14), 1, 1)
            line(10, 12, 14, 12)
        elif self.kind == "fullscreen":
            for x,y,dx,dy in ((4,4,1,1),(20,4,-1,1),(4,20,1,-1),(20,20,-1,-1)):
                line(x, y, x + 6 * dx, y); line(x, y, x, y + 6 * dy)
        elif self.kind == "lang-system":
            p.drawEllipse(QRectF(4, 4, 16, 16))
            p.drawEllipse(QRectF(9, 4, 6, 16))
            line(4, 12, 20, 12)
        elif self.kind in ("中", "A"):
            font = self.font()
            font.setPixelSize(21 if self.kind == "A" else 19)
            font.setBold(False)
            p.setFont(font)
            p.drawText(QRectF(2, 2, 20, 20), Qt.AlignmentFlag.AlignCenter, self.kind)
        elif self.kind == "theme-system":
            half = QPainterPath()
            half.moveTo(12, 4)
            half.arcTo(QRectF(4, 4, 16, 16), 90, -180)
            half.closeSubpath()
            p.fillPath(half, icon_color)
            p.drawEllipse(QRectF(4, 4, 16, 16))
        elif self.kind == "theme-light":
            p.drawEllipse(QRectF(8.5, 8.5, 7, 7))
            for x1,y1,x2,y2 in ((12,3,12,6),(12,18,12,21),(3,12,6,12),(18,12,21,12),
                                (5,5,7,7),(17,17,19,19),(5,19,7,17),(17,7,19,5)):
                line(x1, y1, x2, y2)
        elif self.kind == "theme-dark":
            outer = QPainterPath(); outer.addEllipse(QRectF(4, 4, 16, 16))
            cutout = QPainterPath(); cutout.addEllipse(QRectF(9, 1, 16, 16))
            p.drawPath(outer.subtracted(cutout))
        else:
            p.drawText(QRectF(0, 0, 24, 24), Qt.AlignmentFlag.AlignCenter, self.kind)
        if self.kind in {"subfolders", "folder-back", "folder-up"}:
            # A shared eye badge identifies browsing tools at toolbar size.
            eye = QPainterPath(QPointF(10, 18.5))
            eye.quadTo(16.75, 11.5, 23.5, 18.5)
            eye.quadTo(16.75, 25.5, 10, 18.5)
            p.setPen(QPen(QColor("#654c00"), 1.0))
            p.setBrush(QColor("#fff7db"))
            p.drawPath(eye)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#654c00"))
            p.drawEllipse(QRectF(15.25, 17, 3, 3))
        p.end(); self.setIcon(QIcon(pm))



class ReferenceSlider(QSlider):
    """Slider whose reference value stays centered while both ranges remain available."""
    logicalValueChanged = Signal(int)
    HALF_RANGE = 100_000

    def __init__(self, orientation, reference_value, parent=None):
        super().__init__(orientation, parent)
        self.reference_value = reference_value
        self._logical_minimum = reference_value - 1
        self._logical_maximum = reference_value + 1
        super().setRange(0, self.HALF_RANGE * 2)
        super().setValue(self.HALF_RANGE)
        self.setSingleStep(1_000)
        self.setPageStep(10_000)
        self.valueChanged.connect(lambda _position: self.logicalValueChanged.emit(self.value()))

    def setRange(self, minimum, maximum):
        current = self.value()
        self._logical_minimum = minimum
        self._logical_maximum = maximum
        self.setValue(current)

    def setMinimum(self, minimum):
        self.setRange(minimum, self._logical_maximum)

    def setMaximum(self, maximum):
        self.setRange(self._logical_minimum, maximum)

    def minimum(self):
        return self._logical_minimum

    def maximum(self):
        return self._logical_maximum

    def setValue(self, value):
        value = max(self.minimum(), min(self.maximum(), value))
        if value <= self.reference_value:
            position = round((value - self.minimum()) * self.HALF_RANGE / (self.reference_value - self.minimum()))
        else:
            position = self.HALF_RANGE + round((value - self.reference_value) * self.HALF_RANGE / (self.maximum() - self.reference_value))
        super().setValue(position)

    def value(self):
        position = super().value()
        if position <= self.HALF_RANGE:
            return self.minimum() + round(position * (self.reference_value - self.minimum()) / self.HALF_RANGE)
        return self.reference_value + round((position - self.HALF_RANGE) * (self.maximum() - self.reference_value) / self.HALF_RANGE)

    def reference_x(self) -> int:
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        groove = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderGroove, self)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, self)
        travel = max(0, groove.width() - handle.width())
        return groove.x() + self.style().sliderPositionFromValue(0, self.HALF_RANGE * 2, self.HALF_RANGE, travel) + handle.width() // 2


class ScaleValueButton(QToolButton):
    """The slider value opens a compact editor with a reference reset button."""
    valueChosen = Signal(int)
    valueChanged = Signal(int)

    def __init__(self, value: int, minimum: int, maximum: int, reference: int,
                 divisor: int, suffix: str, tip: str, parent=None):
        super().__init__(parent)
        self.divisor = divisor
        self.suffix = suffix
        self.current_value = value
        self.setFixedHeight(30)
        self.setMinimumWidth(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tip)
        self.apply_style()

        self.editor_menu = QMenu(self)
        editor = QWidget(self.editor_menu)
        row = QHBoxLayout(editor)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(6)
        self.spin = QDoubleSpinBox(editor)
        self.spin.setDecimals(0 if divisor == 1 else 1)
        self.spin.setRange(minimum / divisor, maximum / divisor)
        self.spin.setSingleStep(1 if divisor == 1 else 10)
        self.spin.setSuffix(suffix)
        self.spin.setKeyboardTracking(False)
        self.spin.setFixedWidth(88)
        row.addWidget(self.spin)
        self.reset_button = QPushButton(self._format(reference), editor)
        row.addWidget(self.reset_button)
        action = QWidgetAction(self.editor_menu)
        action.setDefaultWidget(editor)
        self.editor_menu.addAction(action)
        self.clicked.connect(self.open_editor)
        self.spin.lineEdit().returnPressed.connect(self.apply_value)
        self.reset_button.clicked.connect(lambda: self.choose(reference))
        self.set_value(value)

    def apply_style(self):
        self.setStyleSheet(f"QToolButton{{background:transparent;border:0;border-radius:6px;padding:0 3px;}}QToolButton:hover{{background:{toolbar_hover_color()};}}")

    def _format(self, value: int) -> str:
        return f"{value / self.divisor:g}{self.suffix}"

    def set_value(self, value: int) -> None:
        self.current_value = value
        self.setText(self._format(value))
        self.valueChanged.emit(value)
        if not self.editor_menu.isVisible():
            self.spin.setValue(value / self.divisor)

    def open_editor(self, anchor=None) -> None:
        self.spin.setValue(self.current_value / self.divisor)
        anchor = anchor if isinstance(anchor, QWidget) else self
        self.editor_menu.popup(anchor.mapToGlobal(QPoint(0, anchor.height())))
        QTimer.singleShot(0, self.spin.setFocus)

    def choose(self, value: int) -> None:
        self.valueChosen.emit(value)
        self.editor_menu.hide()

    def apply_value(self) -> None:
        self.spin.interpretText()
        self.choose(round(self.spin.value() * self.divisor))


class AnchoredScalePanel(QWidget):
    """A permanent value anchor with an independent hover toolbar."""
    def __init__(self, pane, value_button, slider, *, thumbnail=False):
        super().__init__(pane)
        self.pane = pane
        self.thumbnail = thumbnail
        self.value_button = value_button
        self.slider = slider
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 2, 0)
        row.setSpacing(4)
        value_button.setFixedHeight(30 if thumbnail else 22)
        for button in (() if thumbnail else (pane.fit_b, pane.full)):
            button.setProperty("compact_toolbar", True)
            button.setFixedSize(22, 22)
            button.refresh_icon()
            row.addWidget(button)
        row.addWidget(value_button)
        self.setFixedHeight(30 if thumbnail else 22)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        self.popup = QFrame(pane)
        self.popup.setObjectName("statusZoomToolbar")
        popup_row = QHBoxLayout(self.popup)
        popup_row.setContentsMargins(8, 4, 8, 4)
        popup_row.setSpacing(6)
        self.popup_value = ScaleValueButton(
            value_button.current_value, round(value_button.spin.minimum() * value_button.divisor),
            round(value_button.spin.maximum() * value_button.divisor),
            THUMBNAIL_BASE_SIZE if thumbnail else 1000, value_button.divisor, value_button.suffix, "")
        self.popup_value.valueChosen.connect(slider.setValue if thumbnail else pane.choose_zoom)
        value_button.valueChanged.connect(self.popup_value.set_value)
        popup_row.addWidget(self.popup_value)
        popup_row.addWidget(slider)
        self.popup.hide()
        pane.destroyed.connect(self.popup.deleteLater)
        for widget in (value_button, self.popup):
            widget.installEventFilter(self)
        for button in (value_button, self.popup_value):
            button.editor_menu.aboutToHide.connect(
                lambda: QTimer.singleShot(120, self, self.update_visibility))
        self.hide()

    def reposition(self):
        host = self.pane if self.thumbnail else self.parentWidget().parentWidget()
        if self.popup.parentWidget() is not host:
            self.popup.setParent(host)
        width = min(self.popup_value.sizeHint().width() + SLIDER_WIDTH + 22,
                    max(0, host.width() - 16))
        value_width = max(self.popup_value.minimumWidth(), self.popup_value.sizeHint().width())
        self.slider.setFixedWidth(max(1, width - value_width - 22))
        self.popup.resize(width, 38)
        anchor = self.value_button.mapTo(host, QPoint(self.value_button.width(), 0))
        bar_top = self.parentWidget().mapTo(host, QPoint(0, 0)).y()
        top = self.parentWidget().mapTo(host, QPoint(0, self.parentWidget().height())).y() + 2 if self.thumbnail else bar_top - self.popup.height() - 2
        self.popup.move(max(0, min(host.width() - width, anchor.x() - width)),
                        max(0, min(host.height() - self.popup.height(), top)))
        self.popup.setStyleSheet(
            f"#statusZoomToolbar{{background:{PALETTE['card']};border:1px solid {PALETTE['edge']};border-radius:8px;}}")
        self.popup_value.setToolTip(self.value_button.toolTip())
        self.popup_value.reset_button.setToolTip(self.value_button.reset_button.toolTip())
        self.popup_value.apply_style()
        self.popup.raise_()

    def update_visibility(self):
        expanded = self.isVisible() and (
            self.value_button.underMouse() or self.popup.underMouse()
            or self.value_button.editor_menu.isVisible() or self.popup_value.editor_menu.isVisible())
        if expanded:
            self.reposition()
        self.popup.setVisible(expanded)

    def hideEvent(self, event):
        self.popup.hide()
        self.value_button.editor_menu.hide()
        self.popup_value.editor_menu.hide()
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Enter and watched in (self.value_button, self.popup):
            self.update_visibility()
        elif event.type() == QEvent.Type.Leave and watched in (self.value_button, self.popup):
            QTimer.singleShot(120, self, self.update_visibility)
        elif watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            if self.popup.isVisible(): self.reposition()
        return super().eventFilter(watched, event)


class FullscreenToolbarGrip(QToolButton):
    def __init__(self, toolbar):
        super().__init__(toolbar)
        self.setFixedSize(28, 34)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._press = None
        self._origin = None
        self.setStyleSheet(
            f"QToolButton{{background:transparent;border:0;border-radius:6px;}}"
            f"QToolButton:hover{{background:{PALETTE['hover']};}}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._origin = self.parentWidget().pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._press
            if delta.manhattanLength() >= QApplication.startDragDistance():
                self.parentWidget().move_within_parent(self._origin + delta)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press = None
        self._origin = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PALETTE["muted"]))
        for y in (12, 17, 22):
            for x in (9, 14):
                painter.drawEllipse(QRectF(x, y, 2, 2))


class FullscreenImageToolbar(QFrame):
    """Image-pane controls shared by single-image and comparison full screen."""

    def __init__(self, owner, pages, parent):
        super().__init__(parent)
        self.owner = owner
        self.pages = list(pages)
        self.page = self.pages[0]
        self.user_positioned = False
        self.setObjectName("fullscreenToolbar")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 4, 8, 4)
        row.setSpacing(4)
        self.drag_grip = FullscreenToolbarGrip(self)
        row.addWidget(self.drag_grip)
        self.rotate_button = IconButton("rotate", "")
        self.mirror_h_button = IconButton("mirror-h", "")
        self.mirror_v_button = IconButton("mirror-v", "")
        for button, action in ((self.rotate_button, "rotate"), (self.mirror_h_button, "mirror_h"),
                               (self.mirror_v_button, "mirror_v")):
            button.clicked.connect(lambda _checked=False, method=action: getattr(self.page.image, method)())
            row.addWidget(button)
        self.mosaic_button = IconButton("mosaic", "", self)
        self.mosaic_button.setCheckable(True)
        self.mosaic_button.clicked.connect(lambda: self.page.image.mosaic_button.click())
        self.splice_button = IconButton("splice", "", self)
        self.splice_button.setCheckable(True)
        self.splice_button.clicked.connect(lambda: self.page.image.splice_button.click())
        if len(self.pages) == 1 and not owner.compare_enabled:
            row.addWidget(self.splice_button)
            row.addWidget(self.mosaic_button)
        else:
            self.splice_button.hide()
            self.mosaic_button.hide()
        row.addWidget(self.separator())
        self.sync_button = IconButton("sync", "")
        self.sync_button.setCheckable(True)
        self.sync_button.clicked.connect(self.owner.set_sync)
        if len(self.pages) > 1:
            row.addWidget(self.sync_button)
            row.addWidget(self.separator())
        self.background_button = IconButton("background", "")
        self.background_button.clicked.connect(self.show_background_menu)
        row.addWidget(self.background_button)
        self.background_menu = BackgroundColorMenu(self, IMAGE_BACKGROUND_COLORS, self.choose_background)
        row.addWidget(self.separator())
        self.fit_button = IconButton("fit", "")
        self.fit_button.setCheckable(True)
        self.fit_button.clicked.connect(self.toggle_fit)
        row.addWidget(self.fit_button)
        self.zoom_label = ScaleValueButton(1000, 1, 4000, 1000, 10, "%", "")
        self.zoom_label.valueChosen.connect(self.set_zoom)
        row.addWidget(self.zoom_label)
        self.zoom_slider = ReferenceSlider(Qt.Orientation.Horizontal, 1000, self)
        self.zoom_slider.setRange(1, 4000)
        self.zoom_slider.setFixedSize(110, 30)
        self.zoom_slider.logicalValueChanged.connect(self.set_zoom)
        row.addWidget(self.zoom_slider)
        self.setStyleSheet(
            f"#fullscreenToolbar{{background:{PALETTE['card']};border:1px solid {PALETTE['edge']};border-radius:10px;}}"
            "QSlider{background:transparent;border:0;}"
            f"QSlider::groove:horizontal{{height:5px;background:{PALETTE['edge']};border-radius:2px;}}"
            f"QSlider::handle:horizontal{{background:{PALETTE['accent']};width:15px;margin:-5px 0;border-radius:7px;}}")
        for page in self.pages:
            page.image.operationApplied.connect(self.refresh)
            page.image.fit_b.toggled.connect(self.refresh)
        self.refresh()

    def move_within_parent(self, position):
        parent = self.parentWidget()
        x = min(max(8, position.x()), max(8, parent.width() - self.width() - 8))
        y = min(max(8, position.y()), max(8, parent.height() - self.height() - 8))
        self.move(x, y)
        self.user_positioned = True

    def reposition(self):
        parent = self.parentWidget()
        if self.user_positioned:
            self.move_within_parent(self.pos())
        else:
            self.move(max(8, (parent.width() - self.width()) // 2),
                      max(8, parent.height() - self.height() - 20))
        self.raise_()

    def separator(self):
        return ToolbarSeparator()

    def toggle_fit(self, checked):
        pane = self.page.image
        pane.fullscreen_zoom = None if checked else 1.0
        pane.fit_b.setChecked(checked)
        if not checked: pane.set_zoom_percent(1000)
        pane.operationApplied.emit("fit", checked)
        self.refresh()
        self.refresh_fullscreen()

    def set_zoom(self, ticks):
        pane = self.page.image
        pane.fullscreen_zoom = ticks / 1000
        pane.set_zoom_percent(ticks)
        self.refresh()

    def show_background_menu(self):
        pane = self.page.image
        self.background_menu.configure(pane.labels, PALETTE, pane.background_mode)
        self.background_menu.open_at(self.background_button, pane.background_mode, above=True)

    def choose_background(self, mode):
        self.page.image.choose_background(mode)
        self.background_menu.hide()

    def refresh_fullscreen(self):
        full = self.window()
        if isinstance(full, ComparisonFullscreen): full.update_page(self.page)
        elif isinstance(full, SingleImageFullscreen): self.page.image.update_full_image()

    def refresh(self, *_):
        pane = self.page.image
        self.splice_button.setToolTip(shortcut_tooltip(pane.labels["splice"], "Alt+J"))
        self.splice_button.blockSignals(True)
        self.splice_button.setChecked(pane.splice_button.isChecked())
        self.splice_button.blockSignals(False)
        self.mosaic_button.setToolTip(shortcut_tooltip(pane.labels["mosaic"], "Alt+M"))
        self.mosaic_button.blockSignals(True)
        self.mosaic_button.setChecked(pane.mosaic_button.isChecked())
        self.mosaic_button.blockSignals(False)
        for button, label, key in ((self.rotate_button, "rotate", "Alt+R"),
                                   (self.mirror_h_button, "mh", "Alt+H"),
                                   (self.mirror_v_button, "mv", "Alt+V")):
            button.setToolTip(shortcut_tooltip(pane.labels[label], key))
        self.background_button.setToolTip(shortcut_tooltip(pane.labels["background"], "Alt+B"))
        self.background_button.set_swatch_color(pane.background_color())
        self.sync_button.blockSignals(True)
        self.sync_button.setChecked(self.owner.sync_enabled)
        self.sync_button.blockSignals(False)
        self.sync_button.setToolTip(pane.labels["sync_tools"])
        self.fit_button.blockSignals(True)
        self.fit_button.setChecked(pane.fullscreen_zoom is None)
        self.fit_button.blockSignals(False)
        self.fit_button.setToolTip(shortcut_tooltip(pane.labels["fit"], "Ctrl+0"))
        ticks = round((pane.fullscreen_zoom if pane.fullscreen_zoom is not None else pane.fullscreen_display_scale) * 1000)
        ticks = max(1, min(4000, ticks))
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(ticks)
        self.zoom_slider.blockSignals(False)
        self.zoom_label.set_value(ticks)
        self.zoom_label.setToolTip(pane.labels["edit_zoom"])
        self.zoom_slider.setToolTip(pane.labels["zoom"])
        self.drag_grip.setToolTip(pane.labels["drag_toolbar"])
        self.adjustSize()


class ThumbnailTile(QFrame):
    """A thumbnail card with its name above and optional modified time below."""
    clicked_path = Signal(Path, object)
    contextRequested = Signal(Path, QPoint)
    def __init__(self, path: Path, pixmap: QPixmap | None, size: int, selected: bool, show_modified=True, mtime_ns=...) -> None:
        super().__init__(); self.path = path; self.selected = selected; self.setFixedSize(size + 12, size + 38)
        self._drag_start = None
        layout = QVBoxLayout(self); layout.setContentsMargins(5, 5, 5, 5); layout.setSpacing(2)
        self.name = QLabel(path.name); self.name.setAlignment(Qt.AlignmentFlag.AlignCenter); self.name.setFixedHeight(20); self.name.setWordWrap(False)
        self.preview = QLabel(); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setFixedHeight(size)
        self.modified_label = QLabel()
        self.modified_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.modified_label.setFixedHeight(18)
        font = self.modified_label.font(); font.setPixelSize(10); self.modified_label.setFont(font)
        for label in (self.name, self.preview, self.modified_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if pixmap: self.preview.setPixmap(pixmap)
        layout.addWidget(self.name); layout.addWidget(self.preview); layout.addWidget(self.modified_label)
        self.set_size(size, show_modified)
        self.update_modified(mtime_ns)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.contextRequested.emit(self.path, self.mapToGlobal(pos)))
        self.apply_style()

    def set_size(self, size, show_modified):
        self.setFixedSize(size + 12, size + 38 + (20 if show_modified else 0))
        self.preview.setFixedHeight(size)
        self.modified_label.setVisible(show_modified)
        self.elide_modified()

    def update_modified(self, mtime_ns=...):
        try:
            if mtime_ns is ...: mtime_ns = self.path.stat().st_mtime_ns
            if mtime_ns is None: raise ValueError("No modification time")
            text = datetime.fromtimestamp(mtime_ns / 1_000_000_000).strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, ValueError, OverflowError):
            text = ""
        self.modified_label.setToolTip(text)
        self.elide_modified()

    def elide_modified(self):
        self.modified_label.setText(self.modified_label.fontMetrics().elidedText(
            self.modified_label.toolTip(), Qt.TextElideMode.ElideRight, max(0, self.width() - 12)))
    def apply_style(self) -> None:
        color = QColor(PALETTE["selection"] if self.selected else PALETTE["thumbnail_card"])
        text = QColor(PALETTE["selection_text"] if self.selected else PALETTE["text"])
        for label in (self.name, self.preview, self.modified_label):
            palette = label.palette()
            palette.setColor(QPalette.ColorRole.Window, color)
            palette.setColor(QPalette.ColorRole.WindowText, text)
            label.setPalette(palette)
            label.setAutoFillBackground(True)
        self._theme_revision = THEME_REVISION
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = PALETTE["selection"] if self.selected else PALETTE["thumbnail_card"]
        if not self.selected:
            painter.setPen(QPen(QColor(PALETTE["thumbnail_edge"]), 1))
        elif QColor(PALETTE["surface"]).lightness() < 128:
            painter.setPen(QPen(QColor(PALETTE["accent"]), 1))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 9, 9)
        painter.end()
    def mousePressEvent(self, event):
        self._drag_start = None
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)
    def mouseMoveEvent(self, event):
        if self._drag_start is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.position().toPoint() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                self._drag_start = None
                if self.path.is_file():
                    pane = self.parentWidget()
                    while pane is not None and not isinstance(pane, ThumbnailPane):
                        pane = pane.parentWidget()
                    paths = pane.drag_paths_for(self.path) if pane is not None else [self.path]
                    # Keep the drag source alive if a folder update rebuilds the tiles.
                    drag = QDrag(self.window())
                    data = QMimeData()
                    data.setUrls([QUrl.fromLocalFile(str(path.resolve())) for path in paths])
                    page = self.parentWidget()
                    while page is not None and not isinstance(page, FolderTab):
                        page = page.parentWidget()
                    if page is not None:
                        data.setData(COMPARISON_TAB_MIME, str(id(page)).encode("ascii"))
                        data.setData(COMPARISON_IMAGE_MIME, str(self.path.resolve()).encode("utf-8"))
                        data.setData(THUMBNAIL_FILES_MIME, json.dumps([str(path) for path in paths], ensure_ascii=False).encode("utf-8"))
                    drag.setMimeData(data)
                    pixmap = self.preview.pixmap()
                    if pixmap is not None and not pixmap.isNull():
                        pixmap = pixmap.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                        drag.setPixmap(pixmap)
                        drag.setHotSpot(QPoint(pixmap.width() // 2, pixmap.height() // 2))
                    drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, Qt.DropAction.IgnoreAction)
            event.accept()
            return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self, event):
        if self._drag_start is not None and event.button() == Qt.MouseButton.LeftButton:
            self.clicked_path.emit(self.path, event.modifiers())
        self._drag_start = None
        super().mouseReleaseEvent(event)


class FolderTile(ThumbnailTile):
    opened = Signal(Path)

    def __init__(self, path, size, show_modified, mtime_ns=...):
        super().__init__(path, None, size, False, show_modified, mtime_ns)
        self.setToolTip(str(path))
        self.setAccessibleName(path.name + "/")

    def set_size(self, size, show_modified):
        super().set_size(size, show_modified)
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 100, size / 100)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e4a91b"))
        painter.drawRoundedRect(QRectF(10, 23, 36, 26), 4, 4)
        painter.setBrush(QColor("#ffca28"))
        painter.drawRoundedRect(QRectF(10, 32, 80, 48), 5, 5)
        painter.end()
        self.preview.setPixmap(pixmap)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            if self._drag_start is not None and (event.position().toPoint() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                self._drag_start = None
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = None
            self.opened.emit(self.path)
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


PANE_DOCK_MIME = "application/x-picview-pane-dock"


class PaneDragHandle(QToolButton):
    def __init__(self, kind, tip, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.page = None
        self._drag_start = None
        self.setFixedSize(22, 34)
        self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.refresh_style()

    def refresh_style(self):
        self.setStyleSheet(f"QToolButton{{background:transparent;border:0;border-radius:6px;}}"
                           f"QToolButton:hover{{background:{PALETTE['hover']};}}"
                           f"QToolButton:pressed{{background:{PALETTE['pressed']};}}")
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.position().toPoint() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                self._drag_start = None
                if self.page is not None:
                    window = self.window()
                    if self.kind == "image" and getattr(window, "compare_enabled", False):
                        self.page = window.current_tab()
                    drag = QDrag(self)
                    mime = QMimeData()
                    mime.setData(PANE_DOCK_MIME, self.kind.encode("ascii"))
                    drag.setMimeData(mime)
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    drag.exec(Qt.DropAction.MoveAction)
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
                    self.page.hide_dock_preview()
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_start = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PALETTE["muted"]))
        painter.translate(0, (self.height() - 34) / 2)
        for y in (12, 17, 22):
            for x in (8, 13):
                painter.drawEllipse(QRectF(x, y, 2, 2))
        painter.end()


def compact_toolbar(host):
    host.setProperty("compact_toolbar", True)
    host.setFixedHeight(34)
    for child in host.children():
        if isinstance(child, IconButton): child.set_compact()
        elif isinstance(child, PaneDragHandle): child.setFixedHeight(34)


class ThumbnailPane(QFrame):
    selected = Signal(Path)
    folderOpened = Signal(Path)
    rowRequested = Signal(int)
    def __init__(self, labels: dict[str, str], parent=None):
        self.columns = 1
        super().__init__(parent); self.labels=labels; self.files=[]; self.selected_path=None; self.selected_paths=set(); self.selection_anchor=None; self.size=THUMBNAIL_BASE_SIZE; self.buttons={}; self.failed_paths=set()
        self.sort_mode = "natural"
        self.sort_descending = False
        self.show_modified = True
        self.directories = []
        self.folder_buttons = {}
        self.selected_directory = None
        self.setObjectName("card"); layout=QVBoxLayout(self); layout.setContentsMargins(2,0,2,2); layout.setSpacing(0)
        self.header_widget = QWidget(self)
        self.header_widget.setFixedHeight(34)
        self.header_widget.setMinimumWidth(0)
        self.header_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        header=QHBoxLayout(self.header_widget); header.setContentsMargins(0,0,0,0); header.setSpacing(4); self.drag_handle=PaneDragHandle("thumb", labels["drag_pane"]); header.addWidget(self.drag_handle); header.addStretch(); self.size_label=ScaleValueButton(self.size,72,260,THUMBNAIL_BASE_SIZE,1,"px",labels["edit_thumb"]); self.slider=ReferenceSlider(Qt.Orientation.Horizontal,THUMBNAIL_BASE_SIZE); self.slider.setRange(72,260); self.slider.setValue(self.size); self.slider.setFixedSize(SLIDER_WIDTH,30); self.slider.logicalValueChanged.connect(self._resize); self.size_label.valueChosen.connect(self.slider.setValue); layout.addWidget(self.header_widget)
        self.header_layout = header
        header.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.tab_slot = QWidget()
        self.tab_slot.setObjectName("thumbnailTabSlot")
        self.tab_slot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.tab_slot.setFixedHeight(34)
        self.tab_slot.setMaximumWidth(0)
        tab_layout = QHBoxLayout(self.tab_slot)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        header.insertWidget(1, self.tab_slot, 1)
        header.takeAt(2)  # The tab slot supplies the flexible space.
        compact_toolbar(self.header_widget)
        # Match the 42px single-image toolbar; the tab strip inside stays 34px.
        self.header_widget.setFixedHeight(TOOLBAR_HEIGHT)
        self.tab_slot.setFixedHeight(TOOLBAR_HEIGHT)
        self.drag_handle.setFixedHeight(TOOLBAR_HEIGHT)
        self.context_menu = QMenu(self)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame); set_widget_background(self.scroll.viewport(), PALETTE["pane"]); self.grid_host=QWidget(); self.grid_host.setObjectName("thumbnailGrid"); set_widget_background(self.grid_host, PALETTE["pane"]); self.grid=QGridLayout(self.grid_host); self.grid.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft); self.scroll.setWidget(self.grid_host); layout.addWidget(self.scroll)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumSize(54, 50)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.size_panel = AnchoredScalePanel(self, self.size_label, self.slider, thumbnail=True)
        header.addWidget(self.size_panel)
        self.size_panel.show()
        self.header_widget.installEventFilter(self.size_panel)
        self.grid_host.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid_host.customContextMenuRequested.connect(self.show_background_menu)
        self.selection_band = QRubberBand(QRubberBand.Shape.Rectangle, self.grid_host)
        self._selection_start = None
        self._selection_base = set()
        self._loaded = {}
        self.file_versions = None
        self._pending_paths = set()
        self._jobs = {}
        self._stopped = False
        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(10)
        self.preview_timer.timeout.connect(self.load_previews)
        self.layout_timer = QTimer(self)
        self.layout_timer.setSingleShot(True)
        self.layout_timer.timeout.connect(self.build)
        self.scroll.verticalScrollBar().valueChanged.connect(self.schedule_previews)
        self.scroll.verticalScrollBar().valueChanged.connect(self.refresh_visible_tile_styles)
        self.scroll.horizontalScrollBar().valueChanged.connect(self.refresh_visible_tile_styles)
        self.toolbar_overflow = ToolbarOverflow(self.header_widget, header, [self.drag_handle],
            lambda: self.labels["more_tools"],
            available_width=self.toolbar_width, flex_widgets=(self.tab_slot,))
        header.removeWidget(self.toolbar_overflow.more_button)
        header.insertWidget(header.indexOf(self.size_panel), self.toolbar_overflow.more_button)
        for widget in (self.scroll, self.scroll.viewport(), self.grid_host,
                       self.scroll.verticalScrollBar(), self.scroll.horizontalScrollBar()):
            widget.installEventFilter(self)
        self.scroll.viewport().setAcceptDrops(True)
        self.grid_host.setAcceptDrops(True)
        self.viewport_interaction = ViewportInteraction(self.scroll, self.grid_host,
            lambda direction: self.slider.setValue(self.slider.value() + direction * 10), pan=False)
        self.focus_outline = PaneFocusOutline(self)

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_card_background(self)

    def set_show_modified(self, show):
        self.show_modified = bool(show)
        self.build()

    def action_paths(self):
        """Items that file commands act on: the selected folder card, or the selected images."""
        if self.selected_directory is not None: return [self.selected_directory]
        return [path for path in self.files if path in self.selected_paths]

    def add_file_command(self, label, keys, command, enabled=True, **arguments):
        text = self.labels[label]
        action = self.context_menu.addAction(shortcut_tooltip(text, keys) if keys else text)
        action.triggered.connect(lambda checked=False: self.window().file_command(command, self.owner_page, **arguments))
        action.setEnabled(enabled)
        return action

    def show_file_menu(self, path, position):
        is_folder = path in self.folder_buttons
        if is_folder: self.select_directory(path)
        elif path not in self.selected_paths: self.select_clicked(path)
        menu = self.context_menu
        menu.clear()
        exists = path.exists()
        if is_folder:
            menu.addAction(self.labels["open_folder_item"], lambda: self.folderOpened.emit(path)).setEnabled(exists)
            menu.addAction(self.labels["open_folder_tab"], lambda: self.window().open_folder(path)).setEnabled(exists)
            menu.addSeparator()
        self.add_file_command("cut", CUT_KEYS, "cut_files", exists)
        copy = menu.addAction(shortcut_tooltip(self.labels["copy"], QKeySequence.StandardKey.Copy))
        copy.triggered.connect(lambda checked=False: copy_file(self.action_paths()))
        copy.setEnabled(exists)
        can_paste = bool(clipboard_files()[0])
        if is_folder: self.add_file_command("paste_into_folder", None, "paste_files", exists and can_paste, folder=path)
        else: self.add_file_command("paste", QKeySequence.StandardKey.Paste, "paste_files", can_paste)
        self.add_file_command("copy_path", COPY_PATH_KEYS, "copy_file_paths", exists)
        menu.addSeparator()
        self.add_file_command("rename", RENAME_KEYS, "rename_file", exists)
        self.add_file_command("delete", DELETE_KEYS, "delete_files", exists)
        self.add_file_command("delete_permanently", DELETE_PERMANENTLY_KEYS, "delete_files_permanently", exists)
        menu.addSeparator()
        self.add_file_command("reveal", None, "reveal_files", exists)
        properties = menu.addAction(shortcut_tooltip(self.labels["properties"], PROPERTIES_KEYS))
        properties.triggered.connect(lambda checked=False: self.open_properties(path))
        properties.setEnabled(exists)
        menu.popup(position)

    def show_background_menu(self, position):
        page = getattr(self, "owner_page", None)
        if page is None or page.folder is None: return
        menu = self.context_menu
        menu.clear()
        self.add_file_command("paste", QKeySequence.StandardKey.Paste, "paste_files", bool(clipboard_files()[0]))
        self.add_file_command("new_folder", NEW_FOLDER_KEYS, "new_folder", not self.window().compare_enabled)
        menu.addSeparator()
        menu.addAction(self.labels["select_all"], self.select_all).setEnabled(bool(self.files))
        self.add_file_command("refresh", REFRESH_KEYS, "refresh_files")
        menu.popup(self.grid_host.mapToGlobal(position))

    def open_properties(self, path):
        self.properties_dialog = show_properties(path, self, self.labels)

    def toolbar_width(self):
        margins = self.header_layout.contentsMargins()
        width = self.header_widget.width() - margins.left() - margins.right()
        if self.tab_slot.layout().count():
            strip = self.tab_slot.layout().itemAt(0).widget()
            target = min(420, max(1, strip.findChild(QTabBar).count()) * 150 + 42)
            reserved = max(0, min(target, max(190, round(width * .6)), width - 43 - self.size_panel.sizeHint().width() - self.header_layout.spacing()))
            self.tab_slot.setMinimumWidth(reserved)
        return width

    def eventFilter(self, watched, event):
        if watched in (self.scroll.viewport(), self.grid_host) and event.type() in (
                QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            if event.mimeData().hasFormat(THUMBNAIL_FILES_MIME):
                window = self.window()
                page = getattr(self, "owner_page", None)
                if page is not None and hasattr(window, "transfer_thumbnails_to_tab"):
                    copy_modifier = Qt.KeyboardModifier.AltModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier
                    action = Qt.DropAction.CopyAction if event.modifiers() & copy_modifier else Qt.DropAction.MoveAction
                    if event.type() != QEvent.Type.Drop or window.transfer_thumbnails_to_tab(event.mimeData(), page, action):
                        event.setDropAction(action)
                        event.accept()
                        return True
        if watched is self.grid_host:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self.scroll.setFocus(Qt.FocusReason.MouseFocusReason)
                self.selected_directory = None
                self._selection_start = event.position().toPoint()
                modifier = Qt.KeyboardModifier.MetaModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier
                self._selection_base = set(self.selected_paths) if event.modifiers() & modifier else set()
                self.selected_paths = self._selection_base.copy()
                self.selection_anchor = None
                self.refresh_selection_styles()
                return True
            if event.type() == QEvent.Type.MouseMove and self._selection_start is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    rect = QRect(self._selection_start, event.position().toPoint()).normalized()
                    self.selection_band.setGeometry(rect)
                    self.selection_band.show()
                    self.selected_paths = self._selection_base | {
                        path for path, tile in self.buttons.items() if rect.intersects(tile.geometry())
                    }
                    self.refresh_selection_styles()
                return True
            if event.type() == QEvent.Type.MouseButtonRelease and self._selection_start is not None:
                self._selection_start = None
                self.selection_band.hide()
                if self.selected_paths:
                    path = next(path for path in self.files if path in self.selected_paths)
                    self.selection_anchor = path
                    if path != self.selected_path:
                        self.selected_path = path
                        self.selected.emit(path)
                return True
        if event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            selection_modifier = Qt.KeyboardModifier.MetaModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier
            if event.key() == Qt.Key.Key_A and event.modifiers() == selection_modifier:
                if event.type() == QEvent.Type.KeyPress: self.select_all()
                event.accept()
                return True
            if self.selected_directory is not None and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                    event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier):
                if event.type() == QEvent.Type.KeyPress: self.folderOpened.emit(self.selected_directory)
                event.accept()
                return True
            if event.modifiers() == Qt.KeyboardModifier.ShiftModifier and event.key() in (
                    Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down) and self.selected_path in self.files:
                if event.type() == QEvent.Type.KeyPress:
                    offset = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1,
                              Qt.Key.Key_Up: -self.columns, Qt.Key.Key_Down: self.columns}[event.key()]
                    target = self.files[max(0, min(len(self.files) - 1, self.files.index(self.selected_path) + offset))]
                    self.select_clicked(target, Qt.KeyboardModifier.ShiftModifier)
                event.accept()
                return True
            if event.modifiers() == Qt.KeyboardModifier.NoModifier and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                if event.type() == QEvent.Type.KeyPress:
                    self.rowRequested.emit(-1 if event.key() == Qt.Key.Key_Up else 1)
                event.accept()
                return True
        return super().eventFilter(watched, event)

    def select_clicked(self, path, modifiers=Qt.KeyboardModifier.NoModifier):
        self.scroll.setFocus(Qt.FocusReason.MouseFocusReason)
        if path not in self.files: return
        self.selected_directory = None
        selection_modifier = Qt.KeyboardModifier.MetaModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier
        if modifiers & Qt.KeyboardModifier.ShiftModifier and self.selection_anchor in self.files:
            start, end = sorted((self.files.index(self.selection_anchor), self.files.index(path)))
            selection = set(self.files[start:end + 1])
            self.selected_paths = self.selected_paths | selection if modifiers & selection_modifier else selection
        elif modifiers & selection_modifier:
            if path in self.selected_paths: self.selected_paths.remove(path)
            else: self.selected_paths.add(path)
            self.selection_anchor = path
        else:
            self.selected_paths = {path}
            self.selection_anchor = path
        if path in self.selected_paths:
            self.selected_path = path
            self.selected.emit(path)
        elif self.selected_path == path:
            self.selected_path = next((item for item in self.files if item in self.selected_paths), path)
            self.selected.emit(self.selected_path)
        self.refresh_selection_styles()

    def select_all(self):
        self.selected_directory = None
        self.selected_paths = set(self.files)
        self.selection_anchor = self.selected_path
        self.refresh_selection_styles()

    def drag_paths_for(self, path):
        if path not in self.selected_paths:
            self.selected_paths = {path}
            self.selection_anchor = path
            self.refresh_selection_styles()
        return [item for item in self.files if item in self.selected_paths and item.is_file()]

    def refresh_selection_styles(self):
        for path, tile in self.folder_buttons.items():
            if tile.selected != (path == self.selected_directory):
                tile.selected = path == self.selected_directory
                tile.apply_style()
        for path, tile in self.buttons.items():
            selected = path in self.selected_paths
            if tile.selected != selected:
                tile.selected = selected
                tile.apply_style()

    def select_directory(self, path, _modifiers=None):
        if path not in self.directories: return
        self.scroll.setFocus(Qt.FocusReason.MouseFocusReason)
        self.selected_directory = path
        self.selected_paths.clear()
        self.refresh_selection_styles()

    def set_directories(self, directories):
        if directories == self.directories: return
        self.directories = directories
        if self.selected_directory not in directories: self.selected_directory = None
        self.build()

    def set_files(self, files, selected=None, *, emit_selection=True):
        previous = self.selected_path
        self.files=files; self.selected_path=selected if selected in files else (files[0] if files else None)
        self.selected_paths.intersection_update(files)
        if self.selected_path != previous or not self.selected_paths:
            self.selected_paths = {self.selected_path} if self.selected_path else set()
        if self.selection_anchor not in files: self.selection_anchor = self.selected_path
        if self.selected_directory is not None: self.selected_paths.clear()
        self.build()
        if emit_selection and self.selected_path: self.selected.emit(self.selected_path)
    def _resize(self,v): self.size=v; self.size_label.set_value(v); self.build()
    def build(self):
        if self._stopped or getattr(self, "defer_build", False): return
        wanted = set(self.files)
        for path in list(self.buttons):
            if path not in wanted:
                tile = self.buttons.pop(path)
                self.grid.removeWidget(tile)
                tile.deleteLater()
                self._loaded.pop(path, None)
        self.failed_paths.intersection_update(wanted)
        self._pending_paths.intersection_update(wanted)
        cols = max(1, self.scroll.viewport().width() // (self.size + 20))
        signature = (cols, self.size, self.show_modified, tuple(self.directories), tuple(self.files))
        rearrange = signature != getattr(self, "_layout_signature", None)
        self._layout_signature = signature
        self.columns = cols
        for path in list(self.folder_buttons):
            if path not in self.directories:
                tile = self.folder_buttons.pop(path)
                self.grid.removeWidget(tile)
                tile.deleteLater()
        for index, path in enumerate(self.directories):
            tile = self.folder_buttons.get(path)
            if tile is None:
                version = self.file_versions.get(path) if self.file_versions is not None else None
                mtime = (version[1] if version is not None else None) if self.file_versions is not None else ...
                tile = FolderTile(path, self.size, self.show_modified, mtime)
                tile.clicked_path.connect(self.select_directory)
                tile.opened.connect(self.folderOpened.emit)
                tile.contextRequested.connect(self.show_file_menu)
                self.folder_buttons[path] = tile
            tile.set_size(self.size, self.show_modified)
            tile.apply_style()
            self.grid.addWidget(tile, index // cols, index % cols)
        for index, path in enumerate(self.files):
            if index % 32 == 0: loading_checkpoint()
            tile = self.buttons.get(path)
            new = tile is None
            if new:
                version = self.file_versions.get(path) if self.file_versions is not None else None
                mtime = (version[1] if version is not None else None) if self.file_versions is not None else ...
                tile = ThumbnailTile(path, None, self.size, path in self.selected_paths, self.show_modified, mtime)
                tile.clicked_path.connect(self.select_clicked)
                tile.contextRequested.connect(self.show_file_menu)
                self.buttons[path] = tile
            selected = path in self.selected_paths
            if tile.selected != selected:
                tile.selected = selected
                tile.apply_style()
            resized = tile.size() != QSize(self.size + 12, self.tile_height())
            if resized:
                tile.set_size(self.size, self.show_modified)
            if new or rearrange or resized:
                position = index + len(self.directories)
                self.grid.addWidget(tile, position // cols, position % cols)
            if self._loaded.get(path) != self.preview_key(path):
                self._pending_paths.add(path)
        self.schedule_previews()
        self.refresh_visible_tile_styles()

    def refresh_visible_tile_styles(self, *_):
        if not self.isVisible(): return
        for tile in self.folder_buttons.values():
            if getattr(tile, "_theme_revision", -1) != THEME_REVISION: tile.apply_style()
        viewport = self.scroll.viewport()
        row_height = max(1, self.tile_height() + max(0, self.grid.verticalSpacing()))
        first_row = max(0, self.scroll.verticalScrollBar().value() // row_height - 1)
        last_row = (self.scroll.verticalScrollBar().value() + viewport.height()) // row_height + 2
        for path in (self.directories + self.files)[first_row * self.columns:last_row * self.columns]:
            tile = self.buttons.get(path)
            if tile is not None and getattr(tile, "_theme_revision", -1) != THEME_REVISION:
                tile.apply_style()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "layout_timer"): self.layout_timer.start(0)

    def schedule_previews(self, *_):
        if not self._stopped and not self.preview_timer.isActive() and (self._pending_paths or self._jobs):
            self.preview_timer.start()

    def preview_key(self, path):
        if self.file_versions is not None:
            return THUMBNAILS.key(path, self.size, self.devicePixelRatioF(), version=self.file_versions.get(path))
        return THUMBNAILS.key(path, self.size, self.devicePixelRatioF())

    def preview_order(self):
        # Prioritize the viewport and one nearby row, then decode the rest.
        row_height = self.tile_height() + max(0, self.grid.verticalSpacing())
        first_row = max(0, self.scroll.verticalScrollBar().value() // row_height - 1)
        last_row = (self.scroll.verticalScrollBar().value() + self.scroll.viewport().height()) // row_height + 2
        visible = (self.directories + self.files)[first_row * self.columns:last_row * self.columns]
        priority = list(dict.fromkeys(visible + ([self.selected_path] if self.selected_path else [])))
        seen = set(priority)
        return [path for path in priority + [p for p in self.files if p not in seen] if path in self._pending_paths]

    def tile_height(self):
        return self.size + 38 + (20 if self.show_modified else 0)

    def apply_preview(self, key, image):
        path = key[0]
        if path not in self.buttons: return
        self.buttons[path].preview.setPixmap(QPixmap.fromImage(image))
        self._loaded[path] = key
        self.failed_paths.discard(path)
        self._pending_paths.discard(path)

    def load_previews(self):
        if self._stopped: return
        THUMBNAILS.collect()
        for key, future in list(self._jobs.items()):
            if not future.done(): continue
            del self._jobs[key]
            path = key[0]
            if path not in self.buttons: continue
            if key != self.preview_key(path):
                self._pending_paths.add(path)
                continue
            if future.cancelled():
                self._pending_paths.add(path)
            elif future.exception() is not None:
                self.failed_paths.add(path)
                self._pending_paths.discard(path)
            else:
                self.apply_preview(key, future.result())
        if len(self._jobs) >= 2: return
        busy = {key[0] for key in self._jobs}
        applied = 0
        for path in self.preview_order():
            if path in busy: continue
            key = self.preview_key(path)
            image = THUMBNAILS.get(key)
            if image is not None:
                self.apply_preview(key, image)
                applied += 1
                if applied >= 12: break
            elif len(self._jobs) < 2:
                self._jobs[key] = THUMBNAILS.request(key)
            else:
                break
        if not self._pending_paths and not self._jobs: self.preview_timer.stop()

    def refresh_previews(self, paths):
        requested = set(paths).intersection(self.buttons)
        for path in requested:
            THUMBNAILS.invalidate(path)
            self._pending_paths.add(path)
        self.schedule_previews()
        # Full-image reloads can proceed independently of thumbnail decoding.
        return requested

    def shutdown(self):
        self._stopped = True
        self.preview_timer.stop()
        self.layout_timer.stop()
        self._pending_paths.clear()
        for future in self._jobs.values(): future.cancel()
        self._jobs.clear()

    def select(self,path):
        if path not in self.files: return
        self.selected_directory = None
        self.selected_path=path
        self.selected_paths = {path}
        self.selection_anchor = path
        self.refresh_selection_styles()
        if path in self.buttons: self.scroll.ensureWidgetVisible(self.buttons[path])
        self.selected.emit(path)
        QTimer.singleShot(0, self, self.ensure_selection_visible)

    def ensure_selection_visible(self):
        if self.selected_path in self.buttons:
            self.grid.activate()
            self.scroll.ensureWidgetVisible(self.buttons[self.selected_path])


class ToolbarSeparator(QFrame):
    def __init__(self):
        super().__init__()
        self.setFixedSize(1, 18)

    def paintEvent(self, event):
        painter = QPainter(self)
        color = QColor(PALETTE["edge"])
        color.setAlpha(110)
        painter.setPen(color)
        painter.drawLine(0, 0, 0, self.height() - 1)
        painter.end()


def separate_tools(layout):
    layout.addWidget(ToolbarSeparator())


class ToolbarOverflow(QObject):
    """Expose hidden controls directly in one live popup panel."""
    def __init__(self, host, layout, hide_order, title, slider_editors=None, available_width=None, flex_widgets=(),
                 more_button=None, extra_controls=(), footer_text=None):
        super().__init__(host)
        self.host, self.layout = host, layout
        self.hide_order, self.title = hide_order, title
        self.slider_editors = slider_editors or {}
        self.flex_widgets = set(flex_widgets)
        self.external_more = more_button is not None
        self.extra_controls = list(extra_controls)
        self.footer_text = footer_text
        if more_button is not None: layout.removeWidget(more_button)
        self.available_width = available_width or (lambda: host.width() - layout.contentsMargins().left() - layout.contentsMargins().right())
        self.items = [layout.itemAt(index) for index in range(layout.count())]
        self.widgets = [item.widget() for item in self.items if item.widget() is not None]
        self.spaces = {index: item.spacerItem().sizeHint().width() for index, item in enumerate(self.items)
                       if item.spacerItem() is not None and layout.stretch(index) == 0}
        self.separators = [index for index, item in enumerate(self.items) if isinstance(item.widget(), ToolbarSeparator)]
        self.overflowed = []
        self.more_button = more_button or IconButton("more", title(), host)
        if host.property("compact_toolbar") is True: self.more_button.set_compact()
        self.more_button.setAccessibleName(title())
        self.menu = QMenu(self.more_button)
        self.menu.aboutToShow.connect(self.populate_menu)
        self.more_button.setMenu(self.menu)
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_button.hide()
        layout.addWidget(self.more_button)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.update)
        host.installEventFilter(self)
        self.timer.start(0)

    def dispose(self):
        self.timer.stop()
        self.host.removeEventFilter(self)
        self.menu.hide()
        self.layout.removeWidget(self.more_button)
        self.more_button.setMenu(None)
        self.menu.deleteLater()
        if not self.external_more: self.more_button.deleteLater()
        self.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.update()
        elif event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.FontChange):
            self.timer.start(0)
        return super().eventFilter(watched, event)

    def decoration_state(self, visible):
        shown = set()
        spaces = dict(self.spaces)
        pending = []
        has_content = False
        for index, item in enumerate(self.items):
            widget = item.widget()
            if isinstance(widget, ToolbarSeparator):
                pending.append(index)
            elif widget in visible:
                if has_content and pending: shown.add(self.items[pending[-1]].widget())
                has_content = True
                pending.clear()
        for index in self.separators:
            if self.items[index].widget() not in shown:
                for neighbor in (index - 1, index + 1):
                    if neighbor in spaces: spaces[neighbor] = 0
        return shown, spaces

    def required_width(self, visible, more):
        separators, spaces = self.decoration_state(visible)
        shown = [widget for widget in self.widgets if widget in visible or widget in separators]
        widths = [widget.minimumWidth() if widget in self.flex_widgets else
                  0 if widget.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Ignored else
                  min(widget.maximumWidth(), max(widget.minimumWidth(), widget.sizeHint().width())) for widget in shown]
        count = len(shown) + int(more)
        return sum(widths) + sum(spaces.values()) + (self.more_button.width() if more else 0) + max(0, count - 1) * self.layout.spacing()

    def update(self):
        width = self.available_width()
        if width <= 0: return
        visible = {widget for widget in self.widgets if not isinstance(widget, ToolbarSeparator)
                   and widget.property("toolbar_available") is not False}
        hidden = []
        if self.required_width(visible, bool(self.extra_controls)) > width:
            for widget in self.hide_order:
                if widget not in visible: continue
                group = next(({slider, editor} for slider, editor in self.slider_editors.items()
                              if widget in (slider, editor)), {widget})
                for member in group:
                    if member in visible:
                        visible.discard(member)
                        hidden.append(member)
                if self.required_width(visible, True) <= width: break
            if self.required_width(visible, True) > width:
                visible = {widget for widget in visible if widget in self.flex_widgets
                           or widget.sizePolicy().horizontalPolicy() != QSizePolicy.Policy.Ignored}
        if width < 120:
            visible = {widget for widget in visible if widget in self.flex_widgets or
                       (widget.sizePolicy().horizontalPolicy() != QSizePolicy.Policy.Ignored
                        and not isinstance(widget, PaneDragHandle))}
        separators, spaces = self.decoration_state(visible)
        changed = False
        for widget in self.widgets:
            show = widget in visible or widget in separators
            if widget.isHidden() == show:
                widget.setVisible(show)
                changed = True
        for index, value in spaces.items():
            spacer = self.items[index].spacerItem()
            if spacer.sizeHint().width() != value:
                spacer.changeSize(value, 0)
                changed = True
        self.overflowed = [widget for widget in self.widgets if widget in hidden]
        show_more = bool(hidden or self.extra_controls)
        if self.more_button.isHidden() == show_more:
            self.more_button.setVisible(show_more)
            changed = True
        self.more_button.setToolTip(self.title())
        self.more_button.setAccessibleName(self.title())
        if changed: self.layout.invalidate()

    def populate_menu(self):
        self.menu.clear()
        panel = QWidget()
        panel.setObjectName("overflowPanel")
        panel.setStyleSheet(
            f"#overflowPanel{{background:{PALETTE['card']};color:{PALETTE['text']};}}"
            f"QToolTip{{background:{PALETTE['card']};color:{PALETTE['text']};border:1px solid {PALETTE['edge']};}}")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        buttons = QGridLayout()
        buttons.setSpacing(4)
        layout.addLayout(buttons)
        self.panel_controls = {}
        added = set()
        count = 0
        for widget in self.overflowed + self.extra_controls:
            if isinstance(widget, PaneDragHandle): continue
            control = self.slider_editors.get(widget, widget)
            if control in added: continue
            added.add(control)
            if isinstance(control, ScaleValueButton):
                source = next((slider for slider, editor in self.slider_editors.items() if editor is control), None)
                row = QHBoxLayout()
                value_button = ScaleValueButton(
                    control.current_value, round(control.spin.minimum() * control.divisor),
                    round(control.spin.maximum() * control.divisor),
                    source.reference_value if source is not None else control.current_value,
                    control.divisor, control.suffix, control.toolTip(), panel)
                value_button.valueChosen.connect(control.valueChosen.emit)
                row.addWidget(value_button)
                self.panel_controls[control] = value_button
                if source is not None:
                    slider = ReferenceSlider(Qt.Orientation.Horizontal, source.reference_value, panel)
                    slider.setRange(source.minimum(), source.maximum())
                    slider.setValue(source.value())
                    slider.setFixedSize(140, 30)
                    slider.setStyleSheet(source.styleSheet())
                    slider.logicalValueChanged.connect(source.setValue)
                    source.logicalValueChanged.connect(slider.setValue)
                    slider.logicalValueChanged.connect(value_button.set_value)
                    row.addWidget(slider)
                    self.panel_controls[source] = slider
                layout.addLayout(row)
            elif isinstance(control, QToolButton):
                button = IconButton(getattr(control, "kind", "more"), control.toolTip() or control.text(), panel)
                if control.property("toolbar_dropdown"): button.set_dropdown()
                button.set_swatch_color(control.property("swatch_color"))
                button.setCheckable(control.isCheckable())
                button.setChecked(control.isChecked())
                button.setEnabled(control.isEnabled())
                button.clicked.connect(lambda checked=False, control=control: self.activate_panel_button(control))
                if control.isCheckable(): control.toggled.connect(button.setChecked)
                if control.menu() is not None:
                    button.setMenu(control.menu())
                    button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                buttons.addWidget(button, count // 6, count % 6)
                self.panel_controls[control] = button
                count += 1
            else: continue
        if self.footer_text:
            version = QLabel(self.footer_text, panel)
            version.setObjectName("settingsVersion")
            version.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            version.setStyleSheet(f"color:{PALETTE['muted']};padding-top:4px;")
            layout.addWidget(version)
        action = QWidgetAction(self.menu)
        action.setDefaultWidget(panel)
        self.menu.addAction(action)

    def activate_panel_button(self, control):
        self.menu.hide()
        control.click()


class ImagePane(QFrame):
    informationChanged = Signal()
    loaded = Signal()
    interacted = Signal()
    operationApplied = Signal(str, object)
    comparisonCloseRequested = Signal()

    def __init__(self, labels, parent=None):
        super().__init__(parent); self.labels=labels; self.path=None; self.frames=[]; self.index=0; self.rotation=0; self.fh=False; self.fv=False; self.zoom=1.0; self.fit_to_pane=False; self.auto_scale=False; self._applying_auto_scale=False; self.display_scale=1.0; self.fullscreen_zoom=None; self.fullscreen_display_scale=1.0; self.full_window=None; self.timer=QTimer(self); self.timer.timeout.connect(self.next_frame)
        self.setObjectName("card"); layout=QVBoxLayout(self); layout.setContentsMargins(2,0,2,2); layout.setSpacing(0)
        self.comparison_title = None
        self.crop = (0., 0., 1., 1.)
        self.undo_stack = []
        self.redo_stack = []
        self._crop_before = None
        self._saved_state = None
        self._saved_version = None
        self.animation_loop = 0
        self.network_reader = LatestRequest(self, IMAGE_POOL)
        self._loading_path = None
        self._network_load_failed = False
        self.comparison_selected = False
        self._comparison_reorder_start = None
        self._comparison_reorder_dragging = False
        self._comparison_reorder_target = None
        self._drag_ghost = None
        self._drag_placeholder = None
        self.resize_refresh_timer = QTimer(self)
        self.resize_refresh_timer.setSingleShot(True)
        self.resize_refresh_timer.timeout.connect(self.refresh_after_resize)
        self.background_mode = "default"
        bar=QHBoxLayout(); self.drag_handle=PaneDragHandle("image", labels["drag_pane"]); bar.addWidget(self.drag_handle); self.rotate_b=IconButton("rotate",labels["rotate"]); self.mh=IconButton("mirror-h",labels["mh"]); self.mv=IconButton("mirror-v",labels["mv"]); self.fit_b=IconButton("fit",labels["fit"]); self.fit_b.setCheckable(True); self.fit_b.toggled.connect(self.set_fit); self.full=IconButton("fullscreen",labels["full"])
        self.fit_b.clicked.connect(lambda checked: self.operationApplied.emit("fit", self.fit_to_pane))
        self.save_button = IconButton("save", labels["save_image"])
        self.save_button.clicked.connect(self.save_image)
        self.save_as_button = IconButton("save-as", labels["save_as"])
        self.save_as_button.clicked.connect(self.save_image_as)
        bar.addWidget(self.save_button)
        bar.addWidget(self.save_as_button)
        separate_tools(bar)
        for b,fn in ((self.rotate_b,self.rotate),(self.mh,self.mirror_h),(self.mv,self.mirror_v)): b.clicked.connect(fn); bar.addWidget(b)
        self.crop_button = IconButton("crop", labels["crop"])
        self.crop_button.setCheckable(True)
        self.crop_button.setEnabled(False)
        self.crop_button.toggled.connect(self.set_crop_active)
        bar.addWidget(self.crop_button)
        self.splice_button = IconButton("splice", labels["splice"])
        self.splice_button.setCheckable(True)
        self.splice_button.setEnabled(False)
        self.splice_button.toggled.connect(self.set_splice_active)
        bar.addWidget(self.splice_button)
        self.splice_gap, self.splice_wave = SPLICE_GAP, False
        self.splice_options_button = IconButton("tab-list", labels["splice_options"])
        self.splice_options_button.set_dropdown()
        self.splice_options_menu = QMenu(self.splice_options_button)
        options = QWidget(self.splice_options_menu)
        options_layout = QVBoxLayout(options)
        options_layout.setContentsMargins(10, 8, 10, 8)
        options_layout.setSpacing(6)
        gap_row = QHBoxLayout()
        self.splice_gap_label = QLabel(labels["splice_gap"], options)
        self.splice_gap_spin = QSpinBox(options)
        self.splice_gap_spin.setRange(0, 200)
        self.splice_gap_spin.setValue(SPLICE_GAP)
        self.splice_gap_spin.valueChanged.connect(self.set_splice_gap)
        gap_row.addWidget(self.splice_gap_label)
        gap_row.addWidget(self.splice_gap_spin)
        options_layout.addLayout(gap_row)
        self.splice_wave_check = QCheckBox(labels["splice_wave"], options)
        self.splice_wave_check.toggled.connect(self.set_splice_wave)
        options_layout.addWidget(self.splice_wave_check)
        amplitude_row = QHBoxLayout()
        self.splice_amplitude_label = QLabel(labels["splice_amplitude"], options)
        self.splice_amplitude_spin = QDoubleSpinBox(options)
        self.splice_amplitude_spin.setDecimals(1)
        self.splice_amplitude_spin.setSingleStep(0.5)
        self.splice_amplitude_spin.setRange(0, wave_geometry(SPLICE_GAP)[2])
        self.splice_amplitude_spin.setValue(2.0)
        self.splice_amplitude_spin.setEnabled(False)
        self.splice_amplitude_label.setEnabled(False)
        amplitude_row.addWidget(self.splice_amplitude_label)
        amplitude_row.addWidget(self.splice_amplitude_spin)
        options_layout.addLayout(amplitude_row)
        color_row = QHBoxLayout()
        self.splice_color_label = QLabel(labels["splice_color"], options)
        self.splice_color_button = QPushButton(options)
        self.splice_color_button.setFixedWidth(60)
        self.splice_color_button.clicked.connect(self.choose_splice_color)
        self.splice_wave_color = SPLICE_WAVE_COLOR
        self.update_splice_color_button()
        color_row.addWidget(self.splice_color_label)
        color_row.addWidget(self.splice_color_button)
        options_layout.addLayout(color_row)
        self.splice_reset_button = QPushButton(labels["splice_reset"], options)
        self.splice_reset_button.clicked.connect(self.reset_splice_options)
        options_layout.addWidget(self.splice_reset_button)
        options_action = QWidgetAction(self.splice_options_menu)
        options_action.setDefaultWidget(options)
        self.splice_options_menu.addAction(options_action)
        self.splice_options_button.setMenu(self.splice_options_menu)
        self.splice_options_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bar.addWidget(self.splice_options_button)
        self.mosaic_button = IconButton("mosaic", labels["mosaic"])
        self.mosaic_button.setCheckable(True)
        self.mosaic_button.setEnabled(False)
        self.mosaic_button.toggled.connect(self.set_mosaic_active)
        bar.addWidget(self.mosaic_button)
        bar.setSpacing(4)
        separate_tools(bar)
        self.full.clicked.connect(self.open_full)
        self.background_button = IconButton("background", labels["background"])
        self.background_button.clicked.connect(self.show_background_menu)
        self.sync_button = IconButton("sync", labels["sync_tools"])
        self.sync_button.setCheckable(True)
        self.sync_button.setEnabled(False)
        self.sync_button.setProperty("toolbar_available", False)
        self.sync_button.hide()
        bar.addWidget(self.sync_button)
        self.end_compare_button = IconButton("compare-exit", labels["compare_exit"])
        self.end_compare_button.clicked.connect(lambda: self.window().set_compare(False))
        self.end_compare_button.setProperty("toolbar_available", False)
        self.end_compare_button.hide()
        bar.addWidget(self.end_compare_button)
        separate_tools(bar)
        self.background_menu = BackgroundColorMenu(self, IMAGE_BACKGROUND_COLORS, self.choose_background)
        self.background_panel = self.background_menu.panel
        self.background_choices = self.background_menu.choices
        self.filename_label=QLabel(); self.filename_label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.filename_label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed); bar.addWidget(self.filename_label,1)
        self.filename_label.setProperty("toolbar_available", False)
        self.filename_label.hide()
        bar.addStretch(1)
        self._toolbar_stretch_index = bar.count() - 1
        bar.insertWidget(bar.indexOf(self.end_compare_button) + 1, self.background_button)
        self.zoom_label=ScaleValueButton(1000,1,4000,1000,10,"%",labels["edit_zoom"]); self.slider=ReferenceSlider(Qt.Orientation.Horizontal,1000); self.slider.setRange(1,4000); self.slider.setValue(1000); self.slider.logicalValueChanged.connect(self.set_zoom_percent); self.zoom_label.valueChosen.connect(self.choose_zoom); self.slider.setFixedSize(SLIDER_WIDTH,30)
        self.toolbar_widget = QWidget(self)
        self.toolbar_widget.setLayout(bar)
        compact_toolbar(self.toolbar_widget)
        self.toolbar_widget.setFixedHeight(TOOLBAR_HEIGHT)
        bar.setContentsMargins(0, 4, 0, 4)
        self.toolbar_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        bar.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumSize(54, 50)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.toolbar_overflow = ToolbarOverflow(self.toolbar_widget, bar,
            [self.end_compare_button, self.sync_button, self.background_button, self.save_as_button, self.save_button, self.mv, self.mh, self.rotate_b, self.mosaic_button, self.splice_options_button, self.splice_button, self.crop_button, self.filename_label, self.drag_handle],
            lambda: self.labels["more_tools"])
        layout.addWidget(self.toolbar_widget)
        self.comparison_header = QWidget(self)
        comparison_row = QHBoxLayout(self.comparison_header)
        comparison_row.setContentsMargins(4, 0, 4, 0)
        comparison_row.setSpacing(4)
        self.comparison_label = QLabel(self.comparison_header)
        self.comparison_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        comparison_row.addWidget(self.comparison_label, 1)
        self.comparison_close = TabCloseButton(self.comparison_header)
        self.comparison_close.setToolTip(labels["compare_close"])
        self.comparison_close.clicked.connect(self.comparisonCloseRequested.emit)
        comparison_row.addWidget(self.comparison_close)
        self.comparison_header.setFixedHeight(24)
        self.comparison_header.hide()
        layout.addWidget(self.comparison_header)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(False); self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter); self.scroll.setFrameShape(QFrame.Shape.NoFrame); self.scroll.viewport().setStyleSheet(f"background:{PALETTE['pane']};"); self.label=CropLabel(labels["empty"]); self.label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.label.setStyleSheet(f"color:{PALETTE['muted']};background:transparent;"); self.scroll.setWidget(self.label); layout.addWidget(self.scroll)
        # Keep the same 4px image-area inset at every zoom, even when scrolling.
        self.scroll.setViewportMargins(4, 4, 4, 4)
        self.label.cropStarted.connect(self.begin_crop)
        self.label.cropChanged.connect(lambda crop: self.set_crop(crop, record=False))
        self.label.cropFinished.connect(self.finish_crop)
        self.label.mosaicSelected.connect(self.apply_mosaic)
        self.label.spliceSelected.connect(self.apply_splice)
        for target in (self, self.comparison_header, self.scroll, self.scroll.viewport(), self.label):
            target.setAcceptDrops(True)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.zoom_panel = AnchoredScalePanel(self, self.zoom_label, self.slider)
        self.toolbar = bar
        self.update_shortcut_tooltips()
        self.apply_background()
        for widget in self.findChildren(QWidget): widget.installEventFilter(self)
        self.viewport_interaction = ViewportInteraction(self.scroll, self.label,
            lambda direction: self.adjust_zoom(direction * 10), self.interacted.emit)
        self.focus_outline = PaneFocusOutline(self)

    def update_shortcut_tooltips(self):
        self.splice_button.setToolTip(shortcut_tooltip(self.labels["splice"], "Alt+J"))
        self.splice_button.setAccessibleName(self.labels["splice"])
        self.splice_options_button.setToolTip(self.labels["splice_options"])
        self.splice_options_button.setAccessibleName(self.labels["splice_options"])
        self.splice_gap_label.setText(self.labels["splice_gap"])
        self.splice_wave_check.setText(self.labels["splice_wave"])
        self.splice_amplitude_label.setText(self.labels["splice_amplitude"])
        self.splice_color_label.setText(self.labels["splice_color"])
        self.splice_reset_button.setText(self.labels["splice_reset"])
        self.mosaic_button.setToolTip(shortcut_tooltip(self.labels["mosaic"], "Alt+M"))
        self.mosaic_button.setAccessibleName(self.labels["mosaic"])
        for button, key in ((self.crop_button, "crop"),):
            button.setToolTip(shortcut_tooltip(self.labels[key], "Alt+C"))
            button.setAccessibleName(self.labels[key])
        for button, key, shortcut in ((self.save_button, "save_image", QKeySequence.StandardKey.Save),
                                      (self.save_as_button, "save_as", QKeySequence.StandardKey.SaveAs)):
            button.setToolTip(shortcut_tooltip(self.labels[key], shortcut))
            button.setAccessibleName(self.labels[key])
        for button, label, keys in ((self.fit_b, "fit", "Ctrl+0"), (self.rotate_b, "rotate", "Alt+R"),
                                    (self.mv, "mv", "Alt+V"), (self.mh, "mh", "Alt+H")):
            button.setToolTip(shortcut_tooltip(self.labels[label], keys))
        self.full.setToolTip(shortcut_tooltip(self.labels["full"], "F11"))
        self.zoom_label.setToolTip(shortcut_tooltip(self.labels["edit_zoom"], "+", "-", "Ctrl+Alt+0"))
        self.slider.setToolTip(shortcut_tooltip(self.labels["zoom"], "+", "-", "Ctrl+Alt+0"))
        self.zoom_label.reset_button.setToolTip(shortcut_tooltip("100%", "Ctrl+Alt+0"))
        self.sync_button.setToolTip(self.labels["sync_tools"])
        self.comparison_close.setToolTip(self.labels["compare_close"])
        self.end_compare_button.setToolTip(self.labels["compare_exit"])

    def background_color(self):
        return IMAGE_BACKGROUND_COLORS[self.background_mode] or PALETTE["pane"]

    def apply_background(self):
        color = self.background_color()
        self.background_button.set_swatch_color(color)
        self.zoom_panel.update()
        set_widget_background(self.scroll, color)
        self.scroll.viewport().setStyleSheet(f"background:{color};")
        if self.full_window is not None:
            self.full_window.set_background(color)
        self.update_comparison_fullscreen()
        self.background_button.setToolTip(shortcut_tooltip(self.labels["background"], "Alt+B"))
        self.background_button.setAccessibleName(self.labels["background"])
        self.background_menu.configure(self.labels, PALETTE, self.background_mode)

    def set_background(self, mode):
        self.background_mode = mode if isinstance(mode, str) and mode in IMAGE_BACKGROUND_COLORS else "default"
        self.apply_background()

    def choose_background(self, mode):
        self.set_background(mode)
        self.background_menu.hide()
        self.operationApplied.emit("background", mode)

    def show_background_menu(self):
        self.apply_background()
        anchor = self.background_button if self.background_button.isVisible() else self.toolbar_overflow.more_button
        QTimer.singleShot(0, self, lambda: self.background_menu.open_at(anchor, self.background_mode))

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_card_background(self)
        self.focus_outline.sync()

    def eventFilter(self, watched, event):
        if watched is self.scroll and event.type() == QEvent.Type.Resize:
            self.update_scroll_mask()
        if (watched in (self.scroll, self.label, self.scroll.viewport()) and self.label.splice_active
                and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape):
            self.cancel_splice()
            return True
        if (watched in (self.scroll, self.label, self.scroll.viewport()) and self.label.mosaic_active
                and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape):
            self.cancel_mosaic()
            return True
        if watched in (self.comparison_header, self.comparison_label, self.scroll.viewport(), self.label):
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._comparison_reorder_start = event.globalPosition().toPoint() if self.comparison_title else None
                self._comparison_reorder_dragging = False
                self._comparison_reorder_target = None
                if self._comparison_reorder_start is not None:
                    # QLabel normally ignores presses and lets the scroll area
                    # take them. Own the press so Qt keeps the pointer grab on
                    # this image throughout a cross-pane drag.
                    event.accept()
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease and self._comparison_reorder_start is not None:
                if self._comparison_reorder_dragging:
                    self.finish_comparison_reorder(event.globalPosition().toPoint())
                    self.end_drag_visual()
                    self._comparison_reorder_start = None
                    self._comparison_reorder_dragging = False
                    self.interacted.emit()
                    return True
                self._comparison_reorder_start = None
                self.interacted.emit()
            elif (event.type() == QEvent.Type.MouseMove and self._comparison_reorder_start is not None
                  and event.buttons() & Qt.MouseButton.LeftButton):
                if not self._comparison_reorder_dragging and (
                        event.globalPosition().toPoint() - self._comparison_reorder_start).manhattanLength() >= QApplication.startDragDistance():
                    self._comparison_reorder_dragging = True
                    self.begin_drag_visual()
                if self._comparison_reorder_dragging:
                    self.preview_comparison_reorder_at(event.globalPosition().toPoint())
                    self.move_drag_visual(event.globalPosition().toPoint())
                    return True
        if event.type() == QEvent.Type.DragLeave and getattr(self.window(), "compare_enabled", False):
            self.window().restore_comparison_order()
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            if self.handle_comparison_drag(event, watched): return True
        if event.type() == QEvent.Type.Wheel or (
                event.type() == QEvent.Type.MouseButtonPress
                and not (self.comparison_title and self._comparison_reorder_start is not None)):
            self.interacted.emit()
        return super().eventFilter(watched, event)

    def begin_drag_visual(self):
        snapshot = self.grab().scaled(240, 180, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation)
        self._drag_ghost = QLabel(self.window().centralWidget())
        self._drag_ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._drag_ghost.setPixmap(snapshot)
        self._drag_ghost.setFixedSize(snapshot.size() + QSize(8, 8))
        self._drag_ghost.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drag_ghost.setStyleSheet(f"background:{PALETTE['card']};border:2px solid {PALETTE['accent']};border-radius:8px;")
        self._drag_placeholder = QFrame(self)
        self._drag_placeholder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._drag_placeholder.setStyleSheet(f"background:{PALETTE['pane']};border:3px dashed {PALETTE['accent']};border-radius:10px;")
        self._drag_placeholder.setGeometry(self.rect().adjusted(2, 2, -2, -2))
        self._drag_placeholder.show()
        self._drag_placeholder.raise_()

    def move_drag_visual(self, position):
        ghost = self._drag_ghost
        if ghost is None: return
        point = ghost.parentWidget().mapFromGlobal(position) + QPoint(18, 18)
        ghost.move(min(max(0, point.x()), max(0, ghost.parentWidget().width() - ghost.width())),
                   min(max(0, point.y()), max(0, ghost.parentWidget().height() - ghost.height())))
        ghost.show()
        ghost.raise_()
        self._drag_placeholder.setGeometry(self.rect().adjusted(2, 2, -2, -2))
        self._drag_placeholder.raise_()

    def end_drag_visual(self):
        for widget in (self._drag_ghost, self._drag_placeholder):
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._drag_ghost = self._drag_placeholder = None

    def comparison_reorder_target(self, global_position):
        window = self.window()
        if not getattr(window, "compare_enabled", False) or self.owner_page not in window.comparison_order:
            return None
        horizontal = window.comparison_area.split.orientation() == Qt.Orientation.Horizontal
        for page in window.comparison_order:
            target = page.image
            point = target.mapFromGlobal(global_position)
            if target.rect().contains(point):
                after = point.x() >= target.width() / 2 if horizontal else point.y() >= target.height() / 2
                return page, after
        return None

    def preview_comparison_reorder_at(self, global_position):
        target = self.comparison_reorder_target(global_position)
        if target is None:
            self._comparison_reorder_target = None
            self.window().restore_comparison_order()
        elif target[0] is not self.owner_page:
            self._comparison_reorder_target = target
            self.window().preview_comparison_reorder(self.owner_page, *target)

    def finish_comparison_reorder(self, global_position):
        target = self.comparison_reorder_target(global_position)
        if target is not None and target[0] is self.owner_page:
            target = self._comparison_reorder_target
        self._comparison_reorder_target = None
        if target is None or not self.window().reorder_comparison_page(self.owner_page, *target):
            self.window().restore_comparison_order()

    def handle_comparison_drag(self, event, watched=None):
        window = self.window()
        if event.mimeData().hasFormat(COMPARISON_REORDER_MIME) and getattr(window, "compare_enabled", False):
            try: identifier = int(bytes(event.mimeData().data(COMPARISON_REORDER_MIME)).decode("ascii"))
            except (ValueError, UnicodeDecodeError): return False
            source = next((page for page in window.comparison_order if id(page) == identifier), None)
            if source is None or self.owner_page not in window.comparison_order: return False
            position = self.mapFrom(watched, event.position().toPoint()) if watched is not None else event.position().toPoint()
            horizontal = window.comparison_area.split.orientation() == Qt.Orientation.Horizontal
            after = (position.x() >= self.width() / 2) if horizontal else (position.y() >= self.height() / 2)
            if event.type() == QEvent.Type.DragMove:
                window.preview_comparison_reorder(source, self.owner_page, after)
            elif event.type() == QEvent.Type.Drop:
                window.reorder_comparison_page(source, self.owner_page, after)
            event.acceptProposedAction()
            return True
        if not hasattr(window, "comparison_drag_source") or window.comparison_drag_source(event.mimeData()) is None:
            return False
        if event.type() == QEvent.Type.Drop:
            # Finish the native drag loop before opening images or building panes.
            payload = QMimeData()
            for name in event.mimeData().formats(): payload.setData(name, event.mimeData().data(name))
            window.queue_comparison_drop(self, payload)
        event.acceptProposedAction()
        return True

    def dragEnterEvent(self, event):
        if not self.handle_comparison_drag(event): super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if not self.handle_comparison_drag(event): super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not self.handle_comparison_drag(event): super().dropEvent(event)

    def dragLeaveEvent(self, event):
        if getattr(self.window(), "compare_enabled", False): self.window().restore_comparison_order()
        super().dragLeaveEvent(event)

    def update_filename(self):
        name = self.path.name if self.path else ""
        if self.is_modified: name += " *"
        self.filename_label.setText(self.labels["compare_mode"] if self.comparison_title else "")
        self.filename_label.setStyleSheet("font-weight:600;" if self.comparison_title else "")
        self.comparison_label.setText(f"{self.comparison_title} / {name}" if self.comparison_title else "")
        self.update_comparison_fullscreen()

    def update_comparison_fullscreen(self):
        full = getattr(self.window(), "compare_full_window", None)
        if full is not None and self.owner_page in full.labels:
            full.update_page(self.owner_page)

    def set_comparison_mode(self, title=None):
        self.comparison_title = title
        comparing = title is not None
        QTimer.singleShot(0, self, self.update_scroll_mask)
        self.filename_label.setProperty("toolbar_available", comparing)
        self.filename_label.setVisible(comparing)
        self.toolbar.setStretch(self._toolbar_stretch_index, 0 if comparing else 1)
        cropping_available = not comparing and not getattr(self.window(), "compare_enabled", False)
        if not cropping_available:
            self.crop_button.setChecked(False)
            self.mosaic_button.setChecked(False)
            self.splice_button.setChecked(False)
        for button in (self.crop_button, self.splice_button, self.mosaic_button):
            button.setProperty("toolbar_available", cropping_available)
        self.update_crop_controls()
        self.toolbar_widget.setVisible(not comparing)
        self.end_compare_button.setProperty("toolbar_available", comparing)
        self.end_compare_button.setVisible(comparing)
        self.sync_button.setProperty("toolbar_available", comparing)
        self.sync_button.setVisible(comparing)
        self.toolbar_overflow.update()
        self.comparison_header.setVisible(comparing)
        if comparing:
            self.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
            self.setMinimumSize(0, 0)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        else:
            self.comparison_selected = False
            self.setMinimumSize(54, 50)
            self.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.update_filename()
        self.update()
        QTimer.singleShot(0, self.zoom_panel, self.zoom_panel.update_visibility)
    @staticmethod
    def read_frames(path):
        if path in DROP_FRAMES: return DROP_FRAMES[path]
        if path.suffix.lower() == ".svg": return [(SvgDocument(path), 100)]
        frames = []
        with Image.open(path) as image:
            for index in range(frame_count(image)):
                image.seek(index)
                frames.append((decoded_frame(image), max(20, int(image.info.get("duration", 100)))))
        return frames

    def reload_preserving_view(self):
        if self.path is None: return False
        if is_network_path(self.path):
            if self.is_modified: return False
            if self._loading_path == self.path: return True
            self.load_network_image(self.path, preserve=True)
            return True
        if self._saved_version is not None and file_version(self.path) == self._saved_version:
            return True
        if self.is_modified: return False
        try:
            frames = self.read_frames(self.path)
        except Exception:
            # Keep displaying the last complete image while a writer is active.
            return False
        scroll_x = self.scroll.horizontalScrollBar().value()
        scroll_y = self.scroll.verticalScrollBar().value()
        was_empty = not self.frames
        self.timer.stop()
        self.frames = frames
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._saved_state = self.state_key()
        self._saved_version = None
        self.index = min(self.index, len(frames) - 1)
        if was_empty:
            self.auto_scale = True
            self.apply_default_zoom()
        self.render()
        self.scroll.horizontalScrollBar().setValue(scroll_x)
        self.scroll.verticalScrollBar().setValue(scroll_y)
        if len(frames) > 1: self.timer.start(frames[self.index][1])
        return True

    def load(self,path):
        self.network_reader.invalidate()
        self._loading_path = None
        self.undo_stack.clear(); self.redo_stack.clear(); self._crop_before = None
        self._saved_state = None; self._saved_version = None; self.animation_loop = 0
        self.reset_crop_state()
        self.auto_scale=False; self.path=path; self.rotation=0; self.fh=self.fv=False; self.zoom=1.0; self.fullscreen_zoom=None; self.frames=[]; self.timer.stop()
        self.slider.blockSignals(True); self.slider.setMaximum(4000); self.slider.setValue(1000); self.slider.blockSignals(False); self.zoom_label.set_value(1000)
        self.update_filename()
        if is_network_path(path):
            self.label.clear()
            self.label.setText("…")
            self.load_network_image(path)
            self.update_crop_controls()
            self.informationChanged.emit()
            return
        try:
            self.frames = self.read_frames(path)
            if path.suffix.lower() != ".svg":
                with Image.open(path) as source: self.animation_loop = source.info.get("loop", 0)
            self._saved_state = self.state_key()
            self.index=0; self.auto_scale=True
            width, height = self.image_size()
            fit = width > max(1, self.scroll.width() - 8) or height > max(1, self.scroll.height() - 8)
            # Set the final fit state directly instead of briefly disabling fit
            # and adding scrollbars between two fitted comparison images.
            self.fit_b.blockSignals(True)
            self.fit_b.setChecked(fit)
            self.fit_b.blockSignals(False)
            self.fit_to_pane = fit
            policy = Qt.ScrollBarPolicy.ScrollBarAlwaysOff if fit else Qt.ScrollBarPolicy.ScrollBarAsNeeded
            self.scroll.setHorizontalScrollBarPolicy(policy)
            self.scroll.setVerticalScrollBarPolicy(policy)
            if self.isVisible():
                self.render()
            else:
                QTimer.singleShot(0,self.refresh_after_resize)
            QTimer.singleShot(0,self.apply_default_zoom)
            if len(self.frames)>1:self.timer.start(self.frames[0][1])
        except Exception: self.frames=[]; self.label.clear(); self.label.setText(self.labels["empty"]); self.label.setFixedSize(self.label.sizeHint())
        self.update_crop_controls()
        self.informationChanged.emit()

    def load_network_image(self, path, preserve=False):
        self._loading_path = path
        self._network_load_failed = False
        def completed(payload, error):
            self._loading_path = None
            if self.path != path: return
            if error is not None:
                self._network_load_failed = True
                if not preserve:
                    self.label.clear()
                    self.label.setText(self.labels["empty"])
                self.loaded.emit()
                return
            if isinstance(payload, NetworkSvg):
                try:
                    frames, loop, version = [(SvgDocument(path, data=payload.data), 100)], 0, payload.version
                except ValueError:
                    self._network_load_failed = True
                    self.loaded.emit()
                    return
            else:
                frames, loop, version = payload
            if preserve and self.is_modified: return
            scroll_x, scroll_y = self.scroll.horizontalScrollBar().value(), self.scroll.verticalScrollBar().value()
            self.frames, self.animation_loop = frames, loop
            self.index = min(getattr(self, "index", 0), len(frames) - 1) if preserve else 0
            self.undo_stack.clear(); self.redo_stack.clear()
            self._saved_state, self._saved_version = self.state_key(), version
            self.timer.stop()
            if not preserve:
                self.auto_scale = True
                width, height = self.image_size()
                fit = width > max(1, self.scroll.width() - 8) or height > max(1, self.scroll.height() - 8)
                self.fit_b.blockSignals(True)
                self.fit_b.setChecked(fit)
                self.fit_b.blockSignals(False)
                self.fit_to_pane = fit
                policy = Qt.ScrollBarPolicy.ScrollBarAlwaysOff if fit else Qt.ScrollBarPolicy.ScrollBarAsNeeded
                self.scroll.setHorizontalScrollBarPolicy(policy)
                self.scroll.setVerticalScrollBarPolicy(policy)
            self.render()
            if preserve:
                self.scroll.horizontalScrollBar().setValue(scroll_x)
                self.scroll.verticalScrollBar().setValue(scroll_y)
            if len(frames) > 1: self.timer.start(frames[self.index][1])
            self.update_crop_controls()
            self.informationChanged.emit()
            self.loaded.emit()
        self.network_reader.submit(decode_network_image, completed, path)

    def clear(self):
        self.network_reader.invalidate()
        self._loading_path = None
        self.undo_stack.clear(); self.redo_stack.clear(); self._crop_before = None
        self._saved_state = None; self._saved_version = None
        self.reset_crop_state()
        self.auto_scale=False; self.timer.stop(); self.frames=[]; self.path=None; self.fit_b.setChecked(False)
        self.filename_label.clear(); self.filename_label.setToolTip("")
        self.update_filename()
        self.label.clear(); self.label.setText(self.labels["empty"]); self.label.setFixedSize(self.label.sizeHint())
        if self.full_window is not None: self.open_full()
        self.update_comparison_fullscreen()
        self.update_crop_controls()
        self.informationChanged.emit()
    def next_frame(self): self.index=(self.index+1)%len(self.frames); self.timer.start(self.frames[self.index][1]); self.render()
    def image(self, cropped=True):
        im=self.frames[self.index][0]
        if isinstance(im, SvgDocument): return self.svg_image(self.image_size())
        if self.rotation: im=im.rotate(-self.rotation,expand=True)
        if self.fh: im=ImageOps.mirror(im)
        if self.fv: im=ImageOps.flip(im)
        if cropped and self.crop != (0., 0., 1., 1.): im = im.crop(self.crop_box())
        return im
    def full_image_size(self):
        width, height = self.frames[self.index][0].size
        return (height, width) if self.rotation % 180 else (width, height)

    def crop_box(self):
        width, height = self.full_image_size()
        left, top, right, bottom = self.crop
        x0, y0 = min(width - 1, round(left * width)), min(height - 1, round(top * height))
        return x0, y0, max(x0 + 1, round(right * width)), max(y0 + 1, round(bottom * height))

    def image_size(self):
        left, top, right, bottom = self.crop_box()
        return right - left, bottom - top

    def reset_crop_state(self):
        self.splice_button.setChecked(False)
        self.mosaic_button.setChecked(False)
        self.crop = (0., 0., 1., 1.)
        self.crop_button.blockSignals(True)
        self.crop_button.setChecked(False)
        self.crop_button.blockSignals(False)
        self.crop_button.refresh_icon()
        self.label.crop_active = False
        self.label.drag_handle = None
        self.label.unsetCursor()

    def update_crop_controls(self):
        available = bool(self.frames) and self.comparison_title is None and not getattr(self.window(), "compare_enabled", False)
        self.crop_button.setEnabled(available)
        self.mosaic_button.setEnabled(available)
        self.splice_button.setEnabled(available)
        self.save_button.setEnabled(bool(self.frames))
        self.save_as_button.setEnabled(bool(self.frames))

    def set_crop_active(self, active):
        self.finish_crop()
        if active and (not self.frames or self.comparison_title is not None or getattr(self.window(), "compare_enabled", False)):
            self.crop_button.setChecked(False)
            return
        self.label.crop_active = active
        if active:
            self.mosaic_button.setChecked(False)
            self.splice_button.setChecked(False)
        self.label.drag_handle = None
        self.label.unsetCursor()
        self.apply_default_zoom()
        self.render()

    def toggle_crop(self):
        if self.crop_button.isEnabled(): self.crop_button.click()

    def set_mosaic_active(self, active):
        if active and (not self.frames or self.comparison_title is not None or getattr(self.window(), "compare_enabled", False)):
            self.mosaic_button.setChecked(False)
            return
        if active:
            self.crop_button.setChecked(False)
            self.splice_button.setChecked(False)
        self.label.mosaic_active = active
        self.label.cancel_mosaic_selection()
        if active: self.label.setCursor(Qt.CursorShape.CrossCursor)
        else: self.label.unsetCursor()
        if self.full_window is not None:
            label = self.full_window.image_label
            label.mosaic_active = active
            label.cancel_mosaic_selection()
            if active: label.setCursor(Qt.CursorShape.CrossCursor)
            else: label.unsetCursor()
            self.full_window.image_toolbar.refresh()

    def toggle_mosaic(self):
        if self.mosaic_button.isEnabled(): self.mosaic_button.click()

    def cancel_mosaic(self):
        labels = [self.label]
        if self.full_window is not None: labels.append(self.full_window.image_label)
        if any(label.mosaic_start is not None for label in labels):
            for label in labels: label.cancel_mosaic_selection()
        else: self.mosaic_button.setChecked(False)

    def apply_mosaic(self, region):
        if not self.frames or not self.mosaic_button.isEnabled(): return
        width, height = self.image_size()
        left, top, right, bottom = region
        box = (max(0, min(width - 1, round(left * width))), max(0, min(height - 1, round(top * height))),
               max(1, min(width, round(right * width))), max(1, min(height, round(bottom * height))))
        if box[2] <= box[0] or box[3] <= box[1]: return
        try:
            frames = [(mosaic_image(transform_image(source, self.rotation, self.fh, self.fv, self.crop_box()), box), delay)
                      for source, delay in self.frames]
        except Exception as error:
            self.message_box(QMessageBox.Icon.Critical, self.labels["mosaic"], str(error))
            return
        self.record_edit()
        self.frames = frames
        self.rotation = 0; self.fh = self.fv = False
        self.crop = (0., 0., 1., 1.)
        self.update_filename()
        self.render()

    def set_splice_active(self, active):
        if active and not self.splice_button.isEnabled():
            self.splice_button.setChecked(False)
            return
        if active:
            self.crop_button.setChecked(False)
            self.mosaic_button.setChecked(False)
        labels = [self.label]
        if self.full_window is not None: labels.append(self.full_window.image_label)
        for label in labels:
            label.splice_active = active
            label.cancel_splice_selection()
            if active: label.setCursor(Qt.CursorShape.CrossCursor)
            else: label.unsetCursor()
        if self.full_window is not None: self.full_window.image_toolbar.refresh()

    def toggle_splice(self):
        if self.splice_button.isEnabled(): self.splice_button.click()

    def cancel_splice(self):
        labels = [self.label]
        if self.full_window is not None: labels.append(self.full_window.image_label)
        if any(label.splice_start is not None for label in labels):
            for label in labels: label.cancel_splice_selection()
        else: self.splice_button.setChecked(False)

    def set_splice_gap(self, gap):
        self.splice_gap = gap
        # The wave can only be as tall as the gap leaves room for.
        self.splice_amplitude_spin.setMaximum(wave_geometry(gap)[2])

    def update_splice_color_button(self):
        r, g, b, _ = self.splice_wave_color
        self.splice_color_button.setStyleSheet(f"background:rgb({r},{g},{b});border:1px solid {PALETTE['edge']};min-height:18px;")

    def choose_splice_color(self):
        self.splice_options_menu.hide()
        color = QColorDialog.getColor(QColor(*self.splice_wave_color), self, self.labels["splice_color_title"])
        if color.isValid():
            self.splice_wave_color = (color.red(), color.green(), color.blue(), 255)
            self.update_splice_color_button()

    def reset_splice_options(self):
        self.splice_gap_spin.setValue(SPLICE_GAP)
        self.splice_wave_check.setChecked(False)
        self.splice_amplitude_spin.setValue(2.0)
        self.splice_wave_color = SPLICE_WAVE_COLOR
        self.update_splice_color_button()

    def set_splice_wave(self, checked):
        self.splice_wave = checked
        self.splice_amplitude_spin.setEnabled(checked)
        self.splice_amplitude_label.setEnabled(checked)

    def apply_splice(self, axis, start, end):
        if not self.frames or not self.splice_button.isEnabled() or axis not in ("x", "y"): return
        width, height = self.image_size()
        extent = width if axis == "x" else height
        first, last = sorted((max(0, min(extent, round(start * extent))),
                              max(0, min(extent, round(end * extent)))))
        if first == last or last - first >= extent: return
        try:
            frames = [(splice_image(transform_image(source, self.rotation, self.fh, self.fv, self.crop_box()), axis, first, last,
                                  self.splice_gap, self.splice_wave, self.splice_amplitude_spin.value(), self.splice_wave_color), delay)
                      for source, delay in self.frames]
        except Exception as error:
            self.message_box(QMessageBox.Icon.Critical, self.labels["splice"], str(error))
            return
        self.record_edit()
        self.frames = frames
        self.rotation = 0; self.fh = self.fv = False
        self.crop = (0., 0., 1., 1.)
        self.update_filename()
        self.apply_default_zoom()
        self.render()

    def set_crop(self, crop, *, record=True):
        if tuple(crop) == self.crop: return
        if record: self.record_edit()
        self.crop = tuple(crop)
        self.update_crop_controls()
        # The full image stays at a fixed scale and position during a drag.
        self.label.crop = self.crop
        self.label.update()
        self.update_filename()
        self.informationChanged.emit()
        if self.full_window is not None: self.update_full_image()

    def edit_state(self):
        return self.frames, self.rotation, self.fh, self.fv, self.crop, self.animation_loop

    def state_key(self):
        return id(self.frames), self.rotation, self.fh, self.fv, self.crop

    @property
    def is_modified(self):
        return bool(self.frames) and self._saved_state is not None and self.state_key() != self._saved_state

    def record_edit(self):
        if not self.frames: return
        self.finish_crop()
        self.undo_stack.append(self.edit_state())
        self.redo_stack.clear()

    def begin_crop(self):
        self._crop_before = self.edit_state()

    def finish_crop(self):
        before, self._crop_before = self._crop_before, None
        if before is not None and before[1:] != self.edit_state()[1:]:
            self.undo_stack.append(before)
            self.redo_stack.clear()

    def restore_edit(self, state):
        self.frames, self.rotation, self.fh, self.fv, self.crop, self.animation_loop = state
        self.index = min(self.index, len(self.frames) - 1)
        self.timer.stop()
        if len(self.frames) > 1: self.timer.start(self.frames[self.index][1])
        self.label.drag_handle = None
        self.label.cancel_mosaic_selection()
        if self.full_window is not None: self.full_window.image_label.cancel_mosaic_selection()
        self.label.cancel_splice_selection()
        if self.full_window is not None: self.full_window.image_label.cancel_splice_selection()
        self.update_crop_controls()
        self.update_filename()
        self.render()

    def undo(self):
        self.finish_crop()
        if not self.undo_stack: return
        self.redo_stack.append(self.edit_state())
        self.restore_edit(self.undo_stack.pop())
        self.operationApplied.emit("undo", None)

    def redo(self):
        self.finish_crop()
        if not self.redo_stack: return
        self.undo_stack.append(self.edit_state())
        self.restore_edit(self.redo_stack.pop())
        self.operationApplied.emit("redo", None)

    def message_box(self, icon, title, text, buttons=QMessageBox.StandardButton.Ok, default=QMessageBox.StandardButton.Ok):
        dialog = QMessageBox(self.window())
        dialog.setOption(QMessageBox.Option.DontUseNativeDialog, True)
        dialog.setIcon(icon)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        dialog.setStandardButtons(buttons)
        for standard, key in ((QMessageBox.StandardButton.Save, "dialog_save"),
                              (QMessageBox.StandardButton.Discard, "dialog_discard"),
                              (QMessageBox.StandardButton.Cancel, "dialog_cancel"),
                              (QMessageBox.StandardButton.Ok, "dialog_ok"),
                              (QMessageBox.StandardButton.Yes, "dialog_yes"),
                              (QMessageBox.StandardButton.No, "dialog_no")):
            button = dialog.button(standard)
            if button is not None: button.setText(self.labels[key])
        dialog.setDefaultButton(default)
        for escape in (QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.No, QMessageBox.StandardButton.Ok):
            if buttons & escape:
                dialog.setEscapeButton(escape)
                break
        return dialog.exec()

    def ask_unsaved_changes(self):
        return self.message_box(QMessageBox.Icon.Warning, self.labels["unsaved_title"],
            self.labels["unsaved_message"].format(name=self.path.name),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)

    def confirm_unsaved(self):
        if not self.is_modified: return True
        choice = self.ask_unsaved_changes()
        if choice == QMessageBox.StandardButton.Save: return self.save_image()
        if choice == QMessageBox.StandardButton.Discard:
            if self.path.is_file(): self.load(self.path)
            else: self.clear()
            return True
        return False

    def save_image(self):
        if not self.frames or self.path is None: return False
        # View-only formats (ICO, PSD, ...) cannot be overwritten; ask for a new format.
        if self.path.suffix.lower() not in FORMATS: return self.save_image_as()
        return self.save_to(self.path)

    def save_image_as(self):
        if not self.frames or self.path is None: return False
        filters = SAVE_FILTERS
        if isinstance(self.frames[0][0], SvgDocument) or self.path.suffix.lower() == ".svg": filters = "SVG (*.svg);;" + filters
        fmt = FORMATS.get(self.path.suffix.lower(), "PNG")
        selected_filter = next((item for item in filters.split(";;") if item.startswith(fmt.title() if fmt == "WEBP" else fmt)), filters.split(";;")[0])
        name, selected_filter = QFileDialog.getSaveFileName(self.window(), self.labels["save_as"], str(self.path), filters, selected_filter)
        if not name: return False
        destination = Path(name).expanduser().resolve()
        if not destination.suffix:
            destination = destination.with_suffix(selected_filter.split("*", 1)[1].split()[0].rstrip(")"))
            if destination.exists() and self.message_box(QMessageBox.Icon.Question, self.labels["save_as"],
                    self.labels["file_conflict"].format(name=destination.name),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes: return False
        return self.save_to(destination)

    def save_to(self, destination):
        if not self.frames: return False
        self.finish_crop()
        destination = Path(destination).resolve()
        fmt = FORMATS.get(destination.suffix.lower())
        if len(self.frames) > 1 and fmt and fmt != "SVG" and fmt not in ANIMATED_FORMATS:
            if self.message_box(QMessageBox.Icon.Warning, self.labels["save_as"], self.labels["flatten_message"],
                    QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Ok: return False
        try:
            write_edits(destination, self.frames, self.index, self.rotation, self.fh, self.fv, self.crop_box(), self.animation_loop)
            saved_frames = self.read_frames(destination)
        except Exception as error:
            self.message_box(QMessageBox.Icon.Critical, self.labels["save_image"], self.labels["save_error"].format(error=error))
            return False
        undo, redo = self.undo_stack.copy(), self.redo_stack.copy()
        previous_index = self.index
        page = getattr(self, "owner_page", None)
        if destination != self.path and page is not None:
            # Load the new document into this tab while retaining its edit history.
            page.open_folder(destination.parent, destination, check_unsaved=False)
            window = self.window()
            window.update_tab_titles()
            window.update_title()
        self.path = destination
        self.frames = saved_frames
        self.index = min(previous_index, len(saved_frames) - 1)
        self.rotation = 0; self.fh = self.fv = False
        self.reset_crop_state()
        self.undo_stack, self.redo_stack = undo, redo
        self._saved_state = self.state_key()
        self._saved_version = file_version(destination)
        self.update_crop_controls()
        self.update_filename()
        if page is not None:
            page.image_dirty = False
            page.refresh_folder()
            page.thumbs.refresh_previews({destination})
        self.render()
        return True

    def svg_image(self, size, cropped=True):
        full_size = size
        box = self.crop_box()
        if cropped and self.crop != (0., 0., 1., 1.):
            width, height = self.full_image_size()
            full_size = (max(1, round(size[0] * width / (box[2] - box[0]))),
                         max(1, round(size[1] * height / (box[3] - box[1]))))
        source_size = (full_size[1], full_size[0]) if self.rotation % 180 else full_size
        image = self.frames[self.index][0].render(source_size)
        if self.rotation: image = image.transformed(QTransform().rotate(self.rotation), Qt.TransformationMode.SmoothTransformation)
        if self.fh or self.fv: image = image.transformed(QTransform().scale(-1 if self.fh else 1, -1 if self.fv else 1))
        if cropped and self.crop != (0., 0., 1., 1.):
            width, height = self.full_image_size()
            x0, y0, x1, y1 = box
            left, top = round(x0 / width * image.width()), round(y0 / height * image.height())
            right, bottom = round(x1 / width * image.width()), round(y1 / height * image.height())
            image = image.copy(left, top, max(1, right - left), max(1, bottom - top))
            image = image.scaled(*size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return image

    def render(self):
        if not self.frames:return
        cropping = self.label.crop_active
        width, height = self.full_image_size() if cropping else self.image_size()
        padding = 2 * self.label.margin if cropping else 0
        scale=min(max(1,self.scroll.viewport().width()-padding)/width,max(1,self.scroll.viewport().height()-padding)/height) if self.fit_to_pane else self.zoom
        self.display_scale=scale
        if self.fit_to_pane:
            ticks=max(1,round(scale*1000))
            self.slider.blockSignals(True)
            self.slider.setMaximum(max(4000,ticks))
            self.slider.setValue(ticks)
            self.slider.blockSignals(False)
            self.zoom_label.set_value(ticks)
        size=(max(1,round(width*scale)),max(1,round(height*scale)))
        svg = isinstance(self.frames[self.index][0], SvgDocument)
        self.label.setScaledContents(svg)
        self.label.crop = self.crop
        self.label.source_size = self.full_image_size()
        if self.render_virtual(self.label, self.scroll, size, cropped=not cropping, padding=padding // 2):
            self.informationChanged.emit()
            if self.full_window is not None: self.update_full_image()
            self.update_comparison_fullscreen()
            return
        if svg:
            dpr = self.devicePixelRatioF()
            pix = QPixmap.fromImage(self.svg_image(tuple(max(1, round(value * dpr)) for value in size), cropped=not cropping))
            pix.setDevicePixelRatio(dpr)
        else:
            im=self.image(cropped=not cropping)
            if size != im.size: im=im.resize(size,Image.Resampling.LANCZOS)
            pix=QPixmap.fromImage(qimage(im))
        self.label.crop = self.crop
        self.label.source_size = self.full_image_size()
        self.label.setPixmap(pix); self.label.setFixedSize(size[0] + padding, size[1] + padding)
        self.informationChanged.emit()
        if self.full_window is not None:
            self.update_full_image()
        self.update_comparison_fullscreen()

    def render_virtual(self, label, scroll, size, *, cropped=True, padding=0):
        source = self.frames[self.index][0]
        if not isinstance(source, Image.Image): return False
        if source.width * source.height <= VIRTUAL_IMAGE_PIXELS and size[0] * size[1] <= VIRTUAL_IMAGE_PIXELS:
            return False
        if label.raster_view is None: label.raster_view = RasterView(label, scroll)
        box = self.crop_box() if cropped else (0, 0, *self.full_image_size())
        state = RasterState(source, self.rotation, self.fh, self.fv, box)
        label.raster_view.set_image(state, size, padding)
        return True
    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.update_scroll_mask()
        if hasattr(self, "resize_refresh_timer"): self.resize_refresh_timer.start(0)
    def update_scroll_mask(self):
        # In comparison mode the gray image area ends at the pane's rounded
        # bottom corners; clip it so it doesn't square them off.
        if self.comparison_title is None:
            self.scroll.clearMask()
            return
        rect = self.scroll.rect()
        radius = 10
        path = QPainterPath()
        # QRegion built from a polygon drops its right/bottom edge pixel, so
        # grow the shape by one pixel to keep the image area flush.
        path.addRoundedRect(QRectF(rect.x(), rect.y() - radius, rect.width() + 1, rect.height() + radius + 1), radius, radius)
        # Never let the mask extend above the widget: on macOS that region
        # leaks over the comparison title bar.
        self.scroll.setMask(QRegion(path.toFillPolygon().toPolygon()).intersected(QRegion(rect)))
    def refresh_after_resize(self):
        self.apply_default_zoom()
        self.render()
    def apply_default_zoom(self):
        if not self.auto_scale or not self.frames or not self.isVisible(): return
        width, height = self.full_image_size() if self.label.crop_active else self.image_size()
        oversized=width>max(1,self.scroll.width()-8) or height>max(1,self.scroll.height()-8)
        if oversized != self.fit_to_pane:
            self._applying_auto_scale=True
            try: self.fit_b.setChecked(oversized)
            finally: self._applying_auto_scale=False
    def wheelEvent(self,e): self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().value()-e.angleDelta().y()); e.accept()
    def rotate(self):
        self.record_edit()
        left, top, right, bottom = self.crop
        self.crop = ((top, 1 - right, bottom, 1 - left) if self.fh != self.fv
                     else (1 - bottom, left, 1 - top, right))
        self.rotation=(self.rotation+90)%360; self.update_filename(); self.render()
        self.operationApplied.emit("rotate", None)
    def mirror_h(self):
        self.record_edit()
        left, top, right, bottom = self.crop
        self.crop = (1 - right, top, 1 - left, bottom)
        self.fh=not self.fh; self.update_filename(); self.render()
        self.operationApplied.emit("mirror_h", None)
    def mirror_v(self):
        self.record_edit()
        left, top, right, bottom = self.crop
        self.crop = (left, 1 - bottom, right, 1 - top)
        self.fv=not self.fv; self.update_filename(); self.render()
        self.operationApplied.emit("mirror_v", None)
    def set_zoom_percent(self, ticks):
        self.auto_scale=False
        if self.fit_to_pane:
            self.fit_b.blockSignals(True); self.fit_b.setChecked(False); self.fit_b.blockSignals(False)
            self.fit_b.refresh_icon()
            self.fit_to_pane=False
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.zoom = ticks / 1000
        self.zoom_label.set_value(ticks)
        self.render()
        self.operationApplied.emit("zoom", ticks)
    def toggle_fit(self):
        self.fit_b.click()

    def set_fit(self, checked):
        if checked and not self.frames:
            self.fit_b.blockSignals(True); self.fit_b.setChecked(False); self.fit_b.blockSignals(False)
            self.fit_b.refresh_icon()
            return
        if not self._applying_auto_scale: self.auto_scale=False
        self.fit_to_pane=checked
        if not checked:
            self.zoom=1.0
            self.slider.blockSignals(True); self.slider.setMaximum(4000); self.slider.setValue(1000); self.slider.blockSignals(False)
            self.zoom_label.set_value(1000)
        policy=Qt.ScrollBarPolicy.ScrollBarAlwaysOff if checked else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        self.scroll.setHorizontalScrollBarPolicy(policy); self.scroll.setVerticalScrollBarPolicy(policy)
        self.render()
        if checked: QTimer.singleShot(0,self.render)
    def adjust_zoom(self, amount):
        target=max(self.slider.minimum(), min(self.slider.maximum(), self.slider.value() + amount*10))
        if target == self.slider.value() and self.fit_to_pane: self.set_zoom_percent(target)
        else: self.slider.setValue(target)
    def choose_zoom(self, ticks):
        if ticks == 1000:
            self.reset_zoom()
        elif ticks == self.slider.value() and self.fit_to_pane:
            self.set_zoom_percent(ticks)
        else:
            self.slider.setValue(ticks)
    def reset_zoom(self):
        if self.fit_to_pane: self.fit_b.setChecked(False)
        self.slider.setValue(1000)
        self.operationApplied.emit("zoom", 1000)
    def open_full(self):
        window = self.window()
        if getattr(window, "compare_enabled", False) and self.owner_page in window.checked_pages:
            window.open_comparison_fullscreen()
            return
        if self.full_window is not None:
            self.full_window.close()
            self.full_window = None
            return
        if not self.frames: return
        w = SingleImageFullscreen(self)
        w.destroyed.connect(lambda: setattr(self, "full_window", None) if self.full_window is w else None)
        self.full_window=w
        self.apply_background()
        w.showFullScreen()
        QTimer.singleShot(0, self, self.update_full_image)

    def update_full_image(self):
        if self.full_window is None or not self.frames: return
        full = self.full_window
        label = full.image_label
        label.mosaic_active = self.mosaic_button.isChecked()
        label.splice_active = self.splice_button.isChecked()
        if label.mosaic_active or label.splice_active: label.setCursor(Qt.CursorShape.CrossCursor)
        else: label.unsetCursor()
        self.render_fullscreen_label(label, full.image_scroll)
        full.image_toolbar.refresh()

    def fullscreen_size(self, available):
        original = QSize(*self.image_size())
        size = (original.scaled(available, Qt.AspectRatioMode.KeepAspectRatio).boundedTo(original)
                if self.fullscreen_zoom is None else original * self.fullscreen_zoom)
        self.fullscreen_display_scale = size.width() / max(1, original.width())
        return size

    def render_fullscreen_label(self, label, scroll):
        if not self.frames:
            label.clear()
            return
        size = self.fullscreen_size(scroll.viewport().size())
        if self.render_virtual(label, scroll, (max(1, size.width()), max(1, size.height()))): return
        pixmap = self.fullscreen_pixmap(scroll.viewport().size(), label.devicePixelRatioF())
        label.setPixmap(pixmap)
        label.resize(pixmap.deviceIndependentSize().toSize())

    def fullscreen_pixmap(self, available: QSize, dpr: float) -> QPixmap:
        if not self.frames: return QPixmap()
        size = self.fullscreen_size(available)
        pixels = (max(1, round(size.width() * dpr)), max(1, round(size.height() * dpr)))
        if isinstance(self.frames[self.index][0], SvgDocument):
            pixmap = QPixmap.fromImage(self.svg_image(pixels))
        else:
            image = self.image()
            if image.size != pixels: image = image.resize(pixels, Image.Resampling.LANCZOS)
            pixmap = QPixmap.fromImage(qimage(image))
        pixmap.setDevicePixelRatio(dpr)
        return pixmap


class SingleImageFullscreen(QMainWindow):
    def __init__(self, pane):
        super().__init__(pane)
        self.pane = pane
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        self.image_scroll = QScrollArea(root)
        self.image_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.image_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label = CropLabel()
        self.image_label.mosaicSelected.connect(pane.apply_mosaic)
        self.image_label.spliceSelected.connect(pane.apply_splice)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(0, 0)
        self.image_scroll.setWidget(self.image_label)
        layout.addWidget(self.image_scroll)
        self.setCentralWidget(root)
        self.image_toolbar = FullscreenImageToolbar(pane.window(), [pane.owner_page], root)
        self.viewport_interaction = ViewportInteraction(self.image_scroll, self.image_label,
            lambda direction: self.image_toolbar.set_zoom(self.image_toolbar.zoom_slider.value() + direction * 100))
        for bar in (self.image_scroll.horizontalScrollBar(), self.image_scroll.verticalScrollBar()):
            bar.setStyleSheet(pane.window().scrollbar_style)
        self.set_background(pane.background_color())

    def set_background(self, color):
        self.centralWidget().setStyleSheet(f"background:{color};")
        self.image_scroll.viewport().setStyleSheet(f"background:{color};")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_toolbar()
        self.pane.update_full_image()
        QTimer.singleShot(0, self.pane, self.pane.update_full_image)

    def position_toolbar(self):
        self.image_toolbar.reposition()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.pane.splice_button.isChecked():
            self.pane.cancel_splice()
            return
        if event.key() == Qt.Key.Key_Escape and self.pane.mosaic_button.isChecked():
            self.pane.cancel_mosaic()
            return
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F11):
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.pane.fullscreen_zoom = None
        super().closeEvent(event)


class FolderTab(QWidget):
    notification = Signal(str)
    attentionChanged = Signal()
    layoutChanged = Signal(object)
    sortChanged = Signal()

    def __init__(self, labels, parent=None):
        super().__init__(parent)
        self.t = labels
        self.folder = None
        self.folder_history = []
        self.show_subfolders = True
        self.files = []
        self.active = False
        self.comparison_visible = False
        self.pending_notification = ""
        self._pending_restyle = None
        self.image_dirty = False
        self._selection_pending = None
        self._restore_selected = None
        self._initial_view = None
        self._pending_scroll = None
        self._scroll_restore_attempts = 0
        self._layout_pending = False
        self._sash_fraction = .45
        self._closing = False
        self._pending_image_versions = {}
        self._pending_image_retries = {}
        self._image_versions = {}
        self.network_scan = LatestRequest(self, SCAN_POOL)
        self._network_snapshot = None
        self._network_initial = False
        self._paths_to_select = []
        self._changed_image_paths = set()
        self._image_reload_retries = 0
        self.folder_watcher = QFileSystemWatcher(self)
        self.folder_watcher.directoryChanged.connect(self.schedule_folder_refresh)
        self.folder_watcher.fileChanged.connect(self.schedule_image_refresh)
        self.folder_refresh_timer = QTimer(self)
        self.folder_refresh_timer.setSingleShot(True)
        self.folder_refresh_timer.setInterval(100)
        self.folder_refresh_timer.timeout.connect(self.refresh_folder)
        self.folder_poll_timer = QTimer(self)
        self.folder_poll_timer.setInterval(750)
        self.folder_poll_timer.timeout.connect(self.refresh_folder)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(7)
        self.thumbs = ThumbnailPane(labels)
        self.image = ImagePane(labels)
        self.image.loaded.connect(self.network_image_loaded)
        self.split.addWidget(self.thumbs)
        self.image_slot = QWidget()
        self.image_slot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.image_slot.setMinimumSize(54, 50)
        slot_layout = QVBoxLayout(self.image_slot)
        slot_layout.setContentsMargins(0, 0, 0, 0)
        slot_layout.addWidget(self.image)
        self.split.addWidget(self.image_slot)
        layout.addWidget(self.split)
        self.thumbs.drag_handle.page = self
        self.image.drag_handle.page = self
        self.drop_preview = QFrame(self)
        self.drop_preview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.drop_preview.hide()
        QApplication.instance().installEventFilter(self)
        self.thumbs.selected.connect(self.select_image)
        self.thumbs.rowRequested.connect(self.navigate_row)
        self.scroll_restore_timer = QTimer(self)
        self.scroll_restore_timer.setSingleShot(True)
        self.scroll_restore_timer.setInterval(50)
        self.scroll_restore_timer.timeout.connect(self.restore_scroll)
        for bar in (self.thumbs.scroll.verticalScrollBar(), self.image.scroll.horizontalScrollBar(), self.image.scroll.verticalScrollBar()):
            bar.rangeChanged.connect(lambda *_: self.scroll_restore_timer.start() if self._pending_scroll is not None else None)
            bar.sliderPressed.connect(self.cancel_scroll_restore)
            bar.installEventFilter(self)
        for pane in (self.thumbs, self.image):
            pane.scroll.viewport().installEventFilter(self)
            pane.slider.logicalValueChanged.connect(self.cancel_scroll_restore)

    def open_folder(self, folder, selected=None, state=None, *, check_unsaved=True):
        if check_unsaved and not self.image.confirm_unsaved(): return False
        self.network_scan.invalidate()
        self._network_snapshot = None
        self._network_initial = False
        self._paths_to_select = []
        self.folder_refresh_timer.stop()
        watched = self.folder_watcher.directories() + self.folder_watcher.files()
        if watched: self.folder_watcher.removePaths(watched)
        self._changed_image_paths.clear()
        self._image_reload_retries = 0
        self.image.clear()
        network = is_network_path(folder)
        self.folder = Path(folder) if network else folder.resolve()
        self._initial_view = state
        self._restore_selected = selected
        self.thumbs.sort_mode = state.get("sort_mode", "natural") if state else "natural"
        self.thumbs.sort_descending = state.get("sort_descending", False) if state else False
        source = state.get("_source_page") if state else None
        self._shared_folder_source = source
        self.thumbs.defer_build = bool(state and state.get("_defer_thumbnails"))
        self.files = source.files.copy() if source is not None else [] if network else self.ordered_files(image_files(self.folder))
        self._layout_pending = True
        if state:
            self.image.set_background(state.get("image_background", "default"))
            self.thumbs.slider.setValue(state["thumbnail_size"])
            orientation = Qt.Orientation.Horizontal if state["orientation"] == "horizontal" else Qt.Orientation.Vertical
            self.split.setOrientation(orientation)
            self.split.insertWidget(0, self.thumbs if state.get("thumbnail_first", True) else self.image_slot)
            self._sash_fraction = state["sash_fraction"]
        self.thumbs.selected_directory = None
        self.thumbs.file_versions = {} if network else None
        self.folder_poll_timer.setInterval(5000 if network else 750)
        if network:
            self._network_initial = True
            self._image_versions = {}
            self._pending_image_versions = {}
            self._pending_image_retries = {}
            self.thumbs.set_files([], emit_selection=False)
            self.thumbs.set_directories([])
            self.folder_poll_timer.start()
            self.refresh_folder()
            return True
        self.thumbs.set_files(self.files, selected)
        self.refresh_subfolders()
        self._pending_image_versions = self.pending_image_versions()
        self._pending_image_retries = dict.fromkeys(self.thumbs.failed_paths, 8)
        self._image_versions = source._image_versions.copy() if source is not None else self.image_versions(self.files)
        self.watch_current_folder()
        self.watch_image_files(self.files)
        self.folder_poll_timer.start()
        if not self.files:
            self.image.clear()
            self.update_empty_message()
        if self.active or self.comparison_visible: self.activate_image()
        return True

    def refresh_subfolders(self):
        if self.folder is not None and is_network_path(self.folder):
            directories = self._network_snapshot.directories if self._network_snapshot is not None and self.show_subfolders else []
            self.thumbs.set_directories(self.ordered_files(directories))
            return
        directories = []
        if self.show_subfolders and self.folder:
            try:
                directories = self.ordered_files([path for path in self.folder.iterdir() if path.is_dir()])
            except OSError:
                pass
        self.thumbs.set_directories(directories)

    def update_empty_message(self):
        if not self.files:
            key = "folder_missing" if self.folder and not is_network_path(self.folder) and not self.folder.is_dir() else "empty"
            self.image.label.setText(self.t[key])
            self.image.label.setFixedSize(self.image.label.sizeHint())

    def ordered_files(self, files, versions=None):
        if self.thumbs.sort_mode == "modified":
            if versions is None:
                versions = self._network_snapshot.versions if self._network_snapshot is not None else self.image_versions(files)
            return sorted(files, key=lambda path: ((versions.get(path) or (0, 0))[1], natural_key(path)),
                          reverse=self.thumbs.sort_descending)
        return sorted(files, key=natural_key, reverse=self.thumbs.sort_descending)

    def set_sort(self, mode, descending):
        if mode not in ("natural", "modified"): return
        self.cancel_scroll_restore()
        self.thumbs.sort_mode = mode
        self.thumbs.sort_descending = bool(descending)
        self.refresh_subfolders()
        self.sortChanged.emit()
        selected = self.thumbs.selected_path
        self.files = self.ordered_files(self.files)
        self.thumbs.set_files(self.files, selected, emit_selection=False)
        if selected in self.thumbs.buttons:
            QTimer.singleShot(0, self.thumbs, lambda: self.thumbs.scroll.ensureWidgetVisible(self.thumbs.buttons[selected])
                              if selected in self.thumbs.buttons else None)

    def select_image(self, path):
        if path != self.image.path and not self.image.confirm_unsaved():
            self.thumbs.blockSignals(True)
            self.thumbs.select(self.image.path)
            self.thumbs.blockSignals(False)
            return
        if self._initial_view is None: self.cancel_scroll_restore()
        self._selection_pending = path
        self.image_dirty = True
        if self.active or self.comparison_visible: self.activate_image()

    def activate_image(self):
        path = self.thumbs.selected_path
        if path != self.image.path and not self.image.confirm_unsaved():
            self.thumbs.blockSignals(True)
            self.thumbs.select(self.image.path)
            self.thumbs.blockSignals(False)
            return
        if path is None:
            self.image.clear()
            self.update_empty_message()
            return
        if self.image.path != path:
            self.image.load(path)
            self.image_dirty = not bool(self.image.frames)
        elif self.image_dirty:
            self.image_dirty = not self.image.reload_preserving_view()
        self._selection_pending = None
        if self._initial_view is not None and self.image.frames:
            state = self._initial_view
            self._initial_view = None
            self.image.rotation = state.get("rotation", 0)
            self.image.fh = state.get("fh", False)
            self.image.fv = state.get("fv", False)
            fit = state.get("fit_to_pane")
            if fit is not None:
                self.image.fit_b.setChecked(fit)
                self.image.auto_scale = False
            if fit is not True and (fit is False or state["image_zoom"] != 1):
                self.image.slider.setValue(round(state["image_zoom"] * 1000))
            self.image.render()
            self._pending_scroll = {key: state.get(key, 0) for key in ("thumbnail_scroll", "image_scroll_x", "image_scroll_y")}
            self._scroll_restore_attempts = 0
            self.scroll_restore_timer.start()
        if (self.active or self.comparison_visible) and len(self.image.frames) > 1:
            self.image.timer.start(self.image.frames[self.image.index][1])

    def network_image_loaded(self):
        if self.image.path != self.thumbs.selected_path: return
        self.image_dirty = self.image._network_load_failed or not bool(self.image.frames)
        if self.image._network_load_failed: return
        if self.image.frames: self.activate_image()
        self.attentionChanged.emit()

    def reload_current_image(self):
        if not self.active and not self.comparison_visible:
            self.image_dirty = True
            return True
        result = self.image.reload_preserving_view()
        self.image_dirty = not result
        return result

    def set_active(self, active):
        self.active = active
        if self._closing: return
        if not active:
            if not self.comparison_visible: self.image.timer.stop()
            if self.image.full_window is not None: self.image.open_full()
            return
        if getattr(self.thumbs, "defer_build", False):
            self.thumbs.defer_build = False
            self.thumbs.build()
        if self._pending_restyle is not None:
            self.restyle(self.t, palette_changed=self._pending_restyle)
        self.folder_refresh_timer.start(0)
        self.activate_image()
        self.thumbs.refresh_visible_tile_styles()
        if self._layout_pending: QTimer.singleShot(0, self, self.apply_layout)
        if self._pending_scroll is not None: self.scroll_restore_timer.start()

    def set_comparison_visible(self, visible):
        self.comparison_visible = visible
        if self._closing: return
        if visible:
            self.folder_refresh_timer.start(0)
            self.activate_image()
        elif not self.active:
            self.image.timer.stop()

    def cancel_scroll_restore(self):
        self._pending_scroll = None
        self.scroll_restore_timer.stop()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.DragLeave and self.drop_preview.isVisible():
            self.hide_dock_preview()
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            source = event.source()
            if (isinstance(source, PaneDragHandle) and source.page is self
                    and event.mimeData().hasFormat(PANE_DOCK_MIME) and isinstance(watched, QWidget)):
                position = self.mapFromGlobal(watched.mapToGlobal(event.position().toPoint()))
                edge = self.dock_edge(position)
                if event.type() == QEvent.Type.Drop:
                    self.hide_dock_preview()
                    if edge is not None: self.dock_pane(source.kind, edge)
                    event.acceptProposedAction()
                else:
                    self.show_dock_preview(edge)
                    event.acceptProposedAction()
                return True
        if event.type() in (QEvent.Type.Wheel, QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress):
            self.cancel_scroll_restore()
        return super().eventFilter(watched, event)

    def dock_edge(self, position):
        window = self.window()
        if not window.rect().contains(self.mapTo(window, position)): return None
        position = QPoint(min(max(position.x(), 0), self.width() - 1),
                          min(max(position.y(), 0), self.height() - 1))
        limit = min(100, max(40, min(self.width(), self.height()) // 5))
        distances = {"left": position.x(), "right": self.width() - 1 - position.x(),
                     "top": position.y(), "bottom": self.height() - 1 - position.y()}
        edge = min(distances, key=distances.get)
        return edge if distances[edge] <= limit else None

    def show_dock_preview(self, edge):
        if edge is None:
            self.hide_dock_preview()
            return
        width, height = self.width(), self.height()
        regions = {"left": QRect(0, 0, width // 2, height),
                   "right": QRect(width // 2, 0, width - width // 2, height),
                   "top": QRect(0, 0, width, height // 2),
                   "bottom": QRect(0, height // 2, width, height - height // 2)}
        color = QColor(PALETTE["focus"])
        color.setAlpha(55)
        self.drop_preview.setStyleSheet(
            f"background:{color.name(QColor.NameFormat.HexArgb)};border:2px solid {PALETTE['focus']};border-radius:8px;")
        self.drop_preview.setGeometry(regions[edge].adjusted(4, 4, -4, -4))
        self.drop_preview.raise_()
        self.drop_preview.show()

    def hide_dock_preview(self):
        self.drop_preview.hide()

    def layout_spec(self):
        sizes = self.split.sizes()
        fraction = sizes[0] / sum(sizes) if sum(sizes) and not self._layout_pending else self._sash_fraction
        return (self.split.orientation(), self.split.widget(0) is self.thumbs, fraction)

    def apply_layout_spec(self, spec):
        orientation, thumbnail_first, fraction = spec
        self.split.setUpdatesEnabled(False)
        try:
            self.split.setOrientation(orientation)
            self.split.insertWidget(0, self.thumbs if thumbnail_first else self.image_slot)
            self._sash_fraction = fraction
            self._layout_pending = True
        finally:
            self.split.setUpdatesEnabled(True)
        if self.active: QTimer.singleShot(0, self, self.apply_layout)

    def dock_pane(self, kind, edge):
        if kind not in ("thumb", "image") or edge not in ("top", "bottom", "left", "right"):
            return
        orientation = (Qt.Orientation.Vertical if edge in ("top", "bottom") else Qt.Orientation.Horizontal)
        leading = self.thumbs if kind == "thumb" else self.image_slot
        if edge in ("bottom", "right"):
            leading = self.image_slot if kind == "thumb" else self.thumbs
        self.split.setUpdatesEnabled(False)
        try:
            self.split.setOrientation(orientation)
            self.split.insertWidget(0, leading)
            length = self.split.height() if orientation == Qt.Orientation.Vertical else self.split.width()
            self.split.setSizes([length // 2, length - length // 2])
            self._sash_fraction = .5
            self._layout_pending = False
        finally:
            self.split.setUpdatesEnabled(True)
            self.split.update()
        self.layoutChanged.emit(orientation)

    def restore_scroll(self):
        if self._closing or not self.active or self._pending_scroll is None: return
        state = self._pending_scroll
        bars = ((self.thumbs.scroll.verticalScrollBar(), state["thumbnail_scroll"]),
                (self.image.scroll.horizontalScrollBar(), state["image_scroll_x"]),
                (self.image.scroll.verticalScrollBar(), state["image_scroll_y"]))
        if any(value > bar.maximum() for bar, value in bars) and self._scroll_restore_attempts < 10:
            self._scroll_restore_attempts += 1
            self.scroll_restore_timer.start()
            return
        self._pending_scroll = None
        self.thumbs.scroll.verticalScrollBar().setValue(state["thumbnail_scroll"])
        self.image.scroll.horizontalScrollBar().setValue(state["image_scroll_x"])
        self.image.scroll.verticalScrollBar().setValue(state["image_scroll_y"])

    def apply_layout(self):
        if self._closing or not self.active or not self._layout_pending: return
        length = self.split.width() if self.split.orientation() == Qt.Orientation.Horizontal else self.split.height()
        if length <= 0: return
        self.split.setSizes([round(length * self._sash_fraction), round(length * (1 - self._sash_fraction))])
        self._layout_pending = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._layout_pending and self.active: QTimer.singleShot(0, self, self.apply_layout)

    def notify(self, message):
        if self.active:
            self.pending_notification = ""
            self.notification.emit(message)
        else:
            self.pending_notification = message
            self.attentionChanged.emit()

    def snapshot(self):
        sizes = self.split.sizes()
        fraction = sizes[0] / sum(sizes) if sum(sizes) and not self._layout_pending else self._sash_fraction
        state = {"folder": str(self.folder) if self.folder else "", "selected_file": str(self.thumbs.selected_path or self._restore_selected or ""),
                 "orientation": "horizontal" if self.split.orientation() == Qt.Orientation.Horizontal else "vertical",
                 "thumbnail_first": self.split.widget(0) is self.thumbs,
                 "sash_fraction": fraction, "thumbnail_size": self.thumbs.size,
                 "sort_mode": self.thumbs.sort_mode, "sort_descending": self.thumbs.sort_descending,
                 "image_zoom": self.image.zoom, "fit_to_pane": self.image.fit_to_pane,
                 "image_background": self.image.background_mode,
                 "rotation": self.image.rotation, "fh": self.image.fh, "fv": self.image.fv,
                 "thumbnail_scroll": self.thumbs.scroll.verticalScrollBar().value(),
                 "image_scroll_x": self.image.scroll.horizontalScrollBar().value(),
                 "image_scroll_y": self.image.scroll.verticalScrollBar().value()}
        if self._initial_view is not None:
            state.update({key: self._initial_view[key] for key in ("image_zoom", "fit_to_pane", "rotation", "fh", "fv", "thumbnail_scroll", "image_scroll_x", "image_scroll_y") if key in self._initial_view})
        if self._pending_scroll is not None: state.update(self._pending_scroll)
        return state

    def restyle(self, labels, *, palette_changed=True):
        self._pending_restyle = None
        self.t = labels
        self.thumbs.labels = labels
        self.image.labels = labels
        for pane in (self.thumbs, self.image):
            pane.drag_handle.setToolTip(labels["drag_pane"])
            if palette_changed: pane.drag_handle.refresh_style()
        if palette_changed:
            set_widget_background(self.thumbs.scroll.viewport(), PALETTE["pane"])
        self.image.apply_background()
        if palette_changed:
            set_widget_background(self.thumbs.grid_host, PALETTE["pane"])
            self.thumbs.refresh_visible_tile_styles()
        for button, key in ((self.image.rotate_b, "rotate"), (self.image.mh, "mh"), (self.image.mv, "mv"), (self.image.fit_b, "fit"), (self.image.full, "full")):
            button.setToolTip(labels[key])
        self.thumbs.size_label.setToolTip(labels["edit_thumb"])
        self.image.zoom_label.setToolTip(labels["edit_zoom"])
        self.image.update_shortcut_tooltips()
        if palette_changed:
            self.thumbs.size_label.apply_style()
            self.image.zoom_label.apply_style()
            self.image.label.setStyleSheet(f"color:{PALETTE['muted']};background:transparent;")
            for button in self.findChildren(IconButton) + self.image.findChildren(IconButton): button.refresh_icon()
        if self.comparison_visible: self.image.set_comparison_mode(self.folder.name or str(self.folder))
        self.update_empty_message()

    def shutdown(self):
        self._closing = True
        QApplication.instance().removeEventFilter(self)
        self.active = False
        self.folder_refresh_timer.stop()
        self.folder_poll_timer.stop()
        self.network_scan.stop()
        self.image.network_reader.stop()
        self.scroll_restore_timer.stop()
        self.image.timer.stop()
        self.thumbs.shutdown()
        if self.image.full_window is not None: self.image.open_full()
        self.image.clear()
        watched = self.folder_watcher.directories() + self.folder_watcher.files()
        if watched: self.folder_watcher.removePaths(watched)

    @property
    def notification_bar(self):
        return self.window().notification_bar

    def closeEvent(self, event):
        self.shutdown()
        event.accept()

    def watch_current_folder(self):
        if self.folder is not None and is_network_path(self.folder): return
        if self.folder and self.folder.is_dir() and str(self.folder) not in self.folder_watcher.directories():
            self.folder_watcher.addPath(str(self.folder))

    def schedule_folder_refresh(self, folder):
        if not self._closing and self.folder == Path(folder):
            self.folder_refresh_timer.start()

    def schedule_image_refresh(self, filename):
        path = Path(filename)
        if not self._closing and self.folder == path.parent:
            self._changed_image_paths.add(path)
            self.folder_refresh_timer.start()

    def watch_image_files(self, files):
        if self.folder is not None and is_network_path(self.folder): return
        if getattr(self, "_shared_folder_source", None) is not None: return
        watched = set(self.folder_watcher.files())
        wanted = {str(path) for path in files}
        removed = watched - wanted
        if removed: self.folder_watcher.removePaths(list(removed))
        added = wanted - watched
        if added: self.folder_watcher.addPaths(list(added))

    @staticmethod
    def image_versions(files):
        versions = {}
        for index, path in enumerate(files):
            if index % 32 == 0: loading_checkpoint()
            try:
                stat = path.stat()
                versions[path] = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino)
            except OSError:
                versions[path] = None
        return versions

    def pending_image_versions(self):
        if self._network_snapshot is not None:
            return {path: self._network_snapshot.versions[path][:2] if path in self._network_snapshot.versions else None
                    for path in self.thumbs.failed_paths}
        versions = {}
        for path in self.thumbs.failed_paths:
            try:
                stat = path.stat()
                versions[path] = (stat.st_size, stat.st_mtime_ns)
            except OSError:
                versions[path] = None
        return versions

    def network_directory_loaded(self, snapshot, error):
        if self._closing: return
        if error is not None:
            if self._network_initial:
                self.image.label.setText(self.t["folder_unavailable"].format(folder=self.folder))
            return
        self._network_snapshot = snapshot
        self.thumbs.file_versions = snapshot.versions
        if self._network_initial:
            self._network_initial = False
            self.files = self.ordered_files(snapshot.files, snapshot.versions)
            self._image_versions = {path: snapshot.versions[path] for path in self.files}
            self.thumbs.set_files(self.files, self._restore_selected)
            self.refresh_subfolders()
            if self.active or self.comparison_visible: self.activate_image()
            if not self.files: self.update_empty_message()
            QTimer.singleShot(0, self, self.apply_layout)
        else:
            self.refresh_folder(snapshot)
            if self._paths_to_select: self.select_paths(self._paths_to_select)
            if self.image_dirty and (self.active or self.comparison_visible): self.activate_image()
        self.attentionChanged.emit()

    def refresh_folder(self, snapshot=None):
        if self._closing or self.folder is None: return
        network = is_network_path(self.folder)
        if network and snapshot is None:
            if self.network_scan.future is None:
                self.network_scan.submit(scan_directory, self.network_directory_loaded, self.folder)
            return
        self.refresh_subfolders()
        self.watch_current_folder()
        try:
            files = snapshot.files if snapshot is not None else image_files(self.folder, strict=True)
        except (FileNotFoundError, NotADirectoryError):
            files = []
        except OSError:
            # A temporary access failure does not mean the images were deleted.
            return
        versions = {path: snapshot.versions[path] for path in files} if snapshot is not None else self.image_versions(files)
        files = self.ordered_files(files, versions)
        changed = {path for path in files if path in self._image_versions and versions[path] != self._image_versions[path]}
        changed.update(self._changed_image_paths.intersection(files))
        self._changed_image_paths.clear()
        self._image_versions = versions
        for path in changed:
            if path in self.thumbs.buttons and versions.get(path) is not None:
                self.thumbs.buttons[path].update_modified(versions[path][1])
        # Atomic replacement can remove a native file watch; reattach it here.
        self.watch_image_files(files)
        pending = self.pending_image_versions()
        for path, version in pending.items():
            if path not in self._pending_image_retries or version != self._pending_image_versions.get(path):
                self._pending_image_retries[path] = 8
        if files == self.files:
            retry_paths = {path for path in self.thumbs.failed_paths if self._pending_image_retries.get(path, 0) > 0}
            retry_paths.update(changed)
            for path in changed: self._pending_image_retries[path] = 8
            selected = self.thumbs.selected_path
            if selected in changed: self._image_reload_retries = 8
            if self._image_reload_retries and selected == self.image.path:
                retry_paths.add(selected)
            if not retry_paths: return
            # Retry only incomplete thumbnails, including files briefly locked by a copy.
            completed = self.thumbs.refresh_previews(retry_paths)
            for path in retry_paths:
                self._pending_image_retries[path] = max(0, self._pending_image_retries.get(path, 8) - 1)
            self._pending_image_versions = self.pending_image_versions()
            self._pending_image_retries = {path: self._pending_image_retries.get(path, 8) for path in self.thumbs.failed_paths}
            if selected in completed and (selected in changed or self._image_reload_retries or not self.image.frames):
                if self.reload_current_image(): self._image_reload_retries = 0
                else: self._image_reload_retries = max(0, self._image_reload_retries - 1)
            elif selected in retry_paths:
                self._image_reload_retries = max(0, self._image_reload_retries - 1)
            return
        previous = self.thumbs.selected_path
        removed = previous is not None and previous not in files
        selected = previous
        if removed:
            index = self.files.index(previous) if previous in self.files else -1
            successors = self.files[index + 1:] + self.files[:max(0, index)]
            remaining = set(files)
            selected = next((path for path in successors if path in remaining), files[0] if files else None)
        elif selected is None and files:
            selected = self._restore_selected if self._restore_selected in files else files[0]
        thumbs = self.thumbs
        scroll_position = thumbs.scroll.verticalScrollBar().value()
        self.files = files
        reload_image = selected != previous or (selected is not None and not self.image.frames)
        thumbs.set_files(files, selected, emit_selection=reload_image)
        if changed: thumbs.refresh_previews(changed)
        self._image_reload_retries = 0
        if selected == previous and selected in changed and not reload_image:
            if not self.reload_current_image(): self._image_reload_retries = 8
        self._pending_image_versions = self.pending_image_versions()
        self._pending_image_retries = {path: self._pending_image_retries.get(path, 8) for path in self.thumbs.failed_paths}
        if not files:
            self.image.clear()
            self.update_empty_message()
        def restore_scroll():
            if self._closing or self.thumbs is not thumbs: return
            thumbs.scroll.verticalScrollBar().setValue(scroll_position)
            if removed and selected in thumbs.buttons:
                thumbs.scroll.ensureWidgetVisible(thumbs.buttons[selected])
        QTimer.singleShot(0, restore_scroll)
        if removed:
            key = "image_deleted" if selected else "image_deleted_empty"
            self.notify(self.t[key].format(name=previous.name, next=selected.name if selected else ""))

    def set_orientation(self,o):
        orientation, thumbnail_first, fraction = self.layout_spec()
        if orientation == o: return
        # Preserve the intended ratio even before the first queued layout runs.
        self.apply_layout_spec((o, thumbnail_first, fraction))
        self.layoutChanged.emit(o)

    def select_relative(self, offset):
        if not self.files: return
        selected = self.thumbs.selected_path
        index = self.files.index(selected) if selected in self.files else 0
        self.thumbs.select(self.files[max(0, min(len(self.files) - 1, index + offset))])

    def select_row(self, direction):
        if not self.files: return
        selected = self.thumbs.selected_path
        index = self.files.index(selected) if selected in self.files else 0
        columns = self.thumbs.columns
        offset = len(self.thumbs.directories)
        target_row = (index + offset) // columns + direction
        if target_row < 0 or (target_row + 1) * columns <= offset or target_row * columns >= offset + len(self.files): return
        self.thumbs.select(self.files[max(0, min(len(self.files) - 1, index + direction * columns))])

    def navigate_row(self, direction):
        window = self.window()
        target = window.navigation_page() if hasattr(window, "navigation_page") else self
        if target is not None: target.select_row(direction)

    def select_boundary(self, last):
        if self.files: self.thumbs.select(self.files[-1 if last else 0])

    def copy_selected_file(self):
        copy_file(self.thumbs.action_paths())

    def select_paths(self, paths):
        """Select items just created here; a network folder lists them only after its next scan."""
        self._paths_to_select = []
        images = [path for path in self.files if path in paths]
        if images:
            self.thumbs.select(images[-1])
            self.thumbs.selected_paths = set(images)
            self.thumbs.refresh_selection_styles()
            return
        folder = next((path for path in self.thumbs.directories if path in paths), None)
        if folder is not None:
            self.thumbs.select_directory(folder)
            QTimer.singleShot(0, self.thumbs, lambda: self.thumbs.scroll.ensureWidgetVisible(self.thumbs.folder_buttons[folder])
                              if folder in self.thumbs.folder_buttons else None)
        elif self.folder is not None and is_network_path(self.folder):
            self._paths_to_select = list(paths)

    def file_renamed(self, old, new):
        """Follow a renamed image so the refresh does not treat it as deleted."""
        if old == new:
            # Windows paths compare equal when only the case changed; rebuild the card's label.
            self.files = []
            self.thumbs.directories = []
            for tiles in (self.thumbs.buttons, self.thumbs.folder_buttons):
                tile = tiles.pop(old, None)
                if tile is not None:
                    self.thumbs.grid.removeWidget(tile)
                    tile.deleteLater()
            self.thumbs._loaded.pop(old, None)
        if self.thumbs.selected_path != old or new.suffix.lower() not in IMAGE_SUFFIXES: return
        self.thumbs.selected_path = new
        self.thumbs.selection_anchor = new
        self.thumbs.selected_paths = {new}
        self.image_dirty = True



class TabFolderControl(QCheckBox):
    """Paint at native widget resolution, including on high-DPI displays."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.comparing = False
        self.page = None
        self._drag_start = None
        self.setFixedSize(28, 20)

    def hitButton(self, pos):
        return self.comparing and self.rect().contains(pos)

    def mousePressEvent(self, event):
        if not self.comparing:
            if event.button() == Qt.MouseButton.LeftButton and self.page is not None:
                self._drag_start = event.position().toPoint()
                event.accept()
            else: event.ignore()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.position().toPoint() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                self._drag_start = None
                start_tab_comparison_drag(self, self.page)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_start is not None and self.page is not None:
            bar = self.parentWidget()
            index = next((index for index in range(bar.count()) if bar.tabData(index) is self.page), -1)
            if index >= 0: bar.setCurrentIndex(index)
        self._drag_start = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(PALETTE["text"]), 1))
        painter.save()
        painter.translate(8, 0)
        if self.comparing:
            if self.isChecked():
                painter.setBrush(QColor(PALETTE["focus"]))
                painter.setPen(QPen(QColor(PALETTE["focus"]), 1))
            painter.drawRoundedRect(QRectF(3.5, 3.5, 13, 13), 2, 2)
            if self.isChecked():
                painter.setPen(QPen(QColor(PALETTE["active_text"]), 1))
                painter.drawLine(QPoint(6, 10), QPoint(9, 13))
                painter.drawLine(QPoint(9, 13), QPoint(14, 7))
        else:
            painter.drawPolyline([QPoint(3, 7), QPoint(3, 4), QPoint(8, 4), QPoint(10, 6), QPoint(17, 6), QPoint(17, 8)])
            painter.drawPolyline([QPoint(3, 8), QPoint(18, 8), QPoint(15, 16), QPoint(2, 16), QPoint(3, 8)])
        painter.restore()
        if self.hasFocus():
            painter.setPen(QPen(QColor(PALETTE["focus"]), 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()


class ComparisonArea(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pages = []
        self.toolbar_image = None
        self.zoom_panel = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 3, 4, 4)
        layout.setSpacing(4)
        self.header = QFrame()
        self.header.setObjectName("comparisonToolbar")
        self.header.setFixedHeight(TOOLBAR_HEIGHT)
        self.header_layout = QVBoxLayout(self.header)
        self.header_layout.setContentsMargins(10, 0, 10, 0)
        layout.addWidget(self.header)
        self.empty = QLabel()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        layout.addWidget(self.empty)
        layout.addWidget(self.split, 1)

    def release_toolbar(self):
        image = self.toolbar_image
        if image is not None:
            image.layout().insertWidget(0, image.toolbar_widget)
            image.toolbar_widget.setVisible(image.comparison_title is None)
        self.zoom_panel = None
        self.toolbar_image = None

    def select_toolbar(self, image):
        base, accent = QColor(PALETTE["card"]), QColor(PALETTE["accent"])
        tint = QColor(*(round(a * .86 + b * .14) for a, b in zip(
            (base.red(), base.green(), base.blue()), (accent.red(), accent.green(), accent.blue()))))
        style = f"#comparisonToolbar{{background:{tint.name()};border-radius:9px;}}"
        if self.header.styleSheet() != style:
            self.header.setStyleSheet(style)
        self.update()
        if self.toolbar_image is not image:
            self.release_toolbar()
            self.toolbar_image = image
            if image is not None:
                self.header_layout.addWidget(image.toolbar_widget)
                self.zoom_panel = image.zoom_panel
        self.header.setVisible(image is not None)
        if image is not None: image.toolbar_widget.show()
        if self.zoom_panel is not None: self.zoom_panel.update_visibility()
        for page in self.pages:
            page.image.comparison_selected = page.image is image
            page.image.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_card_background(self)
        # Gray backdrop behind the panes, so their rounded corners sit on gray
        # while the card's white margin stays visible around it.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PALETTE["pane"]))
        # The gray area is larger than the panes so each pane is inset from it.
        painter.drawRoundedRect(QRectF(self.split.geometry().adjusted(-2, -2, 2, 2)), 12, 12)
        painter.end()

    def set_layout_orientation(self, orientation):
        target = Qt.Orientation.Horizontal if orientation == Qt.Orientation.Vertical else Qt.Orientation.Vertical
        if self.split.orientation() != target:
            self.split.setOrientation(target)
            self.equalize()

    def equalize(self):
        self.split.setSizes([1000] * len(self.pages))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.equalize()

class ComparisonFullscreen(QMainWindow):
    def __init__(self, owner, pages):
        super().__init__(owner)
        self.owner = owner
        self.pages = list(pages)
        self.frames = {}
        self.labels = {}
        self.scrollers = {}
        self.titles = {}
        self._page_for_widget = {}
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        root = QWidget(self)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(16, 16, 16, 16)
        self.split = QSplitter(root)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(12)
        root_layout.addWidget(self.split)
        self.setCentralWidget(root)
        self.setStyleSheet(f"background:{PALETTE['surface']};color:{PALETTE['text']};")
        for page in self.pages:
            frame = QFrame(self.split)
            frame.setObjectName("comparisonFullscreenPane")
            content = QVBoxLayout(frame)
            content.setContentsMargins(6, 6, 6, 6)
            content.setSpacing(4)
            title = QLabel(frame)
            title.setFixedHeight(24)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            scroll = QScrollArea(frame)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image = CropLabel()
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setMinimumSize(0, 0)
            scroll.setWidget(image)
            content.addWidget(title)
            content.addWidget(scroll, 1)
            self.split.addWidget(frame)
            self.frames[page] = frame
            self.labels[page] = image
            self.scrollers[page] = scroll
            self.titles[page] = title
            for widget in (frame, title, scroll, scroll.viewport(), image,
                           scroll.horizontalScrollBar(), scroll.verticalScrollBar()):
                self._page_for_widget[widget] = page
                widget.installEventFilter(self)
        for index in range(1, self.split.count()): self.split.handle(index).setEnabled(False)
        self.image_toolbar = FullscreenImageToolbar(owner, self.pages, root)
        self.viewport_interactions = []
        for page in self.pages:
            scroll = self.scrollers[page]
            self.viewport_interactions.append(ViewportInteraction(scroll, self.labels[page],
                lambda direction, page=page: (self.set_active_page(page), self.image_toolbar.set_zoom(
                    self.image_toolbar.zoom_slider.value() + direction * 100)),
                lambda page=page: self.set_active_page(page)))
            for bar in (scroll.horizontalScrollBar(), scroll.verticalScrollBar()):
                bar.setStyleSheet(owner.scrollbar_style)
        self.set_active_page(owner.focused_compare_page if owner.focused_compare_page in self.pages else self.pages[0])

    def cycle_page(self, offset):
        current = self.image_toolbar.page
        index = self.pages.index(current) if current in self.pages else 0
        self.set_active_page(self.pages[(index + offset) % len(self.pages)])

    def focusNextPrevChild(self, next):
        self.cycle_page(1 if next else -1)
        return True

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            page = self._page_for_widget.get(watched)
            if page is not None: self.set_active_page(page)
        return super().eventFilter(watched, event)

    def set_active_page(self, page):
        if page not in self.frames: return
        self.owner.focused_compare_page = page
        self.image_toolbar.page = page
        for tab, frame in self.frames.items():
            active = tab is page
            frame.setStyleSheet(
                f"QFrame#comparisonFullscreenPane{{border:2px solid "
                f"{PALETTE['pane_focus'] if active else 'transparent'};border-radius:8px;}}")
            self.titles[tab].setStyleSheet(
                f"color:{PALETTE['accent'] if active else PALETTE['text']};"
                f"font-weight:{'600' if active else '400'};")
        self.image_toolbar.refresh()
        self.owner.update_image_status()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        orientation = Qt.Orientation.Horizontal if self.width() >= self.height() else Qt.Orientation.Vertical
        if self.split.orientation() != orientation:
            self.split.setOrientation(orientation)
        self.split.setSizes([1000] * len(self.pages))
        self.image_toolbar.reposition()
        self.refresh_all()
        QTimer.singleShot(0, self, self.refresh_all)

    def refresh_all(self):
        for page in self.pages: self.update_page(page)

    def update_page(self, page):
        if page not in self.labels: return
        label = self.labels[page]
        pane = page.image
        name = pane.path.name if pane.path else ""
        self.titles[page].setText(f"{page.folder.name if page.folder else ''} / {name}")
        scroll = self.scrollers[page]
        scroll.viewport().setStyleSheet(f"background:{pane.background_color()};")
        pane.render_fullscreen_label(label, scroll)
        if self.image_toolbar.page is page: self.image_toolbar.refresh()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F11): self.close()
        else: super().keyPressEvent(event)

    def closeEvent(self, event):
        if self.owner.compare_full_window is self: self.owner.compare_full_window = None
        for shortcut in self.owner.compare_tab_shortcuts:
            shortcut.setEnabled(self.owner.compare_enabled)
        for page in self.pages: page.image.fullscreen_zoom = None
        super().closeEvent(event)


class TabCloseButton(QToolButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tabCloseButton")
        self.setFixedSize(18, 18)
        self.setAutoRaise(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def paintEvent(self, event):
        # Flat, self-drawn button: never rely on the native style, which on
        # macOS renders a gradient bezel when no stylesheet reaches the widget.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() and self.isEnabled():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(PALETTE["hover"]))
            painter.drawRoundedRect(QRectF(self.rect()), 4, 4)
        painter.setPen(QPen(QColor(PALETTE["text"] if self.underMouse() else PALETTE["muted"]), 1))
        center = self.rect().center()
        painter.drawLine(center + QPoint(-3, -3), center + QPoint(3, 3))
        painter.drawLine(center + QPoint(-3, 3), center + QPoint(3, -3))
        painter.end()


class FolderTabStyle(QProxyStyle):
    """Keep Qt's scrolling behavior with navigation at opposite ends."""
    def pixelMetric(self, metric, option=None, widget=None):
        if metric == QStyle.PixelMetric.PM_TabBarScrollButtonWidth:
            return 16
        return super().pixelMetric(metric, option, widget)

    def subElementRect(self, element, option, widget=None):
        if element in (QStyle.SubElement.SE_TabBarTearIndicatorLeft,
                       QStyle.SubElement.SE_TabBarTearIndicatorRight):
            return QRect()
        if element in (QStyle.SubElement.SE_TabBarScrollLeftButton,
                       QStyle.SubElement.SE_TabBarScrollRightButton):
            width = self.pixelMetric(QStyle.PixelMetric.PM_TabBarScrollButtonWidth, option, widget)
            x = option.rect.left() if element == QStyle.SubElement.SE_TabBarScrollLeftButton else option.rect.right() - width + 1
            return QRect(x, option.rect.top(), width, option.rect.height())
        return super().subElementRect(element, option, widget)

    def drawComplexControl(self, control, option, painter, widget=None):
        if (control == QStyle.ComplexControl.CC_ToolButton
                and isinstance(widget, QToolButton) and widget.objectName().startswith("Scroll")):
            painter.fillRect(option.rect, QColor(PALETTE["hover"] if option.state & QStyle.StateFlag.State_MouseOver else PALETTE["surface"]))
            element = (QStyle.PrimitiveElement.PE_IndicatorArrowLeft
                       if widget.objectName() == "ScrollLeftButton"
                       else QStyle.PrimitiveElement.PE_IndicatorArrowRight)
            self.drawPrimitive(element, option, painter, widget)
            return
        super().drawComplexControl(control, option, painter, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        if (isinstance(widget, QToolButton) and widget.objectName().startswith("Scroll")
                and element in (QStyle.PrimitiveElement.PE_IndicatorArrowLeft,
                                QStyle.PrimitiveElement.PE_IndicatorArrowRight)):
            color = QColor(PALETTE["muted"])
            if not option.state & QStyle.StateFlag.State_Enabled:
                color.setAlpha(80)
            direction = -1 if element == QStyle.PrimitiveElement.PE_IndicatorArrowLeft else 1
            center = option.rect.center()
            path = QPainterPath()
            path.moveTo(center.x() - direction * 2, center.y() - 4)
            path.lineTo(center.x() + direction * 2, center.y())
            path.lineTo(center.x() - direction * 2, center.y() + 4)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(color, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.restore()
            return
        super().drawPrimitive(element, option, painter, widget)


class FolderTabBar(QTabBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._comparison_drag_start = None
        self._comparison_drag_page = None
        self._comparison_drag_target = None
        self._comparison_dragged = False
        self._external_drag_finished = False
        self.display_current_index = None
        self._hover_page = None
        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.setInterval(350)
        self.hover_timer.timeout.connect(self.activate_hovered_tab)
        self._scroll_button = None
        self.drag_scroll_timer = QTimer(self)
        self.drag_scroll_timer.setInterval(160)
        self.drag_scroll_timer.timeout.connect(self.scroll_drag_tabs)
        self.navigation_style = FolderTabStyle()
        self.navigation_style.setParent(self)
        self.setStyle(self.navigation_style)
        self.setAcceptDrops(True)

    def thumbnail_drop_target(self, event):
        if not event.mimeData().hasFormat(COMPARISON_IMAGE_MIME): return None
        index = self.tabAt(event.position().toPoint())
        page = self.tabData(index) if index >= 0 else None
        return page if page is not None and page.folder is not None else None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for button in self.findChildren(QToolButton):
            if button.objectName().startswith("Scroll"):
                button.setAcceptDrops(True)
                button.installEventFilter(self)

    def scroll_drag_tabs(self):
        button = self._scroll_button
        if button is not None and button.isVisible() and button.isEnabled(): button.click()

    def eventFilter(self, watched, event):
        if isinstance(watched, QToolButton) and watched.objectName().startswith("Scroll"):
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if event.mimeData().hasFormat(THUMBNAIL_FILES_MIME):
                    self.hover_timer.stop()
                    self._hover_page = None
                    self._scroll_button = watched
                    if not self.drag_scroll_timer.isActive():
                        self.scroll_drag_tabs()
                        self.drag_scroll_timer.start()
                    event.acceptProposedAction()
                    return True
            elif event.type() in (QEvent.Type.DragLeave, QEvent.Type.Drop):
                self.drag_scroll_timer.stop()
                self._scroll_button = None
                if event.type() == QEvent.Type.Drop:
                    event.ignore()
                    return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(THUMBNAIL_FILES_MIME):
            event.setDropAction(event.proposedAction())
            event.accept()
        else: super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        page = self.thumbnail_drop_target(event)
        if page is not None:
            if page is not self._hover_page:
                self._hover_page = page
                self.hover_timer.start()
            event.setDropAction(event.proposedAction())
            event.accept()
        else: super().dragMoveEvent(event)

    def activate_hovered_tab(self):
        window = self.window()
        if self._hover_page is not None and hasattr(window, "tabs"):
            window.tabs.setCurrentWidget(self._hover_page)

    def dragLeaveEvent(self, event):
        self.hover_timer.stop()
        self._hover_page = None
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.hover_timer.stop()
        self._hover_page = None
        page = self.thumbnail_drop_target(event)
        window = self.window()
        if page is not None and hasattr(window, "transfer_thumbnails_to_tab") and window.transfer_thumbnails_to_tab(event.mimeData(), page, event.proposedAction()):
            event.setDropAction(event.proposedAction())
            event.accept()
        else: super().dropEvent(event)

    def mousePressEvent(self, event):
        self._external_drag_finished = False
        self._comparison_drag_target = self.tabData(self.currentIndex()) if self.currentIndex() >= 0 else None
        self._comparison_drag_start = event.position().toPoint() if event.button() == Qt.MouseButton.LeftButton else None
        index = self.tabAt(self._comparison_drag_start) if self._comparison_drag_start is not None else -1
        self._comparison_drag_page = self.tabData(index) if index >= 0 else None
        self._comparison_dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        start = self._comparison_drag_start
        if (start is not None and event.buttons() & Qt.MouseButton.LeftButton
                and (event.position().toPoint() - start).manhattanLength() >= QApplication.startDragDistance()):
            self._comparison_dragged = True
        if (start is not None and self._comparison_drag_page is not None
                and event.buttons() & Qt.MouseButton.LeftButton
                and not self.rect().contains(event.position().toPoint())
                and (event.position().toPoint() - start).manhattanLength() >= QApplication.startDragDistance()):
            page = self._comparison_drag_page
            target = self._comparison_drag_target
            # Qt's built-in movable-tab drag may already have drawn a floating
            # copy of the tab. End it before QDrag takes over the mouse release.
            release = QMouseEvent(QEvent.Type.MouseButtonRelease, event.position(),
                                  event.globalPosition(), Qt.MouseButton.LeftButton,
                                  Qt.MouseButton.NoButton, event.modifiers())
            blocked = self.blockSignals(True)
            try:
                super().mouseReleaseEvent(release)
                if target is not None:
                    index = next((index for index in range(self.count()) if self.tabData(index) is target), -1)
                    if index >= 0: self.setCurrentIndex(index)
            finally:
                self.blockSignals(blocked)
            self._comparison_drag_start = None
            self._comparison_drag_page = None
            self._comparison_drag_target = None
            self._comparison_dragged = False
            self._external_drag_finished = True
            start_tab_comparison_drag(self, page)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._external_drag_finished:
            self._external_drag_finished = False
            event.accept()
            return
        source = self._comparison_drag_page
        target = self._comparison_drag_target
        dragged = self._comparison_dragged
        blocked = self.blockSignals(True)
        try:
            super().mouseReleaseEvent(event)
            if target is not None:
                index = next((index for index in range(self.count()) if self.tabData(index) is target), -1)
                if index >= 0: self.setCurrentIndex(index)
        finally:
            self.blockSignals(blocked)
        self._comparison_drag_start = None
        self._comparison_drag_page = None
        self._comparison_drag_target = None
        self._comparison_dragged = False
        if source is not None and not dragged and event.button() == Qt.MouseButton.LeftButton:
            index = next((index for index in range(self.count()) if self.tabData(index) is source), -1)
            if index >= 0: self.setCurrentIndex(index)

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        return QSize(min(200, max(150, size.width())), 28)

    def minimumTabSizeHint(self, index):
        width = 108 if self.width() < 182 else 150
        # The trailing thumbnail-size anchor reduces the space for tabs.
        # Keep a selected tab between both scroll arrows in narrow windows.
        width = min(width, max(40, self.width() - 32))
        # Qt shows arrows for a one-pixel overflow but treats the last tab as
        # fully visible. Absorb that pixel in the first tab instead.
        if index == 0 and self.count() * width == self.width() + 1:
            width -= 1
        return QSize(width, 28)

    def paintEvent(self, event):
        painter = QPainter(self)
        visible = QRegion(self.rect())
        for button in self.findChildren(QToolButton):
            if button.isVisible() and button.objectName().startswith("Scroll"):
                # Native arrow buttons can be shorter than the tab strip.
                # Reserve their full-height columns, including the underline.
                visible -= QRegion(QRect(button.x(), 0, button.width(), self.height()))
        painter.setClipRegion(visible)
        display_index = self.display_current_index if self.display_current_index is not None else self.currentIndex()
        order = [index for index in range(self.count()) if self.isTabVisible(index) and index != display_index]
        if display_index >= 0 and self.isTabVisible(display_index): order.append(display_index)
        for index in order:
            option = QStyleOptionTab()
            self.initStyleOption(option, index)
            selected = index == display_index
            if selected:
                painter.fillRect(option.rect, QColor(PALETTE["card"]))
                painter.fillRect(option.rect.left(), option.rect.bottom() - 1, option.rect.width(), 2, QColor(PALETTE["accent"]))
            elif option.state & QStyle.StateFlag.State_MouseOver:
                painter.fillRect(option.rect, QColor(PALETTE["pane"]))
            font = self.font()
            font.setBold(False)
            painter.setFont(font)
            painter.setPen(QColor(PALETTE["text"] if selected else PALETTE["muted"]))
            rect = option.rect.adjusted(12, 0, -30, -2)
            control = self.tabButton(index, QTabBar.ButtonPosition.LeftSide)
            if control is not None and not control.isHidden():
                rect.setLeft(max(rect.left(), control.geometry().right() + 8))
            text = painter.fontMetrics().elidedText(option.text, Qt.TextElideMode.ElideRight, max(0, rect.width()))
            painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        separator = QColor(PALETTE["edge"])
        separator.setAlpha(90)
        painter.setPen(QPen(separator, 1))
        for index in range(self.count() - 1):
            rect = self.tabRect(index)
            painter.drawLine(rect.right(), rect.top() + 3, rect.right(), rect.bottom() - 3)
        painter.end()


class FolderTabs(QWidget):
    """A compact tab strip with a trailing control and separate page stack."""
    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.strip = QFrame()
        self.strip.setObjectName("tabStrip")
        self.strip.setFixedHeight(34)
        self.strip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.header = QHBoxLayout(self.strip)
        self.header.setContentsMargins(0, 0, 0, 0)
        self.header.setSpacing(4)
        self.bar = FolderTabBar()
        self._closable = True
        self.bar.setExpanding(False)
        self.bar.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.header.addWidget(self.bar)
        self.header.addStretch(1)
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        layout.addWidget(self.strip)
        layout.addWidget(self.stack, 1)
        self.bar.currentChanged.connect(self.select_index)
        self.bar.tabMoved.connect(lambda *_: self.stack.setCurrentWidget(
            self.bar._comparison_drag_target or self.currentWidget()))

    def tabBar(self): return self.bar
    def count(self): return self.bar.count()
    def currentIndex(self): return self.bar.currentIndex()
    def widget(self, index): return self.bar.tabData(index) if 0 <= index < self.count() else None
    def currentWidget(self): return self.widget(self.currentIndex())
    def indexOf(self, widget): return next((index for index in range(self.count()) if self.widget(index) is widget), -1)
    def setCurrentIndex(self, index): self.bar.setCurrentIndex(index)
    def setCurrentWidget(self, widget): self.setCurrentIndex(self.indexOf(widget))
    def setTabsClosable(self, closable):
        self._closable = bool(closable)
        for index in range(self.count()):
            self.bar.tabButton(index, QTabBar.ButtonPosition.RightSide).setVisible(self._closable)
    def setMovable(self, movable): self.bar.setMovable(movable)
    def setDocumentMode(self, mode): self.bar.setDocumentMode(mode)
    def setUsesScrollButtons(self, enabled): self.bar.setUsesScrollButtons(enabled)
    def setElideMode(self, mode): self.bar.setElideMode(mode)
    def setTabText(self, index, text): self.bar.setTabText(index, text)
    def setTabIcon(self, index, icon): self.bar.setTabIcon(index, icon)
    def tabText(self, index): return self.bar.tabText(index)
    def setTabToolTip(self, index, text): self.bar.setTabToolTip(index, text)
    def tabToolTip(self, index): return self.bar.tabToolTip(index)

    def setCornerWidget(self, widget):
        self.header.addWidget(widget)

    def addTab(self, page, title):
        first = not self.count()
        self.stack.addWidget(page)
        self.bar.blockSignals(True)
        index = self.bar.addTab(title)
        self.bar.setTabData(index, page)
        button = TabCloseButton(self.bar)
        button.setVisible(self._closable)
        button.clicked.connect(lambda: self.tabCloseRequested.emit(self.indexOf(page)))
        self.bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, button)
        self.bar.blockSignals(False)
        if first: self.select_index(index)
        return index

    def select_index(self, index):
        if self.bar._comparison_drag_page is not None or self.bar._comparison_dragged:
            target = self.bar._comparison_drag_target
            if target is not None:
                target_index = self.indexOf(target)
                if target_index >= 0 and index != target_index:
                    blocked = self.bar.blockSignals(True)
                    self.bar.setCurrentIndex(target_index)
                    self.bar.blockSignals(blocked)
                    return
        page = self.widget(index)
        if page is not None: self.stack.setCurrentWidget(page)
        self.currentChanged.emit(index)

    def removeTab(self, index):
        page = self.widget(index)
        previous = self.currentWidget()
        self.bar.blockSignals(True)
        self.bar.removeTab(index)
        self.bar.blockSignals(False)
        if page is not None: self.stack.removeWidget(page)
        if self.currentWidget() is not previous:
            self.select_index(self.currentIndex())


class PicView(FileCommands, QMainWindow):
    def __init__(self):
        super().__init__()
        if window_chrome.enabled(): self.chrome = window_chrome.WindowsChrome(self)
        elif mac_titlebar.enabled(): self.chrome = mac_titlebar.MacChrome(self)
        else: self.chrome = None
        self.settings = load_settings()
        self.show_modified = self.settings.get("show_modified", True) is not False
        self.show_subfolders = self.settings.get("show_subfolders", True) is not False
        self.language_mode = self.settings.get("language", "system")
        if self.language_mode not in LANGUAGE_MODES: self.language_mode = "system"
        self.lang = resolve_language(self.language_mode)
        self.t = TEXT[self.lang]
        self._closing = False
        self._previous_tab = None
        self.about_dialog = None
        self.about_action = None
        self._system_menu_hwnd = None
        self.closed_tabs = []
        self.compare_enabled = False
        self.checked_pages = set()
        self.comparison_order = []
        self.focused_compare_page = None
        self._compare_layout = None
        self._compare_original_layouts = {}
        self.compare_full_window = None
        self._pane_layout = None
        self._restoring_layout = True
        self.sync_enabled = False
        self._syncing_tools = False
        app = QApplication.instance()
        self.input_pane = "thumb"
        self._startup_focus_pending = True
        app.focusChanged.connect(self.track_input_focus)
        self.system_palette = QPalette(app.palette())
        self.theme_mode = self.settings.get("theme", "system")
        if self.theme_mode not in ("system", "light", "dark"): self.theme_mode = "system"
        self._applying_theme = False
        if self.theme_mode != "system": app.setPalette(themed_palette(self.system_palette, self.theme_mode))
        use_system_palette(app)
        self.setMinimumSize(260, 220)
        self.resize(1100, 780)
        self.setAcceptDrops(True)
        self.notification_bar = QStatusBar(self)
        self.notification_bar.hide()
        self.notification_bar.setFixedHeight(max(28, self.fontMetrics().height() + 6))
        self.image_status = ImageStatusLabel(self.notification_bar)
        self.notification_bar.addWidget(self.image_status, 1)
        self.status_zoom_panel = None
        self.notification_bar.setSizeGripEnabled(False)
        self.build()
        if sys.platform == "darwin": self.setup_application_menu()
        self.setup_shortcuts()
        self.restore()

    def showEvent(self, event):
        super().showEvent(event)
        if self.chrome is not None: self.chrome.install()
        self.refresh_system_menu()
        if self._startup_focus_pending:
            self._startup_focus_pending = False
            QTimer.singleShot(0, self, self.focus_startup_thumbnails)

    def focus_startup_thumbnails(self):
        page = self.current_tab()
        if page is not None:
            page.thumbs.scroll.setFocus(Qt.FocusReason.OtherFocusReason)

    def setup_application_menu(self):
        if self.about_action is not None: return
        menu_bar = self.menuBar()
        menu_bar.setNativeMenuBar(True)
        self.application_menu = menu_bar.addMenu("PicView")
        self.about_action = QAction(self.t["about"], self)
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.triggered.connect(self.show_about)
        self.application_menu.addAction(self.about_action)

    def refresh_system_menu(self):
        if sys.platform == "win32" and self.isVisible():
            self._system_menu_hwnd = int(self.winId())
            install_about_item(self._system_menu_hwnd, self.t["about"] + "…")

    def nativeEvent(self, event_type, message):
        chrome = getattr(self, "chrome", None)
        if chrome is not None:
            result = chrome.native_event(event_type, message)
            if result is not None: return result
        if is_about_message(event_type, message, getattr(self, "_system_menu_hwnd", None)):
            QTimer.singleShot(0, self, self.show_about)
            return True, 0
        return super().nativeEvent(event_type, message)

    def show_about(self):
        if self._closing: return
        if self.about_dialog is None:
            self.about_dialog = AboutDialog(self.t, self)
            self.about_dialog.finished.connect(lambda: setattr(self, "about_dialog", None))
        self.about_dialog.show()
        self.about_dialog.raise_()
        self.about_dialog.activateWindow()

    def refresh_shell_integration_button(self):
        button = self.integration_button
        active = shell_integration.enabled()
        available = shell_integration.available()
        button.blockSignals(True)
        button.setChecked(active)
        button.blockSignals(False)
        button.setEnabled(available)
        label = self.t["finder_integration" if sys.platform == "darwin" else "shell_integration"]
        tip = f"{label}：{self.t['shell_on' if active else 'shell_off']}" if available else self.t["shell_unavailable"]
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.refresh_icon()

    def set_shell_integration(self, enabled):
        try:
            shell_integration.set_enabled(bool(enabled), self.t["shell_open"])
        except OSError as error:
            QMessageBox.warning(self, self.t["settings"], self.t["shell_error"].format(error=error))
        self.refresh_shell_integration_button()

    def current_tab(self):
        return self.tabs.currentWidget()

    def pages(self):
        return [self.tabs.widget(index) for index in range(self.tabs.count())]

    def build(self):
        root = QWidget()
        root.setObjectName("root")
        root.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(8, 0, 8, 8)
        outer.setSpacing(0)
        outer.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.folder_toolbar_host = QFrame(root)
        self.folder_toolbar_host.setObjectName("folderToolbar")
        self.folder_toolbar_host.setFixedHeight(TOOLBAR_HEIGHT)
        self.folder_toolbar_host.setMinimumWidth(0)
        self.folder_toolbar_host.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.folder_toolbar_layout = QVBoxLayout(self.folder_toolbar_host)
        self.folder_toolbar_layout.setContentsMargins(10, 4, 10, 4)
        self.folder_toolbar_layout.setSpacing(0)
        outer.addWidget(self.folder_toolbar_host)
        tool = QFrame()
        tool.setObjectName("toolbar")
        tool.setFixedHeight(34)
        tool.setMinimumWidth(0)
        tool.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(tool)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.open_button = IconButton("folder", shortcut_tooltip(self.t["open"], QKeySequence.StandardKey.Open))
        self.sort_button = IconButton("sort-name", self.t["sort_method"])
        self.sort_button.setCheckable(True)
        self.sort_button.clicked.connect(self.toggle_sort_mode)
        self.direction_button = IconButton("sort-ascending", self.t["sort_direction"])
        self.direction_button.setCheckable(True)
        self.direction_button.clicked.connect(self.toggle_sort_direction)
        self.folder_back_button = IconButton("folder-back", self.t["folder_back"])
        self.folder_back_button.clicked.connect(self.folder_back)
        self.folder_up_button = IconButton("folder-up", self.t["folder_up"])
        self.folder_up_button.clicked.connect(self.folder_up)
        self.subfolders_button = IconButton("subfolders", self.t["show_subfolders"])
        self.subfolders_button.setCheckable(True)
        self.subfolders_button.setChecked(self.show_subfolders)
        self.subfolders_button.toggled.connect(self.set_show_subfolders)
        self.language_button = IconButton(LANGUAGE_ICONS[self.language_mode], self.t[f"lang_{self.language_mode}"])
        self.modified_button = IconButton("modified-visible", self.t["show_modified"])
        self.modified_button.setCheckable(True)
        self.modified_button.setChecked(self.show_modified)
        self.modified_button.toggled.connect(self.set_show_modified)
        self.theme_button = IconButton(f"theme-{self.theme_mode}", self.t[f"theme_{self.theme_mode}"])
        self.integration_button = IconButton("shell-integration", "")
        self.integration_button.setCheckable(True)
        self.integration_button.clicked.connect(self.set_shell_integration)
        self.refresh_shell_integration_button()
        self.folder_toolbar = tool
        self.tabs = FolderTabs()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.currentChanged.connect(self.tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.tabBar().tabMoved.connect(self.tabs_reordered)
        self.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self.show_tab_menu)
        self.comparison_area = ComparisonArea(root)
        self.comparison_area.hide()
        self.tab_list_button = IconButton("tab-list", self.t["tab_list"])
        self.tab_list_button.set_dropdown()
        self.tab_list_button.setAccessibleName(self.t["tab_list"])
        self.tab_list_menu = QMenu(self.tab_list_button)
        self.tab_list_menu.setToolTipsVisible(True)
        self.tab_list_menu.aboutToShow.connect(self.populate_tab_list)
        self.tab_list_button.setMenu(self.tab_list_menu)
        self.tab_list_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.tabs.setCornerWidget(self.tab_list_button)
        self.tabs.layout().removeWidget(self.tabs.strip)
        self.open_button.clicked.connect(self.choose)
        layout.addWidget(self.open_button)
        for button in (self.folder_back_button, self.folder_up_button, self.subfolders_button): layout.addWidget(button)
        layout.addWidget(self.sort_button)
        layout.addWidget(self.direction_button)
        for button, action in ((self.language_button, self.toggle_lang), (self.theme_button, self.toggle_theme)):
            button.clicked.connect(action)
        for button in (self.modified_button, self.integration_button, self.language_button, self.theme_button):
            button.setParent(tool)
            button.hide()
        self.settings_button = IconButton("more", self.t["more_tools"])
        layout.addWidget(self.settings_button)
        self._tools_page = None
        self._open_navigation_separator = ToolbarSeparator()
        self._open_sort_separator = ToolbarSeparator()
        layout.insertWidget(1, self._open_navigation_separator)
        layout.insertWidget(5, self._open_sort_separator)
        layout.insertStretch(layout.indexOf(self.settings_button), 1)
        self.folder_toolbar_layout.addWidget(tool)
        compact_toolbar(tool)
        self.tab_list_button.set_compact()
        self.toolbar_overflow = ToolbarOverflow(tool, layout,
            [self.subfolders_button, self.folder_back_button, self.folder_up_button,
             self.direction_button, self.sort_button, self.open_button],
            lambda: self.t["more_tools"], more_button=self.settings_button,
            extra_controls=(self.modified_button, self.integration_button, self.language_button, self.theme_button),
            footer_text=f"PicView v{__version__}")
        self.settings_menu = self.toolbar_overflow.menu
        if self.chrome is not None:
            self.chrome.mount(self.folder_toolbar_host, tool)
            self.chrome.refresh_labels()
        outer.addWidget(self.tabs, 1)
        self.apply_styles()

    def populate_settings_menu(self):
        self.toolbar_overflow.populate_menu()

    def mount_tab_strip(self, page):
        strip = self.tabs.strip
        old_slot = strip.parentWidget()
        slot = page.thumbs.tab_slot
        if old_slot is not slot:
            if old_slot is not None and old_slot.objectName() == "thumbnailTabSlot":
                old_slot.layout().removeWidget(strip)
                old_slot.setMinimumWidth(0)
                old_slot.setMaximumWidth(0)
            slot.setMaximumWidth(16777215)
            slot.layout().addWidget(strip)
            strip.show()
        self._tools_page = page
        page.thumbs.toolbar_overflow.update()
        self.toolbar_overflow.update()

    def apply_styles(self):
        strip = PALETTE["card"]
        hover = PALETTE["pane"]
        set_widget_background(self.centralWidget(), PALETTE["surface"])
        self.folder_toolbar_host.setStyleSheet(
            "#folderToolbar{background:transparent;border:0;border-radius:0;}")
        for card in self.findChildren(QFrame, "card"):
            if isinstance(card, (ThumbnailPane, ImagePane)):
                card.update()
            else:
                card.setStyleSheet(f"#card{{background:{PALETTE['card']};border:0;border-radius:12px;}}")
        self.notification_bar.setStyleSheet(
            f"QStatusBar{{color:{PALETTE['warm']};background:{PALETTE['card']};"
            "border:0;border-radius:8px;}"
            "QStatusBar::item{border:0;}")
        self.image_status.setStyleSheet(
            f"QLabel#imageStatusLabel{{color:{PALETTE['muted']};background:transparent;}}"
            f"QToolTip{{color:{PALETTE['text']};background-color:{PALETTE['card']};"
            f"border:1px solid {PALETTE['edge']};padding:6px;}}")
        self.slider_style = (
            f"QSlider::groove:horizontal{{height:5px;background:{PALETTE['edge']};border-radius:2px;}}"
            f"QSlider::handle:horizontal{{background:{PALETTE['accent']};width:15px;margin:-5px 0;border-radius:7px;}}")
        self.scrollbar_style = (
            f"QScrollBar{{background:{PALETTE['surface']};border:0;margin:0;}}"
            "QScrollBar:vertical{width:12px;}QScrollBar:horizontal{height:12px;}"
            f"QScrollBar::handle{{background:{PALETTE['edge']};border-radius:6px;}}"
            "QScrollBar::handle:vertical{min-height:25px;}"
            "QScrollBar::handle:horizontal{min-width:25px;}"
            f"QScrollBar::add-page,QScrollBar::sub-page{{background:{PALETTE['surface']};}}"
            "QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0;border:0;background:none;}")
        for page in self.pages(): self.style_pane_controls(page)
        self.tabs.strip.setStyleSheet(f"#tabStrip{{background:{strip};border:0;}}")
        self.tabs.tabBar().setStyleSheet(f"""
            QTabBar{{background:transparent;}}
            QTabBar::tab{{background:transparent;color:{PALETTE['muted']};border:0;padding:0 12px;margin:0;}}
            QTabBar::tab:selected{{background:{PALETTE['card']};color:{PALETTE['text']};}}
            QTabBar::tab:!selected:hover{{background:{hover};}}
            QTabBar QToolButton{{background:{strip};color:{PALETTE['text']};border:0;border-radius:4px;}}
            QTabBar QToolButton:hover{{background:{hover};}}
            #tabCloseButton:hover{{background:{hover};}}
            #tabCloseButton{{background:transparent;border:0;border-radius:4px;}}
        """)

    def style_pane_controls(self, page):
        for slider in page.findChildren(QSlider): slider.setStyleSheet(self.slider_style)
        page.image.slider.setStyleSheet("QSlider{background:transparent;border:0;}" + self.slider_style)
        page.thumbs.slider.setStyleSheet("QSlider{background:transparent;border:0;}" + self.slider_style)
        for bar in page.findChildren(QScrollBar): bar.setStyleSheet(self.scrollbar_style)

    def add_page(self, layout_spec=None):
        page = FolderTab(self.t)
        if layout_spec is not None: page.apply_layout_spec(layout_spec)
        page.image.owner_page = page
        page.image.informationChanged.connect(self.update_image_status)
        page.thumbs.owner_page = page
        page.thumbs.show_modified = self.show_modified
        page.show_subfolders = self.show_subfolders and not self.compare_enabled
        page.thumbs.folderOpened.connect(lambda folder, tab=page: self.navigate_folder(tab, folder))
        page.notification.connect(lambda message, tab=page: self.show_notification(tab, message))
        page.attentionChanged.connect(self.update_tab_titles)
        self.tabs.addTab(page, self.t["empty_tab"])
        control = TabFolderControl(self.tabs.tabBar())
        control.page = page
        control.toggled.connect(lambda checked, tab=page: self.check_compare_page(tab, checked))
        self.tabs.tabBar().setTabButton(self.tabs.indexOf(page), QTabBar.ButtonPosition.LeftSide, control)
        page.image.interacted.connect(lambda tab=page: self.focus_compare_page(tab))
        page.image.comparisonCloseRequested.connect(lambda tab=page: self.remove_comparison_page(tab))
        page.image.operationApplied.connect(lambda action, value, tab=page: self.apply_comparison_tool(tab, action, value))
        for action, bar in (("scroll_x", page.image.scroll.horizontalScrollBar()),
                            ("scroll_y", page.image.scroll.verticalScrollBar())):
            bar.valueChanged.connect(lambda value, tab=page, operation=action:
                                     self.apply_comparison_tool(tab, operation, value))
        page.image.sync_button.clicked.connect(self.set_sync)
        page.sortChanged.connect(lambda tab=page: self.refresh_sort_buttons() if tab is self.current_tab() else None)
        page.layoutChanged.connect(lambda orientation, tab=page: self.comparison_layout_changed(tab))
        page.split.splitterMoved.connect(lambda _position, _index, tab=page: self.comparison_layout_changed(tab))
        button = self.tabs.tabBar().tabButton(self.tabs.indexOf(page), QTabBar.ButtonPosition.RightSide)
        button.setToolTip(shortcut_tooltip(self.t["close_tab"], QKeySequence.StandardKey.Close))
        button.setAccessibleName(self.t["close_tab"])
        self.style_pane_controls(page)
        return page

    def open_folder(self, folder, selected=None, *, state=None, restoring=False):
        folder = Path(folder) if is_network_path(folder) else Path(folder).resolve()
        if not restoring and not is_network_path(folder) and not folder.is_dir():
            self.notification_bar.showMessage(self.t["folder_missing"] + ": " + str(folder), 8000)
            return None
        page = next((tab for tab in self.pages() if tab.folder is None), None)
        if page is None:
            current = self.current_tab()
            layout_spec = (self._compare_layout if self.compare_enabled else current.layout_spec() if current is not None else None)
            if not self.compare_enabled and layout_spec is not None and not self._restoring_layout:
                self._pane_layout = layout_spec
            page = self.add_page(layout_spec if state is None else None)
        if not page.open_folder(folder, selected, state): return None
        if not restoring: self.tabs.setCurrentWidget(page)
        if page is self.current_tab(): page.set_active(True)
        self.refresh_sort_buttons()
        self.update_tab_titles()
        self.update_title()
        if self.compare_enabled and not getattr(self, "_batch_comparison_drop", False): self.sync_comparison()
        return page

    def navigate_folder(self, page, folder, *, returning=False):
        if self.compare_enabled or page is not self.current_tab(): return False
        folder = Path(folder)
        network = is_network_path(folder)
        if not network:
            try:
                if not folder.is_dir(): raise OSError()
                next(folder.iterdir(), None)
            except OSError:
                self.notification_bar.showMessage(self.t["folder_unavailable"].format(folder=folder), 8000)
                return False
        if (folder if network else folder.resolve()) == page.folder: return False
        if returning:
            state = page.folder_history[-1]
        else:
            state = page.snapshot() | {"folder": str(folder), "selected_file": "", "thumbnail_scroll": 0,
                                      "image_scroll_x": 0, "image_scroll_y": 0, "image_zoom": 1.0,
                                      "fit_to_pane": None, "rotation": 0, "fh": False, "fv": False}
        previous = page.snapshot()
        selected = Path(state["selected_file"]) if state["selected_file"] else None
        if not page.open_folder(folder, selected, state): return False
        if returning: page.folder_history.pop()
        else: page.folder_history.append(previous)
        if not page.files:
            page._initial_view = None
            page._pending_scroll = {key: state.get(key, 0) for key in ("thumbnail_scroll", "image_scroll_x", "image_scroll_y")}
            page.scroll_restore_timer.start()
        self.refresh_sort_buttons()
        self.refresh_folder_navigation()
        self.update_tab_titles()
        self.update_title()
        return True

    def folder_back(self):
        page = self.current_tab()
        if page and page.folder_history:
            self.navigate_folder(page, Path(page.folder_history[-1]["folder"]), returning=True)

    def folder_up(self):
        page = self.current_tab()
        if page and page.folder: self.navigate_folder(page, page.folder.parent)

    def set_show_subfolders(self, show):
        self.show_subfolders = bool(show)
        self.settings["show_subfolders"] = self.show_subfolders
        self.refresh_folder_navigation()

    def refresh_folder_navigation(self):
        page = self.current_tab()
        for button, key in ((self.folder_back_button, "folder_back"), (self.folder_up_button, "folder_up"),
                            (self.subfolders_button, "show_subfolders")):
            button.setToolTip(self.t[key])
            button.setAccessibleName(self.t[key])
            available = not self.compare_enabled and (button is self.subfolders_button or self.show_subfolders)
            button.setProperty("toolbar_available", available)
            button.setVisible(available)
        self.folder_back_button.setEnabled(bool(page and page.folder_history))
        self.folder_up_button.setEnabled(bool(page and page.folder and page.folder.parent != page.folder))
        self.subfolders_button.blockSignals(True)
        self.subfolders_button.setChecked(self.show_subfolders)
        self.subfolders_button.blockSignals(False)
        for tab in self.pages():
            tab.show_subfolders = self.show_subfolders and not self.compare_enabled
            tab.refresh_subfolders()
        if page is not None: page.thumbs.toolbar_overflow.update()
        self.toolbar_overflow.update()

    def choose(self):
        current = self.folder
        initial = current.parent if current and current.parent != current and (is_network_path(current) or current.parent.is_dir()) else current
        if not initial or not (is_network_path(initial) or Path(initial).is_dir()):
            # An empty start makes Windows open the slow "Home" view; use a local folder instead.
            initial = next((Path(p) for p in QStandardPaths.standardLocations(QStandardPaths.StandardLocation.PicturesLocation)
                            if Path(p).is_dir()), Path.home())
        folder = QFileDialog.getExistingDirectory(self, self.t["open"], str(initial))
        if folder: self.open_folder(Path(folder))

    def resolve_transfer_conflict(self, destination):
        """Ask what to do; transfer_files sets which choices make sense for this item."""
        replaceable = getattr(self, "_conflict_replaceable", True)
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setWindowTitle(self.t["file_conflict"].format(name=destination.name))
        dialog.setText(self.t["file_conflict"].format(name=destination.name))
        buttons = {choice: dialog.addButton(self.t[label], QMessageBox.ButtonRole.ActionRole)
                   for choice, label in (("replace", "replace_file"), ("keep_both", "keep_both"),
                                         ("skip", "skip_file"), ("cancel", "cancel_transfer"))
                   if choice != "replace" or replaceable}
        # Pressing Enter must not overwrite a file by accident.
        dialog.setDefaultButton(buttons["keep_both"])
        repeat = QCheckBox(self.t["apply_to_rest"], dialog)
        if getattr(self, "_conflicts_may_follow", False): dialog.setCheckBox(repeat)
        else: repeat.hide()
        dialog.exec()
        choice = next((choice for choice, button in buttons.items() if dialog.clickedButton() is button), "cancel")
        if repeat.isChecked(): self._repeat_conflict_choice = choice
        return choice

    def transfer_thumbnails_to_tab(self, mime, target, action):
        source = self.comparison_drag_source(mime)
        if source is None or source[1] is None or target not in self.pages() or target.folder is None:
            return False
        source_page, focused = source
        paths = [focused]
        if mime.hasFormat(THUMBNAIL_FILES_MIME):
            try:
                requested = json.loads(bytes(mime.data(THUMBNAIL_FILES_MIME)).decode("utf-8"))
                if isinstance(requested, list):
                    paths = [path for path in source_page.files if str(path) in requested]
            except (UnicodeDecodeError, ValueError): return False
        if not paths: return False
        move = action == Qt.DropAction.MoveAction
        done = self.transfer_files([path for path in paths if path.parent != target.folder], target.folder, move)
        if done is None: return False
        last_destination = done[-1][1] if done else None
        if last_destination is None and paths[-1].parent == target.folder: last_destination = paths[-1]
        if move: self.refresh_pages({source_page.folder})
        if last_destination is not None:
            target.refresh_folder()
            self.tabs.setCurrentWidget(target)
            target.thumbs.select(last_destination)
        return True

    def populate_tab_list(self):
        self.tab_list_menu.clear()
        current = self.current_tab()
        for index, page in enumerate(self.pages()):
            if not self.tabs.bar.isTabVisible(index): continue
            action = self.tab_list_menu.addAction(self.tabs.tabText(index).replace("&", "&&"))
            action.setCheckable(page is current)
            action.setChecked(page is current)
            action.setToolTip(self.tabs.tabToolTip(index))
            action.triggered.connect(lambda checked=False, page=page: self.select_listed_tab(page))

    def select_listed_tab(self, page):
        if self.tabs.indexOf(page) >= 0:
            self.tabs.setCurrentWidget(page)

    def show_tab_menu(self, position):
        bar = self.tabs.tabBar()
        page = self.tabs.widget(bar.tabAt(position))
        if page is None: return
        menu = QMenu(bar)
        action = menu.addAction(self.t["duplicate_tab"])
        action.setEnabled(page.folder is not None)
        action.triggered.connect(lambda: self.duplicate_page(page))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(bar.mapToGlobal(position))

    def duplicate_page(self, source, *, activate=True, add_to_compare=True, selected=None):
        if source not in self.pages() or source.folder is None: return None
        state = source.snapshot()
        state["_source_page"] = source
        state["_defer_thumbnails"] = not activate and not add_to_compare
        if selected is None: selected = Path(state["selected_file"]) if state["selected_file"] else None
        self._batch_comparison_drop = True
        try:
            page = self.open_folder(source.folder, selected, state=state, restoring=True)
        finally:
            self._batch_comparison_drop = False
        self.tabs.tabBar().moveTab(self.tabs.indexOf(page), self.tabs.indexOf(source) + 1)
        if add_to_compare and self.compare_enabled and source in self.checked_pages:
            self.checked_pages.add(page)
            self.comparison_order.append(page)
            if activate: self.focused_compare_page = page
            self.sync_comparison()
        if activate: self.tabs.setCurrentWidget(page)
        self.update_tab_titles()
        return page

    def tab_changed(self, index):
        page = self.tabs.widget(index) if index >= 0 else None
        previous = self._previous_tab
        if (not self.compare_enabled and not self._restoring_layout and previous is not None
                and previous is not page and previous in self.pages() and not previous.image.confirm_unsaved()):
            self.tabs.blockSignals(True)
            self.tabs.setCurrentWidget(previous)
            self.tabs.blockSignals(False)
            return
        self.tabs.bar.display_current_index = (
            self.tabs.indexOf(page.comparison_source_page)
            if page is not None and hasattr(page, "comparison_source_page") else None)
        self.tabs.bar.update()
        if self._previous_tab is not None and self._previous_tab is not page:
            self._previous_tab.set_active(False)
        self._previous_tab = page
        self.notification_bar.clearMessage()
        if page is not None:
            self.mount_tab_strip(page)
            page.set_active(True)
            if page.pending_notification:
                message = page.pending_notification
                page.pending_notification = ""
                self.notification_bar.showMessage(message, 8000)
        self.refresh_sort_buttons()
        self.update_tab_titles()
        self.update_title()
        if self.compare_enabled:
            if page in self.checked_pages: self.focused_compare_page = page
            self.sync_comparison()
        elif page is not None and not self._restoring_layout:
            if self._pane_layout is None:
                self._pane_layout = page.layout_spec()
            elif page.layout_spec() != self._pane_layout:
                self.tabs.setUpdatesEnabled(False)
                page.apply_layout_spec(self._pane_layout)
                page.apply_layout()
                QTimer.singleShot(0, self.tabs, lambda: self.tabs.setUpdatesEnabled(True))

    def close_tab(self, index=None):
        if index is None: index = self.tabs.currentIndex()
        if index < 0 or index >= self.tabs.count(): return
        page = self.tabs.widget(index)
        if not page.image.confirm_unsaved(): return
        if page.folder is not None and not hasattr(page, "comparison_source_page"):
            self.closed_tabs.append((index, page.snapshot()))
            self.closed_tabs = self.closed_tabs[-20:]
        self.checked_pages.discard(page)
        self._compare_original_layouts.pop(page, None)
        if page in self.comparison_order: self.comparison_order.remove(page)
        if self.compare_enabled:
            if len(self.comparison_order) < 2: self.set_compare(False)
            else: self.sync_comparison()
        if self.comparison_area.parentWidget() is page.image_slot:
            self.comparison_area.setParent(self.centralWidget())
            self.comparison_area.hide()
        page.shutdown()
        self.tabs.removeTab(index)
        page.deleteLater()
        if not self.tabs.count(): self.add_page()
        self.update_tab_titles()

    def switch_tab(self, offset):
        indices = [index for index in range(self.tabs.count()) if self.tabs.bar.isTabVisible(index)]
        if not indices: return
        current = self.tabs.currentIndex()
        position = indices.index(current) if current in indices else 0
        self.tabs.setCurrentIndex(indices[(position + offset) % len(indices)])

    def cycle_comparison_page(self, offset):
        if not self.compare_enabled: return
        pages = [page for page in self.comparison_order if page in self.checked_pages and page in self.pages()]
        if not pages: return
        current = self.focused_compare_page if self.focused_compare_page in pages else pages[0]
        self.focus_compare_page(pages[(pages.index(current) + offset) % len(pages)])

    def select_tab_number(self, number):
        indices = [index for index in range(self.tabs.count()) if self.tabs.bar.isTabVisible(index)]
        position = len(indices) - 1 if number == 9 else number - 1
        if 0 <= position < len(indices): self.tabs.setCurrentIndex(indices[position])

    def reopen_closed_tab(self):
        if not self.closed_tabs: return
        index, state = self.closed_tabs.pop()
        selected = Path(state["selected_file"]) if state["selected_file"] else None
        page = self.open_folder(Path(state["folder"]), selected, state=state, restoring=True)
        self.tabs.tabBar().moveTab(self.tabs.indexOf(page), min(index, self.tabs.count() - 1))
        self.tabs.setCurrentWidget(page)

    def update_title(self):
        page = self.current_tab()
        folder = page.folder if page is not None else None
        self.setWindowTitle(f"PicView v{__version__}" + (f" — {folder}" if folder else ""))
        self.update_image_status()

    def update_image_status(self):
        host = self.comparison_area if self.compare_enabled else (
            self.current_tab().image if self.current_tab() is not None else None)
        if host is not None and self.notification_bar.parentWidget() is not host:
            host.layout().addWidget(self.notification_bar)
            self.notification_bar.show()
            # A single pane keeps an 8px bottom margin below the bar; center
            # the text across bar + margin so it sits mid-way to the pane edge.
            self.image_status.bottom_margin = host.layout().contentsMargins().bottom() if isinstance(host, ImagePane) else 0
        page = self.navigation_page()
        pane = page.image if page is not None else None
        path = pane.path if pane is not None else None
        panel = pane.zoom_panel if pane is not None else None
        if self.status_zoom_panel is not panel:
            if self.status_zoom_panel is not None:
                self.notification_bar.removeEventFilter(self.status_zoom_panel)
                self.notification_bar.removeWidget(self.status_zoom_panel)
                self.status_zoom_panel.hide()
                self.status_zoom_panel.setParent(self.status_zoom_panel.pane)
            self.status_zoom_panel = panel
            if panel is not None:
                self.notification_bar.addPermanentWidget(panel)
                self.notification_bar.installEventFilter(panel)
        if panel is not None:
            panel.setVisible(path is not None)
        if path is None:
            self.image_status.set_details("", "")
            return
        parts = [path.name + (" *" if pane.is_modified else "")]
        if pane.frames:
            width, height = pane.frames[0][0].size
            parts.append(f"{width} × {height} px")
        parts.append(path.suffix.lstrip(".").upper())
        version = page._image_versions.get(path)
        try:
            if version is None and is_network_path(path): raise OSError("Metadata is not available yet")
            size = version[0] if version is not None else path.stat().st_size
            amount = float(size)
            unit = "B"
            for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
                if amount < 1024 or unit == "TiB": break
                amount /= 1024
            parts.append(f"{size:,} B" if unit == "B" else f"{amount:.1f} {unit}")
        except OSError:
            pass
        if path in page.files: parts.append(f"{page.files.index(path) + 1} / {len(page.files)}")
        details = "  |  ".join(parts)
        self.image_status.set_details(details, f"{path}\n{details}")

    def update_tab_titles(self):
        pages = self.pages()
        visible_pages = [page for index, page in enumerate(pages) if self.tabs.bar.isTabVisible(index)]
        names = [(page.folder.name or str(page.folder)) if page.folder else self.t["empty_tab"] for page in visible_pages]
        for index, page in enumerate(pages):
            name = (page.folder.name or str(page.folder)) if page.folder else self.t["empty_tab"]
            if page.folder and len({item.folder for item, title in zip(visible_pages, names) if title.casefold() == name.casefold()}) > 1:
                name += " — " + str(page.folder.parent)
            if page.folder and sum(item.folder == page.folder for item in visible_pages) > 1:
                name += f" ({sum(item.folder == page.folder for item in pages[:index + 1] if item in visible_pages)})"
            if page.pending_notification: name = "● " + name
            self.tabs.setTabText(index, name)
            control = self.tabs.bar.tabButton(index, QTabBar.ButtonPosition.LeftSide)
            if control is not None:
                control.comparing = False
                control.blockSignals(True)
                control.setChecked(False)
                control.blockSignals(False)
                control.setVisible(page.folder is not None)
                control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                control.setToolTip(self.t["compare_folder"])
                control.setAccessibleName(control.toolTip())
                control.update()
            self.tabs.setTabToolTip(index, str(page.folder) if page.folder else self.t["empty"])
        self.toolbar_overflow.timer.start(0)
        self.update_image_status()

    def tabs_reordered(self, *_):
        self.update_tab_titles()
        if self.compare_enabled: self.sync_comparison()

    def focus_compare_page(self, page):
        if page in self.checked_pages:
            self.focused_compare_page = page
            page.image.scroll.setFocus(Qt.FocusReason.OtherFocusReason)
            if self.current_tab() is not page:
                # Move the shared area while the destination tab is still hidden.
                # Otherwise its empty image slot briefly lets thumbnails fill the page.
                self.show_compare_page(page)
            else:
                self.comparison_area.select_toolbar(page.image)
                self.update_image_status()

    def show_compare_page(self, page):
        if not (self.compare_enabled and self.focused_compare_page is page and page in self.pages()):
            return
        # Reparenting the shared area and mounting the tab strip can trigger
        # several splitter layouts. Keep the previous frame on screen until
        # the destination has completed its layout.
        self.tabs.setUpdatesEnabled(False)
        try:
            self.rehost_comparison(page)
            self.tabs.setCurrentWidget(page)
            if page._layout_pending: page.apply_layout()
            page.layout().activate()
            self.comparison_area.layout().activate()
            self.comparison_area.header_layout.activate()
            page.image.scroll.setFocus(Qt.FocusReason.OtherFocusReason)
        finally:
            # Finish the layout before exposing the destination. A queued
            # re-enable can expose a frame with an empty/moving toolbar.
            self.tabs.setUpdatesEnabled(True)

    def rehost_comparison(self, host):
        area = self.comparison_area
        self.prepare_comparison_host(host)
        if area.parentWidget() is not host.image_slot:
            if host not in area.pages: host.image.hide()
            host.image_slot.layout().addWidget(area)
            area.show()
        area.set_layout_orientation(self._compare_layout[0])

    def prepare_comparison_host(self, host):
        if host not in self._compare_original_layouts:
            self._compare_original_layouts[host] = host.layout_spec()
        if self._compare_layout is not None and host.layout_spec() != self._compare_layout:
            host.apply_layout_spec(self._compare_layout)

    def comparison_layout_changed(self, page):
        if page is not self.current_tab(): return
        if self.compare_enabled:
            self._compare_layout = page.layout_spec()
            self.comparison_area.set_layout_orientation(self._compare_layout[0])
        elif not self._restoring_layout:
            self._pane_layout = page.layout_spec()

    def set_compare(self, enabled):
        if enabled and not self.compare_enabled:
            host = self.current_tab()
            self._compare_layout = host.layout_spec() if host is not None else None
            self._compare_original_layouts = {page: page.layout_spec() for page in self.pages()}
        elif not enabled and self.compare_full_window is not None:
            self.compare_full_window.close()
        last_page = next((page for page in reversed(self.comparison_order) if page in self.pages()), None) if not enabled else None
        last_image = last_page.thumbs.selected_path if last_page is not None else None
        if last_page is not None:
            last_page = getattr(last_page, "comparison_source_page", last_page)
        layout_at_exit = self._compare_layout if not enabled else None
        self.compare_enabled = enabled
        for shortcut in getattr(self, "compare_tab_shortcuts", []): shortcut.setEnabled(enabled)
        self.comparison_order = [self.current_tab()] if enabled and self.current_tab() and self.current_tab().folder else []
        self.checked_pages = set(self.comparison_order)
        self.focused_compare_page = None
        if not enabled: self.set_sync(False)
        self.sync_comparison()
        if not enabled:
            if last_page is not None:
                if last_image in last_page.files and last_page.thumbs.selected_path != last_image:
                    last_page.thumbs.select(last_image)
                self.tabs.setCurrentWidget(last_page)
            for page in [item for item in self.pages() if hasattr(item, "comparison_source_page")]:
                index = self.tabs.indexOf(page)
                self.tabs.removeTab(index)
                page.hide()
                QTimer.singleShot(50, self, lambda page=page: (page.shutdown(), page.deleteLater()))
            target = last_page or self.current_tab()
            if layout_at_exit is not None:
                self._pane_layout = layout_at_exit
                for page in self.pages(): page.apply_layout_spec(layout_at_exit)
            if target is not None:
                if last_image is not None and last_image in target.files and target.thumbs.selected_path != last_image:
                    target.thumbs.select(last_image)
                self.tabs.setCurrentWidget(target)
            self._compare_original_layouts.clear()
            self._compare_layout = None
        self.refresh_folder_navigation()
        self.update_tab_titles()

    def check_compare_page(self, page, checked):
        if not self.compare_enabled: return
        if checked:
            self.checked_pages.add(page)
            if page not in self.comparison_order: self.comparison_order.append(page)
        else:
            self.checked_pages.discard(page)
            if page in self.comparison_order: self.comparison_order.remove(page)
        self.sync_comparison()

    def comparison_drag_source(self, mime):
        if not mime.hasFormat(COMPARISON_TAB_MIME): return None
        try: identifier = int(bytes(mime.data(COMPARISON_TAB_MIME)).decode("ascii"))
        except (ValueError, UnicodeDecodeError): return None
        page = next((item for item in self.pages() if id(item) == identifier and item.folder), None)
        if page is None: return None
        selected = None
        if mime.hasFormat(COMPARISON_IMAGE_MIME):
            try: selected = Path(bytes(mime.data(COMPARISON_IMAGE_MIME)).decode("utf-8"))
            except UnicodeDecodeError: return None
            if selected not in page.files: return None
        return page, selected

    def can_add_comparison(self, target_image):
        target = getattr(target_image, "owner_page", None)
        if target not in self.pages() or target.folder is None: return False
        if self.compare_enabled and target not in self.checked_pages: return False
        count = len(self.comparison_order) if self.compare_enabled else 1
        host = self.current_tab() if self.compare_enabled else target
        if host is None: return False
        available = self.comparison_area.split.size() if self.compare_enabled else host.image_slot.size()
        side_by_side = host.split.orientation() == Qt.Orientation.Vertical
        span = available.width() if side_by_side else available.height() - (0 if self.compare_enabled else 42)
        minimum = 150 if side_by_side else 120
        return span >= minimum * (count + 1)

    def add_comparison_drop(self, target_image, mime):
        source = self.comparison_drag_source(mime)
        if source is None: return False
        page, selected = source
        if selected is not None and mime.hasFormat(THUMBNAIL_FILES_MIME):
            try:
                requested = json.loads(bytes(mime.data(THUMBNAIL_FILES_MIME)).decode("utf-8"))
            except (UnicodeDecodeError, ValueError): return False
            if not isinstance(requested, list): return False
            paths = [path for path in page.files if str(path) in requested]
            if len(paths) > 1:
                return self.add_multiple_comparison_drop(target_image, page, paths)
        if not self.can_add_comparison(target_image):
            self.notification_bar.showMessage(self.t["compare_too_small"], 5000)
            return False
        if not self.compare_enabled:
            self.set_compare(True)
            target = target_image.owner_page
            if target not in self.checked_pages:
                self.checked_pages = {target}
                self.comparison_order = [target]
        if page in self.checked_pages:
            page = self.duplicate_page(page, activate=False, add_to_compare=False, selected=selected)
            if selected is not None and page is not None:
                page.comparison_source_page = getattr(source[0], "comparison_source_page", source[0])
                self.tabs.bar.setTabVisible(self.tabs.indexOf(page), False)
        elif selected is not None:
            page.thumbs.select(selected)
        self.checked_pages.add(page)
        self.comparison_order.append(page)
        self.focused_compare_page = target_image.owner_page
        self.sync_comparison()
        self.update_tab_titles()
        return True

    def queue_comparison_drop(self, target_image, payload):
        source = self.comparison_drag_source(payload)
        if source is None: return
        page, selected = source
        paths = [selected or page.thumbs.selected_path]
        if payload.hasFormat(THUMBNAIL_FILES_MIME):
            try: paths = [Path(path) for path in json.loads(bytes(payload.data(THUMBNAIL_FILES_MIME)).decode())]
            except (ValueError, UnicodeDecodeError, TypeError): return
        paths = [path for path in paths if path is not None and path in page.files]
        progress = ComparisonLoadingOverlay(self.centralWidget(), self.t["compare_loading"])
        progress.setGeometry(QRect(target_image.mapTo(self.centralWidget(), QPoint()), target_image.size()))
        progress.show()
        progress.raise_()

        def decode():
            result = {}
            for path in paths:
                if path.suffix.lower() == ".svg": continue
                try: result[path] = ImagePane.read_frames(path)
                except Exception: pass  # The normal image loader supplies the error view.
            return result

        future = DROP_DECODER.submit(decode)
        poll = QTimer(progress)
        poll.setInterval(16)

        def complete():
            global LOADING_OVERLAY
            if not future.done(): return
            poll.stop()
            decoded = future.result()
            try:
                LOADING_OVERLAY = progress
                DROP_FRAMES.update(decoded)
                if target_image.owner_page in self.pages():
                    self.add_comparison_drop(target_image, payload)
            finally:
                LOADING_OVERLAY = None
                for path in decoded: DROP_FRAMES.pop(path, None)
                progress.close()
                progress.deleteLater()

        poll.timeout.connect(complete)
        poll.start()

    def add_multiple_comparison_drop(self, target_image, source, paths):
        if not self.can_add_comparison(target_image):
            self.notification_bar.showMessage(self.t["compare_too_small"], 5000)
            return False
        target = target_image.owner_page
        if not self.compare_enabled:
            self.set_compare(True)
            if target not in self.checked_pages:
                self.checked_pages = {target}
                self.comparison_order = [target]
        added = False
        existing = {page.thumbs.selected_path for page in self.comparison_order}
        for path in paths:
            loading_checkpoint()
            if path in existing: continue
            if not self.can_add_comparison(target_image):
                self.notification_bar.showMessage(self.t["compare_too_small"], 5000)
                break
            # Each image needs its own navigation and transform state, but these
            # temporary pages must not appear as folder tabs.
            page = self.duplicate_page(source, activate=False, add_to_compare=False, selected=path)
            if page is None: break
            page.comparison_source_page = getattr(source, "comparison_source_page", source)
            self.tabs.bar.setTabVisible(self.tabs.indexOf(page), False)
            self.checked_pages.add(page)
            self.comparison_order.append(page)
            existing.add(path)
            added = True
        if added:
            self.focused_compare_page = target
            self.sync_comparison()
            self.update_tab_titles()
        return added

    def remove_comparison_page(self, page):
        if page not in self.checked_pages: return
        self.checked_pages.discard(page)
        self.comparison_order.remove(page)
        if len(self.comparison_order) < 2:
            self.set_compare(False)
        else:
            if self.focused_compare_page not in self.checked_pages:
                self.focused_compare_page = self.comparison_order[0]
            remaining_focus = self.focused_compare_page
            area = self.comparison_area
            area.setUpdatesEnabled(False)
            try:
                if area.toolbar_image is page.image: area.release_toolbar()
                page.image_slot.layout().addWidget(page.image)
                page.image.hide()
                page.image.set_comparison_mode(None)
                page.set_comparison_visible(False)
                area.pages = self.comparison_order.copy()
                area.select_toolbar(self.focused_compare_page.image)
                area.equalize()
            finally:
                area.setUpdatesEnabled(True)
        if hasattr(page, "comparison_source_page") and page in self.pages():
            if self.compare_enabled and self.current_tab() is page:
                self.show_compare_page(remaining_focus)
            index = self.tabs.indexOf(page)
            self.tabs.removeTab(index)
            page.hide()
            QTimer.singleShot(50, self, lambda page=page: (page.shutdown(), page.deleteLater()))
        if self.compare_enabled:
            self.focus_compare_page(remaining_focus)

    def reorder_comparison_page(self, source, target, after=False):
        if not self.compare_enabled or source not in self.comparison_order or target not in self.comparison_order:
            return False
        if source is target:
            return False
        order = self.comparison_order.copy()
        order.remove(source)
        index = order.index(target) + bool(after)
        order.insert(index, source)
        if order == self.comparison_order:
            self.restore_comparison_order()
            return False
        self.comparison_order = order
        area = self.comparison_area
        area.setUpdatesEnabled(False)
        try:
            for index, page in enumerate(order):
                if area.split.widget(index) is not page.image:
                    area.split.insertWidget(index, page.image)
            area.pages = order.copy()
            area.equalize()
        finally:
            area.setUpdatesEnabled(True)
        return True

    def preview_comparison_reorder(self, source, target, after=False):
        if source is target or source not in self.comparison_order or target not in self.comparison_order:
            return
        split = self.comparison_area.split
        order = [split.widget(index) for index in range(split.count())]
        if source.image not in order or target.image not in order: return
        order.remove(source.image)
        order.insert(order.index(target.image) + bool(after), source.image)
        for index, image in enumerate(order):
            split.insertWidget(index, image)
        self.comparison_area.equalize()

    def restore_comparison_order(self):
        split = self.comparison_area.split
        if not self.compare_enabled or split.count() != len(self.comparison_order): return
        for index, page in enumerate(self.comparison_order):
            split.insertWidget(index, page.image)
        self.comparison_area.equalize()

    def set_sync(self, enabled):
        was_enabled = self.sync_enabled
        self.sync_enabled = bool(enabled) and self.compare_enabled and len(self.comparison_order) > 1
        for page in self.pages():
            button = page.image.sync_button
            button.blockSignals(True)
            button.setChecked(self.sync_enabled and page in self.checked_pages)
            button.blockSignals(False)
            button.refresh_icon()
        if self.sync_enabled and not was_enabled:
            if self.compare_full_window is not None:
                toolbar = self.compare_full_window.image_toolbar
                image = toolbar.page.image
                scale = image.fullscreen_zoom if image.fullscreen_zoom is not None else image.fullscreen_display_scale
                toolbar.set_zoom(max(1, round(scale * 1000)))
            else:
                source = self.navigation_page()
                if source is not None:
                    image = source.image
                    ticks = max(1, round(image.display_scale * 1000))
                    image.slider.setMaximum(max(4000, ticks))
                    if image.slider.value() == ticks: image.set_zoom_percent(ticks)
                    else: image.slider.setValue(ticks)
        if self.compare_full_window is not None:
            self.compare_full_window.image_toolbar.refresh()

    def apply_comparison_tool(self, source, action, value):
        if self._syncing_tools or not self.compare_enabled or source not in self.checked_pages: return
        if action != "background" and not self.sync_enabled: return
        self._syncing_tools = True
        try:
            for page in self.comparison_order:
                if page is source: continue
                image = page.image
                if action in ("rotate", "mirror_h", "mirror_v", "undo", "redo"):
                    getattr(image, action)()
                elif action == "zoom":
                    if self.compare_full_window is not None:
                        image.fullscreen_zoom = source.image.fullscreen_zoom
                    image.slider.setMaximum(max(4000, value))
                    if image.slider.value() == value: image.set_zoom_percent(value)
                    else: image.slider.setValue(value)
                elif action == "fit":
                    if self.compare_full_window is not None:
                        image.fullscreen_zoom = source.image.fullscreen_zoom
                    image.fit_b.setChecked(value)
                elif action == "background":
                    image.set_background(value)
                elif action in ("scroll_x", "scroll_y"):
                    horizontal = action == "scroll_x"
                    source_bar = (source.image.scroll.horizontalScrollBar() if horizontal
                                  else source.image.scroll.verticalScrollBar())
                    target_bar = (image.scroll.horizontalScrollBar() if horizontal
                                  else image.scroll.verticalScrollBar())
                    source_span = source_bar.maximum() - source_bar.minimum()
                    if source_span > 0:
                        fraction = (value - source_bar.minimum()) / source_span
                        target_span = target_bar.maximum() - target_bar.minimum()
                        target_bar.setValue(round(target_bar.minimum() + fraction * target_span))
        finally:
            self._syncing_tools = False

    def sync_comparison(self):
        area = self.comparison_area
        pages = self.pages()
        if self.compare_enabled:
            for page in pages:
                if page not in self._compare_original_layouts:
                    self._compare_original_layouts[page] = page.layout_spec()
        chosen = [page for page in self.comparison_order if page in pages] if self.compare_enabled else []
        if self.compare_full_window is not None and self.compare_full_window.pages != chosen:
            self.compare_full_window.close()
        host = self.current_tab()
        if (self.compare_enabled and host is not None and area.pages == chosen
                and any(area.parentWidget() is page.image_slot for page in pages)):
            self.rehost_comparison(host)
            area.select_toolbar(self.image_target())
            return
        area.release_toolbar()
        # Return panes to their owners before moving the shared comparison area.
        area.hide()
        area.setParent(self.centralWidget())
        for page in pages:
            if page.image.parentWidget() is not page.image_slot:
                page.image_slot.layout().addWidget(page.image)
            page.image.show()
            visible = page in chosen
            page.image.set_comparison_mode((page.folder.name or str(page.folder)) if visible else None)
            page.image.sync_button.setEnabled(visible and len(chosen) > 1)
            page.image.sync_button.setChecked(visible and len(chosen) > 1 and self.sync_enabled)
            if page.comparison_visible != visible: page.set_comparison_visible(visible)
        area.pages = chosen
        if self.compare_enabled and self.current_tab() is not None:
            host = self.current_tab()
            self.prepare_comparison_host(host)
            host.image.hide()
            host.image_slot.layout().addWidget(area)
            area.set_layout_orientation(self._compare_layout[0])
            for page in chosen:
                area.split.addWidget(page.image)
                page.image.show()
            for index in range(1, area.split.count()): area.split.handle(index).setEnabled(False)
            area.empty.setText(self.t["compare_empty"])
            area.empty.setVisible(not chosen)
            area.split.setVisible(bool(chosen))
            if self.focused_compare_page not in chosen:
                self.focused_compare_page = host if host in chosen else (chosen[0] if chosen else None)
            area.select_toolbar(self.image_target())
            area.show()
            area.equalize()
            QTimer.singleShot(0, area, area.equalize)

    def image_target(self):
        page = self.navigation_page()
        return page.image if page is not None else None

    def navigation_page(self):
        if self.compare_enabled:
            if self.focused_compare_page in self.checked_pages:
                return self.focused_compare_page
            return next((page for page in self.comparison_order if page in self.checked_pages), None)
        return self.current_tab()

    def navigation_action(self, action, *args):
        page = self.navigation_page()
        if page is not None: getattr(page, action)(*args)

    def image_action(self, action, *args):
        active = QApplication.activeWindow()
        if action == "show_background_menu" and isinstance(active, (SingleImageFullscreen, ComparisonFullscreen)):
            active.image_toolbar.show_background_menu()
            return
        if action == "toggle_fit" and isinstance(active, (SingleImageFullscreen, ComparisonFullscreen)):
            active.image_toolbar.fit_button.click()
            return
        image = self.image_target()
        if image is not None: getattr(image, action)(*args)

    def track_input_focus(self, old, current):
        widget = current
        target = None
        while widget is not None:
            if isinstance(widget, (ThumbnailPane, ImagePane)):
                target = widget
                break
            if hasattr(self, "comparison_area") and widget is self.comparison_area.header:
                target = self.comparison_area.toolbar_image
                break
            widget = widget.parentWidget()
        if target is None: return
        self.input_pane = "thumb" if isinstance(target, ThumbnailPane) else "image"
        for page in self.pages():
            for pane in (page.thumbs, page.image):
                pane.setProperty("inputFocused", pane is target)
                pane.update()
        self.comparison_area.setProperty("inputFocused", isinstance(target, ImagePane))
        self.comparison_area.update()

    def zoom_focused(self, direction):
        active = QApplication.activeWindow()
        if isinstance(active, (SingleImageFullscreen, ComparisonFullscreen)):
            toolbar = active.image_toolbar
            toolbar.set_zoom(1000 if direction == 0 else toolbar.zoom_slider.value() + direction * 100)
        elif self.input_pane == "thumb":
            pane = self.current_tab().thumbs
            pane.slider.setValue(THUMBNAIL_BASE_SIZE if direction == 0 else pane.slider.value() + direction * 10)
        elif direction == 0:
            self.image_action("reset_zoom")
        else:
            self.image_action("adjust_zoom", direction * 10)

    def open_comparison_fullscreen(self):
        if self.compare_full_window is not None:
            self.compare_full_window.close()
            return
        if not self.compare_enabled or not self.comparison_area.pages: return
        full = ComparisonFullscreen(self, self.comparison_area.pages)
        self.compare_full_window = full
        for shortcut in self.compare_tab_shortcuts: shortcut.setEnabled(False)
        full.showFullScreen()
        QTimer.singleShot(0, full, full.refresh_all)

    def advance_or_check(self):
        self.navigation_action("select_relative", 1)

    def show_notification(self, page, message):
        if page is self.current_tab(): self.notification_bar.showMessage(message, 8000)

    def setup_shortcuts(self):
        file_bindings = self.file_shortcut_bindings()
        # Holding a key must not delete or paste one item after another.
        single_press = {id(action) for _, action in file_bindings}
        bindings = [(QKeySequence.StandardKey.Open, self.choose), (QKeySequence.StandardKey.AddTab, self.choose),
                    (QKeySequence.StandardKey.Undo, lambda: self.image_action("undo")),
                    (QKeySequence.StandardKey.Redo, lambda: self.image_action("redo")),
                    (QKeySequence.StandardKey.Save, lambda: self.image_action("save_image")),
                    (QKeySequence.StandardKey.SaveAs, lambda: self.image_action("save_image_as")),
                    (QKeySequence.StandardKey.Close, lambda: self.close_tab()),
                    (QKeySequence.StandardKey.NextChild, lambda: self.switch_tab(1)),
                    (QKeySequence.StandardKey.PreviousChild, lambda: self.switch_tab(-1)),
                    (QKeySequence.StandardKey.Copy, lambda: self.navigation_action("copy_selected_file")),
                    *file_bindings,
                    ("Left", lambda: self.navigation_action("select_relative", -1)), ("Right", lambda: self.navigation_action("select_relative", 1)),
                    ("Up", lambda: self.navigation_action("select_row", -1)), ("Down", lambda: self.navigation_action("select_row", 1)),
                    ("Home", lambda: self.navigation_action("select_boundary", False)), ("End", lambda: self.navigation_action("select_boundary", True)),
                    ("PgUp", lambda: self.navigation_action("select_relative", -1)), ("PgDown", lambda: self.navigation_action("select_relative", 1)),
                    ("Space", self.advance_or_check), ("Backspace", lambda: self.navigation_action("select_relative", -1)),
                    ("Ctrl+0", lambda: self.image_action("toggle_fit")),
                    ("Alt+R", lambda: self.image_action("rotate")),
                    ("Alt+C", lambda: self.image_action("toggle_crop")),
                    ("Alt+J", lambda: self.image_action("toggle_splice")),
                    ("Alt+B", lambda: self.image_action("show_background_menu")),
                    ("Alt+M", lambda: self.image_action("toggle_mosaic")),
                    ("Alt+V", lambda: self.image_action("mirror_v")), ("Alt+H", lambda: self.image_action("mirror_h")),
                    ("+", lambda: self.zoom_focused(1)), ("=", lambda: self.zoom_focused(1)),
                    ("-", lambda: self.zoom_focused(-1)), ("Ctrl+Alt+0", lambda: self.zoom_focused(0)), ("F11", lambda: self.image_action("open_full"))]
        modifier = "Meta" if sys.platform == "darwin" else "Ctrl"
        bindings += [(f"{modifier}+{key}", lambda direction=direction: self.zoom_focused(direction))
                     for key, direction in (("+", 1), ("=", 1), ("-", -1))]
        bindings += [("Ctrl+PgDown", lambda: self.switch_tab(1)),
                     ("Ctrl+PgUp", lambda: self.switch_tab(-1)),
                     ("Ctrl+Tab", lambda: self.switch_tab(1)),
                     ("Ctrl+Shift+Tab", lambda: self.switch_tab(-1)),
                     (f"{modifier}+W", lambda: self.close_tab()),
                     (f"{modifier}+Shift+T", self.reopen_closed_tab)]
        bindings += [(f"{modifier}+{number}", lambda number=number: self.select_tab_number(number))
                     for number in range(1, 10)]
        self.shortcuts = []
        registered = set()
        for keys, action in bindings:
            sequences = QKeySequence.keyBindings(keys) if isinstance(keys, QKeySequence.StandardKey) else [QKeySequence(keys)]
            for sequence in sequences:
                if sequence.toString() in registered: continue
                registered.add(sequence.toString())
                shortcut = QShortcut(sequence, self)
                shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
                shortcut.activated.connect(action)
                if id(action) in single_press: shortcut.setAutoRepeat(False)
                self.shortcuts.append(shortcut)
        self.compare_tab_shortcuts = []
        for keys, offset in (("Tab", 1), ("Shift+Tab", -1), ("Backtab", -1)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            shortcut.setEnabled(False)
            shortcut.activated.connect(lambda step=offset: self.cycle_comparison_page(step))
            self.compare_tab_shortcuts.append(shortcut)

    def set_orientation(self, orientation):
        self.current_tab().set_orientation(orientation)

    def toggle_sort_mode(self):
        page = self.current_tab()
        if page is not None and page.folder is not None:
            page.set_sort("modified" if page.thumbs.sort_mode == "natural" else "natural",
                          page.thumbs.sort_descending)

    def toggle_sort_direction(self):
        page = self.current_tab()
        if page is not None and page.folder is not None:
            page.set_sort(page.thumbs.sort_mode, not page.thumbs.sort_descending)

    def refresh_sort_buttons(self):
        self.refresh_folder_navigation()
        page = self.current_tab()
        available = page is not None and page.folder is not None
        mode = page.thumbs.sort_mode if page is not None else "natural"
        descending = page.thumbs.sort_descending if page is not None else False
        for button, active, kind, tip in (
            (self.sort_button, mode == "modified", "sort-date" if mode == "modified" else "sort-name",
             f"{self.t['sort_method']}: {self.t['sort_modified' if mode == 'modified' else 'sort_natural']}"),
            (self.direction_button, descending, "sort-descending" if descending else "sort-ascending",
             f"{self.t['sort_direction']}: {self.t['sort_descending' if descending else 'sort_ascending']}")):
            button.blockSignals(True)
            button.setChecked(active)
            button.blockSignals(False)
            button.setEnabled(available)
            button.set_kind(kind, tip)
            button.setAccessibleName(tip)

    def rebuild_ui(self, *, palette_changed=True):
        if self.chrome is not None: self.chrome.refresh_labels()
        if self.about_action is not None: self.about_action.setText(self.t["about"])
        self.refresh_sort_buttons()
        self.refresh_shell_integration_button()
        self.modified_button.setToolTip(self.t["show_modified"])
        self.modified_button.setAccessibleName(self.t["show_modified"])
        self.settings_button.set_kind("more", self.t["more_tools"])
        self.settings_button.setAccessibleName(self.t["more_tools"])
        if palette_changed: self.modified_button.refresh_icon()
        self.open_button.setToolTip(shortcut_tooltip(self.t["open"], QKeySequence.StandardKey.Open))
        self.comparison_area.empty.setText(self.t["compare_empty"])
        self.language_button.set_kind(LANGUAGE_ICONS[self.language_mode], self.t[f"lang_{self.language_mode}"])
        self.language_button.setAccessibleName(self.language_button.toolTip())
        self.theme_button.set_kind(f"theme-{self.theme_mode}", self.t[f"theme_{self.theme_mode}"])
        self.tab_list_button.set_kind("tab-list", self.t["tab_list"])
        self.tab_list_button.setAccessibleName(self.t["tab_list"])
        if palette_changed: self.apply_styles()
        for page in self.pages():
            if page.active or page.comparison_visible:
                page.restyle(self.t, palette_changed=palette_changed)
            else:
                page.t = page.thumbs.labels = page.image.labels = self.t
                page._pending_restyle = palette_changed or page._pending_restyle is True
        if self.compare_enabled:
            if palette_changed:
                for button in self.comparison_area.header.findChildren(IconButton): button.refresh_icon()
            self.comparison_area.select_toolbar(self.image_target())
        for index in range(self.tabs.count()):
            button = self.tabs.tabBar().tabButton(index, QTabBar.ButtonPosition.RightSide)
            button.setToolTip(shortcut_tooltip(self.t["close_tab"], QKeySequence.StandardKey.Close))
            button.setAccessibleName(self.t["close_tab"])
            button.update()
        if palette_changed:
            for button in (self.open_button, self.integration_button): button.refresh_icon()
        self.update_tab_titles()
        self.refresh_system_menu()

    def restore(self):
        states = self.settings.get("tabs", [])
        if not states:
            legacy = normalize_tab_state(self.settings)
            states = [legacy] if legacy else []
        for state in states:
            selected = Path(state["selected_file"]) if state["selected_file"] else None
            self.open_folder(Path(state["folder"]), selected, state=state, restoring=True)
        if not self.tabs.count(): self.add_page()
        self.tabs.setCurrentIndex(min(self.settings.get("active_tab", 0), self.tabs.count() - 1))
        self.current_tab().set_active(True)
        self._pane_layout = self.current_tab().layout_spec()
        for page in self.pages():
            if page is not self.current_tab(): page.apply_layout_spec(self._pane_layout)
        self._restoring_layout = False
        self.update_title()

    def dragEnterEvent(self, event):
        if event.source() is self:
            event.ignore()
            return
        if event.mimeData().hasUrls(): event.acceptProposedAction()

    def dropEvent(self, event):
        if event.source() is self:
            event.ignore()
            return
        for url in event.mimeData().urls():
            if not url.isLocalFile(): continue
            path = Path(url.toLocalFile())
            if is_network_path(path):
                if path.suffix.lower() in IMAGE_SUFFIXES: self.open_folder(path.parent, path)
                else: self.open_folder(path)
            elif path.is_dir(): self.open_folder(path)
            elif path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES: self.open_folder(path.parent, path)

    def closeEvent(self, event):
        for page in self.pages():
            if not page.image.confirm_unsaved():
                event.ignore()
                return
        self._closing = True
        if self.compare_enabled: self.set_compare(False)
        pages = self.pages()
        states = [page.snapshot() for page in pages if page.folder is not None]
        current = self.current_tab()
        active = sum(page.folder is not None for page in pages[:self.tabs.currentIndex()]) if current and current.folder else 0
        values = current.snapshot() if current is not None else {}
        values.update(tabs=states, active_tab=active, language=self.language_mode, theme=self.theme_mode,
                      show_modified=self.show_modified, show_subfolders=self.show_subfolders, maximized_pane="")
        save_settings(values)
        for page in pages: page.shutdown()
        event.accept()

    def set_show_modified(self, show):
        self.show_modified = bool(show)
        self.settings["show_modified"] = self.show_modified
        if self.modified_button.isChecked() != self.show_modified:
            self.modified_button.setChecked(self.show_modified)
            return
        for page in self.pages(): page.thumbs.set_show_modified(self.show_modified)

    def toggle_theme(self):
        modes=("system","light","dark")
        self.theme_mode=modes[(modes.index(self.theme_mode)+1)%len(modes)]
        self.settings["theme"]=self.theme_mode
        app=QApplication.instance()
        self._applying_theme=True
        try: app.setPalette(themed_palette(self.system_palette,self.theme_mode))
        finally: self._applying_theme=False
        use_system_palette(app)
        self.rebuild_ui()

    def refresh_system_theme(self, _palette=None) -> None:
        if self._applying_theme or self.theme_mode != "system": return
        self.system_palette=QPalette(QApplication.instance().palette())
        use_system_palette(QApplication.instance())
        self.rebuild_ui()

    def toggle_lang(self):
        self.language_mode = LANGUAGE_MODES[(LANGUAGE_MODES.index(self.language_mode) + 1) % len(LANGUAGE_MODES)]
        self.settings["language"] = self.language_mode
        self.lang = resolve_language(self.language_mode)
        self.t = TEXT[self.lang]
        self.rebuild_ui(palette_changed=False)


    @property
    def folder(self):
        return self.current_tab().folder

    @property
    def files(self):
        return self.current_tab().files

    @property
    def thumbs(self):
        return self.current_tab().thumbs

    @property
    def image(self):
        return self.current_tab().image

    @property
    def split(self):
        return self.current_tab().split

    @property
    def folder_watcher(self):
        return self.current_tab().folder_watcher

    @property
    def folder_refresh_timer(self):
        return self.current_tab().folder_refresh_timer

    @property
    def folder_poll_timer(self):
        return self.current_tab().folder_poll_timer

    def refresh_folder(self, *args):
        return self.current_tab().refresh_folder(*args)

    def schedule_folder_refresh(self, *args):
        return self.current_tab().schedule_folder_refresh(*args)

    def schedule_image_refresh(self, *args):
        return self.current_tab().schedule_image_refresh(*args)

    def pending_image_versions(self, *args):
        return self.current_tab().pending_image_versions(*args)

    def select_relative(self, *args):
        return self.navigation_action("select_relative", *args)

    def select_boundary(self, *args):
        return self.navigation_action("select_boundary", *args)

    def copy_selected_file(self, *args):
        return self.navigation_action("copy_selected_file", *args)


def set_application_identity(app: QApplication) -> None:
    app.setApplicationName("PicView")
    # macOS uses the application icon for the Dock; a window icon alone
    # leaves Python's icon in place when running outside an .app bundle.
    # In the packaged .app the Dock already uses the bundle's .icns, which is
    # the same in every state; overriding it at runtime can show a different
    # size while running.
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        return
    icon_path = Path(__file__).parent / "assets" / {"win32": "picview-icon.ico", "darwin": "picview-icon-macos.png"}.get(sys.platform, "picview-icon.png")
    app.setWindowIcon(QIcon(str(icon_path)))


def open_startup_paths(window: PicView, paths: list[str]) -> None:
    for raw in paths:
        path = Path(raw).expanduser()
        if is_network_path(path):
            if path.suffix.lower() in IMAGE_SUFFIXES: window.open_folder(path.parent, path)
            else: window.open_folder(path)
            continue
        path = path.resolve()
        if path.is_dir():
            window.open_folder(path)
        elif path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            window.open_folder(path.parent, path)


def open_received_paths(window: PicView, paths: list[str]) -> None:
    open_startup_paths(window, paths)
    if window.isMinimized():
        window.showNormal()
    window.raise_()
    window.activateWindow()


def main():
    parser = argparse.ArgumentParser(description="PicView image folder viewer")
    parser.add_argument("--version", action="version", version=f"PicView {__version__}")
    parser.add_argument("paths", nargs="*", help="folders or image files to open")
    args = parser.parse_args()
    app = PicViewApplication([sys.argv[0]])
    if forward_paths(args.paths):
        return
    set_application_identity(app)
    use_system_palette(app)
    window = PicView()
    app.paletteChanged.connect(window.refresh_system_theme)
    window.show()
    InstanceReceiver(window, lambda paths: open_received_paths(window, paths))
    open_startup_paths(window, args.paths)
    app.set_open_paths_handler(lambda paths: open_received_paths(window, paths))
    sys.exit(app.exec())
