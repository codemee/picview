"""Which language the operating system is set to."""

from __future__ import annotations

import sys

from PySide6.QtCore import QLocale


def macos_preferred_language() -> str | None:
    """First entry of the macOS preferred languages, such as "zh-Hant-TW"."""
    if sys.platform != "darwin":
        return None
    import ctypes as c

    try:
        cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cf.CFLocaleCopyPreferredLanguages.argtypes = []
        cf.CFLocaleCopyPreferredLanguages.restype = c.c_void_p
        cf.CFArrayGetCount.argtypes = [c.c_void_p]
        cf.CFArrayGetCount.restype = c.c_long
        cf.CFArrayGetValueAtIndex.argtypes = [c.c_void_p, c.c_long]
        cf.CFArrayGetValueAtIndex.restype = c.c_void_p
        cf.CFStringGetCString.argtypes = [c.c_void_p, c.c_char_p, c.c_long, c.c_uint32]
        cf.CFStringGetCString.restype = c.c_ubyte
        cf.CFRelease.argtypes = [c.c_void_p]
        cf.CFRelease.restype = None
    except (OSError, AttributeError):
        return None
    languages = cf.CFLocaleCopyPreferredLanguages()
    if not languages:
        return None
    try:
        if not cf.CFArrayGetCount(languages):
            return None
        buffer = c.create_string_buffer(128)
        utf8 = 0x08000100
        if not cf.CFStringGetCString(cf.CFArrayGetValueAtIndex(languages, 0), buffer, len(buffer), utf8):
            return None
        return buffer.value.decode("utf-8") or None
    finally:
        cf.CFRelease(languages)


def system_is_chinese() -> bool:
    # On macOS Qt reports the LANG variable, which Finder leaves unset and a
    # terminal may set to another language, so ask the system itself first.
    language = macos_preferred_language()
    if language is not None:
        return language.replace("_", "-").split("-")[0].lower() == "zh"
    return QLocale.system().language() == QLocale.Language.Chinese
