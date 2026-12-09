CREATE OR ALTER PROCEDURE dbo.GetAdditionalOrderDetailsForPortal
    @ReclamationGUID binary(16)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT P.Ссылка AS ReclamationGUID, P.Номер AS DocumentNumber,
           P.Дата AS DocumentDate, P.Контрагент AS ContractorGUID,
           P.Ответственный AS ManagerGUID, P.НомерЗаказа AS OrderNumber,
           P.ДополнительнаяИнформация AS AdditionalInformation,
           P.Комментарий AS DocumentComment,
        AddressProperty.OrderDeliveryAddress,
           R.НомерСтроки AS LineNumber, R.Номенклатура AS NomenclatureGUID,
           N.Наименование AS NomenclatureName, R.Количество AS Quantity
    FROM [oknastyle_biV2].dbo.[Документы.БВ_Претензия] P
    LEFT JOIN [oknastyle_biV2].dbo.[Документы.БВ_Претензия.РекламационныеРаботы] R ON R.Ссылка=P.Ссылка
    LEFT JOIN [oknastyle_biV2].dbo.[Справочники.Номенклатура] N ON N.Ссылка=R.Номенклатура
    OUTER APPLY (
        SELECT TOP (1) V.Значение_S AS OrderDeliveryAddress
        FROM [oknastyle_biV2].dbo.[РегистрыСведений.ЗначенияСвойствОбъектов] V
        JOIN [oknastyle_biV2].dbo.[ПланыВидовХарактеристик.СвойстваОбъектов] S ON S.Ссылка=V.Свойство
        WHERE V.Объект=P.Ссылка
          AND S.Наименование IN (N'Адрес доставки претензии', N'Адрес доставки претензия', N'Адрес доставки')
          AND NULLIF(LTRIM(RTRIM(V.Значение_S)), N'') IS NOT NULL
        ORDER BY CASE WHEN S.Наименование IN (N'Адрес доставки претензии', N'Адрес доставки претензия') THEN 0 ELSE 1 END
    ) AddressProperty
    WHERE P.Ссылка=@ReclamationGUID AND P.Дозаказ=0x01 AND P.ПометкаУдаления=0x00
    ORDER BY R.НомерСтроки;
END
