# # users/views.py
# from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
# from rest_framework_simplejwt.tokens import RefreshToken, TokenError
# from rest_framework_simplejwt.exceptions import InvalidToken
# from rest_framework_simplejwt.serializers import TokenRefreshSerializer
# from rest_framework.response import Response
# from rest_framework import status
# from rest_framework.views import APIView
# from django.conf import settings
# from .serializers import CustomTokenObtainPairSerializer, CompleteRegistrationSerializer
# from .models import CustomUser
# from django.shortcuts import render, redirect, get_object_or_404
# from django.contrib import messages
# from .models import Invitation
# from django.contrib.auth.hashers import make_password
# from rest_framework.decorators import api_view
# # ...existing code...
# from django.contrib.auth.models import update_last_login
# # ...existing code...
# from rest_framework.permissions import IsAuthenticated
# from rest_framework.views import APIView
# from rest_framework.response import Response
# from django.contrib.auth import get_user_model
# from django.http import JsonResponse
# from django.db import connection
# User = get_user_model()


# # ----------------------
# # Логін
# # ----------------------
# class CustomTokenObtainPairView(TokenObtainPairView):
#     serializer_class = CustomTokenObtainPairSerializer

#     def post(self, request, *args, **kwargs):
#         response = super().post(request, *args, **kwargs)
#         if response.status_code == 200:
#             # Отримуємо токени
#             refresh = response.data.get("refresh")
#             access = response.data.get("access")
#             user = CustomUser.objects.get(username=request.data["username"])
#             role = user.role

#             update_last_login(None, user)

#             # Відправляємо refresh токен в HttpOnly cookie
#             resp = Response(
#                 {
#                     "access": access,          # <-- access повертаємо в JSON
#                     "user": {
#                         "id": user.id,
#                         "username": user.username,
#                         "full_name": user.full_name,
#                         "role": role,
#                     },
#                     "role": role,
#                 },
#                 status=status.HTTP_200_OK
#             )
#             resp.set_cookie(
#                 key="refresh_token",
#                 value=refresh,
#                 httponly=True,
#                 secure=False,  # True у production
#                 samesite="Lax",
#                 max_age=settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
#             )

#             return resp
#         return response

# # ----------------------
# # Рефреш токена
# # ----------------------
# # users/views.py
# class CustomTokenRefreshView(TokenRefreshView):
#     serializer_class = TokenRefreshSerializer

#     def post(self, request, *args, **kwargs):
#         refresh_token = request.COOKIES.get("refresh_token")
#         if not refresh_token:
#             return Response({"detail": "Refresh token not found"}, status=status.HTTP_401_UNAUTHORIZED)
        
#         serializer = self.get_serializer(data={"refresh": refresh_token})
#         serializer.is_valid(raise_exception=True)
#         access = serializer.validated_data.get("access")
#         user = request.user if request.user.is_authenticated else None
#         role = user.role if user else None
#         return Response({"access": access, "role": role})

# # ----------------------
# # Логаут
# # ----------------------
# class LogoutView(APIView):
#     def post(self, request):
#         refresh_token = request.COOKIES.get("refresh_token")
#         resp = Response(status=status.HTTP_205_RESET_CONTENT)
#         if refresh_token:
#             try:
#                 token = RefreshToken(refresh_token)
#                 token.blacklist()
#             except Exception:
#                 pass
#         # Очищаємо cookie
#         resp.delete_cookie("refresh_token")
#         return resp

# # ----------------------
# # Поточний користувач
# # ----------------------
# # class CurrentUserView(APIView):
# #     def get(self, request):
# #         user = request.user
# #         if not user.is_authenticated:
# #             return Response({"detail": "Not authenticated"}, status=status.HTTP_401_UNAUTHORIZED)
        
# #         return Response({
# #             "user": {
# #                 "id": user.id,
# #                 "username": user.username,
# #                 "full_name": user.full_name,
# #                 "role": user.role,
# #             },
# #             "role": user.role,
# #         })
# class CurrentUserView(APIView):
#     # Встановлюємо, що потрібна авторизація
#     permission_classes = [IsAuthenticated]

#     def get(self, request):
#         user = request.user
#         if not user.is_authenticated:
#             return Response({"detail": "Not authenticated"}, status=status.HTTP_401_UNAUTHORIZED)

#         # Повертаємо потрібні дані
#         return Response({
#             "user": {
#                 "id": user.id,
#                 "username": user.username,
#                 "full_name": getattr(user, "full_name", ""),
#                 "role": getattr(user, "role", ""),
#             },
#             "role": getattr(user, "role", "")
#         })
# # ----------------------
# # Завершення реєстрації через інвайт
# # ----------------------
# # users/views.py
# from django.utils import timezone
# from rest_framework.response import Response
# from rest_framework import status

# from rest_framework.permissions import AllowAny
# from rest_framework.decorators import api_view, permission_classes

# @api_view(['GET', 'POST'])
# @permission_classes([AllowAny])
# def register_with_invite(request, code):
#     try:
#         invite = Invitation.objects.get(code__iexact=code)
#     except Invitation.DoesNotExist:
#         return Response({"error": "Invalid invite code"}, status=status.HTTP_404_NOT_FOUND)

#     # now = timezone.now()

#     if invite.created_at + timedelta(hours=24) < timezone.now():
#         return Response({"error": "Це посилання більше не активне"}, status=status.HTTP_400_BAD_REQUEST)
#     if invite.used:
#         return Response({"error": "Це посилання вже використано"}, status=status.HTTP_400_BAD_REQUEST)
#     # if invite.expire_at and invite.expire_at < now:
#     #     return Response({"error": "Це посилання більше не активне"}, status=status.HTTP_400_BAD_REQUEST)

#     if request.method == 'GET':
#         try:
#             user = CustomUser.objects.get(user_id_1C=invite.user_id_1C)
#         except CustomUser.DoesNotExist:
#             return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
        
#         serializer = CompleteRegistrationSerializer(user)
#         return Response(serializer.data)

#     if request.method == 'POST':
#         try:
#             user = CustomUser.objects.get(user_id_1C=invite.user_id_1C)
#         except CustomUser.DoesNotExist:
#             return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

#         serializer = CompleteRegistrationSerializer(user, data=request.data, partial=True)
#         if serializer.is_valid():
#             serializer.save()
#             invite.mark_as_used()
#             return Response(serializer.data)
        
#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# @api_view(['GET'])
# @permission_classes([IsAuthenticated])
# def get_customers(request):
#     """
#     Повертає список клієнтів для менеджера
#     """
#     # Припускаємо, що у User є поле role
#     customers = User.objects.filter(role='customer').values('id', 'full_name')
#     return Response(list(customers))



# @api_view(['GET'])
# @permission_classes([IsAuthenticated])
# def get_balance_view(request):
#     """
#     Викликає збережену процедуру GetBalance @User_ID і повертає результат.
#     """
#     user_id = request.user.id

#     if getattr(request.user, 'role', None) not in ['customer']:
#         return JsonResponse({'detail': 'У вас немає прав для перегляду балансу.'}, status=403)

#     with connection.cursor() as cursor:
#         # Виклик збереженої процедури
#         cursor.execute("EXEC dbo.GetBalance @User_ID=%s", [user_id])
#         row = cursor.fetchone()  # очікуємо 1 рядок із сумою


#     if not row:
#         return JsonResponse({"sum": 0, "full_name": ""})

#     return JsonResponse({
#         "sum": row[0],        # Сума
#         "full_name": row[1]   # Ім'я користувача
#     })

# @api_view(['GET'])
# @permission_classes([IsAuthenticated])
# def get_user_name_view(request):
#     """
#     Повертає ім'я поточного користувача.
#     """
#     full_name = getattr(request.user, 'full_name', '')  # беремо поле full_name з моделі User

#     if not full_name:
#         # якщо full_name відсутнє, можна взяти username
#         full_name = request.user.username

#     return JsonResponse({"full_name": full_name})

# # ----------------------


# from rest_framework.decorators import api_view, permission_classes
# from rest_framework.permissions import IsAuthenticated
# from rest_framework.response import Response

# from .models import CustomUser, ManagerDealer

# @api_view(["GET"])
# @permission_classes([IsAuthenticated])
# def get_dealers(request):
#     """
#     Повертає список дилерів для поточного користувача.
#     - Admin бачить всіх дилерів.
#     - Manager бачить тільки своїх дилерів.
#     """
#     user = request.user
#     role = user.role

#     if role == "admin":
#         # всі дилери
#         dealers = CustomUser.objects.filter(role="customer", enable=True)
#     elif role == "manager":
#         # тільки дилери, які прив'язані до менеджера через ManagerDealer
#         assigned_ids = ManagerDealer.objects.filter(
#             manager_user_id_1C=user.user_id_1C
#         ).values_list("dealer_user_id_1C", flat=True)

#         dealers = CustomUser.objects.filter(
#             user_id_1C__in=assigned_ids, role="customer", enable=True
#         )
#     else:
#         # інші ролі — порожній список
#         dealers = CustomUser.objects.none()

#     dealer_list = [
#         {"id": d.id, "full_name": d.full_name or d.username}
#         for d in dealers
#     ]

#     return Response({"dealers": dealer_list})
 

 # users/views.py
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from django.conf import settings
from .serializers import CustomTokenObtainPairSerializer, CompleteRegistrationSerializer, ChangePasswordSerializer
from .models import CustomUser, Invitation # Імпортуємо обидві моделі
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.hashers import make_password
from rest_framework.decorators import api_view, permission_classes
from django.contrib.auth.models import update_last_login
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.db import connection
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
from backend.utils.BinToGuid1C import bin_to_guid_1c
from backend.utils.contractor import (
    resolve_contractor,
    get_accessible_dealer_binaries,
    get_accessible_dealer_rows,
)
from .models import Branch
from backend.utils.dates import clean_date, parse_date
from backend.utils.api_helpers import safe_view
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.conf import settings

from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import Group
from django.utils import timezone

from backend.permissions import IsAdminJWT


BRANCH_LEADERSHIP_ROLES = {"branch_manager", "branches_director"}


def _can_manage_scoped_user(requester, target_user, *, accessible_contractors=None):
    """Return whether a branch leader may change this subordinate portal user."""
    requester_role = str(getattr(requester, "role", "") or "").strip().lower()
    if target_user.username.casefold() == "admin":
        from users.dealer_preview import is_primary_admin
        return requester.id == target_user.id and is_primary_admin(requester)
    if requester_role == "admin":
        return True
    if requester_role not in BRANCH_LEADERSHIP_ROLES or requester.id == target_user.id:
        return False

    allowed_target_roles = {
        "branch_manager": {"manager", "customer", "dealer", "internal_dealer"},
        "branches_director": {"manager", "branch_manager", "customer", "dealer", "internal_dealer"},
    }
    target_role = str(getattr(target_user, "role", "") or "").strip().lower()
    if target_role not in allowed_target_roles[requester_role]:
        return False

    if (
        requester_role == "branch_manager"
        and requester.branch_id
        and target_user.branch_id == requester.branch_id
    ):
        return True
    if requester_role == "branches_director" and target_user.branch_id:
        return True

    target_contractor = getattr(target_user, "user_id_1C", None)
    if accessible_contractors is None:
        accessible_contractors = get_accessible_dealer_binaries(requester) if target_contractor else set()
    return bool(
        target_contractor
        and bytes(target_contractor) in accessible_contractors
    )
from users.models import UserApiKey
import pytz
from utils.email import send_registration_success_email

from drf_spectacular.utils import OpenApiResponse, OpenApiParameter

from drf_spectacular.utils import (
    extend_schema,
    extend_schema_view,
    OpenApiParameter,
    OpenApiTypes,
    inline_serializer,
)
from rest_framework import serializers
from backend.permissions import  IsAdminJWT, IsAuthenticatedOr1CApiKey, ApiKey1С

from drf_spectacular.utils import extend_schema, OpenApiTypes, inline_serializer
from rest_framework import serializers

import time 
import time
from django.db import connection
from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from asgiref.sync import async_to_sync, sync_to_async

# views.py
from django.utils import timezone
from django.contrib.auth.hashers import make_password
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response

from .models import CustomUser, Invitation
from .serializers import CreateInvitationSerializer
from backend.utils.GuidToBin1C import guid_to_1c_bin
from backend.authentication import OneCApiKeyAuthentication
import uuid
from rest_framework import  permissions

import uuid
from datetime import timedelta
from django.utils import timezone
from django.db import transaction
from django.contrib.auth.hashers import make_password

from rest_framework.views import APIView
from rest_framework.response import Response
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.hashers import make_password
from rest_framework.views import APIView
from rest_framework.response import Response

import uuid
from datetime import timedelta
from datetime import timedelta
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


from .models import Invitation, CustomUser
from .serializers import CompleteRegistrationSerializer

import uuid
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth.hashers import make_password
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response

from backend.utils.logging_setup import logger


User = get_user_model()

from django.contrib.auth import login


@extend_schema(
    summary="Авторизація користувача (JWT)",
    description=(
        "Авторизація користувача порталу за **username + password**.\n\n"
        "📌 Повертає **JWT access token** та інформацію про користувача.\n\n"
        "🔐 **Refresh token**:\n"
        "- повертається у **HTTP-only cookie** `refresh_token`\n"
        "- використовується для оновлення access токена\n\n"
        "👤 **Ролі:** admin / manager / customer / інші"
    ),
    auth=[{"jwtAuth": []}],
    tags=["Auth"],
    exclude=True

)
class CustomTokenObtainPairView(TokenObtainPairView):
    
    serializer_class = CustomTokenObtainPairSerializer
   
    def post(self, request, *args, **kwargs):
    
        serializer = self.get_serializer(data=request.data)


        try:
            serializer.is_valid(raise_exception=True)
        except Exception as e:
            username = request.data.get("username", "unknown")

            logger.warning(
                f"Login failed for user: {username}. Reason: {str(e)}",
                extra={
                    'tags': {
                        'action': 'login',
                        'status': 'failed',
                        'user': username
                    }
                }
            )

            return Response(
                {"detail": "Невірний логін або пароль"},
                status=401
            )


        data = serializer.validated_data
        access = data.get("access")
        refresh = data.get("refresh")

  
        user = serializer.user
        role = user.role
        
        update_last_login(None, user)

        logger.info(f"User logged in: {user.username} (Role: {user.role})", extra={
            'tags': {
                'action': 'login', 
                'status': 'success', 
                'user': user.username,
                'role': user.role
            }
        })
        user_guid_1c = bin_to_guid_1c(user.user_id_1C)

        resp = Response(
            {
                "access": access,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "full_name": user.full_name,
                    "role": role,
                    "user_id_1c": user_guid_1c,
                },
                "role": role,
            },
            status=status.HTTP_200_OK
        )


        resp.set_cookie(
            key="refresh_token",
            value=refresh,
            httponly=True,
            secure=settings.SIMPLE_JWT.get("AUTH_COOKIE_SECURE", False),
            samesite="Lax",
            max_age=settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
        )

        return resp




@extend_schema(exclude=True)
class CustomTokenRefreshView(TokenRefreshView):
    serializer_class = TokenRefreshSerializer

    @extend_schema(
        summary="Оновлення access-токена",
        description=(
            "Оновлює **access JWT token** на основі **refresh token**, "
            "який передається **через HTTP-only cookie**.\n\n"
            "📌 **ВАЖЛИВО:**\n"
            "- refresh token **НЕ передається в body**\n"
            "- він має бути присутній у cookie `refresh_token`\n\n"
            "🔐 **Доступ:**\n"
            "- Без Authorization header\n"
            "- refresh token з cookie\n\n"
            "📤 **Повертає:**\n"
            "- новий access token"
        ),
        request=None,
        responses={
            200: inline_serializer(
                name="TokenRefreshResponse",
                fields={
                    "access": serializers.CharField(
                        help_text="Новий JWT access token"
                    )
                },
            ),
            401: inline_serializer(
                name="TokenRefreshUnauthorized",
                fields={
                    "detail": serializers.CharField()
                },
            ),
        },
        tags=["Auth"],
        auth=[],  
    )
    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get("refresh_token")
        if not refresh_token:
            # logger.info("Token refresh failed: No refresh token in cookies")
            return Response({"detail": "Refresh token not found"}, status=status.HTTP_401_UNAUTHORIZED)
        

        
        serializer = self.get_serializer(data={"refresh": refresh_token})
        try:
            serializer.is_valid(raise_exception=True)


        except (InvalidToken, TokenError) as e:
            # logger.warning(f"Token refresh failed: Invalid or expired token", extra={
            #     'tags': {'action': 'token_refresh', 'status': 'expired'}
            # })
            return Response({"detail": "Token is invalid or expired"}, status=status.HTTP_401_UNAUTHORIZED)

        access = serializer.validated_data.get("access")
        
    
        user = request.user if request.user.is_authenticated else None
        role = user.role if user else None

        # logger.debug("JWT Token refreshed successfully")
        return Response({"access": access})

@extend_schema(exclude=True)
class LogoutView(APIView):
    @extend_schema(
        summary="Вихід з системи (Logout)",
        description=(
            "Завершує сесію користувача.\n\n"
            "📌 Логіка:\n"
            "- refresh token береться з **HTTP-only cookie** `refresh_token`\n"
            "- refresh token додається у **blacklist** (якщо валідний)\n"
            "- cookie `refresh_token` видаляється\n\n"
            "🔐 **Доступ:**\n"
            "- тільки JWT-авторизований користувач\n\n"
            "⚠️ Access token не передається в body — лише в header `Authorization`."
        ),
        tags=["Auth"],
        auth=[{"jwtAuth": []}],
    )
    def post(self, request):
        refresh_token = request.COOKIES.get("refresh_token")
        user_name = request.user.username if request.user.is_authenticated else "anonymous"


        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
                logger.info(f"User logged out: {user_name}", extra={
                    'tags': {'action': 'logout', 'user': user_name}
                })
            except Exception as e:

                logger.error(f"Logout error for {user_name}: {str(e)}", exc_info=True)

 
        resp = Response(status=status.HTTP_205_RESET_CONTENT)
        resp.delete_cookie("refresh_token")
        # resp.delete_cookie("sessionid")
        # resp.delete_cookie("csrftoken")
        return resp


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        return Response({
            "user": {
                "id": user.id,
                "username": user.username,
                "full_name": getattr(user, "full_name", ""),
                "role": getattr(user, "role", ""),
            },
            "role": getattr(user, "role", "")
        })


# @extend_schema_view(
#     get=extend_schema(
#         tags=["Auth"],
#         summary="Отримати дані для завершення реєстрації",
#         description="""
# Повертає дані користувача, повʼязаного з invite-кодом.

# ### Логіка:
# - invite має існувати
# - invite не використаний
# - invite дійсний 24 години
# - користувач уже існує в системі

# Використовується для заповнення форми завершення реєстрації.
# """,
#         parameters=[
#             OpenApiParameter(
#                 name="code",
#                 type=OpenApiTypes.STR,
#                 location=OpenApiParameter.PATH,
#                 description="Invite-код з посилання",
#                 required=True,
#             ),
#         ],
#         responses={
#             200: OpenApiResponse(
#                 response=CompleteRegistrationSerializer,
#                 description="Дані користувача для реєстрації",
#             ),
#             404: OpenApiResponse(description="Invalid invite code або user not found"),
#             400: OpenApiResponse(description="Invite неактивний або вже використаний"),
#         },
#     ),
#     post=extend_schema(
#         tags=["Auth"],
#         summary="Завершити реєстрацію за invite-кодом",
#         description="""
# Завершує реєстрацію користувача за invite-посиланням.

# ### Дії:
# - валідація даних
# - збереження користувача
# - позначення invite як використаного

# Після успішного виконання invite стає недійсним.
# """,
#         parameters=[
#             OpenApiParameter(
#                 name="code",
#                 type=OpenApiTypes.STR,
#                 location=OpenApiParameter.PATH,
#                 description="Invite-код з посилання",
#                 required=True,
#             ),
#         ],
#         request=CompleteRegistrationSerializer,
#         responses={
#             200: OpenApiResponse(
#                 response=CompleteRegistrationSerializer,
#                 description="Реєстрація завершена",
#             ),
#             400: OpenApiResponse(description="Помилка валідації"),
#             404: OpenApiResponse(description="Invalid invite code або user not found"),
#         },
#     ),
#     exclude=True
# )
@extend_schema(exclude=True)
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def register_with_invite(request, code):

    start_time = time.time()
    # ---------- INVITE ----------
    try:
        invite = Invitation.objects.get(code__iexact=code)
    except Invitation.DoesNotExist:
        logger.warning(f"Invalid invite code attempt: {code}")
        return Response(
            {"error": "Invalid invite code"},
            status=status.HTTP_404_NOT_FOUND
        )

  
    if invite.used:
        logger.info(f"Used invite link accessed: {code}")
        return Response(
            {"error": "Це посилання вже використано"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if timezone.now() > invite.created_at + timedelta(hours=24):
        logger.info(f"Expired invite link accessed: {code}")
        return Response(
            {"error": "Це посилання більше не активне"},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = CustomUser.objects.get(user_id_1C=invite.user_id_1C)
    except CustomUser.DoesNotExist:
        logger.error(f"Invite exists but User 1C not found: {bin_to_guid_1c(invite.user_id_1C)}")
        return Response(
            {"error": "User not found"},
            status=status.HTTP_404_NOT_FOUND
        )


    user_guid_str = bin_to_guid_1c(user.user_id_1C)
    bot_username = settings.TELEGRAM_BOT_USERNAME
    tg_link = f"https://t.me/{bot_username}?start={user_guid_str}"
    should_offer_telegram_after_registration = user.role not in {"manager", "region_manager", "branch_manager"}

    # ---------- GET ----------
    if request.method == "GET":
        serializer = CompleteRegistrationSerializer(user)

        data = serializer.data
        data["tg_link"] = tg_link if should_offer_telegram_after_registration else ""
        return Response(data, status=status.HTTP_200_OK)


    serializer = CompleteRegistrationSerializer(
        user,
        data=request.data,
        partial=True
    )

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        serializer.save()
        invite.markAsUsed()

        duration = time.time() - start_time
        logger.info(f"User registration completed via invite", extra={
            'tags': {
                'action': 'registration_complete',
                'user': user.username,
                'duration_sec': round(duration, 3)
            }
        })

        if user.role not in {"manager", "region_manager", "branch_manager"} and user.email:
            send_registration_success_email(user, tg_link)

    
        data = serializer.data
        data["tg_link"] = tg_link if should_offer_telegram_after_registration else ""

        return Response(data, status=status.HTTP_200_OK)
    
    except Exception as e:
        logger.error(f"Critical error during registration saving: {str(e)}", exc_info=True)
        return Response({"error": "Internal server error"}, status=500)


@extend_schema(
    summary="Отримати список клієнтів",
    description=(
        "Повертає список **клієнтів порталу**.\n\n"
        "🔐 **Доступ:**\n"
        "- **JWT авторизація обовʼязкова**\n"
        "- Тільки для користувачів з роллю **manager / admin** (логіка контролю доступу)\n\n"
        "📌 Використовується, наприклад, для вибору клієнта менеджером."
    ),
    tags=["Auth"], 
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_customers(request):
    start_time = time.time()
    user_name = request.user.username

    customers = User.objects.filter(role='customer').values('id', 'full_name')
    data = list(customers)

    duration = time.time() - start_time
    logger.info(f"Manager {user_name} requested customer list", extra={
        'tags': {
            'action': 'get_customers',
            'user': user_name,
            'count': len(data),
            'duration_sec': round(duration, 3)
        }
    })
    
    return Response(data)



@sync_to_async
def execute_balance_procedure(user_id_1c):
    with connection.cursor() as cursor:
        from utils.finance_order_queries import finance_order_sql
        cursor.execute(finance_order_sql("GetDealerAdvanceBalanceLocal.sql", "Контрагент"), [user_id_1c])
        return cursor.fetchone()



@extend_schema(
    summary="Баланс контрагента (Customer)",
    description=(
        "Повертає баланс контрагента для поточного авторизованого користувача.\n\n"
        "🔐 Доступ:\n"
        "- лише JWT авторизований користувач\n"
        "- роль користувача **customer**\n\n"
        "📌 Дані беруться з:\n"
        "- request.user.user_id_1C\n"
        "- збереженої процедури **GetDealerAdvanceBalance**"
    ),
    
    auth=[{"jwtAuth": []}],
    tags=["Auth"],
    exclude=True
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
@safe_view
def get_balance_view(request):  # Синхронна для DRF
    start_time = time.time()
    user = request.user

    if not bool(getattr(user, "permit_finance_info", False)):
        logger.warning(f"Balance access denied by PermitFinanceInfo for {user.username}")
        return JsonResponse({"detail": "Доступ до фінансової інформації вимкнено."}, status=403)

    # Швидка синхронна перевірка прав, не заходячи в асинхронний контекст
    if getattr(user, 'role', None) not in ['customer', 'internal_dealer']:
        logger.warning(f"Balance access denied for role {getattr(user, 'role', 'None')}: {user.username}")
        return JsonResponse({'detail': 'У вас немає прав для перегляду балансу.'}, status=403)

    if user.role == "internal_dealer":
        from .internal_dealer_queries import internal_dealer_balance_sql
        try:
            with connection.cursor() as cursor:
                cursor.execute(internal_dealer_balance_sql(), [user.user_id_1C])
                balances = [
                    {"debt_sum": row[0], "my_wallet": row[1], "currency": row[3]}
                    for row in cursor.fetchall()
                ]
            primary = balances[0] if balances else {"debt_sum": 0, "my_wallet": 0, "currency": ""}
            return JsonResponse({
                **primary, "sum": primary["my_wallet"],
                "my_name": user.full_name, "full_name": user.full_name, "balances": balances,
            })
        except Exception:
            logger.exception("Unable to load internal dealer currency balances")
            return JsonResponse({"detail": "Unable to load currency balances"}, status=500)

    # Внутрішня асинхронна функція для I/O операцій
    async def _async_logic():
        try:
            # Викликаємо збережену процедуру асинхронно
            row = await execute_balance_procedure(user.user_id_1C)
            
            if not row:
                logger.info(f"Balance empty for user {user.username}")
                return {
                    "data": {
                        "sum": 0,
                        "my_wallet": 0,
                        "debt_sum": 0,
                        "full_name": "",
                        "my_name": "",
                        "currency": "",
                    }
                }

            debt_sum = row[0] if len(row) > 0 else 0
            my_wallet = row[1] if len(row) > 1 else 0
            my_name = row[2] if len(row) > 2 else ""
            currency = row[3] if len(row) > 3 else ""

            return {
                "data": {
                    "sum": my_wallet,
                    "my_wallet": my_wallet,
                    "debt_sum": debt_sum,
                    "full_name": my_name,
                    "my_name": my_name,
                    "currency": currency,
                }
            }
        except Exception as e:
            return {"error": str(e)}

    # Запускаємо асинхронну логіку
    result = async_to_sync(_async_logic)()

    # Обробка результату
    if "error" in result:
        logger.error(f"SQL Error in get_balance_view: {result['error']}", exc_info=True)
        return JsonResponse({"detail": "Помилка отримання балансу з бази даних"}, status=500)

    duration = time.time() - start_time
    
    # Роскомментуйте, якщо потрібен лог успіху на продакшені:
    # logger.info(f"Balance retrieved for {user.username}", extra={
    #     'tags': {
    #         'action': 'get_balance',
    #         'user': user.username,
    #         'duration_sec': round(duration, 3)
    #     }
    # })

    return JsonResponse(result["data"])

@extend_schema(
    tags=["users"],
    auth=[{"jwtAuth":[]}],
    exclude=True
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_user_name_view(request):
    """
    Повертає ім'я поточного користувача.
    """
    start_time = time.time()
    user = request.user
    
    full_name = getattr(user, 'full_name', '') 
    if not full_name:
        full_name = user.username

    # Логуємо активність користувача
    duration = time.time() - start_time
    logger.info(f"User profile name requested: {user.username}", extra={
        'tags': {
            'action': 'get_user_name',
            'user': user.username,
            'duration_sec': round(duration, 3)
        }
    })

    return JsonResponse({"full_name": full_name})




@extend_schema(
    tags=["Auth"],  # 👈 AUTH TAG
    summary="Change password",
    description=(
        "Дозволяє авторизованому користувачу змінити свій пароль. "
        "Потрібно вказати поточний пароль."
    ),
    request=ChangePasswordSerializer,
    responses={
        200: OpenApiResponse(
            description="Пароль успішно змінено",
            response={
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "example": "success"
                    },
                    "message": {
                        "type": "string",
                        "example": "Пароль успішно змінено."
                    }
                }
            }
        ),
        400: OpenApiResponse(
            description="Невірний пароль або некоректні дані"
        ),
        401: OpenApiResponse(
            description="Користувач не авторизований"
        ),
        500: OpenApiResponse(
            description="Помилка сервера"
        ),
    },
    auth=[
        {"jwtAuth": []}
    ],
    exclude=True
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_password_client(request):
    """
    Дозволяє авторизованому користувачу змінити свій пароль.
    """
    start_time = time.time()
    user = request.user
    
    old_password = request.data.get('old_password')
    new_password = request.data.get('new_password')

    if not all([old_password, new_password]):
        return Response(
            {"error": "Потрібні обидва поля: old_password та new_password."},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Перевірка старого пароля
    if not user.check_password(old_password):
        logger.warning(f"Failed password change attempt: Incorrect old password for user {user.username}", extra={
            'tags': {'action': 'change_password', 'status': 'failed', 'user': user.username}
        })
        return Response(
            {"error": "Невірний поточний пароль."},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user.set_password(new_password)
        user.is_active = True
        user.save()
        
        duration = time.time() - start_time
        logger.info(f"Password changed successfully for user: {user.username}", extra={
            'tags': {
                'action': 'change_password', 
                'status': 'success', 
                'user': user.username,
                'duration_sec': round(duration, 3)
            }
        })
        
        return Response(
            {"status": "success", "message": "Пароль успішно змінено."},
            status=status.HTTP_200_OK
        )
    except Exception as e:
        logger.error(f"Critical error during password change for {user.username}: {str(e)}", exc_info=True)
        return Response(
            {"error": f"Помилка при збереженні нового пароля."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


    ## Функція для Адміністратора (не потрібен старий пароль)

@extend_schema(
    summary="Змінити пароль користувачу (ADMIN)",
    description=(
        "Дозволяє **адміністратору** змінити пароль іншому користувачу.\n\n"
        "🔐 **Доступ:**\n"
        "- Тільки **JWT**\n"
        "- Тільки користувач з роллю **admin**\n\n"
        "📌 Пароль передається у тілі запиту.\n"
        "Поточний пароль користувача **не потрібен**."
    ),
    parameters=[
        OpenApiParameter(
            name="user_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="ID користувача, якому змінюється пароль",
            required=True,
        ),
    ],
    request=inline_serializer(
        name="AdminChangePasswordRequest",
        fields={
            "password": serializers.CharField(
                min_length=6,
                help_text="Новий пароль користувача"
            )
        },
    ),
    responses={
        200: inline_serializer(
            name="AdminChangePasswordSuccess",
            fields={
                "detail": serializers.CharField(
                    help_text="Результат виконання операції"
                )
            },
        ),
        400: inline_serializer(
            name="AdminChangePasswordBadRequest",
            fields={
                "detail": serializers.CharField()
            },
        ),
        403: inline_serializer(
            name="AdminChangePasswordForbidden",
            fields={
                "detail": serializers.CharField()
            },
        ),
        404: inline_serializer(
            name="AdminChangePasswordNotFound",
            fields={
                "detail": serializers.CharField()
            },
        ),
    },
    tags=["users"],
    auth=[{"jwtAuth": []}],
    exclude=True
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def admin_change_user_password(request, user_id):
    """
    Адмін змінює пароль іншому користувачу.
    """
    start_time = time.time()
    admin_user = request.user

    requester_role = str(getattr(admin_user, "role", "") or "").strip().lower()
    if requester_role not in {"admin", *BRANCH_LEADERSHIP_ROLES}:
        logger.warning(f"Unauthorized password change attempt by {admin_user.username}", extra={
            'tags': {'action': 'admin_change_password', 'status': 'forbidden', 'admin': admin_user.username}
        })
        return Response({"detail": "Доступ заборонено"}, status=403)

    try:
        target_user = CustomUser.objects.get(id=user_id)
    except CustomUser.DoesNotExist:
        return Response({"detail": "Користувача не знайдено"}, status=404)

    if not _can_manage_scoped_user(admin_user, target_user):
        return Response({"detail": "Ви можете змінювати пароль лише своїм користувачам"}, status=403)

    password = request.data.get("password")
    if not password:
        return Response({"detail": "Пароль не передано"}, status=400)

    try:
        target_user.set_password(password)
        target_user.is_active = True
        target_user.save(update_fields=["password", "is_active"])

        duration = time.time() - start_time

        logger.info(f"ADMIN {admin_user.username} changed password for user {target_user.username}", extra={
            'tags': {
                'action': 'admin_change_password',
                'status': 'success',
                'admin': admin_user.username,
                'target_user': target_user.username,
                'duration_sec': round(duration, 3)
            }
        })

        return Response({"detail": "Пароль успішно оновлено"})
    except Exception as e:
        logger.error(f"Error in admin_change_user_password: {str(e)}", exc_info=True)
        return Response({"detail": "Internal server error"}, status=500)
    


@extend_schema(
    summary="Отримати список користувачів (ADMIN)",
    description=(
        "Повертає список **всіх користувачів порталу** з основними даними.\n\n"
        "🔐 **Доступ:**\n"
        "- Тільки **JWT**\n"
        "- Тільки користувач з роллю **admin**\n\n"
        "📌 Дані включають:\n"
        "- логін\n"
        "- ПІБ\n"
        "- email\n"
        "- роль\n"
        "- статус активності\n"
        "- телефон\n"
        "- дату завершення доступу"
    ),
    responses={
        200: inline_serializer(
            name="GetAllUsersResponse",
            fields={
                "users": serializers.ListField(
                    child=inline_serializer(
                        name="UserListItem",
                        fields={
                            "id": serializers.IntegerField(),
                            "username": serializers.CharField(),
                            "full_name": serializers.CharField(allow_null=True),
                            "email": serializers.EmailField(allow_null=True),
                            "role": serializers.CharField(),
                            "is_active": serializers.BooleanField(),
                            "phone_number": serializers.CharField(allow_null=True),
                            "expire_date": serializers.DateTimeField(allow_null=True),
                        },
                    )
                )
            },
        ),
        403: inline_serializer(
            name="GetAllUsersForbidden",
            fields={
                "detail": serializers.CharField()
            },
        ),
    },
    tags=["users"],
    auth=[{"jwtAuth": []}],
    exclude=True
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_all_users_view(request):
    start_time = time.time()
    admin_user = request.user
    requester_role = str(getattr(admin_user, "role", "") or "").strip().lower()

    if requester_role not in {"admin", "branch_manager", "branches_director"}:
        logger.warning(f"Unauthorized user list request by {admin_user.username}")
        return Response(
            {"detail": "У вас немає прав для перегляду цього списку"},
            status=status.HTTP_403_FORBIDDEN
        )

    try:
        users = CustomUser.objects.select_related("branch").all()
        if str(admin_user.username).casefold() != "admin":
            users = users.exclude(username__iexact="admin")
        accessible_contractors = set()

        if requester_role in {"branch_manager", "branches_director"}:
            accessible_contractors = set(get_accessible_dealer_binaries(admin_user))
            scope = Q(id=admin_user.id)

            if requester_role == "branch_manager":
                if not admin_user.branch_id:
                    return Response({"users": [], "branches": []})
                scope |= Q(branch_id=admin_user.branch_id)
            else:
                scope |= Q(branch__isnull=False)

            if accessible_contractors:
                scope |= Q(user_id_1C__in=accessible_contractors)

            users = users.filter(scope)

        users = users.order_by("role", "full_name")

        # Оптимізація: отримуємо всі інвайти одним запитом
        invites_map = {
            i.user_id_1C: i.used 
            for i in Invitation.objects.all()
        }

        data = [
            {
                "id": u.id,
                "username": u.username,
                "full_name": u.full_name,
                "email": u.email,
                "role": u.role,
                "is_active": u.is_active,
                "permit_finance_info": bool(u.permit_finance_info),
                "load_all_contractor_addresses": bool(u.load_all_contractor_addresses),
                "internal_dealer_can_edit": u.internal_dealer_can_edit,
                "branch_id": u.branch_id,
                "branch_name": u.branch.name if u.branch_id else None,
                "is_branch": bool(u.is_branch),
                "phone_number": u.phone_number,
                "expire_date": u.expire_date,
                "is_invited": invites_map.get(u.user_id_1C) is not None,
                "invite_accepted": invites_map.get(u.user_id_1C, False),
                "can_edit": _can_manage_scoped_user(admin_user, u, accessible_contractors=accessible_contractors),
                "can_deactivate_or_delete": admin_user.id != u.id and _can_manage_scoped_user(
                    admin_user, u, accessible_contractors=accessible_contractors
                ),
            }
            for u in users
        ]

        duration = time.time() - start_time
        logger.info(f"ADMIN {admin_user.username} fetched all users list", extra={
            'tags': {
                'action': 'get_all_users',
                'admin': admin_user.username,
                'count': len(data),
                'duration_sec': round(duration, 3)
            }
        })

        branches_query = Branch.objects.filter(is_active=True)
        if requester_role == "branch_manager":
            branches_query = branches_query.filter(id=admin_user.branch_id)

        branches = list(
            branches_query
            .values("id", "name", "code")
            .order_by("name")
        )
        return Response({"users": data, "branches": branches})
    
    except Exception as e:
        logger.error(f"Error fetching users list: {str(e)}", exc_info=True)
        return Response({"detail": "Internal server error"}, status=500)
    



from datetime import datetime
from django.utils.timezone import make_aware, get_current_timezone

@extend_schema(
    summary="Редагувати користувача (ADMIN)",
    description=(
        "Оновлює дані користувача порталу.\n\n"
        "🔐 **Доступ:**\n"
        "- Тільки **JWT**\n"
        "- Тільки користувач з роллю **admin**\n\n"
        "✏️ Можна змінювати:\n"
        "- логін, ПІБ, email, телефон\n"
        "- роль користувача\n"
        "- дату завершення доступу (**expire_date**)\n"
        "- активність (**is_active**)\n"
        "- доступ до фінансової інформації\n"
        "- старий ID порталу\n\n"
        "📌 Формат дати: **YYYY-MM-DD**"
    ),
    parameters=[
        OpenApiParameter(
            name="user_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="ID користувача, якого потрібно відредагувати",
            required=True,
        ),
    ],
    request=inline_serializer(
        name="AdminEditUserRequest",
        fields={
            "username": serializers.CharField(required=False),
            "full_name": serializers.CharField(required=False, allow_blank=True),
            "email": serializers.EmailField(required=False, allow_blank=True),
            "phone_number": serializers.CharField(required=False, allow_blank=True),
            "role": serializers.ChoiceField(
                choices=["admin", "manager", "region_manager", "branch_manager", "branches_director", "customer", "internal_dealer"],
                required=False,
            ),
            "expire_date": serializers.DateField(
                required=False,
                help_text="Дата завершення доступу (YYYY-MM-DD)",
            ),
            "is_active": serializers.BooleanField(required=False),
            "permit_finance_info": serializers.BooleanField(required=False),
            "load_all_contractor_addresses": serializers.BooleanField(required=False),
            "internal_dealer_can_edit": serializers.BooleanField(required=False),
            "old_portal_id": serializers.CharField(required=False, allow_blank=True),
        },
    ),
    responses={
        200: inline_serializer(
            name="AdminEditUserSuccess",
            fields={
                "detail": serializers.CharField(),
                "user": inline_serializer(
                    name="EditedUser",
                    fields={
                        "id": serializers.IntegerField(),
                        "username": serializers.CharField(),
                        "full_name": serializers.CharField(allow_null=True),
                        "email": serializers.EmailField(allow_null=True),
                        "phone_number": serializers.CharField(allow_null=True),
                        "role": serializers.CharField(),
                        "expire_date": serializers.DateTimeField(allow_null=True),
                        "is_active": serializers.BooleanField(),
                        "permit_finance_info": serializers.BooleanField(),
                        "load_all_contractor_addresses": serializers.BooleanField(),
                        "old_portal_id": serializers.CharField(allow_null=True),
                    },
                ),
            },
        ),
        400: inline_serializer(
            name="AdminEditUserBadRequest",
            fields={
                "error": serializers.CharField()
            },
        ),
        403: inline_serializer(
            name="AdminEditUserForbidden",
            fields={
                "detail": serializers.CharField()
            },
        ),
        404: inline_serializer(
            name="AdminEditUserNotFound",
            fields={
                "detail": serializers.CharField()
            },
        ),
    },
    tags=["users"],
    auth=[{"jwtAuth": []}],
    exclude=True
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def admin_edit_user_view(request, user_id):

    start_time = time.time()
    admin_user = request.user
    
    requester_role = str(getattr(request.user, "role", "") or "").strip().lower()
    if requester_role not in {"admin", *BRANCH_LEADERSHIP_ROLES}:
        logger.warning(f"Unauthorized user edit attempt by {admin_user.username}")
        return Response({"detail": "Доступ заборонено"}, status=403)

    try:
        user = CustomUser.objects.get(id=user_id)
    except CustomUser.DoesNotExist:
        return Response({"detail": "Користувача не знайдено"}, status=404)

    if not _can_manage_scoped_user(admin_user, user):
        return Response({"detail": "Ви можете редагувати лише своїх користувачів"}, status=403)

    allowed_fields = [
        "username", "full_name", "email", "phone_number", "role",
        "expire_date", "is_active", "permit_finance_info", "load_all_contractor_addresses",
        "branch_id", "is_branch", "old_portal_id"
    ]

    incoming = request.data.copy()
    if user.username.casefold() == "admin":
        for field in ("username", "role", "is_active", "expire_date"):
            incoming.pop(field, None)


    if requester_role in BRANCH_LEADERSHIP_ROLES:
        allowed_roles = {
            "branch_manager": {"manager", "customer", "dealer", "internal_dealer"},
            "branches_director": {"manager", "branch_manager", "customer", "dealer", "internal_dealer"},
        }[requester_role]
        incoming_role = str(incoming.get("role", user.role) or "").strip().lower()
        if incoming_role not in allowed_roles:
            return Response({"detail": "Цю роль керівник призначати не може"}, status=403)

        incoming.pop("old_portal_id", None)
        if requester_role == "branch_manager":
            if not admin_user.branch_id:
                return Response({"detail": "Для керівника не призначено філію"}, status=400)
            incoming["branch_id"] = admin_user.branch_id
        elif incoming_role in {"manager", "branch_manager"}:
            requested_branch_id = incoming.get("branch_id", user.branch_id)
            if not requested_branch_id or not Branch.objects.filter(
                id=requested_branch_id,
                is_active=True,
            ).exists():
                return Response({"detail": "Оберіть активну філію"}, status=400)

        if incoming_role == "manager":
            incoming["is_branch"] = True

    if str(incoming.get("role", user.role)) == "internal_dealer" and not user.user_id_1C:
        return Response({"detail": "Для внутрішнього дилера потрібна прив’язка до контрагента 1С."}, status=400)

    # Checkboxes → bool
    bool_fields = ["is_active", "permit_finance_info", "load_all_contractor_addresses", "is_branch"]
    for field in bool_fields:
        if field in incoming:
            incoming[field] = incoming[field] in ["true", "True", True, "1", 1]

    if "branch_id" in incoming:
        branch_id = incoming.get("branch_id")
        if branch_id in ("", None):
            incoming["branch_id"] = None
        else:
            try:
                incoming["branch_id"] = int(branch_id)
            except (TypeError, ValueError):
                return Response({"error": "Невірна філія"}, status=400)
            if not Branch.objects.filter(id=incoming["branch_id"], is_active=True).exists():
                return Response({"error": "Філію не знайдено"}, status=400)

    if str(incoming.get("role", user.role) or "").strip().lower() == "region_manager":
        incoming["is_branch"] = bool(incoming.get("branch_id", user.branch_id))

    # 🔥 Робимо expire_date timezone-aware
    if "expire_date" in incoming and incoming["expire_date"]:
        try:
            # перетворюємо YYYY-MM-DD на aware datetime
            dt = datetime.strptime(incoming["expire_date"], "%Y-%m-%d")
            incoming["expire_date"] = make_aware(dt, get_current_timezone())
        except ValueError:
            return Response({"error": "Невірний формат дати"}, status=400)

    # Оновлення полів
    for field in allowed_fields:
        if field in incoming:
            setattr(user, field, incoming[field])


    changed_fields = []
    for field in allowed_fields:
        if field in incoming:
            setattr(user, field, incoming[field])
            changed_fields.append(field)

    from django.db import transaction
    with transaction.atomic():
        user.save()
        if "internal_dealer_can_edit" in incoming:
            from django.contrib.auth.models import Permission
            permission = Permission.objects.get(
                content_type__app_label="users", content_type__model="customuser",
                codename="edit_internal_dealer",
            )
            allowed = incoming["internal_dealer_can_edit"] in ["true", "True", True, "1", 1]
            if user.role == "internal_dealer" and allowed:
                user.user_permissions.add(permission)
            else:
                user.user_permissions.remove(permission)
            for cache_name in ("_perm_cache", "_user_perm_cache", "_group_perm_cache", "internal_dealer_can_edit"):
                user.__dict__.pop(cache_name, None)
            changed_fields.append("internal_dealer_can_edit")


    duration = time.time() - start_time
    logger.info(f"ADMIN {admin_user.username} edited user {user.username}", extra={
        'tags': {
            'action': 'admin_edit_user',
            'admin': admin_user.username,
            'target_user': user.username,
            'changed_fields': ", ".join(changed_fields),
            'duration_sec': round(duration, 3)
        }
    })



    return Response({
        "detail": "Дані користувача успішно оновлено",
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "email": user.email,
            "phone_number": user.phone_number,
            "role": user.role,
            "expire_date": user.expire_date,
            "is_active": user.is_active,
            "permit_finance_info": user.permit_finance_info,
            "load_all_contractor_addresses": user.load_all_contractor_addresses,
            "internal_dealer_can_edit": user.internal_dealer_can_edit,
            "branch_id": user.branch_id,
            "branch_name": user.branch.name if user.branch_id else None,
            "is_branch": user.is_branch,
            "old_portal_id": user.old_portal_id,
        }
    })



from datetime import datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import CustomUser

@extend_schema(
    summary="Деактивувати користувача (ADMIN)",
    description=(
        "Деактивує користувача порталу шляхом встановлення **is_active = false**.\n\n"
        "🔐 **Доступ:**\n"
        "- Тільки **JWT**\n"
        "- Тільки користувач з роллю **admin**\n\n"
        "📌 Користувач залишається в системі, але не може авторизуватися.\n"
        "📌 Дані користувача повертаються у відповіді."
    ),
    parameters=[
        OpenApiParameter(
            name="user_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="ID користувача, якого потрібно деактивувати",
            required=True,
        ),
    ],
    responses={
        200: inline_serializer(
            name="AdminDeactivateUserSuccess",
            fields={
                "detail": serializers.CharField(
                    help_text="Результат виконання операції"
                ),
                "user": inline_serializer(
                    name="DeactivatedUser",
                    fields={
                        "id": serializers.IntegerField(),
                        "username": serializers.CharField(),
                        "full_name": serializers.CharField(allow_null=True),
                        "email": serializers.EmailField(allow_null=True),
                        "role": serializers.CharField(),
                        "is_active": serializers.BooleanField(),
                        "expire_date": serializers.DateField(allow_null=True),
                    },
                ),
            },
        ),
        403: inline_serializer(
            name="AdminDeactivateUserForbidden",
            fields={
                "detail": serializers.CharField()
            },
        ),
        404: inline_serializer(
            name="AdminDeactivateUserNotFound",
            fields={
                "detail": serializers.CharField()
            },
        ),
    },
    tags=["users"],
    auth=[{"jwtAuth": []}],
    exclude=True
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def admin_deactivate_user_view(request, user_id):
    """
    Деактивація користувача (is_active = False).
    Доступ адміністратору та керівникам у межах їхньої філії.
    """

    start_time = time.time()
    admin_user = request.user

    if admin_user.role not in {"admin", *BRANCH_LEADERSHIP_ROLES}:
        logger.warning(f"Unauthorized deactivation attempt by {admin_user.username}")
        return Response({"detail": "Доступ заборонено"}, status=403)

    if admin_user.id == user_id:
        return Response({"detail": "Не можна деактивувати власний акаунт"}, status=400)

    try:
        user = CustomUser.objects.get(id=user_id)
    except CustomUser.DoesNotExist:
        return Response({"detail": "Користувача не знайдено"}, status=404)

    if not _can_manage_scoped_user(admin_user, user):
        return Response({"detail": "Ви можете керувати лише доступними вам користувачами."}, status=403)

    if not user.is_active:
        return Response({
            "detail": "Користувач вже деактивований",
            "user": {
                "id": user.id,
                "username": user.username,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role,
                "is_active": user.is_active,
                "expire_date": user.expire_date,
            }
        }, status=200)

    CustomUser.objects.filter(id=user_id).update(is_active=False)
    user.refresh_from_db()

    duration = time.time() - start_time
    logger.info(f"ADMIN {admin_user.username} DEACTIVATED user {user.username}", extra={
        'tags': {
            'action': 'admin_deactivate_user',
            'admin': admin_user.username,
            'target_user': user.username,
            'duration_sec': round(duration, 3)
        }
    })

    return Response({
        "detail": "Користувача деактивовано",
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "expire_date": user.expire_date,
        }
    }, status=200)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def admin_delete_user_view(request, user_id):
    """
    Повне видалення користувача порталу.
    Доступ адміністратору та керівникам у межах їхньої філії.
    """

    start_time = time.time()
    admin_user = request.user

    if admin_user.role not in {"admin", *BRANCH_LEADERSHIP_ROLES}:
        logger.warning(f"Unauthorized delete attempt by {admin_user.username}")
        return Response({"detail": "Доступ заборонено"}, status=403)

    if admin_user.id == user_id:
        return Response({"detail": "Не можна видалити власний акаунт"}, status=400)

    try:
        user = CustomUser.objects.get(id=user_id)
    except CustomUser.DoesNotExist:
        return Response({"detail": "Користувача не знайдено"}, status=404)

    if not _can_manage_scoped_user(admin_user, user):
        return Response({"detail": "Ви можете керувати лише доступними вам користувачами."}, status=403)

    deleted_snapshot = {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
    }

    try:
        with transaction.atomic():
            user.delete()
    except Exception as exc:
        logger.error(f"Error deleting user {deleted_snapshot['username']}: {str(exc)}", exc_info=True)
        return Response({"detail": "Не вдалося видалити користувача"}, status=400)

    duration = time.time() - start_time
    logger.info(f"ADMIN {admin_user.username} DELETED user {deleted_snapshot['username']}", extra={
        'tags': {
            'action': 'admin_delete_user',
            'admin': admin_user.username,
            'target_user': deleted_snapshot['username'],
            'duration_sec': round(duration, 3)
        }
    })

    return Response({
        "detail": "Користувача повністю видалено",
        "user": deleted_snapshot,
    }, status=200)


@extend_schema(
    summary="Отримати поточного користувача",
    description=(
        "Повертає інформацію про **поточного авторизованого користувача порталу**.\n\n"
        "🔐 **Доступ:**\n"
        "- тільки **JWT (Bearer token)**\n\n"
        "📌 Використовується фронтендом для:\n"
        "- визначення ролі користувача\n"
        "- отримання GUID контрагента (1C)\n"
        "- ініціалізації сесії\n"
    ),
    responses={
        200: inline_serializer(
            name="CurrentUserResponse",
            fields={
                "id": serializers.IntegerField(help_text="ID користувача в порталі"),
                "username": serializers.CharField(help_text="Логін користувача"),
                "full_name": serializers.CharField(help_text="Повне імʼя користувача"),
                "role": serializers.CharField(help_text="Роль користувача (admin, manager, customer тощо)"),
                "user_id_1c": serializers.UUIDField(
                    allow_null=True,
                    help_text="GUID контрагента в 1C (може бути null)"
                ),
            },
        ),
        401: OpenApiTypes.OBJECT,
    },
    tags=["Auth"],
    auth=[{"jwtAuth": []}],
    exclude=True
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_current_user(request):
    from users.dealer_preview import is_primary_admin
    user = request.user

    logger.debug(f"Session heartbeat for {user.username}", extra={
        'tags': {'action': 'get_current_user', 'user': user.username, 'role': user.role}
    })


    user_guid_1c = bin_to_guid_1c(user.user_id_1C) if user.user_id_1C else None

    return Response({
        "can_preview_staff": is_primary_admin(user),
        "staff_preview": isinstance(request.auth, dict) and bool(request.auth.get("staff_preview")),
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "permit_finance_info": bool(user.permit_finance_info),
        "load_all_contractor_addresses": bool(user.load_all_contractor_addresses),
        "internal_dealer_can_edit": user.internal_dealer_can_edit,

        "user_id_1c": user_guid_1c,

    })


from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.db import connection

from backend.utils.BinToGuid1C import bin_to_guid_1c
from backend.utils.GuidToBin1C import guid_to_1c_bin

@extend_schema(
    summary="Доступні користувачі порталу дилерів",
    description=(
        "Повертає список користувачів порталу дилерів відповідно до ролі "
        "авторизованого користувача.\n\n"
        "📌 Дані беруться з SQL-процедури "
        "**dbo.GetDealerPortalUsers_2**.\n\n"
        "Правила доступу:\n"
        "- **admin**, **director** — усі активні дилери порталу;\n"
        "- **manager** — закріплені за менеджером дилери;\n"
        "- **region_manager** — закріплені за регіональним менеджером дилери;\n"
        "- **dealer**, **customer** — лише власний контрагент.\n\n"
        "🧾 Поле **ContractorID** повертається у форматі GUID."
    ),
    tags=["Dealer information"],
    auth=[
        {"jwtAuth": []}
    ],
    exclude=True
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_dealer_portal_users(request):
    start_time = time.time()

    requester_user_id = request.user.id
    requester_username = request.user.username
    requester_role = getattr(request.user, "role", None)

    logger.info(
        "Fetching available dealer portal users via SQL",
        extra={
            "tags": {
                "action": "get_portal_users",
                "user_id": requester_user_id,
                "user": requester_username,
                "role": requester_role,
            }
        },
    )

    try:
        if request.GET.get("dealer_preview") == "1":
            from .dealer_preview import get_preview_dealer_accounts, PREVIEW_ROLES
            if requester_role not in PREVIEW_ROLES:
                return Response({"detail": "Вхід від імені дилера недоступний для вашої ролі."}, status=403)
            return Response(get_preview_dealer_accounts(request.user))
        else:
            rows = get_accessible_dealer_rows(request.user)
        if request.GET.get('report_groups') == '1':
            from records.dealer_groups import analytics_dealer_rows
            rows = analytics_dealer_rows(rows)

        data = []

        for record in rows:
            record = dict(record)

            contractor_id = record.get("ContractorID")

            if contractor_id:
                # BINARY(16) із бази 1С
                if isinstance(contractor_id, (bytes, bytearray, memoryview)):
                    record["ContractorID"] = bin_to_guid_1c(
                        bytes(contractor_id)
                    )
                else:
                    # Якщо драйвер уже повернув UUID/рядок
                    record["ContractorID"] = str(contractor_id)

            main_manager_id = record.get("MainManagerID")

            if main_manager_id:
                if isinstance(
                    main_manager_id,
                    (bytes, bytearray, memoryview),
                ):
                    record["MainManagerID"] = bin_to_guid_1c(
                        bytes(main_manager_id)
                    )
                else:
                    record["MainManagerID"] = str(main_manager_id)

            data.append(record)

        duration = time.time() - start_time

        logger.info(
            "Successfully fetched available dealer portal users",
            extra={
                "tags": {
                    "action": "get_portal_users",
                    "user_id": requester_user_id,
                    "role": requester_role,
                    "duration_sec": round(duration, 3),
                    "count": len(data),
                }
            },
        )

        return Response(data)

    except Exception as exc:
        duration = time.time() - start_time

        logger.error(
            "Error executing GetDealerPortalUsers_2: %s",
            str(exc),
            exc_info=True,
            extra={
                "tags": {
                    "action": "get_portal_users",
                    "user_id": requester_user_id,
                    "role": requester_role,
                    "duration_sec": round(duration, 3),
                }
            },
        )

        return Response(
            {"error": "Internal database error"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def registered_dealers_report(request):
    """Registered portal dealers, restricted to the requester's allowed portfolio."""
    role = str(getattr(request.user, "role", "") or "").strip().lower()
    if role not in {"admin", "director", "manager", "region_manager", "branch_manager", "branches_director"}:
        return Response({"detail": "Недостатньо прав для перегляду звіту."}, status=403)

    def active_manager_options():
        users = CustomUser.objects.filter(
            role__in=("manager", "region_manager", "branch_manager", "branches_director"),
            is_active=True,
        ).values("id", "full_name", "username", "role", "user_id_1C").order_by("full_name", "username")
        result = []
        for user in users:
            raw_guid = user.pop("user_id_1C", None)
            user["guid"] = (
                bin_to_guid_1c(bytes(raw_guid)).lower()
                if isinstance(raw_guid, (bytes, bytearray, memoryview))
                else None
            )
            result.append(user)
        return result

    if request.GET.get("options_only") in {"1", "true"}:
        if role not in {"admin", "director"}:
            return Response({"detail": "Перегляд списку менеджерів доступний лише адміністратору."}, status=403)
        return Response({"manager_options": active_manager_options()})

    scope_user = request.user
    scope_user_id = request.GET.get("scope_user_id")
    if scope_user_id:
        if role not in {"admin", "director"}:
            return Response({"detail": "Змінювати область звіту може лише адміністратор."}, status=403)
        try:
            scope_user = CustomUser.objects.get(
                id=int(scope_user_id),
                role__in=("manager", "region_manager", "branch_manager", "branches_director"),
            )
        except (ValueError, CustomUser.DoesNotExist):
            return Response({"detail": "Менеджера не знайдено."}, status=404)

    allowed_rows = get_accessible_dealer_rows(scope_user)

    allowed_dealers = {}
    for row in allowed_rows:
        raw_guid = row.get("ContractorID")
        if not raw_guid:
            continue
        contractor_guid = bin_to_guid_1c(bytes(raw_guid)) if isinstance(raw_guid, (bytes, bytearray, memoryview)) else str(raw_guid)
        allowed_dealers[contractor_guid.lower()] = {
            "contractor_guid": contractor_guid,
            "dealer_name": row.get("ContractorName") or row.get("DealerName") or "—",
            "main_manager_name": row.get("MainManagerName") or row.get("ManagerName") or "—",
        }

    accounts_by_dealer = {}
    portal_accounts = CustomUser.objects.filter(
        role__in=("customer", "dealer"),
        user_id_1C__isnull=False,
    ).values("username", "full_name", "user_id_1C", "is_active", "date_joined", "last_login")
    for account in portal_accounts:
        raw_guid = account["user_id_1C"]
        if not raw_guid:
            continue
        contractor_guid = bin_to_guid_1c(bytes(raw_guid)).lower()
        if contractor_guid not in allowed_dealers:
            continue
        existing = accounts_by_dealer.get(contractor_guid)
        if not existing or (
            account["last_login"] and (
                not existing["last_login"] or account["last_login"] > existing["last_login"]
            )
        ):
            accounts_by_dealer[contractor_guid] = account

    activity_border = timezone.now() - timedelta(days=30)
    dealers = []
    for contractor_guid, dealer in allowed_dealers.items():
        account = accounts_by_dealer.get(contractor_guid)
        if not account:
            continue
        last_login = account["last_login"]
        dealers.append({
            **dealer,
            "username": account["username"],
            "full_name": account["full_name"] or account["username"],
            "registered_at": account["date_joined"],
            "last_login": last_login,
            "account_active": account["is_active"],
            "active_last_30_days": bool(account["is_active"] and last_login and last_login >= activity_border),
        })

    dealers.sort(key=lambda item: (not item["active_last_30_days"], item["dealer_name"]))
    manager_options = []
    if role in {"admin", "director"}:
        manager_options = active_manager_options()

    return Response({
        "scope": {"user_id": scope_user.id, "name": scope_user.full_name or scope_user.username, "role": scope_user.role},
        "summary": {
            "attached_count": len(allowed_dealers),
            "registered_count": len(dealers),
            "active_last_30_days_count": sum(item["active_last_30_days"] for item in dealers),
            "inactive_count": sum(not item["active_last_30_days"] for item in dealers),
        },
        "dealers": dealers,
        "manager_options": manager_options,
    })


from django.db import connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

@extend_schema(
    summary="Отримати адреси дилера (розширені)",
    description=(
        "Повертає **адреси дилера** (доставка / юридичні / інші) "
        "у розширеному та **розпарсеному вигляді**.\n\n"
        "📌 Дані беруться з SQL-процедури **dbo.GetDealerAddressesParsed**.\n\n"
        "🔐 **Доступ:**\n"
        "- JWT:\n"
        "  - admin → можуть передати contractor\n"
        "  - dealer → тільки свій контрагент\n"
        "- 1C API Key → автоматично по UserId1C\n\n"
        "📥 **Параметри:**\n"
        "- `contractor` — GUID контрагента "
        "(обовʼязковий ТІЛЬКИ для admin )"
    ),
    parameters=[
        OpenApiParameter(
            name="contractor",
            type=OpenApiTypes.UUID,
            location=OpenApiParameter.QUERY,
            required=False,
            description="GUID контрагента (тільки для admin )",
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
def get_dealer_addresses_change(request):
    """
    Повертає адреси дилера (розширені)
    """
    start_time = time.time()

    # 🔐 CONTRACTOR (ЄДИНА ТОЧКА ІСТИНИ)
    try:
        contractor_bin, contractor_guid = resolve_contractor(
            request,
            allow_admin=True,
            admin_param="contractor",
        )
    except (ValueError, PermissionError) as e:
        logger.warning(f"Unauthorized address access: {str(e)}")
        return Response({"error": str(e)}, status=403)

    # 📦 SQL
    logger.info(f"Fetching parsed addresses for contractor", extra={
        'tags': {'action': 'get_parsed_addresses', 'contractor': contractor_guid}
    })

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                EXEC dbo.GetDealerAddressesParsed
                    @ContractorLink = %s
                """,
                [contractor_bin]
            )

            columns = [c[0] for c in cursor.description]
            rows = [dict(zip(columns, r)) for r in cursor.fetchall()]

        duration = time.time() - start_time
        logger.info(f"Parsed addresses retrieved successfully", extra={
            'tags': {
                'action': 'get_parsed_addresses',
                'contractor': contractor_guid,
                'duration_sec': round(duration, 3),
                'count': len(rows)
            }
        })

        return Response({
            "success": True,
            "addresses": rows
        })
    except Exception as e:
        logger.error(f"SQL Error in GetDealerAddressesParsed: {str(e)}", exc_info=True)
        return Response({"error": "Failed to retrieve parsed addresses"}, status=500)


from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from django.utils import timezone
from django.utils.dateparse import parse_datetime as django_parse_datetime
from datetime import datetime
import secrets

from backend.maintenance_mode import (
    DEFAULT_MAINTENANCE_MESSAGE,
    get_maintenance_state,
    set_maintenance_state,
)
from backend.permissions import IsAdminJWT, IsAdminJWTOr1CApiKey
from users.models import UserApiKey, CustomUser

@extend_schema(exclude=True)
@api_view(["POST"])
@permission_classes([IsAdminJWT])
def create_api_key(request):
    """
    ADMIN генерує API-key для вибраного дилера
    """
    start_time = time.time()
    admin_user = request.user

    dealer_id = request.data.get("user_id")
    name = request.data.get("name", "API access")
    expire_date_raw = request.data.get("expire_date")  

    if not dealer_id or not expire_date_raw:
        return Response(
            {"detail": "user_id and expire_date are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        dealer = CustomUser.objects.get(id=dealer_id)
    except CustomUser.DoesNotExist:
        return Response(
            {"detail": "Dealer not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not _can_manage_scoped_user(admin_user, dealer):
        return Response({"detail": "Доступ заборонено"}, status=403)

    try:
        # очікуємо YYYY-MM-DD
        expire_date = datetime.strptime(expire_date_raw, "%Y-%m-%d")
        expire_date = timezone.make_aware(expire_date)
    except ValueError:
        return Response(
            {"detail": "expire_date must be in YYYY-MM-DD format"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if expire_date <= timezone.now():
        return Response(
            {"detail": "expire_date must be in the future"},
            status=status.HTTP_400_BAD_REQUEST,
        )


    api_key_value = secrets.token_urlsafe(32)

    try:

        key = UserApiKey.objects.create(
            api_key=api_key_value,
            name=name,
            is_active=True,
            expire_date=expire_date,
            created_by=request.user, 
            user=dealer,         
        )

        duration = time.time() - start_time
        # Аудит: Хто створив ключ і для кого. САМ КЛЮЧ НЕ ЛОГУЄМО.
        logger.info(f"ADMIN {admin_user.username} created API key for dealer {dealer.username}", extra={
            'tags': {
                'action': 'create_api_key',
                'admin': admin_user.username,
                'dealer': dealer.username,
                'expire_date': expire_date_raw,
                'duration_sec': round(duration, 3)
            }
        })



        return Response(
            {
                "id": key.id,
                "api_key": api_key_value,   
                "expire_date": key.expire_date.date(),
            },
            status=status.HTTP_201_CREATED,
        )
    
    except Exception as e:
        logger.error(f"Failed to create API key for {dealer.username}: {str(e)}", exc_info=True)
        return Response({"detail": "Internal server error"}, status=500)


def _parse_maintenance_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _extract_maintenance_datetime(payload, *keys):
    for key in keys:
        if key in payload:
            raw_value = payload.get(key)
            if raw_value in (None, ""):
                return None, key

            parsed_value = django_parse_datetime(str(raw_value).strip())
            if parsed_value is None:
                try:
                    parsed_value = datetime.fromisoformat(
                        str(raw_value).strip().replace("Z", "+00:00")
                    )
                except ValueError:
                    try:
                        parsed_value = datetime.strptime(
                            str(raw_value).strip(),
                            "%Y-%m-%d %H:%M:%S",
                        )
                    except ValueError:
                        raise DRFValidationError(
                            {key: "Datetime must be ISO-8601 or YYYY-MM-DD HH:MM:SS"}
                        )

            if timezone.is_naive(parsed_value):
                parsed_value = timezone.make_aware(
                    parsed_value,
                    timezone.get_current_timezone(),
                )
            else:
                parsed_value = parsed_value.astimezone(
                    timezone.get_current_timezone()
                )

            return parsed_value, key

    return None, None


@extend_schema(exclude=True)
@api_view(["GET", "POST"])
@permission_classes([IsAdminJWTOr1CApiKey])
def one_c_maintenance_mode_view(request):
    if request.method == "GET":
        return Response({"status": "success", "data": get_maintenance_state()})

    current_state = get_maintenance_state()
    payload = request.data

    has_enabled = "enabled" in payload
    enabled = (
        _parse_maintenance_bool(payload.get("enabled"))
        if has_enabled
        else current_state["manual_enabled"]
    )

    starts_at, starts_key = _extract_maintenance_datetime(
        payload,
        "starts_at",
        "start_at",
        "from",
        "disabled_from",
        "from_at",
    )
    ends_at, ends_key = _extract_maintenance_datetime(
        payload,
        "ends_at",
        "end_at",
        "to",
        "disabled_to",
        "to_at",
    )

    has_schedule_start = starts_key is not None
    has_schedule_end = ends_key is not None
    clear_schedule = _parse_maintenance_bool(
        payload.get("clear_schedule"),
        default=False,
    )

    if has_schedule_start != has_schedule_end:
        raise DRFValidationError(
            {
                "schedule": (
                    "Both starts_at and ends_at are required together."
                )
            }
        )

    if starts_at and ends_at and starts_at >= ends_at:
        raise DRFValidationError(
            {"schedule": "starts_at must be earlier than ends_at."}
        )

    message = payload.get("message") or current_state["message"] or DEFAULT_MAINTENANCE_MESSAGE
    updated_by = (
        getattr(request.user, "full_name", None)
        or getattr(request.user, "username", None)
        or "1C API"
    )
    source = "1c_api" if request.auth == "1C_API_KEY" else "admin_portal"

    state = set_maintenance_state(
        enabled=enabled,
        message=message,
        updated_by=updated_by,
        starts_at=starts_at.isoformat() if has_schedule_start and starts_at else None,
        ends_at=ends_at.isoformat() if has_schedule_end and ends_at else None,
        clear_schedule=clear_schedule,
        source=source,
    )

    return Response({"status": "success", "data": state})



@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([IsAdminJWT])
def list_user_api_keys(request, user_id):
    start_time = time.time()
    admin_name = request.user.username


    try:

        keys = UserApiKey.objects.filter(user_id=user_id).order_by("-created_at")

        duration = time.time() - start_time
        logger.info(f"ADMIN {admin_name} viewed API keys for user_id {user_id}", extra={
            'tags': {
                'action': 'list_api_keys',
                'admin': admin_name,
                'count': keys.count(),
                'duration_sec': round(duration, 3)
            }
        })


        return Response({
            "keys": [
                {
                    "id": k.id,
                    "name": k.name,
                    "key" : k.api_key,
                    "is_active": k.is_active,
                    "expire_date": k.expire_date.date().isoformat(),
                }
                for k in keys
            ]
        })
    
    except Exception as e:
        logger.error(f"Error listing API keys for user_id {user_id}: {str(e)}", exc_info=True)
        return Response({"detail": "Internal server error"}, status=500)





@extend_schema(exclude=True)
@api_view(["POST"])
@permission_classes([IsAdminJWT])
def deactivate_api_key(request, key_id):

    start_time = time.time()
    admin_name = request.user.username

    # try:
    #     key = UserApiKey.objects.get(id=key_id)
    # except UserApiKey.DoesNotExist:
    #     return Response(
    #         {"detail": "API key not found"},
    #         status=status.HTTP_404_NOT_FOUND,
    #     )

    # if not key.is_active:
    #     return Response(
    #         {"detail": "API key already inactive"},
    #         status=status.HTTP_400_BAD_REQUEST,
    #     )

    # key.is_active = False
    # key.save(update_fields=["is_active"])

    # return Response(
    #     {"detail": "API key deactivated"},
    #     status=status.HTTP_200_OK,
    # )

    try:
        key = UserApiKey.objects.get(id=key_id)
        
        if not _can_manage_scoped_user(request.user, key.user):
            return Response({"detail": "Доступ заборонено"}, status=403)

        if not key.is_active:
            return Response({"detail": "API key already inactive"}, status=400)

        key.is_active = False
        key.save(update_fields=["is_active"])

        duration = time.time() - start_time
        logger.info(f"ADMIN {admin_name} deactivated API key ID {key_id} (Dealer: {key.user.username})", extra={
            'tags': {
                'action': 'deactivate_api_key',
                'admin': admin_name,
                'target_dealer': key.user.username,
                'duration_sec': round(duration, 3)
            }
        })

        return Response({"detail": "API key deactivated"}, status=200)

    except UserApiKey.DoesNotExist:
        return Response({"detail": "API key not found"}, status=404)
    except Exception as e:
        logger.error(f"Error deactivating API key {key_id}: {str(e)}", exc_info=True)
        return Response({"detail": "Internal server error"}, status=500)
    


def get_contractor_guid_from_db(user):
    """
    Повертає GUID контрагента з бази по користувачу.
    """
    if not user.user_id_1C:
        return None

    # Припустимо, у тебе є функція для конвертації binary → GUID 1С
    return bin_to_guid_1c(user.user_id_1C)


# views.py
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def save_dealer_address_coords(request):
    """
    Приймає дані адреси від фронтенду і повертає їх у форматі для 1С.
    """
    start_time = time.time()
    user = request.user
    data = request.data

    # Замість data.get("contractorGuid")
    contractor_guid = get_contractor_guid_from_db(user)

    logger.info(f"User {user.username} is saving address coordinates", extra={
        'tags': {
            'action': 'save_address_coords',
            'user': user.username,
            'contractor': contractor_guid
        }
    })

    required_fields = ["house", "latitude", "longitude"]
    for f in required_fields:
        if f not in data or data[f] in [None, ""]:
            logger.warning(f"Address validation failed: missing field '{f}' for user {user.username}")
            return Response({"error": f"Поле {f} обов'язкове"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        # Переформатуємо координати
        coordinates = {
            "latitude": data["latitude"],
            "longitude": data["longitude"]
        }

        # Формуємо об'єкт для відправки в 1С
        address_for_1c = {
            "contractorGuid": contractor_guid,
            "addressKindGUID": data.get("addressKindGUID") or None,
            "region": data.get("region", ""),
            "district": data.get("district", ""),
            "city": data.get("city", ""),
            "street": data.get("street", ""),
            "house": data.get("house", ""),
            "apartment": data.get("apartment", ""),
            "entrance": data.get("entrance", ""),
            "floor": data.get("floor", ""),
            "note": data.get("note", ""),
            "coordinates": coordinates
        }

        # Тут зазвичай йде відправка в 1С (send_to_1c)
        # Якщо ви підключите send_to_1c, не забудьте залогувати її результат
        
        duration = time.time() - start_time
        logger.info(f"Address for 1C prepared successfully", extra={
            'tags': {
                'action': 'save_address_coords',
                'contractor': contractor_guid,
                'city': data.get("city", "unknown"),
                'duration_sec': round(duration, 3)
            }
        })

        return Response({"success": True, "address": address_for_1c})

    except Exception as e:
        logger.error(f"Error preparing address for 1C: {str(e)}", exc_info=True, extra={
            'tags': {'action': 'save_address_coords', 'user': user.username}
        })
        return Response({"error": "Внутрішня помилка при обробці адреси"}, status=500)



class CreateInvitationView(APIView):
    """
    View для створення запрошення користувача з 1С.
    Логіка підтримує вхідні дані ролі у будь-якому регістрі (Customer -> customer).
    """
    # authentication_classes = [OneCApiKeyAuthentication]
    permission_classes = [IsAuthenticatedOr1CApiKey]


    @transaction.atomic
    def post(self, request):
        start_time = time.time()
        requester_role = str(getattr(request.user, "role", "") or "").strip().lower()
        is_1c_request = request.auth == "1C_API_KEY"

        if not is_1c_request and requester_role not in {"admin", *BRANCH_LEADERSHIP_ROLES}:
            return Response({"detail": "Доступ заборонено"}, status=status.HTTP_403_FORBIDDEN)

        serializer = CreateInvitationSerializer(data=request.data)
        if not serializer.is_valid():

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        now = timezone.now()

        raw_role = data.get("role", "customer")
        normalized_role = raw_role.lower()
        selected_branch = None

        if not is_1c_request and requester_role in BRANCH_LEADERSHIP_ROLES:
            allowed_roles = {
                "branch_manager": {"manager"},
                "branches_director": {"manager", "branch_manager"},
            }[requester_role]
            if normalized_role not in allowed_roles:
                return Response(
                    {"detail": "Цю роль керівник створювати не може"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if requester_role == "branch_manager":
                if not request.user.branch_id:
                    return Response({"detail": "Для керівника не призначено філію"}, status=400)
                selected_branch = request.user.branch
            else:
                selected_branch = Branch.objects.filter(
                    id=data.get("branchId"),
                    is_active=True,
                ).first()
                if not selected_branch:
                    return Response({"detail": "Оберіть активну філію"}, status=400)
        elif data.get("branchId"):
            selected_branch = Branch.objects.filter(
                id=data.get("branchId"),
                is_active=True,
            ).first()
            if not selected_branch:
                return Response({"detail": "Оберіть активну філію"}, status=400)

        # BOT_USERNAME = "test_test343bot"

        try:

            try:
                user_guid_binary = guid_to_1c_bin(data["userGuid"])
            except Exception as e:
                return Response({"error": f"Помилка конвертації GUID: {str(e)}"}, status=400)


            if data["expireDate"] < now:
                return Response({"error": "ExpireDate не може бути в минулому"}, status=400)

   
            user = CustomUser.objects.filter(user_id_1C=user_guid_binary).first()
            last_invite = Invitation.objects.filter(user_id_1C=user_guid_binary).order_by('-created_at').first()
            # tg_link = f"https://t.me/{BOT_USERNAME}?start={user.user_id_1C}"


            if user:

                if (
                    requester_role == "branch_manager"
                    and user.branch_id
                    and user.branch_id != request.user.branch_id
                ):
                    return Response({"detail": "Користувач належить іншій філії"}, status=403)

                if user.is_active:
                    logger.info(f"Invite failed: User {user.username} already active", extra={
                        'tags': {'action': 'create_invite', 'status': 'already_active', 'user': user.username}
                    })
                    return Response(
                        {"error": "Користувач з таким GUID вже активований та існує в системі"},
                        status=status.HTTP_400_BAD_REQUEST
                    )


                if last_invite and not last_invite.used:
                    expiration_threshold = last_invite.created_at + timedelta(hours=24)
                    
                    if now < expiration_threshold:
                        # Встановлюємо київську часову зону
                        kyiv_tz = pytz.timezone('Europe/Kyiv')
                        
                        # Конвертуємо час у київський та форматуємо в рядок "HH:MM DD.MM.YYYY"
                        created_at_kyiv = last_invite.created_at.astimezone(kyiv_tz).strftime("%H:%M %d.%m.%Y")
                        can_refresh_at_kyiv = expiration_threshold.astimezone(kyiv_tz).strftime("%H:%M %d.%m.%Y")

                        logger.info(f"Invite throttle: Active invite exists for {user.username}")

                        return Response({
                            # "message": "active_invite_exists",
                            "info": "Діюче запрошення знайдено. Нове можна створити через 24 години після попереднього.",
                            "username": user.username,
                            "inviteLink": f"https://portal.vstg.com.ua/invite/{last_invite.code}",
                            "code": last_invite.code,
                            "created_at": created_at_kyiv,      # Поверне напр. "09:42 02.02.2026"
                            "can_refresh_at": can_refresh_at_kyiv # Поверне напр. "09:42 03.02.2026"
                        }, status=status.HTTP_400_BAD_REQUEST)

                # Оновлюємо дані існуючого, але неактивного юзера
                user.username = data["username"]
                user.email = data.get("email")
                user.full_name = data.get("fullName")
                user.phone_number = data.get("phoneNumber")
                user.expire_date = data["expireDate"]
                user.role = normalized_role  # Зберігаємо завжди малими
                if selected_branch or normalized_role in {"manager", "region_manager"}:
                    user.branch = selected_branch
                    user.is_branch = bool(selected_branch and normalized_role in {"manager", "region_manager", "branch_manager"})
                user.load_all_contractor_addresses = False
                user.save()
            else:
                # --- Створення нового користувача ---
                user = CustomUser.objects.create(
                    username=data["username"],
                    password=make_password(str(uuid.uuid4())),
                    email=data.get("email"),
                    full_name=data.get("fullName"),
                    phone_number=data.get("phoneNumber"),
                    expire_date=data["expireDate"],
                    role=normalized_role, 
                    user_id_1C=user_guid_binary,
                    branch=selected_branch,
                    is_branch=bool(selected_branch and normalized_role in {"manager", "region_manager", "branch_manager"}),
                    is_active=False,
                    email_confirmed=False,
                    permit_finance_info=True,
                    load_all_contractor_addresses=False,
                    date_joined=now,
                )

            # --- Генерація інвайту ---
            invite_code = str(uuid.uuid4())
            
            # Позначаємо всі старі невикористані інвайту як замінені
            Invitation.objects.filter(user_id_1C=user_guid_binary, used=False).update(used=True)

            Invitation.objects.create(
                code=invite_code,
                user_id_1C=user_guid_binary,
                used=False,
                created_at=now
            )

            duration = time.time() - start_time
            logger.info(f"Invitation created for {user.username}", extra={
                'tags': {
                    'action': 'create_invite',
                    'role': normalized_role,
                    'duration_sec': round(duration, 3)
                }
            })

            return Response({
                "message": "success",
                "inviteLink": f"https://portal.vstg.com.ua/invite/{invite_code}",
                "code": invite_code
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            logger.error(f"Critical error in CreateInvitationView: {str(e)}", exc_info=True)
            return Response(
                {"error": f"Внутрішня помилка сервера: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )





class CreateAdminDirectView(APIView):
    """
    Точка для ПРЯМОГО створення адміністратора.
    Користувач створюється відразу АКТИВНИМ.
    Повертає логін та тимчасовий пароль.
    """
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]

    @transaction.atomic
    def post(self, request):

        start_time = time.time()
        admin_creator = request.user.username
        username = request.data.get("username")
        full_name = request.data.get("fullName")
        email = request.data.get("email")
        expire_date = request.data.get("expireDate") or (timezone.now() + timedelta(days=3650))

        if not username:
            return Response({"error": "Логін обов'язковий"}, status=status.HTTP_400_BAD_REQUEST)

        if CustomUser.objects.filter(username=username).exists():
            return Response({"error": "Користувач з таким логіном вже існує"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Генеруємо читабельний тимчасовий пароль (8 символів)
            temp_password = str(uuid.uuid4())[:8]
            now = timezone.now()
            
            # Створюємо активного користувача
            user = CustomUser.objects.create(
                username=username,
                password=make_password(temp_password),
                email=email,
                full_name=full_name,
                role="admin",
                is_active=True,   # 🔥 Відразу активний
                is_staff=True,    # Доступ до адмінки Django
                is_superuser=False,
                expire_date=expire_date,
                date_joined=now,
                user_id_1C=None,   # Для адміна не потрібно
                email_confirmed=True # Позначаємо як підтверджений
            )

            duration = time.time() - start_time
            logger.info(f"ADMIN {admin_creator} created NEW ADMIN: {username}", extra={
                'tags': {'action': 'create_admin_direct', 'creator': admin_creator, 'new_admin': username}
            })

            return Response({
                "message": "success",
                "username": username,
                "temporaryPassword": temp_password,
                "info": "Користувач створений та активований."
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            logger.error(f"Failed to create admin {username}: {str(e)}", exc_info=True)
            return Response({"error": f"Помилка сервера: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        



# from rest_framework.views import APIView
# from rest_framework.response import Response

# class TGLinkView(APIView):
#     def get(self, request):
#         # Формуємо посилання з вашим GUID
#         user = CustomUser.objects.get(username=request.data["username"])
#         role = user.role
#         update_last_login(None, user)

#         # Отримання GUID
#         user_guid_1c = bin_to_guid_1c(user.user_id_1C)

#         # Формуємо посилання для Telegram
#         bot_username = "test_test343bot"
#         tg_qr_link = f"https://t.me/{bot_username}?start={user_guid_1c}"

#         return Response({
#             "token": "ваш_auth_token",
#             "username": user.username,
#             "role": role,
#             "tg_link": tg_qr_link,      
#             "guid": user_guid_1c        
#         }, status=status.HTTP_200_OK)







import base64
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt


@csrf_exempt
def get_active_users_1c(request):

    start_time = time.time()

    if request.method == "GET":
        try:
            with connection.cursor() as cursor:

                cursor.execute("EXEC [dbo].[GetActiveUsers1С]")
                
       
                columns = [col[0] for col in cursor.description]
                results = []
                
                for row in cursor.fetchall():
                    row_dict = dict(zip(columns, row))
                    
     
                    binary_link = row_dict.get("Link")
                    if isinstance(binary_link, bytes):


                        row_dict["Link"] = bin_to_guid_1c(binary_link)
                    
                    results.append(row_dict)

            duration = time.time() - start_time
            logger.info(f"GetActiveUsers1С executed", extra={
                'tags': {'action': 'sql_get_active_users', 'count': len(results), 'duration_sec': round(duration, 3)}
            })

            return JsonResponse({"users": results}, safe=False)

        except Exception as e:
            logger.error(f"SQL Error in get_active_users_1c: {str(e)}", exc_info=True)
            return JsonResponse({"error": f"SQL Error: {str(e)}"}, status=500)

    return JsonResponse({"error": "GET method required"}, status=405)






@api_view(["GET"])
@permission_classes([IsAuthenticated]) # Тільки для зареєстрованих юзерів
def get_telegram_link(request):

    start_time = time.time()
    user = request.user

    # logger.debug(f"User {user.username} requested Telegram bot link", extra={
    #     'tags': {'action': 'get_tg_link_request', 'user': user.username}
    # })
    
    # Перевіряємо, чи є у користувача ID з 1С (або інше поле, яке ви використовуєте)
    if not user.user_id_1C:
        logger.warning(f"Telegram link generation failed: User {user.username} has no 1C ID", extra={
            'tags': {'action': 'get_tg_link', 'status': 'failed', 'reason': 'no_1c_id'}
        })
        return Response(
            {"error": "User 1C ID not found"}, 
            status=400
        )
    
    try:

        # Генеруємо GUID (використовуємо вашу існуючу функцію)
        user_guid_str = bin_to_guid_1c(user.user_id_1C)
        bot_username = settings.TELEGRAM_BOT_USERNAME
        
        tg_link = f"https://t.me/{bot_username}?start={user_guid_str}"

        duration = time.time() - start_time
        
        # 4. Фінальний лог успіху
        logger.info(f"Telegram link generated successfully for {user.username}", extra={
            'tags': {
                'action': 'get_tg_link',
                'status': 'success',
                'user': user.username,
                'duration_sec': round(duration, 4)
            }
        })
        
        return Response({
            "tg_link": tg_link,
            "bot_username": bot_username
        })
    
    except Exception as e:
        logger.error(f"Critical error generating Telegram link for {user.username}: {str(e)}", exc_info=True, extra={
            'tags': {'action': 'get_tg_link', 'status': 'error'}
        })
        return Response({"error": "Internal server error"}, status=500)
