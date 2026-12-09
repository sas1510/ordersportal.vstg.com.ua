import json

from django.db import connection
from backend.utils.GuidToBin1C import guid_to_1c_bin


def order_row_key(row):
    value = row.get("OrderID_GUID") or row.get("OrderID")
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    try:
        return guid_to_1c_bin(str(value)) if value else None
    except (ValueError, TypeError, AttributeError):
        return None


def mark_posted_orders(rows):
    """Check current 1C posting by GUID, never by display status or number."""
    identities = sorted({value for row in rows if (value := order_row_key(row))})
    posted = posted_order_quantities(identities, include_details=True)
    for row in rows:
        order_id = order_row_key(row)
        row['_posted_order'] = order_id in posted
        quantity, details = posted.get(order_id, (0, []))
        row['AdditionalItemsQuantity'] = quantity
        row['AdditionalItemsDetails'] = details
    return enrich_calculation_dealer_numbers(rows)


def posted_order_quantities(identities, *, include_details=False):
    posted = {}
    with connection.cursor() as cursor:
        for offset in range(0, len(identities), 500):
            batch = identities[offset:offset + 500]
            placeholders = ",".join("%s" for _ in batch)
            cursor.execute("""
                SET NOCOUNT ON;
                SELECT O.Ссылка INTO #PostedOrders
                FROM [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя] O
                WHERE O.Проведен = 0x01 AND O.ПометкаУдаления = 0x00
                  AND O.Ссылка IN (""" + placeholders + """);
                CREATE UNIQUE CLUSTERED INDEX IX_PostedOrders ON #PostedOrders (Ссылка);

                SELECT DISTINCT S.Ссылка, S.НомерКонструкции, S.Номенклатура,
                                S.ИдентификаторДетали, M.Код AS MaterialCode, M.Наименование AS MaterialName
                INTO #AdditionalSpecifications
                FROM #PostedOrders O
                JOIN [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя.Товары] T
                  ON T.Ссылка = O.Ссылка
                JOIN [oknastyle_biV2].[dbo].[Справочники.Номенклатура] N
                  ON N.Ссылка = T.Номенклатура AND CHARINDEX(N'Допы (ВС)', N.Наименование) > 0
                JOIN [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя.БВ_Спецификация] S
                  ON S.Ссылка = T.Ссылка AND S.НомерКонструкции = T.НомерСтроки
                JOIN [oknastyle_biV2].[dbo].[Справочники.Номенклатура] M
                  ON M.Ссылка = S.Номенклатура
                JOIN [oknastyle_biV2].[dbo].[Справочники.БВ_ВидыНоменклатуры] V
                  ON V.Ссылка = M.БВ_ВидНоменклатуры
                 AND V.Код IN ('000000028', '000000033', '000000098')
                OPTION (RECOMPILE);
                CREATE CLUSTERED INDEX IX_AdditionalSpecifications
                  ON #AdditionalSpecifications (Ссылка, НомерКонструкции, Номенклатура);

                SELECT DISTINCT R.Ссылка, R.КлючЗаписи, S.MaterialCode, S.MaterialName, R.Длина
                INTO #AdditionalCutDetails
                    FROM #AdditionalSpecifications S
                    INNER LOOP JOIN [oknastyle_biV2].[dbo].[Документы.ЗаказПокупателя.БВ_Раскрой] R
                      ON R.Ссылка = S.Ссылка AND R.НомерКонструкции = S.НомерКонструкции
                     AND R.Номенклатура = S.Номенклатура
                     AND (S.ИдентификаторДетали = N''
                          OR S.ИдентификаторДетали = R.ИдентификаторДетали)
                OPTION (RECOMPILE);
                CREATE CLUSTERED INDEX IX_AdditionalCutDetails ON #AdditionalCutDetails (Ссылка);

                ;WITH CutCounts AS (
                    SELECT Ссылка, COUNT(*) AS Quantity
                    FROM #AdditionalCutDetails
                    group by Ссылка
                )
                SELECT O.Ссылка, C.Quantity, (
                    SELECT D.MaterialCode AS code, D.MaterialName AS name,
                           D.Длина AS length, COUNT(*) AS quantity
                    FROM #AdditionalCutDetails D WHERE D.Ссылка = O.Ссылка AND %s = 1
                    group by D.MaterialCode, D.MaterialName, D.Длина
                    ORDER BY D.MaterialName, D.Длина
                    FOR JSON PATH
                )
                FROM #PostedOrders O
                LEFT JOIN CutCounts C ON C.Ссылка = O.Ссылка
                OPTION (RECOMPILE);

                DROP TABLE #AdditionalCutDetails, #AdditionalSpecifications, #PostedOrders;
                SET NOCOUNT OFF;
                """, [*batch, include_details])
            for guid, quantity, details in cursor.fetchall():
                count = float(quantity or 0)
                posted[bytes(guid)] = (count, json.loads(details or "[]")) if include_details else count
    return posted


def enrich_calculation_dealer_numbers(rows):
    def key(row):
        value = row.get("CalcID_GUID")
        try:
            return guid_to_1c_bin(str(value)) if value else None
        except (ValueError, TypeError, AttributeError):
            return None
    identities = sorted({value for row in rows if not str(row.get("CalcDealerNumber") or "").strip() and (value := order_row_key(row))})
    numbers = {}
    with connection.cursor() as cursor:
        for offset in range(0, len(identities), 500):
            batch = identities[offset:offset + 500]
            cursor.execute("SELECT _IDRRef, _Fld44858 FROM [WST\WST].[oknastyle].[dbo].[_Document44856] WHERE _IDRRef IN (" + ",".join(["%s"] * len(batch)) + ")", batch)
            numbers.update((bytes(row[0]), str(row[1] or "").strip()) for row in cursor.fetchall())
    for row in rows:
        if not str(row.get("CalcDealerNumber") or "").strip():
            row["CalcDealerNumber"] = numbers.get(key(row), "")
    return rows
