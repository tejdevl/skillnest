from datetime import timedelta
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import CommandError
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from PIL import Image, ImageDraw

from applications.models import Application
from companies.models import Company
from freelancing.models import Contract, Project, Proposal, SavedProject, WorkSubmission
from jobs.models import Job, SavedJob
from messaging.models import Conversation
from moderation.models import Report
from reviews.models import Review
from skills.models import Skill

from .demo import badge, save_picture
from .models import DemoDataset, User, UserProfile


KEY = "platform-demo"
MODELS = (Review, WorkSubmission, Contract, Proposal, Application, Job, Project, Company, User)
COMPANIES = (
    ("Banyan Ledger", "Pune", "Financial technology", "bookkeeping for independent retailers"),
    ("Monsoon Circuit", "Bengaluru", "Climate technology", "building-energy monitoring for office campuses"),
    ("Paper Raft Studio", "Mumbai", "Design services", "accessible interfaces for education publishers"),
    ("Indigo Freight Lab", "Hyderabad", "Logistics", "inventory and fulfilment analytics for regional distributors"),
    ("Tamarind Press", "Chennai", "Publishing", "digital reference guides for technical teams"),
    ("Riverloom Health", "Kochi", "Health technology", "appointment and intake tools for outpatient clinics"),
    ("Copper Truss", "Ahmedabad", "Manufacturing", "quality-control dashboards for small factories"),
    ("Kite & Kiln", "Jaipur", "Retail technology", "catalog and order tools for independent craft sellers"),
    ("Lotus Relay", "Delhi", "Education technology", "course scheduling for vocational training centres"),
    ("Aster Orchard", "Chandigarh", "Agriculture technology", "produce forecasts for growers and local wholesalers"),
    ("Saffron Harbor", "Kolkata", "Hospitality", "reservation management for independent hotels"),
    ("Cobalt Mile", "Lucknow", "Urban mobility", "route planning for community transport operators"),
    ("Delta Birch", "Indore", "Analytics", "stock and demand reports for regional retail chains"),
    ("Pebble Loom", "Coimbatore", "Textiles", "material traceability for small textile mills"),
    ("Evening Crane", "Bhubaneswar", "Renewable energy", "maintenance planning for distributed solar sites"),
)
SPECIALTIES = (
    ("Frontend Engineer", "React,TypeScript,Accessibility", "Accessible dashboard prototype", "Web development",
     "Build responsive report screens, document component states, and verify keyboard navigation."),
    ("Backend Developer", "Python,Django,PostgreSQL", "Validated CSV import API", "Software development",
     "Implement a documented import API, error reporting, and tests using fictional data."),
    ("Product Designer", "Figma,Design systems,User research", "Design library audit", "Product design",
     "Review eight screens and deliver reusable components, interaction notes, and handoff guidance."),
    ("Data Analyst", "SQL,Python,Data visualization", "Operations performance report", "Data analysis",
     "Define three key measures, clean sample data, and deliver reproducible charts and queries."),
    ("Technical Writer", "Markdown,API documentation,Technical writing", "Developer onboarding guide", "Technical writing",
     "Write a quickstart, five worked examples, and a troubleshooting guide for an unfamiliar API."),
    ("QA Engineer", "Playwright,JavaScript,Test planning", "Checkout regression suite", "Quality assurance",
     "Map the critical user paths and deliver browser tests for confirmations, failures, and accessibility."),
    ("Cloud Engineer", "Docker,CI/CD,Monitoring", "Deployment reliability review", "DevOps",
     "Review build and deployment workflows, add health checks, and document rollback procedures."),
    ("Content Designer", "Content strategy,Accessibility,User research", "Account setup copy review", "Content design",
     "Audit onboarding language and provide plain-language copy for forms, errors, and account recovery."),
    ("UX Researcher", "Interviewing,User research,Figma", "Usability research plan", "User research",
     "Define participant criteria, prepare interview prompts, and create a synthesis template."),
    ("Business Analyst", "Process mapping,SQL,Requirements", "Workflow requirements brief", "Business analysis",
     "Map a multi-step approval process, identify exceptions, and write testable acceptance criteria."),
)
MEMBER_NAMES = (
    "Aditi", "Arjun", "Diya", "Kabir", "Meera", "Rohan", "Isha", "Nikhil", "Tara", "Vikram",
    "Anaya", "Neel", "Riya", "Dev", "Anika", "Karan", "Sana", "Aman", "Mira", "Vihaan",
)
RECRUITER_NAMES = ("Leena", "Rahul", "Kavya", "Ibrahim", "Neha")
MODES = ("HYBRID", "REMOTE", "ONSITE")
LOGO_PALETTE = ("#143d63", "#226060", "#684b38", "#40576d", "#334970")


def sample_resume(member, title):
    with Image.new("RGB", (720, 930), "white") as image, BytesIO() as output:
        ImageDraw.Draw(image).multiline_text(
            (52, 60), f"SKILLNEST DEMO RESUME\n\n{member.get_full_name()}\n\nSample application for {title}.\nFictional portfolio prepared for this demonstration.",
            fill="#0b2340", spacing=9,
        )
        image.save(output, "PDF")
        return ContentFile(output.getvalue(), name="demo-resume.pdf")


def seed_platform_dataset(password=None):
    staged = []
    try:
        with transaction.atomic():
            dataset, created = DemoDataset.objects.select_for_update().get_or_create(key=KEY)
            if not created:
                return None
            records = {model._meta.label_lower: [] for model in (*MODELS, UserProfile)}

            def remember(instance):
                records[instance._meta.label_lower].append(instance.pk)
                return instance

            members, recruiters = [], []
            for names, role, users in ((MEMBER_NAMES, User.Role.MEMBER, members),
                                       (RECRUITER_NAMES, User.Role.RECRUITER, recruiters)):
                for index, name in enumerate(names):
                    email = f"{role.lower()}-{index + 1:02d}@platform-demo.skillnest.example"
                    if User.objects.filter(email__iexact=email).exists():
                        raise CommandError("A platform demo account identifier is already in use.")
                    user = remember(User.objects.create_user(
                        email=email, password=password, first_name=name, last_name="Demo", role=role,
                    ))
                    users.append(user)
                    profile = remember(UserProfile.objects.create(
                        user=user, location=COMPANIES[index % len(COMPANIES)][1],
                        headline=SPECIALTIES[index % len(SPECIALTIES)][0] if role == User.Role.MEMBER else "Demo recruiter",
                        bio="Fictional profile for the SkillNest platform demo.",
                    ))
                    if role == User.Role.MEMBER:
                        profile.skills.set(Skill.resolve_names(SPECIALTIES[index % len(SPECIALTIES)][1].split(",")))

            companies = []
            now = timezone.now()
            today = timezone.localdate()
            for index, (name, city, industry, focus) in enumerate(COMPANIES):
                slug = f"platform-demo-company-{index + 1:02d}"
                if Company.objects.filter(slug=slug).exists():
                    raise CommandError("A platform demo company identifier is already in use.")
                company = remember(Company.objects.create(
                    owner=recruiters[index % len(recruiters)], name=f"Demo {name}", slug=slug,
                    description=f"Fictional {industry.lower()} team based in {city}, building {focus}.",
                    location=city, industry=industry, company_size=("11-50", "51-200", "201-500")[index % 3],
                    is_verified=index % 4 == 0,
                ))
                companies.append(company)
                save_picture(company.logo, badge("".join(part[0] for part in name.split() if part != "&")[:2],
                                                 LOGO_PALETTE[index % len(LOGO_PALETTE)], "PNG"), staged)

            jobs = []
            projects = []
            for index in range(25):
                title, skills, _, _, scope = SPECIALTIES[index % len(SPECIALTIES)]
                company = companies[index % len(companies)]
                salary = 520000 + 45000 * index
                job = remember(Job.objects.create(
                    company=company, title=f"Demo {title} · {COMPANIES[index % len(companies)][0]}",
                    description=f"Join the {company.location} team. {scope}", requirements=f"Work samples showing {skills.replace(',', ', ')}.",
                    location=company.location, status=Job.Status.PUBLISHED, published_at=now,
                    work_mode=MODES[index % 3], employment_type="PART_TIME" if index % 5 == 0 else "FULL_TIME",
                    experience=1 + index % 5, salary_min=salary, salary_max=salary + 300000, salary_period=Job.SalaryPeriod.YEARLY,
                    currency="INR", deadline=today + timedelta(days=28 + index),
                ))
                job.required_skills.set(Skill.resolve_names(skills.split(",")))
                jobs.append(job)

            for index in range(20):
                _, skills, title, category, scope = SPECIALTIES[index % len(SPECIALTIES)]
                company_name, city, _, focus = COMPANIES[index % len(COMPANIES)]
                budget = 28000 + index * 3250
                project = remember(Project.objects.create(
                    owner=recruiters[index % len(recruiters)], title=f"Demo {title} · {company_name}",
                    category=category, description=f"{scope} The fictional {city} client works on {focus}.",
                    budget_min=budget, budget_max=budget + 24000, currency="INR", delivery_days=12 + index % 16,
                    status=Project.Status.OPEN, opened_at=now, proposal_deadline=today + timedelta(days=21 + index),
                ))
                project.required_skills.set(Skill.resolve_names(skills.split(",")))
                projects.append(project)

            for index in range(30):
                member, job = members[index % len(members)], jobs[index % len(jobs)]
                application = remember(Application.objects.create(
                    job=job, applicant=member, cover_letter="Demo application with a fictional portfolio and work sample.",
                    status=(Application.Status.APPLIED, Application.Status.SHORTLISTED, Application.Status.REJECTED)[index % 3],
                ))
                save_picture(application.resume, sample_resume(member, job.title), staged)

            for index, project in enumerate(projects):
                member = members[index]
                proposal = remember(Proposal.objects.create(
                    project=project, applicant=member, bid_amount=project.budget_min + 10000,
                    duration_days=project.delivery_days, description="Demo proposal with a discovery milestone and documented handoff.",
                    status=Proposal.Status.ACCEPTED if index < 6 else Proposal.Status.SUBMITTED,
                ))
                if index < 4:
                    remember(Proposal.objects.create(
                        project=project, applicant=members[index + 6], bid_amount=project.budget_min + 15000,
                        duration_days=project.delivery_days, description="Alternative fictional delivery plan.",
                        status=Proposal.Status.REJECTED,
                    ))
                if index < 6:
                    completed = index < 4
                    contract = remember(Contract.objects.create(
                        proposal=proposal, project=project, status=Contract.Status.COMPLETED if completed else Contract.Status.ACTIVE,
                        completed_at=now if completed else None,
                    ))
                    project.set_status(Project.Status.COMPLETED if completed else Project.Status.IN_PROGRESS)
                    remember(WorkSubmission.objects.create(
                        contract=contract, notes="Fictional delivery with instructions and a recorded handoff.",
                        delivery_links=["https://example.com/demo-handoff"],
                        status=WorkSubmission.Status.APPROVED if completed else WorkSubmission.Status.SUBMITTED,
                        reviewed_at=now if completed else None,
                    ))
                    if completed:
                        for reviewer, recipient in ((member, project.owner), (project.owner, member)):
                            remember(Review.objects.create(
                                contract=contract, reviewer=reviewer, recipient=recipient, rating=4 + index % 2,
                                feedback="Demo feedback. Milestones were clear and the handoff was easy to follow.",
                            ))

            dataset.records = records
            dataset.save(update_fields=["records"])
    except Exception:
        for storage, name in staged:
            storage.delete(name)
        raise
    return records


@transaction.atomic
def clean_platform_dataset():
    dataset = DemoDataset.objects.select_for_update().filter(key=KEY).first()
    if not dataset or dataset.records.get("retired"):
        return False
    records = dataset.records

    def ids(model):
        return records.get(model._meta.label_lower, [])

    def external(model, related):
        return model.objects.filter(related).exclude(pk__in=ids(model)).exists()

    # Lock listing and account rows before checking for new activity. Preserve
    # completed contracts and reviews, which are protected by marketplace rules.
    for model in (Company, Job, Project, User):
        list(model.objects.select_for_update().filter(pk__in=ids(model)).order_by("pk").values_list("pk", flat=True))
    if User.objects.filter(pk__in=ids(User)).filter(
        Q(is_staff=True) | Q(is_superuser=True) | Q(groups__isnull=False) | Q(user_permissions__isnull=False),
    ).exists():
        raise CommandError("A platform demo account has elevated privileges.")
    if (
        external(Job, Q(company_id__in=ids(Company)))
        or external(Project, Q(owner_id__in=ids(User)))
        or external(Company, Q(owner_id__in=ids(User)))
        or external(Application, Q(job_id__in=ids(Job)) | Q(applicant_id__in=ids(User)))
        or external(Proposal, Q(project_id__in=ids(Project)) | Q(applicant_id__in=ids(User)))
        or external(Contract, Q(project_id__in=ids(Project)) | Q(proposal_id__in=ids(Proposal)))
        or external(WorkSubmission, Q(contract_id__in=ids(Contract)))
        or external(Review, Q(contract_id__in=ids(Contract)) | Q(reviewer_id__in=ids(User)) | Q(recipient_id__in=ids(User)))
        or Conversation.objects.filter(Q(application_id__in=ids(Application)) | Q(proposal_id__in=ids(Proposal))).exists()
        or Report.objects.filter(
            Q(company_id__in=ids(Company)) | Q(job_id__in=ids(Job)) | Q(project_id__in=ids(Project))
            | Q(review_id__in=ids(Review)) | Q(reporter_id__in=ids(User)),
        ).exists()
        or SavedJob.objects.filter(job_id__in=ids(Job)).exclude(member_id__in=ids(User)).exists()
        or SavedProject.objects.filter(project_id__in=ids(Project)).exclude(user_id__in=ids(User)).exists()
    ):
        raise CommandError("Platform demo records have additional participant activity. No records were changed.")
    if (
        Company.objects.filter(pk__in=ids(Company)).exclude(owner_id__in=ids(User)).exists()
        or Project.objects.filter(pk__in=ids(Project)).exclude(owner_id__in=ids(User)).exists()
        or Job.objects.filter(pk__in=ids(Job)).exclude(company_id__in=ids(Company)).exists()
    ):
        raise CommandError("A platform demo listing has a different owner. No records were changed.")

    User.objects.filter(pk__in=ids(User), is_active=True).update(is_active=False, session_version=F("session_version") + 1)
    Company.objects.filter(pk__in=ids(Company)).update(is_active=False, updated_at=timezone.now())
    Project.objects.filter(pk__in=ids(Project)).update(is_moderated=True, updated_at=timezone.now())
    records["retired"] = True
    dataset.save(update_fields=["records"])
    return True
