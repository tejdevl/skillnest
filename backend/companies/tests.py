from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, models
from django.urls import reverse
from django.utils import timezone
from PIL import Image, PngImagePlugin
from rest_framework.test import APITestCase, APITransactionTestCase

from .images import MAX_IMAGE_BYTES
from .models import Company


User = get_user_model()


class CompanyTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.recruiter = User.objects.create_user(email="recruiter@example.test", role=User.Role.RECRUITER)
        cls.other = User.objects.create_user(email="other@example.test", role=User.Role.RECRUITER)
        cls.member = User.objects.create_user(email="member@example.test")
        cls.fields = {"name": "Blue Peak", "industry": "Technology", "location": "Hyderabad"}
        cls.company = Company.objects.create(owner=cls.recruiter, **cls.fields)

    def detail(self, company=None):
        return reverse("company-detail", args=[(company or self.company).slug])

    def test_anonymous_and_members_can_read_directory_but_cannot_manage(self):
        directory = reverse("company-list")
        mine = reverse("company-mine")
        self.assertEqual(self.client.get(directory).status_code, 200)
        self.assertEqual(self.client.get(self.detail()).status_code, 200)
        self.assertEqual(self.client.post(directory, self.fields).status_code, 401)
        self.assertEqual(self.client.get(mine).status_code, 401)
        self.assertEqual(self.client.delete(self.detail()).status_code, 401)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(directory).status_code, 200)
        self.assertEqual(self.client.post(directory, self.fields).status_code, 403)
        self.assertEqual(self.client.get(mine).status_code, 403)
        self.assertEqual(self.client.patch(self.detail(), {"name": "Changed"}).status_code, 403)

    def test_recruiter_can_create_multiple_companies_with_unique_stable_slugs(self):
        self.client.force_authenticate(self.recruiter)
        fields = {
            **self.fields, "owner": self.other.pk, "is_verified": True, "is_active": False, "slug": "custom",
        }
        first = self.client.post(reverse("company-list"), fields, format="json")
        second = self.client.post(reverse("company-list"), fields, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        created = Company.objects.get(slug=first.data["slug"])
        self.assertNotEqual(created.slug, second.data["slug"])
        self.assertNotEqual(created.slug, self.company.slug)
        self.assertNotEqual(created.slug, "custom")
        self.assertEqual(created.owner, self.recruiter)
        self.assertFalse(created.is_verified)
        self.assertTrue(created.is_active)
        self.assertNotIn("owner", first.data)
        updated = self.client.patch(self.detail(created), {"name": "Blue Ridge"}, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["slug"], created.slug)
        self.assertEqual(updated.data["name"], "Blue Ridge")

    def test_only_owner_can_update_replace_or_archive(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.patch(self.detail(), {"location": "Delhi"}).status_code, 403)
        self.assertEqual(self.client.delete(self.detail()).status_code, 403)
        self.assertEqual(self.client.get(reverse("company-owned-detail", args=[self.company.slug])).status_code, 404)
        self.client.force_authenticate(self.recruiter)
        replacement = {
            **self.fields, "location": "Delhi", "owner": self.other.pk, "is_verified": True, "is_active": False,
        }
        response = self.client.put(self.detail(), replacement, format="json")
        self.assertEqual(response.status_code, 200)
        self.company.refresh_from_db()
        self.assertEqual(self.company.location, "Delhi")
        self.assertEqual(self.company.owner, self.recruiter)
        self.assertFalse(self.company.is_verified)
        self.assertTrue(self.company.is_active)

    def test_archive_preserves_row_but_hides_it_from_the_public_directory(self):
        Company.objects.create(owner=self.other, name="Other company", industry="Retail", location="Delhi")
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.client.delete(self.detail()).status_code, 204)
        self.assertEqual(self.client.get(self.detail()).status_code, 404)
        self.assertEqual(self.client.patch(self.detail(), {"is_active": True}).status_code, 404)
        own = self.client.get(reverse("company-mine")).data
        self.assertEqual(own["count"], 1)
        self.assertFalse(own["results"][0]["is_active"])
        owned = self.client.get(reverse("company-owned-detail", args=[self.company.slug]))
        self.assertEqual(owned.status_code, 200)
        self.assertFalse(owned.data["is_active"])
        self.client.force_authenticate(None)
        public = self.client.get(reverse("company-list")).data
        self.assertEqual([item["name"] for item in public["results"]], ["Other company"])
        self.assertEqual(self.client.get(self.detail()).status_code, 404)

    def test_public_search_filters_and_pagination(self):
        Company.objects.bulk_create([
            Company(owner=self.other, slug=f"firm-{i}", name=f"Firm {i:02d}", industry="Retail",
                    location="Mumbai", description="Design studio")
            for i in range(11)
        ])
        directory = reverse("company-list")
        first = self.client.get(directory).data
        self.assertEqual(first["count"], 12)
        self.assertEqual(len(first["results"]), 9)
        self.assertTrue(first["next"])
        second = self.client.get(directory, {"page": 2}).data
        self.assertEqual(len(second["results"]), 3)
        self.assertEqual(second["results"][0]["name"], "Firm 08")
        self.assertFalse(second["next"])
        results = self.client.get(directory, {"search": "studio", "industry": "RETAIL", "location": "mumb"})
        self.assertEqual(results.data["count"], 11)
        none = self.client.get(directory, {"search": "Blue Peak", "location": "Mumbai"})
        self.assertEqual(none.data["count"], 0)

    def test_field_validation(self):
        self.client.force_authenticate(self.recruiter)
        response = self.client.post(reverse("company-list"), {
            "name": " ", "location": "", "website": "ftp://example.test",
            "company_size": "unknown", "founded_year": timezone.now().year + 1,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {"name", "industry", "location", "website", "company_size", "founded_year"})

    def test_owner_can_restore_company_without_changing_verification(self):
        Company.objects.filter(pk=self.company.pk).update(is_verified=True)
        self.client.force_authenticate(self.recruiter)
        restore = reverse("company-restore", args=[self.company.slug])
        self.assertEqual(self.client.post(restore).status_code, 409)
        self.assertEqual(self.client.delete(self.detail()).status_code, 204)
        self.assertEqual(self.client.get(self.detail()).status_code, 404)
        self.assertEqual(self.client.get(reverse("company-list")).data["count"], 0)
        response = self.client.post(restore, {"owner": self.other.pk, "is_verified": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_active"])
        self.assertTrue(response.data["is_verified"])
        self.company.refresh_from_db()
        self.assertEqual(self.company.owner, self.recruiter)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.detail()).status_code, 200)
        self.assertEqual(self.client.get(reverse("company-list")).data["count"], 1)

    def test_owner_can_permanently_delete_only_archived_company(self):
        self.client.force_authenticate(self.recruiter)
        delete = reverse("company-permanent-delete", args=[self.company.slug])
        self.assertEqual(self.client.delete(delete).status_code, 409)
        self.assertTrue(Company.objects.filter(pk=self.company.pk, is_active=True).exists())
        self.assertEqual(self.client.delete(self.detail()).status_code, 204)
        self.assertEqual(self.client.delete(delete).status_code, 204)
        self.assertFalse(Company.objects.filter(pk=self.company.pk).exists())
        self.assertEqual(self.client.get(reverse("company-owned-detail", args=[self.company.slug])).status_code, 404)
        self.assertEqual(self.client.delete(delete).status_code, 404)

    def test_lifecycle_actions_require_recruiter_ownership(self):
        Company.objects.filter(pk=self.company.pk).update(is_active=False)
        restore = reverse("company-restore", args=[self.company.slug])
        delete = reverse("company-permanent-delete", args=[self.company.slug])
        for user, status_code in [(None, 401), (self.member, 403), (self.other, 404)]:
            self.client.force_authenticate(user)
            with self.subTest(status_code=status_code):
                self.assertEqual(self.client.post(restore).status_code, status_code)
                self.assertEqual(self.client.delete(delete).status_code, status_code)
        self.assertTrue(Company.objects.filter(pk=self.company.pk, is_active=False).exists())

    def test_management_filters_report_unfiltered_owner_counts(self):
        Company.objects.bulk_create([
            Company(owner=self.recruiter, slug=f"archived-{i}", **self.fields, is_active=False) for i in range(10)
        ])
        Company.objects.create(owner=self.other, **self.fields)
        self.client.force_authenticate(self.recruiter)
        mine = reverse("company-mine")
        expected = {"total": 11, "active": 1, "archived": 10}
        for status, count in [("all", 11), ("active", 1), ("archived", 10)]:
            with self.subTest(status=status):
                data = self.client.get(mine, {"status": status}).data
                self.assertEqual(data["counts"], expected)
                self.assertEqual(data["count"], count)
                self.assertEqual(len(data["results"]), min(9, count))
                if status != "all":
                    self.assertTrue(all(company["is_active"] == (status == "active") for company in data["results"]))
        last = self.client.get(mine, {"status": "archived", "page": 2}).data
        self.assertEqual(last["counts"], expected)
        self.assertEqual(len(last["results"]), 1)
        self.assertEqual(self.client.get(mine, {"status": "unknown"}).status_code, 400)

    def test_founded_year_requires_four_digits_and_cannot_be_in_the_future(self):
        self.client.force_authenticate(self.recruiter)
        year = timezone.now().year
        for invalid in [999, 10000, year + 1, f"{year}.0", float(year), f"+{year}", "0001", True]:
            with self.subTest(year=invalid):
                response = self.client.patch(self.detail(), {"founded_year": invalid}, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("founded_year", response.data)
        for value in [1000, str(year), None]:
            self.assertEqual(self.client.patch(self.detail(), {"founded_year": value}, format="json").status_code, 200)
        response = self.client.patch(self.detail(), {"founded_year": ""}, format="multipart")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["founded_year"])

    def test_legacy_records_stay_visible_and_require_corrections_on_edit(self):
        Company.objects.filter(pk=self.company.pk).update(name="  ", founded_year=123, website="ftp://example.com")
        response = self.client.get(self.detail())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["founded_year"], 123)
        self.client.force_authenticate(self.recruiter)
        response = self.client.patch(self.detail(), {"description": "An update"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {"name", "founded_year", "website"})
        self.company.refresh_from_db()
        self.assertEqual(self.company.description, "")
        response = self.client.patch(self.detail(), {
            "name": "  Corrected name  ", "founded_year": 2000, "website": "https://example.com",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Corrected name")


class CompanyHistoryTests(APITransactionTestCase):
    def test_permanent_delete_preserves_dependent_rows_even_with_cascade_relation(self):
        class CompanyHistory(models.Model):
            company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="+")

            class Meta:
                app_label = "companies"
                db_table = "test_company_history"

        def unregister_history():
            del Company._meta.apps.all_models["companies"]["companyhistory"]
            Company._meta.apps.clear_cache()

        def drop_history():
            with connection.schema_editor() as editor:
                editor.delete_model(CompanyHistory)

        self.addCleanup(unregister_history)
        with connection.schema_editor() as editor:
            editor.create_model(CompanyHistory)
        self.addCleanup(drop_history)

        owner = User.objects.create_user(email="history@example.test", role=User.Role.RECRUITER)
        company = Company.objects.create(owner=owner, name="Blue Peak", industry="Design", location="Delhi", is_active=False)
        history = CompanyHistory.objects.create(company=company)
        self.client.force_authenticate(owner)
        delete = reverse("company-permanent-delete", args=[company.slug])
        self.assertEqual(self.client.delete(delete).status_code, 409)
        self.assertTrue(CompanyHistory.objects.filter(pk=history.pk).exists())
        self.assertTrue(Company.objects.filter(pk=company.pk, is_active=False).exists())
        history.delete()
        self.assertEqual(self.client.delete(delete).status_code, 204)


class CompanyImageTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.recruiter = User.objects.create_user(email="image-owner@example.test", role=User.Role.RECRUITER)
        cls.fields = {"name": "Blue Peak", "industry": "Technology", "location": "Hyderabad"}

    def setUp(self):
        media = self.enterContext(TemporaryDirectory())
        self.media_root = Path(media)
        self.enterContext(self.settings(MEDIA_ROOT=media))
        self.client.force_authenticate(self.recruiter)
        self.directory = reverse("company-list")

    def test_upload_reencodes_pixels_under_a_generated_filename_and_can_be_removed(self):
        data = BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "private metadata")
        with Image.new("RGBA", (50, 50), "blue") as picture:
            picture.save(data, format="PNG", pnginfo=metadata)
        upload = SimpleUploadedFile("unsafe.jpg", data.getvalue(), content_type="image/jpeg")
        response = self.client.post(self.directory, {**self.fields, "logo": upload}, format="multipart")
        self.assertEqual(response.status_code, 201)
        company = Company.objects.get(slug=response.data["slug"])
        stored = Path(company.logo.path)
        self.assertTrue(stored.is_relative_to(self.media_root))
        self.assertEqual(stored.suffix, ".png")
        self.assertNotIn("unsafe", stored.name)
        with Image.open(stored) as picture:
            self.assertEqual(picture.size, (50, 50))
            self.assertNotIn("Comment", picture.info)
        self.assertIn("/media/companies/", response.data["logo"])
        updated = self.client.patch(reverse("company-detail", args=[company.slug]), {"logo": ""}, format="multipart")
        self.assertEqual(updated.status_code, 200)
        self.assertIsNone(updated.data["logo"])

    def test_rejects_invalid_unsupported_and_oversized_uploads(self):
        gif = BytesIO()
        large_image = BytesIO()
        with Image.new("RGB", (10, 10)) as picture:
            picture.save(gif, format="GIF")
        with Image.new("L", (4001, 3000)) as picture:
            picture.save(large_image, format="PNG")

        invalid = [
            SimpleUploadedFile("invalid.png", b"Not an image", content_type="image/png"),
            SimpleUploadedFile("unsupported.png", gif.getvalue(), content_type="image/png"),
            SimpleUploadedFile("large.png", b"x" * (MAX_IMAGE_BYTES + 1), content_type="image/png"),
            SimpleUploadedFile("dimensions.png", large_image.getvalue(), content_type="image/png"),
        ]
        for upload in invalid:
            with self.subTest(upload=upload.name):
                response = self.client.post(self.directory, {**self.fields, "cover_image": upload}, format="multipart")
                self.assertEqual(response.status_code, 400)
                self.assertIn("cover_image", response.data)
        self.assertFalse(Company.objects.exists())
        self.assertEqual(list(self.media_root.iterdir()), [])

    def test_permanent_delete_cleans_only_unreferenced_managed_images_after_commit(self):
        company = Company.objects.create(owner=self.recruiter, **self.fields)
        directory = self.media_root / "companies" / company.slug
        directory.mkdir(parents=True)
        logo, cover, old_logo = (directory / f"{index:032x}.png" for index in range(3))
        unrelated = directory / "keep.txt"
        for image in [logo, cover, old_logo, unrelated]:
            image.write_bytes(b"fixture")
        company.logo = logo.relative_to(self.media_root).as_posix()
        company.cover_image = cover.relative_to(self.media_root).as_posix()
        company.save(update_fields=["logo", "cover_image"])
        Company.objects.create(owner=self.recruiter, **self.fields, logo=company.cover_image.name)

        delete = reverse("company-permanent-delete", args=[company.slug])
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            self.assertEqual(self.client.delete(delete).status_code, 409)
        self.assertEqual(callbacks, [])
        self.assertTrue(logo.exists())

        self.assertEqual(self.client.delete(reverse("company-detail", args=[company.slug])).status_code, 204)
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            self.assertEqual(self.client.delete(delete).status_code, 204)
            self.assertTrue(logo.exists())
        self.assertEqual(len(callbacks), 1)
        self.assertFalse(logo.exists())
        self.assertFalse(old_logo.exists())
        self.assertTrue(cover.exists())
        self.assertTrue(unrelated.exists())


class CompanyVerificationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        recruiter = User.objects.create_user(email="company-owner@example.test", role=User.Role.RECRUITER)
        cls.company = Company.objects.create(owner=recruiter, name="Blue Peak", industry="Technology", location="Hyderabad")
        cls.staff = User.objects.create_user(email="admin@example.test", is_staff=True)
        cls.staff.user_permissions.add(Permission.objects.get(codename="change_company"))

    def test_only_staff_with_verification_permission_can_set_badge(self):
        self.client.force_login(self.staff)
        url = reverse("admin:companies_company_change", args=[self.company.pk])
        fields = {"name": self.company.name, "industry": self.company.industry,
                  "location": self.company.location, "is_verified": "on", "is_active": "on"}
        self.assertEqual(self.client.post(url, fields).status_code, 302)
        self.company.refresh_from_db()
        self.assertFalse(self.company.is_verified)
        self.staff.user_permissions.add(Permission.objects.get(codename="verify_company"))
        self.assertEqual(self.client.post(url, fields).status_code, 302)
        self.client.logout()
        response = self.client.get(reverse("company-detail", args=[self.company.slug]))
        self.assertTrue(response.data["is_verified"])
        self.client.force_authenticate(self.company.owner)
        self.assertEqual(self.client.patch(
            reverse("company-detail", args=[self.company.slug]), {"is_verified": False}
        ).status_code, 200)
        self.company.refresh_from_db()
        self.assertTrue(self.company.is_verified)
