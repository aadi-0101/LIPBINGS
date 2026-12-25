from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageOps


def to_webp(file):
    """Return a smaller WebP copy (longest side 1600px) of an image file."""
    file.seek(0)
    img = ImageOps.exif_transpose(Image.open(file))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    img.thumbnail((1600, 1600))
    out = BytesIO()
    img.save(out, "WEBP", quality=82)
    return ContentFile(out.getvalue(), name=Path(file.name).stem + ".webp")
