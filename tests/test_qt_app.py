import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QLocale, QPoint, Qt
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from picview.qt_app import IMAGE_BACKGROUND, PALETTE, THUMBNAIL_SELECTED, PicView
from picview.settings import load_settings, save_settings


@pytest.mark.parametrize("system_locale, stored_mode, expected_mode, expected_language", [
    ("zh_TW", None, "system", "zh"),
    ("en_US", None, "system", "en"),
    ("ja_JP", None, "system", "en"),
    ("zh_CN", "system", "system", "zh"),
    ("zh_TW", "en", "en", "en"),
    ("en_US", "zh", "zh", "zh"),
    ("zh_TW", "invalid", "system", "zh"),
])
def test_language_defaults_and_explicit_selection(tmp_path, monkeypatch, system_locale, stored_mode, expected_mode, expected_language):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(QLocale, "system", lambda: QLocale(system_locale))
    monkeypatch.setattr("picview.system_language.macos_preferred_language", lambda: None)
    if stored_mode is not None:
        save_settings({"language": stored_mode})
    app = QApplication.instance() or QApplication([])
    window = PicView()
    app.processEvents()
    assert window.language_mode == expected_mode
    assert window.lang == expected_language
    assert window.language_button.toolTip() == window.t[f"lang_{expected_mode}"]
    window.close()
    assert load_settings()["language"] == expected_mode
    window.deleteLater()
    app.processEvents()


@pytest.mark.parametrize("system_locale, system_language", [("zh_TW", "zh"), ("en_US", "en"), ("ja_JP", "en")])
def test_language_button_cycles_and_restores_system_mode(tmp_path, monkeypatch, system_locale, system_language):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(QLocale, "system", lambda: QLocale(system_locale))
    monkeypatch.setattr("picview.system_language.macos_preferred_language", lambda: None)
    folder = tmp_path / "images"
    folder.mkdir()
    path = folder / "image.png"
    Image.new("RGB", (200, 100), "red").save(path)
    app = QApplication.instance() or QApplication([])
    window = PicView()
    window.show()
    window.open_folder(folder)
    app.processEvents()
    window.thumbs.slider.setValue(180)
    window.image.slider.setValue(1250)
    window.split.setOrientation(Qt.Orientation.Horizontal)
    assert window.language_button.kind == "lang-system"
    for mode, language, icon in [("zh", "zh", "中"), ("en", "en", "A"), ("system", system_language, "lang-system")]:
        window.language_button.click()
        app.processEvents()
        assert window.language_mode == mode
        assert window.lang == language
        assert window.language_button.kind == icon
        assert window.language_button.toolTip() == window.t[f"lang_{mode}"]
        assert window.thumbs.selected_path == path
        assert window.thumbs.size == 180
        assert window.image.slider.value() == 1250
        assert window.split.orientation() == Qt.Orientation.Horizontal
    window.close()
    assert load_settings()["language"] == "system"
    window.deleteLater()
    app.processEvents()
    restored = PicView()
    app.processEvents()
    assert restored.language_mode == "system"
    assert restored.lang == system_language
    assert restored.language_button.kind == "lang-system"
    restored.close()
    restored.deleteLater()
    app.processEvents()


def test_original_size_navigation_and_file_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    folder = tmp_path / "images"
    folder.mkdir()
    paths = [folder / f"image{i}.png" for i in range(3)]
    for index, path in enumerate(paths):
        Image.new("RGB", (200, 100) if index == 1 else (1200, 800), "red").save(path)

    app = QApplication.instance() or QApplication([])
    window = PicView()
    app.paletteChanged.connect(window.refresh_system_theme)
    window.show()
    window.activateWindow()
    window.open_folder(folder)
    app.processEvents()

    toolbar = window.image.toolbar
    assert window.open_button.icon().availableSizes()[0].width() == 48
    assert window.open_button.icon().pixmap(window.open_button.iconSize()).width() == 20
    assert window.image.mh.icon().availableSizes()[0].width() == 48
    widgets = [toolbar.itemAt(i).widget() for i in range(toolbar.count()) if toolbar.itemAt(i).widget() and not toolbar.itemAt(i).widget().isHidden()]
    assert widgets[:3] == [window.image.drag_handle, window.image.save_button, window.image.save_as_button]
    assert widgets[-1] is window.image.background_button
    assert widgets[3].width() == 1
    assert widgets[4:11] == [window.image.rotate_b, window.image.mh, window.image.mv,
                            window.image.crop_button, window.image.splice_button, window.image.splice_options_button, window.image.mosaic_button]
    assert window.image.sync_button.isHidden()
    assert window.image.filename_label.isHidden()
    assert window.image.full.parentWidget() is window.image.zoom_panel
    assert window.image.fit_b.isVisible() and window.image.full.isVisible()
    assert window.image.fit_b.parentWidget() is window.image.zoom_panel
    assert window.image.zoom_label.parentWidget() is window.image.zoom_panel
    assert window.image.slider.parentWidget() is window.image.zoom_panel.popup
    assert window.image.slider.width() == window.thumbs.slider.width()
    for slider in (window.image.slider, window.thumbs.slider):
        assert abs(slider.reference_x() - slider.width() / 2) <= 2
        assert slider.height() == 30
    thumbnail_toolbar = window.thumbs.header_layout
    thumbnail_widgets = [thumbnail_toolbar.itemAt(i).widget() for i in range(thumbnail_toolbar.count()) if thumbnail_toolbar.itemAt(i).widget() and not thumbnail_toolbar.itemAt(i).widget().isHidden()]
    assert thumbnail_widgets[:2] == [window.thumbs.drag_handle, window.thumbs.tab_slot]
    assert window.settings_button not in thumbnail_widgets
    assert window.thumbs.size_label.parentWidget() is window.thumbs.size_panel
    assert window.thumbs.slider.parentWidget() is window.thumbs.size_panel.popup
    assert window.thumbs.size_label.text() == "140px"
    window.thumbs.size_label.click()
    window.thumbs.size_label.spin.selectAll()
    QTest.keyClicks(window.thumbs.size_label.spin, "190")
    QTest.keyClick(window.thumbs.size_label.spin, Qt.Key.Key_Escape)
    assert not window.thumbs.size_label.editor_menu.isVisible()
    assert window.thumbs.slider.value() == 140
    window.thumbs.size_label.click()
    window.thumbs.size_label.spin.selectAll()
    QTest.keyClicks(window.thumbs.size_label.spin, "200")
    window.thumbs.size_label.editor_menu.hide()
    app.processEvents()
    assert window.thumbs.slider.value() == 140
    window.thumbs.slider.setValue(72)
    assert window.thumbs.slider.sliderPosition() == 0
    window.thumbs.slider.setValue(260)
    assert window.thumbs.slider.sliderPosition() == window.thumbs.slider.HALF_RANGE * 2
    window.thumbs.slider.setValue(210)
    assert window.thumbs.size_label.text() == "210px"
    window.thumbs.size_label.click()
    assert window.thumbs.size_label.editor_menu.isVisible()
    window.thumbs.size_label.spin.selectAll()
    QTest.keyClicks(window.thumbs.size_label.spin, "180")
    QTest.keyClick(window.thumbs.size_label.spin, Qt.Key.Key_Return)
    assert window.thumbs.slider.value() == 180
    window.thumbs.size_label.click()
    window.thumbs.size_label.reset_button.click()
    assert window.thumbs.slider.value() == 140
    assert window.thumbs.slider.sliderPosition() == window.thumbs.slider.HALF_RANGE
    assert window.thumbs.size_label.text() == "140px"
    assert window.image_status.details.startswith("image0.png  |")
    assert window.image.fit_b.isChecked()
    assert PALETTE["accent"] == THUMBNAIL_SELECTED
    assert IMAGE_BACKGROUND in window.image.scroll.viewport().styleSheet()
    assert window.image.scroll.viewport().grab().toImage().pixelColor(2, 2).name() == IMAGE_BACKGROUND
    assert window.thumbs.grid_host.palette().color(window.thumbs.grid_host.backgroundRole()).name() == IMAGE_BACKGROUND
    grid_image = window.thumbs.grid_host.grab().toImage()
    thumbnail_background = grid_image.pixelColor(grid_image.width() - 2, grid_image.height() - 2)
    expected_background = QColor(IMAGE_BACKGROUND)
    assert all(abs(a - b) <= 1 for a, b in zip(thumbnail_background.getRgb()[:3], expected_background.getRgb()[:3]))
    assert window.thumbs.buttons[paths[0]].grab().toImage().pixelColor(12, 12).name() == THUMBNAIL_SELECTED
    selected_tile = window.thumbs.buttons[paths[0]]
    assert selected_tile.grab().toImage().pixelColor(selected_tile.name.mapTo(selected_tile, QPoint(2, 2))).name() == THUMBNAIL_SELECTED
    assert window.folder_toolbar.isVisible()
    assert "QToolButton:hover,QToolButton:checked{background:#e2e6ed;" in window.image.fit_b.styleSheet()
    assert PALETTE["accent"] in window.image.slider.styleSheet()
    checked_icon = window.image.fit_b.icon().pixmap(window.image.fit_b.iconSize()).toImage()
    assert any(
        checked_icon.pixelColor(x, y).alpha() and checked_icon.pixelColor(x, y).name() == PALETTE["text"]
        for x in range(checked_icon.width()) for y in range(checked_icon.height())
    )
    assert window.image.slider.value() < 1000
    assert window.image.label.pixmap().width() <= window.image.scroll.viewport().width()
    assert window.image.label.pixmap().height() <= window.image.scroll.viewport().height()
    window.image.fit_b.click()
    assert window.image.zoom_label.text() == "100%"
    assert window.image.slider.sliderPosition() == window.image.slider.HALF_RANGE
    assert window.image.label.pixmap().size().width() == 1200
    assert window.image.label.pixmap().size().height() == 800
    window.image.fit_b.click()
    app.processEvents()
    assert window.image.fit_b.isChecked()
    fit_ticks = window.image.slider.value()
    assert fit_ticks == max(1, round(window.image.display_scale * 1000))
    assert fit_ticks < 1000
    assert window.image.slider.isEnabled()
    assert window.image.label.pixmap().width() <= window.image.scroll.viewport().width()
    assert window.image.label.pixmap().height() <= window.image.scroll.viewport().height()
    assert window.image.label.pixmap().width() < 1200
    window.image.fit_b.click()
    assert not window.image.fit_b.isChecked()
    assert window.image.slider.value() == 1000
    assert window.image.zoom_label.text() == "100%"
    assert window.image.label.pixmap().width() == 1200
    window.image.fit_b.click()
    app.processEvents()
    fit_ticks = window.image.slider.value()
    window.image.slider.setValue(fit_ticks + 100)
    assert not window.image.fit_b.isChecked()
    unchecked_icon = window.image.fit_b.icon().pixmap(window.image.fit_b.iconSize()).toImage()
    assert any(
        unchecked_icon.pixelColor(x, y).alpha() and unchecked_icon.pixelColor(x, y).name() == PALETTE["text"]
        for x in range(unchecked_icon.width()) for y in range(unchecked_icon.height())
    )
    assert window.image.label.pixmap().width() == round(1200 * (fit_ticks + 100) / 1000)
    window.image.fit_b.click()
    app.processEvents()
    fit_ticks = window.image.slider.value()
    window.image.adjust_zoom(10)
    assert not window.image.fit_b.isChecked()
    assert window.image.slider.value() == fit_ticks + 100
    window.image.fit_b.click()
    window.activateWindow()
    app.processEvents()
    window.image.scroll.setFocus()
    app.processEvents()
    assert window.input_pane == "image"
    QTest.keyClick(window, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    assert not window.image.fit_b.isChecked()
    assert window.image.slider.value() == 1000
    assert window.image.label.pixmap().size().width() == 1200
    QTest.keyClick(window, Qt.Key.Key_Minus)
    assert window.image.zoom_label.text() == "90%"
    assert window.image.label.pixmap().size().width() == 1080
    QTest.keyClick(window, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    assert window.image.label.pixmap().size().width() == 1200
    window.image.zoom_label.click()
    assert window.image.zoom_label.editor_menu.isVisible()
    window.image.zoom_label.spin.selectAll()
    QTest.keyClicks(window.image.zoom_label.spin, "125")
    QTest.keyClick(window.image.zoom_label.spin, Qt.Key.Key_Return)
    assert window.image.slider.value() == 1250
    assert window.image.zoom_label.text() == "125%"
    window.image.zoom_label.click()
    window.image.zoom_label.reset_button.click()
    assert window.image.slider.value() == 1000
    assert window.image.zoom_label.text() == "100%"

    QTest.keyClick(window, Qt.Key.Key_Right)
    assert window.thumbs.selected_path == paths[1]
    assert window.image_status.details.startswith("image1.png  |")
    assert not window.image.fit_b.isChecked()
    assert window.image.zoom_label.text() == "100%"
    assert window.image.label.pixmap().width() == 200
    QTest.keyClick(window, Qt.Key.Key_End)
    assert window.thumbs.selected_path == paths[2]
    assert window.image_status.details.startswith("image2.png  |")
    assert window.image.fit_b.isChecked()
    QTest.keyClick(window, Qt.Key.Key_Home)
    assert window.thumbs.selected_path == paths[0]
    QTest.keyClick(window, Qt.Key.Key_Left)
    assert window.thumbs.selected_path == paths[0]

    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Copy))
    assert Path(QApplication.clipboard().mimeData().urls()[0].toLocalFile()) == paths[0]

    assert window.theme_mode == "system"
    window.toggle_theme()
    app.processEvents()
    assert window.theme_mode == "light"
    assert window.theme_button.kind == "theme-light"
    assert window.thumbs.selected_path == paths[0]
    QTest.keyClick(window, Qt.Key.Key_Right)
    assert window.thumbs.selected_path == paths[1]
    window.toggle_theme()
    app.processEvents()
    assert window.theme_mode == "dark"
    assert PALETTE["pane"] != IMAGE_BACKGROUND
    assert PALETTE["pane"] in window.image.scroll.viewport().styleSheet()
    assert window.thumbs.selected_path == paths[1]
    window.toggle_theme()
    app.processEvents()
    assert window.theme_mode == "system"
    assert window.theme_button.kind == "theme-system"
    assert window.thumbs.selected_path == paths[1]

    empty_folder = tmp_path / "empty"
    empty_folder.mkdir()
    window.open_folder(empty_folder)
    assert window.image.filename_label.text() == ""

    QApplication.clipboard().clear()
    app.paletteChanged.disconnect(window.refresh_system_theme)
    window.close()
    window.deleteLater()
    app.processEvents()
