import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from picview import file_actions, file_commands
from picview.file_actions import DROP_EFFECT_MIME, clipboard_files, copy_file
from test_tabs import browser, wait_until


@pytest.fixture(autouse=True)
def clean_clipboard():
    yield
    # Release file MIME data before the offscreen clipboard is destroyed.
    if QApplication.instance(): QApplication.clipboard().clear()


@pytest.fixture
def trash(monkeypatch):
    trashed = []

    def fake(path):
        trashed.append(path)
        file_actions.delete_permanently(path)
        return True
    monkeypatch.setattr(file_commands, "move_to_trash", fake)
    return trashed


def press(window, key, modifiers=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(window.current_tab().thumbs.scroll, key, modifiers)


CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def test_copy_and_paste_shortcuts_duplicate_in_the_same_folder(browser):
    window, folders = browser
    page = window.open_folder(folders[0])
    source = page.files[0]
    press(window, Qt.Key.Key_C, CTRL)
    press(window, Qt.Key.Key_V, CTRL)
    copied = folders[0] / "image0 (2).png"
    assert copied.read_bytes() == source.read_bytes()
    assert page.thumbs.selected_path == copied and page.image.path == copied
    press(window, Qt.Key.Key_V, CTRL)
    assert (folders[0] / "image0 (3).png").is_file()


def test_paste_into_another_tab_handles_conflicts_and_keeps_the_source(browser):
    window, folders = browser
    first = window.open_folder(folders[0])
    first.thumbs.select_all()
    press(window, Qt.Key.Key_C, CTRL)
    second = window.open_folder(folders[1])
    window.resolve_transfer_conflict = lambda _destination: "keep_both"
    press(window, Qt.Key.Key_V, CTRL)
    names = {"image0 (2).png", "image1 (2).png"}
    assert names < {path.name for path in folders[1].iterdir()}
    assert {path.name for path in second.thumbs.selected_paths} == names
    assert len(list(folders[0].iterdir())) == 2


def test_cut_and_paste_moves_and_empties_the_clipboard(browser):
    window, folders = browser
    first = window.open_folder(folders[0])
    moved = first.files[0].rename(folders[0] / "moved.png")
    first.refresh_folder()
    first.thumbs.select(moved)
    press(window, Qt.Key.Key_X, CTRL)
    assert clipboard_files() == ([moved], True)
    assert moved.is_file()
    second = window.open_folder(folders[1])
    press(window, Qt.Key.Key_V, CTRL)
    assert not moved.exists()
    assert second.thumbs.selected_path == folders[1] / "moved.png"
    assert not clipboard_files()[0]
    assert not first.pending_notification and moved not in first.files


def test_replacing_a_briefly_locked_file_retries(browser, monkeypatch):
    # Windows refuses to replace a file while a thumbnail worker still reads it.
    window, folders = browser
    source = folders[0] / "image0.png"
    source.write_bytes(b"new")
    window.resolve_transfer_conflict = lambda _destination: "replace"
    attempts = []
    replace = os.replace

    def locked_twice(*paths):
        attempts.append(paths)
        if len(attempts) < 3:
            error = PermissionError("temporarily locked")
            error.winerror = 5
            raise error
        replace(*paths)
    monkeypatch.setattr(os, "replace", locked_twice)
    window.transfer_files([source], folders[1], False)
    assert len(attempts) == 3 and not window._transfer_errors
    assert (folders[1] / "image0.png").read_bytes() == b"new"


def test_repeated_conflict_choice_and_folder_conflicts(browser, tmp_path):
    window, folders = browser
    window.open_folder(folders[1])
    calls = []

    def choose(destination):
        calls.append(destination.name)
        window._repeat_conflict_choice = "replace"
        return "replace"
    window.resolve_transfer_conflict = choose
    sources = sorted(folders[0].iterdir())
    for source in sources: source.write_bytes(b"new")
    window.transfer_files(sources, folders[1], False)
    assert calls == ["image0.png"]
    assert all((folders[1] / source.name).read_bytes() == b"new" for source in sources)
    # Replacing a folder would delete its contents, so it is never done.
    (folders[0] / "same").mkdir()
    (folders[1] / "same").mkdir()
    (folders[1] / "same" / "keep.txt").write_text("keep")
    window.transfer_files([folders[0] / "same"], folders[1], False)
    assert (folders[1] / "same" / "keep.txt").read_text() == "keep"


def test_folder_is_copied_but_never_into_itself(browser):
    window, folders = browser
    child = folders[0] / "child"
    child.mkdir()
    (child / "note.txt").write_text("x")
    page = window.open_folder(folders[0])
    page.thumbs.select_directory(child)
    press(window, Qt.Key.Key_C, CTRL)
    window.file_command("paste_files", page, folder=child)
    assert [path.name for path in child.iterdir()] == ["note.txt"]
    press(window, Qt.Key.Key_V, CTRL)
    assert (folders[0] / "child (2)" / "note.txt").read_text() == "x"
    assert page.thumbs.selected_directory == folders[0] / "child (2)"


def test_explorer_copy_marker_is_not_a_cut(browser):
    _, folders = browser
    for effect, cut in ((5, False), (2, True)):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(folders[0] / "image0.png"))])
        data.setData(DROP_EFFECT_MIME, effect.to_bytes(4, "little"))
        QApplication.clipboard().setMimeData(data)
        assert clipboard_files()[1] is cut


def test_delete_uses_trash_and_selects_the_next_image(browser, trash):
    window, folders = browser
    page = window.open_folder(folders[0])
    first, second = page.files
    press(window, Qt.Key.Key_Delete)
    assert trash == [first]
    assert page.files == [second] and page.image.path == second


@pytest.mark.parametrize("accepted", (False, True))
def test_permanent_delete_and_missing_trash_ask_first(browser, monkeypatch, accepted):
    window, folders = browser
    page = window.open_folder(folders[0])
    first, second = page.files
    monkeypatch.setattr(file_commands, "move_to_trash", lambda path: False)
    monkeypatch.setattr(window, "confirm_file_action", lambda title, text: accepted)
    press(window, Qt.Key.Key_Delete)
    assert first.exists() is not accepted
    page.thumbs.select(second)
    press(window, Qt.Key.Key_Delete, SHIFT)
    assert second.exists() is not accepted


def test_cancelling_unsaved_edits_keeps_the_file(browser, trash, monkeypatch):
    window, folders = browser
    page = window.open_folder(folders[0])
    monkeypatch.setattr(type(page.image), "confirm_unsaved", lambda self: False)
    press(window, Qt.Key.Key_Delete)
    assert not trash and page.files[0].exists()


def test_fullscreen_delete_only_removes_the_visible_image(browser, trash):
    window, folders = browser
    page = window.open_folder(folders[0])
    first, second = page.files
    page.thumbs.select_all()
    page.image.open_full()
    wait_until(window.fullscreen_active)
    window.file_command("delete_files")
    assert trash == [first] and second.exists()
    window.file_command("cut_files")
    assert not clipboard_files()[0]
    page.image.open_full()


def test_rename_follows_the_image_and_rejects_bad_names(browser, monkeypatch):
    window, folders = browser
    page = window.open_folder(folders[0])
    original = page.files[0]
    names = iter(["image1.png", "a/b.png", "renamed.png"])
    monkeypatch.setattr(window, "ask_file_name", lambda *args: next(names))
    press(window, Qt.Key.Key_F2)
    press(window, Qt.Key.Key_F2)
    assert original.exists()
    press(window, Qt.Key.Key_F2)
    renamed = folders[0] / "renamed.png"
    assert not original.exists() and renamed in page.files
    assert page.thumbs.selected_path == renamed and page.image.path == renamed


def test_new_folder_open_with_enter_and_go_up(browser, monkeypatch):
    window, folders = browser
    page = window.open_folder(folders[0])
    monkeypatch.setattr(window, "ask_file_name", lambda title, name, length: name)
    press(window, Qt.Key.Key_N, CTRL | SHIFT)
    created = folders[0] / window.t["new_folder"]
    assert created.is_dir() and page.thumbs.selected_directory == created
    press(window, Qt.Key.Key_Return)
    assert page.folder == created
    press(window, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert page.folder == folders[0]
    press(window, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
    assert page.folder == created


def test_background_and_folder_menus(browser):
    window, folders = browser
    child = folders[0] / "child"
    child.mkdir()
    page = window.open_folder(folders[0])
    thumbs = page.thumbs
    QApplication.clipboard().clear()
    thumbs.grid_host.customContextMenuRequested.emit(QPoint(1, 1))
    paste = thumbs.context_menu.actions()[0]
    assert paste.text().startswith(window.t["paste"]) and not paste.isEnabled()
    thumbs.context_menu.hide()
    copy_file(page.files[0])
    thumbs.folder_buttons[child].customContextMenuRequested.emit(QPoint(1, 1))
    assert thumbs.selected_directory == child
    into = next(action for action in thumbs.context_menu.actions() if action.text() == window.t["paste_into_folder"])
    into.trigger()
    assert (child / "image0.png").is_file()
    thumbs.context_menu.hide()


def test_copy_path_as_text(browser):
    window, folders = browser
    page = window.open_folder(folders[0])
    press(window, Qt.Key.Key_C, CTRL | SHIFT)
    assert Path(QApplication.clipboard().text()) == page.files[0]


@pytest.mark.skipif(sys.platform != "win32" or not os.environ.get("CI"),
                    reason="Replaces the real Windows clipboard and uses the real Recycle Bin")
def test_native_windows_clipboard_and_recycle_bin(tmp_path):
    """Exchange cut and copied files with another process through the system clipboard."""
    source = tmp_path / "圖 1.png"
    source.write_bytes(b"x")
    script = r'''
import subprocess, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from picview.file_actions import clipboard_files, copy_file, move_to_trash

app = QApplication([])
source = Path(sys.argv[1])
FORMS = "Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding = [Text.Encoding]::UTF8; "

def powershell(command):
    result = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", FORMS + command],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # Qt owns the clipboard and must answer the other process while it runs.
    while result.poll() is None: app.processEvents()
    output, errors = result.communicate()
    assert result.returncode == 0, errors
    return output.decode("utf-8").split("|")

READ = ("$d=[Windows.Forms.Clipboard]::GetDataObject(); $s=$d.GetData('Preferred DropEffect'); "
        "$e=if($s){$s.ReadByte()}else{0}; [Console]::Write(\"$e|$([Windows.Forms.Clipboard]::GetFileDropList()[0])\")")
copy_file(source, cut=True)
effect, name = powershell(READ)
assert effect == "2" and Path(name) == source, (effect, name)
copy_file(source)
effect, name = powershell(READ)
assert effect == "0" and Path(name) == source, (effect, name)

for effect, cut in ((5, False), (2, True)):
    powershell("$d=New-Object Windows.Forms.DataObject; $l=New-Object Collections.Specialized.StringCollection; "
               f"[void]$l.Add('{source}'); $d.SetFileDropList($l); "
               f"$m=New-Object IO.MemoryStream(,[byte[]]({effect},0,0,0)); $d.SetData('Preferred DropEffect',$m); "
               "[Windows.Forms.Clipboard]::SetDataObject($d,$true)")
    app.processEvents()
    assert clipboard_files() == ([source], cut), (effect, clipboard_files())
app.clipboard().clear()
assert move_to_trash(source) and not source.exists()
'''
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONPATH": str(root / "src"), "PYTHONUTF8": "1"}
    result = subprocess.run([sys.executable, "-c", script, str(source)], cwd=root, env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
