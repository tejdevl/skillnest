import importlib.util
from pathlib import Path
import tarfile
from unittest import TestCase


spec = importlib.util.spec_from_file_location("skillnest_backup", Path(__file__).resolve().parents[1] / "ops/backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class ArchiveSafetyTests(TestCase):
    def test_names_remain_inside_their_own_volume(self):
        roots = {"media": Path("images"), "private_resumes": Path("private")}
        path = backup.archive_path(tarfile.TarInfo("private_resumes/applications/example.pdf"), roots)
        self.assertEqual(path, Path("private/applications/example.pdf"))
        for name in ("../outside", "media/../outside", "/media/foo", "media/drive:secret", "media/folder\\item"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                backup.archive_path(tarfile.TarInfo(name), roots)

    def test_rejects_non_regular_entries(self):
        unsafe = tarfile.TarInfo("media/link")
        unsafe.type = tarfile.SYMTYPE
        with self.assertRaises(ValueError):
            backup.archive_path(unsafe, {"media": Path("images")})
