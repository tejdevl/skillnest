from .models import Notification


def notification(kind, recipient_id, relation, record_id, status=""):
    return Notification(
        kind=kind,
        recipient_id=recipient_id,
        event_key=f"{kind}:{record_id}:{recipient_id}:{status}",
        status=status,
        **{f"{relation}_id": record_id},
    )


def notify(kind, recipient_id, relation, record_id, status=""):
    event = notification(kind, recipient_id, relation, record_id, status)
    Notification.objects.bulk_create([event], ignore_conflicts=True)
