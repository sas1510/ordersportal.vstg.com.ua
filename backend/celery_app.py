import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')

app = Celery('backend')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.conf.beat_schedule = {
    **app.conf.beat_schedule,
    'pending-measurement-order-notifications': {
        'task': 'enqueue_pending_measurement_order_notifications',
        'schedule': 300.0,
    },
}
# у celery.py додайте цей рядок ПЕРЕД autodiscover_tasks
app.conf.imports = ('utils.tasks', 'records.notification_cleanup', 'records.measurement_notifications')

# Цей рядок критично важливий!
app.autodiscover_tasks()


# Keep new 1C panel jobs away from older preview workers sharing the broker.
from kombu import Queue
_panel_queue = 'ordersportal-measurement-panel'
_existing_queues = tuple(app.conf.task_queues or (Queue(app.conf.task_default_queue),))
if not any(queue.name == _panel_queue for queue in _existing_queues):
    app.conf.task_queues = _existing_queues + (Queue(_panel_queue),)
