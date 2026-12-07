"""Raster decoding policy for local, high-resolution image files."""
from PIL import Image, ImageOps
import pillow_heif
import pillow_jxl  # noqa: F401  Registers the JPEG XL reader and writer on import.

# AVIF is read and written by Pillow itself; HEIC/HEIF needs this opener.
pillow_heif.register_heif_opener()

# Formats whose extra "frames" are layers or companion images, not an animation.
SINGLE_FRAME_FORMATS = {"PSD", "HEIF", "DDS", "ICO", "ICNS"}


def frame_count(image):
    """Number of frames to play; layers and companion images are not frames."""
    if image.format in SINGLE_FRAME_FORMATS: return 1
    return getattr(image, "n_frames", 1)


# Accommodate large print sheets while retaining Pillow's bounded pixel check:
# warn above 256 MP and reject above 512 MP, rather than disabling the limit.
Image.MAX_IMAGE_PIXELS = 256_000_000
LARGE_IMAGE_PIXELS = 89_478_485


def decoded_frame(source):
    """Detach a frame, keeping large grayscale images in their compact mode."""
    image = ImageOps.exif_transpose(source)
    if image.width * image.height > LARGE_IMAGE_PIXELS and image.mode in ("L", "RGB", "RGBA"):
        return image
    return image.convert("RGBA")
