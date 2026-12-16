import logging
import re
from io import BytesIO
from pathlib import PurePosixPath
from uuid import uuid4

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps

from config.images import checked_image

AVATAR_SIZE = 384
AVATAR_NAME = re.compile(r"profile_avatars/[0-9]+/[a-f0-9]{32}\.jpg")
logger = logging.getLogger(__name__)


def avatar_path(instance, filename):
    return f"profile_avatars/{instance.user_id}/{uuid4().hex}.jpg"


def avatar_version(profile):
    name = profile.avatar.name if profile and profile.avatar else ""
    return PurePosixPath(name).stem if AVATAR_NAME.fullmatch(name) else ""


def clean_avatar(upload, x, y, zoom):
    with checked_image(upload) as original, ImageOps.exif_transpose(original) as image:
        width, height = image.size
        side = max(1, round(min(width, height) / float(zoom)))
        left = round((width - side) * float(x))
        top = round((height - side) * float(y))
        with image.crop((left, top, left + side, top + side)) as cropped:
            with cropped.convert("RGBA") as rgba, rgba.resize((AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS) as pixels:
                with Image.new("RGB", pixels.size, "#faf7fd") as clean, BytesIO() as output:
                    clean.paste(pixels, mask=pixels.getchannel("A"))
                    clean.save(output, "JPEG", quality=88)
                    return ContentFile(output.getvalue(), name="avatar.jpg")


def remove_avatar(storage, name):
    from .models import UserProfile

    if name and AVATAR_NAME.fullmatch(name) and not UserProfile.objects.filter(avatar=name).exists():
        try:
            storage.delete(name)
        except OSError:
            logger.warning("Could not remove an unreferenced profile picture.")


def replace_avatar(user, image):
    from .models import User, UserProfile

    stored = None
    try:
        with transaction.atomic():
            # Serialize picture writes with profile edits and concurrent replacements.
            user = User.objects.select_for_update().get(pk=user.pk)
            profile, _ = UserProfile.objects.get_or_create(user=user)
            previous = profile.avatar.name
            storage = profile.avatar.storage
            if image is None:
                profile.avatar = ""
            else:
                profile.avatar.save(image.name, image, save=False)
                stored = profile.avatar.name
            profile.save(update_fields=["avatar"])
            transaction.on_commit(lambda: remove_avatar(storage, previous), robust=True)
            user.profile = profile
    except Exception:
        if stored:
            remove_avatar(storage, stored)
        raise
    return user
