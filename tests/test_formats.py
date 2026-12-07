import pytest
from PIL import Image

from picview.editing import FORMATS, write_edits
from picview.file_actions import image_dimensions, pillow_qimage
from picview.network_io import decode_network_image
from picview.raster import decoded_frame, frame_count
from picview.utils import IMAGE_SUFFIXES, image_files

NEW_FORMATS = {
    ".heic": "HEIF", ".heif": "HEIF", ".avif": "AVIF", ".jxl": "JXL", ".ico": "ICO",
    ".icns": "ICNS", ".tga": "TGA", ".dds": "DDS", ".ppm": "PPM",
}
SAVABLE = [".heic", ".heif", ".avif", ".jxl", ".tga"]


def sample(width=96, height=64):
    image = Image.new("RGBA", (width, height))
    image.putdata([(x * 2, y * 3, (x + y) % 255, 255) for y in range(height) for x in range(width)])
    return image


def test_every_new_suffix_is_listed():
    expected = {".heic", ".heif", ".avif", ".jxl", ".ico", ".icns", ".psd", ".tga", ".dds",
                ".ppm", ".pgm", ".pbm", ".pnm"}
    assert expected <= IMAGE_SUFFIXES


@pytest.mark.parametrize("suffix,fmt", NEW_FORMATS.items())
def test_new_formats_decode_through_pillow(tmp_path, suffix, fmt):
    path = tmp_path / f"image{suffix}"
    sample().save(path, format=fmt)
    with Image.open(path) as opened:
        assert opened.format == fmt
        assert frame_count(opened) == 1
        frame = decoded_frame(opened)
    assert frame.mode == "RGBA" and frame.width > 0 and frame.height > 0
    assert image_dimensions(path) is not None
    assert not pillow_qimage(path).isNull()


def test_folder_scan_includes_new_formats(tmp_path):
    names = []
    for suffix, fmt in NEW_FORMATS.items():
        name = f"pic{suffix}"
        sample().save(tmp_path / name, format=fmt)
        names.append(name)
    (tmp_path / "notes.txt").write_text("not an image")
    assert sorted(path.name for path in image_files(tmp_path)) == sorted(names)


def test_psd_layers_are_not_treated_as_animation(tmp_path):
    # PSD cannot be written by Pillow; build a minimal valid one-layer RGB file by hand.
    import struct
    width, height = 4, 3
    header = b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, height, width, 8, 3)
    pixels = bytes([200] * (width * height)) + bytes([100] * (width * height)) + bytes([50] * (width * height))
    body = struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">H", 0) + pixels
    path = tmp_path / "flat.psd"
    path.write_bytes(header + body)
    with Image.open(path) as opened:
        assert opened.format == "PSD"
        assert frame_count(opened) == 1
        assert decoded_frame(opened).getpixel((0, 0)) == (200, 100, 50, 255)


@pytest.mark.parametrize("suffix", SAVABLE)
def test_savable_formats_round_trip(tmp_path, suffix):
    assert suffix in FORMATS
    source = tmp_path / "source.png"
    sample().save(source)
    with Image.open(source) as opened:
        frames = [(decoded_frame(opened), 100)]
    destination = tmp_path / f"saved{suffix}"
    write_edits(destination, frames, 0, 90, False, False, (0, 0, 64, 96))
    with Image.open(destination) as saved:
        assert saved.size == (64, 96)


def test_lossless_formats_preserve_pixels(tmp_path):
    source = sample()
    for suffix in (".jxl", ".tga"):
        destination = tmp_path / f"exact{suffix}"
        write_edits(destination, [(source, 100)], 0, 0, False, False, (0, 0, *source.size))
        with Image.open(destination) as saved:
            assert saved.convert("RGBA").tobytes() == source.tobytes()


def test_network_loader_decodes_new_formats(tmp_path):
    path = tmp_path / "remote.heic"
    sample().save(path, format="HEIF")
    frames, loop, version = decode_network_image(path)
    assert len(frames) == 1 and frames[0][0].size == (96, 64)
