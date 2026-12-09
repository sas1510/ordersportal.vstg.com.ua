import AdditionalItemsMetric, { CopyOrderAmount, CopyOrderNumber } from "./AdditionalItemsMetric";
import React, { useState, useCallback, useMemo, useEffect } from "react";

import ConfirmModal from "./ConfirmModal";
import OrderFilesModal from "./OrderFilesModal";
import OrderDetailsDesktop from "./OrderDetailsDesktop";
import OrderDeliveryAddress from "./OrderDeliveryAddress";
import { formatMoney, formatMoney2 } from "../../utils/formatMoney";
import CommentsModal from "./CommentsModal";
import { CalculationMenu } from "./CalculationMenu";
import AddClaimModal from "../Reclamations/AddClaimModal";
import AddReorderModal from "../AdditionalOrder/AddReorderModal";
import axiosInstance from "../../api/axios";
import OrderDetailsMobile from "./OrderDetailsMobile";
import { formatDateHumanShorter, formatDateHumanShorter_full } from "../../utils/formatters";
import PaymentModal from "./PaymentModal";

import { useNotification } from "../../hooks/useNotification";
import { useAuthGetRole } from "../../hooks/useAuthGetRole";
import { hasFinanceAccess } from "../../utils/financeAccess";

import { useTranslation } from "react-i18next";


export default React.memo(function OrderItemSummaryMobile({
  compact = false,
  order,
  siblingOrders = [],
  contractorGuid,
  calculationDate,
  calculationConstructionsCount,
  totalOrderConstructions,
  isExpanded: externalExpanded,
  onToggle,
  onRefresh,
  onOrderPaymentSuccess,
  onOrderConfirmationSuccess,
}) {
  const { t, i18n } = useTranslation();
  const { addNotification } = useNotification();
  const [isExpanded, setIsExpanded] = useState(false);
  const [isClaimModalOpen, setIsClaimModalOpen] = useState(false);
  const [isReorderModalOpen, setIsReorderModalOpen] = useState(false);
  const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);
  const [isConstructionWarningModalOpen, setIsConstructionWarningModalOpen] = useState(false);
  const locale = i18n.language;


  const [isFilesModalOpen, setIsFilesModalOpen] = useState(false);
  const [autoOpenOrderPdf, setAutoOpenOrderPdf] = useState(false);
  const [pdfOrder, setPdfOrder] = useState(order);

  const [isPaymentOpen, setIsPaymentOpen] = useState(false);

    const windowsIcon = "/assets/icons/WindowsIconCalc.png";
    const listCalcIcon = "/assets/icons/ListCalcIcon.png";
    const moneyCalcIcon = "/assets/icons/MoneyCalcIcon.png";
    const historyOfMessage = "/assets/icons/HistoryOfMessageIcon.png";
    const fileIcon = "/assets/icons/FileIcon.png";
    const recipientIcon = "/assets/icons/RecipientIcon.png";

    const moneyGreen = "/assets/icons/MoneyGreen.png";
    const moneyRed = "/assets/icons/MoneyRed.png";
    const speedIcon = "/assets/icons/SpeedIcon.png";
    const openDetails = "/assets/icons/OpenDetailsOrdersIcon.png";


  // ------------------------------------
  const [claimOrderNumber, setClaimOrderNumber] = useState("");
  const { isAdmin, isBackoffice, isManager, isReadOnly, canManageAfterSales } = useAuthGetRole();
  const canViewFinance = hasFinanceAccess();

  const canPayOrder = !isReadOnly && (!isBackoffice || isManager || isAdmin);

  const orderNumber = String(order?.number || "").trim();
  const isSketchOrder = orderNumber.startsWith("34-");
  const canConfirmOrder = !isSketchOrder && !isReadOnly && (!isBackoffice || isManager || isAdmin);
  const opensPdfFromNumber = Boolean(orderNumber);
  const isSketchConfirmed = order?.status === "Ескіз підтверджено";

  const toggleExpand = useCallback(() => {
    if (isSketchOrder) return;

    if (onToggle) {
      onToggle(order.idGuid || order.number);
      return;
    }

    setIsExpanded((prev) => !prev);
  }, [isSketchOrder, onToggle, order.idGuid, order.number]);


  const dateDiffStatus = useMemo(() => {

    if (!order.date || !calculationDate) return null;

    const d1 = new Date(calculationDate);
    const d2 = new Date(order.date);


    const diffInDays = (d2 - d1) / (1000 * 60 * 60 * 24);

    return diffInDays <= 1;
  }, [order.date, calculationDate]);

  const getButtonState = useCallback((status) => {

    const state = {
      confirm: false,
      pay: false,
      reorder: false,
      claim: false,
    };

  
    
    const statusConfig = {
      Новий: { confirm: true, pay: true,  reorder: true },
      "У виробництві" : {pay: true,  reorder: true},
      "Очікуємо підтвердження": { confirm: true, pay: true },
      Підтверджений: { pay: true, reorder: true },
      "Очікуємо оплату": { pay: true, reorder: true },
      Оплачено: { pay: true, reorder: true },
      Готовий: { pay: true, reorder: true },
      Відвантажений: { pay: true, reorder: true, claim: true },
    };

   
    if (statusConfig[status]) {
      Object.assign(state, statusConfig[status]);
    }

    return state;
  }, []);

  useEffect(() => {
    if (typeof externalExpanded === "boolean") {
      setIsExpanded(externalExpanded);
    }
  }, [externalExpanded]);

  const translatedStatus = useMemo(() => {
  const statusMap = {
    "Новий": t("order_status.new"),
    "Замірник": "Замірник",
    "В обробці": t("order_status.processing"),
    "Очікуємо підтвердження": t("order_status.waiting_confirmation"),
    "Очікуємо оплату": t("order_status.waiting_payment"),
    "Підтверджений": t("order_status.confirmed"),
    "Оплачено": t("order_status.paid"),
    "У виробництві": t("order_status.production"),
    "Готовий": t("order_status.ready"),
    "Відвантажений": t("order_status.shipped"),
    "Відмова": t("order_status.rejected"),
  };

  return statusMap[order.status] || order.status;
}, [order.status, t]);


  const debtAmount = useMemo(() => {
    const paid = order.paid ?? 0;
    const debt = parseFloat(order.amount) - parseFloat(paid);
    return Math.max(0, Math.round(debt * 100) / 100);
  }, [order.amount, order.paid]);


  const debtColorClass = Number(order?.paid || order.paid || 0) > 0 ? "text-WS---Orange" : "text-WS---DarkRed";

  const buttonState = useMemo(() => {
    const state = getButtonState(order?.status);

    if (debtAmount <= 0) {
      state.pay = false;
    }

    // Для замовлень 34-* залишаємо тільки підтвердження ескізу.
    if (isSketchOrder) {
      return {
        confirm: !isSketchConfirmed,
        pay: false,
        reorder: false,
        claim: false,
      };
    }

    return state;
  }, [
    order?.status,
    debtAmount,
    getButtonState,
    isSketchOrder,
    isSketchConfirmed,
  ]);


  const hasActionButtons = (!isSketchOrder && canManageAfterSales && (buttonState.reorder || buttonState.claim)) || !isReadOnly && (isSketchOrder
    ? canConfirmOrder && buttonState.confirm
    : (canConfirmOrder && buttonState.confirm) || (canPayOrder && canViewFinance && buttonState.pay) || buttonState.reorder || buttonState.claim);

  const getStatusClass = useCallback((status) => {
      switch (status) {
        case "Замірник":
            return "order-status--measurement";
      case "Новий":
  
  
          return "text-WS---DarkBlue";
          
        case "Очікуємо підтвердження":
          return "text-WS---Orange";
        case "Очікуємо оплату":
          return "text-WS---DarkRed";
  
        case "Підтверджений":
          return "text-WS---DarkGrey";
  
        case "У виробництві":
          return "text-WS---DarkBlueProfile"
        case "В обробці":
  
  
        case "Відмова":
          return "text-WS---MiddleGrey";
  
        case "Готовий":
          return "text-WS---DarkGreen";
        case "Відвантажений":
          return "text-WS---DarkPurple";
  
        default:
          return "text-WS---MiddleGrey ";
      }
    }, []);

  const openPaymentModal = useCallback((e) => {
    e.stopPropagation();
    setIsPaymentOpen(true);
  }, []);

  const handlePaymentConfirm = async (contractID, amount) => {
    console.log("ОПЛАТА:", {
      contractID,
      amount,
      orderID: order.idGuid,
    });

    try {
      const response = await axiosInstance.post("/payments/make_payment_from_advance/", {
        contract: contractID,
        contractor_guid: contractorGuid,
        order_id: order.idGuid,
        amount: Number(amount),
      });
      if (response?.data?.success !== true) {
        throw new Error("Payment was not confirmed by 1C");
      }

      onOrderPaymentSuccess?.({
        orderIdGuid: order?.idGuid,
        amount: Number(amount),
        paidAfter: Math.min(
          Number(order?.amount || 0),
          Number(order?.paid || 0) + Number(amount),
        ),
        debtAfter: Math.max(0, Number(order?.amount || 0) - Number(order?.paid || 0) - Number(amount)),
        contractId: contractID,
        contractorGuid,
        balanceAfter: response.data?.available_balance_after,
      });
      setIsPaymentOpen(false);
      addNotification(
        t("order_mobile.notifications.payment_success"),
        "success",
      );
    } catch (error) {
      console.error(error);
      addNotification(
        error.response?.data?.error || t("errors.paymentError"),
        "error",
      );
    }
  };


  const openClaimModal = useCallback(() => {
    setClaimOrderNumber(order.number);
    setIsClaimModalOpen(true);
  }, [order.number]);

  const openReorderModal = useCallback(() => {
    setIsReorderModalOpen(true);
  }, []);

  const openConfirmModal = useCallback(
    (e) => {
      e.stopPropagation();

      // Для 34-* одразу відкриваємо підтвердження ескізу.
      if (isSketchOrder) {
        setIsConfirmModalOpen(true);
        return;
      }

      const calculationCount = Number(calculationConstructionsCount);
      const ordersTotal = Number(totalOrderConstructions);
      const hasComparableCounts =
        Number.isFinite(calculationCount) &&
        Number.isFinite(ordersTotal) &&
        calculationCount > 0;

      if (hasComparableCounts && ordersTotal !== calculationCount) {
        setIsConstructionWarningModalOpen(true);
        return;
      }

      setIsConfirmModalOpen(true);
    },
    [
      isSketchOrder,
      calculationConstructionsCount,
      totalOrderConstructions,
    ],
  );

  const handleConstructionWarningConfirm = useCallback(() => {
    setIsConstructionWarningModalOpen(false);
    setIsConfirmModalOpen(true);
  }, []);

  
  const openFilesModal = useCallback((e) => {
    e.stopPropagation();
    setAutoOpenOrderPdf(false);
    setIsFilesModalOpen(true);
  }, []);

  const openOrderPdf = useCallback((event) => {
    event.stopPropagation();
    if (!opensPdfFromNumber) return;
    setPdfOrder(order);
    setAutoOpenOrderPdf(true);
    setIsFilesModalOpen(true);
  }, [opensPdfFromNumber, order]);

  const handleReorderSave = useCallback(async (formData) => {
    try {
      const response = await axiosInstance.post(
        "/additional_orders/save_additional_order/",
        formData,
      );
      const result = Array.isArray(response.data) ? response.data[0] : response.data;

      if (result?.success !== true && response.status !== 201) {
        throw new Error(result?.message || t("errors.unknownError"));
      }

      setIsReorderModalOpen(false);
      addNotification(t("reorder_modal.success_create"), "success");
    } catch (error) {
      addNotification(
        error.response?.data?.message || error.message || t("errors.errorSendData"),
        "error",
      );
    }
  }, [addNotification, t]);


  const handleConfirmOrder = useCallback(async () => {
    try {
      const response = await axiosInstance.post(
        "/orders/confirm-order-by-number/",
        {
          order_id: String(order?.idGuid || ""),
          order_number: orderNumber,
          linked_order_number: String(order?.linkedOrderNumber || "").trim(),
        },
      );

      if (response.data?.success !== true) {
        throw new Error(
          response.data?.error || "Не вдалося змінити стан замовлення",
        );
      }

      setIsConfirmModalOpen(false);
      onOrderConfirmationSuccess?.({
        orderIdGuid: order?.idGuid,
        status: isSketchOrder ? String.fromCharCode(1045, 1089, 1082, 1110, 1079, 32, 1087, 1110, 1076, 1090, 1074, 1077, 1088, 1076, 1078, 1077, 1085, 1086) : String.fromCharCode(1055, 1110, 1076, 1090, 1074, 1077, 1088, 1076, 1078, 1077, 1085, 1080, 1081),
      });
      onRefresh?.({ silent: true });

      addNotification(
        response.data?.message ||
          (isSketchOrder
            ? "Ескіз підтверджено"
            : t("order_mobile.notifications.order_confirmed", {
                number: orderNumber,
              })),
        "success",
      );

    } catch (error) {
      addNotification(
        error.response?.data?.error ||
          error.response?.data?.detail ||
          error.message ||
          t("errors.error"),
        "error",
      );
    }
  }, [
    order?.idGuid,
    order?.linkedOrderNumber,
    orderNumber,
    isSketchOrder,
    onRefresh,
    onOrderConfirmationSuccess,
    addNotification,
    t,
  ]);


  const readyDeliveryTimeDisplay = useMemo(() => {
    const status = order?.status;
    const isReady = status === "\u0413\u043e\u0442\u043e\u0432\u0438\u0439";
    const isShipped = status === "\u0412\u0456\u0434\u0432\u0430\u043d\u0442\u0430\u0436\u0435\u043d\u0438\u0439";
    if (!isReady && !isShipped) return null;

    const rawDate = order?.plannedDeliveryDateTime || order?.PlannedDeliveryDateTime;
    if (!rawDate) return null;

    const date = new Date(rawDate);
    if (Number.isNaN(date.getTime())) return null;

    const day = String(date.getDate()).padStart(2, "0");
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const year = date.getFullYear();
    const dateText = day + "." + month + "." + year;
    if (!/\d{2}:\d{2}/.test(String(rawDate)) || (date.getHours() === 0 && date.getMinutes() === 0)) return dateText;

    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const plannedDay = new Date(date);
    plannedDay.setHours(0, 0, 0, 0);

    // After the planned day, a shipped order retains the date but no longer
    // presents the delivery hour as upcoming.
    if (isShipped && today > plannedDay) {
      return dateText;
    }

    const hours = String(date.getHours()).padStart(2, "0");
    const minutes = String(date.getMinutes()).padStart(2, "0");
    return dateText + " \u043e " + hours + ":" + minutes;
  }, [order?.status, order?.plannedDeliveryDateTime, order?.PlannedDeliveryDateTime]);

  const inlineFast = compact && !hasActionButtons;
  const fastBadge = !isSketchOrder && <div className="summary-item order-fast-final" title={dateDiffStatus ? t("order_mobile.fast_order.fast") : t("order_mobile.fast_order.slow")}>
          <span className="order-fast-label">{t("order_mobile.fast_order.title_1")}<br />{t("order_mobile.fast_order.title_2")}</span>
          {dateDiffStatus !== null && <img src={speedIcon} alt="" className={`order-fast-icon ${dateDiffStatus ? "order-fast-icon--positive" : "order-fast-icon--negative"}`} />}
        </div>;

  return (
    <div className="order-item flex flex-col w-full gap-0 !border-0">
    
      <div
        className={`md:hidden flex flex-col w-full p-1${String(order?.status || "").trim() === "Відмова" ? " order-refused-muted" : ""}`}
        onClick={toggleExpand}
        
      >

        <div className="order-mobile-summary-head mb-1 w-full pb-1 border-bottom">
          

          <div className="order-mobile-summary-number flex min-w-0 items-center border-right">
             <img src={listCalcIcon} className="align-center mr-2 calc-summary-icon"  alt="" />
            <div className="flex  flex-col gap-[6px] no-wrap w-full">
  
              <div
                className={"order-mobile-number-line w-full font-bold pb-1 text-WS---DarkGrey border-bottom leading-tight"}
              >
                <span
                  className={opensPdfFromNumber ? "order-number-pdf-link" : undefined}
                  onClick={opensPdfFromNumber ? openOrderPdf : undefined}
                >
                  № {order.number}
                </span>
                {orderNumber && <AdditionalItemsMetric orders={[order]} calculationOrders={siblingOrders} showDetails suffix />}
                {orderNumber && <CopyOrderNumber order={order} />}
              </div>
              {order.linkedOrderNumber && (
                <div className="text-[11px] text-grey leading-tight -mt-1">
                  → {order.linkedOrderNumber}
                </div>
              )}
              <div className="text-[10px] text-WS---DarkGrey">
                 {formatDateHumanShorter_full(order.date, locale)}

              </div>

            </div>
          </div>

            <div className="order-mobile-summary-quantities flex items-center border-right">
    <div className="order-quantities order-quantities--mobile">
      <div className="order-quantity-metric">
              <div className="order-quantity-value">
                <img src={windowsIcon} className="align-center mr-2 calc-summary-icon"  alt="" />
                <span className="font-size-24 font-bold text-WS---DarkBlue">
                  {order.count}
                </span>
              </div>
              <span className="order-quantity-label text-grey">{t("order_mobile.labels.constructions")}</span>
      </div>
      <AdditionalItemsMetric orders={[order]} calculationOrders={siblingOrders} showDetails />
    </div>
            </div>

            <div 
              className="order-files-delivery order-mobile-summary-files"

            >
       
             <button type="button" className="order-files-delivery-top flex items-center justify-center gap-2" onClick={openFilesModal}>
             <img src={fileIcon} className="align-center mr-2 calc-summary-icon"  alt="" />
            
              <div className="text-[13px] text-dark">{t("order_mobile.labels.files")}</div>
              </button>
            </div>



          </div>

          <div className={`flex items-stretch justify-between w-full gap-2 py-2${inlineFast ? " order-mobile-inline-summary" : ""}`}>
  
  {/* 1. Сума замовлення */}
  <div className="flex items-center gap-2 pr-1 border-right  flex-1">
    <img src={moneyGreen} className="mr-1 calc-summary-icon--money-green" alt="" />
    <div className="flex flex-col">
      <div className="text-WS---DarkGreen order-summary-amount-text text-[14px] font-bold leading-tight">
        <span className="order-amount-with-copy">
          {formatMoney2(order.amount, order.currency)}
          <CopyOrderAmount amount={order?.amount} />
        </span>
      </div>
      <div className="text-grey text-[8px]"> {t("order_mobile.labels.order_amount")}</div>
    </div>
  </div>

  {/* 2. Сума боргу */}
  <div className="flex items-center gap-2 px-1 border-right flex-1">
    {/* Тут використовуємо червону іконку монет, якщо вона є, або ту саму */}
    <img src={moneyRed} className="mr-1 calc-summary-icon--money-red" alt="" /> 
    <div className="flex flex-col">
      <div className={debtColorClass + " order-summary-debt-text text-[14px] font-bold leading-tight"}>
        {formatMoney2(debtAmount, order.currency)}
      </div>
      <div className="text-grey text-[8px]">{t("order_mobile.labels.debt_amount")}</div>
    </div>
  </div>

  {/* 3. Status */}
  <div className="flex items-center gap-2 pl-3 flex-1">
    <span className={"icon-info-with-circle font-size-24 mr-2 shrink-0 order-status-icon " + getStatusClass(order.status)}></span>
    <div className="flex flex-col">
      <div className={"font-size-14 leading-tight order-status-text " + getStatusClass(order.status)}>{translatedStatus}</div>
      {order.status === "Для прорахунку" && order.authorName && <div className="text-[11px]" title="Автор замовлення">Автор: {order.authorName}</div>}
      {readyDeliveryTimeDisplay && (
        <div className="text-[9px] text-grey leading-tight mt-0.5">{readyDeliveryTimeDisplay}</div>
      )}
    </div>
  </div>
  {inlineFast && fastBadge}

</div>
        {/* Header - Номер і статус (без змін) */}
        {/* <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-1.5">
            <span className="icon icon-news font-size-18 text-success"></span>
            <div className="text-info font-weight-bold font-size-16">
              {order.number}
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="icon-info-with-circle font-size-16 text-info"></span>
            <div
              className={`font-size-14 font-weight-medium ${getStatusClass(order.status)}`}
            >
              {order.status}
            </div>
          </div>
        </div> */}

        {/* Дата і кількість (без змін) */}
       
        {/* Фінанси (без змін) */}
      

        {/* PDF та Файли */}

        {/* КНОПКИ (Сітка 2х2 + Швидке оформлення) */}
<div 
  className="flex items-center gap-3 " 
  style={{ display: inlineFast || (!canManageAfterSales && isReadOnly) ? "none" : undefined }}
  onClick={(e) => e.stopPropagation()}
>
  {/* Ліва частина: кнопки дій */}
  <div
    style={{ display: hasActionButtons ? undefined : "none" }}
    className={
      isSketchOrder
        ? "flex-grow"
        : "grid grid-cols-2-btn gap-8 flex-grow"
    }
  >
    {isSketchOrder ? (
      canConfirmOrder && buttonState.confirm && (<button
          type="button"
          className="w-full h-[31px] flex items-center font-['Inter'] justify-center px-2 bg-WS---DarkGrey text-white rounded-[5px] font-medium text-[14px] leading-tight disabled:opacity-50 order-action-button order-action-button--confirm"
          disabled={!buttonState.confirm}
          onClick={openConfirmModal}
        >
          Підтвердити ескіз
        </button>
      )
    ) : (
      <>
        {canConfirmOrder ? (
          <>
            {buttonState.confirm && (<button
              type="button"
              className="h-[31px] flex items-center font-['Inter'] justify-center px-2 bg-WS---DarkGrey text-white rounded-[5px] font-medium text-[14px] leading-tight disabled:opacity-50 order-action-button order-action-button--confirm"
              disabled={!buttonState.confirm}
              onClick={openConfirmModal}
            >
              {t("order_mobile.buttons.confirm")}
            </button>)}

            {!isReadOnly && canViewFinance && buttonState.pay && (<button
              type="button"
              className={`h-[31px] flex items-center font-['Inter'] justify-center px-2 bg-WS---DarkGreen text-white rounded-[5px] font-medium text-[14px] leading-tight order-action-button order-action-button--pay ${debtAmount <= 0 ? "order-action-button--paid" : "disabled:opacity-50"}`}
              disabled={!buttonState.pay || !canViewFinance}
              onClick={canViewFinance ? openPaymentModal : undefined}
            >
              {debtAmount <= 0
                ? t("order_status.paid", { defaultValue: "Сплачено" })
                : t("order_mobile.buttons.pay")}
            </button>
              )}
          </>
        ) : (
          null
        )}

        {buttonState.reorder && (<button
          type="button"
          className="h-[31px] flex items-center font-['Inter'] justify-center px-2 bg-WS---DarkBlue text-white rounded-[5px] font-medium text-[14px] leading-tight disabled:opacity-50 order-action-button order-action-button--reorder"
          disabled={!buttonState.reorder}
          onClick={(e) => {
            e.stopPropagation();
            openReorderModal();
          }}
        >
          {t("order_mobile.buttons.reorder")}
        </button>)}

        {buttonState.claim && (<button
          type="button"
          className="h-[31px] flex items-center font-['Inter'] justify-center px-2 bg-WS---DarkRed text-white rounded-[5px] font-medium text-[14px] leading-tight disabled:opacity-50 order-action-button order-action-button--claim"
          disabled={!buttonState.claim}
          onClick={(e) => {
            e.stopPropagation();
            openClaimModal();
          }}
        >
          {t("order_mobile.buttons.claim")}
        </button>)}
      </>
    )}
  </div>


        {!inlineFast && fastBadge}

</div>

{!isSketchOrder && (
  <button
    type="button"
    className="order-mobile-history-toggle flex w-full h-4 items-center justify-center cursor-pointer"
    aria-expanded={isExpanded}
    aria-label={isExpanded ? "Згорнути деталі замовлення" : "Розгорнути деталі замовлення"}
    onClick={(event) => {
      event.stopPropagation();
      toggleExpand();
    }}
  >
    <img
      src={openDetails}
      alt=""
      className={`block transition-transform duration-300 ${
        isExpanded ? "rotate-180" : "rotate-0"
      }`}
    />
  </button>
)}
      </div>


      {!isSketchOrder && isExpanded && (
                <div className="order-mobile-history separator-border w-full mt-2">
        <div className="order-mobile-history-content mt-2 pt-2 flex w-full ">
          <OrderDetailsMobile order={order} />
        </div>
        </div>
      )}


      {isFilesModalOpen && (
        <OrderFilesModal
          deliveryOrders={[autoOpenOrderPdf ? pdfOrder || order : order]}
          key={autoOpenOrderPdf ? pdfOrder?.idGuid : order?.idGuid}
          orderGuid={autoOpenOrderPdf ? pdfOrder?.idGuid : order?.idGuid}
          orderNumber={autoOpenOrderPdf ? pdfOrder?.number : orderNumber}
          orderAmount={autoOpenOrderPdf ? pdfOrder?.amount : order?.amount}
          orderCurrency={autoOpenOrderPdf ? pdfOrder?.currency : order?.currency}
          pdfNavigation={autoOpenOrderPdf ? { orders: siblingOrders, currentGuid: pdfOrder?.idGuid, onSelect: setPdfOrder } : null}
          autoOpenPdf={autoOpenOrderPdf}
          hideZkzFiles={true}
          onClose={() => setIsFilesModalOpen(false)}
        />
      )}


      <ConfirmModal
        isOpen={isConstructionWarningModalOpen}
        onClose={() => setIsConstructionWarningModalOpen(false)}
        onConfirm={handleConstructionWarningConfirm}
        title="Увага"
        message={
          "Сумарна кількість конструкцій у замовленнях (" +
          totalOrderConstructions +
          ") не збігається з кількістю у прорахунку (" +
          calculationConstructionsCount +
          ")."
        }
        confirmText="Окей"
        type="warning"
        showCancel={false}
      />

      <ConfirmModal
        isOpen={isConfirmModalOpen}
        onClose={() => setIsConfirmModalOpen(false)}
        onConfirm={handleConfirmOrder}
        title={
          isSketchOrder
            ? "Підтвердження ескізу"
            : t("order_mobile.confirm_modal.title")
        }
        message={
          isSketchOrder
            ? `Підтвердити ескіз замовлення №${orderNumber}?`
            : t("order_mobile.confirm_modal.message", {
                number: orderNumber,
              })
        }
        confirmText={
          isSketchOrder
            ? "Підтвердити ескіз"
            : t("order_mobile.confirm_modal.confirm")
        }
        type="success"
      />

      <AddClaimModal
        isOpen={isClaimModalOpen}
        onClose={() => setIsClaimModalOpen(false)}
        onSave={() => setIsClaimModalOpen(false)}
        initialOrderNumber={claimOrderNumber}
        initialContractorGuid={contractorGuid}
      />


      <AddReorderModal
        isOpen={isReorderModalOpen}
        onClose={() => setIsReorderModalOpen(false)}
        initialOrderNumber={orderNumber}
        initialContractorGuid={contractorGuid}
        onSave={handleReorderSave}
      />

      {canViewFinance && isPaymentOpen && !isSketchOrder && (
        <PaymentModal
          order={{
            OrderNumber: order.number,
            DebtAmount: debtAmount,
            OrderID: order.idGuid,
            CurrencyName: order.currency,
          }}
          contractorGuid={contractorGuid}
          onClose={() => setIsPaymentOpen(false)}
          onConfirm={handlePaymentConfirm}
          formatCurrency={formatMoney}
        />
      )}
    </div>
  );
});
