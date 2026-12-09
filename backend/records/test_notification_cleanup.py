from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from django.test import SimpleTestCase
from .notification_cleanup import cleanup_portal_notifications
from .models import ChatMessage

class CleanupTests(SimpleTestCase):
    def test_only_notifications_at_least_fourteen_days_old(self):
        now = datetime(2026, 10, 12, 12, tzinfo=timezone.utc)
        with patch("records.notification_cleanup.timezone.now", return_value=now), patch("records.notification_cleanup.DeliveryNotificationReceipt.objects") as deliveries, patch("records.notification_cleanup.ChatMessage.objects") as messages:
            deliveries.filter.return_value.delete.return_value = (2, {})
            expired = messages.filter.return_value
            expired.order_by.return_value.values_list.return_value.__getitem__.side_effect = [[1, 2, 3], []]
            expired.filter.return_value.delete.return_value = (3, {ChatMessage._meta.label: 3})
            self.assertEqual(cleanup_portal_notifications.run(), {"deliveries": 2, "notifications": 3})
            deliveries.filter.assert_called_once_with(delivery_key__lt="2026-10-05T00:00")
            messages.filter.assert_called_once_with(is_notification=True, timestamp__lte=now - timedelta(days=14))
            expired.filter.assert_called_once_with(pk__in=[1, 2, 3])
