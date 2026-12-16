"""Create throwaway records for the deployment smoke and restore checks."""

from datetime import timedelta
from io import BytesIO
import os

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from PIL import Image
from pypdf import PdfWriter

from accounts.models import User, UserProfile
from applications.models import Application
from companies.models import Company
from freelancing.models import Contract, Project, Proposal, WorkSubmission
from jobs.models import Job
from messaging.models import Conversation, Message
from moderation.models import AuditLog
from notifications.events import notify
from notifications.models import Notification
from skills.models import Skill


with transaction.atomic():
    if os.environ.get("SKILLNEST_RUN_SMOKE_FIXTURE") != "1" or User.objects.exists():
        raise RuntimeError("Use a fresh disposable deployment database for this fixture.")
    password = os.environ["SKILLNEST_SMOKE_PASSWORD"]
    owner = User.objects.create_user("owner@example.test", password, role=User.Role.RECRUITER, first_name="Recruiter")
    member = User.objects.create_user("member@example.test", password, first_name="Candidate")
    staff = User.objects.create_superuser("staff@example.test", password, first_name="Moderator")
    profile = UserProfile.objects.create(user=member, headline="Demo engineer", experience_years=3)
    skill = Skill.objects.create(name="React")
    profile.skills.add(skill)
    company = Company.objects.create(
        owner=owner, slug="smoke-studio", name="Smoke Studio", description="Fictional product studio",
        industry="Technology", location="Pune", is_verified=True,
    )
    png = BytesIO()
    Image.new("RGB", (12, 12), (48, 110, 210)).save(png, "PNG")
    company.logo.save("logo.png", ContentFile(png.getvalue()))
    deadline = timezone.localdate() + timedelta(days=15)
    job = Job.objects.create(
        company=company, title="Frontend engineer", description="Build accessible screens",
        requirements="React", location="Pune", work_mode="REMOTE", employment_type="FULL_TIME",
        deadline=deadline, status=Job.Status.PUBLISHED, published_at=timezone.now(),
    )
    job.required_skills.add(skill)
    application = Application(job=job, applicant=member, cover_letter="Fictional application")
    pdf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf)
    application.resume.save("resume.pdf", ContentFile(pdf.getvalue()))
    thread = Conversation.objects.create(application=application, owner=owner, applicant=member)
    message = Message.objects.create(conversation=thread, sender=owner, text="Can you meet on Thursday?")
    thread.last_message = message
    thread.save(update_fields=["last_message", "updated_at"])
    notify(Notification.Kind.MESSAGE_RECEIVED, member.pk, "message", message.pk)

    project = Project.objects.create(
        owner=owner, title="Delivered demo dashboard", description="Build a fictional dashboard", category="Technology",
        budget_min=500, budget_max=900, currency="USD", delivery_days=15,
        proposal_deadline=deadline, status=Project.Status.COMPLETED, opened_at=timezone.now(),
    )
    project.required_skills.add(skill)
    proposal = Proposal.objects.create(
        project=project, applicant=member, bid_amount=650, duration_days=12,
        description="Fictional bid", status=Proposal.Status.ACCEPTED,
    )
    contract = Contract.objects.create(project=project, proposal=proposal, status=Contract.Status.COMPLETED,
                                       completed_at=timezone.now())
    WorkSubmission.objects.create(
        contract=contract, notes="Demo delivery", delivery_links=["https://example.test/delivery"],
        status=WorkSubmission.Status.APPROVED, reviewed_at=timezone.now(),
    )
    AuditLog.objects.create(actor=staff, action="company_verification", target_kind="company", target_id=company.pk,
                            reason="Disposable deployment smoke fixture", after={"verified": True})
print("Fictional deployment records ready.")
