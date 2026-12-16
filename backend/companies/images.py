import logging
import re
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db.models import Q
from PIL import Image

from config.images import IMAGE_EXTENSIONS, MAX_IMAGE_BYTES, checked_image

COMPANY_IMAGE_NAME = re.compile(r"[a-f0-9]{32}\.(?:jpg|png|webp)")
logger = logging.getLogger(__name__)


def company_image_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"companies/{instance.slug}/{uuid4().hex}{extension}"


def remove_unreferenced_company_image(companies, storage, slug, name):
    directory, _, filename = name.rpartition("/")
    if directory != f"companies/{slug}" or not COMPANY_IMAGE_NAME.fullmatch(filename):
        return
    if not companies.filter(Q(logo=name) | Q(cover_image=name)).exists():
        try:
            storage.delete(name)
        except OSError:
            logger.warning("Could not remove an unreferenced company image.")


def remove_unreferenced_company_images(companies, storage, slug):
    directory = f"companies/{slug}"
    try:
        _, filenames = storage.listdir(directory)
    except FileNotFoundError:
        return
    except (OSError, NotImplementedError):
        logger.warning("Could not list images for a permanently deleted company.")
        return

    for filename in filenames:
        remove_unreferenced_company_image(companies, storage, slug, f"{directory}/{filename}")


def clean_company_image(upload):
    with checked_image(upload) as original:
        image_format = original.format
        mode = "RGBA" if image_format != "JPEG" else "RGB"
        # Copy pixels into a fresh image so no metadata or embedded bytes are stored.
        with original.convert(mode) as pixels, Image.new(mode, pixels.size) as clean:
            clean.paste(pixels)
            with BytesIO() as output:
                clean.save(output, format=image_format)
                if output.tell() > MAX_IMAGE_BYTES:
                    raise ValidationError("The processed image exceeds 5 MB. Try a smaller image.")
                return ContentFile(output.getvalue(), name=f"image{IMAGE_EXTENSIONS[image_format]}")
