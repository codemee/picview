# 視窗標題列（Windows 自繪、macOS 原生整合）

Windows 與 macOS 主視窗由頂端工具列兼任標題列；Linux 維持系統原生標題列。macOS 的做法見文末〈macOS 標題列〉。

- 工具列空白處按住並超過系統拖曳距離後，才會開始移動視窗；單擊不啟動原生移動流程，避免主工具列的 hover 狀態遺失。雙按切換最大化與還原。
- 最左側固定顯示 24×24 的 PicView 應用程式圖示，上下各保留 9 的版面留白，頂部整列高度為 42。主工具列、單圖與比圖共用工具列皆為 42 高（32 高的工具按鈕加上下各 5 的留白），工具按鈕與圖示垂直置中對齊；圖示本身的透明區不包含在版面留白內。以上尺寸皆為邏輯像素，不會收入更多選單。
- 右側固定顯示最小化、最大化／還原、關閉按鈕，每顆 46×42，獨立放在頂部整列內，不會收入工具列的更多選單。懸停背景填滿按鈕矩形：關閉為 `#c42b1c` 紅底白叉；最小化與最大化／還原共用灰底，淺色模式為 `#e5e5e5`、深色模式為 `#3a3a3a`。
- 關閉按鈕走原本的關閉流程，保留未儲存編輯的確認提示。
- 視窗標題仍供工作列與 Alt+Tab 使用。
- 應用程式圖案減少透明留白並放大約 14%，同步更新 SVG、PNG 與 Windows 多尺寸 ICO。Windows 桌面打包直接使用相同 ICO，保留 16、20、24、32、40、48、64、96、128、256 各尺寸。
- 一般工具按鈕與懸停底色為 32×32，圖示維持 20×20；分頁清單小下拉按鈕為 20×32；收合面板沿用來源按鈕尺寸。縮圖窗格工具列高度為 42，其中分頁標籤列高度為 34 並垂直置中。
- 主工具列下方、窗格頂端，以及窗格工具列與內容之間不再疊加垂直留白；工具列內的上下留白由工具列本身負責。

實作位於 `src/picview/window_chrome.py`，透過 `PicView.nativeEvent` 處理 Windows 訊息。做法參考 FEditor 的自繪標題列：

1. Qt 保留原生邊框的尺寸計算，建立視窗後確認 `WS_CAPTION`、`WS_THICKFRAME`、系統選單及最小化／最大化樣式，再以 `SWP_FRAMECHANGED` 重算邊框。不使用 `FramelessWindowHint`：它會讓 Qt 在一般視窗狀態把外框尺寸當成客戶區尺寸，與此處保留的原生縮放邊框不一致，導致右側及下緣裁切。原生測試會核對 Windows 客戶區與 Qt 尺寸，涵蓋 100% 與 150% 縮放。
2. `WM_NCCALCSIZE` 呼叫 `DefWindowProcW` 保留左右與下緣的原生邊框，只將標題列區域收回客戶區。最大化時補回上緣縮放邊框厚度，避免內容被裁切。
3. `WM_NCHITTEST` 處理四邊與四角縮放，使用 DPI 比例及有號螢幕座標。最大化鈕回傳 `HTMAXBUTTON`，其他位置回傳 `HTCLIENT`。
4. 最大化鈕的非客戶區滑鼠移動交給 `DefWindowProcW`，讓 Windows 11 觸發貼齊版面。按下與放開自行處理，避免系統繪製隱藏的標題列按鈕。
5. 工具列空白處由 `WindowDragArea` 記錄按下時的螢幕座標，滑鼠仍按住左鍵且移動超過 `QApplication.startDragDistance()` 時，才透過 Qt `startSystemMove()` 移動視窗。放開按鍵或雙按會清除待拖曳狀態；單擊不進入 Windows 的原生移動迴圈。

`tests/test_window_chrome.py` 以真正的 Windows Qt 平台驗證邊框命中、最大化鈕命中、窄視窗按鈕可見性、標題列高度、最大化上緣補償、最小化與關閉事件，也在 100%／150% 縮放下，核對一般、調整大小、最大化、還原與最小化後還原的 Qt 尺寸及 Windows 客戶區尺寸，避免右側或下緣裁切。Windows 11 貼齊版面浮層需手動懸停確認。

## macOS 標題列

實作位於 `src/picview/mac_titlebar.py`（`MacChrome`，介面與 `WindowsChrome` 相同，由 `PicView.__init__` 依平台選用）。做法參考 RePDF 的 `window-titlebar.md`，並與 Windows 版共用 `WindowDragArea`。僅在 `sys.platform == "darwin"` 且 Qt 平台為 `cocoa` 時啟用；offscreen 測試不會碰 AppKit。

macOS 保留系統標題列與原生紅黃綠按鈕，讓它透明，並把 Qt 內容延伸到標題列下方：

1. **Qt 旗標（顯示前設定）**：`ExpandedClientAreaHint`、`NoTitleBarBackgroundHint`，並關閉 `WA_ContentsMarginsRespectsSafeArea`。
2. **AppKit 設定**：`QWidget.winId()` 在 Cocoa 是 NSView，需送 `window` 訊息取得 NSWindow。以標準庫 `ctypes` 呼叫 `libobjc`（不依賴 PyObjC），每個 `objc_msgSend` 都宣告回傳與參數型別。NSWindow 加上 `FullSizeContentView`（`1 << 15`）、標題列透明、隱藏標題文字，並安裝空的 `NSToolbar`，`setToolbarStyle:` 使用 **`4`（unifiedCompact）**。`2` 是 Preference，不是 unifiedCompact。空 NSToolbar 只是讓 AppKit 排版紅黃綠按鈕，實際工具仍由 Qt 繪製；不要手動設定 `standardWindowButton()` 的 frame。
3. **版面**：主工具列列高 38（Windows 為 42），上下內距 2，讓 34 高工具按鈕的中心落在紅黃綠按鈕中心；左側預留 70（加上視窗外邊距 8 為 78）給紅黃綠按鈕。
4. **原生全螢幕**：以 `styleMask & (1 << 14)` 判斷（100 ms 計時器，另在 `WinIdChange`、`WindowStateChange` 時同步），全螢幕時左側預留改為 0，並隱藏空 NSToolbar，避免 macOS Tahoe 的自動隱藏遮住 Qt 工具列；離開後恢復。
5. **拖曳**：空白處按住並超過拖曳距離才 `startSystemMove()`，雙按切換最大化／還原（沒有讀取系統「按兩下標題列」偏好）。

### 紅黃綠按鈕看起來比 Finder 小：檢查最終執行檔 SDK

按鈕由系統繪製，但執行檔以舊版 macOS SDK 建置時，macOS 26 會顯示舊版小按鈕；切換 toolbar style 不會改變。決定因素是**實際啟動的執行檔**的 SDK，不是 Python 或 Qt 版本：

```sh
xcrun vtool -show-build .venv/bin/python
xcrun vtool -show-build dist/desktop/PicView.app/Contents/MacOS/PicView
```

- uv 管理的 Python（python-build-standalone）以固定的舊 SDK 建置：本專案實測 3.13.1 為 14.2，3.11.18、3.12.16、3.13.18、3.14.10 皆為 15.0。因此 `uv run python -m picview` 從原始碼執行一律顯示舊版小按鈕，與 Python 版本無關。Homebrew 的 Python 隨本機 SDK 建置（3.15.2 為 26.5）。
- PyInstaller 建立 EXE 時，會把最終執行檔的 SDK 改成 Python 的版本。`packaging/picview.spec` 因此在 EXE 之後、COLLECT／BUNDLE 之前，若 bootloader 本身的 SDK ≥ 26，就恢復它並重新簽章；使用 uv Python 打包後的 `PicView` 執行檔實測為 SDK 26.2。這使用 PyInstaller 內部的 `osxutils`，升級 PyInstaller 時須重新檢查。專案排除 Tk，才可安全套用；不要把實際以舊 SDK 建置的 bootloader 標成 26。
- SDK 版本與最低部署版本（`minos`）是兩件事，本作法不修改 `minos`。
- 打包後以 `codesign --verify --deep --strict dist/desktop/PicView.app` 確認簽章。

### 驗證與故障對照

| 現象 | 優先檢查 |
| --- | --- |
| 紅黃綠按鈕是舊版小按鈕 | 最終執行檔 SDK 是否 ≥ 26（從原始碼以 uv Python 執行必然偏小，需看打包版） |
| 紅黃綠按鈕落在工具列下緣 | `setToolbarStyle:` 是否誤用 `2`，正確為 `4` |
| 按鈕與工具列中心不齊 | 列高 38、上下內距 2；QToolBar 是否被其他樣式加了 margin |
| 全螢幕仍空出左側 | 是否直接讀 native style mask，計時器是否運作 |
| 全螢幕工具列被遮住 | 是否隱藏空 NSToolbar、保留真正的 Qt 工具列 |

macOS 原生行為只能在實機上以打包後的 `.app` 手動確認：按鈕大小與對齊、空白處拖曳、雙按、工具按鈕點擊、邊緣縮放、全螢幕進出與窄視窗。

參考：[Qt 視窗旗標](https://doc.qt.io/qt-6/qt.html)、[NSWindow.ToolbarStyle](https://developer.apple.com/documentation/appkit/nswindow/toolbarstyle-swift.enum)、[Qt on macOS 26 Tahoe](https://www.qt.io/blog/qt-on-macos-26-tahoe)、[PyInstaller 建置 bootloader](https://pyinstaller.org/en/stable/bootloader-building.html)。

## 縮圖窗格焦點外框

窗格頂端不再保留額外留白後，標籤列的實色背景會蓋住父窗格先畫好的焦點外框。`PaneFocusOutline` 在縮圖窗格的子控制項上方繪製外框，隨視窗大小、焦點及分頁重掛更新，不增加版面間距；它不接收滑鼠事件，讓縮圖、分頁及拖曳操作保持可用。

輸入焦點外框使用獨立的 `pane_focus` 配色，寬度為 2px：淺色模式為淡藍色 `#ADD6FF`，深色 EVA 模式為柔和灰紫色 `#806994`。全螢幕比圖的作用中外框也採用此配色。啟動時在視窗顯示、還原分頁及處理啟動路徑後，將實際鍵盤焦點放到目前分頁的縮圖捲動區域；只在首次顯示時排程一次，避免視窗還原時重設使用者焦點。

`tests/test_combined_header.py` 在明暗配色、切換分頁及調整視窗大小時，以畫面像素檢查外框頂邊、右側和下緣，並確認滑鼠仍可命中底下的控制項。

參考：[Microsoft 自訂視窗框架](https://learn.microsoft.com/en-us/windows/win32/dwm/customframe)、[Qt 原生視窗事件](https://doc.qt.io/qt-6/qwidget.html#nativeEvent)。
