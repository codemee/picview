"""Windows folder bundle; macOS application bundle for DMG distribution."""

import sys
import tomllib
from pathlib import Path

root = Path(SPECPATH).parent
version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
is_macos = sys.platform == "darwin"

from PyInstaller.utils.hooks import collect_all

# HEIC and JPEG XL decoders ship native libraries that static analysis misses.
plugin_datas, plugin_binaries, plugin_hidden = [], [], []
for plugin in ("pillow_heif", "pillow_jxl"):
    datas, binaries, hidden = collect_all(plugin)
    plugin_datas += datas
    plugin_binaries += binaries
    plugin_hidden += hidden

a = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root / "src")],
    binaries=plugin_binaries,
    hiddenimports=plugin_hidden,
    datas=[(str(root / "src" / "picview" / "assets" / "picview-icon.png"), "picview/assets"),
           (str(root / "src" / "picview" / "assets" / "picview-icon-macos.png"), "picview/assets"),
           (str(root / "src" / "picview" / "assets" / "picview-icon.ico"), "picview/assets"),
           (str(root / "LICENSE"), "licenses"),
           *plugin_datas],
    # The supported entry point uses Qt, not the legacy Tk implementation.
    excludes=["tkinter", "tkinterdnd2", "customtkinter"],
)
pyz = PYZ(a.pure)
options = dict(
    name="PicView",
    console=False,
    upx=False,
    icon=str(root / "build" / ("picview.icns" if is_macos else "picview.ico")),
)
if is_macos:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **options)
    # PyInstaller rewrites the executable's SDK to Python's (e.g. 14.2), which
    # makes macOS 26 draw the old small traffic lights. Restore the bootloader's.
    from PyInstaller.utils import osx as osxutils
    bootloader_sdk = osxutils.get_macos_sdk_version(exe._bootloader_file("run", ""))
    if bootloader_sdk >= (26, 0, 0):
        osxutils.set_macos_sdk_version(exe.name, *bootloader_sdk)
        osxutils.sign_binary(exe.name, exe.codesign_identity, exe.entitlements_file)
    contents = COLLECT(exe, a.binaries, a.datas, name="PicView", upx=False)
    app = BUNDLE(
        contents,
        name="PicView.app",
        icon=options["icon"],
        bundle_identifier="io.github.codemee.picview",
        info_plist={
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Image",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": [
                    "public.jpeg", "public.png", "public.tiff",
                    "com.compuserve.gif", "com.microsoft.bmp",
                    "org.webmproject.webp", "public.svg-image",
                    "public.heic", "public.heif", "public.avif", "public.jpeg-xl",
                    "com.microsoft.ico", "com.apple.icns", "com.adobe.photoshop-image",
                    "public.truevision-tga-image", "public.pbm",
                ],
            }],
        },
    )
else:
    exe = EXE(
        pyz, a.scripts, [], exclude_binaries=True,
        version=str(root / "build" / "windows-version.txt"),
        **options,
    )
    contents = COLLECT(exe, a.binaries, a.datas, name="PicView", upx=False)
