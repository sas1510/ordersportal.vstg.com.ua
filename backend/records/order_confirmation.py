import logging

from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.response import Response

from backend.utils.GuidToBin1C import guid_to_1c_bin

logger = logging.getLogger(__name__)


def check_order_confirmation(order_id):
    """Return an error response when the current 1C order status blocks confirmation."""
    try:
        order_bin = guid_to_1c_bin(str(order_id))
    except ValueError:
        return Response({"success": False, "error": "Некоректний ідентифікатор замовлення."},
                        status=status.HTTP_400_BAD_REQUEST)

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT OS.Наименование, ZP.Номер
                FROM [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] ZP
                LEFT JOIN [oknastyle_biV2].[dbo].[Справочники.БВ_СостоянияЗаказов] OS
                    ON OS.Ссылка = ZP.БВ_СостояниеЗаказа
                WHERE ZP.Ссылка = %s
                """,
                [order_bin],
            )
            row = cursor.fetchone()
    except DatabaseError:
        logger.exception("Could not verify confirmation status for order %s", order_id)
        return Response({"success": False, "error": "Не вдалося перевірити статус замовлення в 1С."},
                        status=status.HTTP_502_BAD_GATEWAY)

    if row is None:
        return Response({"success": False, "error": "Замовлення не знайдено."},
                        status=status.HTTP_404_NOT_FOUND)

    if (row[1] or "").strip().startswith("34-"):
        return Response(
            {"success": False, "error": "Замовлення з номером 34- підтвердити неможливо."},
            status=status.HTTP_409_CONFLICT,
        )

    order_status = (row[0] or "").strip()
    normalized_status = "".join(order_status.casefold().split()).replace("–", "-").replace("—", "-")
    if normalized_status in {"автоотказ-неоплачено", "отказ"}:
        return Response(
            {
                "success": False,
                "error": "Статус замовлення змінено. Оновіть сторінку. Замовлення зі статусом відмови підтвердити неможливо.",
            },
            status=status.HTTP_409_CONFLICT,
        )
    return None
