import subprocess
import sys

import pytest
from PySide6.QtCore import QLocale

from picview import system_language
from picview.qt_app import resolve_language


@pytest.mark.parametrize("preferred, qt_locale, expected", [
    ("zh-Hant-TW", "en_US", "zh"),  # Started from a terminal with LANG=en_US.UTF-8.
    ("zh-Hant-TW", "C", "zh"),  # Opened from Finder, without LANG.
    ("zh-Hans", "C", "zh"),
    ("en-TW", "zh_TW", "en"),
    ("ja-JP", "zh_TW", "en"),
    (None, "zh_TW", "zh"),
    (None, "en_US", "en"),
])
def test_macos_preference_wins_over_qt_locale(monkeypatch, preferred, qt_locale, expected):
    monkeypatch.setattr(system_language, "macos_preferred_language", lambda: preferred)
    monkeypatch.setattr(QLocale, "system", lambda: QLocale(qt_locale))
    assert resolve_language("system") == expected
    assert resolve_language("en") == "en"
    assert resolve_language("zh") == "zh"


@pytest.mark.skipif(sys.platform != "darwin", reason="reads the macOS language list")
@pytest.mark.parametrize("lang", [None, "en_US.UTF-8", "zh_TW.UTF-8"])
def test_macos_language_ignores_lang_variable(monkeypatch, lang):
    expected = system_language.macos_preferred_language()
    assert expected
    monkeypatch.delenv("LC_ALL", raising=False)
    if lang is None: monkeypatch.delenv("LANG", raising=False)
    else: monkeypatch.setenv("LANG", lang)
    code = "from picview.system_language import macos_preferred_language as f; print(f())"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == expected


@pytest.mark.skipif(sys.platform == "darwin", reason="other systems keep using Qt")
def test_other_systems_have_no_macos_language():
    assert system_language.macos_preferred_language() is None
