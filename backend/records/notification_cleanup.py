import logging
from datetime import timedelta
from zoneinfo import ZoneInfo
from celery import shared_task
from django.utils import timezone
from .models import DeliveryNotificationReceipt, ChatMessage

logger = logging.getLogger(__name__)

@shared_task(name="cleanup_portal_notifications")
def cleanup_portal_notifications():
    now = timezone.now()
    oldest = now.astimezone(ZoneInfo("Europe/Kyiv")).date() - timedelta(days=7)
    deliveries, _ = DeliveryNotificationReceipt.objects.filter(delivery_key__lt=f"{oldest.isoformat()}T00:00").delete()
    expired = ChatMessage.objects.filter(is_notification=True, timestamp__lte=now - timedelta(days=14))
    notifications = 0
    while ids := list(expired.order_by("pk").values_list("pk", flat=True)[:500]):
        _, deleted = expired.filter(pk__in=ids).delete()
        notifications += deleted.get(ChatMessage._meta.label, 0)
    logger.info("Portal notification cleanup: deliveries=%s notifications=%s", deliveries, notifications)
    return {"deliveries": deliveries, "notifications": notifications}
