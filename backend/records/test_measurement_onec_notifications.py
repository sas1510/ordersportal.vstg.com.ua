import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from django.test import SimpleTestCase
from .measurement_onec_notifications import send_measurement_panel_notification, STATE_KEY
from .measurement_notifications import record_measurement_notification


class MeasurementPanelNotificationTests(SimpleTestCase):
    def setUp(self):
        self.item = SimpleNamespace(pk=7, calculation_guid=uuid.uuid4(), save=MagicMock(),
            response_body={STATE_KEY: {'status': 'pending', 'contractor_guid': str(uuid.uuid4())},
                           '_measurement_telegram': {'status': 'sent'}})
        for name in ['transaction.atomic', 'CalculationIdempotencyRecord.objects']:
            p = patch('records.measurement_onec_notifications.' + name)
            mock = p.start()
            self.addCleanup(p.stop)
            if name.endswith('objects'):
                self.objects = mock
        self.objects.select_for_update.return_value.filter.return_value.first.return_value = self.item
        self.objects.select_for_update.return_value.get.return_value = self.item

    @patch('records.measurement_onec_notifications.send_to_1c', return_value={'success': True})
    @patch('records.measurement_onec_notifications.get_contractor_main_manager_bin', return_value=b'1'*16)
    def test_exact_panel_message_and_document_only_once(self, manager, send):
        self.assertEqual(send_measurement_panel_notification.run(7), 'sent')
        send.assert_called_once()
        query, payload = send.call_args.args
        self.assertEqual(query, 'NotifyChatMessage')
        self.assertEqual(payload['messageText'], 'Замір!!! Нова заявка.')
        self.assertEqual(payload['calculationGuid'], str(self.item.calculation_guid))
        self.assertTrue(payload['managerGuid'])
        self.assertEqual(send_measurement_panel_notification.run(7), 'already_processed')
        send.assert_called_once()
        self.assertEqual(self.item.response_body['_measurement_telegram']['status'], 'sent')

    @patch('records.measurement_onec_notifications.send_to_1c', side_effect=TimeoutError())
    @patch('records.measurement_onec_notifications.get_contractor_main_manager_bin', return_value=b'1'*16)
    def test_ambiguous_delivery_does_not_resend_or_fail_application(self, manager, send):
        self.assertEqual(send_measurement_panel_notification.run(7), 'uncertain')
        self.assertEqual(send_measurement_panel_notification.run(7), 'already_processed')
        send.assert_called_once()

    @patch('records.measurement_onec_notifications.send_to_1c')
    def test_unmarked_or_failed_application_is_not_sent(self, send):
        self.item.response_body = {'success': True}
        self.assertEqual(send_measurement_panel_notification.run(7), 'already_processed')
        self.objects.select_for_update.return_value.filter.return_value.first.return_value = None
        self.assertEqual(send_measurement_panel_notification.run(7), 'already_processed')
        send.assert_not_called()

    @patch('records.measurement_onec_notifications.send_to_1c')
    @patch('records.measurement_onec_notifications.get_contractor_main_manager_bin', return_value=None)
    def test_missing_manager_does_not_notify_another_recipient(self, manager, send):
        self.assertEqual(send_measurement_panel_notification.run(7), 'manager_not_found')
        send.assert_not_called()

    def test_new_success_queues_both_channels_after_commit(self):
        self.item.response_body = {'success': True}
        request = SimpleNamespace(user=SimpleNamespace(pk=78, user_id_1C=b'1'*16, full_name='dealer'), data={'items_count': 2})
        with patch('records.measurement_notifications.transaction.atomic'), patch('records.measurement_notifications.CalculationIdempotencyRecord.objects') as objects, patch('records.measurement_notifications.transaction.on_commit') as commit:
            objects.select_for_update.return_value.filter.return_value.first.return_value = self.item
            record_measurement_notification(request, self.item.calculation_guid, str(uuid.uuid4()))
            self.assertEqual(self.item.response_body[STATE_KEY]['status'], 'pending')
            self.assertEqual(commit.call_count, 2)


class MeasurementPanelQueueTests(SimpleTestCase):
    @patch('records.measurement_onec_notifications.send_measurement_panel_notification.apply_async')
    def test_only_production_panel_queue_is_used(self, enqueue):
        from .measurement_onec_notifications import queue_panel_notification
        queue_panel_notification(7)
        enqueue.assert_called_once_with(args=[7], queue='ordersportal-measurement-panel', retry=False)
