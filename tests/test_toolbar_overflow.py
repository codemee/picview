import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolButton
from PIL import Image

from test_tabs import browser, wait_until


def action_for(controller, control):
    controller.populate_menu()
    return controller.panel_controls[control]


def trigger_control(controller, control):
    if control in controller.overflowed: action_for(controller, control).click()
    else: control.click()


@pytest.mark.parametrize("orientation", [Qt.Orientation.Vertical, Qt.Orientation.Horizontal])
def test_narrow_and_short_window_overflows_and_restores(browser, orientation):
    window, folders = browser
    Image.new("RGB", (1800, 1200), "blue").save(folders[0] / "image0.png")
    window.open_folder(folders[0])
    window.set_orientation(orientation)
    window.resize(260, 220)
    QTest.qWait(150)
    assert window.width() == 260 and window.height() == 220
    controllers = (window.toolbar_overflow, window.thumbs.toolbar_overflow, window.image.toolbar_overflow)
    for controller in controllers:
        if controller is window.toolbar_overflow:
            assert window.settings_button.isVisible() or controller.more_button.isVisible()
        elif controller is not window.thumbs.toolbar_overflow:
            assert controller.overflowed and controller.more_button.isVisible()
            assert controller.more_button.geometry().right() < controller.host.width()
            controller.populate_menu()
            assert controller.menu.actions()
        for widget in controller.widgets:
            if isinstance(widget, QToolButton) and not widget.isHidden():
                assert widget.geometry().left() >= 0
                assert widget.geometry().right() < controller.host.width()
    window.resize(1100, 780)
    window.set_orientation(Qt.Orientation.Vertical)
    QTest.qWait(150)
    for controller in controllers:
        assert not controller.overflowed
        assert controller.more_button.isVisible() == bool(controller.extra_controls)
        assert all(not widget.isHidden() for widget in controller.hide_order
                   if widget.property("toolbar_available") is not False)


def test_main_menu_keeps_theme_and_language_controls_live(browser):
    window, folders = browser
    page = window.open_folder(folders[0])
    window.resize(260, 350)
    QTest.qWait(100)
    controller = window.toolbar_overflow
    assert window.theme_button.isHidden() and window.language_button.isHidden()
    window.populate_settings_menu()
    assert window.modified_button in controller.panel_controls
    old_mode = window.theme_mode
    controller.panel_controls[window.theme_button].click()
    assert window.theme_mode != old_mode
    old_language = window.language_mode
    window.populate_settings_menu()
    controller.panel_controls[window.language_button].click()
    assert window.language_mode != old_language
    assert window.current_tab() is page
    assert window.width() == 260


def test_settings_ellipsis_repaints_with_theme(browser):
    from picview.qt_app import IconButton
    window, _ = browser
    for _ in range(3):
        window.toggle_theme()
        expected = IconButton("more", "")
        actual_image = window.settings_button.icon().pixmap(20, 20).toImage()
        expected_image = expected.icon().pixmap(20, 20).toImage()
        assert actual_image == expected_image
        expected.deleteLater()


def test_overlay_zoom_and_thumbnail_size_editors(browser):
    window, folders = browser
    window.open_folder(folders[0])
    window.resize(260, 350)
    QTest.qWait(100)
    image = window.image
    image.toolbar_overflow.populate_menu()
    assert image.slider not in image.toolbar_overflow.panel_controls
    image.slider.setValue(1750)
    assert image.zoom == 1.75
    assert not image.fit_to_pane
    thumbs = window.thumbs
    thumbs.toolbar_overflow.populate_menu()
    assert thumbs.slider not in thumbs.toolbar_overflow.panel_controls
    thumbs.slider.setValue(200)
    assert thumbs.size == 200


def test_thumbnail_has_one_ellipsis_and_live_hover_slider(browser):
    from picview.qt_app import IconButton
    window, folders = browser
    window.open_folder(folders[0])
    window.resize(260, 350)
    QTest.qWait(100)
    thumbs = window.thumbs
    assert window.toolbar_overflow is not thumbs.toolbar_overflow
    assert thumbs.toolbar_overflow.more_button.isHidden()
    ellipses = [button for button in window.folder_toolbar_host.findChildren(IconButton)
                if button.kind == "more" and button.isVisible()]
    assert ellipses == [window.settings_button]
    window.settings_menu.popup(window.settings_button.mapToGlobal(window.settings_button.rect().bottomLeft()))
    wait_until(window.settings_menu.isVisible)
    assert thumbs.slider not in window.toolbar_overflow.panel_controls
    window.settings_menu.hide()
    QTest.qWait(50)
    window.resize(1100, 780)
    QTest.qWait(50)
    QTest.mouseMove(window.image.scroll.viewport(), QPoint(10, 10))
    QTest.mouseMove(thumbs.scroll.viewport(), QPoint(20, 20))
    QTest.mouseMove(window.image.scroll.viewport(), QPoint(30, 30))
    wait_until(lambda: not thumbs.size_panel.popup.isVisible())
    QTest.mouseMove(thumbs.scroll.viewport(), QPoint(10, 10))
    assert not thumbs.size_panel.popup.isVisible()
    assert thumbs.size_label.isVisible()
    QTest.mouseMove(thumbs.size_label, thumbs.size_label.rect().center())
    wait_until(thumbs.size_panel.popup.isVisible)
    QTest.mouseMove(thumbs.slider, thumbs.slider.rect().center())
    assert thumbs.size_panel.popup.isVisible()
    slider = thumbs.slider
    value_button = thumbs.size_label
    assert slider.isVisible() and value_button.isVisible()
    assert not value_button.spin.isVisible()
    assert not value_button.reset_button.isVisible()
    assert not value_button.editor_menu.isVisible()
    slider.setValue(180)
    assert thumbs.size == 180 and value_button.text() == "180px"
    thumbs.slider.setValue(190)
    assert slider.value() == 190 and value_button.text() == "190px"
    value_button.click()
    wait_until(value_button.editor_menu.isVisible)
    assert value_button.spin.isVisible() and value_button.reset_button.isVisible()
    value_button.spin.setValue(200)
    value_button.apply_value()
    assert thumbs.size == 200 and slider.value() == 200
    value_button.click()
    value_button.reset_button.click()
    assert thumbs.size == 140 and slider.value() == 140
    QTest.mouseMove(window.image.scroll.viewport(), QPoint(10, 10))
    wait_until(lambda: not thumbs.size_panel.popup.isVisible())


def test_zoom_value_stays_in_status_bar_and_out_of_toolbar_overflow(browser):
    window, folders = browser
    window.open_folder(folders[0])
    for width in (1100, 800, 650, 420, 260):
        window.resize(width, 400)
        QTest.qWait(50)
        pane = window.image
        thumbs = window.thumbs
        assert thumbs.slider not in thumbs.toolbar_overflow.widgets
        assert thumbs.size_label not in thumbs.toolbar_overflow.widgets
        assert thumbs.header_widget.rect().contains(thumbs.size_panel.geometry())
        assert thumbs.header_layout.itemAt(thumbs.header_layout.count() - 1).widget() is thumbs.size_panel
        assert pane.slider not in pane.toolbar_overflow.widgets
        assert pane.zoom_label not in pane.toolbar_overflow.widgets
        assert pane.zoom_panel.parentWidget() is window.notification_bar
        assert window.notification_bar.rect().contains(pane.zoom_panel.geometry())
        assert pane.zoom_label.isVisible()
        assert pane.zoom_panel.layout().itemAt(pane.zoom_panel.layout().count() - 1).widget() is pane.zoom_label


@pytest.mark.parametrize("orientation", [Qt.Orientation.Vertical, Qt.Orientation.Horizontal])
def test_status_zoom_expands_only_over_value_and_stays_usable(browser, orientation):
    window, folders = browser
    pane = window.open_folder(folders[0]).image
    window.set_orientation(orientation)
    for width in (1100, 420, 260):
        window.resize(width, 500)
        QTest.qWait(50)
        QTest.mouseMove(pane.scroll.viewport(), QPoint(10, 10))
        wait_until(lambda: not pane.slider.isVisible())
        assert pane.zoom_label.isVisible()
        assert pane.fit_b.isVisible() and pane.full.isVisible()
        QTest.mouseMove(pane.fit_b, pane.fit_b.rect().center())
        QTest.qWait(150)
        assert not pane.zoom_panel.popup.isVisible()
        QTest.mouseMove(pane.zoom_label, pane.zoom_label.rect().center())
        wait_until(pane.slider.isVisible)
        QTest.mouseMove(pane.slider, pane.slider.rect().center())
        QTest.qWait(30)
        assert pane.slider.isVisible()
        assert window.notification_bar.rect().contains(pane.zoom_panel.geometry())
        popup = pane.zoom_panel.popup
        assert popup.isVisible() and popup.parentWidget().rect().contains(popup.geometry())
        assert popup.geometry().bottom() < window.notification_bar.y()
        pane.slider.setValue(1750)
        assert pane.zoom_label.text() == "175%"
        assert pane.zoom == 1.75
        assert pane.zoom_panel.popup_value.text() == "175%"
        pane.zoom_panel.popup_value.click()
        wait_until(pane.zoom_panel.popup_value.editor_menu.isVisible)
        pane.zoom_panel.popup_value.reset_button.click()
        assert pane.zoom == 1.0
        assert pane.zoom_label.text() == "100%"
        QTest.mouseMove(window.thumbs.scroll.viewport(), QPoint(10, 10))
        wait_until(lambda: not pane.slider.isVisible())
        assert pane.zoom_label.isVisible()


def test_status_zoom_reflows_when_value_text_changes(browser):
    window, folders = browser
    pane = window.open_folder(folders[0]).image
    for value in (10, 500, 10000, 1000):
        pane.zoom_label.set_value(value)
        QTest.qWait(20)
        assert pane.zoom_label.width() >= pane.zoom_label.minimumWidth()
        assert window.notification_bar.rect().contains(pane.zoom_panel.geometry())


def test_comparison_status_zoom_tracks_selected_image_and_sync(browser):
    window, folders = browser
    first = window.open_folder(folders[0])
    second = window.open_folder(folders[1])
    window.set_compare(True)
    window.check_compare_page(first, True)
    window.resize(1100, 780)
    window.focus_compare_page(first)
    wait_until(lambda: window.status_zoom_panel is first.image.zoom_panel)
    assert first.image.zoom_panel.parentWidget() is window.notification_bar
    assert not second.image.zoom_panel.isVisible()
    first.image.slider.setValue(1750)
    assert first.image.zoom == 1.75
    assert second.image.zoom != 1.75
    window.focus_compare_page(second)
    wait_until(lambda: window.status_zoom_panel is second.image.zoom_panel)
    assert not first.image.zoom_panel.isVisible()
    assert second.image.zoom_label.isVisible()
    window.set_sync(True)
    second.image.slider.setValue(1500)
    assert first.image.zoom == second.image.zoom == 1.5
    window.set_compare(False)
    assert window.status_zoom_panel is window.image.zoom_panel
    assert window.image.zoom_label.isVisible()


def test_switching_tabs_moves_status_zoom_to_active_image(browser):
    window, folders = browser
    first = window.open_folder(folders[0])
    first.image.choose_zoom(1500)
    second = window.open_folder(folders[1])
    second.image.choose_zoom(2000)
    for page in (first, second, first):
        window.tabs.setCurrentWidget(page)
        wait_until(lambda: window.status_zoom_panel is page.image.zoom_panel)
        assert page.image.zoom_label.isVisible()
        assert page.image.zoom_label.text() == ("150%" if page is first else "200%")
        other = second if page is first else first
        assert not other.image.zoom_panel.isVisible()


def test_compared_pane_actions_still_target_own_image(browser):
    window, folders = browser
    first = window.open_folder(folders[0])
    second = window.open_folder(folders[1])
    window.set_compare(True)
    window.check_compare_page(first, True)
    window.set_orientation(Qt.Orientation.Horizontal)
    window.resize(260, 350)
    QTest.qWait(150)
    window.focus_compare_page(first)
    QTest.qWait(50)
    controller = first.image.toolbar_overflow
    trigger_control(controller, first.image.rotate_b)
    assert first.image.rotation == 90 and second.image.rotation == 0
    first.image.full.click()
    assert window.compare_full_window is not None
    first.image.open_full()
    window.focus_compare_page(second)
    QTest.qWait(50)
    trigger_control(second.image.toolbar_overflow, second.image.mh)
    assert second.image.fh and not first.image.fh
    window.set_compare(False)
    window.resize(1100, 780)
    window.set_orientation(Qt.Orientation.Vertical)
    QTest.qWait(100)
    assert not window.image.toolbar_overflow.overflowed


def test_status_fit_preserves_check_state_in_smallest_window(browser):
    window, folders = browser
    pane = window.open_folder(folders[0]).image
    window.resize(260, 220)
    QTest.qWait(100)
    assert pane.fit_b not in pane.toolbar_overflow.widgets
    QTest.mouseMove(pane.scroll.viewport(), QPoint(10, 10))
    assert pane.fit_b.isVisible() and pane.full.isVisible()
    assert pane.full not in pane.toolbar_overflow.widgets
    assert not pane.zoom_panel.popup.isVisible()
    assert pane.fit_b.parentWidget() is pane.zoom_panel
    before = pane.fit_to_pane
    pane.fit_b.click()
    assert pane.fit_to_pane != before
    assert pane.fit_b.isChecked() == pane.fit_to_pane
    assert window.notification_bar.rect().contains(pane.zoom_panel.geometry())


@pytest.mark.parametrize("orientation", [Qt.Orientation.Vertical, Qt.Orientation.Horizontal])
def test_thumbnail_size_anchor_and_popup_follow_tabs_and_window_size(browser, orientation):
    window, folders = browser
    first, second = (window.open_folder(folder) for folder in folders)
    window.set_orientation(orientation)
    first.thumbs.slider.setValue(180)
    second.thumbs.slider.setValue(220)
    for width in (1100, 420, 260):
        window.resize(width, 600)
        for page in (first, second):
            window.tabs.setCurrentWidget(page)
            QTest.qWait(60)
            thumbs = page.thumbs
            assert thumbs.size_label.isVisible()
            assert thumbs.size_label.text() == ("180px" if page is first else "220px")
            assert thumbs.header_widget.rect().contains(thumbs.size_panel.geometry())
            assert thumbs.tab_slot.geometry().right() < thumbs.size_panel.x()
            QTest.mouseMove(thumbs.size_label, thumbs.size_label.rect().center())
            wait_until(thumbs.size_panel.popup.isVisible)
            popup = thumbs.size_panel.popup
            assert thumbs.rect().contains(popup.geometry())
            assert popup.y() >= thumbs.header_widget.geometry().bottom()
            assert thumbs.size_panel.popup_value.text() == thumbs.size_label.text()
            thumbs.size_panel.popup_value.click()
            wait_until(thumbs.size_panel.popup_value.editor_menu.isVisible)
            thumbs.size_panel.popup_value.reset_button.click()
            assert thumbs.size == 140
            thumbs.slider.setValue(180 if page is first else 220)
            QTest.mouseMove(window.image.scroll.viewport(), QPoint(10, 10))
            wait_until(lambda: not popup.isVisible())
