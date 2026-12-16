from rest_framework import serializers

from accounts.avatars import avatar_version
from config.serializers import TextField

from .models import Conversation, Message


class ConversationStartSerializer(serializers.Serializer):
    context_type = serializers.ChoiceField(choices=["application", "proposal", "contract"])
    context_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class MarkReadSerializer(serializers.Serializer):
    message_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class MessageWriteSerializer(serializers.Serializer):
    text = TextField(max_length=2000)


class MessageSerializer(serializers.ModelSerializer):
    sender_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Message
        fields = ("id", "sender_id", "text", "created_at")


class ConversationSerializer(serializers.ModelSerializer):
    participant_name = serializers.SerializerMethodField()
    participant_id = serializers.SerializerMethodField()
    participant_avatar_version = serializers.SerializerMethodField()
    context = serializers.SerializerMethodField()
    can_send = serializers.SerializerMethodField()
    last_message = MessageSerializer()
    unread_count = serializers.IntegerField()

    class Meta:
        model = Conversation
        fields = ("id", "participant_name", "participant_id", "participant_avatar_version", "context",
                  "can_send", "last_message", "unread_count", "created_at", "updated_at")

    def _participant(self, conversation):
        return conversation.applicant if self.context["request"].user.pk == conversation.owner_id else conversation.owner

    def get_participant_name(self, conversation):
        participant = self._participant(conversation)
        return participant.get_full_name() or ("Applicant" if participant.pk == conversation.applicant_id else "Owner")

    def get_participant_id(self, conversation):
        return self._participant(conversation).pk

    def get_participant_avatar_version(self, conversation):
        participant = self._participant(conversation)
        return avatar_version(getattr(participant, "profile", None)) if participant.is_active else ""

    def get_context(self, conversation):
        if conversation.application_id:
            return {"type": "application", "id": conversation.application_id, "title": conversation.application.job.title}
        proposal = conversation.proposal
        contract = getattr(proposal, "contract", None)
        return {
            "type": "proposal", "id": proposal.pk, "title": proposal.project.title,
            "contract_id": contract.pk if contract else None,
        }

    def get_can_send(self, conversation):
        context = conversation.application if conversation.application_id else conversation.proposal
        return context.can_message
