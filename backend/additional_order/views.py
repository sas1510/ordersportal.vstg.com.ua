
import base64
import binascii
import json
# import logging
from rest_framework import serializers, viewsets, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from backend.permissions import  IsAdminJWTOr1CApiKey, IsAuthenticatedOr1CApiKey
from drf_spectacular.utils import extend_schema

from backend.utils.BinToGuid1C import bin_to_guid_1c
from django.db import connection
from backend.utils.get_main_manager import get_contractor_main_manager_bin
from backend.utils.GuidToBin1C import guid_to_1c_bin, guid_to_1c_bin_2
from backend.utils.contractor import resolve_contractor, get_accessible_dealer_binaries
from records.models import ChatMessage

from django.shortcuts import render


from django.http import JsonResponse
from backend.maintenance_mode import build_maintenance_payload, get_maintenance_state


# logger = logging.getLogger(__name__)
from backend.utils.logging_setup import logger


def get_maintenance_json_response():
    if not get_maintenance_state()["enabled"]:
        return None
    return JsonResponse(build_maintenance_payload(), status=503)



@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def get_additional_order_nomenclature(request):
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response
    try:
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetAdditionalOrderNomenclature")
            columns = [col[0] for col in cursor.description]
            results = []
            for row in cursor.fetchall():
                row_dict = dict(zip(columns, row))
                for key in row_dict:
                    if isinstance(row_dict[key], (bytes, bytearray)):
                        row_dict[key] = bin_to_guid_1c(row_dict[key])
                results.append(row_dict)

        # logger.info(f"Successfully fetched {len(results)} nomenclature items")

        return Response({"nomenclature": results})

    except Exception as e:
        logger.error("Error in get_additional_order_nomenclature", exc_info=True, extra={
                    'tags': {
                        'action': 'get_additional_order_nomenclature'
                    
                    }
                })
        # Важливо: тут не має бути ніяких "from .views import..."
        return Response({"error": str(e)}, status=500)
    





def check_order_exists(request):
    """
    Перевірка існування замовлення по номеру та необов'язково по контрагенту.
    Параметри GET:
        order_number: str
        contragent: hex string (необов'язково)
    """
    order_number = request.GET.get('order_number')
    contragent_hex = request.GET.get('contragent')  # наприклад: 9CDA4CD98F08E56D11F0C92655C4EC04

    if not order_number:
        return JsonResponse({"error": "order_number is required"}, status=400)

    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response

    try:
        contragent_bin = None
        if contragent_hex:
            try:
                # конвертуємо hex string у bytes
                contragent_bin = bytes.fromhex(contragent_hex)
            except ValueError:
                return JsonResponse({"error": "Invalid contragent hex format"}, status=400)

        with connection.cursor() as cursor:
            if contragent_bin:
                cursor.execute(
                    "EXEC [dbo].[CheckOrderExists] @OrderNumber=%s, @Контрагент=%s",
                    [order_number, contragent_bin]
                )
            else:
                cursor.execute(
                    "EXEC [dbo].[CheckOrderExists] @OrderNumber=%s",
                    [order_number]
                )

            row = cursor.fetchone()
            exists = row[0] if row else 0

        return JsonResponse({"order_exists": bool(exists)})

    except Exception as e:
        logger.error(f"Error checking order exists for {order_number}", exc_info=True, extra={
                    'tags': {
                        'action': 'check_order_exists'
                    
                    }
                })
        return JsonResponse({"error": "Database query failed"}, status=500)




@extend_schema(
    summary="Отримати довідник причин дозамовлення",
    description=(
       
    ),

)
@api_view(["GET"])
@permission_classes([IsAuthenticatedOr1CApiKey])
def get_issue_add_order(request):
    maintenance_response = get_maintenance_json_response()
    if maintenance_response is not None:
        return maintenance_response
    try:
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.[GetAdditionalIssue]")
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
        logger.error("Error in get_issue_add_order", exc_info=True, extra={
                    'tags': {
                        'action': 'check_order_exists'
                    
                    }
                })
        return Response({"error": "Failed to fetch issues"}, status=500)


import json
import requests
from django.conf import settings
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from backend.utils.BinToGuid1C import bin_to_guid_1c
from backend.utils.onec_api import send_to_1c

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_default_delivery_address(request):
    """Resolve the default delivery address for an additional order."""
    user = request.user
    role = (getattr(user, "role", "") or "").lower()
    requested_contractor = str(request.query_params.get("contractor_guid") or "").strip()
    is_backoffice = role in ("admin", "manager", "region_manager", "branch_manager", "branches_director")

    try:
        if is_backoffice and requested_contractor:
            _, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )
        elif role in ("branch_manager", "branches_director"):
            return Response({"error": "Contractor is required"}, status=400)
        else:
            contractor_guid = bin_to_guid_1c(getattr(user, "user_id_1C", None))
        if not contractor_guid:
            return Response({"error": "Contractor is required"}, status=400)

        order_number = str(request.query_params.get("order_number") or "").strip()
        with connection.cursor() as cursor:
            if order_number:
                cursor.execute("EXEC dbo.GetOrderDeliveryAddress2 @OrderNumber = %s", [order_number])
            else:
                cursor.execute("EXEC dbo.GetDealerAddresses @ContractorLink = %s", [guid_to_1c_bin(contractor_guid)])
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not rows:
            return Response({"address": "", "source": "order" if order_number else "dealer"})

        def get_address(row):
            for key in ("AddressValue", "Address", "DeliveryAddress", "Name", "Description"):
                value = row.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
            return ""

        if order_number:
            row = rows[0]
            address = next(
                (value for key, value in row.items() if value and key.lower() in {"address", "addressvalue", "deliveryaddress", "orderaddress", "orderdeliveryaddress"}),
                get_address(row),
            )
            return Response({"address": str(address or ""), "source": "order"})

        def is_main_warehouse(row):
            details = " ".join(str(value or "") for value in row.values()).lower()
            return any(marker in details for marker in ("\u043e\u0441\u043d\u043e\u0432", "\u0433\u043e\u043b\u043e\u0432\u043d", "\u0441\u043a\u043b\u0430\u0434", "main", "warehouse"))

        selected = next((row for row in rows if is_main_warehouse(row) and get_address(row)), None)
        selected = selected or next((row for row in rows if get_address(row)), {})
        return Response({"address": get_address(selected), "source": "dealer"})
    except Exception:
        logger.exception("Unable to resolve additional order delivery address")
        return Response({"error": "Unable to get delivery address"}, status=500)


class AdditionalOrderPhotoSerializer(serializers.Serializer):
    fileName = serializers.CharField(max_length=255)
    mimeType = serializers.CharField(max_length=100)
    contentBase64 = serializers.CharField(trim_whitespace=False)

    def validate_mimeType(self, value):
        if not value.startswith("image/"):
            raise ValidationError("Дозволені лише зображення.")
        return value

    def validate_contentBase64(self, value):
        try:
            if base64.b64decode(value, validate=True):
                return value
        except (ValueError, binascii.Error):
            pass
        raise ValidationError("Некоректний вміст фото.")


class AdditionalOrderUpdateSerializer(serializers.Serializer):
    reclamationGUID = serializers.UUIDField()
    documentDate = serializers.DateField(required=False)
    orderNumber = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    noOrder = serializers.BooleanField(required=False)
    photos = AdditionalOrderPhotoSerializer(many=True, required=False)
    orderDeliveryAddress = serializers.CharField(required=False, allow_blank=True)
    nomenclatureLink = serializers.UUIDField(required=False)
    nomenclatureQuantity = serializers.IntegerField(required=False, min_value=1)
    comment = serializers.CharField(required=False, allow_blank=True)


class AdditionalOrderViewSet(viewsets.ViewSet):
    """
    ViewSet для роботи з Дозамовленнями.
    Приймає дані з фронту, збагачує їх GUID-ами та відправляє в 1С.
    """
    permission_classes = [IsAuthenticated] 

    def create(self, request):
        maintenance_response = get_maintenance_json_response()
        if maintenance_response is not None:
            return maintenance_response
        user = request.user
        payload = {}
        try:
            user = request.user
            

            role = getattr(user, "role", "").lower()
            _, contractor_guid = resolve_contractor(
                request,
                allow_admin=True,
                admin_param="contractor_guid",
                elevated_roles=("admin", "manager", "region_manager", "branch_manager", "branches_director"),
            )


            author_guid = bin_to_guid_1c(getattr(user, "user_id_1C", None))
            if not author_guid:

                logger.warning(f"author_guid not found for this user {user.id}", extra={
                    'tags': {
                        'action': 'AdditionalOrderViewSet (create)'
                    
                    }
                })
                raise ValueError("author_guid not found for this user")

            payload = {
                "kontragentGUID": contractor_guid,
                # "authorGUID": author_guid,
                "orderNumber": request.data.get("orderNumber"),     
                "orderDeliveryAddress": request.data.get("order_delivery_address") or "",
                # "noOrder": bool(request.data.get("noOrder", False)), 
                "nomenclatureLink": request.data.get("nomenclatureLink"), 
                "nomenclatureQuantity": request.data.get("quantity") ,
                "comment": request.data.get("comment", ""),               
            }

            
            if "photos" in request.data:
                photos = AdditionalOrderPhotoSerializer(data=request.data["photos"], many=True)
                if not photos.is_valid():
                    return Response({"error": "Перевірте назви, тип і вміст фото.", "photos": photos.errors}, status=400)
                if photos.validated_data:
                    payload["photos"] = photos.validated_data

            result = send_to_1c("CreateAdditionalOrder", payload)

            results = result.get("results") if isinstance(result, dict) else None
            outcome = results[0] if isinstance(results, list) and results and isinstance(results[0], dict) else {}
            reclamation_guid = outcome.get("ReclamationGUID")
            if not reclamation_guid or outcome.get("success") is False:
                return Response({"success": False, "error": outcome.get("error") or outcome.get("message")
                                 or "1С не підтвердила створення дозамовлення."}, status=400)

            contractor_bin = guid_to_1c_bin(contractor_guid)
  
            if reclamation_guid:
                try:
                    reclamation_bin = guid_to_1c_bin(str(reclamation_guid))
                    
         
                    main_manager_bin = get_contractor_main_manager_bin(contractor_bin)
                    
      
                    final_recipient = main_manager_bin if main_manager_bin else contractor_bin

                    comment_text = request.data.get("comment")
                    comment_text = comment_text.strip() if comment_text else None

                    if comment_text:

                        ChatMessage.objects.create(
                            chat_id=f"3_{reclamation_guid}", 
                            related_object_id=reclamation_bin,
                            author=contractor_bin,                      
                            recipient=final_recipient,               
                            text=request.data.get("comment"), 
                            is_read=False,
                            is_sent_vtg=False,
                            is_notification=False,
                            transaction_type_id=3  
                        )
                except Exception as chat_err:
                    logger.error(f"Error creating ChatMessage for reclamation {reclamation_guid}: {str(chat_err)}", extra={
                    'tags': {
                        'action': 'AdditionalOrderViewSet (create)'
                    
                    }
                })

            

            return Response(
                {
                    "success": True,
                    "message": "Дозамовлення успішно створено",
                    "data": result, 
                    # "payload_sent": payload 
                },
                status=status.HTTP_201_CREATED,
            )

        except requests.RequestException as e:
            logger.error(f"1C Connection error during additional order: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'AdditionalOrderViewSet (create)'
                    
                    }
                })
            return Response(
                {"success": False, "error": f"Помилка зв'язку з 1С: {str(e)}"},
                status=status.HTTP_502_BAD_GATEWAY,
                
            )
        except Exception as e:
            logger.error(f"Unexpected error in AdditionalOrder create: {str(e)}", exc_info=True, extra={
                    'tags': {
                        'action': 'AdditionalOrderViewSet (create)'
                    
                    }
                })
            return Response(
                {"success": False, "error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )


    def update(self, request):
        maintenance_response = get_maintenance_json_response()
        if maintenance_response is not None:
            return maintenance_response

        serializer = AdditionalOrderUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = dict(serializer.validated_data)
        payload.pop("documentDate", None)
        guid = str(payload.pop("reclamationGUID"))
        if payload.get("noOrder") is True:
            payload["orderNumber"] = None
        elif "orderNumber" in payload and not (payload["orderNumber"] or "").strip():
            return Response({"error": "Вкажіть номер замовлення або оберіть «Без замовлення»."}, status=400)
        if not payload:
            return Response({"error": "Вкажіть хоча б одну зміну."}, status=400)

        if "nomenclatureLink" in payload:
            payload["nomenclatureLink"] = str(payload["nomenclatureLink"])
        result = send_to_1c("UpdateAdditionalOrder", {"reclamationGUID": guid, **payload})
        results = result.get("results") if isinstance(result, dict) else None
        outcome = results[0] if isinstance(results, list) and results and isinstance(results[0], dict) else result
        if not isinstance(outcome, dict) or outcome.get("success") is not True:
            error = outcome.get("error") or outcome.get("message") if isinstance(outcome, dict) else None
            return Response({"error": error or "1С не підтвердила зміну дозамовлення."}, status=400)
        return Response({"success": True})


    def retrieve(self, request, reclamation_guid):
        maintenance_response = get_maintenance_json_response()
        if maintenance_response is not None:
            return maintenance_response
        from records.views import parse_reclamation_details
        document = guid_to_1c_bin(str(reclamation_guid))
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetAdditionalOrderDetailsForPortal @ReclamationGUID=%s", [document])
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, values)) for values in cursor.fetchall()]
        if not rows:
            return Response({"error": "Дозамовлення ще не доступне у джерелі даних."}, status=404)
        row = rows[0]
        allowed = get_accessible_dealer_binaries(request.user)
        if bytes(row["ContractorGUID"]) not in {bytes(value) for value in allowed}:
            return Response({"error": "Доступ до дозамовлення обмежено."}, status=403)
        lines = [item for item in rows if item["NomenclatureGUID"]]
        info = row.get("AdditionalInformation") or ""
        parsed = parse_reclamation_details(info)
        with connection.cursor() as cursor:
            cursor.execute("EXEC dbo.GetClaimFiles_BV @ClaimLink=%s", [document])
            file_columns = [column[0] for column in cursor.description]
            files = [dict(zip(file_columns, values)) for values in cursor.fetchall()]
        photos = [{"fileGUID": bin_to_guid_1c(item["File_GUID"]), "fileName": item["File_FileName"]}
                  for item in files if item.get("File_GUID") and str(item.get("File_FileName") or "").lower().endswith(
                      (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic"))]
        return Response({
            "photos": photos,
            "noOrder": not bool((row.get("OrderNumber") or "").strip()),
            "reclamationGUID": str(reclamation_guid),
            "orderNumber": row.get("OrderNumber") or "",
            "contractorGUID": bin_to_guid_1c(row["ContractorGUID"]),
            "orderDeliveryAddress": row.get("OrderDeliveryAddress") or "",
            "nomenclatureLink": bin_to_guid_1c(lines[0]["NomenclatureGUID"]) if len(lines) == 1 else "",
            "nomenclatureName": lines[0]["NomenclatureName"] if len(lines) == 1 else "",
            "nomenclatureQuantity": float(lines[0]["Quantity"]) if len(lines) == 1 and lines[0]["Quantity"] is not None else None,
            "comment": parsed.get("ParsedDescription") or row.get("DocumentComment") or "",
            "canEdit": not bool(row["ManagerGUID"] and any(bytes(row["ManagerGUID"]))),
            "lines": [{"name": item["NomenclatureName"], "quantity": float(item["Quantity"] or 0)} for item in lines],
        })
