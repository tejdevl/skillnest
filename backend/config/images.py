from contextlib import contextmanager

from django.core.exceptions import ValidationError
from PIL import Image

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
IMAGE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


@contextmanager
def checked_image(upload):
    if upload.size > MAX_IMAGE_BYTES:
        raise ValidationError("Upload an image no larger than 5 MB.")

    try:
        with Image.open(upload) as image:
            if image.format not in IMAGE_EXTENSIONS or getattr(image, "is_animated", False):
                raise ValidationError("Use a still JPEG, PNG, or WebP image.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValidationError("Use an image of 12 megapixels or fewer.")
            yield image
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP image.") from error
    finally:
        upload.seek(0)
