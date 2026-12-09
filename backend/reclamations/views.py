# from django.shortcuts import render
# from django.http import JsonResponse
# from django.views.decorators.csrf import csrf_exempt
# from django.db import connection
# import binascii
# import json
# from rest_framework import viewsets
# # from .serializers import ComplaintSerializer
# # from .serializers import ComplaintPhotoSerializer
# import base64
# from io import BytesIO
# from PIL import Image
# from rest_framework import viewsets, status
# from rest_framework.response import Response
# import uuid
# from django.db.models import Max
# import os
# import uuid
# from django.conf import settings
# from django.core.files.storage import FileSystemStorage
# from rest_framework.decorators import api_view, permission_classes
# from backend.utils.BinToGuid1C import bin_to_guid_1c
# from backend.utils.GuidToBin1C import guid_to_1c_bin
# from backend.utils.contractor import resolve_contractor
# from backend.utils.api_helpers import safe_view
# from backend.utils.dates import parse_date, clean_date
# from rest_framework.exceptions import ValidationError
# from backend.utils.onec_api import send_to_1c

# import subprocess
# import tempfile
# import mimetypes
# from urllib.parse import unquote
# from django.conf import settings
# from django.http import FileResponse, Http404
# from rest_framework.decorators import api_view, permission_classes

# from .utils import verify_media_token
# import mimetypes
# import subprocess
# import logging
# from urllib.parse import unquote

# from django.conf import settings
# from django.http import StreamingHttpResponse, Http404
# from rest_framework.decorators import api_view, permission_classes

# logger = logging.getLogger(__name__)
# import tempfile
# from django.http import FileResponse
# import mimetypes
# import subprocess
# import tempfile
# from urllib.parse import unquote

# from django.conf import settings
# from django.http import FileResponse, Http404
# from rest_framework.decorators import api_view, permission_classes

# from backend.permissions import IsAuthenticatedOr1CApiKey
# from rest_framework.permissions import AllowAny
# from rest_framework.decorators import api_view, permission_classes, authentication_classes
# from rest_framework.permissions import IsAuthenticated
# from rest_framework.authentication import SessionAuthentication
# from django.http import FileResponse, Http404
# import subprocess, tempfile, mimetypes
# from urllib.parse import unquote


# from rest_framework.decorators import api_view, permission_classes
# from rest_framework.response import Response
# from backend.permissions import IsAuthenticatedOr1CApiKey
# from .utils import generate_media_token, load_file_from_db, extract_1c_binary
# from django.http import FileResponse, Http404, HttpResponse
# from rest_framework.decorators import api_view, permission_classes
# from urllib.parse import unquote
# import tempfile
# import subprocess
# import mimetypes
# import os
# from django.shortcuts import redirect
# from django.conf import settings
# from urllib.parse import unquote, quote
# from urllib.parse import unquote, quote
# import mimetypes
# import tempfile
# import subprocess
# import os
# from django.http import JsonResponse
# from django.views.decorators.csrf import csrf_exempt
# from django.db import connection

# from backend.utils.GuidToBin1C import guid_to_1c_bin
# from backend.utils.BinToGuid1C import bin_to_guid_1c
# from django.http import Http404
# from django.shortcuts import redirect
# from django.db import connection
# from rest_framework.decorators import api_view, permission_classes

# from ranged_fileresponse import RangedFileResponse

# from backend.permissions import  IsAdminJWTOr1CApiKey, IsAuthenticatedOr1CApiKey

# import xml.etree.ElementTree as ET
# import base64
# import json
# from io import BytesIO
# from PIL import Image
# import requests # Необхідно встановити: pip install requests
# from rest_framework import viewsets, status
# from rest_framework.response import Response
# from django.conf import settings # Для налаштування URL
# # ... (Інші необхідні імпорти)

# # Припустимо, що у вашому settings.py є наступний рядок:
# # SOAP_ENDPOINT_URL = 'http://external-system/soap/reclamations' 

# import xml.etree.ElementTree as ET
# import base64
# import json
# from io import BytesIO
# from PIL import Image
# from rest_framework import viewsets, status
# from rest_framework.response import Response
# # requests більше не потрібен у режимі імітації

# import json
# import base64
# import requests

# from rest_framework import viewsets, status
# from rest_framework.response import Response

# from backend.utils.GuidToBin1C import guid_to_1c_bin
# from backend.utils.BinToGuid1C import bin_to_guid_1c
# import uuid

# from rest_framework.decorators import api_view, permission_classes
# from rest_framework.response import Response
# from django.db import connection

# from backend.permissions import IsAuthenticatedOr1CApiKey
# from backend.utils.GuidToBin1C import guid_to_1c_bin
# from backend.utils.BinToGuid1C import bin_to_guid_1c

# from django.http import JsonResponse
# from django.views.decorators.csrf import csrf_exempt
# from django.db import connection
# from drf_spectacular.utils import extend_schema, OpenApiTypes, inline_serializer, OpenApiParameter
# from backend.utils.BinToGuid1C import bin_to_guid_1c

# --- Стандартні бібліотеки Python ---
import os
import uuid
import json
import base64
import logging
import binascii
import mimetypes
import tempfile
import subprocess # nosec B404
from django.utils.crypto import get_random_string
from io import BytesIO
from urllib.parse import unquote, quote

# --- Сторонні бібліотеки (Django & DRF) ---
import requests
from PIL import Image
from django.conf import settings
from django.db import connection, models
from django.db.models import Max
from django.http import (
    JsonResponse, HttpResponse, FileResponse, 
    Http404, StreamingHttpResponse
)
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt
from django.core.files.storage import FileSystemStorage

from rest_framework import viewsets, status, serializers
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from drf_spectacular.utils import (
    extend_schema, OpenApiTypes, inline_serializer, OpenApiParameter
)
from ranged_fileresponse import RangedFileResponse

# --- Локальні модулі проекту (backend) ---
from backend.permissions import (
    IsAuthenticatedOr1CApiKey, 
    IsAdminJWTOr1CApiKey
)
from records.models import ChatMessage
from backend.utils.BinToGuid1C import bin_to_guid_1c, convert_row
from backend.utils.GuidToBin1C import guid_to_1c_bin, guid_to_1c_bin_2
from backend.utils.contractor import resolve_contractor
from backend.utils.api_helpers import safe_view
from backend.utils.dates import parse_date, clean_date
from backend.utils.onec_api import send_to_1c
from backend.utils.get_main_manager import get_contractor_main_manager_bin
from backend.utils.logging_setup import logger
from backend.maintenance_mode import build_maintenance_payload, get_maintenance_state


# --- Локальні модулі поточної аплікації (.) ---
from .utils import (
    verify_media_token, 
    generate_media_token, 
    load_file_from_db, 
    extract_1c_binary
)

# Налаштування логера


def get_maintenance_json_response():
    if not get_maintenance_state()["enabled"]:
        return None
    return JsonResponse(build_maintenance_payload(), status=503)






@extend_schema(
    summary="Отримати довідник причин рекламацій",
    description=(
        "Повертає список **причин рекламацій**.\n\n"
        " Дані беруться з SQL-процедури **dbo.GetComplaintsIssue**.\n\n"
        " **Доступ:**\n"
        "- JWT (користувач порталу)\n"
        "- або **1C API Key**\n\n"
        " Поле **Link** повертається як **GUID string** "
        "(конвертація з BINARY(16))."
    ),

)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def get_issue_complaints(request):
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response
    try:
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetComplaintsIssue")
            columns = [col[0] for col in cursor.description]

            results = []
            for row in cursor.fetchall():
                row_dict = dict(zip(columns, row))

                # BINARY(16) → GUID
                if isinstance(row_dict.get("Link"), (bytes, bytearray)):
                    row_dict["Link"] = bin_to_guid_1c(row_dict["Link"])

                results.append(row_dict)

        return Response({"issues": results})

    except Exception as e:

            logger.error(f"Error while get_issue_complaints: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'get_issue_complaints'
                    
                    }
                })
            return Response(
                {"error": "Internal Server Error. Спробуйте пізніше або зверніться до підтримки."}, 
                status=500
            )


@extend_schema(
    summary="Отримати способів вирішення рекламації",
    description=(
        "Повертає список **вирішень рекламації** для заданої причини.\n\n"
        " **reason_id** — GUID причини рекламації (рядок).\n\n"
        " Дані беруться з SQL-процедури **dbo.GetComplaintSolutions**.\n\n"
        " **Доступ:**\n"
        "- JWT (користувач порталу)\n"
        "- або **1C API Key**\n\n"
        " Поле **Link** у відповіді повертається як **GUID string** "
        "(конвертація з BINARY(16))."
    ),
    parameters=[
        OpenApiParameter(
            name="reason_id",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.PATH,
            description="GUID причини рекламації",
            required=True,
        ),
    ],
    
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def get_gm_solutions(request, reason_id):
    """
    Отримання рішень рекламації по reason_id (GUID).
    GET /api/complaints/solutions/<reason_id>/
    """

    if request.method != "GET":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    try:
        # 🔹 GUID (string) → BINARY(16)
        owner_bin = guid_to_1c_bin(reason_id)

        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC dbo.GetComplaintSolutions @Owner=%s",
                [owner_bin]
            )
            columns = [col[0] for col in cursor.description]

            results = []
            for row in cursor.fetchall():
                row_dict = dict(zip(columns, row))

                # 🔹 Link: BINARY(16) → GUID
                if isinstance(row_dict.get("Link"), (bytes, bytearray)):
                    row_dict["Link"] = bin_to_guid_1c(row_dict["Link"])

                results.append(row_dict)

        return JsonResponse({"solutions": results}, safe=False)

    except Exception as e:
            logger.error(
                f"Error get_gm_solutions {reason_id}: {str(e)}", 
                exc_info=True, extra={
                    'tags': {
                        'action': 'get_gm_solutions'
                    
                    }
                }
            )
            return Response(
                {"error": "Помилка сервера при отриманні даних"}, 
                status=500
            )


@extend_schema(
    summary="Отримати серії рекламації по замовленню",
    description=(
        "Повертає **серії рекламації** для вказаного номера замовлення.\n\n"
        " Дані беруться з SQL-процедури **dbo.GetComplaintSeriesByOrder**.\n\n"
        " **Доступ:**\n"
        "- **JWT**:\n"
        "  - *admin * → доступ до будь-якого контрагента\n"
        "  - *customer* → тільки до **свого** контрагента\n"
        "- **1C API Key** → доступ без обмежень\n\n"
        " **contractor (query-параметр)**:\n"
        "- необовʼязковий\n"
        "- GUID контрагента\n"
        "- для JWT customer ігнорується (береться з user.user_id_1C)\n\n"
        " Поле **SeriesLink** у відповіді повертається як **GUID string** "
        "(конвертація з BINARY(16))."
    ),
    parameters=[
        OpenApiParameter(
            name="order_number",
            type=OpenApiTypes.STR,
            location=OpenApiParameter.PATH,
            description="Номер замовлення",
            required=True,
        ),
        OpenApiParameter(
            name="contractor",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.QUERY,
            description="GUID контрагента (admin)",
            required=False,
        ),
    ],

)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
@safe_view
def get_complaint_series_by_order(request, order_number):
    """
    Повертає серії рекламації по замовленню.
    Безпека:
    - dealer / customer → тільки своє замовлення
    - admin / manager → будь-яке
    - 1C API key → без обмежень (або по contractor)
    """

    user = request.user
    role = (getattr(user, "role", "") or "").lower()
    is_1c = request.auth == "1C_API_KEY"

    contractor_bin = None  # дефолт

    try:
        if is_1c:
            contractor_bin = getattr(user, "user_id_1C", None)
            if not contractor_bin:
                logger.error(f"1C API Key error: User {user.id} has no user_id_1C", extra={
                    'tags': {
                        'action': 'get_complaint_series_by_order'
                    
                    }
                })
                raise PermissionError("API key user has no UserId1C")
        elif role in ("dealer", "customer", "internal_dealer"):
            contractor_bin = getattr(user, "user_id_1C", None)
            if not contractor_bin:
                logger.warning(f"Access denied: User {user.id} ({role}) has no contractor assigned", extra={
                    'tags': {
                        'action': 'get_complaint_series_by_order'
                    
                    }
                })
                raise PermissionError("User has no contractor assigned")
        elif role in ("admin", "manager", "region_manager", "branch_manager", "branches_director"):
            # Backoffice may pass a dealer explicitly; branch roles must do so.
            contractor_guid = request.GET.get("contractor")
            if contractor_guid:
                contractor_bin, _ = resolve_contractor(
                    request,
                    allow_admin=True,
                    admin_param="contractor",
                    elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
                )
            elif role in ("branch_manager", "branches_director"):
                raise PermissionError("contractor is required for branch manager")


        with connection.cursor() as cursor:
            if contractor_bin:
                # logger.info(f"Execution SQL: GetComplaintSeriesByOrder @OrderNumber={order_number}, @contactor=BIN_DATA")
                cursor.execute(
                    """
                    EXEC dbo.GetComplaintSeriesByOrder
                        @OrderNumber = %s,
                        @Контрагент  = %s
                    """,
                    [order_number, contractor_bin]
                )
            else:
                # logger.info(f"Execution SQL: (Full Access): GetComplaintSeriesByOrder @OrderNumber={order_number}, @contactor=NULL")
                # contractor_bin = None → повертаємо всі серії
                cursor.execute(
                    """
                    EXEC dbo.GetComplaintSeriesByOrder
                        @OrderNumber = %s,
                        @Контрагент  = NULL
                    """,
                    [order_number]
                )

            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()

        # 🎛 FORMAT
        results = []
        for row in rows:
            row_dict = dict(zip(columns, row))
            if row_dict.get("SeriesLink"):
                row_dict["SeriesLink"] = bin_to_guid_1c(row_dict["SeriesLink"])
            results.append(row_dict)

        # logger.info(f"Успішно знайдено {len(results)} серій для замовлення {order_number}")

        return Response({
            "series": results or None
        })

    except (PermissionError, ValueError) as e:

        logger.warning(f"Validation error for user {user.id}: {str(e)}", extra={
                    'tags': {
                        'action': 'get_complaint_series_by_order'
                    
                    }
                })
        return Response({"error": str(e)}, status=400)
    
    except Exception as e:
   
        logger.error(f"Unhandled exception in get_complaint_series_by_order: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'get_complaint_series_by_order'
                    
                    }
                })
        return Response({"error": "Internal Server Error"}, status=500)


@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
@safe_view
def get_order_delivery_address(request, order_number):
    """Return the delivery address of the main order for a reclamation."""
    user = request.user
    role = (getattr(user, "role", "") or "").lower()
    is_1c = request.auth == "1C_API_KEY"

    try:
        contractor_bin = None
        if is_1c or role in ("dealer", "customer", "internal_dealer"):
            contractor_bin = getattr(user, "user_id_1C", None)
            if not contractor_bin:
                raise PermissionError("User has no contractor assigned")
        elif role in ("admin", "manager", "region_manager", "branch_manager", "branches_director"):
            contractor_guid = request.GET.get("contractor")
            if contractor_guid:
                contractor_bin, _ = resolve_contractor(
                    request,
                    allow_admin=True,
                    admin_param="contractor",
                    elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
                )
            elif role in ("branch_manager", "branches_director"):
                raise PermissionError("contractor is required for branch manager")
        else:
            raise PermissionError("Access denied")

        if contractor_bin:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    EXEC dbo.GetComplaintSeriesByOrder
                        @OrderNumber = %s,
                        @Контрагент = %s
                    """,
                    [order_number, contractor_bin],
                )
                if not cursor.fetchone():
                    return Response({"error": "Order not found"}, status=404)

        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC dbo.GetOrderDeliveryAddress2 @OrderNumber = %s",
                [order_number],
            )
            columns = [column[0] for column in cursor.description]
            row = cursor.fetchone()

        if not row:
            return Response({"address": ""})

        row_data = dict(zip(columns, row))
        preferred_fields = {
            "address", "addressvalue", "deliveryaddress", "orderaddress",
            "orderdeliveryaddress",
        }
        address = next(
            (
                value for key, value in row_data.items()
                if value and key.lower() in preferred_fields
            ),
            next(
                (
                    value for value in row_data.values()
                    if isinstance(value, str) and value.strip()
                ),
                "",
            ),
        )
        return Response({"address": str(address or "")})
    except (PermissionError, ValueError) as error:
        return Response({"error": str(error)}, status=400)
    except Exception as error:
        logger.error("Unable to get order delivery address: %s", error, exc_info=True)
        return Response({"error": "Unable to get delivery address"}, status=500)

class ReclamationViewSet(viewsets.ViewSet):
    """
    Приймає JSON з фронту
    Відправляє JSON у 1C
    Отримує JSON з 1C
    """

    permission_classes = [IsAuthenticatedOr1CApiKey]


    def _generate_reclamation_json(self, request, main_data):
        # ---------- SERIES ----------
        series_raw = request.data.get("series")
        photos_raw = request.data.get("photos")
        
        try:
            series_list = json.loads(series_raw) if isinstance(series_raw, str) else (series_raw or [])
            photos_list = json.loads(photos_raw) if isinstance(photos_raw, str) else (photos_raw or [])
        except json.JSONDecodeError as e:
            logger.error(f"Reclamation JSON parse error: {str(e)} | Data: series={series_raw}, photos={photos_raw}", extra={
                    'tags': {
                        'action': 'ReclamationViewSet (_generate_reclamation_json)'
                    
                    }
                })
            raise ValueError("Invalid JSON format in series or photos")


        prepared_series = [
            {
                "serieLink": s.get("serie_link"),
                "serieName": s.get("serie_name"),
            }
            for s in series_list
        ]

        # if isinstance(photos_list, str):
        #     photos_list = json.loads(photos_list)

        prepared_photos = [
            {
                "fileName": p.get("photo_name"),
                "photoDataB64": p.get("photo_base64"),
            }
            for p in photos_list
        ]

        return {
            **main_data,
            "series": prepared_series,
            "photos": prepared_photos,
        }

    # --------------------------------------------------
    # 🧾 CREATE
    # --------------------------------------------------
    def create(self, request):
        user = request.user
        user_log_label = f"User(id={user.id}, email={user.email})"


        try:
            videos = request.FILES.getlist("videos")
            for video in videos:
                mime = video.content_type or ""
                if not mime.startswith("video/") or not 0 < video.size <= 25 * 1024 * 1024:
                    return Response({"error": f"{video.name}: потрібен відеофайл до 25 МБ."}, status=400)

            issue = str(request.data.get("issue") or "").strip()
            solution = str(request.data.get("solution") or "").strip()
            if not issue or not solution:
                if not issue and not solution:
                    message = "Оберіть причину рекламації та варіант вирішення."
                elif not issue:
                    message = "Оберіть причину рекламації."
                else:
                    message = "Оберіть варіант вирішення рекламації."
                return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)

            # logger.info(f"Starting reclamation creation for {user_log_label}")

            role = getattr(user, "role", None)
            role = role.lower() if role else ""

            _, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )



            author_guid = bin_to_guid_1c(
                getattr(user, "user_id_1C", None)
            )
            if not author_guid:
                logger.error(f"author_guid not found for user", extra={
                    'tags': {
                        'action': 'ReclamationViewSet (create)'
                    
                    }
                })
                raise ValueError("author_guid not found for user")

 
            main_data = {
                "kontragentGUID": contractor_guid,
                "authorGUID": author_guid, 
                "complaintDate": request.data.get("complaint_date"),
                "orderNumber": request.data.get("order_number"),
                "orderDeliveryAddress": request.data.get("order_delivery_address") or "",
                "orderDefineDate": request.data.get("order_define_date"),
                "description": request.data.get("description"),
                # "urgent": bool(request.data.get("urgent", False)),
                "issue": request.data.get("issue"),
                "solution": request.data.get("solution"),
            }

            payload = self._generate_reclamation_json(request, main_data)

            # log_payload = {k: v for k, v in payload.items() if k != 'photos'}
            # logger.info(f"Sending to 1C 'CreateReclamation'. Payload (no photos): {log_payload}")



            result = send_to_1c("CreateReclamation", payload)

            # logger.info(f"1C Response: {result}")



            reclamation_guid = None
            if isinstance(result.get("results"), list) and len(result["results"]) > 0:
      
                reclamation_guid = result["results"][0].get("ReclamationGUID")

            results = result.get("results") if isinstance(result, dict) else None
            outcome = results[0] if isinstance(results, list) and results and isinstance(results[0], dict) else {}
            if outcome.get("success") is not True or not reclamation_guid:
                message = outcome.get("error") or outcome.get("message") or (
                    "1С не створила рекламацію та не повернула причину відмови. "
                    "Перевірте журнал реєстрації 1С за час цієї спроби."
                )
                logger.warning("CreateReclamation was not confirmed by 1C")
                return Response(
                    {"success": False, "error": str(message)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            failed_videos = []
            for video in videos:
                try:
                    upload = send_to_1c(
                        "UploadReclamationVideo", {}, timeout=120, attachment=video,
                        params={"reclamationGUID": reclamation_guid, "fileName": video.name},
                    )
                    if not isinstance(upload, dict) or upload.get("success") is not True:
                        failed_videos.append(video.name)
                except Exception:
                    logger.warning("Reclamation video upload not confirmed for %s", reclamation_guid, exc_info=True)
                    failed_videos.append(video.name)

            contractor_bin = guid_to_1c_bin(contractor_guid)
     
            if reclamation_guid:
                try:
                    reclamation_bin = guid_to_1c_bin(str(reclamation_guid))
                    
                  
                    main_manager_bin = get_contractor_main_manager_bin(contractor_bin)
                    
            
                    final_recipient = main_manager_bin if main_manager_bin else contractor_bin

                    comment_text = request.data.get("description")
                    comment_text = comment_text.strip() if comment_text else None

                    if comment_text:
                        ChatMessage.objects.create(
                            chat_id=f"2_{reclamation_guid}",  
                            related_object_id=reclamation_bin,
                            author=contractor_bin,                      
                            recipient=final_recipient,               
                            text=request.data.get("description"), 
                            is_read=False,
                            is_sent_vtg=False,
                            is_notification=False,
                            transaction_type_id=2  
                        )
                except Exception as chat_err:
                    logger.error(f"Failed to create ChatMessage for reclamation {reclamation_guid}", extra={
                    'tags': {
                        'action': 'ReclamationViewSet (create)'
                    
                    }
                })
            # --------------------------------------------------

            # reclamation_guid = result.get("reclamationGuid")
            # if not reclamation_guid:
            #     raise ValueError("1C не повернула reclamationGuid")

            return Response(
                {
                    "success": True,
                    "payload": payload,
                    "failedVideos": failed_videos,  
                    # "reclamationGuid": reclamation_guid,
                },
                status=status.HTTP_201_CREATED,
            )

        except requests.RequestException as e:
            logger.error(f"1C Connection Error (user {user}): {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'ReclamationViewSet (create)'
                    
                    }
                })
            return Response({"success": False, "error": "Помилка звʼязку з 1C"}, status=status.HTTP_502_BAD_GATEWAY)

        except Exception as e:
            logger.error(f"Unexpected error in Reclamation create (user {user}): {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'ReclamationViewSet (create)'
                    
                    }
                })
            return Response({"success": False, "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)



    def destroy(self, request, reclamation_guid=None):
        """
        Видалення рекламації (позначка на видалення в 1С)
        DELETE /api/complaints/delete_complaint/<reclamation_guid>/
        """
        try:

            # logger.info(f"Marking reclamation {reclamation_guid} for deletion. User: {request.user.id}")
         
            payload = {
                "reclamationGuid": str(reclamation_guid)
            }

            
            result = send_to_1c("MarkOnDeleteReclamation", payload)
            # logger.info(f"1C MarkOnDelete response: {result}")

           
            return Response(
                {
                    "success": True,
                    "message": "Рекламацію успішно позначено на видалення в 1С",
                    "result": result
                },
                status=status.HTTP_200_OK
            )

        except requests.RequestException as e:
            logger.error(f"Error connect to 1C to delete reclamation {reclamation_guid}: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'ReclamationViewSet (destroy)'
                    
                    }
                })
            return Response(
                {"success": False, "error": f"Помилка зв'язку з 1С: {str(e)}"},
                status=status.HTTP_502_BAD_GATEWAY
            )
        except Exception as e:
            logger.error(f"Error deleting reclamation {reclamation_guid}: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'ReclamationViewSet (destroy)'
                    
                    }
                })
            return Response(
                {"success": False, "error": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )



@extend_schema(
    summary="Отримати файли претензії (БВ)",
    description=(
        "Повертає **всі файли претензії** (фото, відео, pdf).\n\n"
        " Дані беруться з SQL-процедури **dbo.GetClaimFiles_BV**.\n\n"
        " Доступ:\n"
        "- JWT\n"
        "- або 1C API Key\n\n"
        " File_GUID та Claim_GUID повертаються як GUID string."
    ),
    parameters=[
        OpenApiParameter(
            name="claim_guid",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.PATH,
            required=True,
            description="GUID претензії (БВ)"
        )
    ]
)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def get_claim_files(request, claim_guid):
    user_info = f"User: {request.user.id if request.user else 'API-Key'}"

    try:
        # logger.info(f"Fetching files for claim_guid: {claim_guid} | {user_info}")

        try:
            claim_link_bin = guid_to_1c_bin(claim_guid)
        except Exception as e:
            logger.warning(f"Invalid claim_guid format: {claim_guid} | Error: {str(e)}", extra={
                    'tags': {
                        'action': 'get_claim_files'
                    
                    }
                })
            return Response({"error": "Invalid GUID format"}, status=400)




        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC dbo.GetClaimFiles_BV @ClaimLink=%s",
                [claim_link_bin]
            )

            columns = [col[0] for col in cursor.description]
            files = []
            rows = cursor.fetchall()


            # logger.info(f"DB found {len(rows)} files for claim: {claim_guid}")

            for row in rows:
                row_dict = dict(zip(columns, row))

                # 🔹 GUID конвертації
                if isinstance(row_dict.get("Claim_GUID"), (bytes, bytearray)):
                    row_dict["Claim_GUID"] = bin_to_guid_1c(row_dict["Claim_GUID"])

                if isinstance(row_dict.get("File_GUID"), (bytes, bytearray)):
                    row_dict["File_GUID"] = bin_to_guid_1c(row_dict["File_GUID"])

                files.append(row_dict)

        return Response({"files": files})

    except Exception as e:
        logger.error(f"Error in get_claim_files for guid {claim_guid}: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'get_claim_files'
                    
                    }
                })
        return Response({"error": str(e)}, status=500)





@api_view(["POST"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def generate_media_token_view(request):
    file_guid = request.data.get("file_guid")
    user_info = f"User ID: {request.user.id if request.user.is_authenticated else 'API-Key'}"



    if not file_guid:
        logger.warning(f"Media token request failed: file_guid missing | {user_info}", extra={
                    'tags': {
                        'action': 'generate_media_token_view'
                    
                    }
                })
        return Response({"error": "file_guid required"}, status=400)
    
    try:

        token = generate_media_token(file_guid, ttl_seconds=180) 
        # logger.info(f"Media token generated for file: {file_guid} | {user_info}")

        return Response({"token": token})
    
    except Exception as e:
        logger.error(f"Token generation failed for file {file_guid}: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'generate_media_token_view'
                    
                    }
                })
        return Response({"error": "Could not generate security token"}, status=500)




@api_view(["GET"])
@permission_classes([]) 
def preview_complaint_file(request, claim_guid):
    token = request.GET.get("token")
    filename = request.GET.get("filename")
    is_video = filename.lower().endswith(('.mp4', '.webm', '.ogg'))


    user_ip = request.META.get('REMOTE_ADDR')


    if not token or not filename:
        logger.warning(f"Preview attempt blocked: Missing token or filename. IP: {user_ip}", extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })

        if is_video:
            return redirect(settings.FRONTEND_URL + "file-preview/invalid")
        return HttpResponse(status=404)

    file_guid = verify_media_token(token)
    if not file_guid:
        logger.error(f"Invalid or expired media token: {token} | File: {filename} | IP: {user_ip}" , extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })
        if is_video:
            return redirect(
                f"{settings.FRONTEND_URL}file-preview/invalid"
                f"?filename={quote(filename)}"
            )
        return HttpResponse(status=404)

    filename = unquote(filename)
    content_type, _ = mimetypes.guess_type(filename)
    content_type = content_type or "application/octet-stream"


    remote_path = f'Претензия (БВ)/{claim_guid}/{file_guid}/{filename}'
    full_username = f"VSTG\\{settings.SMB_USERNAME}"

    tmp = tempfile.NamedTemporaryFile(delete=False)
    tmp.close()


    safe_filename = os.path.basename(unquote(filename))

    remote_path = f'Претензия (БВ)/{claim_guid}/{file_guid}/{safe_filename}'

    try:

        # logger.info(f"Attempting SMB download: //{settings.SMB_SERVER}/{settings.SMB_SHARE}/{remote_path}")

        subprocess.run( 
                [
                    "/usr/bin/smbclient",
                    f"//{settings.SMB_SERVER}/{settings.SMB_SHARE}",
                    "-U", full_username,
                    "-c", f'get "{remote_path}" "{tmp.name}"'
                ],
                env={"PASSWD": settings.SMB_PASSWORD},
                check=True,
                capture_output=True,
            )
        
        # logger.info(f"SMB success for {safe_filename}")
        

        response = RangedFileResponse(
            request,
            open(tmp.name, "rb"),
            content_type=content_type
        )
        response["Content-Disposition"] = f'inline; filename="{filename}"'
        return response

    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode() if e.stderr else "No stderr"
        logger.warning(f"SMB download failed (Expected if file in DB). Path: {remote_path} | Error: {stderr}", extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)

    except Exception as e:
        logger.error(f"SMB unexpected error: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })



    try:
        # logger.info(f"Falling back to DB for file_guid: {file_guid}")
        binary_guid = guid_to_1c_bin(file_guid)

        with connection.cursor() as cursor:
            cursor.execute(
                "EXEC [dbo].[GetBinaryFile] @FileLink = %s",
                [binary_guid]
            )
            row = cursor.fetchone()

            if not row or not row[0]:
                logger.error(f"File not found in DB or SMB: {file_guid} ({filename})", extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })
                return redirect(f"{settings.FRONTEND_URL}file-preview/not-found?filename={quote(filename)}")

            raw_db_blob = row[0]
            db_filename = row[1]

        file_bytes = extract_1c_binary(raw_db_blob)
        if not file_bytes:
            logger.error(f"1C Binary extraction failed (corrupted blob): {file_guid}", extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })
            return redirect(f"{settings.FRONTEND_URL}file-preview/corrupted?filename={quote(filename)}")

        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp.write(file_bytes)
        tmp.close()
        # logger.info(f"DB file extraction success: {file_guid}")

        response = RangedFileResponse(
            request,
            open(tmp.name, "rb"),
            content_type=content_type
        )
        response["Content-Disposition"] = (
            f'inline; filename="{filename or db_filename}"'
        )
        return response

    except Exception as e:
        logger.exception(f"Critical error in preview_complaint_file: {str(e)}", extra={
                    'tags': {
                        'action': 'preview_complaint_file'
                    
                    }
                })
        return redirect(f"{settings.FRONTEND_URL}file-preview/not-found?filename={quote(filename)}")
