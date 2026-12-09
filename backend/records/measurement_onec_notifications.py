"""Independent 1C panel outbox for successfully created measurement applications."""
import logging
from celery import shared_task
from django.db import transaction
from .models import CalculationIdempotencyRecord
from utils.get_main_manager import get_contractor_main_manager_bin
from utils.GuidToBin1C import guid_to_1c_bin
from utils.BinToGuid1C import bin_to_guid_1c
from utils.onec_api import send_to_1c

logger = logging.getLogger(__name__)
STATE_KEY = '_measurement_1c_panel'
NOTIFICATION_TEXT = 'Замір!!! Нова заявка.'
PANEL_QUEUE = 'ordersportal-measurement-panel'


def queue_panel_notification(record_id):
    try:
        send_measurement_panel_notification.apply_async(args=[record_id], queue=PANEL_QUEUE, retry=False)
    except Exception:
        # The persisted pending entry is picked up by the existing Beat sweep.
        logger.exception('Measurement 1C panel queue unavailable: record=%s', record_id)


def save_panel_state(record_id, status):
    with transaction.atomic():
        item = CalculationIdempotencyRecord.objects.select_for_update().get(pk=record_id)
        body = dict(item.response_body)
        body[STATE_KEY] = {**body[STATE_KEY], 'status': status}
        item.response_body = body
        item.save(update_fields=['response_body', 'updated_at'])


@shared_task(name='send_measurement_panel_notification')
def send_measurement_panel_notification(record_id):
    with transaction.atomic():
        item = CalculationIdempotencyRecord.objects.select_for_update().filter(pk=record_id, status='succeeded').first()
        state = (item.response_body or {}).get(STATE_KEY, {}) if item else {}
        if not item or state.get('status') != 'pending':
            return 'already_processed'
        # Claim before I/O; duplicate jobs cannot issue another notification.
        item.response_body[STATE_KEY] = {**state, 'status': 'sending'}
        item.save(update_fields=['response_body', 'updated_at'])
    try:
        manager = get_contractor_main_manager_bin(guid_to_1c_bin(state['contractor_guid']))
        if not manager or not any(bytes(manager)):
            save_panel_state(record_id, 'manager_not_found')
            return 'manager_not_found'
        result = send_to_1c('NotifyChatMessage', {
            'managerGuid': bin_to_guid_1c(bytes(manager)),
            'calculationGuid': str(item.calculation_guid),
            'messageText': NOTIFICATION_TEXT,
        })
        outcomes = result.get('results') if isinstance(result, dict) else None
        outcome = outcomes[0] if isinstance(outcomes, list) and outcomes else result
        if isinstance(outcome, dict) and (outcome.get('success') is False or outcome.get('error')):
            status = 'failed'
        elif isinstance(outcome, dict) and (outcome.get('success') is True or outcome.get('ok') is True):
            status = 'sent'
        else:
            status = 'uncertain'
    except Exception:
        # A timeout can occur after delivery. Never automatically resend it.
        logger.exception('Measurement 1C panel delivery uncertain: record=%s', record_id)
        status = 'uncertain'
    save_panel_state(record_id, status)
    return status


def enqueue_pending_panel_notifications():
    ids = list(CalculationIdempotencyRecord.objects.filter(status='succeeded').extra(
        where=["JSON_VALUE([ResponseBody], '$._measurement_1c_panel.status') = %s"],
        params=['pending']).order_by('pk').values_list('pk', flat=True)[:100])
    for record_id in ids:
        queue_panel_notification(record_id)
    return len(ids)
