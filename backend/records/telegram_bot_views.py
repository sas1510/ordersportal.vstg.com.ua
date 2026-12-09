import ast
import hashlib
import secrets
from collections import Counter
from datetime import date as date_type, datetime, time, timedelta

from django.conf import settings
from asgiref.sync import async_to_sync
from django.db import DatabaseError, transaction, connection
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from backend.utils.GuidToBin1C import guid_to_1c_bin
from backend.utils.BinToGuid1C import bin_to_guid_1c
from backend.utils.onec_api import send_to_1c
from reclamations.views import get_claim_files
from backend.utils.logging_setup import logger
from backend.permissions import IsAdminJWT
from users.models import CustomUser
from .models import TelegramBotApiKey, TelegramPortalLink
from .order_confirmation import check_order_confirmation
from .views import (
    get_orders_by_period_and_contractor, _notify_order_confirmation_participants,
    execute_stored_procedure, execute_additional_orders_procedure, _download_order_file_content,
)


class HasTelegramBotApiKey(BasePermission):
    message = "\u041d\u0435\u0434\u0456\u0439\u0441\u043d\u0438\u0439 \u043a\u043b\u044e\u0447 \u0434\u043e\u0441\u0442\u0443\u043f\u0443 Telegram-\u0431\u043e\u0442\u0430."

    def has_permission(self, request, view):
        supplied_key = (request.headers.get("X-Portal-Bot-Key") or "").strip()
        if not supplied_key:
            return False

        # Keep the env key working during a gradual production rollout.
        env_key = (getattr(settings, "TELEGRAM_BOT_API_KEY", "") or "").strip()
        if env_key and secrets.compare_digest(supplied_key, env_key):
            return True

        try:
            key_hash = hashlib.sha256(supplied_key.encode("utf-8")).hexdigest()
            key = TelegramBotApiKey.objects.filter(
                key_hash=key_hash,
                is_active=True,
            ).first()
            if not key:
                return False
            TelegramBotApiKey.objects.filter(pk=key.pk).update(last_used_at=timezone.now())
            return True
        except DatabaseError:
            logger.exception("Telegram bot key database lookup failed")
            return False


STATUS_DEFINITIONS = (
    ("new", "Нові", "#6B98BF"),
    ("awaiting_confirmation", "Очікують підтвердження", "#ED8B33"),
    ("awaiting_payment", "Очікують оплату", "#D75C54"),
    ("confirmed", "Підтверджені", "#70A58A"),
    ("production", "У виробництві", "#B4D947"),
    ("delayed", "Запізнення", "#ED8B33"),
    ("ready", "Готові", "#70A58A"),
    ("shipped", "Відвантажені", "#6B98BF"),
    ("rejected", "Відмови", "#AEAEAE"),
)

def _clean(value):
    return " ".join(str(value or "").split())


def _guid_value(value):
    """Return a regular GUID for binary 1C links instead of ``b'\\x..'``."""
    if isinstance(value, memoryview):
        value = value.tobytes()
    if isinstance(value, (bytes, bytearray)):
        return bin_to_guid_1c(bytes(value)) or ""
    text = _clean(value)
    if text.startswith(("b'", 'b"')):
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, bytes):
                return bin_to_guid_1c(parsed) or ""
        except (SyntaxError, ValueError):
            pass
    return text


def _status_key(value):
    normalized = _clean(value).lower()
    if any(part in normalized for part in ("відмова", "отказ")):
        return "rejected"
    if any(part in normalized for part in ("очікуємо оплат", "очикуємо оплат", "ожидаем оплат")):
        return "awaiting_payment"
    if any(part in normalized for part in ("очікую підтвердж", "очікує підтвердж", "очікуємо підтвердж", "очікують підтвердж", "очикує підтвердж", "очикуємо підтвердж", "очикують підтвердж", "ожидаем подтверж", "ожидают подтверж", "ескіз", "эскиз")):
        return "awaiting_confirmation"
    if "підтверджен" in normalized or "подтвержден" in normalized:
        return "confirmed"
    if any(part in normalized for part in ("запіз", "просроч", "затрим")):
        return "delayed"
    if any(part in normalized for part in ("виробниц", "производств", "в робот")):
        return "production"
    if any(part in normalized for part in ("відвантаж", "достав", "реаліз")):
        return "shipped"
    if "готов" in normalized:
        return "ready"
    if any(part in normalized for part in ("новий", "новое", "новый", "в обробці", "в обработке")):
        return "new"
    return "other"
def _serialise_order(order, calculation):
    return {
        "id": str(order.get("idGuid") or ""),
        "number": _clean(order.get("number")),
        # ``number`` on the calculation is the label entered in the portal;
        # the nested order ``number`` remains the 1C order number.
        "portal_number": _clean(calculation.get("webNumber") or calculation.get("number")) or None,
        "portal_date": _iso_value(calculation.get("dateRaw")),
        "calculation_number": _clean(calculation.get("number")) or None,
        "linked_order_number": _clean(order.get("linkedOrderNumber")) or None,
        "status": _clean(order.get("status")) or "\u041d\u043e\u0432\u0438\u0439",
        "status_key": _status_key(order.get("status")),
        "date": order.get("dateRaw").isoformat() if getattr(order.get("dateRaw"), "isoformat", None) else order.get("dateRaw"),
        "amount": round(float(order.get("amount") or 0), 2),
        "paid": round(float(order.get("paid") or 0), 2),
        "count": int(order.get("count") or 0),
        "currency": _clean(order.get("currency") or calculation.get("currency")) or "\u0433\u0440\u043d",
        "planned_delivery_at": _iso_value(order.get("plannedDeliveryDateTime")),
    }


def _serialise_calculation_orders(calculation):
    """Keep portal calculations visible before a production order is assigned."""
    valid_orders = [
        order for order in (calculation.get("orders") or [])
        if order.get("idGuid") and _clean(order.get("number"))
    ]
    if valid_orders:
        return [_serialise_order(order, calculation) for order in valid_orders]

    calculation_status = _clean(calculation.get("status")) or "Новий"
    return [{
        "id": "",
        "number": "",
        "portal_number": _clean(calculation.get("webNumber") or calculation.get("number")) or "Без номера на порталі",
        "portal_date": _iso_value(calculation.get("dateRaw")),
        "calculation_number": _clean(calculation.get("number")) or None,
        "linked_order_number": None,
        "status": calculation_status,
        "status_key": _status_key(calculation_status),
        "date": _iso_value(calculation.get("dateRaw")),
        "amount": round(float(calculation.get("amount") or 0), 2),
        "paid": 0.0,
        "count": int(calculation.get("constructionsQTY") or calculation.get("constructionsCount") or 0),
        "currency": _clean(calculation.get("currency")) or "грн",
        "planned_delivery_at": None,
        "calculation_only": True,
    }]



def _iso_value(value):
    return value.isoformat() if getattr(value, "isoformat", None) else value


def _serialise_order_details(order, calculation):
    """Return portal details for an order already scoped to the linked dealer."""
    item = _serialise_order(order, calculation)
    amount = item["amount"]
    paid = item["paid"]
    item.update({
        "calculation_number": _clean(calculation.get("number")) or None,
        "calculation_date": _iso_value(calculation.get("dateRaw")),
        "dealer": _clean(calculation.get("dealer")) or None,
        "recipient": _clean(calculation.get("recipient")) or None,
        "delivery_address": _clean(order.get("deliveryAddress") or calculation.get("deliveryAddresses")) or None,
        "organization_name": _clean(order.get("organizationName")) or None,
        "debt": round(max(amount - paid, 0), 2),
        "planned_production_from": _iso_value(order.get("planProductionMin")),
        "planned_production_to": _iso_value(order.get("planProductionMax")),
        "actual_production_from": _iso_value(order.get("factProductionMin")),
        "actual_production_to": _iso_value(order.get("factProductionMax")),
        "actual_ready_from": _iso_value(order.get("factReadyMin")),
        "actual_ready_to": _iso_value(order.get("factReadyMax")),
        "delay_date": _iso_value(order.get("dateDelay")),
        "planned_delivery": _iso_value(order.get("planDelivery")),
        "planned_departure": _iso_value(order.get("planDeparture")),
        "realization_date": _iso_value(order.get("realizationDate")),
    })
    return item

def _linked_user(chat_id):
    try:
        return TelegramPortalLink.objects.select_related("user").get(
            telegram_chat_id=int(chat_id),
            user__is_active=True,
        ).user
    except (TelegramPortalLink.DoesNotExist, TypeError, ValueError):
        return None


def _orders_for_user(user, days=180):
    if not user.user_id_1C:
        return []
    today = timezone.localdate()
    calculations = get_orders_by_period_and_contractor(
        today - timedelta(days=days),
        today,
        user.user_id_1C,
    )
    return [item for calculation in calculations for item in _serialise_calculation_orders(calculation)]


def _menu_payload(user, orders):
    counts = Counter(order["status_key"] for order in orders)
    return {
        "user": {"id": user.id, "name": user.full_name or user.username, "role": user.role},
        "status_counts": dict(counts),
        "buttons": [
            {"text": f"{label} ({counts.get(key, 0)})", "command": f"/orders {key}", "status": key, "color": color}
            for key, label, color in STATUS_DEFINITIONS
        ],
        "reply_keyboard": [
            ["\U0001f4e6 \u041c\u043e\u0457 \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f", "\U0001f4ca \u0417\u0432\u0456\u0442 \u0437\u0430 \u0441\u044c\u043e\u0433\u043e\u0434\u043d\u0456"],
            ["\U0001f195 \u041d\u043e\u0432\u0456", "\u23f3 \u041e\u0447\u0456\u043a\u0443\u044e\u0442\u044c \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043d\u044f"],
            ["\U0001f4b3 \u041e\u0447\u0456\u043a\u0443\u044e\u0442\u044c \u043e\u043f\u043b\u0430\u0442\u0443", "\U0001f3ed \u0423 \u0432\u0438\u0440\u043e\u0431\u043d\u0438\u0446\u0442\u0432\u0456"],
            ["\U0001f7e0 \u0417\u0430\u043f\u0456\u0437\u043d\u0435\u043d\u043d\u044f", "\u2705 \u0413\u043e\u0442\u043e\u0432\u0456"],
            ["\U0001f504 \u041e\u043d\u043e\u0432\u0438\u0442\u0438 \u043c\u0435\u043d\u044e", "\u2753 \u0414\u043e\u043f\u043e\u043c\u043e\u0433\u0430"],
        ],
    }


def _request_chat_id(request):
    return request.data.get("chat_id") if request.method == "POST" else request.query_params.get("chat_id")


@api_view(["GET", "POST"])
@permission_classes([IsAdminJWT])
def telegram_bot_admin_key(request):
    if request.method == "GET":
        key = TelegramBotApiKey.objects.filter(is_active=True).order_by("-created_at").first()
        return Response({
            "configured": bool(key),
            "key_prefix": key.key_prefix if key else None,
            "created_at": key.created_at if key else None,
        })

    raw_key = "tgb_" + secrets.token_urlsafe(32)
    with transaction.atomic():
        TelegramBotApiKey.objects.filter(is_active=True).update(is_active=False)
        key = TelegramBotApiKey.objects.create(
            key_hash=hashlib.sha256(raw_key.encode("utf-8")).hexdigest(),
            key_prefix=raw_key[:12],
            created_by=request.user,
        )
    logger.info("Telegram bot API key rotated by %s", request.user.username)
    return Response({
        "success": True,
        "api_key": raw_key,
        "key_prefix": key.key_prefix,
        "message": "\u041a\u043b\u044e\u0447 \u0441\u0442\u0432\u043e\u0440\u0435\u043d\u043e. \u0421\u043a\u043e\u043f\u0456\u044e\u0439\u0442\u0435 \u0439\u043e\u0433\u043e \u0437\u0430\u0440\u0430\u0437: \u043f\u043e\u0432\u0442\u043e\u0440\u043d\u043e \u0432\u0456\u043d \u043d\u0435 \u0432\u0456\u0434\u043e\u0431\u0440\u0430\u0437\u0438\u0442\u044c\u0441\u044f.",
    }, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_link(request):
    chat_id = request.data.get("chat_id")
    user_guid = _clean(request.data.get("user_guid"))
    try:
        chat_id = int(chat_id)
        user_bin = guid_to_1c_bin(user_guid)
    except (TypeError, ValueError):
        return Response({"success": False, "error": "\u041d\u0435\u043a\u043e\u0440\u0435\u043a\u0442\u043d\u0438\u0439 chat_id \u0430\u0431\u043e user_guid."}, status=status.HTTP_400_BAD_REQUEST)
    user = CustomUser.objects.filter(user_id_1C=user_bin, is_active=True).first()
    if not user:
        return Response({"success": False, "error": "\u0410\u043a\u0442\u0438\u0432\u043d\u043e\u0433\u043e \u043a\u043e\u0440\u0438\u0441\u0442\u0443\u0432\u0430\u0447\u0430 \u043f\u043e\u0440\u0442\u0430\u043b\u0443 \u043d\u0435 \u0437\u043d\u0430\u0439\u0434\u0435\u043d\u043e."}, status=status.HTTP_404_NOT_FOUND)
    TelegramPortalLink.objects.update_or_create(telegram_chat_id=chat_id, defaults={"user": user})
    return Response({"success": True, "message": "Telegram \u043f\u0440\u0438\u0432'\u044f\u0437\u0430\u043d\u043e \u0434\u043e \u043f\u043e\u0440\u0442\u0430\u043b\u0443.", "user": user.full_name or user.username})


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_menu(request):
    user = _linked_user(_request_chat_id(request))
    if not user:
        return Response(
            {"success": False, "error": "\u0421\u043f\u043e\u0447\u0430\u0442\u043a\u0443 \u0432\u0438\u043a\u043e\u043d\u0430\u0439\u0442\u0435 /start \u0437 \u043a\u043e\u0434\u043e\u043c \u043f\u043e\u0440\u0442\u0430\u043b\u0443."},
            status=status.HTTP_403_FORBIDDEN,
        )

    # Main keyboard is static; loading all orders from 1C here made
    # the menu route wait for a slow query without using its result.
    logger.info(
        "Telegram bot main menu requested",
        extra={
            "tags": {"action": "telegram_bot_menu", "status": "success"},
            "user": user.username,
        },
    )
    return Response({"success": True, "data": _menu_payload(user, [])})


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_orders(request):
    user = _linked_user(_request_chat_id(request))
    if not user:
        return Response({"success": False, "error": "Telegram \u043d\u0435 \u043f\u0440\u0438\u0432'\u044f\u0437\u0430\u043d\u0438\u0439 \u0434\u043e \u043a\u043e\u0440\u0438\u0441\u0442\u0443\u0432\u0430\u0447\u0430 \u043f\u043e\u0440\u0442\u0430\u043b\u0443."}, status=status.HTTP_403_FORBIDDEN)
    status_filter = _clean(request.query_params.get("status")).lower()
    period = _clean(request.query_params.get("period")).lower()
    delivery_pending = _clean(request.query_params.get("delivery_pending")).lower() in {"1", "true", "yes"}
    try:
        today = timezone.localdate()
        period_ranges = {
            "today": (today, today),
            "last7": (today - timedelta(days=6), today),
            "month": (today.replace(day=1), today),
            "month0": (today.replace(day=1), today),
        }
        if period in {"month1", "month2"}:
            month_start = today.replace(day=1)
            months_back = int(period[-1])
            for _ in range(months_back):
                month_start = (month_start - timedelta(days=1)).replace(day=1)
            period_ranges[period] = (
                month_start,
                (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1),
            )
        if period in period_ranges:
            date_from, date_to = period_ranges[period]
            calculations = get_orders_by_period_and_contractor(
                date_from, date_to, user.user_id_1C,
            )
            orders = [item for calculation in calculations for item in _serialise_calculation_orders(calculation)]
        else:
            orders = _orders_for_user(user)
    except DatabaseError:
        logger.exception("Telegram bot orders database error for %s", user.username)
        return Response({"success": False, "error": "\u041d\u0435 \u0432\u0434\u0430\u043b\u043e\u0441\u044f \u043e\u0442\u0440\u0438\u043c\u0430\u0442\u0438 \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u0437 1\u0421."}, status=status.HTTP_502_BAD_GATEWAY)
    if status_filter and status_filter != "all":
        orders = [order for order in orders if order["status_key"] == status_filter]

    search_filter = _clean(request.query_params.get("search")).lower()
    if search_filter:
        orders = [
            order for order in orders
            if any(search_filter in _clean(order.get(field)).lower() for field in (
                "number", "portal_number", "calculation_number", "linked_order_number",
            ))
        ]


    if delivery_pending:
        today = timezone.localdate()

        def has_current_delivery_time(order):
            value = order.get("planned_delivery_at")
            if not value:
                return False
            text = str(value).strip()
            if "T" not in text and " " not in text:
                return False
            try:
                delivery_at = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                return False
            return delivery_at.time() != time.min and delivery_at.date() >= today

        orders = [order for order in orders if has_current_delivery_time(order)]
    return Response({"success": True, "orders": orders, "total": len(orders), "status": status_filter or "all", "period": period or "recent"})




@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_reclamations(request):
    user = _linked_user(_request_chat_id(request))
    if not user or not user.user_id_1C:
        return Response({"success": False, "error": "Telegram is not linked to a dealer profile."}, status=status.HTTP_403_FORBIDDEN)
    try:
        rows = async_to_sync(execute_stored_procedure)(user.user_id_1C, timezone.localdate().year)
        complaints = [{
            "id": _guid_value(row.get("ComplaintGuid")),
            "number": _clean(row.get("ComplaintNumber") or row.get("Number") or row.get("ClaimNumber")),
            "act_number": _clean(row.get("ActNumber")),
            "status": _clean(row.get("StatusName") or row.get("Status") or "—"),
            "date": _iso_value(row.get("ComplaintDate") or row.get("Date")),
            "order_number": _clean(row.get("OrderNumber") or row.get("ClientOrderNumber")),
            "dealer": _clean(row.get("Customer") or row.get("Dealer") or row.get("Organization") or row.get("OrganizationName")),
            "manager": _clean(row.get("LastManagerName") or row.get("Manager") or row.get("ManagerName")),
            "series": _clean(row.get("SeriesList")),
            "reason": _clean(row.get("ComplaintReasonName") or row.get("IssueName")),
            "description": _clean(row.get("AdditionalInformation") or row.get("Description")),
        } for row in rows]
        status_filter = _clean(request.query_params.get("status")).lower()
        search_filter = _clean(request.query_params.get("search")).lower()
        status_counts = dict(Counter(item["status"] for item in complaints if item["status"] and item["status"] != "—"))
        if status_filter:
            complaints = [item for item in complaints if item["status"].lower() == status_filter]
        if search_filter:
            complaints = [
                item for item in complaints
                if any(search_filter in _clean(item.get(field)).lower() for field in (
                    "number", "act_number", "order_number", "dealer", "manager", "series", "reason",
                ))
            ]
        return Response({
            "success": True,
            "reclamations": complaints,
            "total": len(complaints),
            "status": status_filter or "all",
            "status_counts": status_counts,
        })
    except DatabaseError:
        logger.exception("Telegram bot reclamations database error for %s", user.username)
        return Response({"success": False, "error": "Could not load reclamations from 1C."}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_additional_orders(request):
    user = _linked_user(_request_chat_id(request))
    if not user or not user.user_id_1C:
        return Response({"success": False, "error": "Telegram is not linked to a dealer profile."}, status=status.HTTP_403_FORBIDDEN)
    try:
        rows = async_to_sync(execute_additional_orders_procedure)(user.user_id_1C, timezone.localdate().year)
        additional_orders = []
        for row in rows:
            try:
                additional_orders.append({
                    "id": _guid_value(row.get("AdditionalOrderGuid")),
                    "number": _clean(row.get("AdditionalOrderNumber") or row.get("Number")),
                    "status": _clean(row.get("StatusName") or row.get("Status") or "—"),
                    "date": _iso_value(row.get("AdditionalOrderDate") or row.get("Date")),
                    "order_number": _clean(row.get("OrderNumber") or row.get("ClaimOrderNumber")),
                    "main_order_number": _clean(row.get("MainOrderNumber") or row.get("OrderNumber") or row.get("ClaimOrderNumber")),
                    "dealer": _clean(row.get("Dealer") or row.get("Organization") or row.get("OrganizationName")),
                    "amount": round(float(row.get("DocumentAmount") or 0), 2),
                    "paid": round(float(row.get("TotalPayments") or 0), 2),
                    "count": int(float(row.get("ConstructionsQTY") or 0)),
                    "currency": _clean(row.get("Currency")) or "грн",
                })
            except (TypeError, ValueError):
                logger.warning("Telegram bot skipped malformed additional order for %s", user.username, exc_info=True)
        search_filter = _clean(request.query_params.get("search")).lower()
        if search_filter:
            additional_orders = [
                item for item in additional_orders
                if any(search_filter in _clean(item.get(field)).lower() for field in (
                    "number", "order_number", "main_order_number", "dealer",
                ))
            ]
        return Response({"success": True, "additional_orders": additional_orders, "total": len(additional_orders)})
    except Exception:
        logger.exception("Telegram bot additional orders error for %s", user.username)
        return Response({"success": False, "error": "Could not load additional orders from 1C."}, status=status.HTTP_502_BAD_GATEWAY)



def _telegram_user_order(user, order_id, order_number=""):
    for calculation in get_orders_by_period_and_contractor(
        timezone.localdate() - timedelta(days=180), timezone.localdate(), user.user_id_1C,
    ):
        for order in calculation.get("orders") or []:
            same_id = order_id and _clean(order.get("idGuid")).lower() == order_id.lower()
            same_number = order_number and _clean(order.get("number")) == order_number
            if same_id or same_number:
                return order
    return None


def _telegram_order_files(order_id):
    with connection.cursor() as cursor:
        cursor.execute("EXEC dbo.GetOrdersFiles1 @OrderLinkGUID=%s", [order_id])
        columns = [column[0] for column in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    files = []
    for row in rows:
        file_id = row.get("File_GUID")
        if isinstance(file_id, (bytes, bytearray, memoryview)):
            file_id = bin_to_guid_1c(file_id)
        if not file_id:
            continue
        files.append({
            "id": str(file_id),
            "name": _clean(row.get("File_FileName")) or f"file_{str(file_id)[:8]}",
            "type": _clean(row.get("File_DataType_Name")) or "Файл",
            "date": _iso_value(row.get("File_Date")),
        })
    return files


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_order_files(request):
    user = _linked_user(_request_chat_id(request))
    order_id = _clean(request.query_params.get("order_id"))
    order_number = _clean(request.query_params.get("order_number"))
    if not user or not order_id:
        return Response({"success": False, "error": "Telegram is not linked or order_id is missing."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        if not _telegram_user_order(user, order_id, order_number):
            return Response({"success": False, "error": "Order is not available for this dealer."}, status=status.HTTP_403_FORBIDDEN)
        files = _telegram_order_files(order_id)
        return Response({"success": True, "order_id": order_id, "files": files, "total": len(files)})
    except Exception:
        logger.exception("Telegram bot order files error for %s", user.username)
        return Response({"success": False, "error": "Could not load order files from 1C."}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_order_file_download(request):
    user = _linked_user(_request_chat_id(request))
    order_id = _clean(request.query_params.get("order_id"))
    order_number = _clean(request.query_params.get("order_number"))
    file_id = _clean(request.query_params.get("file_id"))
    if not user or not file_id:
        return Response({"success": False, "error": "Missing file parameters."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        file_item = None
        if order_id:
            if not _telegram_user_order(user, order_id, order_number):
                return Response({"success": False, "error": "Order is not available for this dealer."}, status=status.HTTP_403_FORBIDDEN)
            file_item = next((item for item in _telegram_order_files(order_id) if item["id"].lower() == file_id.lower()), None)
        else:
            for calculation in get_orders_by_period_and_contractor(
                timezone.localdate() - timedelta(days=180), timezone.localdate(), user.user_id_1C,
            ):
                for order in calculation.get("orders") or []:
                    candidate_order_id = _clean(order.get("idGuid"))
                    if not candidate_order_id:
                        continue
                    candidate = next((item for item in _telegram_order_files(candidate_order_id) if item["id"].lower() == file_id.lower()), None)
                    if candidate:
                        order_id, file_item = candidate_order_id, candidate
                        break
                if file_item:
                    break
        if not file_item:
            return Response({"success": False, "error": "File is not available for this dealer."}, status=status.HTTP_404_NOT_FOUND)
        original_query = request._request.GET
        query = original_query.copy()
        query["filename"] = file_item["name"]
        request._request.GET = query
        try:
            return _download_order_file_content(request._request, order_id, file_id)
        finally:
            request._request.GET = original_query
    except Exception:
        logger.exception("Telegram bot order file download error for %s", user.username)
        return Response({"success": False, "error": "Could not download file from 1C."}, status=status.HTTP_502_BAD_GATEWAY)


def _telegram_user_additional_order(user, item_id):
    rows=async_to_sync(execute_additional_orders_procedure)(user.user_id_1C, timezone.localdate().year)
    return any(_guid_value(r.get("AdditionalOrderGuid")).lower()==item_id.lower() for r in rows)

@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_additional_order_files(request):
    user=_linked_user(_request_chat_id(request)); item_id=_guid_value(request.query_params.get("additional_order_id"))
    if not user or not item_id: return Response({"success":False,"error":"Missing parameters."},status=status.HTTP_400_BAD_REQUEST)
    try:
        if not _telegram_user_additional_order(user,item_id): return Response({"success":False,"error":"Access denied."},status=status.HTTP_403_FORBIDDEN)
        files=_telegram_order_files(item_id)
        return Response({"success":True,"additional_order_id":item_id,"files":files,"total":len(files)})
    except Exception:
        logger.exception("Telegram additional order files error")
        return Response({"success":False,"error":"Could not load files."},status=status.HTTP_502_BAD_GATEWAY)


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_additional_order_file_download(request):
    user = _linked_user(_request_chat_id(request))
    item_id = _guid_value(request.query_params.get("additional_order_id"))
    file_id = _clean(request.query_params.get("file_id"))
    if not user or not item_id or not file_id:
        return Response({"success": False, "error": "Missing parameters."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        if not _telegram_user_additional_order(user, item_id):
            return Response({"success": False, "error": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        file_item = next((item for item in _telegram_order_files(item_id) if item["id"].lower() == file_id.lower()), None)
        if not file_item:
            return Response({"success": False, "error": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        query = request._request.GET.copy()
        query["filename"] = file_item["name"]
        request._request.GET = query
        return _download_order_file_content(request._request, item_id, file_id)
    except Exception:
        logger.exception("Telegram additional order file download error")
        return Response({"success": False, "error": "Could not download file."}, status=status.HTTP_502_BAD_GATEWAY)


def _telegram_user_reclamation(user, claim_id):
    rows = async_to_sync(execute_stored_procedure)(user.user_id_1C, timezone.localdate().year)
    return any(_guid_value(row.get("ComplaintGuid")).lower() == claim_id.lower() for row in rows)


def _telegram_reclamation_files(claim_id):
    with connection.cursor() as cursor:
        cursor.execute("EXEC dbo.GetClaimFiles_BV @ClaimLink=%s", [guid_to_1c_bin(claim_id)])
        columns = [column[0] for column in (cursor.description or [])]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    files = []
    for row in rows:
        file_id = _guid_value(row.get("File_GUID"))
        if not file_id:
            continue
        files.append({
            "id": file_id,
            "name": _clean(row.get("File_FileName") or row.get("FileName") or row.get("Name")) or f"file_{file_id[:8]}",
            "type": _clean(row.get("File_DataType_Name") or row.get("DataType") or "Файл"),
            "date": _iso_value(row.get("File_Date") or row.get("Date")),
        })
    return files


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_reclamation_files(request):
    user = _linked_user(_request_chat_id(request))
    claim_id = _guid_value(request.query_params.get("reclamation_id"))
    if not user or not claim_id:
        return Response({"success": False, "error": "Missing parameters."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        if not _telegram_user_reclamation(user, claim_id):
            return Response({"success": False, "error": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        files = _telegram_reclamation_files(claim_id)
        return Response({"success": True, "reclamation_id": claim_id, "files": files, "total": len(files)})
    except Exception:
        logger.exception("Telegram reclamation files error")
        return Response({"success": False, "error": "Could not load files."}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_reclamation_file_download(request):
    user = _linked_user(_request_chat_id(request))
    claim_id = _guid_value(request.query_params.get("reclamation_id"))
    file_id = _clean(request.query_params.get("file_id"))
    if not user or not claim_id or not file_id:
        return Response({"success": False, "error": "Missing parameters."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        if not _telegram_user_reclamation(user, claim_id):
            return Response({"success": False, "error": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
        file_item = next((item for item in _telegram_reclamation_files(claim_id) if item["id"].lower() == file_id.lower()), None)
        if not file_item:
            return Response({"success": False, "error": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        query = request._request.GET.copy()
        query["filename"] = file_item["name"]
        request._request.GET = query
        # The common downloader first checks SMB and then retrieves the same
        # 1C binary by FileLink from SQL, which also covers complaint files.
        return _download_order_file_content(request._request, claim_id, file_id)
    except Exception:
        logger.exception("Telegram reclamation file download error")
        return Response({"success": False, "error": "Could not download file."}, status=status.HTTP_502_BAD_GATEWAY)

@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_order_details(request):
    user = _linked_user(_request_chat_id(request))
    if not user:
        return Response({"success": False, "error": "Telegram is not linked to a portal user."}, status=status.HTTP_403_FORBIDDEN)

    order_id = _clean(request.query_params.get("order_id"))
    order_number = _clean(request.query_params.get("order_number"))
    if not order_id and not order_number:
        return Response({"success": False, "error": "Provide order_id or order_number."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        calculations = get_orders_by_period_and_contractor(
            timezone.localdate() - timedelta(days=180),
            timezone.localdate(),
            user.user_id_1C,
        )
        for calculation in calculations:
            for order in calculation.get("orders") or []:
                same_id = order_id and _clean(order.get("idGuid")).lower() == order_id.lower()
                same_number = order_number and _clean(order.get("number")) == order_number
                if same_id or same_number:
                    return Response({"success": True, "order": _serialise_order_details(order, calculation)})
    except DatabaseError:
        logger.exception("Telegram bot order details database error for %s", user.username)
        return Response({"success": False, "error": "Could not load order details from 1C."}, status=status.HTTP_502_BAD_GATEWAY)

    return Response({"success": False, "error": "Order not found or not available for this dealer."}, status=status.HTTP_404_NOT_FOUND)

@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_daily_report(request):
    user = _linked_user(_request_chat_id(request))
    if not user:
        return Response({"success": False, "error": "Telegram \u043d\u0435 \u043f\u0440\u0438\u0432'\u044f\u0437\u0430\u043d\u0438\u0439 \u0434\u043e \u043a\u043e\u0440\u0438\u0441\u0442\u0443\u0432\u0430\u0447\u0430 \u043f\u043e\u0440\u0442\u0430\u043b\u0443."}, status=status.HTTP_403_FORBIDDEN)
    today = timezone.localdate()
    # Load the current month once, then calculate daily metrics in Python.
    # This keeps the bot report consistent with the order list used elsewhere.
    orders = _orders_for_user(user, days=max(today.day - 1, 1))
    today_orders = [order for order in orders if str(order.get("date") or "").startswith(today.isoformat())]
    previous_orders = [
        order for order in orders
        if str(order.get("date") or "")[:10] < today.isoformat()
        and str(order.get("date") or "").startswith(today.strftime("%Y-%m"))
    ]
    yesterday = today - timedelta(days=1)
    yesterday_orders = [order for order in previous_orders if str(order.get("date") or "").startswith(yesterday.isoformat())]

    def metrics(items):
        return {
            "orders_count": len(items),
            "constructions_count": sum(order["count"] for order in items),
            "turnover": round(sum(order["amount"] for order in items), 2),
        }

    today_metrics = metrics(today_orders)
    previous_days = today.day - 1
    previous_metrics = metrics(previous_orders)
    month_to_date_metrics = metrics([
        order for order in orders
        if str(order.get("date") or "").startswith(today.strftime("%Y-%m"))
    ])
    average = {
        key: round(previous_metrics[key] / previous_days, 2) if previous_days else 0
        for key in previous_metrics
    }
    return Response({"success": True, "report": {
        "date": today.isoformat(), "user_name": user.full_name or user.username,
        **today_metrics,
        "currency": next((order["currency"] for order in today_orders), "\u0433\u0440\u043d"),
        "statuses": dict(Counter(order["status_key"] for order in today_orders)),
        "comparison": {
            "previous_days": previous_days,
            "average": average,
            "yesterday": metrics(yesterday_orders),
            "month_to_date": month_to_date_metrics,
            "turnover_vs_average": round(today_metrics["turnover"] - average["turnover"], 2),
        },
    }})


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_period_report(request):
    """Daily order, payment and shipment dynamics for the selected short period."""
    user = _linked_user(_request_chat_id(request))
    if not user or not user.user_id_1C:
        return Response({"success": False, "error": "Telegram is not linked to a dealer profile."}, status=status.HTTP_403_FORBIDDEN)
    period = _clean(request.query_params.get("period")).lower()
    days = 7 if period == "week" else 31
    today = timezone.localdate()
    date_from = today - timedelta(days=days - 1)
    try:
        orders = _orders_for_user(user, days=days)
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetDealerFullLedger_3 %s, %s, %s", [user.user_id_1C, date_from, today])
            columns = [column[0] for column in cursor.description]
            payments = [dict(zip(columns, row)) for row in cursor.fetchall()]
    except DatabaseError:
        logger.exception("Telegram period report error for %s", user.username)
        return Response({"success": False, "error": "Could not load period report."}, status=status.HTTP_502_BAD_GATEWAY)
    data = []
    for offset in range(days):
        current = date_from + timedelta(days=offset)
        date_key = current.isoformat()
        day_orders = [item for item in orders if str(item.get("date") or "").startswith(date_key)]
        day_payments = [item for item in payments if str(item.get("Date") or "").startswith(date_key) and float(item.get("DeltaRow") or 0) > 0]
        data.append({
            "date": date_key,
            "orders": len(day_orders),
            "order_sum": round(sum(float(item.get("amount") or 0) for item in day_orders), 2),
            "payments": round(sum(float(item.get("DeltaRow") or 0) for item in day_payments), 2),
            "shipped": sum(1 for item in day_orders if item.get("status_key") == "shipped"),
        })
    return Response({"success": True, "report": {"period": period or "month", "date_from": date_from.isoformat(), "date_to": today.isoformat(), "days": data}})


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_portal_analytics(request):
    """Expose the dealer analytics already used by the portal to the Telegram bot."""
    user = _linked_user(_request_chat_id(request))
    if not user or not user.user_id_1C:
        return Response(
            {"success": False, "error": "Telegram is not linked to a portal user."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        year = int(request.query_params.get("year") or timezone.localdate().year)
        if not 2020 <= year <= 2100:
            raise ValueError
    except (TypeError, ValueError):
        return Response({"success": False, "error": "Invalid year."}, status=status.HTTP_400_BAD_REQUEST)

    date_from = date_type(year, 1, 1)
    date_to = date_type(year, 12, 31)

    def dict_rows(cursor):
        columns = [column[0] for column in (cursor.description or [])]
        return [dict(zip(columns, row)) for row in cursor.fetchall()] if columns else []

    try:
        with connection.cursor() as cursor:
            try:
                cursor.execute(
                    """
                    SET ANSI_WARNINGS OFF;
                    EXEC [dbo].[GetContractorUnifiedAnalyticsV2]
                        @StartDate = %s,
                        @EndDate = %s,
                        @Contractor_ID = %s
                    """,
                    [date_from, date_to, user.user_id_1C],
                )
            except DatabaseError as procedure_error:
                # Same compatibility fallback as the current portal analytics.
                if "207" not in str(procedure_error):
                    raise
                cursor.execute(
                    """
                    SET ANSI_WARNINGS OFF;
                    EXEC [dbo].[GetContractorUnifiedAnalytics]
                        @StartDate = %s,
                        @EndDate = %s,
                        @Contractor_ID = %s
                    """,
                    [date_from, date_to, user.user_id_1C],
                )

            status_rows = dict_rows(cursor)
            stage_rows = dict_rows(cursor) if cursor.nextset() else []
            abc_rows = dict_rows(cursor) if cursor.nextset() else []
            profile_system_rows = dict_rows(cursor) if cursor.nextset() else []
            efficiency_rows = dict_rows(cursor) if cursor.nextset() else []
            volume_rows = dict_rows(cursor) if cursor.nextset() else []
            furniture_rows = dict_rows(cursor) if cursor.nextset() else []
            profile_color_rows = dict_rows(cursor) if cursor.nextset() else []
            abc_portfolio_rows = dict_rows(cursor) if cursor.nextset() else []
            construction_portfolio_rows = dict_rows(cursor) if cursor.nextset() else []

            # Keep the existing bot report fields while sourcing them from V2.
            tech_details = status_rows
            monthly = [
                {
                    "MonthName": row.get("PeriodLabel") or "—",
                    "TotalAmount": float(row.get("TotalTurnover") or 0),
                    "TotalQuantity": float(row.get("TotalConstructions") or 0),
                }
                for row in volume_rows
            ]
    except DatabaseError:
        # The full portal procedures can be temporarily unavailable or too heavy
        # for the bot request.  Keep the report usable with data from the same
        # dealer-scoped order source that powers the bot's order list.
        logger.exception("Telegram portal analytics procedures failed for %s; using order fallback", user.username)
        try:
            orders = _orders_for_user(user, days=366)
        except DatabaseError:
            logger.exception("Telegram portal analytics fallback failed for %s", user.username)
            return Response(
                {"success": False, "error": "Could not load portal analytics."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        month_names = (
            "Січень", "Лютий", "Березень", "Квітень", "Травень", "Червень",
            "Липень", "Серпень", "Вересень", "Жовтень", "Листопад", "Грудень",
        )
        monthly = []
        for month in range(1, 13):
            prefix = f"{year}-{month:02d}"
            items = [item for item in orders if str(item.get("date") or "").startswith(prefix)]
            monthly.append({
                "Month": month,
                "MonthName": month_names[month - 1],
                "TotalAmount": round(sum(float(item.get("amount") or 0) for item in items), 2),
                "OrdersCount": len(items),
                "TotalQuantity": sum(int(item.get("count") or 0) for item in items),
            })
        tech_details = []

    try:
        report_orders = _orders_for_user(user, days=366)
    except DatabaseError:
        logger.exception("Could not add order summary to Telegram portal analytics for %s", user.username)
        report_orders = []

    year_prefix = f"{year}-"
    report_orders = [item for item in report_orders if str(item.get("date") or "").startswith(year_prefix)]
    report_orders.sort(key=lambda item: str(item.get("date") or ""), reverse=True)
    return Response({
        "success": True,
        "analytics": {
            "year": year,
            "user_name": user.full_name or user.username,
            "total_constructions": sum(
                float(item.get("TotalConstructions") or item.get("TotalQuantity") or 0)
                for item in tech_details
            ),
            "total_amount": round(sum(float(item.get("amount") or 0) for item in report_orders), 2),
            "orders_count": len(report_orders),
            "statuses": dict(Counter(item.get("status_key") or "other" for item in report_orders)),
            "orders": report_orders[:40],
            "monthly": monthly,
            "tech_details": tech_details,
            "v2": {
                "status_summary": status_rows if 'status_rows' in locals() else [],
                "stage_summary": stage_rows if 'stage_rows' in locals() else [],
                "abc_summary": abc_rows if 'abc_rows' in locals() else [],
                "profile_systems": profile_system_rows if 'profile_system_rows' in locals() else [],
                "efficiency_dynamics": efficiency_rows if 'efficiency_rows' in locals() else [],
                "volume_dynamics": volume_rows if 'volume_rows' in locals() else [],
                "furniture": furniture_rows if 'furniture_rows' in locals() else [],
                "profile_colors": profile_color_rows if 'profile_color_rows' in locals() else [],
                "abc_portfolio": abc_portfolio_rows if 'abc_portfolio_rows' in locals() else [],
                "construction_portfolio": construction_portfolio_rows if 'construction_portfolio_rows' in locals() else [],
            },
        },
    })


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_shipped_analytics(request):
    """Return the portal's established shipped-orders HTML report source."""
    user = _linked_user(_request_chat_id(request))
    if not user or not user.user_id_1C:
        return Response({"success": False, "error": "Telegram is not linked to a portal user."}, status=status.HTTP_403_FORBIDDEN)

    period = _clean(request.query_params.get("period") or "month0").lower()
    today = timezone.localdate()
    ranges = {
        "7d": (today - timedelta(days=6), today),
        "30d": (today - timedelta(days=29), today),
        "month0": (today.replace(day=1), today),
    }
    if period == "month1":
        end = today.replace(day=1) - timedelta(days=1)
        date_from, date_to = end.replace(day=1), end
    else:
        date_from, date_to = ranges.get(period, ranges["month0"])

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                EXEC [dbo].[GetShippedOrdersAnalytics]
                    @DateFrom = %s,
                    @DateTo = %s,
                    @ContractorID = %s
                """,
                [date_from, date_to, user.user_id_1C],
            )
            columns = [column[0] for column in (cursor.description or [])]
            row = cursor.fetchone()
    except DatabaseError:
        logger.exception("Telegram shipped analytics error for %s", user.username)
        return Response({"success": False, "error": "Could not load shipped analytics."}, status=status.HTTP_502_BAD_GATEWAY)

    if not row or not columns:
        return Response({"success": False, "error": "Shipped analytics returned no report."}, status=status.HTTP_404_NOT_FOUND)
    result = dict(zip(columns, row))
    return Response({"success": True, "ReportJson": result.get("ReportJson") or result.get("reportJson") or result})


@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_daily_recipients(request):
    links = TelegramPortalLink.objects.select_related("user").filter(user__is_active=True, user__role="customer")
    return Response({"success": True, "recipients": [{"chat_id": link.telegram_chat_id, "user_name": link.user.full_name or link.user.username} for link in links]})


@api_view(["POST"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_confirm_order(request):
    user = _linked_user(_request_chat_id(request))
    order_id = _clean(request.data.get("order_id"))
    order_number = _clean(request.data.get("order_number"))
    linked_order_number = _clean(request.data.get("linked_order_number"))
    if not user:
        return Response({"success": False, "error": "Telegram \u043d\u0435 \u043f\u0440\u0438\u0432'\u044f\u0437\u0430\u043d\u0438\u0439 \u0434\u043e \u043a\u043e\u0440\u0438\u0441\u0442\u0443\u0432\u0430\u0447\u0430 \u043f\u043e\u0440\u0442\u0430\u043b\u0443."}, status=status.HTTP_403_FORBIDDEN)
    if not order_id or not order_number:
        return Response({"success": False, "error": "\u041f\u043e\u0442\u0440\u0456\u0431\u043d\u0456 order_id \u0442\u0430 order_number."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        owned_order = next((order for order in _orders_for_user(user) if order["id"].lower() == order_id.lower() and order["number"] == order_number), None)
    except DatabaseError:
        logger.exception("Telegram bot confirm lookup error for %s", user.username)
        return Response({"success": False, "error": "\u041d\u0435 \u0432\u0434\u0430\u043b\u043e\u0441\u044f \u043f\u0435\u0440\u0435\u0432\u0456\u0440\u0438\u0442\u0438 \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u0432 1\u0421."}, status=status.HTTP_502_BAD_GATEWAY)
    if not owned_order:
        logger.warning("Telegram bot denied confirmation of order %s for user %s", order_id, user.username)
        return Response({"success": False, "error": "\u0417\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u043d\u0435 \u043d\u0430\u043b\u0435\u0436\u0438\u0442\u044c \u0446\u044c\u043e\u043c\u0443 \u043a\u043e\u0440\u0438\u0441\u0442\u0443\u0432\u0430\u0447\u0443."}, status=status.HTTP_403_FORBIDDEN)
    if owned_order.get("status_key") != "awaiting_confirmation":
        return Response({
            "success": False,
            "error": "Підтвердження доступне лише для замовлень, що очікують підтвердження.",
        }, status=status.HTTP_409_CONFLICT)
    current_status = owned_order["status"].lower()
    if any(value in current_status for value in ("\u0435\u0441\u043a\u0456\u0437 \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436", "\u0440\u0438\u0441\u0443\u043d\u043e\u043a - \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d", "\u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043e", "\u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u043e")):
        return Response({"success": False, "error": "\u0426\u0435 \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u0432\u0436\u0435 \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u0435."}, status=status.HTTP_409_CONFLICT)
    is_sketch = order_number.upper().startswith("34-")
    confirmation_error = check_order_confirmation(order_id)
    if confirmation_error is not None:
        return confirmation_error

    try:
        result = send_to_1c("SetOrderStatus", {"order_id": order_id, "status_code": "000000017" if is_sketch else "000000004"})
    except Exception:
        logger.exception("Telegram bot could not confirm order %s", order_id)
        return Response({"success": False, "error": "\u041d\u0435 \u0432\u0434\u0430\u043b\u043e\u0441\u044f \u043d\u0430\u0434\u0456\u0441\u043b\u0430\u0442\u0438 \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043d\u044f \u0432 1\u0421."}, status=status.HTTP_502_BAD_GATEWAY)
    if not isinstance(result, dict) or result.get("success") is not True:
        error = result.get("error", "1\u0421 \u043d\u0435 \u0437\u043c\u0456\u043d\u0438\u043b\u0430 \u0441\u0442\u0430\u0442\u0443\u0441 \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f.") if isinstance(result, dict) else "1\u0421 \u043f\u043e\u0432\u0435\u0440\u043d\u0443\u043b\u0430 \u043d\u0435\u043a\u043e\u0440\u0435\u043a\u0442\u043d\u0443 \u0432\u0456\u0434\u043f\u043e\u0432\u0456\u0434\u044c."
        return Response({"success": False, "error": error}, status=status.HTTP_502_BAD_GATEWAY)
    _notify_order_confirmation_participants(request_user=user, order_number=order_number, linked_order_number=linked_order_number or owned_order.get("linked_order_number") or "", is_sketch_order=is_sketch)
    logger.info("Telegram bot confirmed order %s for user %s", order_number, user.username)
    return Response({"success": True, "message": "\u0415\u0441\u043a\u0456\u0437 \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043e." if is_sketch else "\u0417\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043e."})


def _telegram_date_parameter(value, default):
    if not value: return default
    try: return date_type.fromisoformat(str(value)[:10])
    except (TypeError, ValueError): return None

@api_view(["GET"])
@permission_classes([HasTelegramBotApiKey])
def telegram_bot_cash_flow(request):
    user = _linked_user(_request_chat_id(request))
    if not user or not user.user_id_1C:
        return Response({"success": False, "error": "Telegram user is not linked to a dealer."}, status=status.HTTP_403_FORBIDDEN)
    today = timezone.localdate()
    date_from = _telegram_date_parameter(request.query_params.get("date_from"), today - timedelta(days=2))
    date_to = _telegram_date_parameter(request.query_params.get("date_to"), today)
    if not date_from or not date_to or date_from > date_to or (date_to - date_from).days > 366:
        return Response({"success": False, "error": "Provide a valid period of up to 366 days."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetDealerFullLedger_3 %s, %s, %s", [user.user_id_1C, date_from, date_to])
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        # Enrich ledger rows with the same order payment facts shown on the portal.
        # The ledger procedure does not always contain an order total or payer name.
        orders_by_number = {
            order["number"]: order
            for order in _orders_for_user(user, days=366)
            if order.get("number")
        }
        payer_fields = ("PayerName", "Payer", "CounterpartyName", "Counterparty", "FromName", "SourceName")
        recipient_fields = ("RecipientName", "Recipient", "ToName", "DestinationName")
        for row in rows:
            direction = _clean(row.get("FlowDirection"))
            is_income = direction == "Прихід"
            movement_type = _clean(row.get("DealType")) or "Тип руху не вказаний"
            channel_fields = (
                "PaymentChannel", "PaymentMethod", "BankAccountName", "BankName",
                "CashDeskName", "CashRegisterName", "AccountName", "Account",
            )
            channel = next((_clean(row.get(field)) for field in channel_fields if _clean(row.get(field))), "")
            party = next((_clean(row.get(field)) for field in (payer_fields if is_income else recipient_fields) if _clean(row.get(field))), "")
            contract = _clean(row.get("FinalDogovorName")) or "Без договору"
            row["MovementType"] = movement_type
            row["PaymentChannel"] = channel or "Не передано з 1С"
            # Preserve the movement type and show the payment channel separately
            # in the report's existing "Через що" field.
            row["DealType"] = f"{movement_type} · канал: {row['PaymentChannel']}"
            row["PaymentSource"] = party or (channel or "Контрагент")
            row["PaymentDestination"] = contract if is_income else (party or "Отримувач не вказаний")
            row["FinalDogovorName"] = (
                f"{contract} · {'від' if is_income else 'до'}: "
                f"{row['PaymentSource'] if is_income else row['PaymentDestination']}"
            )

            order_number = _clean(row.get("OrderNumber"))
            order = orders_by_number.get(order_number)
            if not order:
                continue
            amount = float(row.get("OrderAmount") or order.get("amount") or 0)
            balance = float(row.get("OrderBalance") or max(amount - float(order.get("paid") or 0), 0))
            paid = max(amount - balance, 0)
            paid_percent = round(100 * paid / amount, 1) if amount else 0
            order_date = _telegram_date_parameter(order.get("date"), None)
            movement_date = _telegram_date_parameter(row.get("Date"), None)
            order_date_label = order_date.strftime("%d.%m.%Y") if order_date else "дата не вказана"
            labels = [
                f"дата замовлення {order_date_label}",
                f"сума {amount:,.2f}".replace(",", " ").replace(".", ","),
                f"оплачено {paid:,.2f}".replace(",", " ").replace(".", ","),
                f"залишок {balance:,.2f}".replace(",", " ").replace(".", ","),
                f"сплачено {paid_percent:g}%",
            ]
            if movement_date and order_date and movement_date < order_date:
                labels.append("аванс до замовлення")
            row["OrderNumber"] = f"{order_number} · {' · '.join(labels)}"
            row["OrderPaymentPercent"] = paid_percent
            row["IsAdvancePayment"] = bool(movement_date and order_date and movement_date < order_date)
        def serialise(value):
            if isinstance(value, (bytes, bytearray, memoryview)): return bytes(value).hex().upper()
            if getattr(value, "isoformat", None): return value.isoformat()
            if isinstance(value, (str, int, float, bool)) or value is None: return value
            return str(value)
        return Response({"success": True, "date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "cash_flow": [{key: serialise(value) for key, value in row.items()} for row in rows]})
    except DatabaseError:
        logger.exception("Telegram bot cash-flow database error for %s", user.username)
        return Response({"success": False, "error": "Could not load cash flow from 1C."}, status=status.HTTP_502_BAD_GATEWAY)
