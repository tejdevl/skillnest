from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APITestCase

from accounts.models import UserProfile
from applications.resumes import PrivateResumeStorage
from messaging.tests import ContextFixtures, INBOX


class PortfolioTests(ContextFixtures, APITestCase):
    upload_url = "/api/auth/me/avatar/"

    @classmethod
    def setUpTestData(cls):
        cls.make_contexts()

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        storage = PrivateResumeStorage(location=directory)
        self.enterContext(patch.object(UserProfile._meta.get_field("avatar"), "storage", storage))

    def picture(self):
        with Image.new("RGB", (200, 100), "#aa2233") as image, BytesIO() as contents:
            image.paste("#2255bb", (100, 0, 200, 100))
            metadata = Image.Exif()
            metadata[270] = "Original image description"
            image.save(contents, "PNG", exif=metadata)
            return SimpleUploadedFile("crop.png", contents.getvalue(), content_type="image/png")

    def upload(self, **crop):
        return self.client.put(self.upload_url, {"image": self.picture(), **crop})

    def test_crop_reencode_replace_and_remove(self):
        self.client.force_authenticate(self.member)
        first = self.upload(x="1", y="0.5", zoom="2")
        self.assertEqual(first.status_code, 200, first.data)
        version = first.data["avatar_version"]
        profile = UserProfile.objects.get(user=self.member)
        image_url = f"/api/auth/avatars/{self.member.pk}/"
        self.assertEqual(self.client.get("/api/auth/me/").data["avatar_version"], version)
        response = self.client.get(image_url, {"v": version})
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", response["Cache-Control"])
        with Image.open(BytesIO(b"".join(response.streaming_content))) as image:
            self.assertEqual((image.format, image.size, image.mode), ("JPEG", (384, 384), "RGB"))
            red, _, blue = image.getpixel((192, 192))
            self.assertGreater(blue, red + 100)
            self.assertFalse(image.getexif())
        with self.captureOnCommitCallbacks(execute=True):
            latest = self.upload(x="0")
        self.assertEqual(latest.status_code, 200)
        self.assertNotEqual(latest.data["avatar_version"], version)
        self.assertFalse(profile.avatar.storage.exists(profile.avatar.name))
        self.assertEqual(self.client.get(image_url, {"v": version}).status_code, 404)
        profile.refresh_from_db()
        with self.captureOnCommitCallbacks(execute=True):
            removal = self.client.delete(self.upload_url)
        self.assertEqual(removal.data["avatar_version"], "")
        self.assertFalse(profile.avatar.storage.exists(profile.avatar.name))
        self.assertEqual(self.client.get(image_url).status_code, 404)

    def test_picture_visibility_is_limited_to_owner_and_conversation_participants(self):
        image_url = f"/api/auth/avatars/{self.owner.pk}/"
        self.assertEqual(self.upload().status_code, 401)
        self.assertEqual(self.client.get(image_url).status_code, 401)
        self.client.force_authenticate(self.owner)
        version = self.upload().data["avatar_version"]
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(image_url).status_code, 404)
        started = self.start("proposal", self.make_proposal().pk)
        self.assertEqual(started.status_code, 201, started.data)
        thread_url = f"{INBOX}{started.data['id']}/"
        thread = self.client.get(thread_url).data
        self.assertEqual(thread["participant_avatar_version"], version)
        self.assertNotIn("participant_email", thread)
        self.assertEqual(thread["participant_id"], self.owner.pk)
        image = self.client.get(image_url)
        self.assertEqual(image.status_code, 200)
        self.assertTrue(b"".join(image.streaming_content).startswith(b"\xff\xd8"))
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(image_url).status_code, 404)
        self.assertEqual(self.client.get(thread_url).status_code, 404)
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(image_url).status_code, 404)

    def test_avatar_input_validation(self):
        self.client.force_authenticate(self.member)
        invalid = SimpleUploadedFile("fake.png", b"<svg></svg>", content_type="image/png")
        self.assertEqual(self.client.put(self.upload_url, {"image": invalid}).status_code, 400)
        oversized = SimpleUploadedFile("big.png", b"z" * (5 * 1024 * 1024 + 1), content_type="image/png")
        self.assertEqual(self.client.put(self.upload_url, {"image": oversized}).status_code, 400)
        for crop in ({"x": "-0.001"}, {"y": "NaN"}, {"zoom": "4"}):
            with self.subTest(crop=crop):
                self.assertEqual(self.upload(**crop).status_code, 400)
        self.assertFalse(UserProfile.objects.filter(user=self.member).exists())

    def test_optional_links_and_availability_do_not_change_account_permissions(self):
        self.client.force_authenticate(self.owner)
        endpoint = "/api/auth/me/"
        self.assertEqual(self.client.get(endpoint).data["github_url"], "")
        response = self.client.patch(endpoint, {
            "github_url": "https://github.com/example",
            "linkedin_url": "https://www.linkedin.com/in/example/",
            "portfolio_url": "http://example.test",
            "availability": "LIMITED",
            "role": "MEMBER",
            "is_staff": True,
            "avatar_version": "ignored",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["portfolio_url"], "http://example.test")
        self.assertEqual(response.data["availability"], "LIMITED")
        self.assertEqual(response.data["role"], "RECRUITER")
        self.assertFalse(response.data["is_staff"])
        self.assertEqual(response.data["avatar_version"], "")
        self.assertEqual(self.client.patch(endpoint, {"github_url": "ftp://example.test"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(endpoint, {"availability": "OTHER"}, format="json").status_code, 400)
