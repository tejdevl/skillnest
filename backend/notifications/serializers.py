from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source="get_kind_display")
    subject = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ("id", "kind", "title", "subject", "status", "created_at", "read_at")

    def get_subject(self, event):
        if event.application_id:
            application = event.application
            return {
                "type": "application", "id": application.pk, "job_id": application.job_id,
                "title": application.job.title, "is_owner": event.recipient_id != application.applicant_id,
            }
        if event.proposal_id:
            proposal = event.proposal
            return {
                "type": "proposal", "id": proposal.pk, "project_id": proposal.project_id,
                "title": proposal.project.title, "is_owner": event.recipient_id == proposal.project.owner_id,
            }
        if event.message_id:
            thread = event.message.conversation
            title = thread.application.job.title if thread.application_id else thread.proposal.project.title
            return {"type": "conversation", "id": thread.pk, "title": title}
        contract = event.contract if event.contract_id else event.submission.contract
        return {"type": "contract", "id": contract.pk, "title": contract.project.title}
