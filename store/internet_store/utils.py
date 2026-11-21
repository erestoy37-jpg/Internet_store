import os
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_SIDE = 2000   # довша сторона не більша за 2000 px (None — не зменшувати)
QUALITY = 85      # якість webp: 80–90 — золота середина


def to_webp(field_file):
    """Приймає завантажений файл, повертає (нове_ім'я.webp, ContentFile)."""
    field_file.open()
    img = Image.open(field_file)
    img = ImageOps.exif_transpose(img)  # враховує поворот із фото з телефона

    # webp вміє RGB та RGBA; решту режимів (P, L, CMYK…) приводимо до них
    has_alpha = img.mode in ("RGBA", "LA") or "transparency" in img.info
    img = img.convert("RGBA" if has_alpha else "RGB")

    if MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)

    buffer = BytesIO()
    img.save(buffer, format="WEBP", quality=QUALITY, method=6)

    base = os.path.splitext(os.path.basename(field_file.name))[0]
    return f"{base}.webp", ContentFile(buffer.getvalue())