from datetime import timedelta
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import CommandError
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import Collector, ProtectedError, RestrictedError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from companies.images import remove_unreferenced_company_image
from companies.models import Company
from freelancing.models import Project
from jobs.models import Job
from moderation.models import AuditLog
from skills.models import Skill

from .avatars import AVATAR_SIZE, remove_avatar
from .models import DemoDataset, User, UserProfile

DATASET_KEY = "professional-demo"
MEMBER_EMAIL = "avery@demo.skillnest.example"
RECRUITER_EMAIL = "sam@demo.skillnest.example"
MODELS = (Job, Project, Company, User)

CATALOG = [
    {
        "slug": "demo-lavender-harbor", "name": "Lavender Harbor", "industry": "Financial technology", "city": "Pune",
        "company_description": "A product studio building cash-flow tools for independent retailers and small finance teams.",
        "logo": "LH", "color": "#632a91",
        "job": "Frontend Engineer", "work_mode": "HYBRID", "employment": "FULL_TIME", "experience": 2,
        "salary": (900000, 1350000), "skills": ["React", "TypeScript", "Accessibility"],
        "job_description": "Build accessible transaction summaries and reporting screens. Work with design and data teams to improve keyboard navigation, reduce load times, and document reusable components.",
        "project": "Accessible merchant dashboard", "category": "Web development", "budget": (900, 1600), "days": 21,
        "project_description": "Deliver four responsive dashboard views for a fictional retailer, including summary cards, transaction filters, and empty states. Include component documentation and a keyboard-accessibility walkthrough.",
    },
    {
        "slug": "demo-orbit-field", "name": "Orbit Field", "industry": "Climate technology", "city": "Bengaluru",
        "company_description": "A climate data company that helps operations teams measure and reduce building energy use.",
        "logo": "OF", "color": "#225e64",
        "job": "Backend Developer", "work_mode": "REMOTE", "employment": "FULL_TIME", "experience": 3,
        "salary": (1250000, 1800000), "skills": ["Python", "Django", "PostgreSQL"],
        "job_description": "Develop and maintain APIs that collect, validate, and summarize building energy readings. Own test coverage for data imports and collaborate with analysts on reliable reporting.",
        "project": "Energy readings import API", "category": "Software development", "budget": (1200, 2200), "days": 28,
        "project_description": "Create a Django API that accepts a documented CSV format, validates readings, and reports row-level import errors. Deliver automated tests and example requests using fictional meter data.",
    },
    {
        "slug": "demo-paper-and-pixel", "name": "Paper & Pixel", "industry": "Design services", "city": "Mumbai",
        "company_description": "An independent design practice focused on interfaces and editorial systems for education products.",
        "logo": "PP", "color": "#833853",
        "job": "Product Designer", "work_mode": "HYBRID", "employment": "FULL_TIME", "experience": 2,
        "salary": (850000, 1250000), "skills": ["Figma", "Design systems", "User research"],
        "job_description": "Prototype and test learning interfaces, maintain an accessible design library, and work with engineers on clear handoffs for course discovery and enrollment flows.",
        "project": "Learning platform design system", "category": "Product design", "budget": (1000, 1800), "days": 18,
        "project_description": "Audit eight existing fictional screens and deliver a Figma library with spacing, type, forms, status indicators, and usage notes. Include responsive examples for course cards and forms.",
    },
    {
        "slug": "demo-kestrel-data", "name": "Kestrel Data", "industry": "Analytics", "city": "Hyderabad",
        "company_description": "A small analytics team that makes inventory and supply-chain metrics easier to investigate.",
        "logo": "KD", "color": "#354c7b",
        "job": "Data Analyst", "work_mode": "ONSITE", "employment": "FULL_TIME", "experience": 1,
        "salary": (650000, 1000000), "skills": ["SQL", "Python", "Data visualization"],
        "job_description": "Investigate changes in stock and fulfillment metrics, improve reporting queries, and prepare clear weekly summaries for product and operations teams.",
        "project": "Inventory performance report", "category": "Data analysis", "budget": (650, 1100), "days": 12,
        "project_description": "Analyze sample inventory data, define three fulfillment measures, and create reusable SQL queries and charts. Deliver a short report explaining seasonality and gaps in the source data.",
    },
    {
        "slug": "demo-common-thread", "name": "Common Thread", "industry": "Digital publishing", "city": "Chennai",
        "company_description": "A publishing collective creating practical guides and reference material for software teams.",
        "logo": "CT", "color": "#5a477f",
        "job": "Technical Writer", "work_mode": "REMOTE", "employment": "PART_TIME", "experience": 2,
        "salary": (480000, 720000), "skills": ["Technical writing", "Markdown", "API documentation"],
        "job_description": "Interview product engineers, organize reference content, and write tested quickstarts and migration guides with consistent examples and plain-language explanations.",
        "project": "API onboarding guide", "category": "Technical writing", "budget": (450, 850), "days": 10,
        "project_description": "Write a quickstart and five worked examples for a fictional team calendar API. Deliver Markdown, a glossary, and notes for common errors so a new developer can complete their first request.",
    },
]


def badge(text, background, image_format):
    with Image.new("RGB", (AVATAR_SIZE, AVATAR_SIZE), background) as image, BytesIO() as output:
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((22, 22, 362, 362), radius=72, outline="#dec3f4", width=5)
        draw.text((192, 192), text, fill="#ffffff", anchor="mm", font=ImageFont.load_default(size=120))
        image.save(output, image_format)
        return ContentFile(output.getvalue(), name="badge.jpg" if image_format == "JPEG" else "badge.png")


def save_picture(field, image, staged):
    field.save(image.name, image, save=False)
    staged.append((field.storage, field.name))
    field.instance.save(update_fields=[field.field.name])


def seed_dataset(password):
    staged = []
    try:
        with transaction.atomic():
            dataset, created = DemoDataset.objects.select_for_update().get_or_create(key=DATASET_KEY)
            if not created:
                return False
            if User.objects.filter(email__in=[MEMBER_EMAIL, RECRUITER_EMAIL]).exists() or Company.objects.filter(
                slug__in=[item["slug"] for item in CATALOG],
            ).exists():
                raise CommandError("A demo identifier is already in use. Existing records were preserved.")

            member = User.objects.create_user(email=MEMBER_EMAIL, first_name="Avery", last_name="Demo", password=password)
            recruiter = User.objects.create_user(email=RECRUITER_EMAIL, first_name="Sam", last_name="Demo",
                                                 role=User.Role.RECRUITER, password=password)
            member_profile = UserProfile.objects.create(
                user=member, headline="Frontend developer and accessibility advocate", location="Pune",
                education="BSc in Computer Science", bio="I build accessible interfaces and document reusable patterns for small teams.",
                availability=UserProfile.Availability.AVAILABLE, experience_years=3, preferred_work_mode="REMOTE",
                preferred_location="India",
            )
            member_profile.skills.set(Skill.resolve_names(["React", "TypeScript", "Accessibility", "Figma"]))
            recruiter_profile = UserProfile.objects.create(
                user=recruiter, headline="Technical recruiter for growing product teams", location="Bengaluru",
                bio="I help small product teams hire across engineering, design, analytics, and documentation.",
                availability=UserProfile.Availability.AVAILABLE,
            )
            save_picture(member_profile.avatar, badge("AD", "#632a91", "JPEG"), staged)
            save_picture(recruiter_profile.avatar, badge("SD", "#354c7b", "JPEG"), staged)
            records = {
                User._meta.label_lower: [member.pk, recruiter.pk],
                UserProfile._meta.label_lower: [member_profile.pk, recruiter_profile.pk],
                Company._meta.label_lower: [], Job._meta.label_lower: [], Project._meta.label_lower: [],
                "company_logos": {},
            }
            for index, item in enumerate(CATALOG):
                company = Company.objects.create(
                    owner=recruiter, slug=item["slug"], name=f'Demo {item["name"]}', description=item["company_description"],
                    industry=item["industry"], location=item["city"], company_size="11-50",
                )
                save_picture(company.logo, badge(item["logo"], item["color"], "PNG"), staged)
                records["company_logos"][str(company.pk)] = company.logo.name
                deadline = timezone.localdate() + timedelta(days=30 + index * 4)
                skills = Skill.resolve_names(item["skills"])
                job = Job.objects.create(
                    company=company, title=f'Demo {item["job"]}', description=item["job_description"],
                    requirements=f'Experience with {", ".join(item["skills"])} and clear examples of prior work.',
                    location=item["city"], work_mode=item["work_mode"], employment_type=item["employment"],
                    experience=item["experience"], salary_min=item["salary"][0], salary_max=item["salary"][1],
                    salary_period=Job.SalaryPeriod.YEARLY, currency="INR", deadline=deadline,
                    status=Job.Status.PUBLISHED, published_at=timezone.now(),
                )
                project = Project.objects.create(
                    owner=recruiter, title=f'Demo {item["project"]}', description=item["project_description"],
                    category=item["category"], budget_min=item["budget"][0], budget_max=item["budget"][1], currency="USD",
                    proposal_deadline=deadline, delivery_days=item["days"], status=Project.Status.OPEN, opened_at=timezone.now(),
                )
                job.required_skills.set(skills)
                project.required_skills.set(skills)
                for record in (company, job, project):
                    records[record._meta.label_lower].append(record.pk)
            dataset.records = records
            dataset.save(update_fields=["records"])
    except Exception:
        for storage, name in staged:
            storage.delete(name)
        raise
    return True


def check_collector(collector, manifest):
    def extra(queryset):
        model = queryset.model
        return not model._meta.auto_created and queryset.exclude(pk__in=manifest.get(model._meta.label_lower, [])).exists()

    for model, rows in collector.data.items():
        if not model._meta.auto_created and any(row.pk not in manifest.get(model._meta.label_lower, []) for row in rows):
            raise CommandError("Demo records have untracked dependencies. No data was removed.")
    if any(extra(queryset) for queryset in collector.fast_deletes):
        raise CommandError("Demo records have untracked dependencies. No data was removed.")
    for groups in collector.field_updates.values():
        for group in groups:
            # Unlink JWT bookkeeping for a deleted demo account.
            if hasattr(group, "model"):
                tracked = group.model is OutstandingToken or not extra(group)
            else:
                tracked = all(row.pk in manifest.get(row._meta.label_lower, []) for row in group)
            if not tracked:
                raise CommandError("Demo cleanup would modify an untracked record. No data was removed.")


@transaction.atomic
def clean_dataset():
    dataset = DemoDataset.objects.select_for_update().filter(key=DATASET_KEY).first()
    if not dataset:
        return False
    records = dataset.records
    companies = []
    avatars = []
    try:
        for model in MODELS:
            rows = list(model.objects.select_for_update().filter(pk__in=records.get(model._meta.label_lower, [])))
            ids = [row.pk for row in rows]
            if AuditLog.objects.filter(target_kind=model._meta.model_name, target_id__in=ids).exists():
                raise CommandError("Demo records have protected moderation history. No data was removed.")
            if model is Company:
                companies = rows
            if model is User:
                if User.objects.filter(pk__in=ids).filter(
                    Q(is_staff=True) | Q(is_superuser=True) | Q(groups__isnull=False) | Q(user_permissions__isnull=False),
                ).exists():
                    raise CommandError("A demo account has elevated privileges. No data was removed.")
                avatars = list(UserProfile.objects.filter(pk__in=records.get(UserProfile._meta.label_lower, [])))
            collector = Collector(using="default")
            collector.collect(rows)
            check_collector(collector, records)
            collector.delete()
    except (ProtectedError, RestrictedError) as error:
        raise CommandError("Demo records have protected history. No data was removed.") from error
    dataset.delete()
    for company in companies:
        original_logo = records.get("company_logos", {}).get(str(company.pk), "")
        for name in {original_logo, company.logo.name, company.cover_image.name} - {None, ""}:
            transaction.on_commit(lambda company=company, name=name: remove_unreferenced_company_image(
                Company.objects.all(), company.logo.storage, company.slug, name,
            ), robust=True)
    for profile in avatars:
        transaction.on_commit(lambda profile=profile: remove_avatar(profile.avatar.storage, profile.avatar.name), robust=True)
    return True
