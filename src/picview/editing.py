"""Write image edits at source resolution, replacing destinations atomically."""
import os
import base64
import io
import math
import time
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps
from PIL.ImageQt import fromqimage

from .svg import SvgDocument


FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP",
           ".bmp": "BMP", ".gif": "GIF", ".tif": "TIFF", ".tiff": "TIFF", ".svg": "SVG",
           ".heic": "HEIF", ".heif": "HEIF", ".avif": "AVIF", ".jxl": "JXL", ".tga": "TGA"}
# Formats that keep every frame when saved; all others save only the current frame.
ANIMATED_FORMATS = {"GIF", "WEBP", "TIFF", "PNG"}
SAVE_FILTERS = ("PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;BMP (*.bmp);;GIF (*.gif);;TIFF (*.tif *.tiff);;"
                "HEIF (*.heic *.heif);;AVIF (*.avif);;JXL (*.jxl);;TGA (*.tga)")


def transform_image(source, rotation, horizontal, vertical, box):
    if isinstance(source, SvgDocument):
        rendered = source.render(source.size)
        if (rendered.width(), rendered.height()) != source.size:
            raise ValueError("SVG is too large to export as a bitmap at its original resolution")
        source = fromqimage(rendered).convert("RGBA")
    if rotation: source = source.rotate(-rotation, expand=True)
    if horizontal: source = ImageOps.mirror(source)
    if vertical: source = ImageOps.flip(source)
    return source.crop(box)


def mosaic_image(image, box):
    """Average the selected pixels into blocks without retaining hidden detail."""
    result = image.copy()
    region = result.crop(box)
    block = max(8, min(image.size) // 40)
    small = region.resize((max(1, math.ceil(region.width / block)), max(1, math.ceil(region.height / block))), Image.Resampling.BOX)
    result.paste(small.resize(region.size, Image.Resampling.NEAREST), box[:2])
    return result


SPLICE_WAVE_COLOR = (70, 70, 70, 255)
SPLICE_GAP = 12  # pixels of blank space left at a join, for later decoration (e.g. a wavy line)


def wave_geometry(gap):
    """Return (line thickness, spacing between the two lines, largest amplitude that fits in the gap)."""
    thickness = max(1.0, gap / 12)
    spacing = gap * 0.45  # the white space between the two lines
    return thickness, spacing, max(0.0, (gap - spacing - thickness) / 2 - 0.5)


def draw_wave(image, axis, offset, gap, amplitude=None, color=SPLICE_WAVE_COLOR):
    """Draw two parallel sine waves with white space between, along the whole gap strip, in place."""
    if gap < 3: return
    scale = 4  # supersample, then reduce for an anti-aliased line
    width, height = image.size
    length = width if axis == "y" else height
    box = (0, offset, width, offset + gap) if axis == "y" else (offset, 0, offset + gap, height)
    size = (length, gap) if axis == "y" else (gap, length)
    layer = Image.new("RGBA", (size[0] * scale, size[1] * scale), (0, 0, 0, 0))
    thickness, spacing, limit = wave_geometry(gap)
    amplitude = limit if amplitude is None else max(0.0, min(amplitude, limit))
    period = max(gap * 2.0, 8.0)
    draw = ImageDraw.Draw(layer)
    for side in (-1, 1):
        points = []
        for step in range(length * scale + 1):
            t = step / scale
            d = gap / 2 + side * spacing / 2 + amplitude * math.sin(2 * math.pi * t / period)
            points.append((t * scale, d * scale) if axis == "y" else (d * scale, t * scale))
        draw.line(points, fill=color, width=max(1, round(thickness * scale)), joint="curve")
    layer = layer.resize(size, Image.Resampling.LANCZOS)
    region = image.crop(box).convert("RGBA")
    region.alpha_composite(layer)
    image.paste(region.convert(image.mode), box[:2])

def splice_image(image, axis, start, end, gap=SPLICE_GAP, wave=False, amplitude=None, color=SPLICE_WAVE_COLOR):
    """Remove a full-height/width strip and join the remaining regions with a white gap.

    No gap is added when the removed strip touches an edge, since nothing is joined.
    With `wave`, two parallel wavy lines of the given `amplitude` (px, capped to fit) are drawn in the gap.
    """
    if axis not in ("x", "y"): raise ValueError("Invalid splice axis")
    width, height = image.size
    extent = width if axis == "x" else height
    if not 0 <= start < end <= extent or end - start >= extent:
        raise ValueError("A splice must leave at least one pixel")
    if start == 0 or end == extent: gap = 0
    fill = (255, 255, 255, 255) if image.mode == "RGBA" else "white"
    if axis == "x":
        result = Image.new(image.mode, (width - end + start + gap, height), fill)
        result.paste(image.crop((0, 0, start, height)), (0, 0))
        result.paste(image.crop((end, 0, width, height)), (start + gap, 0))
    else:
        result = Image.new(image.mode, (width, height - end + start + gap), fill)
        result.paste(image.crop((0, 0, width, start)), (0, 0))
        result.paste(image.crop((0, end, width, height)), (0, start + gap))
    if wave and gap:
        draw_wave(result, axis, start, gap, amplitude, tuple(color))
    return result


def svg_bytes(source, rotation, horizontal, vertical, box):
    if not isinstance(source, SvgDocument):
        # A raster edit must not leave the unmodified vector content underneath.
        image = transform_image(source, rotation, horizontal, vertical, box)
        output = io.BytesIO()
        image.save(output, format="PNG")
        data = base64.b64encode(output.getvalue()).decode("ascii")
        width, height = image.size
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
                f'<image width="{width}" height="{height}" href="data:image/png;base64,{data}"/></svg>').encode("utf-8")
    namespace = "http://www.w3.org/2000/svg"
    ET.register_namespace("", namespace)
    original = ET.fromstring(source.data)
    width, height = source.size
    view = source.renderer.viewBoxF()
    sx, sy = width / view.width(), height / view.height()
    aspect = original.attrib.get("preserveAspectRatio", "xMidYMid meet")
    offset_x = offset_y = 0
    if "none" not in aspect:
        scale = max(sx, sy) if "slice" in aspect else min(sx, sy)
        sx = sy = scale
        offset_x = (width - view.width() * scale) * (0 if "xMin" in aspect else 1 if "xMax" in aspect else .5)
        offset_y = (height - view.height() * scale) * (0 if "YMin" in aspect else 1 if "YMax" in aspect else .5)
    # Flatten the outer SVG viewport into a group; nested SVG viewports are not
    # rendered consistently by all viewers when their parent is transformed.
    original.tag = f"{{{namespace}}}g"
    for key in ("width", "height", "x", "y", "viewBox", "preserveAspectRatio"):
        original.attrib.pop(key, None)
    matrix = {0: (1, 0, 0, 1, 0, 0), 90: (0, 1, -1, 0, height, 0),
              180: (-1, 0, 0, -1, width, height), 270: (0, -1, 1, 0, 0, width)}[rotation]
    a, b, c, d, e, f = matrix
    if rotation % 180: width, height = height, width
    if horizontal: a, c, e = -a, -c, width - e
    if vertical: b, d, f = -b, -d, height - f
    left, top, right, bottom = box
    root = ET.Element(f"{{{namespace}}}svg", width=str(right - left), height=str(bottom - top),
                      viewBox=f"{left} {top} {right - left} {bottom - top}")
    group = ET.SubElement(root, f"{{{namespace}}}g", transform=f"matrix({a} {b} {c} {d} {e} {f})")
    viewport = ET.SubElement(group, f"{{{namespace}}}g",
        transform=f"translate({offset_x} {offset_y}) scale({sx} {sy}) translate({-view.x()} {-view.y()})")
    viewport.append(original)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def replace_file(source, destination):
    for attempt in range(6):
        try:
            os.replace(source, destination)
            return
        except PermissionError as error:
            # Windows thumbnail readers and scanners can briefly hold the
            # destination. Never remove it before a successful replacement.
            if attempt == 5 or getattr(error, "winerror", None) not in (5, 32, 33): raise
            time.sleep(.03 * 2 ** attempt)


def write_edits(destination, frames, index, rotation, horizontal, vertical, box, loop=0):
    destination = Path(destination)
    fmt = FORMATS.get(destination.suffix.lower())
    if fmt is None: raise ValueError(f"Unsupported image format: {destination.suffix}")
    fd, name = tempfile.mkstemp(prefix=".picview-", suffix=destination.suffix, dir=destination.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        if fmt == "SVG":
            temporary.write_bytes(svg_bytes(frames[index][0], rotation, horizontal, vertical, box))
        else:
            animated = len(frames) > 1 and fmt in ANIMATED_FORMATS
            chosen = frames if animated else [frames[index]]
            images = [transform_image(source, rotation, horizontal, vertical, box) for source, _ in chosen]
            options = {}
            if fmt in {"WEBP", "JXL"}: options.update(lossless=True)
            if fmt in {"HEIF", "AVIF"}: options.update(quality=95)
            if fmt == "JPEG":
                background = Image.new("RGB", images[0].size, "white")
                background.paste(images[0], mask=images[0].getchannel("A"))
                images = [background]
                options.update(quality=95, subsampling=0)
            if animated:
                options.update(save_all=True, append_images=images[1:])
                if fmt != "TIFF": options.update(duration=[delay for _, delay in chosen], loop=loop)
                if fmt == "GIF": options.update(disposal=2)
            images[0].save(temporary, format=fmt, **options)
        replace_file(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
