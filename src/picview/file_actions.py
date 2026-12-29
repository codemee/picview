from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QFile, QMimeData, QMimeDatabase, Qt, QUrl
from PIL import Image
from PySide6.QtGui import QDesktopServices, QImage, QImageReader
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout

from .raster import decoded_frame


def pillow_qimage(path: Path) -> QImage:
    """Decode formats Qt cannot read (HEIC, JPEG XL, ...) through Pillow."""
    try:
        with Image.open(path) as source:
            image = decoded_frame(source).convert("RGBA")
            return QImage(image.tobytes(), image.width, image.height, QImage.Format.Format_RGBA8888).copy()
    except Exception:
        return QImage()


def image_dimensions(path: Path) -> tuple[int, int] | None:
    size = QImageReader(str(path)).size()
    if size.isValid(): return size.width(), size.height()
    try:
        with Image.open(path) as source: return source.size
    except Exception:
        return None


# Windows Explorer's marker for cut files; Qt maps this name to the native
# "Preferred DropEffect" format. Other platforms use it between PicView windows.
DROP_EFFECT_MIME = 'application/x-qt-windows-mime;value="Preferred DropEffect"'
DROP_EFFECT_MOVE = 2


def copy_file(path: Path | list[Path], *, cut: bool = False) -> None:
    paths = path if isinstance(path, list) else [path]
    paths = [item for item in paths if item.exists()]
    if not paths: return
    data = QMimeData()
    # Cutting a symbolic link must move the link, not the file it points to.
    data.setUrls([QUrl.fromLocalFile(str(item.absolute() if cut else item.resolve())) for item in paths])
    if cut:
        data.setData(DROP_EFFECT_MIME, QByteArray(DROP_EFFECT_MOVE.to_bytes(4, "little")))
    elif len(paths) == 1 and paths[0].is_file():
        # Apps such as Claude Code only read bitmap formats; file URLs alone read as "no image".
        reader = QImageReader(str(paths[0]))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull(): image = pillow_qimage(paths[0])
        if not image.isNull(): data.setImageData(image)
    QApplication.clipboard().setMimeData(data)


def clipboard_files() -> tuple[list[Path], bool]:
    """Return the files on the clipboard and whether they were cut."""
    data = QApplication.clipboard().mimeData()
    if data is None or not data.hasUrls(): return [], False
    paths = [Path(url.toLocalFile()) for url in data.urls() if url.isLocalFile()]
    effect = int.from_bytes(bytes(data.data(DROP_EFFECT_MIME))[:4], "little")
    # Explorer marks a plain copy as COPY | LINK; only a cut has MOVE without COPY.
    return paths, bool(effect & DROP_EFFECT_MOVE and not effect & 1)


def copy_paths_as_text(paths: list[Path]) -> None:
    if paths: QApplication.clipboard().setText("\n".join(str(path) for path in paths))


def available_path(path: Path, is_folder: bool = False) -> Path:
    """Add " (2)", " (3)", ... until the name is unused."""
    stem, extension = (path.name, "") if is_folder else (path.stem, path.suffix)
    number = 2
    candidate = path
    while candidate.exists():
        candidate = path.with_name(f"{stem} ({number}){extension}")
        number += 1
    return candidate


def valid_file_name(name: str) -> bool:
    if name in ("", ".", "..") or "/" in name or "\0" in name: return False
    if sys.platform != "win32": return True
    return not (set(name) & set('<>:"\\|?*') or any(ord(char) < 32 for char in name) or name[-1] in ". ")


def move_to_trash(path: Path) -> bool:
    result = QFile.moveToTrash(str(path))
    return bool(result[0] if isinstance(result, tuple) else result)


def delete_permanently(path: Path) -> None:
    if path.is_dir() and not path.is_symlink(): shutil.rmtree(path)
    else: path.unlink()


def reveal_in_file_manager(path: Path | None, folder: Path) -> None:
    if path is not None and path.exists():
        try:
            if sys.platform == "win32":
                # Explorer parses this itself; list arguments would quote the whole switch.
                subprocess.Popen(f'explorer /select,"{path}"')
                return
            if sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(path)])
                return
        except OSError:
            pass
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def show_native_properties(path: Path, parent) -> bool:
    """Invoke the same Windows shell property sheet used by Explorer."""
    if sys.platform != "win32": return False
    import ctypes
    from ctypes import wintypes

    class ShellExecuteInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
            ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
            ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE),
        ]

    ole = ctypes.WinDLL("ole32")
    ole.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole.CoInitializeEx.restype = ctypes.c_long
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    initialized = False
    try:
        try:
            initialized = ole.CoInitializeEx(None, 0x2 | 0x4) in (0, 1)
        except OSError:
            pass  # Qt may already have initialized this thread's COM apartment.
        shell = ctypes.WinDLL("shell32", use_last_error=True)
        shell.ShellExecuteExW.argtypes = [ctypes.POINTER(ShellExecuteInfo)]
        shell.ShellExecuteExW.restype = wintypes.BOOL
        info = ShellExecuteInfo()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = 0x0000000C | 0x00000400  # INVOKEIDLIST | FLAG_NO_UI
        info.hwnd = int(parent.window().winId())
        info.lpVerb = "properties"
        info.lpFile = str(path.resolve())
        info.nShow = 1
        return bool(shell.ShellExecuteExW(ctypes.byref(info)))
    except OSError:
        return False
    finally:
        if initialized: ole.CoUninitialize()


def file_details(path: Path, labels: dict[str, str]) -> list[tuple[str, str]]:
    stat = path.stat()
    rows = [
        (labels["file_name"], path.name),
        (labels["file_type"], QMimeDatabase().mimeTypeForFile(str(path)).comment()),
        (labels["file_location"], str(path.parent)),
        *([(labels["file_size"], f"{stat.st_size:,} {labels['bytes']}")] if path.is_file() else []),
        (labels["modified"], datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")),
    ]
    created = getattr(stat, "st_birthtime", None)
    if created is not None:
        rows.append((labels["created"], datetime.fromtimestamp(created).strftime("%Y-%m-%d %H:%M:%S")))
    size = image_dimensions(path) if path.is_file() else None
    if size: rows.append((labels["dimensions"], f"{size[0]} × {size[1]} px"))
    return rows


def show_properties(path: Path, parent, labels: dict[str, str]):
    if not path.exists(): return None
    if show_native_properties(path, parent): return None
    try:
        rows = file_details(path, labels)
    except OSError:
        return None
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(f"{path.name} — {labels['properties']}")
    dialog.resize(480, 300)
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    for title, value in rows:
        label = QLabel(value)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow(f"{title}:", label)
    layout.addLayout(form)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.button(QDialogButtonBox.StandardButton.Close).setText(labels["file_close"])
    buttons.rejected.connect(dialog.close)
    layout.addWidget(buttons)
    dialog.show()
    return dialog
