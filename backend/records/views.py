from .zkz_duplicates import uploaded_zkz_identity, find_zkz_duplicates
from .service_deliveries import attach_service_deliveries
from .posted_orders import mark_posted_orders, order_row_key, posted_order_quantities
from .order_sql_compat import execute_orders_sql
from pathlib import Path
from .calculation_metadata import attach_calculation_metadata
from .dealer_groups import requested_dealer_group, filter_report_dealer_group, dealer_folder_regions, exclude_export_dealers, fill_missing_dealer_regions
from .order_procedures import calculations_procedure, monthly_orders_procedure
import os
import re
import json
import base64
import time
import collections
import copy
import hashlib
import uuid
import mimetypes
from django.urls import path
import requests
import smbclient
from datetime import datetime, timezone
from datetime import date
from django.utils.dateparse import parse_date as django_parse_date
from zoneinfo import ZoneInfo
from urllib.parse import unquote
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import connection, connections, transaction, DatabaseError
from django.db.models import Q
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse, Http404
from django.shortcuts import render
from django.utils.timezone import now
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_GET
from rest_framework.response import Response
from rest_framework import status, viewsets, generics, serializers
from rest_framework.views import APIView
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from asgiref.sync import async_to_sync, sync_to_async
from drf_spectacular.utils import (
    extend_schema, OpenApiParameter, OpenApiTypes, 
    inline_serializer, OpenApiResponse, OpenApiExample
)


from users.models import CustomUser
from .models import CalculationIdempotencyRecord, ChatMessage, TransactionType
from utils.onec_response_logging import log_1c_response
from .serializers import (
    ChatMessageSerializer,
    CalculationCreateSerializer,
    CalculationUpdateSerializer,
)
from .utils import get_author_from_1c
from backend.authentication import OneCApiKeyAuthentication
from backend.permissions import (
    IsAuthenticatedOr1CApiKey, 
    IsAdminJWTOr1CApiKey, 
    IsAdminJWT,
    IsBranchesDirectorReadOnly,
)
from backend.utils.BinToGuid1C import bin_to_guid_1c, convert_row
from backend.utils.GuidToBin1C import guid_to_1c_bin
from backend.utils.get_main_manager import get_contractor_main_manager_bin
from backend.utils.db_1c_lookups import (
    get_author_name_from_db, 
    get_document_number_by_guid, 
    get_document_year_by_guid
)
from backend.utils.contractor import ensure_order_action_access, resolve_contractor, get_accessible_dealer_binaries, get_accessible_dealer_guids, get_accessible_dealer_rows, get_dealer_scope_requester_ids
from .order_confirmation import check_order_confirmation
from backend.utils.onec_api import send_to_1c
from backend.utils.api_helpers import safe_view
from backend.utils.dates import parse_date, clean_date
from backend.utils.logging_setup import logger
from backend.maintenance_mode import build_maintenance_payload, get_maintenance_state


from .utils import (
    extract_1c_binary,
    extract_1c_download_binary,
    guess_extension_from_bytes
)


def _ensure_smb_session():
    """Register credentials in each worker before accessing the 1C SMB share."""
    smbclient.register_session(
        settings.SMB_SERVER,
        username=settings.SMB_USERNAME,
        password=settings.SMB_PASSWORD,
    )


SUPPORTED_PORTAL_TRANSLATION_LANGS = {"uk", "en", "de", "ro", "hu"}
ORDERSPORTAL_AI_TRANSLATE_URL = (
    os.getenv("ORDERSPORTAL_AI_TRANSLATE_URL")
    or os.getenv("ORDERSPORTAL_AI_WEBHOOK_URL")
    or "http://192.168.200.177:5678/webhook/ordersportal-ai-translate"
)
ORDERSPORTAL_AI_TRANSLATE_KEY = (
    os.getenv("ORDERSPORTAL_AI_TRANSLATE_KEY")
    or os.getenv("ORDERSPORTAL_AI_WEBHOOK_KEY")
)
try:
    ORDERSPORTAL_AI_TRANSLATE_TIMEOUT = float(
        os.getenv("ORDERSPORTAL_AI_TRANSLATE_TIMEOUT", "8")
    )
except (TypeError, ValueError):
    ORDERSPORTAL_AI_TRANSLATE_TIMEOUT = 8.0


def calculation_idempotency_payload_hash(payload: dict) -> str:
    """Hash only the semantic create payload; createdAt changes on retries."""
    normalized_payload = copy.deepcopy(payload)
    for calculation in normalized_payload.get("calculations", []):
        if isinstance(calculation, dict):
            calculation.pop("createdAt", None)

    return hashlib.sha256(
        json.dumps(
            normalized_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def get_maintenance_json_response():
    state = get_maintenance_state()
    if not state["enabled"]:
        return None

    return JsonResponse(build_maintenance_payload(), status=503)


def get_current_time_kyiv() -> str:
    return (
        datetime.now(timezone.utc)
        .astimezone(ZoneInfo("Europe/Kyiv"))
        .strftime("%Y-%m-%d %H:%M:%S")
    )


def parse_reclamation_details(text):
    """
    Витягує Дату доставки, Дату визначення та Опис рекламації з неструктурованого тексту.
    Опис витягується лише якщо присутній маркер 'Опис рекламації:'.
    """
    if not text:
        return {}


    date_delivery_match = re.search(r"Дата доставки:\s*([\d\.\s:]+)", text, re.IGNORECASE)
    date_determination_match = re.search(r"Дата визначення рекламації\s*:\s*(\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4})", text, re.IGNORECASE)


    order_prefix_match = re.search(
        r"(Заказ покупателя|Заказ покупателя претензия)\s*[\d\w-]+\s*(dated|от)",
        text,
        re.IGNORECASE
    )
  
    description_prefix_match = re.search(r"(?:Опис(?: рекламації)?|Коментар):\s*", text, re.IGNORECASE)

  
    if not description_prefix_match:
        return {
            'ParsedDeliveryDate': date_delivery_match.group(1).strip() if date_delivery_match else None,
            'ParsedDeterminationDate': date_determination_match.group(1).strip() if date_determination_match else None,
            'ParsedDescription': None
        }


    start_index = description_prefix_match.end()
    end_index = order_prefix_match.start() if order_prefix_match else len(text)

    raw_description = text[start_index:end_index].strip()

    
    clean_description = re.sub(
        r"Дата доставки:\s*[\d\.\s:]+|Дата визначення\s*:\s*[\d\.\s:]+|Номер замовлення\s*:\s*[\d\w\s-]*",
        "",
        raw_description,
        flags=re.IGNORECASE
    ).strip()

    return {
        'ParsedDeliveryDate': date_delivery_match.group(1).strip() if date_delivery_match else None,
        'ParsedDeterminationDate': date_determination_match.group(1).strip() if date_determination_match else None,
        'ParsedDescription': clean_description if clean_description else None,
    }



def normalize_portal_language(value, fallback="uk"):
    normalized_fallback = str(fallback or "uk").strip().lower()[:2]
    if normalized_fallback not in SUPPORTED_PORTAL_TRANSLATION_LANGS:
        normalized_fallback = "uk"

    candidate = str(value or "").strip().lower().replace("_", "-")
    if not candidate:
        return normalized_fallback

    primary = candidate.split(",")[0].split(";")[0].split("-")[0].strip()
    if primary in SUPPORTED_PORTAL_TRANSLATION_LANGS:
        return primary

    return normalized_fallback



def get_requested_portal_language(request, fallback="uk"):
    return normalize_portal_language(
        request.GET.get("lang")
        or request.headers.get("X-Portal-Language")
        or request.headers.get("Accept-Language")
        or getattr(request, "LANGUAGE_CODE", None),
        fallback=fallback,
    )



ORDER_LINK_PROPERTY_CODE = "00000000257"
ORDER_DOCUMENT_TRANSACTION_TYPE_ID = 1
GUID_TEXT_RE = re.compile(
    r"^[0-9a-fA-F]{8}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{12}$"
)


def _normalize_guid_text(value):
    guid_text = str(value or "").strip()
    if GUID_TEXT_RE.match(guid_text):
        return guid_text.lower()
    return None


def _extract_linked_order_number(raw_value):
    if raw_value is None:
        return None

    if isinstance(raw_value, (bytes, bytearray)):
        try:
            resolved_number = get_document_number_by_guid(
                bytes(raw_value),
                ORDER_DOCUMENT_TRANSACTION_TYPE_ID,
            )
            if resolved_number and resolved_number != "X":
                return str(resolved_number).strip()
        except Exception:
            return None
        return None

    raw_text = str(raw_value).strip()
    if not raw_text:
        return None

    if GUID_TEXT_RE.match(raw_text):
        try:
            linked_guid_bin = guid_to_1c_bin(raw_text)
        except Exception:
            linked_guid_bin = None

        if linked_guid_bin:
            resolved_number = get_document_number_by_guid(
                linked_guid_bin,
                ORDER_DOCUMENT_TRANSACTION_TYPE_ID,
            )
            if resolved_number and resolved_number != "X":
                return str(resolved_number).strip()

        return raw_text

    return raw_text


def attach_34_order_bindings(calculations):
    target_orders = []

    for calc in calculations:
        for order in calc.get("orders", []):
            order_number = str(order.get("number") or "").strip()
            if not order_number.startswith("34-"):
                continue

            if str(order.get("linkedOrderNumber") or "").strip():
                continue

            order_guid = _normalize_guid_text(order.get("idGuid"))
            if not order_guid:
                continue

            try:
                order_guid_bin = guid_to_1c_bin(order_guid)
            except Exception:
                order_guid_bin = None

            target_orders.append(
                {
                    "guid": order_guid,
                    "guid_bin": order_guid_bin,
                    "order": order,
                }
            )

    if not target_orders:
        return calculations

    guid_bins = [
        item["guid_bin"]
        for item in target_orders
        if item.get("guid_bin")
    ]
    guid_texts = [
        item["guid"]
        for item in target_orders
        if item.get("guid")
    ]

    if not guid_bins and not guid_texts:
        return calculations

    query_specs = []

    if guid_bins:
        binary_placeholders = ", ".join(["%s"] * len(guid_bins))
        query_specs.extend(
            [
                (
                    f"""
                    SELECT
                        zp.[Ссылка] AS object_ref,
                        zp_base.[Номер] AS linked_value
                    FROM [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] zp
                    INNER JOIN [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] zp_base
                        ON zp_base.[Ссылка] = zp.[ДокументОснование]
                    WHERE zp.[Ссылка] IN ({binary_placeholders})
                      AND zp.[ДокументОснование] IS NOT NULL
                      AND zp.[ДокументОснование] <> 0x00000000000000000000000000000000
                      AND NULLIF(zp_base.[Номер], N'') IS NOT NULL
                    """,
                    [*guid_bins],
                ),
                (
                    f"""
                    SELECT
                        reg.[Объект] AS object_ref,
                        reg.[Значение] AS linked_value
                    FROM [oknastyle_biV2].[dbo].[РегистрыСведений.ДополнительныеСвойстваОбъектов] reg
                    INNER JOIN [oknastyle_biV2].[dbo].[ПланыВидовХарактеристик.СвойстваОбъектов] props
                        ON reg.[Свойство] = props.[Ссылка]
                    WHERE props.[Код] = %s
                      AND reg.[Объект] IN ({binary_placeholders})
                    """,
                    [ORDER_LINK_PROPERTY_CODE, *guid_bins],
                ),
                (
                    f"""
                    SELECT
                        reg.[ОбъектСсылка] AS object_ref,
                        reg.[ЗначениеСсылка] AS linked_value
                    FROM [oknastyle_biV2].[dbo].[РегистрыСведений.ДополнительныеСвойстваОбъектов] reg
                    INNER JOIN [oknastyle_biV2].[dbo].[ПланыВидовХарактеристик.СвойстваОбъектов] props
                        ON reg.[СвойствоСсылка] = props.[Ссылка]
                    WHERE props.[Код] = %s
                      AND reg.[ОбъектСсылка] IN ({binary_placeholders})
                    """,
                    [ORDER_LINK_PROPERTY_CODE, *guid_bins],
                ),
                (
                    f"""
                    SELECT
                        reg._Fld30530_RRRef AS object_ref,
                        CASE
                            WHEN reg._Fld30533_RRRef IS NOT NULL
                                 AND reg._Fld30533_RRRef <> 0x00000000000000000000000000000000
                                THEN reg._Fld30533_RRRef
                            WHEN NULLIF(reg._Fld30533_S, N'') IS NOT NULL
                                THEN reg._Fld30533_S
                            ELSE NULL
                        END AS linked_value
                    FROM [WST\WST].[oknastyle].[dbo].[_InfoRg30529] reg
                    INNER JOIN [WST\WST].[oknastyle].[dbo].[_Chrc1161] props
                        ON props._IDRRef = reg._Fld30531RRef
                    WHERE props._Code = %s
                      AND reg._Fld30530_RRRef IN ({binary_placeholders})
                    """,
                    [ORDER_LINK_PROPERTY_CODE, *guid_bins],
                ),
            ]
        )

    if guid_texts:
        text_placeholders = ", ".join(["%s"] * len(guid_texts))
        query_specs.extend(
            [
                (
                    f"""
                    SELECT
                        reg.[Объект] AS object_ref,
                        reg.[Значение] AS linked_value
                    FROM [oknastyle_biV2].[dbo].[РегистрыСведений.ДополнительныеСвойстваОбъектов] reg
                    INNER JOIN [oknastyle_biV2].[dbo].[ПланыВидовХарактеристик.СвойстваОбъектов] props
                        ON reg.[Свойство] = props.[Ссылка]
                    WHERE props.[Код] = %s
                      AND reg.[Объект] IN ({text_placeholders})
                    """,
                    [ORDER_LINK_PROPERTY_CODE, *guid_texts],
                ),
                (
                    f"""
                    SELECT
                        reg.[ОбъектСсылка] AS object_ref,
                        reg.[ЗначениеСсылка] AS linked_value
                    FROM [oknastyle_biV2].[dbo].[РегистрыСведений.ДополнительныеСвойстваОбъектов] reg
                    INNER JOIN [oknastyle_biV2].[dbo].[ПланыВидовХарактеристик.СвойстваОбъектов] props
                        ON reg.[СвойствоСсылка] = props.[Ссылка]
                    WHERE props.[Код] = %s
                      AND reg.[ОбъектСсылка] IN ({text_placeholders})
                    """,
                    [ORDER_LINK_PROPERTY_CODE, *guid_texts],
                ),
            ]
        )

    bindings_map = {}
    target_guids = {item["guid"] for item in target_orders}

    for query, params in query_specs:
        if target_guids.issubset(bindings_map.keys()):
            break

        try:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall()
        except DatabaseError as exc:
            logger.warning(
                "Could not resolve 34-order bindings with query variant: %s",
                str(exc),
            )
            continue

        for object_ref, linked_value in rows:
            if isinstance(object_ref, (bytes, bytearray)):
                object_guid = bin_to_guid_1c(object_ref)
            else:
                object_guid = (
                    _normalize_guid_text(object_ref)
                    or str(object_ref or "").strip().lower()
                )

            if (
                not object_guid
                or object_guid in bindings_map
                or object_guid not in target_guids
            ):
                continue

            linked_number = _extract_linked_order_number(linked_value)
            if linked_number:
                bindings_map[object_guid] = linked_number

    for item in target_orders:
        linked_order_number = bindings_map.get(item["guid"])
        if linked_order_number:
            item["order"]["linkedOrderNumber"] = linked_order_number

    return calculations


def translate_portal_message_for_view(
    text,
    target_language,
    *,
    field_name="chat_message",
    entity_type="message",
    entity_id=None,
    source_locale_hint="uk",
):
    clean_text = str(text or "").strip()
    normalized_target = normalize_portal_language(target_language, fallback="uk")
    normalized_hint = normalize_portal_language(source_locale_hint, fallback="uk")

    response_payload = {
        "message": clean_text,
        "original_message": clean_text,
        "message_language": None,
        "display_language": normalized_target,
        "is_auto_translated": False,
    }

    if not clean_text:
        response_payload["original_message"] = ""
        return response_payload

    if normalized_target == normalized_hint:
        response_payload["message_language"] = normalized_hint
        return response_payload

    if not ORDERSPORTAL_AI_TRANSLATE_URL or not ORDERSPORTAL_AI_TRANSLATE_KEY:
        return response_payload

    try:
        response = requests.post(
            ORDERSPORTAL_AI_TRANSLATE_URL,
            headers={
                "Content-Type": "application/json",
                "X-API-KEY": ORDERSPORTAL_AI_TRANSLATE_KEY,
            },
            json={
                "text": clean_text,
                "targets": [normalized_target],
                "field_name": field_name,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id is not None else None,
                "source_locale_hint": normalized_hint,
            },
            timeout=ORDERSPORTAL_AI_TRANSLATE_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        logger.warning(
            "AI message translation failed for entity %s (%s): %s",
            entity_id,
            normalized_target,
            str(exc),
        )
        return response_payload

    translations = payload.get("translations") or {}
    translated_text = translations.get(normalized_target)
    if isinstance(translated_text, str) and translated_text.strip():
        translated_text = translated_text.strip()
        response_payload["message"] = translated_text
        response_payload["is_auto_translated"] = translated_text != clean_text

    source_language = payload.get("source_language")
    if isinstance(source_language, str) and source_language.strip():
        response_payload["message_language"] = normalize_portal_language(
            source_language,
            fallback=normalized_hint,
        )

    return response_payload




# @extend_schema(
#     summary="Get complaints by contractor",
#     description=(
#         "Повертає рекламації за контрагентом.\n\n"
#         " **Доступ:**\n"
#         "- JWT:\n"
#         "  - admin → може передати contractor\n"
#         "  - інші ролі → тільки свій контрагент\n"
#         "- 1C API key → автоматично використовується UserId1C\n\n"
#         " **Параметри:**\n"
#         "- contractor — GUID контрагента (обовʼязково ТІЛЬКИ для admin)\n"
#         "- year — рік (необовʼязково)"
#     ),
#     parameters=[
#         OpenApiParameter(
#             name="contractor",
#             type=str,
#             location=OpenApiParameter.QUERY,
#             required=False,
#             description="GUID контрагента (обовʼязково ТІЛЬКИ для admin через JWT, інакше ігнорується)",
#         ),
#         OpenApiParameter(
#             name="year",
#             type=int,
#             location=OpenApiParameter.QUERY,
#             required=False,
#             description="Рік (якщо не передано — всі роки)",
#         ),
#     ],
# )
# @api_view(["GET"])
# @permission_classes([IsAuthenticatedOr1CApiKey])
# @safe_view
# def complaints_view(request):
#     start_time = time.time()
    
    
#     try:
#         contractor_bin, contractor_guid = resolve_contractor(request)
#     except (ValueError, PermissionError) as e:
#         logger.warning(f"Unauthorized complaints access attempt: {str(e)}")
#         return Response({"error": str(e)}, status=403)

#     year_raw = request.GET.get("year")
#     try:
#         year = int(year_raw) if year_raw else None
#     except (ValueError, TypeError):
#         return Response({"error": "Вкажіть коректний рік або період до 366 днів"}, status=400)

    
#     # logger.info(f"Fetching complaints from 1C", extra={
#     #     'tags': {'action': 'get_complaints', 'contractor': contractor_guid, 'year': year}
#     # })
    
#     try:
#         with connection.cursor() as cursor:
#             cursor.execute(
#                 "EXEC dbo.GetComplaintsFull @User1C_ID=%s, @Year=%s",
#                 [contractor_bin, year]
#             )
#             columns = [c[0] for c in cursor.description]
#             rows = [dict(zip(columns, r)) for r in cursor.fetchall()]
        
#         sql_duration = time.time() - start_time
#     except Exception as e:
#         logger.error(f"SQL Execution Error (GetComplaintsFull): {str(e)}", exc_info=True)
#         return Response({"error": "Помилка бази даних 1С"}, status=500)

  
#     complaint_bins = [row["ComplaintGuid"] for row in rows if row.get("ComplaintGuid")]
    
#     unread_complaint_bins = set(
#         ChatMessage.objects.filter(
#             related_object_id__in=complaint_bins,
#             is_read=False,
#             is_notification=False
#         )
#         .exclude(author=contractor_bin)
#         .values_list("related_object_id", flat=True)
#         .distinct()
#     )


#     all_messages = (
#         ChatMessage.objects.filter(
#             related_object_id__in=complaint_bins,
#             is_notification=False
#         )
#         .order_by('id')
#         .values('related_object_id', 'text')
#     )

#     # 2. Збираємо унікальну мапу в Python: { "id_рекламації": "текст_повідомлення" }
#     first_messages_map = {}
#     for msg in all_messages:
#         obj_id = msg['related_object_id']
        
#         # Якщо Django повернув сирі байти (bytes), перетворюємо їх через bin_to_guid_1c, 
#         # щоб отримати такий самий формат, як для рядків з 1С
#         if isinstance(obj_id, (bytes, bytearray)):
#             guid_str = bin_to_guid_1c(obj_id)
#         else:
#             guid_str = str(obj_id)
            
#         key = str(guid_str).lower().strip()
#         if key not in first_messages_map:
#             first_messages_map[key] = msg['text']
    
    
#     for row in rows:
#         c_guid_bin = row.get("ComplaintGuid")
#         row["HasUnreadMessages"] = c_guid_bin in unread_complaint_bins

#         c_guid_str = bin_to_guid_1c(c_guid_bin) if c_guid_bin else None
#         # customer_str = bin_to_guid_1c(row.get("CustomerLink")) if row.get("CustomerLink") else None
#         # manager_str = bin_to_guid_1c(row.get("ManagerLink")) if row.get("ManagerLink") else None

#         lookup_key = str(c_guid_str).lower().strip() if c_guid_str else None

#         row["FirstMessage"] = first_messages_map.get(lookup_key) if lookup_key else None

#         if c_guid_bin:
#             row["ComplaintGuid"] = bin_to_guid_1c(c_guid_bin)
#             row["CustomerLink"] = bin_to_guid_1c(row["CustomerLink"])
#             row["ManagerLink"] = bin_to_guid_1c(row["ManagerLink"])

#         full_text = row.get("AdditionalInformation")
    
#         try:
#             parsed_info = parse_reclamation_details(full_text)
#             row["DeliveryDateText"] = parsed_info.get("ParsedDeliveryDate")
#             row["DeterminationDateText"] = parsed_info.get("ParsedDeterminationDate")
#             row["ParsedDescription"] = parsed_info.get("ParsedDescription") or full_text
#         except Exception:
#             logger.warning(f"Failed to parse complaint details for {row.get('ComplaintGuid')}", exc_info=True)
#             row["ParsedDescription"] = full_text

    
#     total_duration = time.time() - start_time
#     logger.info(f"Complaints processed", extra={
#         'tags': {
#             'action': 'get_complaints',
#             'duration_total': round(total_duration, 3),
#             'duration_sql': round(sql_duration, 3),
#             'count': len(rows),
#             'contractor': contractor_guid
#         }
#     })

#     return Response({"status": "success", "data": rows})


import time
import logging
from django.db import connection
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from asgiref.sync import async_to_sync, sync_to_async



# 1. Асинхронна обгортка для збереженої процедури 1С
def complaint_request_period(params):
    start, end = params.get("date_from"), params.get("date_to")
    if start is None and end is None:
        return None
    first, last = date.fromisoformat(start or ""), date.fromisoformat(end or "")
    if not 0 <= (last - first).days <= 366:
        raise ValueError("Некоректний період рекламацій. Максимум 366 днів.")
    return first, last


def complaint_rows_in_period(rows, period):
    if not period:
        return rows
    first, last = (day.isoformat() for day in period)
    return [row for row in rows if first <= str(clean_date(row.get("ComplaintDate") or row.get("DateInWork")) or "")[:10] <= last]


@sync_to_async
def execute_stored_procedure(contractor_bin, year, period=None):
    years = range(period[0].year, period[1].year + 1) if period else (year,)
    rows = []
    with connection.cursor() as cursor:
        for report_year in years:
            cursor.execute(
                "EXEC dbo.GetComplaintsFull @User1C_ID=%s, @Year=%s",
                [contractor_bin, report_year],
            )
            columns = [c[0] for c in cursor.description]
            rows.extend(dict(zip(columns, values)) for values in cursor.fetchall())
    return attach_service_deliveries(complaint_rows_in_period(rows, period))


@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
@safe_view
def complaints_view(request):  # Знову синхронна для DRF
    start_time = time.time()
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    # Створюємо внутрішню асинхронну функцію, яка виконає всю I/O логіку
    requester_role = str(getattr(request.user, "role", "") or "").strip().lower()
    requested_contractor_guid = request.GET.get("contractor")

    if requester_role in {"manager", "region_manager", "branch_manager", "branches_director"} and requested_contractor_guid:
        allowed_guids = get_accessible_dealer_guids(request.user)

        if requested_contractor_guid.strip().lower() not in allowed_guids:
            return Response(
                {"error": "У вас немає доступу до вибраного дилера."},
                status=status.HTTP_403_FORBIDDEN,
            )

    async def _async_data_fetch():
        try:
            # Загортаємо resolve_contractor, якщо вона робить синхронні запити в БД
            contractor_bin, contractor_guid = await sync_to_async(resolve_contractor)(
                request,
                allow_admin=True,
                admin_param="contractor",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return {"error": str(e), "status_code": 403}

        year_raw = request.GET.get("year")
        try:
            period = complaint_request_period(request.GET)
            year = int(year_raw) if year_raw and not period else None
        except (ValueError, TypeError):
            return {"error": "Вкажіть коректний рік або період до 366 днів", "status_code": 400}

        # Виклик збереженої процедури 1С
        try:
            sql_start = time.time()
            rows = await execute_stored_procedure(contractor_bin, year, period)
            sql_duration = time.time() - sql_start
        except Exception as e:
            logger.error(f"SQL Execution Error (GetComplaintsFull): {str(e)}", exc_info=True)
            return {"error": "Помилка бази даних 1С", "status_code": 500}

        complaint_bins = [row["ComplaintGuid"] for row in rows if row.get("ComplaintGuid")]
        
        if not complaint_bins:
            return {"data": [], "sql_duration": sql_duration, "contractor_guid": contractor_guid}

        # Асинхронні запити до Django ORM через асинхронний ітератор `async for`
        unread_query = (
            ChatMessage.objects.filter(
                related_object_id__in=complaint_bins,
                is_read=False,
                is_notification=False
            )
            .exclude(author=contractor_bin)
            .values_list("related_object_id", flat=True)
            .distinct()
        )
        unread_complaint_bins = {obj_id async for obj_id in unread_query}

        all_messages_query = (
            ChatMessage.objects.filter(
                related_object_id__in=complaint_bins,
                is_notification=False
            )
            .order_by('-id')
            .values('related_object_id', 'text')
        )
        
        latest_messages_map = {}
        async for msg in all_messages_query:
            obj_id = msg['related_object_id']
            
            if isinstance(obj_id, (bytes, bytearray)):
                guid_str = bin_to_guid_1c(obj_id)
            else:
                guid_str = str(obj_id)
                
            key = str(guid_str).lower().strip()
            if key not in latest_messages_map:
                latest_messages_map[key] = msg['text']
        
        # Обробка та парсинг даних (CPU-bound процеси)
        for row in rows:
            c_guid_bin = row.get("ComplaintGuid")
            row["HasUnreadMessages"] = c_guid_bin in unread_complaint_bins

            c_guid_str = bin_to_guid_1c(c_guid_bin) if c_guid_bin else None
            lookup_key = str(c_guid_str).lower().strip() if c_guid_str else None

            db_latest_message = latest_messages_map.get(lookup_key) if lookup_key else None
            row["FirstMessage"] = db_latest_message
            row["Message"] = db_latest_message

            if c_guid_bin:
                row["ComplaintGuid"] = bin_to_guid_1c(c_guid_bin)
                row["CustomerLink"] = bin_to_guid_1c(row["CustomerLink"])
                row["ManagerLink"] = bin_to_guid_1c(row["ManagerLink"])

            full_text = row.get("AdditionalInformation")
            row["BorderReturnDate"] = clean_date(row.get("BorderReturnDate"))
            row["DebtCorrectionDate"] = clean_date(row.get("DebtCorrectionDate"))
            row["ReturnDate"] = clean_date(row.get("ReturnDate"))
        
            try:
                parsed_info = parse_reclamation_details(full_text)
                row["DeliveryDateText"] = parsed_info.get("ParsedDeliveryDate")
                row["DeterminationDateText"] = parsed_info.get("ParsedDeterminationDate")
                row["ParsedDescription"] = parsed_info.get("ParsedDescription") or full_text
            except Exception:
                logger.warning(f"Failed to parse complaint details for {row.get('ComplaintGuid')}", exc_info=True)
                row["ParsedDescription"] = full_text

        return {
            "data": rows, 
            "sql_duration": sql_duration, 
            "contractor_guid": contractor_guid
        }

    # Магія: запускаємо асинхронний таск всередині синхронного контексту DRF
    result = async_to_sync(_async_data_fetch)()

    # Перевіряємо, чи не повернула асинхронна функція помилку валідації/бази
    if "error" in result:
        return Response({"error": result["error"]}, status=result["status_code"])

    total_duration = time.time() - start_time
    logger.info(f"Complaints processed", extra={
        'tags': {
            'action': 'get_complaints',
            'duration_total': round(total_duration, 3),
            'duration_sql': round(result["sql_duration"], 3),
            'count': len(result["data"]),
            'contractor': result["contractor_guid"]
        }
    })


    return Response({"status": "success", "data": result["data"]})




from datetime import date, datetime

from django.db import connection


def _portal_order_stage(value):
    if isinstance(value, str) and value.strip().casefold() in {"замірник", "замерщик"}:
        return "Замірник"
    if isinstance(value, str) and value.strip().casefold() == "переоформление":
        return "В обробці"
    return value or "Новий"


def _order_status_history(rows):
    """Read status times for the posted orders already selected by the order view."""
    order_ids = {
        order_id.hex()
        for row in rows
        if row.get("_posted_order") and (order_id := order_row_key(row))
    }
    if not order_ids:
        return {}

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                ;WITH Events AS (
                    SELECT H.Заказ AS OrderID, H.Состояние AS EventState,
                           O.БВ_СостояниеЗаказа AS CurrentState,
                           CASE WHEN YEAR(H.Период) >= 3753 THEN DATEADD(YEAR, -2000, H.Период)
                                ELSE H.Период END AS EventDate
                    FROM OPENJSON(%s) AS requested
                    JOIN [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] O
                        ON O.Ссылка = CONVERT(binary(16), requested.[value], 2)
                    JOIN [oknastyle_biV2].[dbo].[РегистрыСведений.ПП_ПричиныПереоформления] H
                        ON H.Заказ = O.Ссылка
                    WHERE YEAR(H.Период) > 2001
                ), StatusRun AS (
                    SELECT *, MAX(CASE WHEN EventState <> CurrentState THEN EventDate END)
                        OVER (PARTITION BY OrderID) AS LastDifferentStateAt
                    FROM Events
                )
                SELECT OrderID, MIN(EventDate)
                FROM StatusRun
                WHERE EventState = CurrentState
                    AND (LastDifferentStateAt IS NULL OR EventDate > LastDifferentStateAt)
                GROUP BY OrderID
                """,
                [json.dumps(sorted(order_ids))],
            )
            return {bytes(order_id): status_since for order_id, status_since in cursor.fetchall()}
    except DatabaseError:
        logger.warning("Could not read order status history", exc_info=True)
        return {}


def get_orders_by_period_and_contractor(
    date_from,
    date_to,
    contractor_id,
    internal_dealer=False,
    include_status_history=False,
):
    """
    Викликає SQL-процедуру
    [dbo].[GetCalculationsWithOrdersByYearAndContractor7]
    за довільний період.

    date_from і date_to включаються у вибірку.

    Якщо CalcDate відсутня, для прорахунку використовується
    найраніша OrderDate.
    """

    def normalize_date(value):
        if isinstance(value, datetime):
            return value.date()

        if isinstance(value, date):
            return value

        if isinstance(value, str):
            return date.fromisoformat(value)

        raise ValueError("Date must be date, datetime or YYYY-MM-DD string")

    try:
        local_date_from = normalize_date(date_from)
        local_date_to = normalize_date(date_to)
    except (ValueError, TypeError):
        return []

    if local_date_from > local_date_to:
        return []

    if get_maintenance_state()["enabled"]:
        raise RuntimeError("ONEC_MAINTENANCE_ACTIVE")

    if internal_dealer:
        from users.internal_dealer_queries import internal_dealer_orders_sql
        query = internal_dealer_orders_sql()
    else:
        query = f"""
            EXEC [dbo].[{calculations_procedure()}]
                @DateFrom = %s,
                @DateTo = %s,
                @Contractor_ID = %s
        """

    with connection.cursor() as cursor:
        execute_orders_sql(cursor,
            query,
            [
                local_date_from,
                local_date_to,
                contractor_id,
            ],
        )

        columns = [column[0] for column in cursor.description]

        rows = [
            dict(zip(columns, row))
            for row in cursor.fetchall()
        ]

    rows = mark_posted_orders(rows)
    status_history = _order_status_history(rows) if include_status_history else {}
    calcs_dict = {}

    for row in rows:
        calc_id = (
            row.get("CalcID_GUID")
            or row.get("ClientOrderNumber")
            or row.get("OrderNumber")
            or "default"
        )

        current_order_count = int(
            row.get("ConstructionsCount") or 0
        )

        calculation_date = (
            row.get("CalcDate")
            or row.get("CalculationDate")
        )

        order_date = row.get("OrderDate")

        client_order_number = str(row.get("ClientOrderNumber") or "").strip() if internal_dealer else ""
        group_key = (client_order_number, str(row.get("Currency") or "")) if client_order_number else calc_id

        if group_key not in calcs_dict:
            contractor_value = row.get("ContractorID")
            manager_value = row.get("Manager")

            calcs_dict[group_key] = {
                "id": calc_id,
                "isOrderOnly": bool(row.get("IsOrderOnly")),
                "clientOrderNumber": client_order_number or None,
                "number": (
                    (client_order_number or row.get("OrderNumber") if row.get("IsOrderOnly") else None)
                    or row.get("CalcDealerNumber")
                    or row.get("ClientOrderNumber")
                    or row.get("CalcNumber")
                    or ""
                ),
                "oneCNumber": row.get("CalcNumber") or "",
                "dealerNumber": row.get("CalcDealerNumber") or "",
                "webNumber": (
                    row.get("CalcDealerNumber")
                    or row.get("WebNumber")
                    or ""
                ),
                "dateRaw": calculation_date,
                "date": calculation_date,
                "orders": [],
                "calcConstructionsFromSQL": (
                    None if internal_dealer else row.get("CalcConstructionsCount")
                ),
                "dealer": row.get("Customer"),
                "dealerId": (
                    bin_to_guid_1c(contractor_value)
                    if contractor_value
                    else None
                ),
                "constructionsQTY": current_order_count,
                "authorGuid": (
                    row.get("CalcAuthor_GUID") or ""
                ),
                "authorName": (
                    row.get("CalcAuthorName") or ""
                ),
                "recipient": (
                    row.get("Recipient")
                    or row.get("Customer")
                ),
                "recipientPhone": (
                    row.get("RecipientPhone") or ""
                ),
                "recipientAdditionalInfo": (
                    row.get("RecipientAdditionalInfo") or ""
                ),
                "deliveryAddresses": (
                    row.get("DeliveryAddresses")
                    or row.get("OrderAddress")
                    or ""
                ),
                "file": row.get("AllFileNames") or "",
                "fileName": row.get("AllFileNames") or "",
                "sourceComment": row.get("CalcComment") or "",
                "message": row.get("CalcComment"),
                "manager": (
                    bin_to_guid_1c(manager_value)
                    if manager_value
                    else None
                ),
                "currency": row.get("Currency"),
                "raw_order_dates": (
                    [order_date] if order_date else []
                ),
                "statusSince": status_history.get(order_row_key(row)) if status_history else None,
            "status": _portal_order_stage(row.get("OrderStage")),
            }

        elif order_date:
            calcs_dict[group_key]["raw_order_dates"].append(
                order_date
            )

        # Прорахунок може існувати ще без Заказ покупателя.
        # У такому випадку не створюємо порожній order.
        order_id_guid = row.get("OrderID_GUID")
        order_number = row.get("OrderNumber")

        if not row.get("_posted_order") or (not order_id_guid and not order_number):
            continue

        order = {
            "id": row.get("OrderID"),
            "idGuid": order_id_guid,
            "applicationGuid": row.get("ApplicationID_GUID") if internal_dealer else calc_id,
            "authorName": (row.get("CalcAuthorName") or "") if internal_dealer else "",
            "authorGuid": (row.get("CalcAuthor_GUID") or "") if internal_dealer else "",
            "number": order_number or "",
            "additionalItemsQuantity": row.get("AdditionalItemsQuantity", 0),
            "additionalItemsDetails": row.get("AdditionalItemsDetails", []),
            "linkedOrderNumber": row.get("LinkedOrderNumber") or None,
            "dateRaw": order_date,
            "date": order_date,
            "status": _portal_order_stage(row.get("OrderStage")),
            "amount": float(row.get("OrderSum") or 0),
            "count": current_order_count,
            "paid": float(row.get("PaidAmount") or 0),
            "planProductionMin": row.get(
                "ProductionDateMin"
            ),
            "planProductionMax": row.get(
                "ProductionDateMax"
            ),
            "factProductionMin": row.get(
                "ProductionStartDateMin"
            ),
            "factProductionMax": row.get(
                "ProductionStartDateMax"
            ),
            "factReadyMin": row.get(
                "ProductionReadyDateMin"
            ),
            "factReadyMax": row.get(
                "ProductionReadyDateMax"
            ),
            "realizationDate": row.get("SaleDate"),
            "quantityRealized": float(
                row.get("SoldQuantity") or 0
            ),
            "deliveryAddress": (
                row.get("OrderAddress") or ""
            ),
            "planDelivery": row.get(
                "PlannedDeliveryDate"
            ),
            "plannedDeliveryDateTime": row.get(
                "PlannedDeliveryDateTime"
            ),
            "planDeparture": row.get(
                "PlannedDepartureDate"
            ),
            "goodsInDelivery": int(
                row.get("ItemsInDeliveryCount") or 0
            ),
            "arrivalTime": row.get("ArrivalTime"),
            "routeStatus": row.get("RouteStatus"),
            "organizationName": row.get(
                "OrganizationName"
            ),
            "dateDelay": row.get("DateDelays"),
            "createDate": row.get("CreateDate"),
            "currency": row.get("Currency"),
        }

        calcs_dict[group_key]["orders"].append(order)

    formatted_calcs = []

    for calc in calcs_dict.values():
        orders = calc["orders"]

        status_counts = {}
        if not orders:
            calculation_status = calc.get("status") or "Новий"
            status_counts[calculation_status] = 1
        total_amount = 0
        total_paid = 0

        if not calc["dateRaw"] and calc["raw_order_dates"]:
            min_date = min(
                (
                    order_date
                    for order_date in calc["raw_order_dates"]
                    if order_date
                ),
                default=None,
            )

            calc["dateRaw"] = min_date
            calc["date"] = min_date

        del calc["raw_order_dates"]

        for order in orders:
            order_status = order["status"]

            if order_status:
                status_counts[order_status] = (
                    status_counts.get(order_status, 0) + 1
                )

            if (order_status != "Відмова"
                    and not str(order.get("number") or "").strip().startswith("34-")):
                total_amount += order["amount"]
                total_paid += order["paid"]

        calc["statuses"] = status_counts
        calc["orderCountInCalc"] = len(orders)
        calc["amount"] = total_amount
        calc["debt"] = max(
            sum(
                order["amount"] - order["paid"]
                for order in orders
                if order["status"] != "Відмова"
                and not str(order.get("number") or "").strip().startswith("34-")
            ),
            0,
        )

        calc_constructions = calc.pop(
            "calcConstructionsFromSQL",
            None,
        )

        if calc_constructions is not None:
            constructions_qty = int(calc_constructions)
        else:
            constructions_qty = sum(
                order["count"]
                for order in orders
            )

        if internal_dealer:
            application_ids = {order.get("applicationGuid") for order in orders if order.get("applicationGuid")}
            calc["applicationGuid"] = (
                next(iter(application_ids))
                if len(application_ids) == 1 and all(order.get("applicationGuid") for order in orders)
                else None
            )

        calc["constructionsQTY"] = constructions_qty
        calc["constructionsCount"] = constructions_qty

        formatted_calcs.append(calc)

    if internal_dealer:
        return attach_34_order_bindings(formatted_calcs)
    return attach_calculation_metadata(attach_34_order_bindings(formatted_calcs))



def get_orders_by_year_and_contractor(year: int, contractor_id: str):
    """
    Викликає SQL-процедуру [GetOrdersByYearAndContractor] 
    та повертає результат у вигляді готової структури для фронту.
    
    Якщо CalculationDate відсутня, використовує найранішу OrderDate.
    """
    
    # query = """
    #     EXEC [GetOrdersByYearAndContractor] @Year=%s, @Contractor_ID=%s
    # """
    try:
        year = int(year)
    except (ValueError, TypeError):
    
        return []

    query = f"""
        EXEC [dbo].[{calculations_procedure()}] @Year=%s, @Contractor_ID=%s
    """

    with connection.cursor() as cursor:
        cursor.execute(query, [year, contractor_id])
        columns = [col[0] for col in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

    rows = mark_posted_orders(rows)
    calcs_dict = {}
    for row in rows:
        calc_id = row.get("CalcID_GUID") or row.get("ClientOrderNumber") or row.get("OrderNumber") or "default"
        
        current_order_count = int(row.get("ConstructionsCount") or 0) 
        calculation_date = row.get("CalcDate") or row.get("CalculationDate")
        order_date = row.get("OrderDate")
        
        if calc_id not in calcs_dict:
            calcs_dict[calc_id] = {
                "id": calc_id,
                "number": row.get("CalcDealerNumber") or row.get("ClientOrderNumber") or row.get("CalcNumber") or "",
                "oneCNumber": row.get("CalcNumber") or "",
                "dealerNumber": row.get("CalcDealerNumber") or "",
                "webNumber": row.get("CalcDealerNumber") or row.get("WebNumber") or "",
                "dateRaw": calculation_date,
                "date": calculation_date, 
                "orders": [],
                "calcConstructionsFromSQL": row.get("CalcConstructionsCount"),
                "dealer": row.get("Customer"),
                "dealerId": bin_to_guid_1c(row.get("ContractorID")),
                "constructionsQTY": current_order_count, 
                "authorGuid": row.get("CalcAuthor_GUID") or "", 
                "authorName": row.get("CalcAuthorName") or "", 
                "recipient": row.get("Recipient") or row.get("Customer"), 
                "recipientPhone": row.get("RecipientPhone") or '', 
                "recipientAdditionalInfo": row.get("RecipientAdditionalInfo") or '', 
                "deliveryAddresses": row.get("DeliveryAddresses") or row.get('OrderAddress') or '', 
                "file": row.get("AllFileNames") or '',
                "fileName": row.get("AllFileNames") or '',
                "sourceComment": row.get("CalcComment") or "",
                "message": row.get("CalcComment"),
                "manager": bin_to_guid_1c(row.get("Manager")),
                "currency": row.get("Currency"),
                "raw_order_dates": [order_date] if order_date else [], 
                "status": _portal_order_stage(row.get("OrderStage")),
            }
        else:
            calcs_dict[calc_id]["constructionsQTY"] += current_order_count
            if order_date:
                 calcs_dict[calc_id]["raw_order_dates"].append(order_date)


    
        if not row.get("_posted_order"):
            continue

        order = {
            "id": row.get("OrderID"),
            "idGuid": row.get("OrderID_GUID"),
            # "id": row.get("OrderID"),
            "number": row.get("OrderNumber") or "",
            "additionalItemsQuantity": row.get("AdditionalItemsQuantity", 0),
            "additionalItemsDetails": row.get("AdditionalItemsDetails", []),
            "linkedOrderNumber": row.get("LinkedOrderNumber") or None,
            "dateRaw": row.get("OrderDate"),
            "date": row.get("OrderDate"),
            "status": _portal_order_stage(row.get("OrderStage")),
            "amount": float(row.get("OrderSum") or 0),
            "count": current_order_count,
            "paid": float(row.get("PaidAmount") or 0),
            "planProductionMin": row.get("ProductionDateMin"),
            "planProductionMax": row.get("ProductionDateMax"),
            "factProductionMin": row.get("ProductionStartDateMin"),
            "factProductionMax": row.get("ProductionStartDateMax"),
            "factReadyMin": row.get("ProductionReadyDateMin"),
            "factReadyMax": row.get("ProductionReadyDateMax"),
            "realizationDate": row.get("SaleDate"),
            "quantityRealized": float(row.get("SoldQuantity") or 0),
            "deliveryAddress": row.get("DeliveryAddress") or "",
            "planDelivery": row.get("PlannedDeliveryDate"),
            "plannedDeliveryDateTime": row.get("PlannedDeliveryDateTime"),
            "planDeparture": row.get("PlannedDepartureDate"),
            "goodsInDelivery": int(row.get("ItemsInDeliveryCount") or 0),
            "arrivalTime": row.get("ArrivalTime"),
            "routeStatus": row.get("RouteStatus"),
            "organizationName": row.get("OrganizationName"),
            "dateDelay": row.get("DateDelays"),
            "createDate": row.get("CreateDate"),
            "currency": row.get("Currency"),
            
            
        }
        calcs_dict[calc_id]["orders"].append(order)

   
    formatted_calcs = []
    for calc in calcs_dict.values():
        orders = calc["orders"]
        status_counts = {}
        if not orders:
            calculation_status = calc.get("status") or "Новий"
            status_counts[calculation_status] = 1
        total_amount = 0
        total_paid = 0

   
        if not calc["dateRaw"] and calc["raw_order_dates"]:
   
            min_date = min(
                (d for d in calc["raw_order_dates"] if d), default=None
            )
            calc["dateRaw"] = min_date
            calc["date"] = min_date 
        
   
        del calc["raw_order_dates"]
        
   
        for o in orders:
            st = o["status"]
            if st:
                status_counts[st] = status_counts.get(st, 0) + 1
            if (st != "Відмова"
                    and not str(o.get("number") or "").strip().startswith("34-")):
                total_amount += o["amount"]
                total_paid += o["paid"]

   
        calc["statuses"] = status_counts
        calc["orderCountInCalc"] = len(orders)
        
        calc["amount"] = total_amount
        calc["debt"] = sum(
            order["amount"] - order["paid"]
            for order in orders
            if order["status"] != "Відмова"
            and not str(order.get("number") or "").strip().startswith("34-")
        )
        if calc.get("calcConstructionsFromSQL") is not None:
                constructions_qty = int(calc["calcConstructionsFromSQL"])
        else:
            constructions_qty = sum(o["count"] for o in orders)

        calc["constructionsQTY"] = constructions_qty
        calc["constructionsCount"] = constructions_qty

        formatted_calcs.append(calc)

    return attach_calculation_metadata(attach_34_order_bindings(formatted_calcs))



from asgiref.sync import async_to_sync, sync_to_async
from django.db.models import Q


# async_get_data = sync_to_async(get_orders_by_year_and_contractor, thread_sensitive=False)


async_get_data = sync_to_async(
    get_orders_by_period_and_contractor,
    thread_sensitive=True,
)



@extend_schema(
    summary="Отримання інформації про замовлення",
    description="Повертає список замовлень за вказаний рік для конкретного контрагента.",
    parameters=[
        OpenApiParameter(
            name="year",
            type=int,
            location=OpenApiParameter.QUERY,
            required=True,
            description="Рік (наприклад, 2025)",
        ),
        OpenApiParameter(
            name="contractor_guid",
            type=str,
            location=OpenApiParameter.QUERY,
            required=False,
            description="GUID контрагента (тільки для admin)",
        ),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def api_get_orders(request):
    start_time = time.time()
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    year_str = request.GET.get("year")
    date_from_str = request.GET.get("date_from")
    date_to_str = request.GET.get("date_to")

    date_from = None
    date_to = None
    filter_type = None

    # Варіант 1: переданий конкретний період.
    if date_from_str or date_to_str:
        if not date_from_str or not date_to_str:
            return Response(
                {
                    "error": (
                        "Для фільтрації за періодом потрібно передати "
                        "date_from і date_to"
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            date_from = date.fromisoformat(date_from_str)
            date_to = date.fromisoformat(date_to_str)
        except ValueError:
            return Response(
                {
                    "error": (
                        "Invalid date format. "
                        "Use YYYY-MM-DD for date_from and date_to"
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if date_from > date_to:
            return Response(
                {"error": "date_from cannot be greater than date_to"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        filter_type = "date_range"

    # Варіант 2: залишаємо стару фільтрацію за роком.
    elif year_str:
        try:
            year = int(year_str)
        except (ValueError, TypeError):
            return Response(
                {"error": "Invalid year"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if year < 1900 or year > 2998:
            return Response(
                {"error": "Year must be between 1900 and 2998"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        date_from = date(year, 1, 1)
        date_to = date(year, 12, 31)
        filter_type = "year"

    else:
        return Response(
            {
                "error": (
                    "year або date_from/date_to є обов'язковими"
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    requester_role = str(getattr(request.user, "role", "") or "").strip().lower()
    requested_contractor_guid = request.GET.get("contractor_guid")

    if requester_role in {"manager", "region_manager", "branch_manager", "branches_director"} and requested_contractor_guid:
        allowed_guids = get_accessible_dealer_guids(request.user)

        if requested_contractor_guid.strip().lower() not in allowed_guids:
            return Response({"error": "У вас немає доступу до вибраного дилера."}, status=status.HTTP_403_FORBIDDEN)


    try:
        contractor_bin, contractor_guid = resolve_contractor(
            request,
            allow_admin=True,
            admin_param="contractor_guid",
            elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
        )
    except (ValueError, PermissionError) as e:
        logger.warning(
            f"Access denied for orders: {str(e)}",
            extra={
                "tags": {
                    "action": "get_orders",
                    "status": "forbidden",
                }
            },
        )

        return Response(
            {"error": str(e)},
            status=status.HTTP_403_FORBIDDEN,
        )

    search_number = request.GET.get("search_number", "").strip().removeprefix("№").strip()
    if search_number and not re.fullmatch(r"[0-9A-Za-z_А-Яа-яІіЇїЄєҐґ-]{3,40}", search_number):
        return Response({"error": "Введіть повний номер документа."}, status=400)
    data_started = time.perf_counter()
    try:
        data = async_to_sync(async_get_data)(
            date_from,
            date_to,
            contractor_bin,
            internal_dealer=requester_role == "internal_dealer",
            include_status_history=requester_role not in {"customer", "dealer", "internal_dealer"},
        )
    except RuntimeError as exc:
        if str(exc) == "ONEC_MAINTENANCE_ACTIVE":
            return JsonResponse(build_maintenance_payload(), status=503)
        raise
    except Exception as e:
        logger.error(
            f"Failed to fetch orders: {str(e)}",
            exc_info=True,
            extra={
                "tags": {
                    "action": "get_orders",
                    "contractor": contractor_guid,
                    "date_from": date_from.isoformat(),
                    "date_to": date_to.isoformat(),
                }
            },
        )

        return Response(
            {"error": "Internal server error during data fetch"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if search_number:
        def normalized_number(value):
            value = str(value or "").strip().removeprefix("№").strip().casefold().replace("-", "")
            return value.lstrip("0") or "0"

        wanted = normalized_number(search_number)
        if requester_role != "internal_dealer":
            standalone = async_to_sync(async_get_data)(
                date_from, date_to, contractor_bin, internal_dealer=True,
            )
            data += [
                calc for calc in standalone
                if calc.get("isOrderOnly") and not calc.get("applicationGuid")
                and all(not order.get("applicationGuid") for order in calc.get("orders", []))
            ]
        data = [
            calc for calc in data
            if any(normalized_number(calc.get(field)) == wanted for field in ("number", "oneCNumber", "dealerNumber", "webNumber", "clientOrderNumber"))
            or any(normalized_number(order.get("number")) == wanted for order in calc.get("orders", []))
        ]

    data_seconds = time.perf_counter() - data_started
    chat_started = time.perf_counter()
    calc_bins = []
    calc_to_bin_map = {}
    calc_to_str_map = {}

    for calc in data:
        calc_id = calc.get("applicationGuid") if calc.get("isOrderOnly") else calc.get("id")

        if not calc_id:
            continue

        if isinstance(calc_id, (bytes, bytearray)):
            calc_bin = bytes(calc_id)
            calc_guid = bin_to_guid_1c(calc_bin)
        else:
            calc_guid = str(calc_id)
            calc_bin = guid_to_1c_bin(calc_guid)

        calc_bins.append(calc_bin)
        calc_key = str(calc_guid).lower().strip()
        calc_to_bin_map[calc_key] = calc_bin
        calc_to_str_map[calc_key] = calc_guid

    unread_calc_bins = set()
    if calc_bins:
        unread_calc_bins = set(
            ChatMessage.objects.filter(
                related_object_id__in=calc_bins,
                is_read=False,
                is_notification=False,
            )
            .exclude(author=contractor_bin)
            .values_list("related_object_id", flat=True)
            .distinct()
        )

    from .order_chat_summary import get_order_boundary_messages
    all_messages = get_order_boundary_messages(calc_bins)

    latest_messages_map = {}
    first_messages_map = {}
    for message in all_messages:
        object_id = message["related_object_id"]
        if isinstance(object_id, (bytes, bytearray)):
            guid_str = bin_to_guid_1c(object_id)
        else:
            guid_str = str(object_id)

        lookup_key = str(guid_str).lower().strip()
        if lookup_key not in latest_messages_map:
            latest_messages_map[lookup_key] = message["text"]
        # Messages are ordered from newest to oldest, so the last value saved
        # for a calculation is its first (oldest) comment.
        first_messages_map[lookup_key] = message["text"]

    for calc in data:
        calc_id = calc.get("applicationGuid") if calc.get("isOrderOnly") else calc.get("id")

        if not calc_id:
            calc["hasUnreadMessages"] = False
            calc["firstMessage"] = None
            continue

        if isinstance(calc_id, (bytes, bytearray)):
            calc_guid = bin_to_guid_1c(calc_id)
        else:
            calc_guid = str(calc_id)

        lookup_key = calc_guid.lower().strip()
        calc_bin = calc_to_bin_map.get(lookup_key)

        calc["hasUnreadMessages"] = (
            calc_bin in unread_calc_bins
            if calc_bin is not None
            else False
        )

        latest_message = latest_messages_map.get(lookup_key)
        if latest_message and str(latest_message).strip():
            calc["message"] = latest_message

        calc["firstMessage"] = first_messages_map.get(lookup_key)

    chat_seconds = time.perf_counter() - chat_started
    duration = time.time() - start_time

    logger.info(
        "Orders fetched: data_seconds=%.3f chat_seconds=%.3f total_seconds=%.3f calculations=%s",
        data_seconds, chat_seconds, duration, len(data),
        extra={
            "tags": {
                "action": "get_orders",
                "duration_sec": round(duration, 3),
                "results_count": len(data),
                "contractor": contractor_guid,
                "filter_type": filter_type,
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
            }
        },
    )

    response = Response(
        {
            "status": "success",
            "filters": {
                "type": filter_type,
                "year": int(year_str) if filter_type == "year" else None,
                "dateFrom": date_from.isoformat(),
                "dateTo": date_to.isoformat(),
            },
            "data": {
                "calculation": data,
            },
        }
    )
    response["Server-Timing"] = f"orders_data;dur={data_seconds * 1000:.1f}, orders_chat;dur={chat_seconds * 1000:.1f}"
    return response

@sync_to_async
def execute_additional_orders_procedure(contractor_bin, year):
    from .additional_production_dates import attach_additional_production_dates
    with connection.cursor() as cursor:
        cursor.execute(
            """
            EXEC dbo.GetAdditionalOrder
                @User1C_ID = %s,
                @Year = %s
            """,
            [contractor_bin, year]
        )
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, r)) for r in cursor.fetchall()]
    return attach_service_deliveries(attach_additional_production_dates(rows))


def _is_all_additional_order_status(value):
    status_value = str(value or "").strip().lower()
    return status_value in {"", "all", "всі", "усі", "р’сѓс–"}


ADDITIONAL_ORDER_STATUS_ALIASES = {
    "new": {"Новий", "РќРѕРІРёР№"},
    "processing": {"В роботі", "В обробці", "Р’ СЂРѕР±РѕС‚С–"},
    "waiting_payment": {"Очікуємо оплату", "Очікуємо оплати", "РћС‡С–РєСѓС”РјРѕ РѕРїР»Р°С‚Сѓ"},
    "waiting_confirmation": {"Очікуємо підтвердження", "РћС‡С–РєСѓС”РјРѕ РїС–РґС‚РІРµСЂРґР¶РµРЅРЅСЏ"},
    "confirmed": {"Підтверджений", "Підтверджено", "РџС–РґС‚РІРµСЂРґР¶РµРЅРёР№"},
    "production": {"У виробництві", "РЈ РІРёСЂРѕР±РЅРёС†С‚РІС–"},
    "ready": {"Готовий", "Готово", "Р“РѕС‚РѕРІРёР№"},
    "shipped": {"Відвантажено", "Відвантажений", "Відвантажене", "Р’С–РґРІР°РЅС‚Р°Р¶РµРЅРѕ"},
    "rejected": {"Відмова", "Отказ", "Р’С–РґРјРѕРІР°"},
}


def _additional_order_status_candidates(value):
    raw_status = str(value or "").strip()
    status_key = raw_status.lower().replace("-", "_")
    aliases = ADDITIONAL_ORDER_STATUS_ALIASES.get(status_key, {raw_status})
    return {str(item or "").strip().lower() for item in aliases if str(item or "").strip()}


def _additional_order_matches_status(additional_order, status_filter):
    if _is_all_additional_order_status(status_filter):
        return True

    target_statuses = _additional_order_status_candidates(status_filter)
    orders = additional_order.get("orders") or []
    if not orders:
        return bool(target_statuses & _additional_order_status_candidates("new"))
    return any(str(order.get("status") or "").strip().lower() in target_statuses for order in orders)


def _additional_order_matches_month(additional_order, month_filter):
    try:
        month = int(month_filter or 0)
    except (TypeError, ValueError):
        month = 0
    if month == 0:
        return True

    date_value = additional_order.get("dateRaw")
    try:
        if isinstance(date_value, str) and len(date_value) >= 7:
            return int(date_value[5:7]) == month
        if date_value:
            return date_value.month == month
    except (TypeError, ValueError, AttributeError):
        return False
    return False


def _additional_order_matches_search(additional_order, search_filter):
    query = str(search_filter or "").strip().lower()
    if not query:
        return True

    fields = [
        additional_order.get("number"),
        additional_order.get("mainOrderNumber"),
        additional_order.get("dealer"),
        additional_order.get("organizationName"),
    ]
    fields.extend((order or {}).get("number") for order in additional_order.get("orders") or [])
    return any(query in str(value or "").lower() for value in fields)


def _filter_additional_orders_payload(formatted_orders, request):
    status_filter = request.GET.get("status")
    month_filter = request.GET.get("month")
    search_filter = request.GET.get("search") or request.GET.get("name")

    return [
        item for item in formatted_orders
        if _additional_order_matches_status(item, status_filter)
        and _additional_order_matches_month(item, month_filter)
        and _additional_order_matches_search(item, search_filter)
    ]



@extend_schema(
    summary="Повертає дозакази (Additional Orders)",
    description=(
        "Повертає дозакази за контрагентом.\n\n"
        " **Доступ:**\n"
        "- JWT admin → може передати contractor\n"
        "- JWT dealer/customer → тільки свій контрагент\n"
        "- 1C API key → автоматично по UserId1C\n\n"
        " **Параметри:**\n"
        "- contractor — GUID контрагента (обовʼязково ТІЛЬКИ для admin)\n"
        "- year — рік (необовʼязково)"
    ),
    parameters=[
        OpenApiParameter(
            name="contractor",
            description="GUID контрагента (тільки для admin)",
            required=False,
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.QUERY,
        ),
        OpenApiParameter(
            name="year",
            description="Рік (необовʼязково). Якщо не передано — всі роки",
            required=False,
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
        ),
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
@safe_view
def additional_orders_view(request):  # Синхронна обгортка для DRF
    start_time = time.time()
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    # Створюємо внутрішню асинхронну функцію для I/O операцій
    requester_role = str(getattr(request.user, "role", "") or "").strip().lower()
    requested_contractor_guid = request.GET.get("contractor")

    if requester_role in {"manager", "region_manager", "branch_manager", "branches_director"} and requested_contractor_guid:
        allowed_guids = get_accessible_dealer_guids(request.user)

        if requested_contractor_guid.strip().lower() not in allowed_guids:
            return Response(
                {"error": "У вас немає доступу до вибраного дилера."},
                status=status.HTTP_403_FORBIDDEN,
            )

    async def _async_data_fetch():
        try:
            # Загортаємо resolve_contractor на випадок синхронних запитів до БД всередині
            contractor_bin, contractor_guid = await sync_to_async(resolve_contractor)(
                request,
                allow_admin=True,
                admin_param="contractor",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return {"error": str(e), "status_code": 403}

        year_raw = request.GET.get("year")
        try:
            year = int(year_raw) if year_raw else None
        except (ValueError, TypeError):
            return {"error": "Рік має бути числом", "status_code": 400}

        # Виклик збереженої процедури 1С
        try:
            sql_start = time.time()
            rows = await execute_additional_orders_procedure(contractor_bin, year)
            sql_duration = time.time() - sql_start
        except Exception as e:
            logger.error(f"SQL Error in additional_orders_view: {str(e)}", exc_info=True)
            return {"error": "Internal database error", "status_code": 500}

        additional_order_bins = [
            r["AdditionalOrderGuid"]
            for r in rows
            if r.get("AdditionalOrderGuid")
        ]

        # Якщо замовлень немає, повертаємо порожній список без додаткових запитів до ORM
        if not additional_order_bins:
            return {"data": [], "sql_duration": sql_duration, "contractor_guid": contractor_guid}

        # Асинхронний запит до Django ORM за допомогою асинхронного ітератора
        unread_query = (
            ChatMessage.objects.filter(
                related_object_id__in=additional_order_bins,
                is_read=False,
                is_notification=False
            )
            .exclude(author=contractor_bin)
            .values_list("related_object_id", flat=True)
            .distinct()
        )
        unread_additional_orders = {obj_id async for obj_id in unread_query}

        # Форматування результатів (чистий CPU-bound процес у Python)
        formatted = []
        for r in rows:
            try:
                additional_guid_bin = r.get("AdditionalOrderGuid")
                has_unread = additional_guid_bin in unread_additional_orders
            
                if r.get("AdditionalOrderGuid"):
                    r["AdditionalOrderGuid"] = bin_to_guid_1c(r["AdditionalOrderGuid"])

                parsed = parse_reclamation_details(r.get("AdditionalInformation"))

                order_sum = float(r.get("DocumentAmount") or 0)
                total_paid = float(r.get("TotalPayments") or 0)
                qty = int(r.get("ConstructionsQTY") or 0)
                status = r.get("StatusName") or "Новий"
                number = r.get("AdditionalOrderNumber") or "unknown"

                formatted.append({
                    "guid": r.get("AdditionalOrderGuid"),
                    "id": number,
                    "number": number,
                    "hasUnreadMessages": has_unread,
                    "numberWEB": r.get("NumberWEB"),
                    "mainOrderNumber": r.get("OrderNumber"),
                    "mainOrderDate": clean_date(r.get("MainOrderDate")),
                    "dateRaw": clean_date(r.get("AdditionalOrderDate")),
                    "date": clean_date(r.get("AdditionalOrderDate")),
                    "dealer": r.get("Customer") or r.get("OrganizationName") or "",
                    "dealerId": bin_to_guid_1c(r.get("CustomerID")),
                    "managerName": r.get("ResponsibleName"),
                    "managerLink": bin_to_guid_1c(r.get("ManagerLink")),
                    "organizationName": r.get("OrganizationName"),
                    "debt": order_sum - total_paid,
                    "file": None,
                    "message": parsed.get("ParsedDescription") or r.get("AdditionalInformation"),
                    "orderCountInCalc": 1,
                    "constructionsCount": qty,
                    "constructionsQTY": qty,
                    "amount": order_sum,
                    "statuses": {status: 1},
                    "currency": r.get("Currency"),
                    "orders": [
                        {
                            "id": r.get("ClaimOrderNumber") or number,
                            "number": r.get("ClaimOrderNumber") or "",
                            "guid": bin_to_guid_1c(r.get("OrderGUID")) or "",
                            "plannedDeliveryDateTime": r.get("PlannedDeliveryDateTime"),
                            "dateRaw": clean_date(r.get("ClaimOrderDate")),
                            "date": clean_date(r.get("ClaimOrderDate")),
                            "status": status,
                            "amount": order_sum,
                            "count": qty,
                            "paid": total_paid,
                            "realizationDate": clean_date(r.get("SoldDate")),
                            "routeStatus": r.get("RouteStatus"),
                            "seriesList": r.get("SeriesList"),
                            "resolutionPaths": r.get("ResolutionPaths"),
                            "organizationName": r.get("OrganizationName"),
                            "planProduction": clean_date(r.get("DateLaunched")),
                            "factStartProduction": clean_date(r.get("DateTransferredToWarehouse")),
                            "productionOrderDate": clean_date(r.get("ProductionOrderDate")),
                            "factReady": clean_date(r.get("ProducedDate")),
                            "currency": r.get("Currency"),
                        }
                    ],
                })
            except Exception as e:
                logger.error(f"Error formatting additional order row: {str(e)}", exc_info=True)
                continue

        formatted = _filter_additional_orders_payload(formatted, request)

        return {
            "data": formatted,
            "sql_duration": sql_duration,
            "contractor_guid": contractor_guid
        }

    # Магія виконання асинхронного таска
    result = async_to_sync(_async_data_fetch)()


    if "error" in result:
        return Response({"error": result["error"]}, status=result["status_code"])

    total_duration = time.time() - start_time
    logger.info(f"Additional orders processed", extra={
        'tags': {
            'action': 'get_additional_orders',
            'duration_total': round(total_duration, 3),
            'duration_sql': round(result["sql_duration"], 3),
            'count': len(result["data"]),
            'contractor': result["contractor_guid"]
        }
    })

    return Response({
        "status": "success",
        "data": {
            "calculation": result["data"]
        }
    })


@extend_schema(
    summary="Отримати файли замовлення",
    description=(
        "Повертає **всі файли замовлення** (ZKZ, фото, документи), "
        "які зберігаються в 1С.\n\n"
        " Дані отримуються через SQL-процедуру **dbo.GetOrdersFiles**.\n\n"
        " **Доступ:**\n"
        "- JWT (авторизований користувач порталу)\n"
        "- або 1C API Key\n\n"
        " Використовується для відображення файлів у React-модалці."
    ),
    parameters=[
        OpenApiParameter(
            name="order_guid",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.PATH,
            description="GUID замовлення",
            required=True,
        ),
    ],
    responses={
        200: inline_serializer(
            name="OrderFilesResponse",
            fields={
                "status": serializers.CharField(
                ),
                "files": serializers.ListField(
                    child=inline_serializer(
                        name="OrderFileItem",
                        fields={
                            "fileGuid": serializers.CharField(
                                help_text="GUID файлу"
                            ),
                            "fileName": serializers.CharField(
                                help_text="Назва файлу"
                            ),
                            "type": serializers.CharField(
                                help_text="Тип файлу (ZKZ, фото, документ тощо)"
                            ),
                            "date": serializers.DateTimeField(
                                help_text="Дата додавання файлу"
                            ),
                        },
                    ),
                    help_text="Список файлів замовлення",
                ),
            },
        ),
    },
    tags=["order"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def order_files_view(request, order_guid):
    """
    Отримує всі файли (ZKZ, фото, документи) для замовлення через SQL.
    Повертає список файлів для React-модалки.
    """

    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "api_key_user"

    # 1. Початковий лог (Debug або Info)
    # logger.info(f"Fetching files list for order {order_guid}", extra={
    #     'tags': {
    #         'action': 'get_order_files_list',
    #         'order_guid': order_guid,
    #         'user': user_name
    #     }
    # })

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC dbo.GetOrdersFiles1 @OrderLinkGUID=%s",
                [order_guid]
            )

            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()

        sql_duration = time.time() - start_time

        files = []
        for row in rows:
            row_dict = dict(zip(columns, row))
            file_guid = row_dict.get("File_GUID")
            file_name = str(
                row_dict.get("File_FileName")
                or row_dict.get("File_Name")
                or ""
            ).strip()
            file_type = str(row_dict.get("File_DataType_Name") or "Файл").strip()

            # Some 1C storage records contain a BLOB but have no saved file name.
            # The GUID is the download key; give the UI a stable display name without
            # inventing an extension, so the download endpoint can detect it from bytes.
            if not file_name:
                short_guid = str(file_guid).replace("-", "")[:8] if file_guid else "unknown"
                file_name = f"file_{short_guid}"

            files.append({
                "fileGuid": file_guid,
                "fileName": file_name,
                "type": file_type,
                "date": row_dict.get("File_Date"),
            })

        total_duration = time.time() - start_time

        logger.info(f"Successfully got {len(files)} files for order {order_guid}", extra={
            'tags': {
                'action': 'get_order_files_list',
                'status': 'success',
                'count': len(files),
                'sql_duration': round(sql_duration, 4),
                'total_duration': round(total_duration, 4)
            }
        })

        return JsonResponse(
            {"status": "success", "files": files},
            status=200,
            json_dumps_params={"ensure_ascii": False}
        )


    except DatabaseError as e:
        logger.error(f"DB Error in order_files_view for order {order_guid}: {str(e)}", exc_info=True, extra={
            'tags': {'action': 'get_order_files_list', 'status': 'db_error'}
        })
        return JsonResponse(
            {
                "status": "error",
                "message": "Помилка отримання файлів замовлення"
            },
            status=500
        )

    except Exception as e:
        logger.error(f"Unexpected error in order_files_view for order {order_guid}: {str(e)}", exc_info=True, extra={
            'tags': {'action': 'get_order_files_list', 'status': 'unexpected_error'}
        })
        return JsonResponse(
            {
                "status": "error",
                "message": "Внутрішня помилка сервера"
            },
            status=500
        )









@extend_schema(
    summary="Завантажити файл замовлення",
    description=(
        "Завантажує **файл замовлення** (ZKZ, фото, документ) "
        "безпосередньо з файлового сховища **1С (SMB)**.\n\n"
        " Файл зчитується зі спільного ресурсу 1С по шляху:\n"
        "`Заказ покупателя/{order_guid}/{file_guid}/{filename}`\n\n"
        " **Доступ:**\n"
        "- JWT (авторизований користувач порталу)\n"
        "- або **1C API Key**\n\n"
        " **Обовʼязково:** параметр `filename` має бути переданий у query.\n\n"
        "⬇ Відповідь повертається як **binary stream** з заголовком "
        "`Content-Disposition: attachment`."
    ),
    parameters=[
        OpenApiParameter(
            name="order_guid",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.PATH,
            description="GUID замовлення",
            required=True,
        ),
        OpenApiParameter(
            name="file_guid",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.PATH,
            description="GUID файлу замовлення",
            required=True,
        ),
        OpenApiParameter(
            name="filename",
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            description="Назва файлу (наприклад: СР42749.ZKZ)",
            required=True,
        ),
    ],
    responses={
        200: {
            "description": "Файл успішно завантажено (binary stream)",
            "content": {
                "application/octet-stream": {}
            },
        },
        401: OpenApiTypes.OBJECT,
        403: OpenApiTypes.OBJECT,
        404: OpenApiTypes.OBJECT,
        500: OpenApiTypes.OBJECT,
    },
    tags=["order"],
)
def _download_order_file_content(request, order_guid, file_guid):
    """
    Завантажує файл замовлення з SMB (1С) без створення важких системних процесів.
    """

    """
    Завантажує файл прорахунку/фотографію з папки 'Заявка на просчет (ВМ)' через SMB 
    або витягує його з бази даних, якщо файл збережено в SQL.
    """
    start_time = time.time()
    filename = request.GET.get("filename")
    
    if not filename:
        raise Http404("Filename is required")

    filename = unquote(filename)
    content_type, _ = mimetypes.guess_type(filename)
    content_type = content_type or "application/octet-stream"

    # Визначаємо inline для фото/тексту, щоб вони відкривалися в браузері/модалці
    inline_extensions = [".pdf", ".jpg", ".jpeg", ".png", ".webp", ".txt"]
    file_ext = os.path.splitext(filename.lower())[1]
    disposition = "inline" if file_ext in inline_extensions else "attachment"

    # Шлях до сховища заявок на прорахунок
    remote_path = f"/{settings.SMB_SERVER}/{settings.SMB_SHARE}/Заказ покупателя/{order_guid}/{file_guid}/{filename}"

    # ==========================================
    # 🚀 СТРАТЕГІЯ 1: Спроба прочитати з SMB
    # ==========================================
    try:
        _ensure_smb_session()
        stat = smbclient.stat(remote_path)
        # Allow multiple previews/downloads of files from the same order at the
        # same time. smbclient otherwise opens a read handle exclusively, so a
        # second image can fail with STATUS_SHARING_VIOLATION and fall back to
        # the empty SQL placeholder used by some 1C file records.
        file_handle = smbclient.open_file(remote_path, mode="rb", share_access="r")
        file_header = file_handle.read(16)
        file_handle.seek(0)
        detected_ext = guess_extension_from_bytes(file_header)
        if detected_ext:
            detected_content_type, _ = mimetypes.guess_type("file" + detected_ext)
            content_type = detected_content_type or content_type
            if detected_ext in [".pdf", ".jpg", ".jpeg", ".png", ".webp"]:
                disposition = "inline"
        
        response = StreamingHttpResponse(file_handle, content_type=content_type)
        response["Content-Length"] = stat.st_size
        response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
        
        return response

    except Exception as smb_error:
        logger.warning(
            f"SMB calculation file missing, switching to DB fallback. Path: {remote_path} | Reason: {str(smb_error)}",
            extra={'tags': {'action': 'download_calc', 'stage': 'smb_fallback'}}
        )

    # ==========================================
    # 🗄 СТРАТЕГІЯ 2: Fallback в Базу Даних (SQL)
    # ==========================================
    try:
        binary_guid = guid_to_1c_bin(file_guid)

        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC [dbo].[GetBinaryFile] @FileLink = %s",
                [binary_guid]
            )
            row = cursor.fetchone()

            if not row or not row[0]:
                logger.error(f"Calculation file not found anywhere: {file_guid} ({filename})")
                return redirect(f"{settings.FRONTEND_URL}file-preview/not-found?filename={quote(filename)}")

            raw_db_blob = row[0]
            db_filename = row[1] or filename
        if not os.path.splitext(filename)[1] and db_filename:
            filename = str(db_filename).strip()

        file_bytes = extract_1c_download_binary(raw_db_blob, filename=filename)
        if not file_bytes:
            logger.error(f"1C Binary extraction failed (corrupted blob) for calculation file: {file_guid}")
            return redirect(f"{settings.FRONTEND_URL}file-preview/corrupted?filename={quote(filename)}")
        

        current_ext = os.path.splitext(filename)[1]
        if not current_ext:  # Якщо в назві немає розширення
            detected_ext = guess_extension_from_bytes(file_bytes[:16])
            if detected_ext:
                filename += detected_ext
                # Оновлюємо контент-тип після додавання розширення
                content_type, _ = mimetypes.guess_type(filename)
                content_type = content_type or "application/octet-stream"

                if detected_ext in [".pdf", ".jpg", "jpg", "JPG", ".jpeg", ".png", ".webp"]:
                    disposition = "inline"

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(filename)[1])
        tmp.write(file_bytes)
        tmp.close()

        response = RangedFileResponse(
            request,
            open(tmp.name, "rb"),
            content_type=content_type
        )
        response["Content-Disposition"] = f'{disposition}; filename="{filename or db_filename}"'
        
        return response

    except Exception as db_error:
        logger.exception(f"Critical error in download_calc DB extraction: {str(db_error)}")
        return redirect(f"{settings.FRONTEND_URL}file-preview/not-found?filename={quote(filename)}")
    
# @api_view(["POST"])
# @permission_classes([IsAuthenticatedOr1CApiKey])
# def create_message(request):
#     serializer = MessageSerializer(
#             data=request.data,
#             context={"request": request}
#         )


#     if serializer.is_valid():
#         message = serializer.save()
#         return Response(
#             MessageSerializer(message).data,
#             status=status.HTTP_201_CREATED
#         )

#     return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)



@extend_schema(
    summary="Повертає всі дозакази за місяць (ADMIN)",
    description=(
        "ADMIN ONLY.\n\n"
        "Повертає **всі дозакази** за вказаний рік і місяць.\n\n"
        " Доступ:\n"
        "- JWT (роль admin)\n"
        "- або 1C API Key\n\n"
        " Структура відповіді **ідентична additional_orders_view**."
    ),
    parameters=[
        OpenApiParameter(
            name="year",
            description="Рік (наприклад 2025)",
            required=True,
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
        ),
        OpenApiParameter(
            name="month",
            description="Місяць (1–12)",
            required=True,
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
        ),
    ],
    auth=[
        {"jwtAuth": []},
    ],
    exclude=True
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_additional_orders_info_all(request):
    """
    Portal users
    Повертає ВСІ дозакази за місяць
    СТРУКТУРА = additional_orders_view
    """
    start_time = time.time()
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response


    year = request.GET.get("year")
    month = request.GET.get("month")

    if not year or not month:
        return Response({"error": "year and month are required"}, status=400)

    try:
        year = int(year)
        month = int(month)
        if not 1 <= month <= 12:
            raise ValueError
    except ValueError:
        return Response({"error": "Invalid year or month"}, status=400)
    

    dealer_group = requested_dealer_group(request)
    scope_requester_ids = get_dealer_scope_requester_ids(request.user)

    logger.info(f"Fetching additional orders by portal role for {year}-{month:02d}", extra={
        'tags': {
            'action': 'get_additional_orders_by_portal_role',
            'year': year,
            'month': month,
            'portal_user': request.user.username if request.user else 'unknown',
            'scope_requester_ids': scope_requester_ids,
        }
    })


    def clean_date_stub(date_value):
        if not date_value:
            return None
        s = str(date_value)
        if s.startswith(("0001-01-01", "2001-01-01", "1753-01-01")):
            return None
        return date_value

    try: 

        raw_rows = []
        with connection.cursor() as cursor:
            for scoped_requester_id in scope_requester_ids:
                cursor.execute(
                    """
                    EXEC [dbo].[GetAdditionalOrdersByMonth_ForPortalUsers_2]
                        @RequesterUserID = %s,
                        @Year = %s,
                        @Month = %s
                    """,
                    [scoped_requester_id, year, month]
                )
                columns = [c[0] for c in cursor.description]
                raw_rows.extend(
                    dict(zip(columns, values))
                    for values in cursor.fetchall()
                )

        unique_rows = {}
        for row in raw_rows:
            raw_guid = row.get("AdditionalOrderGuid")
            if isinstance(raw_guid, memoryview):
                raw_guid = raw_guid.tobytes()
            if isinstance(raw_guid, bytearray):
                raw_guid = bytes(raw_guid)
            row_key = raw_guid or (
                str(row.get("AdditionalOrderNumber") or ""),
                str(row.get("CustomerID") or ""),
            )
            unique_rows[row_key] = row
        raw_rows = list(unique_rows.values())
        from .additional_production_dates import attach_additional_production_dates
        attach_additional_production_dates(raw_rows)
        attach_service_deliveries(raw_rows)
        raw_rows = filter_report_dealer_group(exclude_export_dealers(raw_rows, 'CustomerID'), dealer_group, 'CustomerID')

        sql_duration = time.time() - start_time


        rows = []
        for r in raw_rows:
            raw = dict(r)

    
            raw_guid = raw.get("AdditionalOrderGuid")

            if isinstance(raw_guid, memoryview):
                raw_guid = raw_guid.tobytes()

            raw["_AdditionalOrderGuid_raw"] = raw_guid

            rows.append(raw)

        formatted_orders = []

        for row in rows:
            try:
                full_text = row.get("AdditionalInformation")
                row["BorderReturnDate"] = clean_date(row.get("BorderReturnDate"))
                row["DebtCorrectionDate"] = clean_date(row.get("DebtCorrectionDate"))
                row["ReturnDate"] = clean_date(row.get("ReturnDate"))
                parsed_info = parse_reclamation_details(full_text)

                complaint_number = row.get("AdditionalOrderNumber") or "unknown"

                order_sum = float(row.get("DocumentAmount") or 0)
                total_paid = float(row.get("TotalPayments") or 0)
                constructions_qty = int(row.get("ConstructionsQTY") or 0)
                status_name = row.get("StatusName") or "Новий"

                additional_order_date = clean_date_stub(row.get("AdditionalOrderDate"))
                main_order_date = clean_date_stub(row.get("MainOrderDate"))
                claim_order_date = clean_date_stub(row.get("ClaimOrderDate"))

                sold_date = clean_date_stub(row.get("SoldDate"))
                date_launched = clean_date_stub(row.get("DateLaunched"))
                date_transferred = clean_date_stub(row.get("DateTransferredToWarehouse"))
                produced_date = clean_date_stub(row.get("ProducedDate"))

                raw_guid = row.get("_AdditionalOrderGuid_raw")
                additional_order_guid = bin_to_guid_1c(raw_guid) if raw_guid else None

                
                raw_guid_manager = row.get("ManagerLink")

                if isinstance(raw_guid_manager, memoryview):
                    raw_guid_manager = raw_guid_manager.tobytes()

                if isinstance(raw_guid_manager, (bytes, bytearray)):
                    row["ManagerLink"] = bin_to_guid_1c(raw_guid_manager)
                else:
                    row["ManagerLink"] = None


                calc = {
                    "guid": additional_order_guid,
                    "id": complaint_number,
                    "number": complaint_number,
                    "numberWEB": row.get("NumberWEB"),
                    "mainOrderNumber": row.get("OrderNumber"),
                    "mainOrderDate": main_order_date,
                    "dateRaw": additional_order_date,
                    "date": additional_order_date,
                    "dealer": row.get("Customer") or row.get("OrganizationName") or "",
                    "dealerId": bin_to_guid_1c(row.get("CustomerID")),
                    "managerName": row.get("ResponsibleName"),
                    "organizationName": row.get("OrganizationName"),
                    "debt": order_sum - total_paid,
                    "file": None,
                    "message": parsed_info.get("ParsedDescription") or full_text,
                    "orderCountInCalc": 1,
                    "constructionsCount": constructions_qty,
                    "constructionsQTY": constructions_qty,
                    "amount": order_sum,
                    "statuses": {status_name: 1},
                    "managerLink": row.get("ManagerLink"),
                    "currency": row.get("Currency"),
                    "orders": [
                        {
                            "guid": bin_to_guid_1c(row.get("OrderGUID")) or "",
                            "plannedDeliveryDateTime": row.get("PlannedDeliveryDateTime"),
                            "id": row.get("ClaimOrderNumber") or complaint_number,
                            "number": row.get("ClaimOrderNumber") or "",
                            "dateRaw": claim_order_date,
                            "date": claim_order_date,
                            "status": status_name,
                            "amount": order_sum,
                            "count": constructions_qty,
                            "paid": total_paid,
                            "realizationDate": sold_date,
                            "routeStatus": row.get("RouteStatus"),
                            "seriesList": row.get("SeriesList"),
                            "resolutionPaths": row.get("ResolutionPaths"),
                            "organizationName": row.get("OrganizationName"),
                            "planProduction": date_launched,
                            "factStartProduction": date_transferred,
                            "productionOrderDate": clean_date_stub(row.get("ProductionOrderDate")),
                            "factReady": produced_date,
                            "currency": row.get("Currency"),
                        }
                    ],
                }

                formatted_orders.append(calc)
            except Exception as row_error:

                logger.error(f"Error formatting row {row.get('AdditionalOrderNumber')}: {str(row_error)}")
                continue

        
        formatted_orders = _filter_additional_orders_payload(formatted_orders, request)

        total_duration = time.time() - start_time
        
      
        logger.info(f"ADMIN: Successfully fetched {len(formatted_orders)} additional orders", extra={
            'tags': {
                'action': 'get_additional_orders_by_portal_role',
                'sql_duration': round(sql_duration, 3),
                'total_duration': round(total_duration, 3),
                'count': len(formatted_orders)
            }
        })
            

        return Response({
            "status": "success",
            "data": {
                "calculation": formatted_orders
            }
        })
    
    except Exception as e:
        logger.error(f"ADMIN: Critical failure fetching monthly orders: {str(e)}", exc_info=True)
        return Response({"error": "Внутрішня помилка при генерації звіту"}, status=500)





@extend_schema(
    summary="Усі рекламації за місяць (ADMIN)",
    description=(
        " **ADMIN ONLY**\n\n"
        "Повертає **всі рекламації** за вказаний рік і місяць.\n\n"
        "**Доступ:**\n"
        "- JWT (користувач з роллю `admin`)\n"
        "- або 1C API Key\n\n"
        "**SQL:** `GetComplaintsFull_ByMonth`"
    ),
    parameters=[
        OpenApiParameter(
            name="year",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            description="Рік (наприклад 2025)",
            required=True,
        ),
        OpenApiParameter(
            name="month",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            description="Місяць (1–12)",
            required=True,
        ),
    ],
    auth=[
        {"jwtAuth": []},
    ],
    exclude=True
)
@api_view(["GET"])
@permission_classes([IsAdminJWT | IsBranchesDirectorReadOnly])
def complaints_view_all_by_month(request):
    """
    Повертає рекламації за місяць відповідно до ролі користувача.

    admin, director:
        усі рекламації активних дилерів порталу;

    manager, region_manager:
        лише рекламації закріплених дилерів.

    SQL: GetComplaintsFull_ByMonth
    """
    start_time = time.time()

    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    year_str = request.GET.get("year")
    month_str = request.GET.get("month")
    try:
        period = complaint_request_period(request.GET)
        if period:
            first, last = period
            months = [
                divmod(index, 12) for index in
                range(first.year * 12 + first.month - 1, last.year * 12 + last.month)
            ]
            months = [(year, month + 1) for year, month in months]
            year, month = months[0]
        else:
            year, month = int(year_str), int(month_str)
            if not 1 <= month <= 12:
                raise ValueError("Invalid month")
            months = [(year, month)]
    except (TypeError, ValueError):
        return JsonResponse({"error": "Invalid year, month or date range"}, status=400)

    requester_user_id = request.user.id
    dealer_group = requested_dealer_group(request)
    scope_requester_ids = get_dealer_scope_requester_ids(request.user)
    requester_role = str(
        getattr(request.user, "role", "") or ""
    ).strip().lower()

    logger.info(
        "Fetching complaints by user access",
        extra={
            "tags": {
                "action": "get_complaints_by_month",
                "user_id": requester_user_id,
                "username": request.user.username,
                "role": requester_role,
                "year": year,
                "month": month,
                "scope_requester_ids": scope_requester_ids,
            }
        },
    )

    try:
        raw_rows = []
        with connection.cursor() as cursor:
            for query_year, query_month in months:
                for scoped_requester_id in scope_requester_ids:
                    cursor.execute(
                        """
                        EXEC [dbo].[GetComplaintsFull_ByMonth_2]
                            @RequesterUserID = %s,
                            @Year = %s,
                            @Month = %s
                        """,
                        [
                            scoped_requester_id,
                            query_year,
                            query_month,
                        ],
                    )

                    columns = [col[0] for col in cursor.description]
                    raw_rows.extend(
                        dict(zip(columns, values))
                        for values in cursor.fetchall()
                    )

        unique_rows = {}
        for row in raw_rows:
            raw_guid = row.get("ComplaintGuid")
            if isinstance(raw_guid, memoryview):
                raw_guid = raw_guid.tobytes()
            if isinstance(raw_guid, bytearray):
                raw_guid = bytes(raw_guid)
            row_key = raw_guid or (
                str(row.get("ComplaintNumber") or ""),
                str(row.get("CustomerLink") or ""),
            )
            unique_rows[row_key] = row
        raw_rows = complaint_rows_in_period(list(unique_rows.values()), period)
        attach_service_deliveries(raw_rows)
        raw_rows = filter_report_dealer_group(exclude_export_dealers(raw_rows, 'CustomerLink'), dealer_group, 'CustomerLink')
            
        sql_duration = time.time() - start_time
        processed_rows = []

        for r in raw_rows:
            try:
                row = dict(r)
                row["CustomerLink"] = bin_to_guid_1c(row["CustomerLink"])
          
                raw_guid = row.get("ComplaintGuid")

                if isinstance(raw_guid, memoryview):
                    raw_guid = raw_guid.tobytes()

                if isinstance(raw_guid, (bytes, bytearray)):
                    row["ComplaintGuid"] = bin_to_guid_1c(raw_guid)
                else:
                    row["ComplaintGuid"] = None


                raw_guid_manager = row.get("ManagerLink")

                if isinstance(raw_guid_manager, memoryview):
                    raw_guid_manager = raw_guid_manager.tobytes()

                if isinstance(raw_guid_manager, (bytes, bytearray)):
                    row["ManagerLink"] = bin_to_guid_1c(raw_guid_manager)
                else:
                    row["ManagerLink"] = None

    
                full_text = row.get("AdditionalInformation")
                parsed_info = parse_reclamation_details(full_text)

                row["DeliveryDateText"] = parsed_info.get("ParsedDeliveryDate")
                row["DeterminationDateText"] = parsed_info.get("ParsedDeterminationDate")
                row["ParsedDescription"] = (
                    parsed_info.get("ParsedDescription") or full_text
                )

                processed_rows.append(row)

            except Exception as row_error:

                logger.error(f"Error processing complaint row: {str(row_error)}", exc_info=True)
                continue

        complaint_bins = []
        complaint_to_str_map = {}

        for row in processed_rows:
            complaint_guid = row.get("ComplaintGuid")
            if not complaint_guid:
                continue

            try:
                complaint_bin = guid_to_1c_bin(str(complaint_guid))
            except Exception:
                continue

            complaint_bins.append(complaint_bin)
            complaint_to_str_map[str(complaint_guid).lower().strip()] = complaint_bin

        latest_messages_map = {}

        if complaint_bins:
            all_messages = (
                ChatMessage.objects.filter(
                    related_object_id__in=complaint_bins,
                    is_notification=False
                )
                .order_by("-id")
                .values("related_object_id", "text")
            )

            for msg in all_messages:
                obj_id = msg["related_object_id"]

                if isinstance(obj_id, (bytes, bytearray)):
                    guid_str = bin_to_guid_1c(obj_id)
                else:
                    guid_str = str(obj_id)

                key = str(guid_str).lower().strip()
                if key not in latest_messages_map:
                    latest_messages_map[key] = msg["text"]

        for row in processed_rows:
            complaint_guid = row.get("ComplaintGuid")
            lookup_key = str(complaint_guid).lower().strip() if complaint_guid else None
            db_latest_message = latest_messages_map.get(lookup_key) if lookup_key else None

            row["FirstMessage"] = db_latest_message
            row["Message"] = db_latest_message

        total_duration = time.time() - start_time

        logger.info(f"ADMIN: Successfully processed {len(processed_rows)} complaints", extra={
            'tags': {
                'action': 'admin_get_all_complaints',
                'sql_duration': round(sql_duration, 3),
                'total_duration': round(total_duration, 3),
                'count': len(processed_rows)
            }
        })
            

        return JsonResponse({
            "status": "success",
            "data": processed_rows
        }, json_dumps_params={"ensure_ascii": False})
    
    except Exception as e:

        logger.error(f"ADMIN: Critical failure in complaints_view_all_by_month: {str(e)}", exc_info=True)
        return JsonResponse({
            "status": "error",
            "message": "Внутрішня помилка сервера при отриманні рекламацій"
        }, status=500)






@api_view(["GET"])
@permission_classes([IsAdminJWT | IsBranchesDirectorReadOnly])
def orders_view_all_by_month(request):
    """
    Повертає заявки на прорахунок і пов'язані замовлення
    відповідно до ролі авторизованого користувача.

    admin, director:
        усі активні дилери порталу;

    manager, region_manager:
        лише закріплені за користувачем дилери.

    GET-параметри:
        date_from — початок періоду у форматі YYYY-MM-DD;
        date_to   — завершення періоду у форматі YYYY-MM-DD.
    """
    start_time = time.time()

    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    requester_user_id = request.user.id
    scoped_user = request.user
    requester_role = (
        str(getattr(request.user, "role", "") or "")
        .strip()
        .lower()
    )
    scope_user_id = request.GET.get("scope_user_id")
    if scope_user_id:
        if requester_role not in {"admin", "director"}:
            return JsonResponse({"error": "Змінювати область KPI може лише адміністратор."}, status=403)
        try:
            scoped_user = CustomUser.objects.get(
                id=int(scope_user_id),
                is_active=True,
                role__in=("manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, CustomUser.DoesNotExist):
            return JsonResponse({"error": "Активного менеджера не знайдено."}, status=404)
        requester_user_id = scoped_user.id
    # GetOrdersMonthWithCalculations8 resolves branch_manager scope in SQL.
    scope_requester_ids = [scoped_user.id]
    dealer_group = request.GET.get("dealer_group")
    dealer_group = dealer_group.strip() if isinstance(dealer_group, str) else None
    if dealer_group == "":
        dealer_group = None

    if requester_role not in {"admin", "director"}:
        dealer_group = None

    date_from_str = request.GET.get("date_from")
    date_to_str = request.GET.get("date_to")

    if not date_from_str or not date_to_str:
        return JsonResponse(
            {
                "error": (
                    "Параметри date_from і date_to є обов'язковими. "
                    "Формат: YYYY-MM-DD."
                )
            },
            status=400,
        )

    date_from = django_parse_date(date_from_str)
    date_to = django_parse_date(date_to_str)

    if date_from is None or date_to is None:
        return JsonResponse(
            {
                "error": (
                    "Некоректний формат дати. "
                    "Використовуйте формат YYYY-MM-DD."
                )
            },
            status=400,
        )

    if date_from > date_to:
        return JsonResponse(
            {
                "error": (
                    "Дата початку періоду не може бути більшою "
                    "за дату завершення."
                )
            },
            status=400,
        )

    if request.GET.get("operational") == "1" and (date_to - date_from).days < 89:
        return JsonResponse({"error": "Виберіть період щонайменше 90 днів включно."}, status=400)

    logger.info(
        "Fetching orders with role-based contractor filtering",
        extra={
            "tags": {
                "action": "get_orders_info_all",
                "user_id": requester_user_id,
                "username": request.user.username,
                "role": requester_role,
                "date_from": str(date_from),
                "date_to": str(date_to),
                "dealer_group": dealer_group,
                "scope_requester_ids": scope_requester_ids,
            }
        },
    )

    try:
        rows = []
        with connection.cursor() as cursor:
            for scoped_requester_id in scope_requester_ids:
                execute_orders_sql(cursor,
                    f"""
                    EXEC [dbo].[{monthly_orders_procedure()}]
                        @RequesterUserID = %s,
                        @DateFrom = %s,
                        @DateTo = %s,
                        @DealerGroup = %s
                    """,
                    [
                        scoped_requester_id,
                        date_from,
                        date_to,
                        dealer_group,
                    ],
                )
                columns = [column[0] for column in cursor.description]
                rows.extend(
                    dict(zip(columns, row))
                    for row in cursor.fetchall()
                )

        if request.GET.get("with_calculation_only") == "1":
            rows = [
                row for row in rows
                if row.get("CalcID_GUID")
                and not str(row.get("OrderNumber") or "").strip().startswith(("34-", "70-"))
            ]

        rows = mark_posted_orders(rows)
        rows = exclude_export_dealers(
            [row for row in rows if str(row.get("DealerType") or "").strip().casefold() != "експорт"],
            "ContractorID",
        )
        unique_rows = {}
        for row in rows:
            def key_value(value):
                if isinstance(value, memoryview):
                    value = value.tobytes()
                if isinstance(value, bytearray):
                    value = bytes(value)
                return value
            row_key = (
                key_value(row.get("CalcID_GUID")),
                key_value(row.get("OrderID_GUID")),
                str(row.get("CalcNumber") or ""),
                str(row.get("OrderNumber") or ""),
            )
            unique_rows[row_key] = row
        rows = list(unique_rows.values())
        status_history = _order_status_history(rows) if any("OrderStatusSince" not in row for row in rows) else {}

        sql_duration = time.time() - start_time

        calcs_dict = {}

        for row in rows:
            try:
                calc_id = (
                    row.get("CalcID_GUID")
                    or row.get("ClientOrderNumber")
                    or row.get("OrderNumber")
                    or "default"
                )

                calc_constructions_count = int(
                    float(row.get("CalcConstructionsCount") or 0)
                )

                order_constructions_count = int(
                    float(row.get("ConstructionsCount") or 0)
                )

                calculation_date = (
                    row.get("CalcDate")
                    or row.get("CalculationDate")
                )

                order_date = row.get("OrderDate")

                if calc_id not in calcs_dict:
                    calcs_dict[calc_id] = {
                        "id": calc_id,
                        "number": (
                            row.get("CalcDealerNumber")
                            or row.get("CalcNumber")
                            or row.get("ClientOrderNumber")
                            or row.get("OrderNumber")
                            or ""
                        ),
                        "oneCNumber": row.get("CalcNumber") or "",
                "dealerNumber": row.get("CalcDealerNumber") or "",
                "webNumber": (
                            row.get("CalcDealerNumber")
                            or row.get("WebNumber")
                            or row.get("OrderNumber")
                            or ""
                        ),
                        "dateRaw": calculation_date,
                        "date": calculation_date,
                        "orders": [],
                        "dealer": row.get("Customer"),
                        "dealerId": bin_to_guid_1c(
                            row.get("ContractorID")
                        ),
                        "dealerType": row.get("DealerType"),
                        "dealerRegion": row.get("DealerRegion"),
                        "dealerFolder": row.get("DealerFolder"),
                        "isBranch": bool(row.get("IsBranch")),
                        "branchId": row.get("BranchID"),
                        "mainDealerUserId": row.get("MainDealerUserID"),
                        "constructionsQTY": calc_constructions_count,
                        "authorGuid": (
                            row.get("CalcAuthor_GUID")
                            or ""
                        ),
                        "authorName": (
                            row.get("CalcAuthorName")
                            or ""
                        ),
                        "recipient": (
                            row.get("Recipient")
                            or row.get("Customer")
                        ),
                        "recipientPhone": (
                            row.get("RecipientPhone")
                            or ""
                        ),
                        "recipientAdditionalInfo": (
                            row.get("RecipientAdditionalInfo")
                            or ""
                        ),
                        "deliveryAddresses": (
                            row.get("DeliveryAddresses")
                            or row.get("OrderAddress")
                            or ""
                        ),
                        "file": row.get("AllFileNames") or "",
                        "fileName": row.get("AllFileNames") or "",
                        "sourceComment": row.get("CalcComment") or "",
                        "message": row.get("Message"),
                        "manager": bin_to_guid_1c(
                            row.get("Manager")
                        ),
                        "raw_order_dates": (
                            [order_date]
                            if order_date
                            else []
                        ),
                        "currency": row.get("Currency") or "",
                        "status": _portal_order_stage(row.get("OrderStage")),
                    }

                elif order_date:
                    calcs_dict[calc_id][
                        "raw_order_dates"
                    ].append(order_date)

                # Заявка може існувати без прив'язаного замовлення.
                # У такому випадку не створюємо порожній order.
                has_order = bool(
                    row.get("OrderID_GUID")
                    or row.get("OrderNumber")
                )

                if not has_order or not row.get("_posted_order"):
                    continue

                order = {
                    "id": row.get("OrderID"),
                    "idGuid": row.get("OrderID_GUID"),
                    "number": row.get("OrderNumber") or "",
                    "additionalItemsQuantity": row.get("AdditionalItemsQuantity", 0),
                    "additionalItemsDetails": row.get("AdditionalItemsDetails", []),
                    "dateRaw": row.get("OrderDate"),
                    "date": row.get("OrderDate"),
                    "status": _portal_order_stage(row.get("OrderStage")),
                    "amount": float(
                        row.get("OrderSum") or 0
                    ),
                    "count": order_constructions_count,
                    "paid": float(
                        row.get("PaidAmount") or 0
                    ),
                    "planProductionMin": row.get(
                        "ProductionDateMin"
                    ),
                    "planProductionMax": row.get(
                        "ProductionDateMax"
                    ),
                    "factProductionMin": row.get(
                        "ProductionStartDateMin"
                    ),
                    "factProductionMax": row.get(
                        "ProductionStartDateMax"
                    ),
                    "factReadyMin": row.get(
                        "ProductionReadyDateMin"
                    ),
                    "factReadyMax": row.get(
                        "ProductionReadyDateMax"
                    ),
                    "realizationDate": row.get(
                        "SaleDate"
                    ),
                    "quantityRealized": float(
                        row.get("SoldQuantity") or 0
                    ),
                    "deliveryAddress": (
                        row.get("OrderAddress")
                        or row.get("DeliveryAddress")
                        or ""
                    ),
                    "planDelivery": row.get(
                        "PlannedDeliveryDate"
                    ),
                    "plannedDeliveryDateTime": row.get(
                        "PlannedDeliveryDateTime"
                    ),
                    "planDeparture": row.get(
                        "PlannedDepartureDate"
                    ),
                    "goodsInDelivery": int(
                        row.get("ItemsInDeliveryCount") or 0
                    ),
                    "arrivalTime": row.get(
                        "ArrivalTime"
                    ),
                    "routeStatus": row.get(
                        "RouteStatus"
                    ),
                    "organizationName": row.get(
                        "OrganizationName"
                    ),
                    "managerName": row.get(
                        "ManagerName"
                    ),
                    "createDate": row.get("CreateDate"),
                    "awaitingPaymentSince": row.get("AwaitingPaymentSince"),
                    "statusSince": row.get("OrderStatusSince") or (status_history.get(order_row_key(row)) if status_history else None),
                    "dateDelay": row.get(
                        "DateDelays"
                    ),
                    "currency": row.get("Currency") or "",
                }

                calcs_dict[calc_id]["orders"].append(order)

            except Exception as row_error:
                logger.error(
                    "Error processing order row: %s",
                    str(row_error),
                    exc_info=True,
                )
                continue

        calc_bins = []
        calc_to_str_map = {}

        for calc in calcs_dict.values():
            calc_id = calc.get("id")

            if not calc_id or calc_id == "default":
                continue

            try:
                if isinstance(calc_id, (bytes, bytearray)):
                    calc_bin = bytes(calc_id)
                    calc_guid_str = bin_to_guid_1c(calc_id)
                else:
                    calc_guid_str = str(calc_id)
                    calc_bin = guid_to_1c_bin(calc_guid_str)

                if calc_bin:
                    calc_bins.append(calc_bin)

                calc_to_str_map[calc_id] = calc_guid_str

            except Exception as conversion_error:
                logger.warning(
                    "Could not convert calculation ID %s: %s",
                    calc_id,
                    str(conversion_error),
                )

        latest_messages_map = {}
        first_messages_map = {}

        if calc_bins:
            all_messages = (
                ChatMessage.objects.filter(
                    related_object_id__in=calc_bins,
                    is_notification=False,
                )
                .order_by("-timestamp", "-id")
                .values(
                    "related_object_id",
                    "text",
                )
            )

            for message in all_messages:
                object_id = message["related_object_id"]

                if isinstance(
                    object_id,
                    (bytes, bytearray),
                ):
                    guid_str = bin_to_guid_1c(object_id)
                else:
                    guid_str = str(object_id)

                if not guid_str:
                    continue

                lookup_key = str(guid_str).lower().strip()

                if lookup_key not in latest_messages_map:
                    latest_messages_map[lookup_key] = (
                        message["text"]
                    )
                first_messages_map[lookup_key] = message["text"]

        formatted_calcs = []

        for calc in calcs_dict.values():
            orders = calc["orders"]

            status_counts = {}
            if not orders:
                calculation_status = calc.get("status") or "Новий"
                status_counts[calculation_status] = 1
            total_amount = 0.0
            total_paid = 0.0

            if (
                not calc["dateRaw"]
                and calc["raw_order_dates"]
            ):
                valid_order_dates = [
                    value
                    for value in calc["raw_order_dates"]
                    if value
                ]

                if valid_order_dates:
                    min_date = min(valid_order_dates)
                    calc["dateRaw"] = min_date
                    calc["date"] = min_date

            calc.pop("raw_order_dates", None)

            for order in orders:
                status = order["status"]

                if status:
                    status_counts[status] = (
                        status_counts.get(status, 0) + 1
                    )

                if (status != "Відмова"
                        and not str(order.get("number") or "").strip().startswith("34-")):
                    total_amount += order["amount"]
                    total_paid += order["paid"]

            calc["statuses"] = status_counts
            calc["orderCountInCalc"] = len(orders)

            # Не сумуємо кількість конструкцій замовлень.
            # Повертаємо CalcConstructionsCount із заявки як є.
            calc["constructionsCount"] = (
                calc["constructionsQTY"]
            )

            calc["amount"] = total_amount
            calc["debt"] = max(
                sum(
                    order["amount"] - order["paid"]
                    for order in orders
                    if order["status"] != "Відмова"
                    and not str(order.get("number") or "").strip().startswith("34-")
                ),
                0,
            )

            calc_id = calc.get("id")
            calc_guid_str = calc_to_str_map.get(calc_id)

            lookup_key = (
                calc_guid_str.lower().strip()
                if calc_guid_str
                else None
            )

            db_latest_message = (
                latest_messages_map.get(lookup_key)
                if lookup_key
                else None
            )

            if (
                db_latest_message
                and str(db_latest_message).strip()
            ):
                calc["message"] = db_latest_message

            calc["firstMessage"] = first_messages_map.get(lookup_key)

            formatted_calcs.append(calc)

        formatted_calcs = attach_calculation_metadata(attach_34_order_bindings(formatted_calcs))

        total_duration = time.time() - start_time

        logger.info(
            "ADMIN: Successfully processed %s calculations "
            "for period %s — %s",
            len(formatted_calcs),
            date_from,
            date_to,
            extra={
                "tags": {
                    "action": "admin_get_orders_by_date_range",
                    "date_from": str(date_from),
                    "date_to": str(date_to),
                    "sql_duration": round(sql_duration, 3),
                    "total_duration": round(
                        total_duration,
                        3,
                    ),
                    "rows_count": len(rows),
                    "calcs_count": len(formatted_calcs),
                }
            },
        )

        return JsonResponse(
            {
                "status": "success",
                "data": {
                    "calculation": formatted_calcs,
                    **({"dealer_activity": _operational_dealer_activity(scoped_user, dealer_group)}
                       if request.GET.get("operational") == "1" else {}),
                },
            },
            json_dumps_params={
                "ensure_ascii": False,
            },
            safe=False,
        )

    except Exception as error:
        logger.error(
            "ADMIN: Critical failure in "
            "orders_view_all_by_date_range: %s",
            str(error),
            exc_info=True,
        )

        return JsonResponse(
            {
                "error": "Внутрішня помилка сервера",
            },
            status=500,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def download_order_file(request, order_guid, file_guid):
    if request.GET.get("show_order_label") != "1":
        return _download_order_file_content(request, order_guid, file_guid)

    try:
        ensure_order_action_access(request, order_guid)
    except PermissionError as error:
        return Response({"detail": str(error)}, status=403)
    response = _download_order_file_content(request, order_guid, file_guid)
    if response.status_code != 200 or not response.get("Content-Type", "").startswith("application/pdf"):
        return response

    order_id = guid_to_1c_bin(order_guid)
    quantity = posted_order_quantities([order_id]).get(order_id, 0)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT Номер, БВ_КоличествоКонструкций FROM [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] WHERE Ссылка=%s",
            [order_id],
        )
        row = cursor.fetchone()
    if not row:
        return response

    constructions = int(row[1] or 0)
    counts = f"{constructions}" if constructions > 0 else ""
    if quantity > 0:
        counts += f"+{quantity:g}"
    if not counts:
        return response

    from .order_pdf_label import add_order_pdf_label

    if response.streaming:
        try:
            content = b"".join(response.streaming_content)
        finally:
            response.close()
    else:
        content = response.content
    try:
        content = add_order_pdf_label(content, f"{row[0].strip()}({counts})")
    except Exception:
        logger.warning("Could not label order PDF", exc_info=True)

    headers = {key: value for key, value in response.items() if key.lower() != "content-length"}
    return HttpResponse(content, headers=headers)

def safe_float(v):
    import math
    try:
        number = float(v.strip().replace(",", ".") if isinstance(v, str) else v)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def coordinate_text(value):
    from decimal import Decimal
    number = safe_float(value)
    return format(Decimal(str(number)), 'f') if number is not None else None


def build_address_name(addr: dict | None) -> str:
    """Build the delivery address sent to 1C in the address's own script."""
    if not isinstance(addr, dict):
        return ""

    values = " ".join(
        str(addr.get(key) or "")
        for key in ("region", "district", "city", "street", "house", "apartment", "entrance", "floor")
    )
    is_latin_address = (
        any(("A" <= ch <= "Z") or ("a" <= ch <= "z") for ch in values)
        and not any("\u0400" <= ch <= "\u052F" for ch in values)
    )

    if is_latin_address:
        fields = (
            ("Region ", "region", ""),
            ("District ", "district", ""),
            ("City ", "city", ""),
            ("Street ", "street", ""),
            ("Building ", "house", ""),
            ("Apartment ", "apartment", ""),
            ("Entrance ", "entrance", ""),
            ("Floor ", "floor", ""),
        )
    else:
        fields = (
            ("", "region", ""),
            ("", "district", " \u0440\u0430\u0439\u043e\u043d"),
            ("\u043c. ", "city", ""),
            ("\u0432\u0443\u043b. ", "street", ""),
            ("\u0431\u0443\u0434. ", "house", ""),
            ("\u043a\u0432. ", "apartment", ""),
            ("\u043f\u0456\u0434'\u0457\u0437\u0434 ", "entrance", ""),
            ("\u043f\u043e\u0432\u0435\u0440\u0445 ", "floor", ""),
        )

    parts = []
    for prefix, key, suffix in fields:
        value = addr.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(f"{prefix}{value.strip()}{suffix}")

    return ", ".join(parts)

def get_file_extension(file_name: str | None, default_ext: str = "BIN") -> str:
    if not file_name:
        return default_ext

    ext = os.path.splitext(file_name)[1]

    if not ext:
        return default_ext

    return ext.replace(".", "").upper()


from django.utils import timezone

def get_current_time_kyiv():
    return timezone.localtime(timezone.now()).isoformat()


def build_1c_payload(
    *,
    order_number,
    items_count,
    comment,
    contractor_guid,
    delivery_address_guid=None,
    delivery_address_coordinates=None,
    delivery_is_pickup=False,
    delivery_address_is_default=None,
    client_address: dict | None = None,
    file_name=None,
    file_b64=None,
    photos=None,
    audio=None,
):
    if photos is None:
        photos = []

    all_files = []

    if file_b64:
        actual_file_name = file_name or f"order_{order_number}.bin"
        file_ext = get_file_extension(actual_file_name)

        all_files.append({
            "fileName": actual_file_name,
            "fileDataB64": file_b64,
            "fileExtension": file_ext,
            "fileDataType": "Calculation"
        })

    for p in photos:
        photo_name = p.get("fileName") or "photo.jpg"
        photo_ext = get_file_extension(photo_name, "JPG")

        all_files.append({
            "fileName": photo_name,
            "fileDataB64": p["fileDataB64"],
            "fileExtension": photo_ext,
            "fileDataType": "Photo"
        })

    for recording in audio or ():
        all_files.append({
            "fileName": recording["fileName"],
            "fileDataB64": recording["fileDataB64"],
            "fileExtension": get_file_extension(recording["fileName"]),
            "fileDataType": "Calculation",
        })

    payload = {
        "calculations": [
            {
                "createdAt": get_current_time_kyiv(),
                "calculationNumber": order_number,
                "itemsCount": int(items_count),
                "comment": comment or "",
                "kontragentGUID": str(contractor_guid) if contractor_guid is not None else "",
                "authorGUID": str(contractor_guid) if contractor_guid is not None else "",
                "file": all_files,
                "orders": [],
            }
        ]
    }

    calc = payload["calculations"][0]

    if delivery_is_pickup:
        calc["address"] = {
            "addressGUID": None,
            "addressName": "Самовивіз",
            "addressCoordinates": {"lat": None, "lng": None},
            "addressAdditionalInfo": "",
        }
    elif delivery_address_guid:
        coords = delivery_address_coordinates or {}

        calc["address"] = {
            "addressGUID": str(delivery_address_guid),
            "addressCoordinates": {
                "lat": safe_float(coords.get("lat")),
                "lng": safe_float(coords.get("lng")),
            },
        }
        if delivery_address_is_default is False:
            calc["recipient"] = {"recipientName": "", "recipientPhone": "", "recipientAddionalInformation": "⚠️ !!! [ УВАГА ] !!! === ЗМІНЕНО ОСНОВНИЙ СКЛАД ==="}

    elif client_address:
        address_name = build_address_name(client_address)

        calc["address"] = {
            "addressGUID": None,
            "addressName": address_name,
            "addressCoordinates": {
                "lat": coordinate_text(client_address.get("lat")),
                "lng": coordinate_text(client_address.get("lng")),
            },
            "addressAdditionalInfo": client_address.get("note") or "",
            "craneDelivery": client_address.get("wants_crane_delivery") is True,
        }

        calc["recipient"] = {
            "recipientName": client_address.get("full_name"),
            "recipientPhone": client_address.get("phone"),
            "recipientAddionalInformation": client_address.get("extra_info", "") or "",
        }

    return payload


def build_1c_update_payload(
    *,
    calculation_guid,
    order_number=None,
    items_count=None,
    comment=None,
    delivery_address_guid=None,
    delivery_address_coordinates=None,
    delivery_is_pickup=False,
    delivery_address_is_default=None,
    client_address: dict | None = None,
    file_name=None,
    file_b64=None,
    photos=None,
    include_order_number=False,
    include_items_count=False,
    include_comment=False,
    include_address=False,
    include_recipient=False,
):
    if photos is None:
        photos = []

    payload = {
        "calculations": [
            {
                "calculationGUID": str(calculation_guid),
            }
        ]
    }

    calc = payload["calculations"][0]

    if include_order_number:
        calc["calculationNumber"] = order_number or ""

    if include_items_count and items_count is not None:
        calc["itemsCount"] = int(items_count)

    if include_comment:
        calc["comment"] = comment or ""

    all_files = []

    if file_b64:
        actual_file_name = file_name or f"calculation_{calculation_guid}.bin"
        file_ext = get_file_extension(actual_file_name)
        all_files.append({
            "fileName": actual_file_name,
            "fileDataB64": file_b64,
            "fileExtension": file_ext,
            "fileDataType": "Calculation"
        })

    for photo in photos:
        photo_name = photo.get("fileName") or "photo.jpg"
        photo_ext = get_file_extension(photo_name, "JPG")
        all_files.append({
            "fileName": photo_name,
            "fileDataB64": photo["fileDataB64"],
            "fileExtension": photo_ext,
            "fileDataType": "Photo"
        })

    if all_files:
        calc["file"] = all_files

    if include_address and delivery_is_pickup:
        calc["address"] = {
            "addressGUID": None,
            "addressName": "Самовивіз",
            "addressCoordinates": {"lat": None, "lng": None},
            "addressAdditionalInfo": "",
        }
    elif include_address and delivery_address_guid:
        coords = delivery_address_coordinates or {}

        calc["address"] = {
            "addressGUID": str(delivery_address_guid),
            "addressCoordinates": {
                "lat": safe_float(coords.get("lat")),
                "lng": safe_float(coords.get("lng")),
            },
        }
        if delivery_address_is_default is False:
            calc["recipient"] = {"recipientName": "", "recipientPhone": "", "recipientAddionalInformation": "⚠️ !!! [ УВАГА ] !!! === ЗМІНЕНО ОСНОВНИЙ СКЛАД === "}
    elif include_address and client_address:
        address_name = build_address_name(client_address)

        calc["address"] = {
            "addressGUID": None,
            "addressName": address_name,
            "addressCoordinates": {
                "lat": coordinate_text(client_address.get("lat")),
                "lng": coordinate_text(client_address.get("lng")),
            },
            "addressAdditionalInfo": client_address.get("note") or "",
            "craneDelivery": client_address.get("wants_crane_delivery") is True,
        }

        if include_recipient:
            calc["recipient"] = {
                "recipientName": client_address.get("full_name"),
                "recipientPhone": client_address.get("phone"),
                "recipientAddionalInformation": client_address.get("extra_info", "") or "",
            }

    return payload

def extract_calculation_guid(result) -> str | None:
    if not isinstance(result, dict):
        return None

    results = result.get("results")

    if not isinstance(results, list) or not results:
        return None

    first = results[0]
    if not isinstance(first, dict):
        return None

    return first.get("calculationGUID")





# @extend_schema(
#     summary="Створення прорахунку та відправка в 1С",
#     description=(
#         "Створює новий прорахунок та відправляє його в 1С.\n\n"
#         " **Формат:** JSON (без multipart)\n"
#         " **Файл:** base64\n\n"
#         " **Доступ:**\n"
#         "- JWT (portal)\n"
#         "- 1C API key\n\n"
#         " Контрагент:\n"
#         "- admin / manager → передається в payload\n"
#         "- dealer / api key → визначається автоматично"
#     ),
#     request=inline_serializer(
#         name="CreateCalculationRequest",
#         fields={
#             "contractor_guid": serializers.UUIDField(
#                 required=False,
#                 allow_null=True,
#                 help_text="GUID контрагента (тільки для admin)"
#             ),
#             "order_number": serializers.CharField(),
#             "items_count": serializers.IntegerField(),
#             "delivery_address_guid": serializers.UUIDField(
#                 required=False,
#                 allow_null=True
#             ),
#             "comment": serializers.CharField(
#                 required=False,
#                 allow_blank=True
#             ),
#             "file": inline_serializer(
#                 name="CalculationFile",
#                 fields={
#                     "fileName": serializers.CharField(),
#                     "fileDataB64": serializers.CharField(),
#                 }
#             ),
#         }
#     ),
#     responses={201: ..., 400: ...},
#     tags={"order"}
# )
# class CreateCalculationViewSet(viewsets.ViewSet):


#     permission_classes = [IsAuthenticatedOr1CApiKey]

        
        
#     def _send_to_1c(self, payload: dict) -> dict:


#         start_time = time.time()
#         query_type = payload.get('Query', 'Unknown')
        
#         # logger.info(f"Sending request to 1C", extra={'tags': {'query': query_type}})
#         try:
#             auth_raw = f"{settings.ONE_C_USER}:{settings.ONE_C_PASSWORD}"
#             auth_b64 = base64.b64encode(auth_raw.encode("utf-8")).decode("ascii")

#             response = requests.post(
#                 settings.ONE_C_URL,
 
#                 json=payload,
#                 headers={
#                     "Content-Type": "application/json; charset=utf-8",
#                     "Accept": "application/json",
#                     "Authorization": f"Basic {auth_b64}",
#                     "Query": "CreateCalculation"
#                 },
#                 timeout=30,
#                 verify=settings.ONE_C_VERIFY_SSL,
#             )


#             duration = time.time() - start_time
#             logger.info(f"1C Response received", extra={
#                 'tags': {
#                     'service': '1c-api', 
#                     'duration_sec': duration,
#                     'status_code': response.status_code
#                 }
#             })



#             response.raise_for_status()
#             return response.json()

#         except Exception as e:
#             logger.error("1C Integration Failed", exc_info=True)
#             raise
#
#
class CreateCalculationViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticatedOr1CApiKey]
    create_serializer_class = CalculationCreateSerializer

    def get_idempotency_key(self, request):
        return request.headers.get("Idempotency-Key")

    def get_one_c_url(self):
        return settings.ONE_C_URL

    def get_one_c_credentials(self):
        return settings.ONE_C_USER, settings.ONE_C_PASSWORD

    def _send_to_1c(self, payload: dict) -> dict:
        start_time = time.time()
        calculation = (payload.get("calculations") or [{}])[0]
        files = calculation.get("file") or []
        logger.info("CreateCalculation sending request to 1C", extra={
            "tags": {
                "action": "create_calculation",
                "stage": "send_to_1c",
                "order_number": calculation.get("calculationNumber"),
                "contractor_guid": calculation.get("kontragentGUID"),
                "items_count": calculation.get("itemsCount"),
                "photos_count": sum(1 for item in files if item.get("fileDataType") == "Photo"),
                "has_client_address": bool(calculation.get("recipient")),
                "has_delivery_address_guid": bool((calculation.get("address") or {}).get("addressGUID")),
            }
        })
        try:
            auth_user, auth_password = self.get_one_c_credentials()
            auth_raw = f"{auth_user}:{auth_password}"
            auth_b64 = base64.b64encode(auth_raw.encode("utf-8")).decode("ascii")
            response = requests.post(
                self.get_one_c_url(),
                json=payload,
                headers={
                    "Content-Type": "application/json; charset=utf-8",
                    "Accept": "application/json",
                    "Authorization": f"Basic {auth_b64}",
                    "Query": "CreateCalculation",
                },
                timeout=30,
                verify=settings.ONE_C_VERIFY_SSL,
                hooks={"response": log_1c_response},
            )

            duration = time.time() - start_time
            response_text = (response.text or "")[:2000]
            logger.info("CreateCalculation response received from 1C", extra={
                "tags": {
                    "action": "create_calculation",
                    "stage": "response_from_1c",
                    "service": "1c-api",
                    "duration_sec": round(duration, 4),
                    "status_code": response.status_code,
                    "order_number": calculation.get("calculationNumber"),
                }
            })
            if not response.ok:
                logger.error("CreateCalculation 1C request rejected", extra={
                    "tags": {
                        "service": "1c-api",
                        "action": "create_calculation",
                        "http_status": response.status_code,
                        "response_text": response_text,
                        "order_number": calculation.get("calculationNumber"),
                        "has_client_address": bool(calculation.get("recipient")),
                    }
                })
                raise ValidationError({
                    "detail": "Відповідь 1С містить помилку",
                    "query": "CreateCalculation",
                    "status_code": response.status_code,
                    "response_text": response_text,
                })
            return response.json()

        except ValidationError:
            raise
        except requests.exceptions.RequestException as exc:
            from utils.portal_error_alerts import report_calculation_connection_failure

            report_calculation_connection_failure()
            one_c_response = getattr(exc, "response", None)
            response_status = getattr(one_c_response, "status_code", None)
            response_text = (getattr(one_c_response, "text", "") or "")[:2000]
            logger.error("CreateCalculation 1C connection failed", exc_info=True, extra={
                "tags": {
                    "service": "1c-api",
                    "action": "create_calculation",
                    "http_status": response_status,
                    "response_text": response_text,
                }
            })
            raise ValidationError({
                "detail": "Помилка з’єднання з 1С",
                "query": "CreateCalculation",
                "status_code": response_status,
                "response_text": response_text,
            })
        except ValueError as exc:
            logger.error("CreateCalculation 1C returned invalid JSON", exc_info=True)
            raise ValidationError({
                "detail": "1С повернула некоректну відповідь",
                "query": "CreateCalculation",
            })

    def resolve_creation_contractor(self, request):
        return resolve_contractor(
            request,
            allow_admin=True,
            admin_param="contractor_guid",
            elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
        )

    @extend_schema(
        summary="Створення прорахунку та відправка в 1С",
        description=(
            "Створює новий прорахунок та відправляє його в 1С разом із супутніми файлами та фото.\n\n"
            " **Формат:** JSON (без multipart)\n"
            " **Файли та фото:** Передаються масивом об'єктів з Base64-кодуванням даних.\n\n"
            " **Доступ:**\n"
            "- JWT (portal)\n"
            "- 1C API key\n\n"
            " Контрагент:\n"
            "- admin / manager → передається в payload (можна вказати contractor_guid)\n"
            "- dealer / api key → визначається автоматично"
        ),
        # Використовуємо реальний серіалізатор, Swagger сам згенерує схему для file та photos[]
        request=CalculationCreateSerializer,
        responses={
            201: {
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "calculation_guid": {"type": "string", "format": "uuid"},
                    "payload_sent_to_1c": {"type": "object"},
                    "result_1c": {"type": "object"}
                }
            },
            400: {"description": "Помилка валідації вхідних даних або відмова 1С"}
        },
        tags=["order"]
    )
    def create(self, request):
        serializer = self.create_serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            contractor_bin, contractor_guid = self.resolve_creation_contractor(request)
        except (ValueError, PermissionError) as e:
            logger.warning(f"Access denied for create calculation: {str(e)}", extra={
                "tags": {
                    "action": "create_calculation",
                    "status": "forbidden"
                }
            })
            return Response(
                {"error": str(e)},
                status=status.HTTP_403_FORBIDDEN
            )


        file = data.get("file") or {}
        photos = data.get("photos", []) 

      
        payload = build_1c_payload(
            order_number=data.get("order_number", ""),
            items_count=data["items_count"],
            comment=data.get("comment", ""),
            contractor_guid=contractor_guid,
            delivery_address_guid=data.get("delivery_address_guid"),
            delivery_address_coordinates=data.get("delivery_address_coordinates"),
            delivery_is_pickup=data.get("delivery_is_pickup", False),
            delivery_address_is_default=data.get("delivery_address_is_default"),
            client_address=data.get("client_address"),
            file_name=file.get("fileName"),
            file_b64=file.get("fileDataB64"),
            photos=photos,
            audio=data.get("audio"),  
        )


        idempotency_record = None
        idempotency_key = self.get_idempotency_key(request)
        logger.info("CreateCalculation request validated", extra={
            "tags": {
                "action": "create_calculation",
                "stage": "validated",
                "user": getattr(request.user, "username", "api_key_user"),
                "order_number": data.get("order_number", ""),
                "contractor_guid": str(contractor_guid),
                "items_count": data["items_count"],
                "photos_count": len(photos),
                "has_idempotency_key": bool(idempotency_key),
            }
        })
        if idempotency_key:
            try:
                parsed_key = uuid.UUID(idempotency_key)
            except (TypeError, ValueError):
                logger.warning("CreateCalculation received invalid idempotency key", extra={
                    "tags": {"action": "create_calculation", "stage": "idempotency_check", "status": "invalid_key"}
                })
                return Response(
                    {"error": "Invalid Idempotency-Key"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            payload_hash = calculation_idempotency_payload_hash(payload)
            idempotency_record, created = CalculationIdempotencyRecord.objects.get_or_create(
                idempotency_key=parsed_key,
                defaults={"payload_hash": payload_hash, "status": "sending"},
            )
            if created:
                logger.info("CreateCalculation idempotency record created", extra={
                    "tags": {
                        "action": "create_calculation", "stage": "idempotency_check", "status": "new",
                        "idempotency_key": str(parsed_key), "order_number": data.get("order_number", ""),
                    }
                })
            else:
                logger.info("CreateCalculation duplicate idempotency key received", extra={
                    "tags": {
                        "action": "create_calculation", "stage": "idempotency_check", "status": idempotency_record.status,
                        "idempotency_key": str(parsed_key), "order_number": data.get("order_number", ""),
                    }
                })
                if idempotency_record.status == "succeeded" and idempotency_record.response_body:
                    if idempotency_record.payload_hash != payload_hash:
                        logger.warning("CreateCalculation idempotency key reused after success with different payload", extra={
                            "tags": {"action": "create_calculation", "stage": "idempotency_check", "status": "payload_conflict", "idempotency_key": str(parsed_key)}
                        })
                        return Response(
                            {"error": "Idempotency-Key is already used for another request"},
                            status=status.HTTP_409_CONFLICT,
                        )
                    logger.info("CreateCalculation returning saved idempotent response", extra={
                        "tags": {"action": "create_calculation", "stage": "idempotency_replay", "idempotency_key": str(parsed_key), "calculation_guid": str(idempotency_record.calculation_guid)}
                    })
                    return Response(idempotency_record.response_body, status=status.HTTP_201_CREATED)

                if idempotency_record.status in {"uncertain", "failed"}:
                    # A failed 1C attempt is safe to submit again with the
                    # same key. The new request may have a refreshed createdAt.
                    idempotency_record.payload_hash = payload_hash
                    idempotency_record.status = "sending"
                    idempotency_record.last_error = ""
                    idempotency_record.save(
                        update_fields=["payload_hash", "status", "last_error", "updated_at"]
                    )
                    logger.info("CreateCalculation retrying failed idempotent request", extra={
                        "tags": {"action": "create_calculation", "stage": "idempotency_replay", "status": "retry", "idempotency_key": str(parsed_key)}
                    })
                else:
                    logger.warning("CreateCalculation duplicate request blocked because it is still sending", extra={
                        "tags": {"action": "create_calculation", "stage": "idempotency_replay", "status": idempotency_record.status, "idempotency_key": str(parsed_key)}
                    })
                    return Response(
                        {"error": "This calculation request is already being processed"},
                        status=status.HTTP_409_CONFLICT,
                    )

        def reject_duplicate(body, status_code):
            if idempotency_record:
                idempotency_record.status = "failed"
                idempotency_record.last_error = body.get("error", "")
                idempotency_record.save(update_fields=["status", "last_error", "updated_at"])
            return Response(body, status=status_code)

        try:
            identity = uploaded_zkz_identity(data.get("file") or {})
            if identity and not data.get("duplicate_zkz_confirmed"):
                duplicates = find_zkz_duplicates(contractor_bin, *identity)
                if duplicates["matches"] or duplicates["unchecked"]:
                    return reject_duplicate({"code": "duplicate_zkz", "error": "Перевірте можливу повторну заявку.", **duplicates}, 409)
        except ValueError as exc:
            return reject_duplicate({"error": str(exc)}, 400)
        except Exception:
            return reject_duplicate({"error": "Не вдалося перевірити дублювання .zkz. Спробуйте ще раз."}, 503)

        try:
            result = self._send_to_1c(payload)
        except ValidationError as exc:
            if idempotency_record:
                idempotency_record.status = "uncertain"
                idempotency_record.last_error = str(exc)[:1000]
                idempotency_record.save(update_fields=["status", "last_error", "updated_at"])
            logger.error("CreateCalculation 1C request failed", exc_info=True, extra={
                "tags": {"action": "create_calculation", "stage": "send_to_1c", "status": "error", "order_number": data.get("order_number", "")}
            })
            return Response(
                {
                    "error": "Не вдалося створити прорахунок в 1С. Спробуйте повторити запит.",
                    "details_from_1c": getattr(exc, "message_dict", None) or getattr(exc, "messages", None) or str(exc),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except Exception as exc:
            if idempotency_record:
                idempotency_record.status = "uncertain"
                idempotency_record.last_error = str(exc)[:1000]
                idempotency_record.save(update_fields=["status", "last_error", "updated_at"])
            logger.error("CreateCalculation 1C request failed", exc_info=True, extra={
                "tags": {"action": "create_calculation", "stage": "send_to_1c", "status": "error", "order_number": data.get("order_number", "")}
            })
            raise

        if not result.get("success", True):
            if idempotency_record:
                idempotency_record.status = "failed"
                idempotency_record.last_error = str(result)[:1000]
                idempotency_record.save(update_fields=["status", "last_error", "updated_at"])
            logger.error("1C returned error", extra={
                "tags": {"service": "1c", "status": "error"}
            })
            raise ValidationError({
                "detail": "1С повернула помилку",
                "1c_response": result,
                "payload_sent_to_1c": payload,
            })
        
        calculation_guid = extract_calculation_guid(result)

        if not calculation_guid:
            logger.error("Missing calculation GUID from 1C response", extra={
                "tags": {"service": "1c", "error": "missing_guid"}
            })
            raise ValidationError({
                "detail": "1С не повернула calculationGUID",
                "1c_response": result,
            })

      
        try:
            calculation_bin = guid_to_1c_bin(str(calculation_guid))
            main_manager_bin = get_contractor_main_manager_bin(contractor_bin)
            final_recipient = main_manager_bin if main_manager_bin else contractor_bin
            
            comment_text = data.get("comment")
            comment_text = comment_text.strip() if comment_text else None

            if comment_text:
                ChatMessage.objects.create(
                    chat_id=f"1_{calculation_guid}", 
                    related_object_id=calculation_bin,
                    author=contractor_bin,                      
                    recipient=final_recipient,               
                    text=comment_text, 
                    is_read=False,
                    is_sent_vtg=True,
                    is_notification=False,
                    transaction_type_id=1 
                )
        except Exception as e:
            import traceback
            logger.error(f"Помилка створення ChatMessage для GUID {calculation_guid}: {str(e)}")
            logger.error(traceback.format_exc())

        logger.info("CreateCalculation END", extra={
            "tags": {
                "action": "create_calculation",
                "stage": "end",
                "calculation_guid": str(calculation_guid),
                "contractor_guid": str(contractor_guid)
            }
        })

        response_data = {
            "success": True,
            "calculation_guid": result.get("calculationGUID"),
            "payload_sent_to_1c": payload,
            "result_1c": result,
        }
        if idempotency_record:
            idempotency_record.status = "succeeded"
            idempotency_record.calculation_guid = calculation_guid
            idempotency_record.response_body = response_data
            idempotency_record.save(
                update_fields=["status", "calculation_guid", "response_body", "updated_at"]
            )
            logger.info("CreateCalculation idempotency record completed", extra={
                "tags": {"action": "create_calculation", "stage": "completed", "idempotency_key": str(idempotency_record.idempotency_key), "calculation_guid": str(calculation_guid)}
            })
        return Response(response_data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Оновлення прорахунку до формування замовлень",
    description=(
        "Оновлює прорахунок у 1С, якщо на його основі ще не сформовані замовлення.\n\n"
        "Фронтенд надсилає той самий набір полів, що і при створенні, але основний файл є необов'язковим."
    ),
    request=CalculationUpdateSerializer,
    responses={
        200: {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "calculation_guid": {"type": "string", "format": "uuid"},
                "payload_sent_to_1c": {"type": "object"},
                "result_1c": {"type": "object"}
            }
        },
        400: {"description": "Помилка валідації або відмова 1С"}
    },
    tags=["order"]
)
class UpdateCalculationView(APIView):
    permission_classes = [IsAuthenticatedOr1CApiKey]

    def post(self, request, calculation_guid):
        serializer = CalculationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "wants_crane_delivery" in data:
            return Response(
                {"success": False, "error": "Для зміни доставки краном-маніпулятором передайте клієнтську адресу й чинну примітку в client_address."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_data = request.data

        include_order_number = "order_number" in raw_data
        include_items_count = "items_count" in raw_data
        include_comment = "comment" in raw_data
        include_address = (
            "delivery_address_guid" in raw_data
            or "delivery_address_coordinates" in raw_data
            or "client_address" in raw_data
            or "delivery_is_pickup" in raw_data
            or "delivery_address_is_default" in raw_data
        )
        include_recipient = "client_address" in raw_data
        include_file = "file" in raw_data
        include_photos = "photos" in raw_data

        try:
            contractor_bin, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_403_FORBIDDEN,
            )

        file_data = (data.get("file") or {}) if include_file else {}
        photos = data.get("photos", []) if include_photos else []

        payload = build_1c_update_payload(
            calculation_guid=calculation_guid,
            order_number=data.get("order_number"),
            items_count=data.get("items_count"),
            comment=data.get("comment"),
            delivery_address_guid=data.get("delivery_address_guid"),
            delivery_address_coordinates=data.get("delivery_address_coordinates"),
            delivery_is_pickup=data.get("delivery_is_pickup", False),
            delivery_address_is_default=data.get("delivery_address_is_default"),
            client_address=data.get("client_address"),
            file_name=file_data.get("fileName"),
            file_b64=file_data.get("fileDataB64"),
            photos=photos,
            include_order_number=include_order_number,
            include_items_count=include_items_count,
            include_comment=include_comment,
            include_address=include_address,
            include_recipient=include_recipient,
        )

        if len(payload["calculations"][0].keys()) == 1:
            return Response(
                {
                    "success": False,
                    "error": "Не передано жодного поля для оновлення.",
                },
                status=status.HTTP_200_OK,
            )

        try:
            auth_raw = f"{settings.ONE_C_USER}:{settings.ONE_C_PASSWORD}"
            auth_b64 = base64.b64encode(auth_raw.encode("utf-8")).decode("ascii")

            response = requests.post(
                settings.ONE_C_URL,
                json=payload,
                headers={
                    "Content-Type": "application/json; charset=utf-8",
                    "Accept": "application/json",
                    "Authorization": f"Basic {auth_b64}",
                    "Query": "UpdateCalculation"
                },
                timeout=30,
                verify=settings.ONE_C_VERIFY_SSL,
                hooks={"response": log_1c_response},
            )
            response.raise_for_status()
            result = response.json()
        except Exception as exc:
            logger.error(
                "1C Integration Failed during update_calculation",
                exc_info=True,
                extra={
                    "tags": {
                        "service": "1c-api",
                        "action": "update_calculation",
                        "calculation_guid": str(calculation_guid),
                        "contractor_guid": str(contractor_guid),
                    }
                },
            )
            raise exc

        results = result.get("results")
        first_result = results[0] if isinstance(results, list) and results else None
        if not isinstance(first_result, dict):
            first_result = {}
        if result.get("success") is False or first_result.get("success") is False:
            return Response(
                {
                    "success": False,
                    "error": result.get("error") or first_result.get("error") or "1С повернула помилку під час оновлення прорахунку",
                    "result_1c": result,
                    "payload_sent_to_1c": payload,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {
                "success": True,
                "calculation_guid": str(calculation_guid),
                "payload_sent_to_1c": payload,
                "result_1c": result,
            },
            status=status.HTTP_200_OK,
        )



@extend_schema(
    summary="Адреси дилера (доставка / юридичні)",
    description=(
        "Повертає список **адрес дилера** (доставка та/або юридичні).\n\n"
        " Дані беруться з SQL-процедури **dbo.GetDealerAddresses**.\n\n"
        " **Доступ:**\n"
        "- JWT:\n"
        "  - admin   → можуть передати contractor\n"
        "  - customer / dealer → тільки свій контрагент\n"
        "- 1C API Key → автоматично по UserId1C\n\n"
        " **Параметри:**\n"
        "- `contractor` — GUID контрагента (обовʼязково ТІЛЬКИ для admin)"
    ),
    parameters=[
        OpenApiParameter(
            name="contractor",
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            description="GUID контрагента (тільки для admin )",
            required=False,
        ),
    ],
    tags=["Dealer information"],
    auth=[
        {"jwtAuth": []},
        {"ApiKeyAuth": []},
    ],
)
@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticatedOr1CApiKey])
@safe_view
def get_dealer_addresses(request):
    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "api_key_user"

    own_profile = getattr(request.user, "role", "") in ("customer", "internal_dealer")
    phone_only = request.method == "PATCH" or request.query_params.get("phone_only") == "1"
    if phone_only and (
        request.auth == "1C_API_KEY"
        or not own_profile and getattr(request.user, "role", "") not in (
            "admin", "director", "manager", "region_manager", "branch_manager", "branches_director",
        )
    ):
        return Response({"detail": "Недостатньо прав для роботи з телефоном дилера."}, status=403)

    elevated_roles = ("admin", "manager", "region_manager", "branch_manager", "branches_director")
    if phone_only:
        elevated_roles += ("director",)
    contractor_bin, contractor_guid = resolve_contractor(
        request,
        allow_admin=True,
        admin_param="contractor",
        elevated_roles=elevated_roles,
    )

    # logger.info(f"Fetching addresses for contractor", extra={
    #     'tags': {
    #         'action': 'get_dealer_addresses',
    #         'contractor': contractor_guid,
    #         'user': user_name
    #     }
    # })

    try:
        if phone_only:
            accounts = CustomUser.objects.filter(
                user_id_1C=contractor_bin,
                is_active=True,
                role__in=("customer", "internal_dealer"),
            ).order_by("id")
            if own_profile:
                accounts = accounts.filter(pk=request.user.pk)
            account = accounts.exclude(phone_number__isnull=True).exclude(phone_number="").first()
            if request.method == "PATCH":
                phone = str(request.data.get("phone") or "").strip()
                if not re.fullmatch(r"\+380[0-9]{9}", phone):
                    return Response({"detail": "Вкажіть номер у форматі +380XXXXXXXXX."}, status=400)
                account = account or accounts.first()
                if account is None:
                    return Response({"detail": "Активного профілю дилера не знайдено."}, status=404)
                account.phone_number = phone
                account.save(update_fields=["phone_number", "update_time"])
            return Response({"phone": (account.phone_number or "").strip() if account else ""})

        load_all_contractor_addresses = CustomUser.objects.filter(
            user_id_1C=contractor_bin,
            load_all_contractor_addresses=True,
        ).exists()

        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC dbo.GetDealerAddressesV1 @ContractorLink=%s",
                [contractor_bin]
            )
            columns = [c[0] for c in cursor.description]
            all_rows = [dict(zip(columns, r)) for r in cursor.fetchall()]

        def is_default_address(value):
            if isinstance(value, (bytes, bytearray, memoryview)):
                return bytes(value) not in (b"", b"\x00")
            if isinstance(value, str):
                return value.strip().lower() in {"1", "true", "yes"}
            return bool(value)

        rows = (
            all_rows
            if load_all_contractor_addresses
            else [
                row
                for row in all_rows
                if is_default_address(row.get("IsDefault"))
            ]
        )

        if not rows and not load_all_contractor_addresses:
            delivery_rows = [
                row for row in all_rows
                if "достав" in str(row.get("AddressKind") or "").casefold()
                and row.get("AddressKindGUID") and row.get("AddressValue")
            ]
            if len(delivery_rows) == 1:
                rows = delivery_rows

        for row in rows:
            row["IsDefault"] = is_default_address(row.get("IsDefault"))
        duration = time.time() - start_time

        # logger.info(f"Successfully retrieved {len(rows)} addresses", extra={
        #     'tags': {
        #         'action': 'get_dealer_addresses',
        #         'status': 'success',
        #         'contractor': contractor_guid,
        #         'count': len(rows),
        #         'duration_sec': round(duration, 4)
        #     }
        # })

        return Response({
            "success": True,
            "load_all_contractor_addresses": load_all_contractor_addresses,
            "addresses": rows,
        })

    except Exception as e:
       
        logger.error(f"Error retrieving dealer addresses: {str(e)}", exc_info=True, extra={
            'tags': {
                'action': 'get_dealer_addresses',
                'status': 'error',
                'contractor': contractor_guid
            }
        })

        raise e




@extend_schema(
    summary="Отримати WDS-коди по контрагенту",
    description=(
        "Повертає список **WDS-кодів** для контрагента.\n\n"
        " Дані отримуються з процедури **dbo.GetWDSCodes_ByContractor**.\n\n"
        " **Доступ:**\n"
        "- JWT:\n"
        "  - admin / manager / region_manager / director → можуть передати contractor\n"
        "  - dealer / customer → тільки свій контрагент\n"
        "- 1C API Key → автоматично по UserId1C\n\n"
        " Можна обмежити вибірку датами (`date_from`, `date_to`).\n"
        "Формат дат: **YYYY-MM-DD**."
    ),
    parameters=[
        OpenApiParameter(
            name="contractor",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.QUERY,
            description="GUID контрагента (для admin / manager / region_manager / director можна передати явно)",
            required=False,
        ),
        OpenApiParameter(
            name="date_from",
            type=OpenApiTypes.DATE,
            location=OpenApiParameter.QUERY,
            description="Дата початку періоду (YYYY-MM-DD)",
            required=False,
        ),
        OpenApiParameter(
            name="date_to",
            type=OpenApiTypes.DATE,
            location=OpenApiParameter.QUERY,
            description="Дата кінця періоду (YYYY-MM-DD)",
            required=False,
        ),
    ],
    tags=["Dealer information"],
    auth=[
        {"jwtAuth": []},
        {"ApiKeyAuth": []},
    ],
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
@safe_view
def wds_codes_by_contractor(request):
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "api_key_user"

    contractor_bin, contractor_guid = resolve_contractor(
        request,
        elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director", "director"),
    )

    raw_from = request.GET.get("date_from")
    raw_to = request.GET.get("date_to")
    
    date_from = parse_date(raw_from, "date_from")
    date_to = parse_date(raw_to, "date_to")

    # logger.info(f"Fetching WDS codes for contractor", extra={
    #     'tags': {
    #         'action': 'get_wds_codes',
    #         'contractor': contractor_guid,
    #         'user': user_name,
    #         'period_start': raw_from,
    #         'period_end': raw_to
    #     }
    # })


    try:

        with connection.cursor() as cursor:
            cursor.execute(
                """
                EXEC dbo.GetWDSCodes_ByContractor
                    @Контрагент = %s,
                    @DateFrom   = %s,
                    @DateTo     = %s
                """,
                [contractor_bin, date_from, date_to]
            )

            columns = [c[0] for c in cursor.description]
            rows = [dict(zip(columns, r)) for r in cursor.fetchall()]


        
        duration = time.time() - start_time


        logger.info(f"Successfully got {len(rows)} WDS codes", extra={
            'tags': {
                'action': 'get_wds_codes',
                'status': 'success',
                'contractor': contractor_guid,
                'count': len(rows),
                'duration_sec': round(duration, 4)
            }
        })

        return Response({
            "contractor": contractor_guid,
            "date_from": request.GET.get("date_from"),
            "date_to": request.GET.get("date_to"),
            "count": len(rows),
            "items": rows
        })
    except Exception as e:

        logger.error(f"Error retrieving WDS codes: {str(e)}", exc_info=True, extra={
            'tags': {
                'action': 'get_wds_codes',
                'status': 'error',
                'contractor': contractor_guid
            }
        })
        raise e
    




@extend_schema(
    summary="Отримати історію коментарів транзакції",
    description="""
Повертає список коментарів. Якщо запит йде через API Key, обов'язково передавайте 'author_guid' у QUERY параметрах, 
щоб система знала, чиї повідомлення НЕ треба помічати як прочитані.
""",
    parameters=[
        OpenApiParameter(name="base_transaction_guid", type=str, location=OpenApiParameter.QUERY, required=True),
        OpenApiParameter(name="transaction_type_id", type=int, location=OpenApiParameter.QUERY, required=True),
        OpenApiParameter(
            name="author_guid", 
            type=str, 
            location=OpenApiParameter.QUERY, 
            required=False, 
            description="GUID автора запиту (обов'язково для API Key)"
        ),
        OpenApiParameter(
            name="lang",
            type=str,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Мова відображення повідомлень (uk, en, de). Якщо передано, вільний текст перекладається під час перегляду без збереження в БД."
        ),
    ],
    responses={200: OpenApiResponse(description="Список повідомлень")},
    tags=["Messages"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def get_messages(request):


    start_time = time.time()


    base_transaction_guid = request.GET.get("base_transaction_guid")
    transaction_type_id = request.GET.get("transaction_type_id")
    author_guid_param = request.GET.get("author_guid")
    requested_language = get_requested_portal_language(request, fallback="uk")

    if not base_transaction_guid or not transaction_type_id:
        return Response(
            {"error": "base_transaction_guid and transaction_type_id are required"},
            status=400
        )

    current_author_bin = None
    auth_method = "JWT" if request.auth != "1C_API_KEY" else "1C_API_KEY"

    
    if request.auth == "1C_API_KEY":

        if not author_guid_param:
            return Response({"error": "author_guid parameter is required for API Key auth"}, status=400)
        try:
            current_author_bin = guid_to_1c_bin(author_guid_param)
        except Exception:
            return Response({"error": "Invalid author_guid format"}, status=400)
    else:
 
        current_author_bin = getattr(request.user, 'user_id_1C', None)

    try:
        base_transaction_bin = guid_to_1c_bin(base_transaction_guid)
    except Exception:
        return Response({"error": "Invalid base_transaction_guid"}, status=400)


    delegated = isinstance(request.auth, dict) and bool(request.auth.get("dealer_preview_actor"))
    from users.internal_dealer import internal_dealer_is_readonly
    internal_readonly = internal_dealer_is_readonly(request.user)
    if delegated or getattr(request.user, "role", "") == "internal_dealer":
        from users.dealer_preview import dealer_owns_document
        try:
            transaction_type = int(transaction_type_id)
        except (TypeError, ValueError):
            return Response({"detail": "Некоректний тип документа."}, status=400)
        if not dealer_owns_document(base_transaction_bin, transaction_type, current_author_bin):
            return Response({"detail": "Доступ до документа відсутній."}, status=403)

    messages_qs = ChatMessage.objects.filter(
        related_object_id=base_transaction_bin,
        transaction_type_id__in=(
            [transaction_type_id, 3]
            if str(transaction_type_id) == "2"
            else [transaction_type_id]
        ),
        is_notification=False
    ).order_by("timestamp")

 
    if current_author_bin and not delegated and not internal_readonly:
        messages_qs.filter(
            is_read=False
        ).exclude(
            author=current_author_bin
        ).update(is_read=True)


    messages = list(messages_qs)

  
    author_ids = {
        m.author
        for m in messages
        if isinstance(m.author, (bytes, bytearray))
    }

    users_map = {
        u.user_id_1C: u
        for u in CustomUser.objects.filter(user_id_1C__in=author_ids)
    }

    translated_messages = {}
    result = []
    for m in messages:
        author_data = None
        if isinstance(m.author, (bytes, bytearray)):
            user = users_map.get(m.author)
            if user:
                author_data = {
                    "id_1c": bin_to_guid_1c(m.author),
                    # "username": user.username,
                    "full_name": (user.full_name or user.username),
                    # "type": "PortalUser",
                }
            else:
                author_data = get_author_from_1c(m.author)

        original_message = m.text or ""
        if original_message not in translated_messages:
            translated_messages[original_message] = translate_portal_message_for_view(
                original_message,
                requested_language,
                field_name="chat_message",
                entity_type="chat_message",
                entity_id=m.id,
                source_locale_hint="uk",
            )
        translated = translated_messages[original_message]

        result.append({
            "id": m.id,
            "transaction_type_id": m.transaction_type_id,
            "message": translated["message"],
            "original_message": translated["original_message"],
            "message_language": translated["message_language"],
            "display_language": translated["display_language"],
            "is_auto_translated": translated["is_auto_translated"],
            "created_at": m.timestamp,
            "is_read": m.is_read,
            "author": author_data,
        })

    duration = time.time() - start_time
    

    # logger.info(f"Messages retrieved for transaction {base_transaction_guid}", extra={
    #     'tags': {
    #         'action': 'get_messages',
    #         'transaction_id': base_transaction_guid,
    #         'auth_type': auth_method,
    #         'messages_count': len(result),
    #         'duration_sec': round(duration, 4)
    #     }
    # })

    logger.info("Chat history loaded", extra={"tags": {"action": "get_messages", "transaction_id": base_transaction_guid, "transaction_type_id": str(transaction_type_id), "user": request.user.username if request.user.is_authenticated else "api_key_user", "auth_type": auth_method, "messages_count": len(result), "duration_sec": round(duration, 4)}})
    return Response(result)




@extend_schema(
    summary="Завантажити файл заявки на прорахунок",
    description=(
        "Завантажує файл зі сховища **1С (SMB)** для заявок на прорахунок (ВМ).\n\n"
        " Шлях у сховищі:\n"
        "`я/{calc_guid}/{file_guid}/{filename}`"
    ),
    parameters=[
        OpenApiParameter(name="calc_guid", type=OpenApiTypes.UUID, location=OpenApiParameter.PATH, description="GUID заявки (прорахунку)", required=True),
        OpenApiParameter(name="file_guid", type=OpenApiTypes.UUID, location=OpenApiParameter.PATH, description="GUID файлу", required=True),
        OpenApiParameter(name="filename", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Назва файлу з розширенням", required=True),
    ],
    responses={200: {"content": {"application/octet-stream": {}}}, 404: OpenApiTypes.OBJECT},
    tags=["finance"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def download_calculation_file(request, calc_guid, file_guid):
    """
    Завантажує файл заявки на прорахунок (ВМ) 
    """


    start_time = time.time()

    filename = request.GET.get("filename")
    if not filename:
        raise Http404("Filename is required")

    filename = unquote(filename)

    remote_path = f"/{settings.SMB_SERVER}/{settings.SMB_SHARE}/Заявка на просчет (ВМ)/{calc_guid}/{file_guid}/{filename}"

    
    # logger.info(f"Start get a file {remote_path}")

    try:

        stat = smbclient.stat(remote_path)

        file_handle = smbclient.open_file(remote_path, mode="rb")

        content_type, _ = mimetypes.guess_type(filename)
        

        response = StreamingHttpResponse(
            file_handle, 
            content_type=content_type or "application/octet-stream"
        )
        
  
        response["Content-Length"] = stat.st_size
        response["Content-Disposition"] = f'attachment; filename="{filename}"'

        return response

    except Exception as e:

        logger.error(f"SMB Download Error for path {remote_path}: {str(e)}", exc_info=True, extra={
            'tags': {'action': 'download_calculation_file'}})
        raise Http404("Файл не знайдено або помилка доступу")
    





@api_view(["POST"])
@permission_classes([IsAuthenticated])
def confirm_order(request, order_id):
    start_time = time.time()
    user = request.user


    # logger.info(f"User {user.username} is confirming order №{order_id}", extra={
    #     'tags': {
    #         'action': 'confirm_order',
    #         'order_id': order_id,
    #         'user': user.username,
    #         'status': 'initiated'
    #     }
    # })

    try:
        try:
            ensure_order_action_access(request, order_id)
        except (PermissionError, ValueError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)

        confirmation_error = check_order_confirmation(order_id)
        if confirmation_error is not None:
            return confirmation_error

        query_name = "ConfirmOrder"
        payload = {
            "order_id": str(order_id),
            "confirmed_by_user": user.username 
        }

  
        result = send_to_1c(query_name, payload)
        
        duration = time.time() - start_time


        logger.info(f"Successfully confirmed order №{order_id} in 1C", extra={
            'tags': {
                'action': 'confirm_order',
                'order_id': order_id,
                'user': user.username,
                'status': 'success',
                'duration_sec': round(duration, 3)
            },
            '1c_response': result 
        })

        return Response({
            "success": True,
            "message": "Замовлення підтверджено в 1С",
            "data_from_1c": result
        }, status=status.HTTP_200_OK)

    except ValidationError as e:
        duration = time.time() - start_time
        logger.error(f"Validation error in confirm order №{order_id}: {str(e)}", extra={
            'tags': {
                'action': 'confirm_order',
                'order_id': order_id,
                'status': 'validation_error',
                'duration_sec': round(duration, 3)
            }
        })
        return Response(e.detail, status=status.HTTP_502_BAD_GATEWAY)

    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"Unexpected error in confirm order №{order_id}: {str(e)}", exc_info=True, extra={
            'tags': {
                'action': 'confirm_order',
                'order_id': order_id,
                'status': 'critical_error',
                'duration_sec': round(duration, 3)
            }
        })
        return Response({"detail": "Внутрішня помилка сервера"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    


import time
import logging

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from utils.onec_api import send_to_1c


logger = logging.getLogger(__name__)

import logging
import time

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from utils.onec_api import send_to_1c


logger = logging.getLogger(__name__)

CONFIRM_ORDER_EXTRA_COPY_USER_ID_1C_HEX = "0x9CEB4CD98F08E56D11F17090C0521AFA"
SKETCH_CONFIRM_OPERATOR_USER_ID_1C_HEX = "0x810E74867AD9D52511EBDD6B1D812DBA"


def _binary_hex_to_bytes(value):
    normalized = str(value or "").strip()
    if normalized.lower().startswith("0x"):
        normalized = normalized[2:]
    if not normalized:
        return None
    return bytes.fromhex(normalized)


def _send_telegram_text_safely(telegram_chat_id, text, **send_options):
    if not telegram_chat_id or not text:
        return None
    try:
        return send_telegram_message(
            telegram_chat_id=int(telegram_chat_id),
            text=text,
            **send_options,
        )
    except Exception:
        logger.warning(
            "Telegram notification failed for chat %s",
            telegram_chat_id,
            exc_info=True,
        )
        return None


def _notify_order_confirmation_participants(
    *,
    request_user,
    order_number,
    linked_order_number="",
    is_sketch_order=False,
):
    if not order_number:
        return

    linked_order_number = str(linked_order_number or "").strip()
    main_order_suffix = (
        f" (до основного замовлення №{linked_order_number})"
        if linked_order_number
        else ""
    )

    message_text = (
        f"Замовлення №{order_number}{main_order_suffix} підтверджено."
        if is_sketch_order
        else f"Замовлення №{order_number} підтверджено."
    )

    telegram_chat_ids = set()

    contractor_bin = getattr(request_user, "user_id_1C", None)
    if contractor_bin:
        try:
            contractor_guid = bin_to_guid_1c(contractor_bin)
            manager_guid = get_manager_by_contractor(contractor_guid)
            manager_telegram_id = (
                get_telegram_id_by_manager(manager_guid)
                if manager_guid
                else None
            )
            if manager_telegram_id:
                telegram_chat_ids.add(int(manager_telegram_id))
        except Exception:
            logger.warning(
                "Could not resolve manager Telegram for confirmed order %s",
                order_number,
                exc_info=True,
            )

    for copy_user_hex, warning_message in [
        (CONFIRM_ORDER_EXTRA_COPY_USER_ID_1C_HEX, "Could not resolve extra confirm copy Telegram for confirmed order %s"),
    ]:
        copy_guid = _binary_hex_to_bytes(copy_user_hex)
        if not copy_guid:
            continue
        try:
            copy_telegram_id = get_telegram_id_by_manager(copy_guid)
            if copy_telegram_id:
                telegram_chat_ids.add(int(copy_telegram_id))
        except Exception:
            logger.warning(
                warning_message,
                order_number,
                exc_info=True,
            )

    if is_sketch_order:
        operator_guid = _binary_hex_to_bytes(
            SKETCH_CONFIRM_OPERATOR_USER_ID_1C_HEX,
        )
        if operator_guid:
            try:
                operator_telegram_id = get_telegram_id_by_manager(operator_guid)
                if operator_telegram_id:
                    telegram_chat_ids.add(int(operator_telegram_id))
            except Exception:
                logger.warning(
                    "Could not resolve operator Telegram for sketch order %s",
                    order_number,
                    exc_info=True,
                )

    if is_sketch_order and settings.OPERATOR_TELEGRAM_COPY_CHAT_ID:
        copy_chat_id = settings.OPERATOR_TELEGRAM_COPY_CHAT_ID
        telegram_chat_ids.discard(copy_chat_id)
        _send_telegram_text_safely(
            copy_chat_id, message_text, bot_token=settings.NOTIFICATION_TELEGRAM_BOT_TOKEN
        )

    for telegram_chat_id in telegram_chat_ids:
        _send_telegram_text_safely(telegram_chat_id, message_text)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def confirm_order_by_number(request):
    """
    Підтверджує звичайне замовлення або ескіз.

    Frontend передає:
    {
        "order_id": "79639027-b66b-11f0-9cd6-4cd98f08e56d",
        "order_number": "34-12345"
    }

    Backend визначає код:
    - 34-*     -> 000000017
    - усі інші -> 000000004

    У 1С викликається Query: SetOrderStatus.
    """

    start_time = time.time()
    user = request.user

    order_id = str(
        request.data.get("order_id") or "",
    ).strip()

    order_number = str(
        request.data.get("order_number") or "",
    ).strip()
    linked_order_number = str(
        request.data.get("linked_order_number") or "",
    ).strip()

    if not order_id:
        return Response(
            {
                "success": False,
                "error": "Поле order_id є обов'язковим",
                "code": 400,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not order_number:
        return Response(
            {
                "success": False,
                "error": "Поле order_number є обов'язковим",
                "code": 400,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    normalized_order_number = order_number.upper()
    is_sketch_order = normalized_order_number.startswith("34-")

    status_code = (
        "000000017"
        if is_sketch_order
        else "000000004"
    )

    try:
        ensure_order_action_access(request, order_id)
    except (PermissionError, ValueError) as exc:
        return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)

    payload = {
        "order_id": order_id,
        "status_code": status_code,
    }

    try:
        confirmation_error = check_order_confirmation(order_id)
        if confirmation_error is not None:
            return confirmation_error

        result = send_to_1c(
            "SetOrderStatus",
            payload,
        )

        duration = time.time() - start_time

        if not isinstance(result, dict):
            logger.error(
                "Invalid SetOrderStatus response for order %s",
                order_id,
                extra={
                    "tags": {
                        "action": "confirm_order_by_number",
                        "order_id": order_id,
                        "order_number": order_number,
                        "status_code": status_code,
                        "user": user.username,
                        "status": "invalid_1c_response",
                        "duration_sec": round(duration, 3),
                    },
                    "1c_response": result,
                },
            )

            return Response(
                {
                    "success": False,
                    "error": (
                        "1С повернула відповідь "
                        "у неправильному форматі"
                    ),
                    "code": 502,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if result.get("success") is not True:
            error_message = (
                result.get("error")
                or result.get("detail")
                or "1С не змінила стан замовлення"
            )

            try:
                response_status = int(
                    result.get("code") or 400,
                )
            except (TypeError, ValueError):
                response_status = 400

            if response_status not in (400, 404, 500):
                response_status = 400

            logger.warning(
                "SetOrderStatus rejected for order %s",
                order_id,
                extra={
                    "tags": {
                        "action": "confirm_order_by_number",
                        "order_id": order_id,
                        "order_number": order_number,
                        "status_code": status_code,
                        "user": user.username,
                        "status": "rejected_by_1c",
                        "duration_sec": round(duration, 3),
                    },
                    "1c_response": result,
                },
            )

            return Response(
                {
                    "success": False,
                    "error": error_message,
                    "code": response_status,
                },
                status=response_status,
            )

        logger.info(
            "Order %s status changed to %s",
            order_id,
            status_code,
            extra={
                "tags": {
                    "action": "confirm_order_by_number",
                    "order_id": order_id,
                    "order_number": order_number,
                    "status_code": status_code,
                    "is_sketch_order": is_sketch_order,
                    "user": user.username,
                    "status": "success",
                    "duration_sec": round(duration, 3),
                },
                "1c_response": result,
            },
        )

        _notify_order_confirmation_participants(
            request_user=user,
            order_number=order_number,
            linked_order_number=linked_order_number,
            is_sketch_order=is_sketch_order,
        )

        return Response(
            {
                "success": True,
                "message": (
                    "Ескіз підтверджено"
                    if is_sketch_order
                    else "Замовлення підтверджено"
                ),
                "order_id": order_id,
                "order_number": order_number,
                "status_code": status_code,
                "data_from_1c": result,
            },
            status=status.HTTP_200_OK,
        )

    except ValidationError as error:
        duration = time.time() - start_time

        logger.error(
            "SetOrderStatus validation error for order %s: %s",
            order_id,
            str(error),
            extra={
                "tags": {
                    "action": "confirm_order_by_number",
                    "order_id": order_id,
                    "order_number": order_number,
                    "status_code": status_code,
                    "user": user.username,
                    "status": "validation_error",
                    "duration_sec": round(duration, 3),
                },
            },
        )

        detail = getattr(error, "detail", None)

        return Response(
            {
                "success": False,
                "error": detail or str(error),
                "code": 502,
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    except Exception as error:
        duration = time.time() - start_time

        logger.error(
            "Unexpected SetOrderStatus error for order %s: %s",
            order_id,
            str(error),
            exc_info=True,
            extra={
                "tags": {
                    "action": "confirm_order_by_number",
                    "order_id": order_id,
                    "order_number": order_number,
                    "status_code": status_code,
                    "user": user.username,
                    "status": "critical_error",
                    "duration_sec": round(duration, 3),
                },
            },
        )

        return Response(
            {
                "success": False,
                "error": "Внутрішня помилка сервера",
                "code": 500,
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


class DeleteCalculationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, calculation_guid):
        """
        Видалення прорахунку + відправка в 1С
        """

        start_time = time.time()
        user = request.user
        user_name = user.username if user.is_authenticated else "anonymous"

        # 1. Логуємо намір видалення
        # logger.info(f"User {user_name} is deleting calculation {calculation_guid}", extra={
        #     'tags': {
        #         'action': 'delete_calculation',
        #         'status': 'initiated',
        #         'calculation_id': str(calculation_guid),
        #         'user': user_name
        #     }
        # })


        payload = {
            "calculation_id": str(calculation_guid),
        }

        try:

            result = send_to_1c("DeleteCalculation", payload)

            duration = time.time() - start_time

            if not result.get("success", True):
                logger.warning(f"1C rejected deletion of calculation {calculation_guid}", extra={
                    'tags': {
                        'action': 'delete_calculation',
                        'status': 'failed_by_1c',
                        'calculation_id': str(calculation_guid),
                        'duration_sec': round(duration, 3)
                    },
                    'result_1c': result
                })


                return Response(
                    {
                        "detail": "1С повернула помилку",
                        "result_1c": result,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            

            logger.info(f"Successfully deleted calculation {calculation_guid}", extra={
                'tags': {
                    'action': 'delete_calculation',
                    'status': 'success',
                    'calculation_id': str(calculation_guid),
                    'user': user_name,
                    'duration_sec': round(duration, 3)
                }
            })

            return Response(
                {
                    "success": True,
                    "calculation_id": str(calculation_guid),
                    "result_1c": result,
                },
                status=status.HTTP_200_OK,
            )
    
        except Exception as e:
            duration = time.time() - start_time
            logger.error(f"Error during calculation deletion {calculation_guid}: {str(e)}", exc_info=True, extra={
                'tags': {
                    'action': 'delete_calculation',
                    'status': 'error',
                    'calculation_id': str(calculation_guid),
                    'duration_sec': round(duration, 3)
                }
            })
            return Response(
                {"detail": "Внутрішня помилка при видаленні прорахунку"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        


class ProductionStatisticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            contractor_bin, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return Response({"detail": str(e)}, status=400)

        year = int(request.GET.get("year", 2025))
        top_count = int(request.GET.get("top", 100000))

        with connection.cursor() as cursor:
            cursor.execute("""
                EXEC dbo.GetProductionStatistics
                    @Year = %s,
                    @Contractor_ID = %s,
                    @TopCount = %s
            """, [year, contractor_bin, top_count])

            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()
            

        items = [dict(zip(columns, row)) for row in rows]

        summary = collections.defaultdict(float)
        for item in items:
            cat = item.get('CategoryName_UA', 'Інше')
            summary[cat] += float(item.get('TotalQuantity', 0))

        chart_data = {
            "labels": list(summary.keys()),
            "values": list(summary.values())
        }

        return Response({
            "contractor_guid": contractor_guid,
            "year": year,
            "summary_chart": chart_data, 
            "items": items,              
        })


def _dictfetchall(cursor):
    if cursor.description is None:
        return []
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _safe_float(value, default=0.0):
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value, default=0):
    try:
        if value is None:
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _analytics_row_currency(row):
    for key in ("Currency", "CurrencyName", "OrderCurrency", "Currency_2", "Валюта"):
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return "грн"


def _normalize_production_timeliness_summary(row):
    return {
        "abc": row.get("ABC") or "Other",
        "orders_count": _safe_int(row.get("OrdersCount")),
        "in_time_count": _safe_int(row.get("InTimeCount")),
        "delayed_count": _safe_int(row.get("DelayedCount")),
        "not_finished_count": _safe_int(row.get("NotFinishedCount")),
        "in_time_percent": _safe_float(row.get("InTimePercent")),
        "avg_delay_days": _safe_float(row.get("AvgDelayDays")),
        "max_delay_days": _safe_int(row.get("MaxDelayDays")),
        "total_sum": _safe_float(row.get("TotalSum")),
        "total_constructions": _safe_float(row.get("TotalConstructions")),
        "produced_total": _safe_float(row.get("ProducedTotal")),
        "currency": _analytics_row_currency(row),
    }


def _normalize_production_timeliness_order(row):
    order_id = row.get("OrderID")
    if isinstance(order_id, (bytes, bytearray)):
        order_id = bin_to_guid_1c(order_id)

    return {
        "order_id": order_id,
        "abc": row.get("ABC") or "Other",
        "order_number": row.get("OrderNumber"),
        "client_order_number": row.get("ClientOrderNumber"),
        "order_date": clean_date(row.get("OrderDate")),
        "calc_period": clean_date(row.get("CalcPeriod")),
        "planned_production_date": clean_date(row.get("PlannedProductionDate")),
        "calculation_details": row.get("Расшифровка"),
        "start_production_min": clean_date(row.get("StartProductionMin")),
        "start_production_max": clean_date(row.get("StartProductionMax")),
        "ready_production_min": clean_date(row.get("ReadyProductionMin")),
        "ready_production_max": clean_date(row.get("ReadyProductionMax")),
        "delay_days": _safe_int(row.get("DelayDays")),
        "production_status": row.get("ProductionStatus"),
        "late_days": row.get("LateDays"),
        "delay_bucket": row.get("DelayBucket"),
        "order_sum": _safe_float(row.get("OrderSum")),
        "constructions_count": _safe_float(row.get("ConstructionsCount")),
        "produced_total": _safe_float(row.get("ProducedTotal")),
        "currency": _analytics_row_currency(row),
    }


def _normalize_unified_summary_row(row, key_name):
    return {
        "name": row.get(key_name),
        "orders_count": _safe_int(row.get("OrdersCount")),
        "total_constructions": _safe_float(row.get("TotalConstructions")),
        "total_sum": _safe_float(row.get("TotalSum")),
        "currency": _analytics_row_currency(row),
    }


def _normalize_unified_abc_row(row):
    return {
        "abc": row.get("ABC") or "No ABC",
        "orders_count": _safe_int(row.get("OrdersCount")),
        "in_time_count": _safe_int(row.get("InTimeCount")),
        "delayed_count": _safe_int(row.get("DelayedCount")),
        "not_produced_count": _safe_int(row.get("NotProducedCount")),
        "in_time_percent": _safe_float(row.get("InTimePercent")),
    }


def _normalize_profile_system_row(row):
    return {
        "profile_system": row.get("ProfileSystem") or "Профіль не знайдено",
        "total_constructions": _safe_float(row.get("TotalConstructions")),
        "orders_count": _safe_int(row.get("OrdersCount")),
        "total_sum": _safe_float(row.get("TotalSum")),
        "avg_check": _safe_float(row.get("AvgCheck")),
        "currency": _analytics_row_currency(row),
    }


def _normalize_named_volume_row(row, field_name):
    return {
        "name": row.get(field_name) or "Не знайдено",
        "orders_count": _safe_int(row.get("OrdersCount")),
        "total_constructions": _safe_float(row.get("TotalConstructions")),
        "total_sum": _safe_float(row.get("TotalSum")),
        "currency": _analytics_row_currency(row),
    }


def _normalize_period_metric_row(row, value_fields):
    payload = {
        "period_label": row.get("PeriodLabel"),
        "period_sort": clean_date(row.get("PeriodSort")),
        "currency": _analytics_row_currency(row),
    }
    for field in value_fields:
        payload[field] = _safe_float(row.get(field))
    return payload


def _normalize_abc_portfolio_row(row):
    return {
        "abc": row.get("ABC") or "No ABC",
        "orders_count": _safe_int(row.get("OrdersCount")),
        "total_constructions": _safe_float(row.get("TotalConstructions")),
        "total_sum": _safe_float(row.get("TotalSum")),
        "percent_by_orders": _safe_float(row.get("PercentByOrders")),
        "currency": _analytics_row_currency(row),
    }


def _normalize_construction_portfolio_row(row):
    return {
        "production_model": row.get("ProductionModel"),
        "production_section": row.get("ProductionSection"),
        "construction_type_name_ua": row.get("ConstructionTypeName_UA"),
        "item_name_ua": row.get("ItemName_UA"),
        "total_quantity": _safe_float(row.get("TotalQuantity")),
        "unique_orders_count": _safe_int(row.get("UniqueOrdersCount")),
        "order_numbers": row.get("OrderNumbers"),
        "complexity_ua": row.get("Складність_UA"),
    }


def _portal_row_value(row, *keys):
    for key in keys:
        if key in row and row.get(key) is not None:
            return row.get(key)
    return None


def _normalize_portal_contractor_guid(value):
    if isinstance(value, (bytes, bytearray)):
        try:
            return str(bin_to_guid_1c(bytes(value))).lower()
        except Exception:
            return None
    return _normalize_guid_text(value)


def _portal_value_or_none(value):
    if value in (None, "", 0, 0.0):
        return None
    return value


def _drop_empty_portal_metrics(payload):
    return {
        key: value
        for key, value in payload.items()
        if value not in (None, "", 0, 0.0)
    }


def _normalize_portal_region_name(value):
    region_name = str(value or "").strip()
    if not region_name:
        return "Не визначено"

    normalized_name = region_name.upper()
    if "РУТА МАГАЗИН" in normalized_name:
        return "Чернівецька область"

    return region_name


RUTA_CONTRACTOR_GUID = "db8b7114-8eea-11e1-9d1c-002590633bb3"
RUTA_MAIN_MANAGER_GUID = "f67c4d4c-5a97-11e9-80f6-74867ad9d525"


def _portal_user_1c_guid(user):
    raw_guid = getattr(user, "user_id_1C", None)
    if isinstance(raw_guid, (bytes, bytearray, memoryview)):
        return (bin_to_guid_1c(bytes(raw_guid)) or "").lower() or None
    if raw_guid:
        return str(raw_guid).strip().lower() or None
    return None


def _should_include_ruta_dealer(scope_user, requester_user_id=None):
    scope_role = str(getattr(scope_user, "role", "") or "").strip().lower()
    if scope_role in {"admin", "director"}:
        return True
    if scope_role not in {"manager", "region_manager", "branch_manager", "branches_director"}:
        return False

    if _portal_user_1c_guid(scope_user) == RUTA_MAIN_MANAGER_GUID:
        return True

    if requester_user_id is None:
        requester_user_id = getattr(scope_user, "id", None)
    if not requester_user_id:
        return False

    accessible_dealers = _fetch_accessible_portal_dealers(scope_user)
    return any(
        str(item.get("contractor_guid") or "").strip().lower() == RUTA_CONTRACTOR_GUID
        for item in accessible_dealers
    )


def _filter_ruta_for_accessible_reports(dealers, scope_user, requester_user_id=None):
    if _should_include_ruta_dealer(scope_user, requester_user_id):
        return dealers
    return [
        item for item in dealers
        if str(item.get("contractor_guid") or "").strip().lower() != RUTA_CONTRACTOR_GUID
    ]


def _build_accessible_report_regions(dealers):
    grouped = {}
    for dealer in dealers:
        region_name = dealer.get("region_name") or "Не визначено"
        region = grouped.setdefault(region_name, {
            "region_name": region_name,
            "dealers_count": 0,
            "orders_count": 0,
            "total_constructions": 0,
            "total_turnover": 0.0,
            "currency": dealer.get("currency") or "грн",
        })
        region["dealers_count"] += 1
        region["orders_count"] += _safe_int(dealer.get("orders_count"))
        region["total_constructions"] += _safe_int(dealer.get("total_constructions"))
        region["total_turnover"] += _safe_float(dealer.get("total_turnover"))

    regions = []
    for region in grouped.values():
        region["avg_check"] = (
            round(region["total_turnover"] / region["orders_count"], 2)
            if region["orders_count"]
            else 0
        )
        regions.append(_drop_empty_portal_metrics(region))

    regions.sort(
        key=lambda item: (
            -_safe_float(item.get("total_turnover")),
            -_safe_int(item.get("orders_count")),
            item.get("region_name") or "",
        )
    )
    return regions


def _build_accessible_report_totals(dealers, fallback_currency="грн"):
    orders_count = sum(_safe_int(item.get("orders_count")) for item in dealers)
    total_turnover = sum(_safe_float(item.get("total_turnover")) for item in dealers)
    total_constructions = sum(_safe_int(item.get("total_constructions")) for item in dealers)
    top_turnover = max((_safe_float(item.get("total_turnover")) for item in dealers), default=0)
    top_average_check = max((_safe_float(item.get("avg_check")) for item in dealers), default=0)

    return _drop_empty_portal_metrics({
        "dealers_count": _portal_value_or_none(len(dealers)),
        "orders_count": _portal_value_or_none(orders_count),
        "total_constructions": _portal_value_or_none(total_constructions),
        "total_turnover": _portal_value_or_none(round(total_turnover, 2)),
        "avg_check": _portal_value_or_none(round(total_turnover / orders_count, 2) if orders_count else 0),
        "top_turnover": _portal_value_or_none(round(top_turnover, 2)),
        "top_average_check": _portal_value_or_none(round(top_average_check, 2)),
        "currency": fallback_currency,
    })


def _normalize_portal_comparison_metric_row(row):
    base_payload = {
        "contractor_guid": _normalize_portal_contractor_guid(_portal_row_value(row, "ContractorGuid")),
        "dealer_name": row.get("DealerName") or None,
        "region_name": _normalize_portal_region_name(row.get("RegionName")),
        "orders_count": _portal_value_or_none(_safe_int(_portal_row_value(row, "OrdersCount"))),
        "total_turnover": _portal_value_or_none(_safe_float(_portal_row_value(row, "TotalTurnover", "TurnoverAmount"))),
        "avg_check": _portal_value_or_none(_safe_float(_portal_row_value(row, "AvgCheck", "AverageCheck"))),
        "total_constructions": _portal_value_or_none(_safe_int(_portal_row_value(row, "TotalConstructions"))),
        "turnover_rank": _safe_int(_portal_row_value(row, "TurnoverRank")),
        "avg_check_rank": _portal_value_or_none(_safe_int(_portal_row_value(row, "AvgCheckRank", "AverageCheckRank"))),
        "region_turnover_rank": _portal_value_or_none(_safe_int(_portal_row_value(row, "RegionTurnoverRank"))),
        "dealers_total": _portal_value_or_none(_safe_int(_portal_row_value(row, "DealersTotal"))),
        "region_dealers_total": _portal_value_or_none(_safe_int(_portal_row_value(row, "RegionDealersTotal"))),
        "potential_turnover_global": _portal_value_or_none(_safe_float(_portal_row_value(row, "PotentialTurnoverGlobal", "PotentialToTopTurnover"))),
        "potential_gain_global": _portal_value_or_none(_safe_float(row.get("PotentialGainGlobal"))),
        "potential_turnover_region": _portal_value_or_none(_safe_float(_portal_row_value(row, "PotentialTurnoverRegion", "PotentialToRegionTopTurnover"))),
        "potential_gain_region": _portal_value_or_none(_safe_float(row.get("PotentialGainRegion"))),
        "currency": _analytics_row_currency(row),
    }
    return _drop_empty_portal_metrics(base_payload)


def _normalize_portal_comparison_region_row(row):
    base_payload = {
        "region_name": _normalize_portal_region_name(row.get("RegionName")),
        "dealers_count": _portal_value_or_none(_safe_int(_portal_row_value(row, "DealersCount"))),
        "orders_count": _portal_value_or_none(_safe_int(_portal_row_value(row, "OrdersCount"))),
        "total_constructions": _portal_value_or_none(_safe_int(_portal_row_value(row, "TotalConstructions"))),
        "total_turnover": _portal_value_or_none(_safe_float(_portal_row_value(row, "TotalTurnover", "TurnoverAmount"))),
        "avg_check": _portal_value_or_none(_safe_float(_portal_row_value(row, "AvgCheck", "AverageCheck"))),
        "currency": _analytics_row_currency(row),
    }
    return _drop_empty_portal_metrics(base_payload)


def _recalculate_selected_portal_ranks(selected_row, leaderboard_rows):
    if not selected_row:
        return {}

    selected_guid = _normalize_portal_contractor_guid(_portal_row_value(selected_row, "ContractorGuid"))
    selected_region = _normalize_portal_region_name(selected_row.get("RegionName")) if selected_row.get("RegionName") else ""
    if not selected_guid:
        return {}

    ranked_rows = []
    for row in leaderboard_rows or []:
        contractor_guid = _normalize_portal_contractor_guid(_portal_row_value(row, "ContractorGuid"))
        turnover = _safe_float(_portal_row_value(row, "TotalTurnover", "TurnoverAmount"))
        if not contractor_guid or turnover <= 0:
            continue
        ranked_rows.append({
            "contractor_guid": contractor_guid,
            "region_name": _normalize_portal_region_name(row.get("RegionName")) if row.get("RegionName") else "",
            "turnover": turnover,
        })

    ranked_rows.sort(key=lambda item: (-item["turnover"], item["contractor_guid"]))

    turnover_rank = None
    dealers_total = len(ranked_rows)
    for index, item in enumerate(ranked_rows, start=1):
        if item["contractor_guid"] == selected_guid:
            turnover_rank = index
            break

    region_rows = [
        item for item in ranked_rows
        if selected_region and item["region_name"] == selected_region
    ]
    region_turnover_rank = None
    region_dealers_total = len(region_rows)
    for index, item in enumerate(region_rows, start=1):
        if item["contractor_guid"] == selected_guid:
            region_turnover_rank = index
            break

    return _drop_empty_portal_metrics({
        "turnover_rank": turnover_rank,
        "dealers_total": dealers_total,
        "region_turnover_rank": region_turnover_rank,
        "region_dealers_total": region_dealers_total,
    })


def _normalize_portal_user_guid(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        try:
            return str(bin_to_guid_1c(bytes(value))).lower()
        except Exception:
            return None
    return _normalize_guid_text(value)


def _operational_dealer_activity(user, group):
    from datetime import timedelta
    from .dealer_groups import normalized_contractor

    rows = filter_report_dealer_group(get_accessible_dealer_rows(user), group, "ContractorID")
    dealers = {}
    for row in rows:
        guid = normalized_contractor(row.get("ContractorID"))
        if guid:
            dealers[guid] = {
                "id": guid,
                "name": row.get("ContractorName") or row.get("DealerName") or "Без назви",
                "orders": 0, "last": None, "regular": False, "inactive": True,
            }

    end = now().astimezone(ZoneInfo("Europe/Kyiv")).date()
    previous_month = end.replace(day=1) - timedelta(days=1)
    start = (previous_month.replace(day=1) - timedelta(days=1)).replace(day=1)
    stop = end + timedelta(days=1)
    ids = list(dealers)
    with connection.cursor() as cursor:
        for offset in range(0, len(ids), 500):
            chunk = ids[offset:offset + 500]
            placeholders = ",".join(["%s"] * len(chunk))
            cursor.execute(f"""
                SELECT B.Контрагент, COUNT(*), MAX(N.OrderDate),
                       COUNT(DISTINCT MONTH(N.OrderDate))
                FROM [oknastyle].[dbo].[_Document381] D
                JOIN [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] B ON B.Ссылка = D._IDRRef
                CROSS APPLY (VALUES (CASE WHEN YEAR(D._Date_Time) >= 3753
                    THEN DATEADD(year, -2000, D._Date_Time) ELSE D._Date_Time END)) N(OrderDate)
                WHERE D._Marked = 0x00 AND D._Posted = 0x01
                  AND ((D._Date_Time >= %s AND D._Date_Time < %s)
                    OR (D._Date_Time >= %s AND D._Date_Time < %s))
                  AND B.Контрагент IN ({placeholders})
                group by B.Контрагент
            """, [start, stop, start.replace(year=start.year + 2000),
                stop.replace(year=stop.year + 2000), *map(guid_to_1c_bin, chunk),
            ])
            for contractor, count, last, periods in cursor.fetchall():
                dealers[normalized_contractor(contractor)].update(
                    orders=count, last=last.date().isoformat(),
                    regular=periods == 3, inactive=False,
                )
    return sorted(dealers.values(), key=lambda dealer: (-dealer["orders"], dealer["name"]))


def _fetch_accessible_portal_dealers(requester_user):
    rows = get_accessible_dealer_rows(requester_user)

    normalized = []
    for row in rows:
        contractor_guid = _normalize_portal_user_guid(row.get("ContractorID"))
        if not contractor_guid:
            continue
        normalized.append({
            "contractor_guid": contractor_guid,
            "dealer_name": row.get("ContractorName") or row.get("DealerName") or "Без назви",
            "main_manager_guid": _normalize_portal_user_guid(row.get("MainManagerID")),
            "main_manager_name": row.get("MainManagerName") or row.get("ManagerName") or None,
        })
    return normalized


def _fetch_portal_comparison_result(date_from, date_to, contractor_bin):
    with connections["default"].cursor() as cursor:
        cursor.execute(
            """
            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
            EXEC [dbo].[GetPortalDealerComparisonAnalytics]
                @StartDate = %s,
                @EndDate = %s,
                @Contractor_ID = %s
            """,
            [date_from, date_to, contractor_bin],
        )
        totals_rows = _dictfetchall(cursor)
        selected_rows = _dictfetchall(cursor) if cursor.nextset() else []
        leaderboard_rows = _dictfetchall(cursor) if cursor.nextset() else []
        region_rows = _dictfetchall(cursor) if cursor.nextset() else []
    return totals_rows, selected_rows, leaderboard_rows, region_rows


def _fetch_accessible_portal_reports_result(requester_user_id, date_from, date_to):
    requester_user = CustomUser.objects.get(id=requester_user_id)
    requester_ids = get_dealer_scope_requester_ids(requester_user)
    if not requester_ids:
        return [], [], []

    all_dealer_rows = []
    totals_rows = []
    region_rows = []
    for scoped_requester_id in requester_ids:
        with connections["default"].cursor() as cursor:
            cursor.execute(
                """
                SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                EXEC [dbo].[GetPortalAccessibleDealerReports]
                    @RequesterUserID = %s,
                    @StartDate = %s,
                    @EndDate = %s
                """,
                [scoped_requester_id, date_from, date_to],
            )
            scoped_totals = _dictfetchall(cursor)
            scoped_dealers = _dictfetchall(cursor) if cursor.nextset() else []
            scoped_regions = _dictfetchall(cursor) if cursor.nextset() else []

        if len(requester_ids) == 1:
            totals_rows = scoped_totals
            region_rows = scoped_regions
        all_dealer_rows.extend(scoped_dealers)

    unique_dealers = {}
    for row in all_dealer_rows:
        contractor_guid = _normalize_portal_user_guid(
            _portal_row_value(row, "ContractorGuid", "ContractorID")
        )
        if contractor_guid:
            unique_dealers[contractor_guid] = row

    if len(requester_ids) > 1:
        totals_rows = []
        region_rows = []
    return totals_rows, list(unique_dealers.values()), region_rows


def _build_accessible_dealer_reports(requester_user_id, date_from, date_to, scope_user=None):
    totals_rows, dealer_source_rows, region_source_rows = _fetch_accessible_portal_reports_result(
        requester_user_id,
        date_from,
        date_to,
    )

    totals_row = totals_rows[0] if totals_rows else {}
    dealers = []
    for row in dealer_source_rows:
        normalized = _normalize_portal_comparison_metric_row(row)
        normalized["main_manager_guid"] = _normalize_portal_user_guid(row.get("MainManagerID"))
        normalized["main_manager_name"] = row.get("MainManagerName") or row.get("ManagerName") or None
        if normalized.get("contractor_guid"):
            dealers.append(normalized)

    dealers.sort(
        key=lambda item: (
            _safe_int(item.get("turnover_rank")) or 10**9,
            -_safe_float(item.get("total_turnover")),
            item.get("dealer_name") or "",
        )
    )

    original_dealers_count = len(dealers)
    dealers = exclude_export_dealers(dealers, "contractor_guid")
    if scope_user is not None:
        dealers = _filter_ruta_for_accessible_reports(dealers, scope_user, requester_user_id)

    regions = [
        item
        for item in (_normalize_portal_comparison_region_row(row) for row in region_source_rows)
        if item.get("region_name")
    ]
    regions.sort(
        key=lambda item: (
            -_safe_float(item.get("total_turnover")),
            -_safe_int(item.get("orders_count")),
            item.get("region_name") or "",
        )
    )

    if len(dealers) != original_dealers_count or not totals_row or (dealers and not regions):
        fallback_currency = _analytics_row_currency(totals_row)
        totals = _build_accessible_report_totals(dealers, fallback_currency)
        regions = _build_accessible_report_regions(dealers)
    else:
        totals = _drop_empty_portal_metrics({
            "dealers_count": _portal_value_or_none(_safe_int(_portal_row_value(totals_row, "DealersCount", "dealers_count"))),
            "orders_count": _portal_value_or_none(_safe_int(_portal_row_value(totals_row, "OrdersCount", "orders_count"))),
            "total_constructions": _portal_value_or_none(_safe_int(_portal_row_value(totals_row, "TotalConstructions", "total_constructions"))),
            "total_turnover": _portal_value_or_none(_safe_float(_portal_row_value(totals_row, "TurnoverAmount", "TotalTurnover", "turnover_amount"))),
            "avg_check": _portal_value_or_none(_safe_float(_portal_row_value(totals_row, "AverageCheck", "AvgCheck", "average_check"))),
            "top_turnover": _portal_value_or_none(_safe_float(_portal_row_value(totals_row, "TopTurnover", "top_turnover"))),
            "top_average_check": _portal_value_or_none(_safe_float(_portal_row_value(totals_row, "TopAverageCheck", "top_average_check"))),
            "currency": _analytics_row_currency(totals_row),
        })

    if fill_missing_dealer_regions(dealers):
        regions = _build_accessible_report_regions(dealers)

    top_dealers = dealers[:10]
    top_regions = regions[:10]
    insights = {
        "top_region_name": top_regions[0].get("region_name") if top_regions else None,
        "top_region_turnover": top_regions[0].get("total_turnover") if top_regions else None,
        "top_region_avg_check": top_regions[0].get("avg_check") if top_regions else None,
    }

    return {
        "totals": totals,
        "dealers": dealers,
        "top_dealers": top_dealers,
        "regions": top_regions,
        "insights": insights,
    }


def _filter_accessible_dealer_report_by_group(payload, date_from, date_to, dealer_group, *, with_calculation=True):
    """Recalculate metrics from orders filtered by their link to a calculation request."""
    eligible = filter_report_dealer_group(
        payload.get("dealers", []), dealer_group, "contractor_guid"
    )
    by_id = {
        guid_to_1c_bin(dealer["contractor_guid"]): dealer
        for dealer in eligible
    }
    ids = list(by_id)
    dealers = []
    prefixes = ("01", "02", "15", "22", "45", "55", "56", "65")
    if dealer_group:
        prefixes += ("04", "34", "90")
    prefix_placeholders = ",".join("%s" for _ in prefixes)
    with connection.cursor() as cursor:
        for offset in range(0, len(ids), 500):
            batch = ids[offset:offset + 500]
            placeholders = ",".join("%s" for _ in batch)
            cursor.execute(f"""
                SELECT O.Контрагент, COUNT_BIG(*),
                       SUM(COALESCE(O.БВ_КоличествоКонструкций, 0)),
                       SUM(COALESCE(O.СуммаДокумента, 0))
                FROM [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] O
                JOIN [oknastyle].[dbo].[_Document381] D ON D._IDRRef = O.Ссылка
                LEFT JOIN [oknastyle_biV2].[dbo].[Справочники.БВ_СостоянияЗаказов] ST
                  ON ST.Ссылка = O.БВ_СостояниеЗаказа
                WHERE O.Контрагент IN ({placeholders})
                  AND O.Дата >= %s AND O.Дата < DATEADD(day, 1, CAST(%s AS date))
                  AND O.ПометкаУдаления = 0x00
                  AND (O.Проведен = 0x01 OR (%s = 1 AND LEFT(O.Номер, 3) = N'34-'))
                  AND SUBSTRING(O.Номер, 3, 1) = N'-'
                  AND LEFT(O.Номер, 2) IN ({prefix_placeholders})
                  AND ST.Наименование = N'Подтверждено'
                  AND TRY_CAST(ST.Код AS int) >= 2
                  AND (%s = 1 OR (CASE WHEN
                    (D._Fld6205_TYPE = 0x08 AND D._Fld6205_RTRef = 0x0000AF38 AND EXISTS (
                        SELECT 1 FROM [oknastyle].[dbo].[_Document44856] A
                        WHERE A._IDRRef = D._Fld6205_RRRef
                          AND A._Posted = 0x01 AND A._Marked = 0x00
                    ))
                    OR EXISTS (
                        SELECT 1 FROM [oknastyle].[dbo].[_Document44856_VT44863] L
                        JOIN [oknastyle].[dbo].[_Document44856] A
                          ON A._IDRRef = L._Document44856_IDRRef
                        WHERE L._Fld44865RRef = O.Ссылка
                          AND A._Posted = 0x01 AND A._Marked = 0x00
                    )
                    THEN 1 ELSE 0 END) = %s)
                group by O.Контрагент
                OPTION (RECOMPILE)
            """, [*batch, date_from, date_to, bool(dealer_group), *prefixes, with_calculation is None, with_calculation is True])
            for contractor_id, count, constructions, turnover in cursor.fetchall():
                dealers.append({
                    **by_id[bytes(contractor_id)],
                    "orders_count": count,
                    "total_constructions": _safe_int(constructions),
                    "total_turnover": _safe_float(turnover),
                    "avg_check": _safe_float(turnover) / count,
                })

    dealers.sort(key=lambda item: (-_safe_float(item.get("total_turnover")), item.get("dealer_name") or ""))
    for index, dealer in enumerate(dealers, start=1):
        dealer["turnover_rank"] = index

    if dealer_group == "Дилера":
        folder_regions = dealer_folder_regions(item["contractor_guid"] for item in dealers)
        for dealer in dealers:
            guid = dealer["contractor_guid"]
            dealer["region_name"] = _normalize_portal_region_name(
                folder_regions.get(guid) or dealer.get("region_name")
            )

    fill_missing_dealer_regions(dealers)
    fallback_currency = (payload.get("totals") or {}).get("currency") or "грн"
    regions = _build_accessible_report_regions(dealers)
    payload = dict(payload)
    payload.update({
        "totals": _build_accessible_report_totals(dealers, fallback_currency),
        "dealers": dealers,
        "top_dealers": dealers[:10],
        "regions": regions,
        "insights": {
            "top_region_name": regions[0].get("region_name") if regions else None,
            "top_region_turnover": regions[0].get("total_turnover") if regions else None,
            "top_region_avg_check": regions[0].get("avg_check") if regions else None,
        },
    })
    return payload


def _filter_accessible_dealer_report_by_contractor(payload, contractor_guid):
    """Narrow all dealer-report totals and charts to one accessible dealer."""
    if not contractor_guid:
        return payload

    normalized_guid = _normalize_portal_contractor_guid(contractor_guid)
    dealers = [
        item
        for item in payload.get("dealers", [])
        if _normalize_portal_contractor_guid(item.get("contractor_guid")) == normalized_guid
    ]
    fallback_currency = (
        (dealers[0].get("currency") if dealers else None)
        or (payload.get("totals") or {}).get("currency")
        or "грн"
    )
    regions = _build_accessible_report_regions(dealers)
    payload = dict(payload)
    payload.update({
        "totals": _build_accessible_report_totals(dealers, fallback_currency),
        "dealers": dealers,
        "top_dealers": dealers,
        "regions": regions,
        "insights": {
            "top_region_name": regions[0].get("region_name") if regions else None,
            "top_region_turnover": regions[0].get("total_turnover") if regions else None,
            "top_region_avg_check": regions[0].get("avg_check") if regions else None,
        },
        "selected_contractor_guid": normalized_guid,
    })
    return payload


def _build_portal_comparison_insights(selected_row, leaderboard_rows, region_rows):
    selected_turnover = _safe_float(_portal_row_value((selected_row or {}), "TotalTurnover", "TurnoverAmount"))
    selected_region = _normalize_portal_region_name((selected_row or {}).get("RegionName")) if (selected_row or {}).get("RegionName") else None
    selected_name = (selected_row or {}).get("DealerName") or None

    dealer_rows = [row for row in leaderboard_rows if _safe_float(_portal_row_value(row, "TotalTurnover", "TurnoverAmount")) > 0]
    dealer_avg_rows = [row for row in leaderboard_rows if _safe_float(_portal_row_value(row, "AvgCheck", "AverageCheck")) > 0]
    region_turnover_rows = [row for row in region_rows if _safe_float(_portal_row_value(row, "TotalTurnover", "TurnoverAmount")) > 0]
    region_avg_rows = [row for row in region_rows if _safe_float(_portal_row_value(row, "AvgCheck", "AverageCheck")) > 0]
    dealer_order_rows = [row for row in leaderboard_rows if _safe_int(row.get("OrdersCount")) > 0]
    region_order_rows = [row for row in region_rows if _safe_int(row.get("OrdersCount")) > 0]

    top_turnover_dealer = dealer_rows[0] if dealer_rows else None
    top_avg_dealer = max(dealer_avg_rows, key=lambda row: _safe_float(_portal_row_value(row, "AvgCheck", "AverageCheck")), default=None)
    top_turnover_region = region_turnover_rows[0] if region_turnover_rows else None
    top_avg_region = max(region_avg_rows, key=lambda row: _safe_float(_portal_row_value(row, "AvgCheck", "AverageCheck")), default=None)
    top_orders_dealer = max(dealer_order_rows, key=lambda row: _safe_int(row.get("OrdersCount")), default=None)
    top_orders_region = max(region_order_rows, key=lambda row: _safe_int(row.get("OrdersCount")), default=None)

    top_turnover_value = _safe_float(_portal_row_value((top_turnover_dealer or {}), "TotalTurnover", "TurnoverAmount"))
    extra_profit_vs_top = round(max(top_turnover_value - selected_turnover, 0) * 0.2, 2) if top_turnover_value > 0 else None

    region_top_row = next(
        (row for row in region_turnover_rows if (_normalize_portal_region_name(row.get("RegionName")) if row.get("RegionName") else None) == selected_region),
        None,
    )
    region_top_value = _safe_float(_portal_row_value((region_top_row or {}), "TotalTurnover", "TurnoverAmount"))
    extra_profit_vs_region = round(max(region_top_value - selected_turnover, 0) * 0.2, 2) if region_top_value > 0 else None

    return {
        "selected_dealer_name": selected_name,
        "selected_region_name": selected_region,
        "turnover_data_available": bool(dealer_rows or region_turnover_rows),
        "avg_check_data_available": bool(dealer_avg_rows or region_avg_rows),
        "top_turnover_dealer_name": (top_turnover_dealer or {}).get("DealerName") or None,
        "top_turnover_dealer_region": _normalize_portal_region_name((top_turnover_dealer or {}).get("RegionName")) if (top_turnover_dealer or {}).get("RegionName") else None,
        "top_turnover_dealer_value": _portal_value_or_none(top_turnover_value),
        "top_avg_check_dealer_name": (top_avg_dealer or {}).get("DealerName") or None,
        "top_avg_check_dealer_region": _normalize_portal_region_name((top_avg_dealer or {}).get("RegionName")) if (top_avg_dealer or {}).get("RegionName") else None,
        "top_avg_check_value": _portal_value_or_none(_safe_float(_portal_row_value((top_avg_dealer or {}), "AvgCheck", "AverageCheck"))),
        "top_turnover_region_name": _normalize_portal_region_name((top_turnover_region or {}).get("RegionName")) if (top_turnover_region or {}).get("RegionName") else None,
        "top_turnover_region_value": _portal_value_or_none(_safe_float(_portal_row_value((top_turnover_region or {}), "TotalTurnover", "TurnoverAmount"))),
        "top_avg_check_region_name": _normalize_portal_region_name((top_avg_region or {}).get("RegionName")) if (top_avg_region or {}).get("RegionName") else None,
        "top_avg_check_region_value": _portal_value_or_none(_safe_float(_portal_row_value((top_avg_region or {}), "AvgCheck", "AverageCheck"))),
        "top_orders_dealer_name": (top_orders_dealer or {}).get("DealerName") or None,
        "top_orders_dealer_region": _normalize_portal_region_name((top_orders_dealer or {}).get("RegionName")) if (top_orders_dealer or {}).get("RegionName") else None,
        "top_orders_dealer_count": _portal_value_or_none(_safe_int((top_orders_dealer or {}).get("OrdersCount"))),
        "top_orders_region_name": _normalize_portal_region_name((top_orders_region or {}).get("RegionName")) if (top_orders_region or {}).get("RegionName") else None,
        "top_orders_region_count": _portal_value_or_none(_safe_int((top_orders_region or {}).get("OrdersCount"))),
        "extra_profit_vs_top_20": _portal_value_or_none(extra_profit_vs_top),
        "extra_profit_vs_region_20": _portal_value_or_none(extra_profit_vs_region),
    }


PORTFOLIO_ANALYTICS_ROLES = (
    "admin", "manager", "region_manager", "regionalManager",
    "branch_manager", "branches_director", "director",
)


def load_portfolio_analytics_sql(filename, start_parameter, end_parameter):
    return (
        f"DECLARE @ContractorIDs nvarchar(max) = %s, @{start_parameter} date = %s, @{end_parameter} date = %s;\n"
        + (Path(__file__).parent / "sql" / filename).read_text(encoding="utf-8").replace("%", "%%")
    )


PORTFOLIO_TIMELINESS_SQL = load_portfolio_analytics_sql(
    "production_timeliness_portfolio.sql", "DateFrom", "DateTo",
)
PORTFOLIO_UNIFIED_SQL = load_portfolio_analytics_sql(
    "production_unified_portfolio.sql", "StartDate", "EndDate",
)
PORTFOLIO_COMPARISON_SQL = load_portfolio_analytics_sql(
    "dealer_comparison_portfolio.sql", "StartDate", "EndDate",
)


def analytics_portfolio_contractors(request):
    from .dealer_groups import analytics_dealer_rows
    rows = analytics_dealer_rows(get_accessible_dealer_rows(request.user))
    group = str(request.GET.get("dealer_group") or "").strip()
    if group:
        from records.dealer_groups import GROUPS, filter_report_dealer_group
        if group not in GROUPS.values() or group in {"Експорт", "Інше"}:
            raise ValidationError({"dealer_group": "Unknown dealer group"})
        rows = filter_report_dealer_group(rows, group, "ContractorID")
    return {
        bytes(row["ContractorID"]) for row in rows
        if isinstance(row.get("ContractorID"), (bytes, bytearray, memoryview))
    }


def execute_portfolio_analytics(cursor, sql, request, date_from, date_to):
    contractor_ids = analytics_portfolio_contractors(request)
    cursor.execute(sql, [json.dumps(sorted(value.hex() for value in contractor_ids)), date_from, date_to])


class ProductionTimelinessByContractorView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        portfolio = request.GET.get("portfolio") == "1"
        if portfolio:
            if request.user.role not in PORTFOLIO_ANALYTICS_ROLES:
                return Response({"detail": "Portfolio access denied"}, status=403)
            contractor_guid = request.GET.get("contractor_guid") or None
        else:
            try:
                contractor_bin, contractor_guid = resolve_contractor(
                    request,
                    allow_admin=True,
                    admin_param="contractor_guid",
                    elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director", "director"),
                )
            except (ValueError, PermissionError) as exc:
                return Response({"detail": str(exc)}, status=400)

        date_from_raw = request.GET.get("date_from")
        date_to_raw = request.GET.get("date_to")

        if not date_from_raw or not date_to_raw:
            return Response(
                {"detail": "date_from and date_to are required"},
                status=400,
            )

        try:
            date_from = parse_date(date_from_raw, "date_from")
            date_to = parse_date(date_to_raw, "date_to")
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        if date_from > date_to:
            return Response(
                {"detail": "date_from must be less than or equal to date_to"},
                status=400,
            )

        try:
            if portfolio:
                contractor_ids = analytics_portfolio_contractors(request)
                if contractor_guid:
                    try:
                        selected_id = guid_to_1c_bin(contractor_guid)
                    except ValueError:
                        return Response({"detail": "Invalid contractor_guid"}, status=400)
                    if selected_id not in contractor_ids:
                        return Response({"detail": "Dealer access denied"}, status=403)
                    contractor_ids = {selected_id}

                summary_rows, orders_rows = [], []
                if contractor_ids:
                    with connections["default"].cursor() as cursor:
                        cursor.execute(
                            PORTFOLIO_TIMELINESS_SQL,
                            [json.dumps(sorted(value.hex() for value in contractor_ids)), date_from, date_to],
                        )
                        summary_rows = _dictfetchall(cursor)
                        if cursor.nextset():
                            orders_rows = _dictfetchall(cursor)
            else:
                summary_rows, orders_rows = [], []
                with connections["default"].cursor() as cursor:
                    try:
                        cursor.execute(
                            """
                            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                            EXEC [dbo].[GetABCProductionTimelinessByContractorV2]
                                @ContractorID = %s,
                                @DateFrom = %s,
                                @DateTo = %s
                            """,
                            [contractor_bin, date_from, date_to],
                        )
                    except DatabaseError as procedure_error:
                        procedure_error_message = str(procedure_error)
                        if "2812" not in procedure_error_message and "207" not in procedure_error_message:
                            raise
                        logger.warning("Analytics V2 timeliness procedure is unavailable or invalid; using the stable timeliness procedure")
                        cursor.execute(
                            """
                            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                            EXEC [dbo].[GetABCProductionTimelinessByContractor]
                                @ContractorID = %s,
                                @DateFrom = %s,
                                @DateTo = %s
                            """,
                            [contractor_bin, date_from, date_to],
                        )
                    summary_rows.extend(_dictfetchall(cursor))

                    if cursor.nextset():
                        orders_rows.extend(_dictfetchall(cursor))
        except DatabaseError as exc:
            error_msg = str(exc)
            if "927" in error_msg or "процессе восстановления" in error_msg.lower():
                return Response(
                    {
                        "error": "database_recovery",
                        "detail": "База даних оновлюється. Спробуйте через 3 хвилини.",
                    },
                    status=503,
                )

            return Response(
                {
                    "detail": "Помилка при зверненні до бази даних. Спробуйте пізніше.",
                },
                status=500,
            )

        summary = [
            _normalize_production_timeliness_summary(row) for row in summary_rows
        ]
        orders = [_normalize_production_timeliness_order(row) for row in orders_rows]
        order_ids = sorted({guid_to_1c_bin(str(order["order_id"])) for order in orders if order["order_id"]})
        show_dealer = request.user.role not in {"customer", "internal_dealer", "dealer"}
        if show_dealer and order_ids:
            with connections["default"].cursor() as cursor:
                cursor.execute(
                    r"""
                    SELECT O.Ссылка, C.Наименование
                    FROM OPENJSON(%s) AS requested
                    JOIN [WST\WST].[oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] AS O
                        ON O.Ссылка = CONVERT(binary(16), requested.[value], 2)
                    LEFT JOIN [WST\WST].[oknastyle_biV2].[dbo].[Справочники.Контрагенты] AS C
                        ON C.Ссылка = O.Контрагент
                    """,
                    [json.dumps([value.hex() for value in order_ids])],
                )
                dealer_names = {bytes(order_id): name for order_id, name in cursor.fetchall()}
            for order in orders:
                if order["order_id"]:
                    order["dealer_name"] = dealer_names.get(guid_to_1c_bin(str(order["order_id"])))
        total_additional_items = sum(posted_order_quantities(order_ids).values())

        totals = {
            "total_additional_items": total_additional_items,
            "orders_count": sum(item["orders_count"] for item in summary),
            "in_time_count": sum(item["in_time_count"] for item in summary),
            "delayed_count": sum(item["delayed_count"] for item in summary),
            "not_finished_count": sum(item["not_finished_count"] for item in summary),
            "total_sum": sum(item["total_sum"] for item in summary),
            "total_constructions": sum(
                item["total_constructions"] for item in summary
            ),
            "produced_total": sum(item["produced_total"] for item in summary),
            "max_delay_days": max(
                (item["max_delay_days"] for item in summary),
                default=0,
            ),
        }
        totals["avg_check"] = (
            round(totals["total_sum"] / totals["orders_count"], 2)
            if totals["orders_count"]
            else 0
        )
        totals["in_time_percent"] = (
            round(100 * totals["in_time_count"] / totals["orders_count"], 2)
            if totals["orders_count"]
            else 0
        )
        totals["delayed_percent"] = (
            round(100 * totals["delayed_count"] / totals["orders_count"], 2)
            if totals["orders_count"]
            else 0
        )
        totals["not_finished_percent"] = (
            round(100 * totals["not_finished_count"] / totals["orders_count"], 2)
            if totals["orders_count"]
            else 0
        )

        currency_totals = {}
        for item in summary:
            currency = item.get("currency") or "грн"
            currency_total = currency_totals.setdefault(
                currency,
                {"currency": currency, "total_sum": 0.0, "orders_count": 0, "total_constructions": 0},
            )
            currency_total["total_sum"] += _safe_float(item.get("total_sum"))
            currency_total["orders_count"] += _safe_int(item.get("orders_count"))
            currency_total["total_constructions"] += _safe_int(item.get("total_constructions"))

        totals["currency_totals"] = []
        for item in currency_totals.values():
            item["avg_check"] = (
                round(item["total_sum"] / item["orders_count"], 2)
                if item["orders_count"]
                else 0
            )
            totals["currency_totals"].append(item)

        delayed_items = [
            _safe_float(item.get("late_days"))
            for item in orders
            if _safe_float(item.get("late_days")) > 0
        ]
        totals["avg_delay_days"] = (
            round(sum(delayed_items) / len(delayed_items), 2) if delayed_items else 0
        )

        return Response(
            {
                "contractor_guid": contractor_guid,
                "period": {
                    "from": date_from.isoformat(),
                    "to": date_to.isoformat(),
                },
                "meta": totals,
                "summary": summary,
                "orders": orders,
                "show_dealer": show_dealer,
            }
        )
    

class ProductionUnifiedAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        portfolio = request.GET.get("portfolio") == "1"
        if portfolio:
            if request.user.role not in PORTFOLIO_ANALYTICS_ROLES:
                return Response({"detail": "Portfolio access denied"}, status=403)
            contractor_guid = None
        else:
            try:
                contractor_bin, contractor_guid = resolve_contractor(
                    request,
                    allow_admin=True,
                    admin_param="contractor_guid",
                    elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director", "director"),
                )
            except (ValueError, PermissionError) as exc:
                return Response({"detail": str(exc)}, status=400)

        date_from_raw = request.GET.get("date_from")
        date_to_raw = request.GET.get("date_to")

        if not date_from_raw or not date_to_raw:
            return Response(
                {"detail": "date_from and date_to are required"},
                status=400,
            )

        try:
            date_from = parse_date(date_from_raw, "date_from")
            date_to = parse_date(date_to_raw, "date_to")
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        if date_from > date_to:
            return Response(
                {"detail": "date_from must be less than or equal to date_to"},
                status=400,
            )

        try:
            with connections["default"].cursor() as cursor:
                if portfolio:
                    execute_portfolio_analytics(cursor, PORTFOLIO_UNIFIED_SQL, request, date_from, date_to)
                else:
                    try:
                        cursor.execute(
                            """
                            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                            EXEC [dbo].[GetContractorUnifiedAnalyticsV2]
                                @StartDate = %s,
                                @EndDate = %s,
                                @Contractor_ID = %s
                            """,
                            [date_from, date_to, contractor_bin],
                        )
                    except DatabaseError as procedure_error:
                        if "207" not in str(procedure_error):
                            raise
                        logger.warning("Unified analytics V2 has an invalid currency column; using the stable procedure")
                        cursor.execute(
                            """
                            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                            EXEC [dbo].[GetContractorUnifiedAnalytics]
                                @StartDate = %s,
                                @EndDate = %s,
                                @Contractor_ID = %s
                            """,
                            [date_from, date_to, contractor_bin],
                        )

                status_rows = _dictfetchall(cursor)
                stage_rows = _dictfetchall(cursor) if cursor.nextset() else []
                abc_rows = _dictfetchall(cursor) if cursor.nextset() else []
                profile_system_rows = _dictfetchall(cursor) if cursor.nextset() else []
                efficiency_rows = _dictfetchall(cursor) if cursor.nextset() else []
                volume_rows = _dictfetchall(cursor) if cursor.nextset() else []
                furniture_rows = _dictfetchall(cursor) if cursor.nextset() else []
                profile_color_rows = _dictfetchall(cursor) if cursor.nextset() else []
                abc_portfolio_rows = _dictfetchall(cursor) if cursor.nextset() else []
                construction_portfolio_rows = (
                    _dictfetchall(cursor) if cursor.nextset() else []
                )
        except DatabaseError as exc:
            error_msg = str(exc)
            if "927" in error_msg or "процессе восстановления" in error_msg.lower():
                return Response(
                    {
                        "error": "database_recovery",
                        "detail": "База даних оновлюється. Спробуйте через 3 хвилини.",
                    },
                    status=503,
                )

            return Response(
                {
                    "detail": "Помилка при зверненні до бази даних. Спробуйте пізніше.",
                },
                status=500,
            )

        status_summary = [
            _normalize_unified_summary_row(row, "OrderStatusName")
            for row in status_rows
        ]
        stage_summary = [
            _normalize_unified_summary_row(row, "OrderStage")
            for row in stage_rows
        ]
        abc_summary = [_normalize_unified_abc_row(row) for row in abc_rows]
        profile_systems = [
            _normalize_profile_system_row(row) for row in profile_system_rows
        ]
        efficiency_dynamics = [
            _normalize_period_metric_row(row, ["MinCheck", "MaxCheck", "AvgCheck"])
            for row in efficiency_rows
        ]
        volume_dynamics = [
            _normalize_period_metric_row(
                row,
                ["TotalConstructions", "TotalTurnover"],
            )
            for row in volume_rows
        ]
        furniture = [
            _normalize_named_volume_row(row, "Furniture")
            for row in furniture_rows
        ]
        profile_colors = [
            _normalize_named_volume_row(row, "ProfileColor")
            for row in profile_color_rows
        ]
        abc_portfolio = [
            _normalize_abc_portfolio_row(row) for row in abc_portfolio_rows
        ]
        construction_portfolio = [
            _normalize_construction_portfolio_row(row)
            for row in construction_portfolio_rows
        ]

        profile_systems_sorted = sorted(
            profile_systems,
            key=lambda item: (
                item["total_constructions"],
                item["orders_count"],
                item["total_sum"],
            ),
            reverse=True,
        )

        return Response(
            {
                "contractor_guid": contractor_guid,
                "period": {
                    "from": date_from.isoformat(),
                    "to": date_to.isoformat(),
                },
                "status_summary": status_summary,
                "stage_summary": stage_summary,
                "abc_summary": abc_summary,
                "profile_systems": profile_systems_sorted,
                "efficiency_dynamics": efficiency_dynamics,
                "volume_dynamics": volume_dynamics,
                "furniture": furniture,
                "profile_colors": profile_colors,
                "abc_portfolio": abc_portfolio,
                "construction_portfolio": construction_portfolio,
                "meta": {
                    "profile_systems_count": len(profile_systems_sorted),
                    "top_profile_system": (
                        profile_systems_sorted[0]["profile_system"]
                        if profile_systems_sorted
                        else None
                    ),
                },
            }
        )


class PortalDealerComparisonAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        portfolio = request.GET.get("portfolio") == "1"
        if portfolio:
            if request.user.role not in PORTFOLIO_ANALYTICS_ROLES:
                return Response({"detail": "Portfolio access denied"}, status=403)
            contractor_guid = None
        else:
            try:
                contractor_bin, contractor_guid = resolve_contractor(
                    request,
                    allow_admin=True,
                    admin_param="contractor_guid",
                    elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director", "director"),
                )
            except (ValueError, PermissionError) as exc:
                return Response({"detail": str(exc)}, status=400)

        date_from_raw = request.GET.get("date_from")
        date_to_raw = request.GET.get("date_to")

        if not date_from_raw or not date_to_raw:
            return Response(
                {"detail": "date_from and date_to are required"},
                status=400,
            )

        try:
            date_from = parse_date(date_from_raw, "date_from")
            date_to = parse_date(date_to_raw, "date_to")
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        if date_from > date_to:
            return Response(
                {"detail": "date_from must be less than or equal to date_to"},
                status=400,
            )

        try:
            with connections["default"].cursor() as cursor:
                if portfolio:
                    execute_portfolio_analytics(cursor, PORTFOLIO_COMPARISON_SQL, request, date_from, date_to)
                else:
                    try:
                        cursor.execute(
                            """
                            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                            EXEC [dbo].[GetPortalDealerComparisonAnalyticsV2]
                                @StartDate = %s,
                                @EndDate = %s,
                                @Contractor_ID = %s
                            """,
                            [date_from, date_to, contractor_guid],
                        )
                    except DatabaseError as procedure_error:
                        if "207" not in str(procedure_error):
                            raise
                        logger.warning("Dealer comparison V2 has an invalid currency column; using the stable procedure")
                        cursor.execute(
                            """
                            SET ANSI_NULLS ON; SET ANSI_WARNINGS ON;
                            EXEC [dbo].[GetPortalDealerComparisonAnalytics]
                                @StartDate = %s,
                                @EndDate = %s,
                                @Contractor_ID = %s
                            """,
                            [date_from, date_to, contractor_bin],
                        )
                totals_rows = _dictfetchall(cursor)
                selected_rows = _dictfetchall(cursor) if cursor.nextset() else []
                leaderboard_rows = _dictfetchall(cursor) if cursor.nextset() else []
                region_rows = _dictfetchall(cursor) if cursor.nextset() else []
        except DatabaseError as exc:
            error_msg = str(exc)
            if "927" in error_msg or "процессе восстановления" in error_msg.lower():
                return Response(
                    {
                        "error": "database_recovery",
                        "detail": "База даних оновлюється. Спробуйте через 3 хвилини.",
                    },
                    status=503,
                )

            return Response(
                {
                    "detail": "Помилка при зверненні до бази даних. Спробуйте пізніше.",
                },
                status=500,
            )

        totals_by_currency = [
            _drop_empty_portal_metrics({
                "dealers_count": _portal_value_or_none(_safe_int(_portal_row_value(totals_row, "DealersCount", "dealers_count"))),
                "orders_count": _portal_value_or_none(_safe_int(_portal_row_value(totals_row, "OrdersCount", "orders_count"))),
                "total_constructions": _portal_value_or_none(_safe_int(_portal_row_value(totals_row, "TotalConstructions"))),
                "total_turnover": _portal_value_or_none(_safe_float(_portal_row_value(totals_row, "TotalTurnover", "TurnoverAmount"))),
                "avg_check": _portal_value_or_none(_safe_float(_portal_row_value(totals_row, "AverageCheck", "AvgCheck", "average_check"))),
                "currency": _analytics_row_currency(totals_row),
            })
            for totals_row in totals_rows
        ]
        totals = totals_by_currency[0] if totals_by_currency else {}

        selected_dealers = [
            _normalize_portal_comparison_metric_row(row) for row in selected_rows
        ]
        selected_source_row = selected_rows[0] if selected_rows else None
        selected_dealer = selected_dealers[0] if selected_dealers else None
        leaderboard = [
            item
            for item in (
                _normalize_portal_comparison_metric_row(row)
                for row in leaderboard_rows
            )
            if item.get("total_turnover") or item.get("avg_check") or item.get("orders_count")
        ]
        regions = [
            item
            for item in (
                _normalize_portal_comparison_region_row(row)
                for row in region_rows
            )
            if item.get("total_turnover") or item.get("avg_check") or item.get("orders_count")
        ]
        insights_by_currency = []
        for selected_row in selected_rows:
            currency = _analytics_row_currency(selected_row)
            currency_leaderboard = [
                row for row in leaderboard_rows
                if _analytics_row_currency(row) == currency
            ]
            currency_regions = [
                row for row in region_rows
                if _analytics_row_currency(row) == currency
            ]
            currency_insights = _build_portal_comparison_insights(
                selected_row,
                currency_leaderboard,
                currency_regions,
            )
            currency_insights["currency"] = currency
            insights_by_currency.append(currency_insights)
        insights = insights_by_currency[0] if insights_by_currency else {}

        return Response(
            {
                "contractor_guid": contractor_guid,
                "period": {
                    "from": date_from.isoformat(),
                    "to": date_to.isoformat(),
                },
                "totals": totals,
                "totals_by_currency": totals_by_currency,
                "selected_dealer": selected_dealer,
                "selected_dealers": selected_dealers,
                "leaderboard": leaderboard,
                "regions": regions,
                "insights": insights,
                "insights_by_currency": insights_by_currency,
            }
        )


class PortalAccessibleDealerReportsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        role = getattr(request.user, "role", "")
        if role not in ("admin", "director", "manager", "region_manager", "branch_manager", "branches_director"):
            return Response({"detail": "Недостатньо прав для перегляду звітів."}, status=403)

        requester_user_id = request.user.id
        scope_user = request.user
        scope_user_id = request.GET.get("scope_user_id")
        if scope_user_id:
            if role not in ("admin", "director"):
                return Response({"detail": "Змінювати область звіту може лише адміністратор."}, status=403)
            try:
                scope_user = CustomUser.objects.get(
                    id=int(scope_user_id),
                    is_active=True,
                    role__in=("manager", "region_manager", "branch_manager", "branches_director"),
                )
            except (ValueError, CustomUser.DoesNotExist):
                return Response({"detail": "Активного менеджера не знайдено."}, status=404)
            requester_user_id = scope_user.id

        dealer_group = str(request.GET.get("dealer_group") or "").strip() or None
        contractor_guid = str(request.GET.get("contractor_guid") or "").strip() or None
        allowed_dealer_groups = {"Дилера", 'ТОВ "Наша фірма"', "Філіали"}
        if dealer_group and role not in ("admin", "director"):
            return Response({"detail": "Змінювати тип дилерів може лише адміністратор."}, status=403)
        if dealer_group and dealer_group not in allowed_dealer_groups:
            return Response({"detail": "Невідомий тип дилерів."}, status=400)

        date_from_raw = request.GET.get("date_from")
        date_to_raw = request.GET.get("date_to")

        if not date_from_raw or not date_to_raw:
            return Response({"detail": "date_from and date_to are required"}, status=400)

        try:
            date_from = parse_date(date_from_raw, "date_from")
            date_to = parse_date(date_to_raw, "date_to")
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        if date_from > date_to:
            return Response({"detail": "date_from must be less than or equal to date_to"}, status=400)

        calculation_filter = request.GET.get("calculation_filter", "with")
        if calculation_filter not in {"with", "without", "all"}:
            return Response({"detail": "Невідомий фільтр заявки."}, status=400)

        try:
            payload = _build_accessible_dealer_reports(requester_user_id, date_from, date_to, scope_user)
            payload = _filter_accessible_dealer_report_by_group(
                payload,
                date_from,
                date_to,
                dealer_group,
                with_calculation={"with": True, "without": False, "all": None}[calculation_filter],
            )
            payload = _filter_accessible_dealer_report_by_contractor(payload, contractor_guid)
        except DatabaseError as exc:
            error_msg = str(exc)
            if "927" in error_msg or "процессе восстановления" in error_msg.lower():
                return Response(
                    {
                        "error": "database_recovery",
                        "detail": "База даних оновлюється. Спробуйте через 3 хвилини.",
                    },
                    status=503,
                )
            return Response({"detail": "Помилка при зверненні до бази даних. Спробуйте пізніше."}, status=500)

        return Response(
            {
                "period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
                "scope_role": role,
                **payload,
            }
        )


class DealerDetailedStatisticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        try:
            contractor_bin, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return Response({"detail": str(e)}, status=400)


        year = int(request.GET.get("year", 2025))


        with connection.cursor() as cursor:
            cursor.execute("""
                EXEC [dbo].[GetDetailedDealerStatistics]
                    @Year = %s,
                    @Contractor_ID = %s
            """, [year, contractor_bin])

            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()


        items = [dict(zip(columns, row)) for row in rows]


        summary = {
            "avg_check" : items[0]["AvgOrderValue"] if items else 0,
            "avg_production": items[0]["AvgProductionDays"] if items else 0,
            "avg_delivery": items[0]["AvgDeliveryDaysFact"] if items else 0,
            "total_lifecycle": items[0]["AvgTotalLifecycleDays"] if items else 0,
            "complaint_rate": items[0]["ComplaintRatePercent"] if items else 0,
            "total_sum": items[0]["TotalSumYear"] if items else 0,
        }

        return Response({
            "contractor_guid": contractor_guid,
            "year": year,
            "kpi": summary,      
            "items": items,      
        })
    


class DealerFullAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        try:
            contractor_bin, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return Response({"detail": str(e)}, status=400)

        
        date_from = request.GET.get("date_from", "2026-01-01")
        date_to = request.GET.get("date_to", "2026-12-31")
        db_alias = 'default'


        try:
            with connections[db_alias].cursor() as cursor:

                cursor.execute(
                    "SET ANSI_NULLS ON; SET ANSI_WARNINGS ON; EXEC [dbo].[GetProductionStatistics] %s, %s, %s, 100000", 
                    [date_from, date_to, contractor_bin]
                )
                tech_items = self.dictfetchall(cursor)


                cursor.execute(
                    "SET ANSI_NULLS ON; SET ANSI_WARNINGS ON; EXEC [dbo].[GetContractorMonthlyTop] %s, %s, %s", 
                    [date_from, date_to, contractor_bin]
                )
                monthly_stats = self.dictfetchall(cursor)
                
        except DatabaseError as e:
            error_msg = str(e)
    
            if "927" in error_msg or "процессе восстановления" in error_msg.lower():
                return Response({
                    "error": "database_recovery",
                    "detail": "База даних оновлюється (процес відновлення). Спробуйте через 3 хвилини. Точну відповідь скажу пізніше."
                }, status=503)
            

            return Response({
                "detail": "Помилка при зверненні до бази даних. Спробуйте пізніше."
            }, status=500)

 
        total_constructions = sum(item.get("TotalQuantity", 0) for item in tech_items)
        
        return Response({
            "contractor_guid": contractor_guid,
            "period": {"from": date_from, "to": date_to},
            "charts": {
                "monthly": monthly_stats
            },
            "tables": {
                "tech_details": tech_items,
            },
            "summary": {
                "total_constructions": total_constructions
            }
        })

    def dictfetchall(self, cursor):
        if cursor.description is None: return []
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


    


class OrdersDealerStatisticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        try:
            contractor_bin, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            return Response({"detail": str(e)}, status=400)

        date_from = request.GET.get("date_from", "2026-01-01")
        date_to = request.GET.get("date_to", "2026-12-31")
        db_alias = 'default'
        
 
        try:
            with connections[db_alias].cursor() as cursor:
                cursor.execute("SET ANSI_NULLS ON; SET ANSI_WARNINGS ON; EXEC [dbo].[GetFullDealerAnalytics] %s, %s, %s", 
                               [date_from, date_to, contractor_bin])
                
              
                hardware_items = self.dictfetchall(cursor)
                
                hardware_kpi = {
                    "total_orders": hardware_items[0].get("КількістьЗамовлень") if hardware_items else 0,
                    "delivery_days": hardware_items[0].get("СрокПоставки") if hardware_items else 0,
                    "abc_class": hardware_items[0].get("ABC") if hardware_items else None,
                }

             
                cursor.nextset()
                profile_color_items = self.dictfetchall(cursor)
                cursor.nextset()
                profile_system_items = self.dictfetchall(cursor)
                cursor.nextset()
                prefix_items = self.dictfetchall(cursor)

        except DatabaseError as e:
   
            print(f"MSSQL Error: {str(e)}")
            
  
            error_msg = str(e)
            if "927" in error_msg or "процессе восстановления" in error_msg.lower():
                return Response({
                    "error": "database_recovery",
                    "detail": "База даних оновлюється. Спробуйте через 3 хвилини."
                }, status=503) 
            
         
            return Response({
                "detail": "Тимчасова помилка бази даних. Спробуйте пізніше."
            }, status=500)


        return Response({
            "contractor_guid": contractor_guid,
            "period": {"from": date_from, "to": date_to},
            "hardware": {
                "kpi": hardware_kpi,
                "items": hardware_items,
            },
            "profile_color": profile_color_items,
            "profile_system": profile_system_items,
            "prefixes": prefix_items,
        })
    

    def dictfetchall(self, cursor):
        """Допоміжний метод для перетворення результатів курсора в список словників"""
        if cursor.description is None:
            return []
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]



# class DashboardConfigView(APIView):
#     permission_classes = [IsAuthenticated]

#     def get_default_layout(self):

#         return {
#             "dashboards": [
#                 {
#                     "id": 1, 
#                     "name": "Основний", 
#                     "components": [
#                         {"id": "comp-1", "type": "PrefixCategoryDisplay", "colSpan": 12, "rowSpan": 25},
#                         {"id": "comp-2", "type": "EfficiencyChart", "colSpan": 6, "rowSpan": 13},
#                         {"id": "comp-3", "type": "VolumeChart", "colSpan": 6, "rowSpan": 13},
#                         {"id": "comp-4", "type": "ProfileColorChart", "colSpan": 6, "rowSpan": 17},
#                         {"id": "comp-5", "type": "ProfileSystemChart", "colSpan": 6, "rowSpan": 17},
#                         {"id": "comp-6", "type": "ColorSystemHeatmap", "colSpan": 12, "rowSpan": 17},
#                         {"id": "comp-7", "type": "FurnitureChart", "colSpan": 12, "rowSpan": 17},
#                         {"id": "comp-8", "type": "ComplexityDonut", "colSpan": 12, "rowSpan": 17},
#                         {"id": "comp-9", "type": "ComplexityTreemap", "colSpan": 12, "rowSpan": 16},
#                     ]
#                 }
#             ]
#         }

#     def get(self, request):
#         config_obj = UserDashboardConfig.objects.filter(
#             user=request.user, 
#             layout_name='default'
#         ).first()

#         if config_obj:
#             data = config_obj.config

#             if "components" in data and "dashboards" not in data:
#                 return Response({
#                     "dashboards": [
#                         {"id": 1, "name": "Мій Дашборд", "components": data["components"]}
#                     ]
#                 })
#             return Response(data)
        
#         return Response(self.get_default_layout())

#     def post(self, request):
#         new_config_data = request.data
        
#         # Оновлена перевірка: шукаємо або 'dashboards', або старий 'components'
#         if not new_config_data.get('dashboards') and not new_config_data.get('components'):
#             return Response({"error": "Config data is required (dashboards or components)"}, status=400)

#         # Оновлюємо або створюємо запис
#         config_obj, created = UserDashboardConfig.objects.update_or_create(
#             user=request.user,
#             layout_name='default',
#             defaults={'config': new_config_data}
#         )

#         return Response({"status": "success", "message": "Saved"}, status=status.HTTP_200_OK)
    





class PartnerDebtsView(APIView):
    permission_classes = [IsAuthenticated]

    def dictfetchall(self, cursor):
        """Повертає всі рядки з курсору як словники"""
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get(self, request):
        maintenance_response = get_maintenance_json_response()
        if maintenance_response is not None:
            return maintenance_response

        start_time = time.time()
        user_name = request.user.username if request.user.is_authenticated else "unknown"

        try:


         
            contractor_bin, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, PermissionError) as e:
            logger.warning(f"Unauthorized debt access attempt by {user_name}: {str(e)}")
            return Response({"detail": str(e)}, status=400)

        # db_alias = 'db_2' 

        # logger.info(f"Fetching partner debts for {contractor_guid}", extra={
        #     'tags': {
        #         'action': 'get_partner_debts',
        #         'user': user_name,
        #         'contractor': contractor_guid
        #     }
        # })

        try:
            with connection.cursor() as cursor:

                from users.internal_dealer_queries import internal_dealer_debts_sql
                cursor.execute(internal_dealer_debts_sql(), [contractor_bin])
                
     
                raw_data = self.dictfetchall(cursor)

                orders = [item for item in raw_data if item.get('SortOrder') == 0]
                summaries = [item for item in raw_data if item.get('SortOrder') == 1]
                summary = summaries[0] if summaries else None
                from .debt_amounts import use_full_underadvance_debt
                for currency_summary in summaries:
                    currency_orders = [
                        item for item in orders
                        if item.get("CurrencyName") == currency_summary.get("CurrencyName")
                    ]
                    use_full_underadvance_debt(currency_orders, currency_summary)


            duration = time.time() - start_time

            logger.info(f"Successfully got debts for {contractor_guid}", extra={
                'tags': {
                    'action': 'get_partner_debts',
                    'status': 'success',
                    'duration_sec': round(duration, 4),
                    'items_count': len(orders)
                }
            })

            return Response({
                "contractor_guid": contractor_guid,
                "debts": {
                    "items": orders,
                    "total": summary,
                    "totals": summaries
                }
            })



        except DatabaseError as e:
            duration = time.time() - start_time
            error_msg = str(e)

            # Специфічне логування помилки відновлення бази (927)
            if "927" in error_msg or "recovery" in error_msg.lower():
                logger.error(f"Database in recovery mode during debt request: {error_msg}", extra={
                    'tags': {'action': 'get_partner_debts', 'status': 'db_recovery', 'duration_sec': round(duration, 4)}
                })
                return Response({
                    "error": "database_recovery",
                    "detail": "База даних оновлюється. Спробуйте через декілька хвилин."
                }, status=503)
            
           
            logger.error(f"SQL Error in PartnerDebtsView: {error_msg}", exc_info=True, extra={
                'tags': {'action': 'get_partner_debts', 'status': 'db_error', 'contractor': contractor_guid}
            })
            return Response({
                "detail": f"Помилка бази даних: {error_msg}"
            }, status=500)





@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_user_notifications(request):
    """
    Повертає список сповіщень. 
    Підтримує фільтрацію за конкретним контрагентом для адмінів через параметри запиту.
    """

    

    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "unknown"

    try:

        contractor_bin, contractor_guid = resolve_contractor(request)
    except (PermissionError, ValueError) as e:
        logger.warning(f"Notification access denied for {user_name}: {str(e)}")
        return Response({"status": "error", "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    
    # logger.info(f"User {user_name} fetching notifications", extra={
    #     'tags': {
    #         'action': 'get_notifications',
    #         'user': user_name,
    #         'contractor': contractor_guid
    #     }
    # })

    try:

        notifications_qs = ChatMessage.objects.filter(
            recipient=contractor_bin,
            is_notification=True
        ).select_related('transaction_type').order_by('-timestamp')[:100]

        result = []
        for msg in notifications_qs:

            t_type_id = msg.transaction_type_id if msg.transaction_type_id else 0
            
            doc_num = get_document_number_by_guid(msg.related_object_id, t_type_id)

            doc_year = get_document_year_by_guid(msg.related_object_id, t_type_id)

            result.append({
                "id": msg.id,
                "eventType": msg.event_type,
                "message": msg.text,
                "isRead": msg.is_read,
                "createdAt": msg.timestamp,
                "transactionType": msg.transaction_type.type_name if msg.transaction_type else None,
                "doc_number": doc_num,
                "relatedObjectId": bin_to_guid_1c(msg.related_object_id) if msg.related_object_id else None,
                "authorId": bin_to_guid_1c(msg.author) if msg.author else None,
                "chatId": msg.chat_id,
                "docYear": doc_year,
            })

        duration = time.time() - start_time

        # logger.info(f"Successfully retrieved {len(result)} notifications", extra={
        #     'tags': {
        #         'action': 'get_notifications',
        #         'status': 'success',
        #         'contractor': contractor_guid,
        #         'count': len(result),
        #         'duration_sec': round(duration, 4)
        #     }
        # })


        return Response({
            "status": "success",
            "data": result
        })
    
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"Error fetching notifications for {user_name}: {str(e)}", exc_info=True, extra={
            'tags': {
                'action': 'get_notifications',
                'status': 'error',
                'duration_sec': round(duration, 4)
            }
        })
        return Response({
            "status": "error", 
            "message": "Внутрішня помилка при отриманні сповіщень"
        }, status=500)



@api_view(["GET"])
@permission_classes([IsAuthenticated])
@safe_view
def get_notifications_count(request):
    """
    Повертає кількість непрочитаних сповіщень для поточного контрагента (асинхронно).
    """
    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "unknown"

    # Внутрішня асинхронна функція для роботи з I/O
    async def _async_logic():
        try:
            # Загортаємо resolve_contractor, якщо вона робить синхронні запити в БД
            contractor_bin, contractor_guid = await sync_to_async(resolve_contractor)(request)
        except (PermissionError, ValueError) as e:
            return {"error_type": "auth", "message": str(e), "status_code": status.HTTP_400_BAD_REQUEST}

        try:
            # Використовуємо нативний асинхронний метод Django ORM для підрахунку рядків
            unread_count = await ChatMessage.objects.filter(
                recipient=contractor_bin,
                is_notification=True,
                is_read=False
            ).acount()  # <--- Асинхронний count

            return {
                "status": "success",
                "unreadCount": unread_count,
                "contractor_guid": contractor_guid
            }

        except Exception as e:
            return {
                "error_type": "server",
                "message": str(e),
                "status_code": 500,
                "contractor_guid": contractor_guid if 'contractor_guid' in locals() else "unknown"
            }

    # Виконуємо асинхронну логіку всередині синхронного контексту DRF
    result = async_to_sync(_async_logic)()

    # Обробка помилок
    if "error_type" in result:
        duration = time.time() - start_time
        err_type = result["error_type"]
        
        if err_type == "auth":
            logger.warning(f"Notification count access denied for {user_name}: {result['message']}")
            return Response({"status": "error", "message": result["message"]}, status=result["status_code"])
            
        if err_type == "server":
            logger.error(f"Error counting notifications for {user_name}: {result['message']}", exc_info=True, extra={
                'tags': {
                    'action': 'get_notifications_count',
                    'status': 'error',
                    'duration_sec': round(duration, 4)
                }
            })
            return Response({"status": "error", "message": "Internal server error during counting"}, status=result["status_code"])

    # Успішна відповідь
    duration = time.time() - start_time
    
    # Роскомментуйте, якщо логгер потрібен на продакшені:
    # logger.info(f"Unread notifications count for {user_name}: {result['unreadCount']}", extra={
    #     'tags': {
    #         'action': 'get_notifications_count',
    #         'status': 'success',
    #         'user': user_name,
    #         'contractor': result['contractor_guid'],
    #         'unread_val': result['unreadCount'],
    #         'duration_sec': round(duration, 4)
    #     }
    # })

    return Response({
        "status": "success",
        "unreadCount": result["unreadCount"]
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_notifications_as_read(request):
    """
    Позначає всі сповіщення (is_notification=True) поточного контрагента як прочитані.
    """
    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "unknown"

    try:

        contractor_bin, contractor_guid = resolve_contractor(request)
    except (PermissionError, ValueError) as e:

        logger.error(f"Unauthorized mark_as_read attempt by {user_name}: {str(e)}", extra={
            'tags': {'action': 'mark_notifications_read', 'status': 'auth_error', 'user': user_name}
        })
        return Response({
            "status": "error", 
            "message": str(e)
        }, status=status.HTTP_400_BAD_REQUEST)


    try:
        updated_count = ChatMessage.objects.filter(
            recipient=contractor_bin,
            is_notification=True,
            is_read=False
        ).update(is_read=True, notification_read_at=timezone.now())

        duration = time.time() - start_time

        # 3. Лог успіху
        # logger.info(f"User {user_name} marked {updated_count} notifications as read", extra={
        #     'tags': {
        #         'action': 'mark_notifications_read',
        #         'status': 'success',
        #         'user': user_name,
        #         'contractor': contractor_guid,
        #         'updated_count': updated_count,
        #         'duration_sec': round(duration, 4)
        #     }
        # })



        return Response({
            "status": "success", 
            "message": f"Позначено як прочитані: {updated_count} сповіщень"
        })
    
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"Error marking notifications as read for {user_name}: {str(e)}", exc_info=True, extra={
            'tags': {
                'action': 'mark_notifications_read',
                'status': 'error',
                'duration_sec': round(duration, 4)
            }
        })
        return Response({
            "status": "error", 
            "message": "Внутрішня помилка сервера при оновленні сповіщень"
        }, status=500)







class ChatHistoryView(generics.ListAPIView):
    serializer_class = ChatMessageSerializer

    def get_queryset(self):
        chat_id = self.kwargs['chat_id']
        return ChatMessage.objects.filter(chat_id=chat_id).order_by('timestamp')
    


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def mark_single_notification_as_read(request, pk):

    start_time = time.time()
    user_name = request.user.username if request.user.is_authenticated else "unknown"

    try:
       
        from records.models import ChatMessage
        contractor_bin, contractor_guid = resolve_contractor(request)
        
        notification = ChatMessage.objects.get(pk=pk, recipient=contractor_bin)
        notification.is_read = True
        if notification.is_notification and notification.notification_read_at is None:
            notification.notification_read_at = timezone.now()
        notification.save()

        duration = time.time() - start_time

        # 3. Лог успіху
        # logger.info(f"Notification {pk} marked as read by {user_name}", extra={
        #     'tags': {
        #         'action': 'mark_single_notification_read',
        #         'status': 'success',
        #         'notification_id': pk,
        #         'user': user_name,
        #         'contractor': contractor_guid,
        #         'duration_sec': round(duration, 4)
        #     }
        # })
        
        return Response({"status": "success"})
    
    except ChatMessage.DoesNotExist:
        logger.warning(f"Notification {pk} not found for user {user_name}", extra={
            'tags': {
                'action': 'mark_single_notification_read',
                'status': 'not_found',
                'notification_id': pk
            }
        })
        return Response({"status": "error", "message": "Notification not found"}, status=404)
    



class PortalManagerReportView(APIView):
    """
    Повертає звіт про менеджерів та закріплених за ними дилерів порталу.
    Викликає SQL-процедуру та повертає чистий JSON.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):

        start_time = time.time()
        user_name = request.user.username if request.user.is_authenticated else "unknown"
        requester_role = str(getattr(request.user, "role", "") or "").strip().lower()

        if requester_role not in {"admin", "branch_manager", "branches_director"}:
            return Response({"detail": "Доступ заборонено"}, status=403)

        allowed_manager_guids = None
        if requester_role in {"branch_manager", "branches_director"}:
            manager_users = CustomUser.objects.filter(
                is_active=True,
                role__in=("manager", "region_manager", "branch_manager", "branches_director"),
                user_id_1C__isnull=False,
            )
            if requester_role == "branch_manager":
                if not request.user.branch_id:
                    manager_users = manager_users.none()
                else:
                    manager_users = manager_users.filter(branch_id=request.user.branch_id)
            else:
                manager_users = manager_users.filter(branch__isnull=False)

            allowed_manager_guids = {
                bin_to_guid_1c(bytes(value)).strip().lower()
                for value in manager_users.values_list("user_id_1C", flat=True)
                if value
            }

        # logger.info(f"User {user_name} requested Portal Manager Report", extra={
        #     'tags': {
        #         'action': 'get_manager_report',
        #         'user': user_name
        #     }
        # })

        try:
            with connection.cursor() as cursor:
       
                cursor.execute("EXEC [dbo].[GetPortalManagersWithDealers]")
                
             
                columns = [col[0] for col in cursor.description]
                
              
                managers_list = []
                for row in cursor.fetchall():
                
                    row_dict = dict(zip(columns, row))
                    
     
                    if row_dict.get("ManagerID"):
                        row_dict["ManagerID"] = bin_to_guid_1c(row_dict["ManagerID"])

                    if (
                        allowed_manager_guids is not None
                        and str(row_dict.get("ManagerID") or "").strip().lower()
                        not in allowed_manager_guids
                    ):
                        continue
                    
                    managers_list.append(row_dict)

            duration = time.time() - start_time

            logger.info(f"Portal Manager Report generated successfully", extra={
                'tags': {
                    'action': 'get_manager_report',
                    'status': 'success',
                    'count': len(managers_list),
                    'duration_sec': round(duration, 4)
                }
            })

            return Response({
                "success": True,
                "count": len(managers_list),
                "managers": managers_list
            })

        except Exception as e:
            duration = time.time() - start_time
   
            logger.error(f"PortalManagerReport error: {str(e)}", exc_info=True, extra={
                'tags': {
                    'action': 'get_manager_report',
                    'status': 'error',
                    'duration_sec': round(duration, 4)
                }
            })
            
            return Response({
                "success": False, 
                "error": "Не вдалося отримати звіт з бази даних."
            }, status=500)
        


import os
import time
import mimetypes
import logging
import tempfile
from urllib.parse import unquote, quote
import smbclient
from django.conf import settings
from django.http import Http404, StreamingHttpResponse
from django.db import connection, DatabaseError
from django.shortcuts import redirect
from rest_framework.decorators import api_view, permission_classes
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from ranged_fileresponse import RangedFileResponse


from django.http import StreamingHttpResponse, Http404
from django.shortcuts import redirect
from urllib.parse import quote, unquote
import mimetypes
import os
import tempfile
import smbclient


def content_disposition_header(disposition, filename):
    safe_ascii = filename.encode("ascii", "ignore").decode() or "file"
    quoted = quote(filename)
    return f'{disposition}; filename="{safe_ascii}"; filename*=UTF-8\'\'{quoted}'


@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def download_calc(request, order_guid, file_guid):
    filename = request.GET.get("filename")

    if not filename:
        raise Http404("Filename is required")

    filename = unquote(filename)
    file_ext = os.path.splitext(filename.lower())[1]

    content_types = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".txt": "text/plain; charset=utf-8",
        ".xml": "application/xml",
        ".zkz": "application/octet-stream",
    }

    content_type = content_types.get(file_ext)
    if not content_type:
        content_type, _ = mimetypes.guess_type(filename)
        content_type = content_type or "application/octet-stream"

    inline_extensions = [".pdf", ".jpg", ".jpeg", ".png", ".webp", ".txt"]
    disposition = "inline" if file_ext in inline_extensions else "attachment"

    remote_path = (
        f"/{settings.SMB_SERVER}/{settings.SMB_SHARE}/"
        f"Заявка на просчет (ВМ)/{order_guid}/{file_guid}/{filename}"
    )

    try:
        _ensure_smb_session()
        stat = smbclient.stat(remote_path)
        file_handle = smbclient.open_file(remote_path, mode="rb")

        response = StreamingHttpResponse(file_handle, content_type=content_type)
        response["Content-Length"] = stat.st_size
        response["Content-Disposition"] = content_disposition_header(disposition, filename)
        response["Access-Control-Expose-Headers"] = "Content-Disposition, Content-Length"

        return response

    except Exception as smb_error:
        logger.warning(
            f"SMB calculation file missing, switching to DB fallback. Path: {remote_path} | Reason: {str(smb_error)}",
            extra={"tags": {"action": "download_calc", "stage": "smb_fallback"}}
        )

    try:
        binary_guid = guid_to_1c_bin(file_guid)

        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC [dbo].[GetBinaryFile] @FileLink = %s",
                [binary_guid]
            )
            row = cursor.fetchone()

        if not row or not row[0]:
            return redirect(f"{settings.FRONTEND_URL}file-preview/not-found?filename={quote(filename)}")

        raw_db_blob = row[0]
        db_filename = row[1] or filename
        if not os.path.splitext(filename)[1] and db_filename:
            filename = str(db_filename).strip()

        file_bytes = extract_1c_download_binary(raw_db_blob, filename=filename)

        if not file_bytes:
            return redirect(f"{settings.FRONTEND_URL}file-preview/corrupted?filename={quote(filename)}")

        current_ext = os.path.splitext(filename)[1]

        if not current_ext:
            detected_ext = guess_extension_from_bytes(file_bytes[:32])
            if detected_ext:
                filename += detected_ext
                file_ext = detected_ext.lower()

        content_type = content_types.get(file_ext)
        if not content_type:
            content_type, _ = mimetypes.guess_type(filename)
            content_type = content_type or "application/octet-stream"

        disposition = "inline" if file_ext in inline_extensions else "attachment"

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=file_ext)
        tmp.write(file_bytes)
        tmp.close()

        response = RangedFileResponse(
            request,
            open(tmp.name, "rb"),
            content_type=content_type
        )

        response["Content-Length"] = str(len(file_bytes))
        response["Content-Disposition"] = content_disposition_header(disposition, filename or db_filename)
        response["Access-Control-Expose-Headers"] = "Content-Disposition, Content-Length"

        return response

    except Exception as db_error:
        logger.exception(f"Critical error in download_calc DB extraction: {str(db_error)}")
        return redirect(f"{settings.FRONTEND_URL}file-preview/not-found?filename={quote(filename)}")

@extend_schema(
    summary="Отримати список файлів прорахунку",
    description=(
        "Повертає список усіх файлів (ZKZ, фото, документи), які прив'язані до "
        "конкретної заявки на прорахунок в 1С.\n\n"
        "Дані вичитуються через SQL-процедуру `dbo.GetOrdersFiles`.\n"
        "Використовується для первинного рендерингу списку всередині React-модалки прев'ю."
    ),
    parameters=[
        OpenApiParameter(
            name="order_guid",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.PATH,
            description="GUID заявки на прорахунок (order_guid)",
            required=True,
        ),
    ],
    responses={
        200: {
            "type": "object",
            "properties": {
                "status": {"type": "string", "example": "success"},
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fileGuid": {"type": "string", "example": "b1b2c3d4-..."},
                            "fileName": {"type": "string", "example": "чертеж.png"},
                            "type": {"type": "string", "example": "Фото обьекта"},
                            "date": {"type": "string", "format": "date-time"}
                        }
                    }
                }
            }
        },
        400: {"description": "Некоректний формат GUID"},
        500: {"description": "Внутрішня помилка сервера або БД"}
    },
    tags=["order"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated]) # Або ваша кастомна IsAuthenticatedOr1CApiKey
def get_calc_files(request, order_guid):
    """
    Отримує список метаданих файлів (ZKZ, фото) для модалки.
    """
    start_time = time.time()
    
    if not order_guid or len(str(order_guid)) < 32:
        return Response({"status": "error", "message": "Invalid GUID format"}, status=400)

    try:
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetCalcFiles @OrderLinkGUID=%s", [str(order_guid)])
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()

        files = []
        for row in rows:
            row_dict = dict(zip(columns, row))
            
            f_guid = row_dict.get("File_GUID")
            f_name = str(
                row_dict.get("File_FileName")
                or row_dict.get("File_Name")
                or ""
            ).strip()
            f_type = str(row_dict.get("File_DataType_Name") or "Файл").strip()
            f_date = row_dict.get("File_Date")
            normalized_type = f_type.lower()
            can_preview = "фото" in normalized_type

            # 1C can store a BLOB without a file name. Keep a neutral name with no
            # guessed extension: the download endpoint determines the real format
            # from file bytes. Preview permission is taken from File_DataType_Name.
            if not f_name:
                short_id = str(f_guid)[:8] if f_guid else "unknown"
                f_name = f"file_{short_id}"

            files.append({
                "fileGuid": f_guid,
                "fileName": f_name,
                "type": f_type,
                "canPreview": can_preview,
                "date": f_date,
            })

        return Response({"status": "success", "files": files}, status=200)

    except Exception as e:
        # logger.error(f"Error in get_calc_files: {e}")
        return Response({"status": "error", "message": "Внутрішня помилка сервера"}, status=500)
    


from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services.manager_service import (
    get_manager_by_contractor,
    get_telegram_id_by_manager,
)
from .services.telegram_service import send_telegram_message, send_telegram_file
from .services.video_processing import maybe_prepare_video_upload

import os

from rest_framework.decorators import api_view
from rest_framework.response import Response

from backend.utils.GuidToBin1C import guid_to_1c_bin

from .models import ChatMessage, ChatMessageAttachment, ChatTelegramMap
from .services.manager_service import (
    get_manager_by_contractor,
    get_telegram_id_by_manager,
)
from .services.telegram_service import (
    send_telegram_message,
    send_telegram_file,
)


def detect_message_type(file_obj):
    if not file_obj:
        return "text"

    content_type = file_obj.content_type or ""

    if content_type.startswith("image/"):
        return "image"

    if content_type.startswith("video/"):
        return "video"

    if content_type.startswith("audio/"):
        return "voice"

    return "file"


def get_attachment_file_extension(filename):
    if not filename:
        return None

    ext = os.path.splitext(filename)[1]

    if not ext:
        return None

    return ext.replace(".", "").lower()

@api_view(["POST"])
def send_support_notification_to_telegram(request):
    contractor_id = request.data.get("contractorId")
    text = request.data.get("text") or "Нове повідомлення"
    client_name = request.data.get("clientName") or ""

    file_obj = request.FILES.get("file")
    message_type = request.data.get("messageType") or detect_message_type(file_obj)
    upload_file_obj = file_obj
    video_was_compressed = False

    if file_obj and message_type == "video":
        upload_file_obj, video_was_compressed, _ = maybe_prepare_video_upload(file_obj)

    if not contractor_id:
        return Response({"success": False, "error": "contractorId is required"}, status=400)

    try:
        contractor_bin = guid_to_1c_bin(contractor_id)
    except Exception as e:
        return Response({"success": False, "error": f"Invalid contractorId: {e}"}, status=400)

    manager_guid = get_manager_by_contractor(contractor_id)

    if not manager_guid:
        return Response({"success": False, "error": "Не знайдено менеджера для контрагента"}, status=404)

    telegram_id = get_telegram_id_by_manager(manager_guid)

    if not telegram_id:
        return Response({"success": False, "error": "Не знайдено Telegram ID менеджера"}, status=404)

    chat_id = f"support_{contractor_id}"

    message = ChatMessage.objects.create(
        chat_id=chat_id,
        text=text,
        author=contractor_bin,      # автор — дилер/контрагент
        recipient=manager_guid,     # отримувач — менеджер
        is_read=False,
        is_sent_vtg=False,
        is_notification=False,
        event_type="support",
        related_object_id=None,
        transaction_type_id=4,
    )

    attachment = None

    if upload_file_obj:
        file_bytes = upload_file_obj.read()
        upload_file_obj.seek(0)

        attachment = ChatMessageAttachment.objects.create(
            MessageId=message,
            AttachmentType=message_type,
            FileName=upload_file_obj.name,
            OriginalFileName=upload_file_obj.name,
            MimeType=upload_file_obj.content_type,
            FileExtension=get_attachment_file_extension(upload_file_obj.name),
            FileSize=upload_file_obj.size,
            FileData=file_bytes,
        )

    tg_text = f"""
<b>Нове звернення в підтримку</b>

{text}

Клієнт:
<code>{client_name}</code>

Щоб відповісти дилеру — натисніть Відповісти на це повідомлення.
"""

    fallback_download_url = None

    if attachment:
        from .services.attachment_tokens import build_support_chat_attachment_url

        fallback_download_url = build_support_chat_attachment_url(
            attachment.Id,
            "download_support_chat_attachment",
            request=request,
            absolute=True,
        )

    if upload_file_obj:
        upload_file_obj.seek(0)
        tg_response = send_telegram_file(
            telegram_chat_id=telegram_id,
            file_obj=upload_file_obj,
            caption=tg_text
        )
    else:
        tg_response = send_telegram_message(
            telegram_chat_id=telegram_id,
            text=tg_text
        )

    telegram_chat_id = int(telegram_id)
    telegram_message_id = None
    telegram_sent = bool(isinstance(tg_response, dict) and tg_response.get("ok"))
    telegram_error = None
    is_too_large_video = bool(
        attachment
        and message_type == "video"
        and isinstance(tg_response, dict)
        and (
            tg_response.get("status_code") == 413
            or "too large" in (tg_response.get("error", "").lower())
            or "завеликий" in (tg_response.get("error", "").lower())
        )
    )

    if telegram_sent:
        telegram_message_id = int(tg_response["result"]["message_id"])

        ChatTelegramMap.objects.create(
            MessageId=message,
            ChatId=chat_id,
            TelegramChatId=telegram_chat_id,
            TelegramMessageId=telegram_message_id,
            TelegramReplyToMessageId=None,
            Direction="PortalToTelegram",
        )

        message.is_sent_vtg = True
        message.save(update_fields=["is_sent_vtg"])
    else:
        telegram_error = (
            tg_response.get("description")
            or tg_response.get("error")
            or "Не вдалося надіслати повідомлення в Telegram"
        )

        if fallback_download_url and attachment:
            if is_too_large_video:
                fallback_text = (
                    f"{tg_text}\n\n"
                    f"<b>Відео завелике для надсилання напряму в Telegram.</b>\n"
                    f"Файл: <code>{attachment.OriginalFileName or attachment.FileName or 'file'}</code>\n"
                    f"<a href=\"{fallback_download_url}\">Завантажити відео</a>"
                )
            else:
                fallback_text = (
                    f"{tg_text}\n\n"
                    f"<b>Вкладення не вдалося завантажити напряму в Telegram.</b>\n"
                    f"Файл: <code>{attachment.OriginalFileName or attachment.FileName or 'file'}</code>\n"
                    f"<a href=\"{fallback_download_url}\">Завантажити файл</a>"
                )

            fallback_response = send_telegram_message(
                telegram_chat_id=telegram_id,
                text=fallback_text,
            )

            if isinstance(fallback_response, dict) and fallback_response.get("ok"):
                telegram_sent = True
                telegram_error = None
                telegram_message_id = int(fallback_response["result"]["message_id"])

                ChatTelegramMap.objects.create(
                    MessageId=message,
                    ChatId=chat_id,
                    TelegramChatId=telegram_chat_id,
                    TelegramMessageId=telegram_message_id,
                    TelegramReplyToMessageId=None,
                    Direction="PortalToTelegram",
                )

                message.is_sent_vtg = True
                message.save(update_fields=["is_sent_vtg"])
            else:
                telegram_error = (
                    fallback_response.get("description")
                    or fallback_response.get("error")
                    or telegram_error
                )

    return Response({
        "success": True,
        "chatId": chat_id,
        "messageId": message.id,
        "attachmentId": attachment.Id if attachment else None,
        "telegramId": telegram_chat_id,
        "telegramMessageId": telegram_message_id,
        "telegramSent": telegram_sent,
        "telegramError": telegram_error,
        "videoCompressed": video_was_compressed,
    })


@api_view(["POST"])
def send_faq_expert_request(request):
    from django.conf import settings
    from django.core.mail import EmailMessage
    from django.utils.html import escape

    telegram_chat_id = 716230412
    recipient_email = "tania.flyora@gmail.com"

    text = str(request.data.get("text") or "").strip()
    context_title = str(request.data.get("contextTitle") or "").strip()

    if not text:
        return Response({"success": False, "error": "text is required"}, status=400)

    user = getattr(request, "user", None)
    full_name = getattr(user, "full_name", None) or getattr(user, "username", None) or "Невідомий користувач"
    phone_number = getattr(user, "phone_number", None) or "Не вказано"
    email = getattr(user, "email", None) or "Не вказано"
    role = getattr(user, "role", None) or "Не вказано"

    telegram_text = (
        "<b>Нове звернення з FAQ: Запитати в експерта</b>\n\n"
        f"<b>Користувач:</b> {escape(str(full_name))}\n"
        f"<b>Роль:</b> {escape(str(role))}\n"
        f"<b>Телефон:</b> {escape(str(phone_number))}\n"
        f"<b>Email:</b> {escape(str(email))}\n"
        f"<b>Тема FAQ:</b> {escape(context_title or 'Загальне питання')}\n\n"
        f"<b>Повідомлення:</b>\n{escape(text)}"
    )

    email_body = (
        "Нове звернення з FAQ: Запитати в експерта\n\n"
        f"Користувач: {full_name}\n"
        f"Роль: {role}\n"
        f"Телефон: {phone_number}\n"
        f"Email: {email}\n"
        f"Тема FAQ: {context_title or 'Загальне питання'}\n\n"
        f"Повідомлення:\n{text}"
    )

    telegram_sent = False
    email_sent = False
    errors = []

    try:
        tg_response = send_telegram_message(
            telegram_chat_id=telegram_chat_id,
            text=telegram_text,
        )
        telegram_sent = bool(isinstance(tg_response, dict) and tg_response.get("ok"))
        if not telegram_sent:
            errors.append(
                tg_response.get("description")
                or tg_response.get("error")
                or "Не вдалося надіслати повідомлення в Telegram"
            )
    except Exception as exc:
        errors.append(f"Telegram error: {exc}")

    try:
        mail = EmailMessage(
            subject="Нове звернення з FAQ: Запитати в експерта",
            body=email_body,
            from_email=settings.EMAIL_HOST_USER,
            to=[recipient_email],
            reply_to=[email] if email and email != "Не вказано" else None,
        )
        mail.send(fail_silently=False)
        email_sent = True
    except Exception as exc:
        errors.append(f"Email error: {exc}")

    success = telegram_sent or email_sent

    return Response(
        {
            "success": success,
            "telegramSent": telegram_sent,
            "emailSent": email_sent,
            "errors": errors,
        },
        status=200 if success else 502,
    )




from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
import json

from backend.utils.GuidToBin1C import guid_to_1c_bin
from .models import ChatMessage, ChatTelegramMap


from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.conf import settings
import json

from .models import ChatMessage, ChatTelegramMap, ChatMessageAttachment
from .services.telegram_service import download_telegram_file


SUPPORT_TRANSACTION_TYPE_ID = 4
TELEGRAM_BOT_VIDEO_IMPORT_LIMIT_BYTES = 20 * 1024 * 1024

@csrf_exempt
def telegram_webhook(request):
    api_key = request.headers.get("X-API-KEY")

    if getattr(settings, "INTERNAL_API_KEY", None):
        if api_key != settings.INTERNAL_API_KEY:
            return JsonResponse({"error": "Unauthorized"}, status=401)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"ok": False, "error": "Invalid JSON"}, status=400)

    msg = data.get("message")
    if not msg:
        return JsonResponse({"ok": True})

    telegram_chat_id = int(msg["chat"]["id"])
    telegram_message_id = int(msg["message_id"])

    reply = msg.get("reply_to_message")
    if not reply:
        return JsonResponse({"ok": True, "ignored": "not a reply"})

    reply_to_message_id = int(reply["message_id"])

    tg_map = ChatTelegramMap.objects.select_related("MessageId").filter(
        TelegramChatId=telegram_chat_id,
        TelegramMessageId=reply_to_message_id
    ).first()

    if not tg_map:
        return JsonResponse({
            "ok": True,
            "ignored": "reply source message not found"
        })

    original_message = tg_map.MessageId

    text = msg.get("text") or msg.get("caption") or ""

    manager_message = ChatMessage.objects.create(
        chat_id=tg_map.ChatId,
        text=text,
        author=original_message.recipient,     # автор — менеджер
        recipient=original_message.author,     # отримувач — дилер/контрагент
        is_read=False,
        is_sent_vtg=True,
        is_notification=False,
        event_type="support_reply",
        related_object_id=None,
        transaction_type_id=SUPPORT_TRANSACTION_TYPE_ID,
    )

    attachment = None
    telegram_attachment = extract_telegram_attachment(msg)

    def send_large_video_upload_prompt(file_name):
        note_prefix = f"{text}\n\n" if text else ""
        manager_message.text = f"{note_prefix}{SUPPORT_LARGE_VIDEO_UPLOAD_NOTE}"
        manager_message.save(update_fields=["text"])

        _, signed_upload_token = create_large_video_upload_token(
            message=manager_message,
            original_file_name=file_name,
            telegram_chat_id=telegram_chat_id,
            telegram_message_id=telegram_message_id,
        )
        upload_portal_url = build_large_video_upload_portal_url(signed_upload_token)
        reply_markup = {
            "inline_keyboard": [[
                {
                    "text": "Завантажити відео в портал",
                    "url": upload_portal_url,
                }
            ]]
        }

        return send_telegram_message(
            telegram_chat_id=telegram_chat_id,
            text=(
                "Відео завелике для втоматичного імпорту в портал.\n\n"
                "Натисніть кнопку нижче та завантажте його через портал.\n\n"
                "Посилання для завантаження дійсне протягом 2 годин."
            ),
            reply_markup=reply_markup
        )

    if telegram_attachment:
        if (
            telegram_attachment["type"] == "video"
            and (telegram_attachment.get("file_size") or 0) > TELEGRAM_BOT_VIDEO_IMPORT_LIMIT_BYTES
        ):
            send_large_video_upload_prompt(telegram_attachment["file_name"])
        else:
            downloaded = download_telegram_file(telegram_attachment["file_id"])

            file_name = telegram_attachment["file_name"]
            mime_type = telegram_attachment["mime_type"]
            downloaded_bytes = downloaded.get("bytes") if isinstance(downloaded, dict) else None

            if downloaded_bytes:
                attachment = ChatMessageAttachment.objects.create(
                    MessageId=manager_message,
                    AttachmentType=telegram_attachment["type"],
                    FileName=file_name,
                    OriginalFileName=file_name,
                    MimeType=mime_type,
                    FileExtension=get_extension_from_name(file_name),
                    FileSize=telegram_attachment.get("file_size") or downloaded.get("file_size"),
                    FileData=downloaded_bytes,
                    DurationSeconds=telegram_attachment.get("duration"),
                )
            elif telegram_attachment["type"] == "video":
                send_large_video_upload_prompt(file_name)

    ChatTelegramMap.objects.create(
        MessageId=manager_message,
        ChatId=tg_map.ChatId,
        TelegramChatId=telegram_chat_id,
        TelegramMessageId=telegram_message_id,
        TelegramReplyToMessageId=reply_to_message_id,
        Direction="TelegramToPortal",
    )

    return JsonResponse({
        "ok": True,
        "messageId": manager_message.id,
        "attachmentId": attachment.Id if attachment else None,
        "chatId": tg_map.ChatId,
    })

import os
import mimetypes

TELEGRAM_VIDEO_DOCUMENT_EXTENSIONS = {"mp4", "mov", "avi", "mkv", "webm", "m4v"}


def get_extension_from_name(filename):
    if not filename:
        return None

    ext = os.path.splitext(filename)[1]
    if not ext:
        return None

    return ext.replace(".", "").lower()


def extract_telegram_attachment(msg):
    """
    Повертає:
    {
        "type": "image/video/voice/audio/file",
        "file_id": "...",
        "file_name": "...",
        "mime_type": "...",
        "file_size": 123
    }
    або None
    """

    if msg.get("photo"):
        photo = msg["photo"][-1]

        return {
            "type": "image",
            "file_id": photo["file_id"],
            "file_name": f"telegram_photo_{photo['file_unique_id']}.jpg",
            "mime_type": "image/jpeg",
            "file_size": photo.get("file_size"),
        }

    if msg.get("video"):
        video = msg["video"]

        return {
            "type": "video",
            "file_id": video["file_id"],
            "file_name": video.get("file_name") or f"telegram_video_{video['file_unique_id']}.mp4",
            "mime_type": video.get("mime_type") or "video/mp4",
            "file_size": video.get("file_size"),
        }

    if msg.get("animation"):
        animation = msg["animation"]

        return {
            "type": "video",
            "file_id": animation["file_id"],
            "file_name": animation.get("file_name") or f"telegram_animation_{animation['file_unique_id']}.mp4",
            "mime_type": animation.get("mime_type") or "video/mp4",
            "file_size": animation.get("file_size"),
            "duration": animation.get("duration"),
        }

    if msg.get("voice"):
        voice = msg["voice"]

        return {
            "type": "voice",
            "file_id": voice["file_id"],
            "file_name": f"telegram_voice_{voice['file_unique_id']}.ogg",
            "mime_type": voice.get("mime_type") or "audio/ogg",
            "file_size": voice.get("file_size"),
            "duration": voice.get("duration"),
        }

    if msg.get("audio"):
        audio = msg["audio"]

        return {
            "type": "audio",
            "file_id": audio["file_id"],
            "file_name": audio.get("file_name") or f"telegram_audio_{audio['file_unique_id']}.mp3",
            "mime_type": audio.get("mime_type") or "audio/mpeg",
            "file_size": audio.get("file_size"),
            "duration": audio.get("duration"),
        }

    if msg.get("document"):
        document = msg["document"]
        document_name = document.get("file_name") or f"telegram_file_{document['file_unique_id']}"
        document_mime_type = (
            document.get("mime_type")
            or mimetypes.guess_type(document_name)[0]
            or "application/octet-stream"
        )
        document_extension = get_extension_from_name(document_name)
        attachment_type = "file"

        if (
            document_mime_type.startswith("video/")
            or document_extension in TELEGRAM_VIDEO_DOCUMENT_EXTENSIONS
        ):
            attachment_type = "video"

        return {
            "type": attachment_type,
            "file_id": document["file_id"],
            "file_name": document_name,
            "mime_type": document_mime_type,
            "file_size": document.get("file_size"),
        }

    return None




from django.http import FileResponse, Http404
from rest_framework.decorators import api_view
from rest_framework.response import Response
from io import BytesIO

from .models import ChatMessage, ChatMessageAttachment
from .services.attachment_tokens import (
    build_support_chat_attachment_url,
    validate_support_chat_attachment_token,
)
from .models import ChatLargeVideoUploadToken
from .services.large_video_upload_tokens import (
    build_large_video_upload_portal_url,
    create_large_video_upload_token,
    mark_large_video_upload_token_used,
    validate_large_video_upload_signed_token,
)
from django.utils import timezone
from datetime import timedelta


SUPPORT_TRANSACTION_TYPE_ID = 4
SUPPORT_VIDEO_RETENTION_HOURS = 24
SUPPORT_LARGE_VIDEO_UPLOAD_NOTE = (
    "Відео завелике для прямої передачі в портал. "
    "Зачекайте будь ласка поки менеджер завантажити його."
)


def is_support_video_attachment_available(attachment):
    if attachment.AttachmentType != "video":
        return True

    token_record = (
        ChatLargeVideoUploadToken.objects
        .filter(uploaded_attachment_id=attachment.Id, is_used=True)
        .only("id")
        .first()
    )
    if not token_record:
        return True

    created_at = getattr(attachment, "CreatedAt", None)
    if not created_at:
        return True

    return created_at >= timezone.now() - timedelta(hours=SUPPORT_VIDEO_RETENTION_HOURS)


def get_support_video_attachment_expiry(attachment):
    created_at = getattr(attachment, "CreatedAt", None)
    if attachment.AttachmentType != "video" or not created_at:
        return None

    token_record = (
        ChatLargeVideoUploadToken.objects
        .filter(uploaded_attachment_id=attachment.Id, is_used=True)
        .only("id")
        .first()
    )
    if not token_record:
        return None

    return created_at + timedelta(hours=SUPPORT_VIDEO_RETENTION_HOURS)


def serialize_chat_message(message, target_language="uk", translated_cache=None, request=None):
    attachments = []

    for a in message.attachments.all():
        is_available = is_support_video_attachment_available(a)
        expires_at = get_support_video_attachment_expiry(a)

        attachments.append({
            "id": a.Id,
            "type": a.AttachmentType,  # image/video/voice/audio/file
            "fileName": a.FileName,
            "originalFileName": a.OriginalFileName,
            "mimeType": a.MimeType,
            "fileExtension": a.FileExtension,
            "fileSize": a.FileSize,
            "durationSeconds": a.DurationSeconds,
            "url": build_support_chat_attachment_url(
                a.Id,
                "get_support_chat_attachment",
                request=request,
            ) if is_available else None,
            "downloadUrl": build_support_chat_attachment_url(
                a.Id,
                "download_support_chat_attachment",
                request=request,
            ) if is_available else None,
            "isAvailable": is_available,
            "availableUntil": expires_at.isoformat() if expires_at else None,
        })

    original_text = message.text or ""

    return {
        "id": message.id,
        "chatId": message.chat_id,
        "timestamp": message.timestamp,
        "text": original_text,
        "original_text": original_text,
        "message_language": "uk",
        "display_language": normalize_portal_language(target_language, fallback="uk"),
        "is_auto_translated": False,
        "isRead": message.is_read,
        "eventType": message.event_type,
        "direction": "outgoing" if message.event_type == "support" else "incoming",
        "attachments": attachments,
    }


@api_view(["GET"])
def get_support_chat_history(request):
    contractor_id = request.GET.get("contractorId")
    requested_language = get_requested_portal_language(request, fallback="uk")

    if not contractor_id:
        return Response({
            "success": False,
            "error": "contractorId is required"
        }, status=400)

    chat_id = f"support_{contractor_id}"

    messages = (
        ChatMessage.objects
        .filter(
            chat_id=chat_id,
            transaction_type_id=SUPPORT_TRANSACTION_TYPE_ID
        )
        .prefetch_related("attachments")
        .order_by("timestamp")
    )

    return Response({
        "success": True,
        "chatId": chat_id,
        "messages": [serialize_chat_message(m, requested_language, request=request) for m in messages],
    })


def build_large_video_upload_error_payload(status_code):
    if status_code == "used":
        return {"success": False, "error": "Посилання вже використано.", "code": "used"}
    if status_code == "expired":
        return {"success": False, "error": "Термін дії посилання закінчився.", "code": "expired"}
    if status_code == "mismatch":
        return {"success": False, "error": "Недійсне посилання.", "code": "invalid"}
    if status_code == "missing":
        return {"success": False, "error": "Недійсне посилання.", "code": "invalid"}

    return {"success": False, "error": "Недійсне посилання.", "code": "invalid"}


def _can_access_support_chat_attachment(request, attachment_id):
    if bool(getattr(getattr(request, "user", None), "is_authenticated", False)):
        return True, None, None

    token = request.GET.get("token")
    if not token:
        return False, "missing", "Attachment token is required"

    is_valid, reason = validate_support_chat_attachment_token(attachment_id, token)
    if is_valid:
        return True, None, None

    if reason == "expired":
        return False, "expired", "Attachment token has expired"

    return False, "invalid", "Attachment token is invalid"


@api_view(["GET"])
def get_support_chat_attachment(request, attachment_id):
    has_access, error_code, error_message = _can_access_support_chat_attachment(
        request,
        attachment_id,
    )
    if not has_access:
        return Response(
            {"success": False, "error": error_message},
            status=410 if error_code == "expired" else 403,
        )

    try:
        attachment = ChatMessageAttachment.objects.get(Id=attachment_id)
    except ChatMessageAttachment.DoesNotExist:
        raise Http404("Attachment not found")

    if not is_support_video_attachment_available(attachment):
        return Response(
            {"success": False, "error": "Відео більше недоступне у чаті."},
            status=410,
        )

    file_bytes = attachment.FileData

    response = FileResponse(
        BytesIO(file_bytes),
        content_type=attachment.MimeType or "application/octet-stream"
    )

    response["Content-Disposition"] = (
        f'inline; filename="{attachment.OriginalFileName or attachment.FileName or "file"}"'
    )

    return response


@api_view(["GET"])
def download_support_chat_attachment(request, attachment_id):
    has_access, error_code, error_message = _can_access_support_chat_attachment(
        request,
        attachment_id,
    )
    if not has_access:
        return Response(
            {"success": False, "error": error_message},
            status=410 if error_code == "expired" else 403,
        )

    try:
        attachment = ChatMessageAttachment.objects.get(Id=attachment_id)
    except ChatMessageAttachment.DoesNotExist:
        raise Http404("Attachment not found")

    if not is_support_video_attachment_available(attachment):
        return Response(
            {"success": False, "error": "Відео більше недоступне у чаті."},
            status=410,
        )

    download_name = attachment.OriginalFileName or attachment.FileName or "file"
    response = FileResponse(
        BytesIO(attachment.FileData),
        as_attachment=True,
        filename=download_name,
        content_type=attachment.MimeType or "application/octet-stream",
    )

    if attachment.FileSize:
        response["Content-Length"] = str(attachment.FileSize)

    response["X-Content-Type-Options"] = "nosniff"
    return response


@api_view(["GET", "POST"])
def support_large_video_upload(request):
    signed_token = request.GET.get("token") or request.data.get("token")
    token_record, status_code = validate_large_video_upload_signed_token(signed_token)

    if status_code != "ok":
        payload = build_large_video_upload_error_payload(status_code)
        http_status = 410 if status_code in {"used", "expired"} else 403
        return Response(payload, status=http_status)

    if request.method == "GET":
        return Response({
            "success": True,
            "chatId": token_record.chat_id,
            "messageId": token_record.message_id,
            "originalFileName": token_record.original_file_name,
            "expiresAt": token_record.expires_at,
            "used": token_record.is_used,
        })

    file_obj = request.FILES.get("file")
    if not file_obj:
        return Response(
            {"success": False, "error": "Потрібно вибрати відеофайл.", "code": "missing_file"},
            status=400,
        )

    upload_message = token_record.message
    content_type = file_obj.content_type or ""
    file_extension = get_attachment_file_extension(file_obj.name) or ""
    is_video = content_type.startswith("video/") or file_extension in TELEGRAM_VIDEO_DOCUMENT_EXTENSIONS

    if not is_video:
        return Response(
            {"success": False, "error": "Дозволено завантажувати лише відео.", "code": "invalid_file_type"},
            status=400,
        )

    prepared_upload, _, _ = maybe_prepare_video_upload(file_obj)
    prepared_upload.seek(0)
    file_bytes = prepared_upload.read()
    prepared_upload.seek(0)

    attachment = ChatMessageAttachment.objects.create(
        MessageId=upload_message,
        AttachmentType="video",
        FileName=prepared_upload.name,
        OriginalFileName=prepared_upload.name,
        MimeType=prepared_upload.content_type or content_type or "video/mp4",
        FileExtension=get_attachment_file_extension(prepared_upload.name),
        FileSize=getattr(prepared_upload, "size", len(file_bytes)),
        FileData=file_bytes,
    )

    if SUPPORT_LARGE_VIDEO_UPLOAD_NOTE in (upload_message.text or ""):
        upload_message.text = (upload_message.text or "").replace(
            SUPPORT_LARGE_VIDEO_UPLOAD_NOTE,
            "Менеджер додав відео.",
        ).strip()
        upload_message.save(update_fields=["text"])

    mark_large_video_upload_token_used(token_record, attachment.Id)

    return Response({
        "success": True,
        "message": "Відео успішно завантажено.",
        "attachmentId": attachment.Id,
        "messageId": upload_message.id,
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_support_chat_as_read(request):
    contractor_id = request.data.get("contractorId") or request.GET.get("contractorId")

    if not contractor_id:
        return Response({
            "success": False,
            "error": "contractorId is required"
        }, status=400)

    chat_id = f"support_{contractor_id}"

    updated_count = ChatMessage.objects.filter(
        chat_id=chat_id,
        transaction_type_id=SUPPORT_TRANSACTION_TYPE_ID,
        is_read=False
    ).exclude(
        event_type="support"
    ).update(is_read=True)

    return Response({
        "success": True,
        "chatId": chat_id,
        "updatedCount": updated_count,
    })




from rest_framework.decorators import api_view
from rest_framework.response import Response




@api_view(["GET"])
def get_all_manager_list(request):
    try:
        managers = list(
            CustomUser.objects.filter(
                is_active=True,
                role__in=["manager", "region_manager", "branch_manager", "branches_director"],
            ).values(
                "id",
                "username",
                "full_name",
                "email",
                "phone_number",
                "role",
            )
        )

        return Response(
            {
                "success": True,
                "managers": managers,
            },
            status=200,
        )

    except Exception:
        logger.exception("Error in get_all_manager_list")

        return Response(
            {
                "success": False,
                "error": "Внутрішня помилка сервера",
            },
            status=500,
        )

