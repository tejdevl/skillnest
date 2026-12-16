from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage, storages
from pypdf import PdfReader
from pypdf.errors import PyPdfError


MAX_RESUME_BYTES = 5 * 1024 * 1024


class PrivateResumeStorage(FileSystemStorage):
    def url(self, name):
        raise NotImplementedError("Resume files do not have public URLs.")


def resume_storage():
    return storages["private_resumes"]


def resume_path(instance, filename):
    return f"applications/{uuid4().hex}.pdf"


def validate_resume(upload):
    if upload.size > MAX_RESUME_BYTES:
        raise ValidationError("Choose a PDF no larger than 5 MB.")
    if not upload.name.lower().endswith(".pdf"):
        raise ValidationError("Choose a PDF file.")

    try:
        upload.seek(0)
        if not upload.read(8).startswith(b"%PDF-"):
            raise ValidationError("Choose a valid PDF file.")
        upload.seek(0)
        reader = PdfReader(upload, strict=True)
        if reader.is_encrypted or not reader.pages:
            raise ValidationError("Choose an unlocked PDF with at least one page.")
    except (PyPdfError, ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError) as error:
        raise ValidationError("Choose a valid, unlocked PDF file.") from error
    finally:
        upload.seek(0)
