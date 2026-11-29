# Windows 自繪標題列

Windows 主視窗由頂端工具列兼任標題列；macOS、Linux 維持系統原生標題列。

- 工具列空白處可拖曳視窗，雙按切換最大化與還原。
- 最左側固定顯示 32×32 的 PicView 應用程式圖示，上下各保留 5 的版面留白，頂部整列高度為 42。主工具列、單圖與比圖共用工具列皆為 42 高（34 高的工具按鈕加上下各 4），工具按鈕與圖示垂直置中對齊；圖示本身的透明區不包含在版面留白內。以上尺寸皆為邏輯像素，不會收入更多選單。
- 右側固定顯示最小化、最大化／還原、關閉按鈕，每顆 46×42，獨立放在頂部整列內，不會收入工具列的更多選單。懸停背景填滿按鈕矩形：關閉為 `#c42b1c` 紅底白叉；最小化與最大化／還原共用灰底，淺色模式為 `#e5e5e5`、深色模式為 `#3a3a3a`。
- 關閉按鈕走原本的關閉流程，保留未儲存編輯的確認提示。
- 視窗標題仍供工作列與 Alt+Tab 使用。
- 一般工具按鈕為 34×34，分頁清單小下拉按鈕為 20×34；收合面板沿用來源按鈕尺寸。縮圖標籤列高度為 34。
- 主工具列下方、窗格頂端，以及窗格工具列與內容之間不再疊加垂直留白；工具列內的上下留白由工具列本身負責。

實作位於 `src/picview/window_chrome.py`，透過 `PicView.nativeEvent` 處理 Windows 訊息。做法參考 FEditor 的自繪標題列：

1. Qt 使用 `FramelessWindowHint`，建立視窗後補回 `WS_CAPTION`、`WS_THICKFRAME`、系統選單及最小化／最大化樣式，再以 `SWP_FRAMECHANGED` 重算邊框。
2. `WM_NCCALCSIZE` 呼叫 `DefWindowProcW` 保留左右與下緣的原生邊框，只將標題列區域收回客戶區。最大化時補回上緣縮放邊框厚度，避免內容被裁切。
3. `WM_NCHITTEST` 處理四邊與四角縮放，使用 DPI 比例及有號螢幕座標。最大化鈕回傳 `HTMAXBUTTON`，其他位置回傳 `HTCLIENT`。
4. 最大化鈕的非客戶區滑鼠移動交給 `DefWindowProcW`，讓 Windows 11 觸發貼齊版面。按下與放開自行處理，避免系統繪製隱藏的標題列按鈕。
5. 工具列空白處透過 Qt `startSystemMove()` 移動視窗。

`tests/test_window_chrome.py` 以真正的 Windows Qt 平台驗證邊框命中、最大化鈕命中、窄視窗按鈕可見性、標題列高度、最大化上緣補償、最小化與關閉事件。Windows 11 貼齊版面浮層需手動懸停確認。

參考：[Microsoft 自訂視窗框架](https://learn.microsoft.com/en-us/windows/win32/dwm/customframe)、[Qt 原生視窗事件](https://doc.qt.io/qt-6/qwidget.html#nativeEvent)。
