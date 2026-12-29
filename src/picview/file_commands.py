"""File-manager commands (cut, copy, paste, delete, rename, ...) for the main window."""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

from .editing import replace_file
from .file_actions import (
    available_path, clipboard_files, copy_file, copy_paths_as_text, delete_permanently, move_to_trash,
    reveal_in_file_manager, valid_file_name,
)
from .network_io import is_network_path
from .utils import IMAGE_SUFFIXES

# Explicit keys: on Windows StandardKey.Cut also claims Shift+Delete, which
# file managers reserve for permanent deletion.
CUT_KEYS = "Ctrl+X"
DELETE_KEYS = "Ctrl+Backspace" if sys.platform == "darwin" else "Delete"
DELETE_PERMANENTLY_KEYS = "Shift+Delete"
RENAME_KEYS = "F2"
NEW_FOLDER_KEYS = "Ctrl+Shift+N"
COPY_PATH_KEYS = "Ctrl+Shift+C"
REFRESH_KEYS = "F5"
PROPERTIES_KEYS = "Alt+Return"


def contains(parent: Path, path: Path) -> bool:
    return parent == path or parent in path.parents


class FileCommands:
    """Mixin for PicView; every command acts on the pane that has the current image."""

    def file_shortcut_bindings(self):
        bindings = [
            (CUT_KEYS, "cut_files"), (QKeySequence.StandardKey.Paste, "paste_files"),
            (DELETE_KEYS, "delete_files"), ("Delete", "delete_files"),
            (DELETE_PERMANENTLY_KEYS, "delete_files_permanently"), (RENAME_KEYS, "rename_file"),
            (NEW_FOLDER_KEYS, "new_folder"), (COPY_PATH_KEYS, "copy_file_paths"),
            (REFRESH_KEYS, "refresh_files"), (PROPERTIES_KEYS, "show_file_properties"),
        ]
        return ([(keys, lambda command=command: self.file_command(command)) for keys, command in bindings]
                + [("Alt+Up", self.folder_up_shortcut), ("Alt+Left", self.folder_back_shortcut)])

    def folder_up_shortcut(self):
        if not self.fullscreen_active(): self.folder_up()

    def folder_back_shortcut(self):
        if not self.fullscreen_active(): self.folder_back()

    def fullscreen_active(self):
        active = QApplication.activeWindow()
        return active is not None and active is not self and hasattr(active, "image_toolbar")

    def file_command(self, command, page=None, **arguments):
        # Full screen hides the thumbnails, so only the visible image can be deleted there.
        if self.fullscreen_active() and command not in ("delete_files", "delete_files_permanently"): return
        page = page or self.navigation_page()
        if page is not None and page.folder is not None: getattr(self, command)(page, **arguments)

    def command_paths(self, page):
        if self.fullscreen_active(): return [page.image.path] if page.image.path else []
        return page.thumbs.action_paths()

    def cut_files(self, page):
        copy_file(self.command_paths(page), cut=True)

    def copy_file_paths(self, page):
        copy_paths_as_text(self.command_paths(page))

    def reveal_files(self, page):
        paths = self.command_paths(page)
        reveal_in_file_manager(paths[0] if paths else None, page.folder)

    def show_file_properties(self, page):
        paths = self.command_paths(page)
        if paths: page.thumbs.open_properties(paths[0])

    def refresh_files(self, page):
        page.refresh_folder()

    def file_message(self, text):
        self.notification_bar.showMessage(text, 8000)

    def confirm_file_action(self, title, text):
        # The active window may be full screen; a dialog on the main window would hide behind it.
        dialog = QMessageBox(QApplication.activeWindow() or self)
        dialog.setOption(QMessageBox.Option.DontUseNativeDialog, True)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.button(QMessageBox.StandardButton.Yes).setText(self.t["dialog_yes"])
        dialog.button(QMessageBox.StandardButton.No).setText(self.t["dialog_no"])
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        return dialog.exec() == QMessageBox.StandardButton.Yes

    def ask_file_name(self, title, name, stem_length):
        dialog = QInputDialog(self)
        dialog.setWindowTitle(title)
        dialog.setLabelText(self.t["file_name"])
        dialog.setTextValue(name)
        dialog.setOkButtonText(self.t["dialog_ok"])
        dialog.setCancelButtonText(self.t["dialog_cancel"])
        dialog.resize(420, dialog.sizeHint().height())
        editor = dialog.findChild(QLineEdit)
        if editor is not None: QTimer.singleShot(0, editor, lambda: editor.setSelection(0, stem_length))
        return dialog.textValue().strip() if dialog.exec() else None

    def settle_edits(self, paths):
        """Offer to save edits before their file disappears; False means the user cancelled."""
        for page in self.pages():
            image = page.image.path
            if image is not None and any(contains(path, image) for path in paths) and not page.image.confirm_unsaved():
                return False
        return True

    def refresh_pages(self, folders):
        for page in self.pages():
            if page.folder not in folders: continue
            pending = page.pending_notification
            page.refresh_folder()
            # The user caused this change, so do not report it later as an outside deletion.
            if page.pending_notification != pending:
                page.pending_notification = pending
                page.attentionChanged.emit()

    def describe_paths(self, paths):
        return paths[0].name if len(paths) == 1 else self.t["item_count"].format(count=len(paths))

    def transfer_files(self, paths, folder, move):
        """Copy or move into folder. Returns [(source, destination)], or None if cancelled up front."""
        if move and not self.settle_edits([path for path in paths if path.parent != folder]): return None
        done = []
        errors = []
        self._repeat_conflict_choice = None
        for index, source in enumerate(paths):
            same_folder = source.parent == folder
            if same_folder and move:
                done.append((source, source))
                continue
            is_folder = source.is_dir() and not source.is_symlink()
            if is_folder and contains(source, folder):
                errors.append(self.t["paste_into_itself"].format(name=source.name))
                continue
            destination = folder / source.name
            choice = None
            if same_folder:
                destination = available_path(destination, is_folder)
            elif destination.exists():
                self._conflicts_may_follow = index + 1 < len(paths)
                replaceable = not is_folder and not destination.is_dir()
                choice = self._repeat_conflict_choice
                if choice is None or choice == "replace" and not replaceable:
                    self._conflict_replaceable = replaceable
                    choice = self.resolve_transfer_conflict(destination)
                if choice == "cancel": break
                if choice == "skip" or choice == "replace" and not replaceable: continue
                if choice == "keep_both": destination = available_path(destination, is_folder)
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                if choice == "replace":
                    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temporary:
                        staged = Path(temporary.name)
                    try:
                        shutil.copy2(source, staged)
                        replace_file(staged, destination)
                    finally:
                        staged.unlink(missing_ok=True)
                    if move: source.unlink()
                elif move:
                    shutil.move(source, destination)
                elif is_folder:
                    shutil.copytree(source, destination, symlinks=True)
                else:
                    shutil.copy2(source, destination)
            except OSError as error:
                errors.append(str(error))
                continue
            finally:
                QApplication.restoreOverrideCursor()
            done.append((source, destination))
        if errors: self.file_message("\n".join(errors[:3]))
        self._transfer_errors = errors
        return done

    def paste_files(self, page, folder=None):
        paths, move = clipboard_files()
        paths = [path for path in paths if is_network_path(path) or path.exists()]
        if not paths:
            self.file_message(self.t["paste_empty"])
            return
        folder = folder or page.folder
        done = self.transfer_files(paths, folder, move)
        if not done: return
        if move:
            if len(done) == len(paths): QApplication.clipboard().clear()
            self.refresh_pages({source.parent for source, _ in done} | {folder})
        else:
            self.refresh_pages({folder})
        changed = [destination for source, destination in done if source != destination]
        if folder == page.folder and not page.image.is_modified and not self.compare_enabled:
            page.select_paths([destination for _, destination in done])
        if changed and not self._transfer_errors:
            hidden = sum(not path.is_dir() and path.suffix.lower() not in IMAGE_SUFFIXES for path in changed)
            message = self.t["files_moved" if move else "files_pasted"].format(items=self.describe_paths(changed))
            if hidden: message += self.t["pasted_hidden"].format(count=hidden)
            self.file_message(message)

    def delete_files(self, page):
        paths = self.command_paths(page)
        if not paths or not self.settle_edits(paths): return
        remaining = [path for path in paths if not move_to_trash(path)]
        deleted = [path for path in paths if path not in remaining]
        if deleted: self.finish_deletion(deleted, "files_trashed")
        # Network and some removable drives have no recycle bin.
        if remaining and self.confirm_file_action(self.t["delete_permanently"],
                self.t["trash_failed"].format(items=self.describe_paths(remaining))):
            self.remove_files(remaining)

    def delete_files_permanently(self, page):
        paths = self.command_paths(page)
        if not paths: return
        if self.confirm_file_action(self.t["delete_permanently"],
                self.t["confirm_delete"].format(items=self.describe_paths(paths))) and self.settle_edits(paths):
            self.remove_files(paths)

    def remove_files(self, paths):
        deleted, errors = [], []
        for path in paths:
            try:
                delete_permanently(path)
                deleted.append(path)
            except OSError as error:
                errors.append(str(error))
        # A folder may be partly removed even when it reports an error.
        self.finish_deletion(paths if errors else deleted, "files_deleted")
        if errors: self.file_message("\n".join(errors[:3]))

    def finish_deletion(self, paths, message):
        self.refresh_pages({path.parent for path in paths})
        self.file_message(self.t[message].format(items=self.describe_paths(paths)))

    def rename_file(self, page):
        paths = self.command_paths(page)
        if not paths: return
        path = page.thumbs.selected_path if page.thumbs.selected_path in paths else paths[0]
        is_folder = path.is_dir()
        name = self.ask_file_name(self.t["rename"], path.name, len(path.name if is_folder else path.stem))
        if not name or name == path.name: return
        destination = path.with_name(name) if valid_file_name(name) else None
        if destination is None:
            self.file_message(self.t["invalid_name"].format(name=name))
            return
        # A case-only change names the same file on case-insensitive disks.
        if destination.exists() and not destination.samefile(path):
            self.file_message(self.t["name_exists"].format(name=name))
            return
        if (not is_folder and destination.suffix.lower() != path.suffix.lower()
                and not self.confirm_file_action(self.t["rename"], self.t["confirm_extension"])): return
        if not self.settle_edits([path]): return
        try:
            path.rename(destination)
        except OSError as error:
            self.file_message(str(error))
            return
        for tab in self.pages():
            if tab.folder == path.parent: tab.file_renamed(path, destination)
        self.refresh_pages({path.parent})
        for tab in self.pages():
            if (tab is not page and tab.thumbs.selected_path == destination
                    and (tab.active or tab.comparison_visible)): tab.activate_image()
        page.select_paths([destination])

    def new_folder(self, page):
        if self.compare_enabled: return
        suggested = available_path(page.folder / self.t["new_folder"], True).name
        name = self.ask_file_name(self.t["new_folder"], suggested, len(suggested))
        if not name: return
        if not valid_file_name(name):
            self.file_message(self.t["invalid_name"].format(name=name))
            return
        folder = page.folder / name
        try:
            folder.mkdir()
        except FileExistsError:
            self.file_message(self.t["name_exists"].format(name=name))
            return
        except OSError as error:
            self.file_message(str(error))
            return
        self.refresh_pages({page.folder})
        page.select_paths([folder])
        self.file_message(self.t["folder_created"].format(name=name))
