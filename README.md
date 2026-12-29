# PicView

專注於**快速載圖**與**多圖比較**的圖片資料夾檢視器，使用 Qt 打造。

[English](https://github.com/codemee/picview/blob/main/README.en.md)

## 主要特色

### 快速載圖

- 優先載入目前圖片與可見範圍的縮圖，其餘縮圖在背景逐步補上，縮短開啟資料夾的等待時間。
- 縮圖保留於記憶體，切換標籤與調整版面時可重用，不必反覆解碼，也不另存縮圖檔案。

### 多圖比較

- 將標籤或縮圖拖到單圖窗格即可開始比圖，支援不同資料夾，也能在同一資料夾比較不同圖片。
- 每個比圖窗格可各自選圖、縮放、旋轉、鏡射與捲動，方便檢查細節與差異。

## 安裝與啟動

### 桌面版下載

- Windows 使用固定的 PicView 工作列識別碼與多尺寸圖示，圖案減少透明留白並放大約 14%，讓工作列上的視覺大小與其他應用程式更接近。更新後若已釘選的捷徑仍顯示舊圖示，取消釘選後從新版 PicView 視窗重新釘選即可更新該項目。

- 已附加桌面版的版本可從 [GitHub Releases](https://github.com/codemee/picview/releases) 下載，不需要安裝 Python 或 uv。
- **Windows x64**：解壓 `PicView-<版本>-windows-x64.zip`，保留整個 **PicView** 資料夾，再執行其中的 `PicView.exe`。更新時先關閉程式，替換整個資料夾；若曾啟用檔案總管右鍵整合，搬移資料夾後須重新啟用。
- 資料夾版避免每次啟動時重複解壓；已有 PicView 視窗時，開檔要求會在載入完整介面前交給該視窗。[同機啟動量測與方法](https://github.com/codemee/picview/blob/main/docs/STARTUP_PERFORMANCE.md)。
- **macOS Apple Silicon**：開啟 `PicView-<版本>-macos-arm64.dmg`，將 **PicView.app** 拖曳到 **Applications**。
- 桌面版目前沒有 Windows 發行者簽章或 Apple Developer ID 公證，首次開啟時可能會出現系統提示或遭到阻擋。

### 使用 uv

- 需要先安裝 [uv](https://docs.astral.sh/uv/getting-started/installation/)，並在圖形桌面環境執行。PicView 目前於 Windows 開發與測試。
- 不永久安裝工具，直接執行：

  ```powershell
  uvx picview
  ```

- 安裝為命令列工具，再啟動：

  ```powershell
  uv tool install picview
  picview
  ```

- 更新已安裝的版本：

  ```powershell
  uv tool upgrade picview
  ```

- 查詢版本：

  ```powershell
  picview --version
  # 或不安裝直接查詢：
  uvx picview --version
  ```

## 從原始碼啟動

在專案目錄中執行：

```powershell
uv run picview
```

macOS 從 Python／uv 啟動時，Dock 使用 PicView 圖示，但選單列名稱仍可能顯示 Python；使用桌面版 `PicView.app` 可取得完整的應用程式名稱與圖示。macOS 使用另附的圓角方形底圖示（底佔 1024px 畫布中的 824px，符合 Apple 圖示範本），Dock 大小與其他應用程式一致，也不會被系統再補上灰色圓框。打包後的 `PicView.app` 不會在執行時覆蓋 Dock 圖示，執行與未執行時都使用 `.icns`，大小固定。打包後的 `PicView.app` 不會在執行時覆蓋 Dock 圖示，執行與未執行時都使用 `.icns`，大小固定。

## 使用方式

### 裁切與馬賽克

| 工具 | 圖示 | 快捷鍵 |
| --- | --- | --- |
| 裁切 | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/crop-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/crop-light.png" width="34" height="34" alt="裁切"></picture> | Alt+C |
| 裁剪接合 | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/splice-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/splice-light.png" width="34" height="34" alt="裁剪接合"></picture> | Alt+J |
| 馬賽克 | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mosaic-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mosaic-light.png" width="34" height="34" alt="馬賽克"></picture> | Alt+M |
| 存檔 | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-light.png" width="34" height="34" alt="存檔"></picture> | Ctrl+S |
| 另存新檔 | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-as-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-as-light.png" width="34" height="34" alt="另存新檔"></picture> | Ctrl+Shift+S |

- 非比圖模式下，點擊單圖窗格工具列的「裁切圖片」，即可拖曳四角或四邊的八個控點，調整裁切範圍。拖曳期間保留完整圖片，將預計裁掉的區域淡化，放開滑鼠後隱藏裁掉的區域。工具收合時可從「…」找到。
- 快捷鍵為 **Alt+C** 切換裁切、**Alt+J** 切換裁剪接合；旋轉改用 **Alt+R**。
- 再次點擊裁切工具可收起控點並檢視結果。按 **Ctrl+Z** 可逐步復原裁切、旋轉與鏡射，**Ctrl+Y** 可重做；一次控點拖曳算一步。
- 裁切結果會套用於全螢幕檢視，也支援旋轉、鏡射、SVG 與 GIF；進入比圖模式時會關閉裁切控點。
- 單圖工具列提供「存檔」（**Ctrl+S**）與「另存新檔」（**Ctrl+Shift+S**），以原始解析度儲存裁切、旋轉及鏡射結果，不受檢視縮放比例影響；另存後會切換至新檔案。macOS 使用 Command 取代 Ctrl，重做使用 Command+Shift+Z。
- PNG、GIF、WebP、TIFF 可保留多影格；其他格式（如 JPEG、BMP、HEIC、AVIF）只儲存目前影格，轉存前會提示。SVG 可保留向量內容另存 SVG，也可輸出點陣圖片。JPEG 的透明區域以白色填補。
- 修改後，狀態列的檔名旁會顯示 `*`。切換圖片、資料夾或標籤、關閉標籤或程式前，未存檔的修改會提供「儲存／不儲存／取消」選擇。比圖模式各窗格保留獨立的編輯狀態。
- 點擊「馬賽克」或按 **Alt+M** 啟用工具，在圖片上拖曳矩形，放開滑鼠後套用；可連續框選多個區域，每次框選各算一個可復原步驟。再次按 **Alt+M** 關閉工具。**Esc** 可取消正在框選的範圍；沒有框選時則關閉工具。
- 馬賽克支援非比圖模式的單圖與全螢幕檢視，並與裁切工具互斥。修改可用 **Ctrl+Z／Ctrl+Y** 復原、重做，再用存檔或另存新檔儲存。動畫會處理所有影格；SVG 套用馬賽克後，以點陣內容存入 SVG。
- 「裁剪接合」可移除圖片中間的條狀區域並接合兩側，接合處預設留一條 12 px 的白色縫隙（移除範圍貼齊圖片邊緣時不留縫隙）。工具按鈕右側的向下箭頭可展開選項面板：
  - **留白寬度**：0–200 px，預設 12 px。
  - **畫兩條平行波浪線**：在縫隙中畫出兩條平行的波浪線，中間留白；可設定**波浪幅度**（上限依留白寬度而定）與**波浪線顏色**。
  - **回復預設設定**：一鍵還原以上所有選項。選項依窗格各自記憶，不會跨次啟動保存；全螢幕沿用該窗格的設定。
- 「裁剪接合」的拖曳方式：左右拖曳選取貫穿全高的直條，上下拖曳選取貫穿全寬的橫條；拖曳時依移動方向即時判斷，以半透明矩形預覽，放開滑鼠後套用。單擊或選取整張圖片不會更動內容。
- 裁剪接合可連續操作，每次接合各算一個復原步驟，支援原始解析度存檔、動畫所有影格與全螢幕。**Esc** 取消正在拖曳的範圍，沒有範圍時關閉工具；與裁切、馬賽克互斥，僅在非比圖模式啟用。SVG 套用後以點陣內容儲存。

### 視窗與工具列

- Windows 與 macOS 主視窗由頂端工具列兼任標題列；在空白處按住並拖曳可移動視窗，雙按切換最大化與還原。單擊空白處不會啟動視窗移動，工具按鈕的懸停效果與點擊維持正常。右側固定顯示最小化、最大化／還原與關閉按鈕，保留邊緣縮放與 Windows 11 貼齊版面支援。macOS 保留原生紅黃綠按鈕，工具列延伸到標題列並隨全螢幕調整；Linux 維持原生標題列。
- Windows 的應用程式圖示以 24×24 顯示於整個工具列左側，上下各保留 9 的版面留白，右側工具列與圖示垂直置中對齊；頂部整列高度為 42（皆為邏輯像素）。視窗按鈕的懸停底色填滿整列高度：關閉為紅底白叉，最小化與最大化／還原使用相同灰底。主視窗「…」設定面板底部顯示目前版本。[標題列實作說明](https://github.com/codemee/picview/blob/main/docs/windows-titlebar.md)。

- 每個工具列共用一個「…」收合入口，主視窗工具列的日期、整合、語言與配色設定也在其中。狀態列右側固定顯示符合窗格、全螢幕按鈕，縮放比例位於最右側；滑鼠移到比例上時，在狀態列上方顯示獨立的縮放比例工具列，移開後隱藏。縮圖標籤列最右側固定顯示目前縮圖大小，滑鼠移到數值上時，在標籤列下方顯示獨立的大小調整工具列，移開後隱藏。點擊數值按鈕才顯示數值輸入與重設按鈕。

- 視窗最小可縮至 **260 × 220 px**。
- 開啟資料夾、資料夾瀏覽、排序與設定工具位於主視窗頂部的獨立工具列，橫跨整個視窗。
- 主視窗、單圖及比圖共用工具列高度統一為 42，一般工具按鈕的懸停底色為 32×32，垂直置中後上下各保留 5 的空間，圖示維持 20×20；分頁清單小下拉按鈕為 20×32，收合面板使用相同按鈕尺寸。縮圖窗格工具列同為 42，其中分頁標籤列高度為 34 並垂直置中，主視窗工具列直接融入背景，尺寸皆為邏輯像素。
- 工具列與下方窗格直接銜接；移除窗格頂端及窗格工具列與內容之間重複的垂直留白。
- 縮圖窗格取得鍵盤焦點時會顯示完整的焦點外框；切換分頁或調整視窗大小時，外框仍保持可見，不會被標籤列背景蓋住。
- 拖曳縮圖窗格標籤列左側或單圖窗格工具列左側的點狀把手到視窗上、下、左、右邊緣，可調整兩窗格的排列與先後位置；拖曳分隔條可調整比例。窗格版面由所有標籤共用，切換標籤時不會改變。
- 資料夾標籤保留在縮圖窗格內，左側保留調整窗格排列的拖曳手把。主視窗工具列隨目前資料夾切換，不受縮圖窗格寬度影響。
- 標籤超出可見範圍時，左右捲動箭頭分別顯示於標籤列兩側；左右箭頭與標籤清單的向下箭頭採細線條樣式。
- 單圖工具列的「存檔／另存新檔」位於左側拖曳把手後方，自成一組；背景色按鈕位於所有圖片工具按鈕的最後方；符合窗格與全螢幕按鈕固定顯示於狀態列。比圖模式的共用工具列也採用相同排列。「取消比圖」與「同步操作」自成一組，只在比圖模式顯示。
- 單圖工具列省略檔名，檔名與未存檔標記統一顯示於底部狀態列；比圖工具列保留「比圖模式」標示。
- 將滑鼠停在按鈕或縮放控制上，可從提示查看已設定的快捷鍵；收合選單也會顯示對應按鍵。
- 淺色與深色配色的縮圖卡片皆採用獨立底色與細邊框，捲動時也能清楚辨識卡片邊界。
- 符合窗格、同步等狀態按鈕以底色表示啟用，圖示維持原本的顏色與線條粗細；滑鼠移入時底色會加深。
- 滑桿手把、目前標籤的底線，以及比圖作用中窗格的外框採用相同的主題強調色。
- 主視窗與單圖工具列放不下的工具會收進 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/more-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/more-light.png" width="34" height="34" alt="更多工具" title="更多工具"></picture>。
- 放寬視窗後，收起的工具會自動恢復。
- 縮圖會優先載入可見範圍，其餘在背景逐步製作。
- 縮圖使用共用的記憶體快取（上限 64 MiB），不另存縮圖檔案。
- 大型圖片只繪製可見範圍，使用共用的多級預覽快取（上限 128 MiB）。縮放與平移先顯示預覽，停止操作後在背景補上精細畫面；單圖、比圖與全螢幕共用此機制。原始解析度仍保留供編輯與存檔。
- Windows 的 UNC 路徑與網路磁碟機會在背景載入檔案清單、圖片與縮圖，傳輸資料使用共用的記憶體快取（上限 64 MiB），減少重複下載。每 5 秒在背景檢查更新；連線暫時失敗時保留目前內容。
- 大圖顯示改善為跨平台共用；上述網路磁碟最佳化目前僅啟用於 Windows。macOS 掛載於 `/Volumes/...` 的 SMB 磁碟仍使用一般讀取流程，尚未啟用這項網路最佳化。
- 調整窗格大小只重新排列縮圖，不會重新解碼所有圖片。
- 單圖與比圖共用狀態列的縮放控制；比圖時顯示目前選取圖片的比例，切換圖片時同步切換控制對象。縮圖窗格保留獨立的大小調整面板。
- 設定面板與視窗標題會顯示目前版本，例如 **PicView v0.1.46**；Windows 視窗標題供工作列與 Alt+Tab 使用。

### 瀏覽子資料夾

- 「顯示子資料夾」為所有分頁共用的設定；排序方式與方向則由各分頁獨立保存。

- 「顯示子資料夾」、「上一層資料夾」與「返回上一個資料夾」使用帶眼睛標記的圖示，並以分隔線自成一組。關閉「顯示子資料夾」時，另外兩個導覽按鈕會隱藏，收合選單中也不會出現。

- 排序方向以 A–Z／Z–A 與箭頭標示；「返回」與「上一層」使用黃色資料夾加箭頭的圖示，方便區分。

- 非比圖模式的主視窗工具列提供 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/subfolders-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/subfolders-light.png" width="34" height="34" alt="顯示子資料夾" title="顯示子資料夾"></picture>「顯示子資料夾」開關，預設開啟，關閉程式後會保存選擇。資料夾卡片排在圖片之前，以黃色資料夾圖示顯示，依目前排序方式排列。
- 只列出目前資料夾的直接子資料夾，不遞迴彙整其中的圖片，也不為資料夾掃描封面縮圖。
- 單擊資料夾卡片只選取，雙擊則在目前分頁進入該資料夾。選取後也可按 <kbd>Enter</kbd> 進入。資料夾卡片可用右鍵選單或快捷鍵複製、剪下、刪除與重新命名，但不參與圖片的多選、拖曳或比圖操作。
- 點擊 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-up-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-up-light.png" width="34" height="34" alt="上一層資料夾" title="上一層資料夾"></picture>「上一層資料夾」可回到父資料夾；點擊 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-back-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-back-light.png" width="34" height="34" alt="返回上一個資料夾" title="返回上一個資料夾"></picture>「返回上一個資料夾」可依此分頁本次開啟期間的瀏覽紀錄返回，並還原當時的選圖、縮放與捲動位置。視窗較窄時，這些工具可從「…」開啟。
- 比圖模式隱藏資料夾卡片與瀏覽工具，離開比圖後恢復原本的顯示設定。

### 開啟與拖放圖片


- 主視窗工具列右側的「…」選單提供顯示日期、檔案總管／Finder 整合、語言與配色設定。

- 開啟資料夾對話框預設顯示目前標籤資料夾的上一層；若沒有上一層，則顯示目前資料夾。
- 在縮圖上使用 <kbd>Ctrl</kbd> 點選切換個別選取、<kbd>Shift</kbd> 點選或 <kbd>Shift</kbd>+方向鍵選取連續範圍，或按 <kbd>Ctrl</kbd>+<kbd>A</kbd> 全選；macOS 以 <kbd>Command</kbd> 取代 <kbd>Ctrl</kbd>。也可在縮圖空白處拖曳框選，點擊空白處則取消選取。
- 可一次拖曳多張已選圖片到其他資料夾標籤，或拖到單圖／比圖窗格一次加入比圖。
- 跨標籤拖放依作業系統的拖曳動作複製或搬移檔案；遇到同名檔會詢問取代、保留兩者、略過或取消。同一資料夾的標籤之間則直接選取圖片。
- 拖曳切換標籤後，也可放進該標籤的縮圖區，預設搬移檔案；Windows／Linux 按住 <kbd>Ctrl</kbd>、macOS 按住 <kbd>Option</kbd> 則複製。

- 點擊 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-light.png" width="34" height="34" alt="開啟資料夾" title="開啟資料夾"></picture>，選擇要檢視的資料夾。
- 將資料夾或圖片檔案拖曳至視窗，也能開啟檢視。
- 新開啟的資料夾標籤沿用目前的窗格排列與比例；拖曳窗格或分隔條會同步調整所有標籤的版面。
- 按住縮圖或檔名拖曳，可將原始圖檔拖放至接受檔案的其他應用程式。
- 旋轉與鏡射只影響檢視畫面，不會修改圖檔。

### 檔案總管與 Finder 右鍵選單

- 點擊主視窗工具列「…」選單中的 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/shell-integration-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/shell-integration-light.png" width="34" height="34" alt="檔案總管與 Finder 整合" title="檔案總管與 Finder 整合"></picture>，直接開啟或關閉 Windows 檔案總管右鍵選單或 macOS Finder「服務」；預設關閉。啟用時按鈕會顯示強調色。
- **Windows**：在資料夾、資料夾空白處或支援的圖片檔上按右鍵，選擇「使用 PicView 開啟」。Windows 11 可能需要先選「顯示其他選項」。此設定只修改目前使用者的右鍵選單，不會變更預設開圖程式。

macOS 提供兩種不同的開啟方式，皆需使用放在 Applications 的封裝版 `PicView.app`：

| 方式 | Finder 右鍵選單位置 | 適用對象 | 如何啟用 |
| --- | --- | --- | --- |
| 打開檔案的應用程式 | 「打開檔案的應用程式 → PicView」 | 支援的圖檔：JPEG、PNG、WebP、BMP、GIF、TIFF、SVG、HEIC／HEIF、AVIF、JPEG XL、ICO、ICNS、PSD、TGA | 安裝並開啟 App 一次，由 macOS 註冊；不需開啟工具列整合按鈕 |
| Finder 服務 | 「服務 → 使用 PicView 開啟」 | 資料夾與支援的圖檔 | 在 App 內開啟工具列的 Finder 整合按鈕，安裝目前使用者的服務 |

- 關閉 Finder 整合按鈕只會移除「服務」項目；PicView 仍會出現在圖檔的「打開檔案的應用程式」清單。
- 註冊以上項目不會將 PicView 設為預設開圖程式。圖檔也可拖到 PicView 的 Dock 圖示開啟。
- 從 Python／uv 啟動無法註冊 App 的「打開檔案的應用程式」項目，也無法安裝內附的 Finder 服務。
- 從圖片啟動時，PicView 會開啟該圖片所在資料夾並選取該圖片；從資料夾啟動時會直接檢視資料夾。也可用 `picview "<資料夾或圖片路徑>"` 從命令列開啟。
- 若已有 PicView 視窗，從右鍵選單或命令列開啟路徑會交給該視窗，在新標籤檢視；沒有執行中的視窗時才啟動新視窗。

### 圖片與窗格工具

| 按鈕 | 操作 |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/rotate-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/rotate-light.png" width="34" height="34" alt="旋轉" title="旋轉"></picture> | 旋轉目前圖片 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-h-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-h-light.png" width="34" height="34" alt="水平鏡射" title="水平鏡射"></picture> | 水平鏡射目前圖片 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-v-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-v-light.png" width="34" height="34" alt="垂直鏡射" title="垂直鏡射"></picture> | 垂直鏡射目前圖片 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-light.png" width="34" height="34" alt="符合窗格" title="符合窗格"></picture> | 切換符合窗格與原始大小 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fullscreen-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fullscreen-light.png" width="34" height="34" alt="全螢幕" title="全螢幕"></picture> | 開啟目前圖片的全螢幕檢視 |

### 縮圖排序、日期與檔案操作

- 主視窗工具列的排序方式按鈕，在 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-name-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-name-light.png" width="34" height="34" alt="檔名排序" title="檔名排序"></picture> **檔名（自然排序）** 與 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-date-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-date-light.png" width="34" height="34" alt="修改時間排序" title="修改時間排序"></picture> **修改時間** 間切換，只影響目前標籤。
- 旁邊的排序方向按鈕，在 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-ascending-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-ascending-light.png" width="34" height="34" alt="順向排序" title="順向排序"></picture> **順向** 與 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-descending-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-descending-light.png" width="34" height="34" alt="逆向排序" title="逆向排序"></picture> **逆向** 間切換；修改時間順向為舊到新，逆向為新到舊。排序不會切換目前圖片或重設檢視狀態。
- 主視窗工具列「…」選單中的 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/modified-visible-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/modified-visible-light.png" width="34" height="34" alt="顯示修改日期時間" title="顯示修改日期時間"></picture> 切換 **顯示修改日期時間**，立即套用到所有標籤，並保留至下次開啟程式；新開與複製標籤也沿用此全域設定。
- 縮圖卡片底部預設顯示本機時間的修改日期時間；卡片太窄時，將滑鼠停在日期上可查看完整時間。
- 各標籤獨立保存排序方式與方向，複製標籤及重開程式時也會保留。新增或修改檔案後，排序與日期會自動更新。
- 在縮圖卡片按滑鼠右鍵，選 **複製** 可將原始圖檔複製到剪貼簿，再貼至其他應用程式或資料夾；只選一張圖片時，同時提供圖片內容，可直接貼到 Claude Code 等只接受圖片的應用程式。
- 右鍵選單另提供 **剪下**、**貼上**、**複製路徑**、**重新命名**、**刪除**、**永久刪除** 與 **在檔案總管中顯示**；在縮圖空白處按右鍵，可 **貼上**、**新增資料夾**、**全選** 與 **重新整理**；在資料夾卡片按右鍵，可在新標籤開啟，或直接貼上到該資料夾。
- **貼上** 會把剪貼簿中的檔案與資料夾放進目前資料夾，可與 Windows 檔案總管互相複製、剪下與貼上。貼回同一資料夾時自動加上「(2)」等編號；目標已有同名檔案時，可選擇取代、保留兩者、略過或取消，並可套用到其餘同名項目。同名資料夾不提供取代。
- **刪除** 會移到資源回收筒；無法使用資源回收筒時（例如部分網路磁碟），會先詢問是否永久刪除。全螢幕時只刪除目前顯示的圖片。
- 刪除、搬移或重新命名有未存檔修改的圖片前，會先詢問是否儲存。這些檔案操作無法用 **Ctrl+Z** 復原。
- 右鍵選單的 **內容** 在 Windows 開啟檔案總管原生內容視窗；其他平台或系統視窗無法開啟時，顯示檔名、類型、位置、大小、修改時間、圖片尺寸，以及可取得的建立時間。
- 主視窗工具列空間不足時，可從 **⋯ 更多工具** 操作排序與日期顯示按鈕。

### 支援格式

- 點陣圖片：JPEG、PNG、WebP、BMP、GIF、TIFF。
- 其他格式：HEIC／HEIF、AVIF、JPEG XL、ICO、ICNS、PSD（僅合併後的圖像）、TGA、DDS、PBM／PGM／PPM／PNM。
- 可檢視並存檔的新格式：HEIC／HEIF、AVIF、JPEG XL、TGA；其餘為僅檢視，存檔時會請你選擇其他格式。尚不支援相機 RAW。
- 向量圖片：靜態 SVG。
- SVG 保留透明背景，縮放時會依顯示尺寸重新繪製。
- SVG 支援比圖、旋轉、鏡射及全螢幕。
- SVG 動畫目前以靜態畫面顯示。

### 資料夾監看與自動更新

- 所有已開啟的資料夾都會自動監看檔案變更。
- 新增圖檔：自動加入縮圖窗格，保留目前檢視的圖片。
- 修改圖檔：自動更新縮圖、單圖及全螢幕畫面。
- 更新時保留縮放、旋轉、鏡射與捲動位置。
- 檔案尚未寫完時，先保留上一版完整畫面。
- 目前圖片被刪除：底部顯示通知，並移到排序中的下一張。
- 最後一張被刪除：回到第一張；資料夾清空時，清除大圖。
- 背景標籤的圖片被刪除：標籤顯示 **●**，切回後顯示通知。
- 背景標籤的動畫會暫停。

### 多資料夾標籤

- 點擊主視窗工具列的 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-light.png" width="34" height="34" alt="開啟資料夾" title="開啟資料夾"></picture>，在新標籤開啟資料夾。
- 標籤列最右側的 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/tab-list-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/tab-list-light.png" width="34" height="34" alt="選取標籤" title="選取標籤"></picture> 展開所有標籤的下拉清單，依標籤順序排列，可直接選取要切換的標籤；勾選標記表示目前標籤。
- 清單顯示完整標籤名稱，將滑鼠停在項目上可查看資料夾完整路徑。
- 一次拖入多個資料夾，會逐一開啟標籤。
- 同一資料夾可開啟多個標籤，各自選圖，方便比較不同圖片。
- 在標籤上按右鍵 → **複製標籤**，在原標籤旁建立副本。
- 副本會保留原標籤的選圖與檢視狀態。
- 比圖模式中，複製已加入的標籤，副本也會加入比圖。
- 沿標籤列拖曳可調整順序；將標籤往下拖到單圖窗格可加入比圖。
- 單擊標籤會在放開滑鼠時切換；拖曳標籤時維持原本檢視的資料夾。
- 空間不足時先收合次要工具；標籤過多時可水平捲動，長名稱會省略顯示。
- 選取底線會在左右捲動箭頭前裁切，不會從箭頭下方露出；淺色與深色配色皆適用。
- 左右捲動箭頭固定在標籤列兩端，統一採用細線角括號樣式，與右側的下拉箭頭一致。
- 新增、切換或調整視窗大小後，目前標籤會自動保持可見。
- 點擊標籤的關閉按鈕可關閉；關閉最後一頁後，會保留空白標籤。
- 各標籤獨立保留選圖、縮放、旋轉、鏡射、捲動與縮圖大小；窗格布局共用。
- 語言與配色由所有標籤共用。
- 重開程式會還原所有標籤、順序與目前標籤。
- 暫時不存在的資料夾會保留標籤，重新出現後自動恢復。
- 標籤快捷鍵請見下方「鍵盤快捷鍵」。

### 比較圖片

- 單圖窗格底部狀態列顯示目前圖片的檔名、像素尺寸、格式、檔案大小與資料夾內的序號；比圖模式會跟隨作用中的圖片。各項資訊之間以與工具列相同風格的細分隔線區隔；滑鼠停留可查看完整路徑與資訊，通知訊息結束後會恢復顯示圖片資訊。比圖模式下，工具列、圖片區與狀態列包在同一個圓角框內，圖片圓角框與它們之間留有 4 的間距；單圖、縮圖與比圖窗格的白邊統一為 2。

- 將標籤或縮圖拖到單圖窗格，會保留原窗格並加入拖入的圖片，立即開始比圖。
- 繼續拖到任一比圖窗格，可依拖入順序加入更多窗格；各窗格平均分配空間，過小時會停止加入。
- 多選縮圖拖入單圖或比圖窗格時，每張圖片都會加入比圖，不會在縮圖窗格增加標籤。
- 多檔拖入會略過比圖中已顯示的圖片；拖曳縮圖停留在其他標籤上時，會自動切換該標籤。
- 拖入圖片載入期間，半透明遮罩與轉圈提示顯示處理狀態；點陣圖在背景解碼。
- 拖曳縮圖停留在標籤列的左右箭頭上時，標籤列會持續捲動，方便移到目前看不到的標籤。
- 再拖入已在比圖中的縮圖，會在比圖窗格建立獨立檢視，不增加縮圖標籤；切換這些窗格時，同一資料夾的標籤會顯示對應圖片的縮圖選取狀態。
- 按住比圖中的圖片或窗格標題拖向另一窗格，可調整比較順序；圖片預覽會跟隨滑鼠，虛線空位標示插入位置，其他圖片即時移動預覽順序，放開滑鼠便完成排序。拖到目標窗格前半或後半可分別放在目標之前或之後。
- 縮圖與單圖窗格上下排列時，比圖中的圖片左右並排；兩窗格左右排列時，比圖中的圖片上下排列。
- 切換目前選中的比圖窗格或標籤時，外層的縮圖與單圖版面維持不變；離開比圖後也保留當下版面。
- 比圖模式下開啟全螢幕會顯示所有比圖圖片；寬畫面左右並排，直向畫面上下排列，螢幕邊緣與窗格之間留有空隙。預設各圖片縮至可用空間，不放大超過原尺寸。作用中的圖片窗格會以柔和的主題焦點色外框標示；點擊窗格或按 <kbd>Tab</kbd>／<kbd>Shift</kbd>+<kbd>Tab</kbd> 即可切換，也可開啟同步操作。
- 切換到各標籤，從縮圖選擇該資料夾要比較的圖片。
- 比較窗格共用上方工具列。
- 比圖時共用工具列顯示「比圖模式」，各圖片窗格各自顯示檔名，工具列使用淡色背景；比圖區外框只在取得輸入焦點時以對應深淺主題的柔和色彩標示，與縮圖窗格互斥。個別圖片的外框則標示目前作用中的比圖圖片。
- 切換比圖圖片時維持符合窗格狀態，並在版面配置完成後一次更新畫面，避免工具列搬移或捲動軸短暫出現造成閃動。
- 圖片放大至可捲動時，按住左鍵拖曳圖片可平移檢視區域；比圖窗格仍可拖曳標題調整順序。
- 點選縮圖或單圖窗格後，外框會標示輸入焦點。<kbd>+</kbd>／<kbd>-</kbd> 或 <kbd>Ctrl</kbd>+<kbd>+</kbd>／<kbd>Ctrl</kbd>+<kbd>-</kbd> 調整該窗格的縮圖大小或圖片比例，<kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> 還原預設大小或圖片原尺寸；縮放加減鍵在 macOS 使用 <kbd>Command</kbd>。按住 <kbd>Ctrl</kbd>（macOS 也可用 <kbd>Command</kbd>）滾動滑鼠滾輪也可縮放。
- 全螢幕單圖與比圖也支援拖曳平移、縮放快捷鍵與修飾鍵加滾輪，並使用一致的扁平捲軸。全螢幕比圖的縮放作用於目前選取的圖片。
- 啟動後預設將輸入焦點放在縮圖窗格。輸入焦點框線維持 2px，淺色模式使用淡藍色（`#ADD6FF`），深色 EVA 模式使用柔和灰紫色（`#806994`）。全螢幕下可按 <kbd>Ctrl</kbd>+<kbd>0</kbd> 切換目前圖片的符合畫面狀態。
- 共用單圖工具列的「取消比圖」按鈕可一次結束整個比圖模式。
- 點擊圖片窗格，會選取該窗格、切換到對應標籤與縮圖，並將共用工具列指向該窗格；選中窗格會顯示重點色外框。
- 比圖時按 <kbd>Tab</kbd> 可依比圖順序循環選取窗格，按 <kbd>Shift</kbd>+<kbd>Tab</kbd> 可反向切換。
- 離開比圖時，切換到比圖順序最後一個資料夾，並保留當下的窗格版面。
- 使用方向鍵、<kbd>Home</kbd>／<kbd>End</kbd>、<kbd>Page Up</kbd>／<kbd>Page Down</kbd>、<kbd>Space</kbd> 或 <kbd>Backspace</kbd> 切換圖片時，只操作選中窗格所屬的資料夾。
- 預設各窗格可獨立縮放、旋轉、鏡射及捲動；比圖背景色一律套用到所有參與比圖的圖片，不受同步開關影響。
- 點擊比圖共用工具列的 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sync-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sync-light.png" width="34" height="34" alt="同步操作" title="同步操作"></picture>，開啟時先以目前選取圖片的實際縮放比例對齊所有比圖圖片，之後同步旋轉、鏡射、縮放、符合窗格，以及水平與垂直捲動。不同尺寸的圖片會依捲動比例對齊；再次點擊恢復獨立操作。
- 比較中的背景圖片也會即時更新。
- 點擊各比圖窗格右上角的關閉按鈕可將該圖片移出比圖；剩下一張時自動回到一般檢視，並在縮圖窗格選取最後保留的圖片。

### 縮放與縮圖大小

- 圖片未超出窗格時，以原始大小 **100%** 顯示。
- 較大的圖片會自動縮放至符合窗格。
- Fit、100% 與放大顯示時，圖片區域四周固定保留 4px 的底色留白；捲動後仍保留間距，方便辨識圖片與工具列的邊界。
- 點擊 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-light.png" width="34" height="34" alt="符合窗格" title="符合窗格"></picture>，切換符合窗格與原始大小。
- 拖曳縮放滑桿，或按 <kbd>+</kbd> / <kbd>-</kbd>，調整顯示比例。
- 按 <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> 回到 **100%**。
- 全螢幕預設只將超出螢幕的圖片等比例縮小；小圖維持原尺寸並置中，螢幕邊緣留有空隙。浮動工具列可旋轉、鏡射、切換背景色、符合畫面與縮放；拖曳左側把手可移動工具列，放大後可捲動檢視。
- 離開全螢幕後保留原本窗格的縮放、旋轉與鏡射設定。
- 點擊縮放比例或縮圖大小數值，輸入精確的縮放百分比或縮圖大小。
- 在數值輸入視窗按 <kbd>Enter</kbd> 套用。
- 按 <kbd>Esc</kbd> 或點擊視窗外部取消。
- 點擊重設按鈕，還原 **100%** 縮放或 **140 px** 縮圖大小。

### 透明圖片的背景色

- 按 **Alt+B** 也可展開面板，預先聚焦目前顏色。用方向鍵選色、**Enter／空白鍵** 套用、**Esc** 取消；**Tab／Shift+Tab** 可依序移動，**Home／End** 可跳至首尾。單圖、比圖與全螢幕皆支援。
- 點擊單圖工具列的 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/background-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/background-light.png" width="34" height="34" alt="圖片背景色" title="圖片背景色"></picture>，展開背景色面板。
- 選擇 **預設（跟隨主題）**，沿用目前配色主題的圖片背景。
- 可改選白、黑、灰、淺灰、米、淺藍、淺綠或淺粉色，讓透明圖片的細節更容易辨識。
- 另提供深灰、灰藍、深藍、深綠、深紫、深紅、深棕與深青色背景，方便檢視淺色圖片。
- 16 種背景色以四欄色塊排列，顏色名稱以滑鼠提示顯示；「預設」保留文字，底色反映目前主題的預設背景色。
- 背景色按鈕直接顯示目前背景顏色，並隨選色或主題更新。背景色立即套用到單圖與全螢幕；比圖時套用到所有參與比圖的圖片，不會修改圖檔或縮圖背景。
- 各標籤保留背景設定，複製標籤與重開程式會保留選擇；比圖時選擇背景色會同時更新所有參與比圖的圖片。
- 工具列空間不足時，可從 **⋯ 更多工具** 開啟背景色面板。

### 鍵盤快捷鍵

| 操作 | 快捷鍵 |
| --- | --- |
| 上一張圖片 | <kbd>Left</kbd>（左方向鍵）、<kbd>Page Up</kbd> 或 <kbd>Backspace</kbd> |
| 下一張圖片 | <kbd>Right</kbd>（右方向鍵）、<kbd>Page Down</kbd> 或 <kbd>Space</kbd>（空白鍵） |
| 上一列／下一列縮圖 | <kbd>Up</kbd>（上方向鍵）／<kbd>Down</kbd>（下方向鍵） |
| 第一張／最後一張圖片 | <kbd>Home</kbd> / <kbd>End</kbd> |
| 切換符合窗格（Fit） | <kbd>Ctrl</kbd>+<kbd>0</kbd> |
| 回到 100%／還原縮圖大小 | <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> |
| 切換裁切工具 | <kbd>Alt</kbd>+<kbd>C</kbd> |
| 切換裁剪接合工具 | <kbd>Alt</kbd>+<kbd>J</kbd> |
| 順時針旋轉 | <kbd>Alt</kbd>+<kbd>R</kbd> |
| 上下／左右鏡射 | <kbd>Alt</kbd>+<kbd>V</kbd> / <kbd>Alt</kbd>+<kbd>H</kbd> |
| 開啟背景色面板 | <kbd>Alt</kbd>+<kbd>B</kbd> |
| 切換馬賽克工具 | <kbd>Alt</kbd>+<kbd>M</kbd> |
| 開啟全螢幕 | <kbd>F11</kbd> |
| 關閉全螢幕 | <kbd>Esc</kbd> |
| 開啟資料夾 | 系統的「開啟」快捷鍵 |
| 在新標籤開啟資料夾 | <kbd>Ctrl</kbd>+<kbd>T</kbd> |
| 關閉目前標籤 | <kbd>Ctrl</kbd>+<kbd>W</kbd> |
| 下一個／上一個標籤（循環切換） | <kbd>Ctrl</kbd>+<kbd>Tab</kbd> / <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Tab</kbd>，或 <kbd>Ctrl</kbd>+<kbd>Page Down</kbd> / <kbd>Ctrl</kbd>+<kbd>Page Up</kbd> |
| 切換到第 1～8 個標籤 | <kbd>Ctrl</kbd>+<kbd>1</kbd>～<kbd>Ctrl</kbd>+<kbd>8</kbd> |
| 切換到最後一個標籤 | <kbd>Ctrl</kbd>+<kbd>9</kbd> |
| 重新開啟剛關閉的標籤 | <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd>（還原位置與檢視狀態，保留最近 20 筆，限本次執行） |
| 將選取的檔案複製到剪貼簿 | <kbd>Ctrl</kbd>+<kbd>C</kbd>（Windows / Linux）、<kbd>Command</kbd>+<kbd>C</kbd>（macOS） |
| 剪下／貼上檔案 | <kbd>Ctrl</kbd>+<kbd>X</kbd> / <kbd>Ctrl</kbd>+<kbd>V</kbd> |
| 刪除（移到資源回收筒） | <kbd>Delete</kbd>；macOS 也可用 <kbd>Command</kbd>+<kbd>Backspace</kbd> |
| 永久刪除 | <kbd>Shift</kbd>+<kbd>Delete</kbd> |
| 重新命名 | <kbd>F2</kbd> |
| 新增資料夾 | <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>N</kbd> |
| 複製檔案路徑 | <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> |
| 重新整理 | <kbd>F5</kbd> |
| 內容 | <kbd>Alt</kbd>+<kbd>Enter</kbd> |
| 進入選取的資料夾 | <kbd>Enter</kbd> |
| 上一層資料夾／返回上一個資料夾 | <kbd>Alt</kbd>+<kbd>Up</kbd> / <kbd>Alt</kbd>+<kbd>Left</kbd> |

- macOS 的新增、關閉、數字切換與重新開啟標籤，以及上表的檔案操作：使用 <kbd>Command</kbd> 取代 <kbd>Ctrl</kbd>。
- 前後切換標籤也支援系統預設快捷鍵。

### 語言

- 展開主視窗工具列右側「…」選單，點擊語言項目，依序切換 **跟隨系統 → 中文 → 英文**。
- 圖示依序為 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-system-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-system-light.png" width="34" height="34" alt="語言跟隨系統" title="語言跟隨系統"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-zh-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-zh-light.png" width="34" height="34" alt="中文" title="中文"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-en-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-en-light.png" width="34" height="34" alt="英文" title="英文"></picture>。
- 預設跟隨系統：中文系統顯示中文，其餘顯示英文。
- 重開程式會保留語言選擇。

### 配色

- 展開主視窗工具列右側「…」選單，點擊配色項目，依序切換 **跟隨系統 → 淺色 → 深色**。
- 圖示依序為 <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-system-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-system-light.png" width="34" height="34" alt="配色跟隨系統" title="配色跟隨系統"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-light-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-light-light.png" width="34" height="34" alt="淺色" title="淺色"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-dark-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-dark-light.png" width="34" height="34" alt="深色" title="深色"></picture>。
- 預設為 **跟隨系統**。
- 深色介面採初號機風格：深紫色窗格、螢光綠選取提示與滑桿，以及少量橘色工具點綴。
- 切換配色時會先更新目前看得到的縮圖卡片；其他卡片在捲入畫面或切換到該標籤時更新。
- 圖片本身的顏色不會改變。

## 授權

PicView 採用 **GNU General Public License 第 3 版或更新版本**（`GPL-3.0-or-later`）授權。完整條款見 [LICENSE](https://github.com/codemee/picview/blob/main/LICENSE)。

- Windows：按 <kbd>Alt</kbd>+<kbd>Space</kbd> 開啟系統功能表，再選 **關於 PicView**。
- macOS：從螢幕頂端的 **PicView → 關於 PicView** 應用程式選單開啟。
- 「關於」顯示目前版本、授權全文與專案／下載連結，也列出 Qt 版本及目前介面樣式，方便確認不同執行環境的外觀差異。
