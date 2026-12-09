import logging
import os
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from django.conf import settings

from .services.telegram_service import get_bot_token

logger = logging.getLogger(__name__)
state_dir = Path("/var/lib/ordersportal-guide-feedback")
PHOTO_LIMIT = 5 * 1024 * 1024


class GuideFeedbackThrottle(AnonRateThrottle):
    rate = "5/hour"
    scope = "guide_feedback"


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([GuideFeedbackThrottle])
def guide_feedback(request):
    rating = request.data.get("rating") if isinstance(request.data, dict) else None
    comment = request.data.get("comment", "") if isinstance(request.data, dict) else ""
    if (request.content_type or "").startswith("multipart/form-data") and rating in ("1", "2", "3", "4", "5"):
        rating = int(rating)
    if type(rating) is not int or not 1 <= rating <= 5 or not isinstance(comment, str) or len(comment) > 1500:
        return Response({"detail": "Виберіть оцінку від 1 до 5. Побажання має містити до 1500 символів."}, status=400)
    comment = comment.strip()
    uploads = request.FILES.getlist("photo")
    photo = None
    if uploads:
        try:
            if len(uploads) != 1 or uploads[0].size > PHOTO_LIMIT:
                raise ValueError
            photo = uploads[0].read()
            with Image.open(BytesIO(photo), formats=("JPEG", "PNG")) as image:
                width, height = image.size
                if width + height > 10000 or max(width, height) > 20 * min(width, height):
                    raise ValueError
                extension = "jpg" if image.format == "JPEG" else "png"
                image.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return Response({"detail": "Прикріпіть одне зображення JPG або PNG до 5 МБ."}, status=400)
    try:
        with closing(sqlite3.connect(state_dir / "responses.sqlite3")) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS responses (id INTEGER PRIMARY KEY, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, rating INTEGER NOT NULL, "
                "comment TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0)"
            )
            response_id = db.execute(
                "INSERT INTO responses (rating, comment) VALUES (?, ?)", (rating, comment)
            ).lastrowid
            if photo:
                db.execute("CREATE TABLE IF NOT EXISTS response_photos (response_id INTEGER PRIMARY KEY, extension TEXT NOT NULL, content BLOB NOT NULL)")
                db.execute("INSERT INTO response_photos VALUES (?, ?, ?)", (response_id, extension, photo))
    except sqlite3.Error:
        logger.error("Unable to store dealer guide feedback")
        return Response({"detail": "Не вдалося зберегти відповідь. Спробуйте ще раз."}, status=503)

    chat_id = os.environ.get("ORDER_GUIDE_FEEDBACK_CHAT_ID", "")
    recipient_file = state_dir / "telegram-chat-id"
    if not chat_id and recipient_file.is_file():
        chat_id = recipient_file.read_text().strip()
    if chat_id:
        heading = f"Відгук про інструкцію дилера №{response_id}\nОцінка: {rating}/5"
        message = heading
        if comment:
            message += "\nПобажання: " + comment
        try:
            token = os.getenv("NOTIFICATION_TELEGRAM_BOT_TOKEN") or getattr(
                settings, "NOTIFICATION_TELEGRAM_BOT_TOKEN", ""
            ) or get_bot_token()
            url = f"https://api.telegram.org/bot{token}"
            recipient = int(chat_id)
            if photo:
                long_comment = len(message.encode("utf-16-le")) // 2 > 1024
                response = requests.post(
                    f"{url}/sendPhoto",
                    data={"chat_id": recipient, "caption": heading if long_comment else message},
                    files={"photo": (f"feedback.{extension}", photo, "image/jpeg" if extension == "jpg" else "image/png")},
                    timeout=10,
                )
                if long_comment and response.ok and response.json().get("ok"):
                    response = requests.post(f"{url}/sendMessage", json={"chat_id": recipient, "text": message}, timeout=10)
            else:
                response = requests.post(f"{url}/sendMessage", json={"chat_id": recipient, "text": message}, timeout=10)
            if response.ok and response.json().get("ok"):
                with closing(sqlite3.connect(state_dir / "responses.sqlite3")) as db, db:
                    db.execute("UPDATE responses SET sent = 1 WHERE id = ?", (response_id,))
            else:
                logger.warning("Telegram rejected guide feedback %s (HTTP %s)", response_id, response.status_code)
        except (ValueError, requests.RequestException, sqlite3.Error):
            logger.warning("Telegram delivery failed for guide feedback %s", response_id)
    return Response({"saved": True}, status=201)
