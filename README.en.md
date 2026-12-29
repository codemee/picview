# PicView

An image folder viewer built with Qt, focused on **fast loading** and **image comparison**.

[繁體中文](https://github.com/codemee/picview/blob/main/README.md)

## Highlights

### Fast loading

- Load the current image and prioritize visible thumbnails while the rest load progressively in the background, reducing the wait when opening a folder.
- Keep thumbnails in memory for reuse across tabs and layout changes, avoiding repeated decoding without saving thumbnail files to disk.

### Image comparison

- Drag a tab or thumbnail onto the image pane to compare images across folders or within the same folder.
- Select images, zoom, rotate, mirror, and scroll each comparison pane independently to inspect details and differences.

## Install and run

### Desktop downloads

- Windows uses a stable PicView taskbar identity and a multi-size icon. The artwork has less transparent padding and is about 14% larger to better match other taskbar icons. If an existing pinned shortcut still shows an old icon after updating, unpin it and pin the new PicView window again.

- Download desktop builds from [GitHub Releases](https://github.com/codemee/picview/releases) when attached to a release. Python and uv are not required.
- **Windows x64**: extract `PicView-<version>-windows-x64.zip`, keep the entire **PicView** folder, and run `PicView.exe` inside it. Close the app before replacing the whole folder for an update. If you move the folder, re-enable File Explorer context-menu integration.
- The folder build avoids extraction on every launch. When PicView is already open, file-open requests are forwarded before loading the full interface. See the [same-machine startup measurements](https://github.com/codemee/picview/blob/main/docs/STARTUP_PERFORMANCE.md).
- **macOS Apple Silicon**: open `PicView-<version>-macos-arm64.dmg`, then drag **PicView.app** into **Applications**.
- Desktop builds currently have no Windows publisher signature or Apple Developer ID notarization, so the operating system may prompt or block the first launch.

### With uv

- Requires [uv](https://docs.astral.sh/uv/getting-started/installation/) and a graphical desktop. PicView is developed and tested on Windows.
- Run without a permanent tool installation:

  ```powershell
  uvx picview
  ```

- Install as a command-line tool, then launch:

  ```powershell
  uv tool install picview
  picview
  ```

- Upgrade an installed copy:

  ```powershell
  uv tool upgrade picview
  ```

- Check the version:

  ```powershell
  picview --version
  # Or without installing:
  uvx picview --version
  ```

## Run from source

From the project directory, run:

```powershell
uv run picview
```

When launched through Python/uv on macOS, the Dock uses the PicView icon, but the application menu may still be named Python. Use the desktop `PicView.app` for the full application name and icon. macOS uses a separate icon with its own rounded-square background (824px of the 1024px canvas, following Apple's icon template) so the Dock size matches other apps and macOS does not add a gray backing plate. The packaged `PicView.app` does not override the Dock icon at runtime, so it uses the same `.icns` whether running or not. The packaged `PicView.app` does not override the Dock icon at runtime, so it uses the same `.icns` whether running or not.

## Usage

### Crop and mosaic images

| Tool | Icon | Shortcut |
| --- | --- | --- |
| Crop | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/crop-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/crop-light.png" width="34" height="34" alt="Crop"></picture> | Alt+C |
| Cut and join | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/splice-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/splice-light.png" width="34" height="34" alt="Cut and join"></picture> | Alt+J |
| Mosaic | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mosaic-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mosaic-light.png" width="34" height="34" alt="Mosaic"></picture> | Alt+M |
| Save | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-light.png" width="34" height="34" alt="Save"></picture> | Ctrl+S |
| Save As | <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-as-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/save-as-light.png" width="34" height="34" alt="Save As"></picture> | Ctrl+Shift+S |

- Outside comparison mode, click “Crop image” in the image toolbar and drag any of the eight corner or edge handles to adjust the crop. While dragging, the full image remains visible with discarded areas faded; releasing the mouse hides those areas. Look in “…” if the tool is collapsed.
- Use **Alt+C** to toggle crop and **Alt+J** to toggle cut and join. Rotation now uses **Alt+R**.
- Click the crop tool again to hide the handles and view the result. **Ctrl+Z** undoes cropping, rotation, and mirroring one step at a time; **Ctrl+Y** redoes them. Each handle drag counts as one step.
- Cropping also applies to full-screen viewing and supports rotation, mirroring, SVG, and GIF. Entering comparison mode closes the crop handles.
- The image toolbar provides Save (**Ctrl+S**) and Save As (**Ctrl+Shift+S**), saving edits at source resolution regardless of viewing zoom. Save As switches the current document to the new file. On macOS use Command instead of Ctrl and Command+Shift+Z to redo.
- PNG, GIF, WebP, and TIFF retain multiple frames. Other formats (such as JPEG, BMP, HEIC, and AVIF) save the current frame, with a warning before conversion. SVG sources can retain vector content when saved as SVG or be exported as bitmaps. JPEG fills transparency with white.
- An asterisk beside the filename in the status bar indicates unsaved edits. Changing images, folders, or tabs, closing a tab, or quitting prompts to Save, Discard, or Cancel. Comparison panes retain independent edit states.
- Click Mosaic or press **Alt+M**, then drag a rectangle on the image and release to pixelate it. Repeat to cover additional regions; each rectangle is one undo step. Press **Alt+M** again to leave the tool. **Esc** cancels the current rectangle or leaves the tool when no selection is in progress.
- Mosaic works outside comparison mode in the image pane and full screen, and is mutually exclusive with cropping. Use **Ctrl+Z/Ctrl+Y** to undo/redo, then Save or Save As to write the result. Animations apply the effect to every frame. SVG files containing mosaic edits are saved with embedded raster content.
- Cut and join removes a strip and joins the remaining sides, leaving a 12 px white gap at the join by default (no gap when the strip touches an image edge). The down arrow beside the tool button opens an options panel:
  - **Gap width**: 0–200 px, default 12 px.
  - **Draw two parallel wavy lines**: draws two parallel wavy lines in the gap with white space between them; set the **wave amplitude** (capped by the gap width) and the **wave color**.
  - **Restore defaults**: resets all of the above. Options are kept per pane and are not saved between launches; full screen uses the pane's settings.
- How to drag: drag left/right to select a full-height column strip, or up/down for a full-width row strip. The translucent preview switches direction as you drag; release to apply. Clicking or selecting the entire image makes no change.
- Repeat to remove more strips; each splice is one undo step. Supports source-resolution saving, every animation frame, and full screen. **Esc** cancels the current selection or leaves the tool if none is active. Available outside comparison mode and mutually exclusive with crop and mosaic. Edited SVGs use embedded raster content.

### Window and toolbars

- On Windows and macOS, the top toolbar also serves as the title bar. Press and drag empty space to move the window or double-click it to maximize or restore. A single click in empty space does not start a window move, keeping tool-button hover and clicks working normally. Minimize, maximize/restore, and close buttons stay on the right, with edge resizing and Windows 11 Snap Layout support. On macOS the native traffic-light buttons stay and the toolbar extends into the title bar, adjusting for full screen; Linux retains its native title bar.
- The Windows application icon sits outside the toolbar on its left at 24×24, with 9 of layout spacing above and below. The toolbar is vertically centered beside it in a 42-high top row (all dimensions are logical pixels). Caption hover backgrounds fill the row height: red with a white cross for Close, and the same gray for Minimize and Maximize/Restore. The main window's “…” settings panel shows the current version at the bottom. See the [Title bar implementation notes (Chinese)](https://github.com/codemee/picview/blob/main/docs/windows-titlebar.md).

- Each toolbar has one shared “…” overflow button, including thumbnail date display, integration, language, and theme settings. Fit and full screen remain visible in the status bar, followed by the zoom percentage at the far right. Hovering over the percentage shows a separate zoom toolbar above the status bar. The current thumbnail size remains visible at the far right of the tab row. Hovering over it opens a separate size toolbar below the row; moving away hides it. Click the value button to reveal numeric input and reset.

- Resize the window down to **260 × 220 px**.
- Open folder, folder navigation, sorting, and settings use a separate full-width toolbar at the top of the main window.
- The main window, single-image, and shared comparison toolbars are all 42 high, with 32×32 tool-button hover backgrounds centered vertically with 5 of space on each side; icons remain 20×20. The tab-list dropdown uses 20×32, and overflow panels use the same button dimensions. The thumbnail pane toolbar is also 42 high, with the 34-high tab strip centered inside it, and the main window toolbar blends directly into the window background. All dimensions are logical pixels.
- Panes sit directly below the toolbar, with redundant vertical spacing removed above pane toolbars and between those toolbars and their content.
- The thumbnail pane shows a complete outline when it has keyboard focus. The outline stays visible across tab switches and window resizes, above the tab-strip background.
- Drag the dotted handle to the left of the thumbnail tabs or the image toolbar to a top, bottom, left, or right window edge to arrange the panes and choose their order. Drag the divider to resize them. The pane layout is shared across tabs and stays fixed when switching tabs.
- Folder tabs remain inside the thumbnail pane, with a drag handle on the left for arranging the panes. The main window toolbar follows the active folder and is independent of the thumbnail pane width.
- When tabs overflow, scroll arrows appear at opposite ends of the tab bar. Both scroll arrows and the tab-list dropdown use thin chevrons.
- Save and Save As form a separate group immediately after the left drag handle. Background color is the last image tool button. Fit and full screen remain visible in the status bar. The shared comparison toolbar uses the same order, with end-comparison and sync controls in a separate group visible only in comparison mode.
- The single-image toolbar omits the filename; the filename and unsaved marker appear in the bottom status bar. The comparison toolbar keeps its “Comparison mode” label.
- Hover over buttons or zoom controls to see their assigned keyboard shortcuts. The overflow menu also shows the corresponding keys.
- Thumbnail cards use distinct backgrounds and thin borders in both light and dark themes, keeping their boundaries visible while scrolling.
- Toggle tools such as sync and fit-to-pane use a background to indicate their active state. Icons keep their original color and stroke width; the background deepens on hover.
- The slider handles, active tab underline, and selected comparison pane border share the theme accent color.
- Tools that no longer fit move into <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/more-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/more-light.png" width="34" height="34" alt="More tools" title="More tools"></picture> on the main window and image toolbars.
- Widen the window to restore the hidden tools automatically.
- Visible thumbnails load first; the rest are decoded progressively in the background.
- Thumbnails use a shared memory cache (up to 64 MiB), with no thumbnail files saved to disk.
- Large images render only the visible region using a shared multiresolution preview cache (up to 128 MiB). Zooming and panning show a preview immediately, then refine it in the background when interaction stops. Image panes, comparison, and full screen share this mechanism; editing and saving retain the native resolution.
- Windows UNC paths and mapped network drives load file lists, images, and thumbnails in the background. A shared memory cache (up to 64 MiB) reuses downloaded file data. Changes are checked in the background every 5 seconds; temporary connection failures retain the current contents.
- Large-image rendering improvements are shared across platforms. The network-drive optimizations above currently activate only on Windows; SMB shares mounted under `/Volumes/...` on macOS still use the standard loading path.
- Resizing panes rearranges existing thumbnails without decoding every image again.
- The status bar shows the current image zoom percentage. Hover over the percentage to show a separate zoom toolbar above the status bar; moving away hides it. In comparison mode, the status controls follow the selected image. The thumbnail pane keeps its own size panel.
- The settings panel and window title show the current version, for example **PicView v0.1.46**. On Windows, the window title remains available in the taskbar and Alt+Tab.

### Browse subfolders

- Show subfolders is shared across all tabs; each tab saves its own sort method and direction.

- Show subfolders, Parent folder, and Back to previous folder use eye badges and form a separate toolbar group. Turning off Show subfolders hides the two navigation buttons from both the toolbar and its overflow panel.

- Sort direction uses A–Z/Z–A with an arrow. Back and parent-folder controls use arrows over yellow folders to distinguish navigation from sorting.

- Outside comparison mode, the main window toolbar offers a <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/subfolders-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/subfolders-light.png" width="34" height="34" alt="Show subfolders" title="Show subfolders"></picture> **Show subfolders** toggle, enabled by default and remembered after closing the app. Yellow folder cards appear before images and follow the current sort order.
- Only direct subfolders are listed. Images are not collected recursively, and folders are not scanned for cover thumbnails.
- Single-click a folder card to select it; double-click to open it in the current tab. You can also press <kbd>Enter</kbd> to open the selected folder. Folder cards can be copied, cut, deleted, and renamed from the context menu or with shortcuts, but are excluded from image multiselection, dragging, and comparison.
- <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-up-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-up-light.png" width="34" height="34" alt="Parent folder" title="Parent folder"></picture> **Parent folder** opens the folder one level up. <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-back-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-back-light.png" width="34" height="34" alt="Back to previous folder" title="Back to previous folder"></picture> **Back to previous folder** follows this tab's browsing history for the current session, restoring the selected image, zoom, and scroll position. In narrow windows, these tools are available from **…**.
- Comparison mode hides folder cards and navigation controls. Leaving comparison restores the previous display setting.

### Open and drag images


- The main window toolbar's right-side “…” menu contains date display, Explorer/Finder integration, language, and theme controls.

- The folder picker starts in the active tab's parent folder, or the folder itself when it has no parent.
- Use <kbd>Ctrl</kbd>-click to toggle individual thumbnails, <kbd>Shift</kbd>-click or <kbd>Shift</kbd>+arrow keys to select a range, or <kbd>Ctrl</kbd>+<kbd>A</kbd> to select all. Use <kbd>Command</kbd> instead of <kbd>Ctrl</kbd> on macOS. Drag across empty thumbnail space to select an area, or click empty space to clear the selection.
- Drag multiple selected images to another folder tab, or onto an image pane to compare them together.
- Cross-tab drops copy or move files according to the operating system's drag action. Name collisions prompt to replace, keep both, skip, or cancel. Tabs for the same folder simply select the image.
- After hovering to activate a tab, drop into its thumbnail area to move files. Hold <kbd>Ctrl</kbd> on Windows/Linux or <kbd>Option</kbd> on macOS to copy instead.

- Click <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-light.png" width="34" height="34" alt="Open folder" title="Open folder"></picture> to choose a folder to view.
- Drop a folder or image file onto the window to open it.
- A newly opened folder tab inherits the current pane order and split ratio. Dragging a pane or divider updates the layout shared by all tabs.
- Drag a thumbnail or its filename to send the original file to another application that accepts file drops.
- Rotation and mirroring only affect the view; they do not modify image files.

### File Explorer and Finder context menus

- Click <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/shell-integration-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/shell-integration-light.png" width="34" height="34" alt="File Explorer and Finder integration" title="File Explorer and Finder integration"></picture> in the main window toolbar settings menu to toggle the Windows File Explorer command or macOS Finder Services command. It is off by default; the active button uses the accent color.
- **Windows:** Right-click a folder, a folder background, or a supported image and choose **Open in PicView**. On Windows 11, the command may be under **Show more options**. It registers only for the current user and does not change the default image viewer.

macOS provides two separate ways to open items. Both require the packaged `PicView.app` in Applications:

| Method | Finder context-menu location | Supported items | How to enable |
| --- | --- | --- | --- |
| Open With | **Open With → PicView** | Supported images: JPEG, PNG, WebP, BMP, GIF, TIFF, SVG, HEIC/HEIF, AVIF, JPEG XL, ICO, ICNS, PSD, TGA | Install and launch the App once for macOS to register it; the toolbar integration toggle is not required |
| Finder Services | **Services → Open in PicView** | Folders and supported images | Turn on the toolbar’s Finder integration toggle to install the service for the current user |

- Turning off Finder integration removes only the Services command. PicView remains in the image’s Open With list.
- Registering these commands does not make PicView the default image viewer. You can also drop images onto its Dock icon.
- Running through Python/uv cannot register the App’s Open With entry or install its bundled Finder service.
- Opening an image selects it in its containing folder; opening a folder views that folder. You can also run `picview "<folder-or-image-path>"` from a terminal.
- When PicView is already running, a context-menu or command-line path opens in that window as a new tab. Otherwise, PicView starts a new window.

### Image and pane tools

| Button | Action |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/rotate-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/rotate-light.png" width="34" height="34" alt="Rotate" title="Rotate"></picture> | Rotate the current image |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-h-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-h-light.png" width="34" height="34" alt="Mirror horizontally" title="Mirror horizontally"></picture> | Mirror the current image horizontally |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-v-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/mirror-v-light.png" width="34" height="34" alt="Mirror vertically" title="Mirror vertically"></picture> | Mirror the current image vertically |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-light.png" width="34" height="34" alt="Fit to pane" title="Fit to pane"></picture> | Toggle fitted and original image size |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/expand-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/expand-light.png" width="34" height="34" alt="Maximize pane" title="Maximize pane"></picture> | Maximize the thumbnail or image pane |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/shrink-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/shrink-light.png" width="34" height="34" alt="Restore pane" title="Restore pane"></picture> | Restore the pane layout |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fullscreen-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fullscreen-light.png" width="34" height="34" alt="Full screen" title="Full screen"></picture> | Open the current image in full screen |

### Thumbnail sorting, dates, and file actions

- The sort-method button in the main window toolbar toggles between <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-name-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-name-light.png" width="34" height="34" alt="Sort by name" title="Sort by name"></picture> **Name (natural order)** and <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-date-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-date-light.png" width="34" height="34" alt="Sort by date modified" title="Sort by date modified"></picture> **Date modified** for the active tab only.
- The adjacent direction button toggles between <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-ascending-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-ascending-light.png" width="34" height="34" alt="Ascending" title="Ascending"></picture> **ascending** and <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-descending-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sort-descending-light.png" width="34" height="34" alt="Descending" title="Descending"></picture> **descending**. Dates ascend from oldest to newest and descend from newest to oldest. Sorting preserves the selected image and its view settings.
- <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/modified-visible-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/modified-visible-light.png" width="34" height="34" alt="Show date modified" title="Show date modified"></picture> in the main window toolbar settings menu toggles **Show date modified** for all tabs. This global preference survives restarting and applies to new and duplicated tabs.
- Cards show the local modification date and time at the bottom by default; hover over a truncated date to see the full timestamp.
- Each tab remembers its sort method and direction when duplicated or restored after restarting. New or modified files update their order and timestamps automatically.
- Right-click a thumbnail card and choose **Copy** to copy the original file to the clipboard for pasting into another application or folder. With a single image selected, the image content is also copied, so it can be pasted into apps that only accept images, such as Claude Code.
- The context menu also offers **Cut**, **Paste**, **Copy path**, **Rename**, **Delete**, **Delete permanently**, and **Show in file manager**. Right-click an empty thumbnail area to **Paste**, create a **New folder**, **Select all**, or **Refresh**. Right-click a folder card to open it in a new tab or paste directly into it.
- **Paste** puts the files and folders on the clipboard into the current folder, and works in both directions with Windows File Explorer. Pasting into the same folder adds a number such as "(2)". If a file name is already in use, choose Replace, Keep both, Skip, or Cancel, optionally for all remaining conflicts. Existing folders are never replaced.
- **Delete** moves items to the Recycle Bin/Trash. Where that is unavailable, such as on some network drives, PicView asks before deleting permanently. In full screen, only the visible image is deleted.
- Before deleting, moving, or renaming an image with unsaved edits, PicView offers to save them. **Ctrl+Z** does not undo these file operations.
- **Properties** opens the native Explorer property sheet on Windows. On other platforms, or if the system dialog cannot open, it shows the file name, type, location, size, modification time, image dimensions, and creation time when available.
- When the main window toolbar is narrow, use **⋯ More tools** to operate the sorting and date-display buttons.

### Supported formats

- Raster images: JPEG, PNG, WebP, BMP, GIF, and TIFF.
- Other formats: HEIC/HEIF, AVIF, JPEG XL, ICO, ICNS, PSD (merged image only), TGA, DDS, and PBM/PGM/PPM/PNM.
- HEIC/HEIF, AVIF, JPEG XL, and TGA can be viewed and saved; the rest are view-only, and saving asks you to choose another format. Camera RAW is not supported yet.
- Vector images: static SVG.
- SVG preserves transparency and renders again at the display resolution when zooming.
- SVG supports comparison, rotation, mirroring, and full screen.
- SVG animations currently appear as static images.

### Folder monitoring and automatic updates

- All open folders are monitored for file changes automatically.
- New files appear in the thumbnail pane without changing the current image.
- Modified files refresh their thumbnails, image panes, and full-screen views.
- Updates preserve zoom, rotation, mirroring, and scroll positions.
- The last complete image remains visible while a file is still being written.
- Deleting the current image shows a notification at the bottom and selects the next image in order.
- Deleting the last image wraps to the first; an empty folder clears the image pane.
- A **●** marks a background tab's deletion notification; switch back to read it.
- Animations pause in background tabs.

### Multiple folder tabs

- Click <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/folder-light.png" width="34" height="34" alt="Open folder" title="Open folder"></picture> in the main window toolbar to open a folder in a new tab.
- <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/tab-list-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/tab-list-light.png" width="34" height="34" alt="Select tab" title="Select tab"></picture> at the far right of the tab strip opens a dropdown of all tabs in their current order. Select an entry to switch directly to that tab; a checkmark identifies the current tab.
- The list shows full tab names. Hover over an entry to see the folder's full path.
- Drop multiple folders to open a tab for each one.
- Open the same folder in multiple tabs to select and compare different images independently.
- Right-click a tab → **Duplicate tab** to create a copy beside it.
- The copy preserves the original tab's image selection and view settings.
- In comparison mode, duplicating a participating tab also adds the copy to comparison.
- Drag along the tab strip to reorder tabs; drag a tab downward onto the image pane to compare it.
- A tab switches on mouse release after a click. Dragging a tab keeps the currently displayed folder in view.
- Secondary tools collapse first when space is limited; excess tabs scroll horizontally and long names are shortened.
- The selected tab's underline stops before the scroll arrows and does not show beneath them, in both light and dark themes.
- Scroll arrows stay at opposite ends of the tab strip and use consistent thin chevrons, matching the dropdown arrow on the right.
- The current tab stays visible when opening tabs, switching tabs, or resizing the window.
- Use a tab's close button to close it; closing the last tab leaves an empty tab.
- Each tab keeps its own selection, zoom, rotation, mirroring, scrolling, thumbnail size, and pane layout.
- Language and theme are shared across all tabs.
- Restarting restores all tabs, their order, and the active tab.
- Missing folders keep their tabs and resume automatically when they return.
- See “Keyboard shortcuts” below for tab shortcuts.

### Compare images

- The status bar at the bottom of the image pane shows the current image's filename, pixel dimensions, format, file size, and position in its folder. Comparison mode follows the active image. Items are separated by thin dividers styled like the toolbar's. Hover for the full path and details; image information returns after temporary notifications end. In comparison mode, the toolbar, image area, and status bar sit inside one rounded frame, with 4 of spacing between them and each image's rounded frame. Single-image, thumbnail, and comparison panes share a 2-wide white margin.

- Drag a tab or thumbnail onto an image pane to keep that image and add the dragged image to a comparison.
- Drag onto any comparison pane to add more images in drop order. Space is shared equally; adding stops when the panes would become too small.
- Dropping multiple selected thumbnails adds each image to the comparison without adding visible folder tabs.
- Multiple-image drops skip images already shown in the comparison. Hover over another folder tab during a thumbnail drag to activate it.
- A translucent overlay and spinner indicate loading during a drop; raster images decode in the background.
- Hold a thumbnail drag over either tab scroll arrow to keep scrolling toward hidden tabs.
- Drag another thumbnail from a folder already in the comparison to add an independent image pane without adding a visible folder tab. Selecting these panes shows each image in the same folder tab's thumbnails.
- Hold and drag an image or pane title toward another comparison pane to reorder them. An image preview follows the pointer, a dashed placeholder marks its position, and other images shift to preview the order. Release in the first or second half to place it before or after that pane.
- When thumbnails and images are stacked, comparison images sit side by side. When thumbnails and images sit side by side, comparison images are stacked.
- Switching the selected comparison image or tab keeps the outer pane layout fixed. Leaving comparison keeps that layout across tabs.
- Full screen in comparison mode shows every compared image, with space around the screen edges and between panes. Images sit side by side on wide screens and stack on portrait screens. Each image initially fits without enlarging beyond its original size. The active image has an outline in the theme's soft focus color; click a pane or press <kbd>Tab</kbd> / <kbd>Shift</kbd>+<kbd>Tab</kbd> to switch. The toolbar also toggles synchronized operations.
- Switch to each tab and select its image from the thumbnails.
- Comparison panes share one toolbar above the images.
- When an image is large enough to scroll, hold the left mouse button and drag to pan. Comparison panes can still be reordered by dragging their titles.
- The thumbnail or image pane outline marks input focus. Use <kbd>+</kbd>/<kbd>-</kbd>, optionally with <kbd>Ctrl</kbd>, to zoom the focused pane; <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> restores the default thumbnail size or actual image size. Use <kbd>Command</kbd> for zoom in/out on macOS. Hold <kbd>Ctrl</kbd> (or <kbd>Command</kbd> on macOS) while scrolling the mouse wheel to zoom.
- Full screen supports the same panning and zoom shortcuts, with flat scrollbars matching the main window. Full-screen comparison zoom targets the selected image.
- The thumbnail pane receives input focus on startup. Input focus outlines are 2px wide, using pale blue (`#ADD6FF`) in light mode and muted purple (`#806994`) in the dark EVA theme. In full screen, <kbd>Ctrl</kbd>+<kbd>0</kbd> toggles fit for the selected image.
- The shared toolbar shows “Comparison mode” with a tinted background, while individual panes show their filenames. The comparison area's outer outline uses the theme's soft focus color to mark input focus and is mutually exclusive with the thumbnail pane's focus outline. Individual image outlines identify the active comparison image.
- Switching comparison images preserves fit behavior and presents the completed layout together, avoiding flashes from toolbar moves or briefly appearing scrollbars.
- The shared image toolbar has an End comparison button that closes comparison mode at once.
- Click an image pane to select it, show its corresponding tab and thumbnails, and target it with the shared toolbar; an accent-colored border marks the selection.
- Press <kbd>Tab</kbd> to cycle through comparison panes in order, or <kbd>Shift</kbd>+<kbd>Tab</kbd> to cycle backward.
- Leaving comparison activates the last folder in comparison order and keeps the current pane layout.
- Arrow keys, <kbd>Home</kbd>/<kbd>End</kbd>, <kbd>Page Up</kbd>/<kbd>Page Down</kbd>, <kbd>Space</kbd>, and <kbd>Backspace</kbd> navigate images in the selected pane's folder.
- By default, zoom, rotate, mirror, and scroll each pane independently. Background colors always apply to every compared image, regardless of the sync toggle.
- Click <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sync-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/sync-light.png" width="34" height="34" alt="Sync tools" title="Sync tools"></picture> in the comparison toolbar to first match every compared image to the selected image’s actual zoom, then synchronize rotation, mirroring, zoom, fit, and horizontal and vertical scrolling. Images of different sizes align by scroll position as a proportion of their scrollable range. Click again to return to independent controls.
- Visible background images continue updating when files change.
- Click the close button in the upper-right corner of a comparison pane to remove that image. When one pane remains, normal viewing resumes with that image selected in the thumbnails.

### Zoom and thumbnail size

- Images that fit the pane open at their original size, **100%**.
- Larger images are scaled to fit the pane automatically.
- The image area keeps a fixed 4px background inset in Fit, 100%, and enlarged views, including while scrolling, so the image stays visually separate from the toolbar.
- Click <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/fit-light.png" width="34" height="34" alt="Fit to pane" title="Fit to pane"></picture> to toggle between fitted and original size.
- Drag the zoom slider or press <kbd>+</kbd> / <kbd>-</kbd> to adjust the view.
- Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> to return to **100%**.
- Full screen initially scales oversized images down to fit; smaller images stay centered at their original size, with space around the screen edges. The floating toolbar provides rotation, mirroring, background color, fit, and zoom controls. Drag its left grip to move it out of the way; enlarged images can be scrolled.
- Leaving full screen preserves the pane's zoom, rotation, and mirroring settings.
- Click the zoom percentage or thumbnail size to enter an exact zoom percentage or thumbnail size.
- In the value popup, press <kbd>Enter</kbd> to apply.
- Press <kbd>Esc</kbd> or click outside to cancel.
- Click reset to restore **100%** zoom or **140 px** thumbnails.

### Background colors for transparent images

- Press **Alt+B** to open the panel with the current color focused. Navigate with arrow keys, apply with **Enter/Space**, or cancel with **Esc**. **Tab/Shift+Tab** cycle through colors; **Home/End** jump to the first/last option. Available in single-image, comparison, and full-screen views.
- Click <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/background-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/background-light.png" width="34" height="34" alt="Image background" title="Image background"></picture> in the image toolbar to open the background color panel.
- Choose **Default (follow theme)** to use the current theme's image background.
- Choose white, black, gray, light gray, cream, light blue, light green, or light pink to make transparent image details easier to see.
- Dark gray, slate, dark blue, dark green, dark purple, dark red, dark brown, and dark teal backgrounds help inspect light-colored images.
- The 16 background colors appear in four columns of swatches, with color names in tooltips. The default option keeps its text and previews the current theme's default background color.
- The background button previews the current color and updates with color and theme changes. The background applies immediately to image and full-screen views, and to every image in comparison mode, without changing image files or thumbnail backgrounds.
- Tabs retain their choices when duplicated or restored after restarting. Choosing a background during comparison updates every compared image.
- When the toolbar is narrow, open the background panel from **⋯ More tools**.

### Keyboard shortcuts

| Action | Shortcut |
| --- | --- |
| Previous image | <kbd>Left</kbd>, <kbd>Page Up</kbd>, or <kbd>Backspace</kbd> |
| Next image | <kbd>Right</kbd>, <kbd>Page Down</kbd>, or <kbd>Space</kbd> |
| Thumbnail in previous / next row | <kbd>Up</kbd> / <kbd>Down</kbd> |
| First / last image | <kbd>Home</kbd> / <kbd>End</kbd> |
| Toggle fit to pane | <kbd>Ctrl</kbd>+<kbd>0</kbd> |
| Restore 100% / default thumbnail size | <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> |
| Toggle crop tool | <kbd>Alt</kbd>+<kbd>C</kbd> |
| Toggle cut and join tool | <kbd>Alt</kbd>+<kbd>J</kbd> |
| Rotate clockwise | <kbd>Alt</kbd>+<kbd>R</kbd> |
| Mirror vertically / horizontally | <kbd>Alt</kbd>+<kbd>V</kbd> / <kbd>Alt</kbd>+<kbd>H</kbd> |
| Open background color panel | <kbd>Alt</kbd>+<kbd>B</kbd> |
| Toggle mosaic tool | <kbd>Alt</kbd>+<kbd>M</kbd> |
| Open full screen | <kbd>F11</kbd> |
| Close full screen | <kbd>Esc</kbd> |
| Open a folder | System Open shortcut |
| Open a folder in a new tab | <kbd>Ctrl</kbd>+<kbd>T</kbd> |
| Close the current tab | <kbd>Ctrl</kbd>+<kbd>W</kbd> |
| Next / previous tab (wrap around) | <kbd>Ctrl</kbd>+<kbd>Tab</kbd> / <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Tab</kbd>, or <kbd>Ctrl</kbd>+<kbd>Page Down</kbd> / <kbd>Ctrl</kbd>+<kbd>Page Up</kbd> |
| Select tab 1–8 | <kbd>Ctrl</kbd>+<kbd>1</kbd>–<kbd>Ctrl</kbd>+<kbd>8</kbd> |
| Select the last tab | <kbd>Ctrl</kbd>+<kbd>9</kbd> |
| Reopen the last closed tab | <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd> (restores position and view; remembers up to 20 tabs during this session) |
| Copy the selected files to the clipboard | <kbd>Ctrl</kbd>+<kbd>C</kbd> (Windows / Linux), <kbd>Command</kbd>+<kbd>C</kbd> (macOS) |
| Cut / paste files | <kbd>Ctrl</kbd>+<kbd>X</kbd> / <kbd>Ctrl</kbd>+<kbd>V</kbd> |
| Delete (move to Recycle Bin/Trash) | <kbd>Delete</kbd>; also <kbd>Command</kbd>+<kbd>Backspace</kbd> on macOS |
| Delete permanently | <kbd>Shift</kbd>+<kbd>Delete</kbd> |
| Rename | <kbd>F2</kbd> |
| New folder | <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>N</kbd> |
| Copy file path | <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> |
| Refresh | <kbd>F5</kbd> |
| Properties | <kbd>Alt</kbd>+<kbd>Enter</kbd> |
| Open the selected folder | <kbd>Enter</kbd> |
| Parent folder / back to previous folder | <kbd>Alt</kbd>+<kbd>Up</kbd> / <kbd>Alt</kbd>+<kbd>Left</kbd> |

- On macOS, use <kbd>Command</kbd> instead of <kbd>Ctrl</kbd> for new, close, numbered, and reopen tab shortcuts.
- Tab cycling also supports the platform defaults.

### Language

- Open the main window toolbar settings menu and click the language item to cycle through **Follow system → Chinese → English**.
- The icons are <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-system-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-system-light.png" width="34" height="34" alt="Follow system language" title="Follow system language"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-zh-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-zh-light.png" width="34" height="34" alt="Chinese" title="Chinese"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-en-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/lang-en-light.png" width="34" height="34" alt="English" title="English"></picture>.
- The default is **Follow system**: Chinese for Chinese locales and English otherwise.
- Your language choice is remembered across restarts.

### Theme

- Open the main window toolbar settings menu and click the theme item to cycle through **Follow system → Light → Dark**.
- The icons are <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-system-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-system-light.png" width="34" height="34" alt="Follow system theme" title="Follow system theme"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-light-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-light-light.png" width="34" height="34" alt="Light" title="Light"></picture> → <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-dark-dark.png"><img src="https://raw.githubusercontent.com/codemee/picview/main/docs/icons/theme-dark-light.png" width="34" height="34" alt="Dark" title="Dark"></picture>.
- The default is **Follow system**.
- The dark theme uses a Unit-01-inspired palette: deep purple surfaces, neon green indicators and sliders, and orange tool accents.
- Switching themes updates visible thumbnail cards first. Other cards update when scrolled into view or when their tab becomes active.
- Image colors remain unchanged.

## License

PicView is licensed under the **GNU General Public License, version 3 or later** (`GPL-3.0-or-later`). See [LICENSE](https://github.com/codemee/picview/blob/main/LICENSE) for the full terms.

- On Windows, press <kbd>Alt</kbd>+<kbd>Space</kbd>, then choose **About PicView** from the system menu.
- On macOS, choose **PicView → About PicView** from the application menu at the top of the screen.
- About shows the current version, full license text, and project/download links. It also lists the Qt version and current interface style to help identify appearance differences between runtime environments.
