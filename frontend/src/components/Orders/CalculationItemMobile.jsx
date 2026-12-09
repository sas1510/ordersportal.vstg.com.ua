import AdditionalItemsMetric, { additionalItemsQuantity, CopyNumber } from "./AdditionalItemsMetric";
import { calculationNumber, calculationDealerNumber } from "../../utils/calculationNumber";
import CalculationStatusLabel from "./CalculationStatusLabel";
import OrderFilesModal from "./OrderFilesModal";
// ================= CalculationItemMobile.jsx (Final Optimization) =================
import React, { useState, useCallback, useMemo, useEffect } from "react";
import OrderItemSummaryMobile from "./OrderItemSummaryMobile";
import OrderDeliveryAddress from "./OrderDeliveryAddress";
import { formatMoney, formatMoney2 } from "../../utils/formatMoney";
import CommentsModal from "./CommentsModal";
import axiosInstance from "../../api/axios";
import {
  formatDateTimeShort_2,
} from "../../utils/formatters";

import { useNotification } from "../../hooks/useNotification";
import CounterpartyInfoModal from "./CounterpartyInfoModal";
import DeleteConfirmModal from "./DeleteConfirmModal";
import { useAuthGetRole } from "../../hooks/useAuthGetRole";
import { useTranslation } from "react-i18next";
import OrderFilesPreviewModal from "./OrderFilesPreviewModal";
import OrderNumbersListModal from "./OrderNumbersListModal";
import OrderRefusalModal from "./OrderRefusalModal";

export const CalculationItemMobile = React.memo(
  ({ calc, compact = false, isExpanded, onToggle, expandedOrderId, onOrderToggle, onDelete, onEdit, onMarkAsRead, reloadCalculations, onOrderPaymentSuccess, onOrderConfirmationSuccess }) => {
    //
    const {t, i18n} = useTranslation();
    const locale = i18n.language;
    const [expanded, setExpanded] = useState(false);
    const [historyOrderIds, setHistoryOrderIds] = useState(() => new Set());
    const [isCommentsOpen, setIsCommentsOpen] = useState(false);
    const canShowChat = !calc.isOrderOnly || Boolean(calc.applicationGuid);
    const [_selectedComments, setSelectedComments] = useState([]);
    const [isCounterpartyOpen, setIsCounterpartyOpen] = useState(false);
    const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
    const [isFilesModalOpen, setIsFilesModalOpen] = useState(false);
    const [isOrderNumbersOpen, setIsOrderNumbersOpen] = useState(false);
    const [isOrderRefusalOpen, setIsOrderRefusalOpen] = useState(false);
    const [pendingRefusal, setPendingRefusal] = useState(null);
    const displayedComment = pendingRefusal && calc.message === pendingRefusal.previousMessage
      ? pendingRefusal.message
      : calc.message?.trim() || calc.sourceComment?.trim();
    

    const { addNotification } = useNotification();


    
    const windowsIcon = "/assets/icons/WindowsIconCalc.png";
    const listCalcIcon = "/assets/icons/ListCalcIcon.png";
    const moneyCalcIcon = "/assets/icons/MoneyCalcIcon.png";
    const fileIcon = "/assets/icons/FileIcon.png";
    const recipientIcon = "/assets/icons/RecipientIcon.png";
    const deleteIcon  = "/assets/icons/DeleteIcon.png";
    const { isAdmin, isBackoffice, isManager, isReadOnly, role } = useAuthGetRole();
    const displayNumber = calculationNumber(calc, role);
    const dealerNumber = calculationDealerNumber(calc, role);

    const isDealerRecipient = useMemo(() => {
      if (!calc.recipient || !calc.dealer) return false;
      return (
        calc.recipient.trim().toLowerCase() === calc.dealer.trim().toLowerCase()
      );
    }, [calc.recipient, calc.dealer]);


    const recipientIconClass = isDealerRecipient
      ? "text-success" // дилер = отримувач
      : "text-warning"; // менеджер / інший отримувач

    const toggleExpanded = useCallback(() => {
      if (onToggle) {
        onToggle(calc.id);
        return;
      }

      setExpanded((prev) => !prev);
    }, [calc.id, onToggle]);

    const hasOrders = useMemo(
      () =>
        Array.isArray(calc.orders) &&
        calc.orders.some((o) => o.number && String(o.number).trim() !== ""),
      [calc.orders],
    );

    const handleEdit = useCallback(
      (e) => {
        e.stopPropagation();
        if (hasOrders) return;
        onEdit?.(calc);
      },
      [calc, hasOrders, onEdit],
    );

    const handleDownload = useCallback(async () => {
      try {
        const fileName = calc.fileName;

        const response = await axiosInstance.get(
          `/calculations/${calc.id}/files/${calc.file}/download/`,
          {
            params: { filename: fileName },
            responseType: "blob",
          },
        );

        const url = window.URL.createObjectURL(new Blob([response.data]));
        const link = document.createElement("a");
        link.href = url;

        link.setAttribute("download", fileName);

        document.body.appendChild(link);
        link.click();

        link.parentNode.removeChild(link);
        window.URL.revokeObjectURL(url);
      } catch (error) {
        // console.error("Помилка при завантаженні файлу прорахунку:", error);
        addNotification(
          t("calc.error_download"), "warning"
        );
      }
    }, [calc.id, calc.fileGuid, calc.file, calc.number]);

    // const handleDelete = useCallback(async () => {
    //   if (onDelete) await onDelete(calc.id);
    // }, [onDelete, calc.id]);

    const handleViewComments = useCallback(
      (comments) => {
        setSelectedComments(comments);
        setIsCommentsOpen(true);

     
        if (!isReadOnly && calc.hasUnreadMessages && onMarkAsRead) {
          onMarkAsRead(calc.id);
        }
      },
      [calc.id, calc.hasUnreadMessages, isReadOnly, onMarkAsRead],
    );


    const orderList = useMemo(() => {
      if (!Array.isArray(calc.orders)) return [];


      return calc.orders.filter(
        (order) => order.number && String(order.number).trim() !== "",
      );
    }, [calc.orders]);

    const openStatusHistory = (event) => {
      event.stopPropagation();
      const ids = orderList
        .map((order) => order.idGuid || order.number);
      const sameHistory = expanded
        && ids.length === historyOrderIds.size
        && ids.every((id) => historyOrderIds.has(id));

      if (sameHistory) {
        setHistoryOrderIds(new Set());
        if (ids.includes(expandedOrderId)) onOrderToggle?.(expandedOrderId);
        toggleExpanded();
        return;
      }

      setHistoryOrderIds(new Set(ids));
      if (!expanded) toggleExpanded();
    };

    const toggleOrderHistory = (id) => {
      if (historyOrderIds.has(id)) {
        setHistoryOrderIds((previous) => {
          const next = new Set(previous);
          next.delete(id);
          return next;
        });
        if (expandedOrderId === id) onOrderToggle?.(id);
      } else {
        onOrderToggle?.(id);
      }
    };

    const totalOrderConstructions = useMemo(() => {
      return orderList.reduce((sum, order) => {
        const count = Number(order?.count ?? order?.constructionsQTY ?? 0);
        return sum + (Number.isFinite(count) ? count : 0);
      }, 0);
    }, [orderList]);

    const refusableOrders = useMemo(() => {
      const allowedStatuses = new Set([
        "Новий",
        "Очікуємо підтвердження",
        "Очікуємо оплату",
      ]);

      return orderList.filter((order) => allowedStatuses.has(order.status));
    }, [orderList]);

    const orderNumbers = useMemo(() => {
      return orderList
        .map((order) => String(order.number).trim())
        .filter(Boolean);
    }, [orderList]);

    const visibleOrderNumbers = useMemo(() => {
      return orderNumbers.slice(0, 3);
    }, [orderNumbers]);

    const hiddenOrderNumbersCount = useMemo(() => {
      return Math.max(0, orderNumbers.length - visibleOrderNumbers.length);
    }, [orderNumbers.length, visibleOrderNumbers.length]);

    useEffect(() => {
      if (typeof isExpanded === "boolean") {
        setExpanded(isExpanded);
      }
    }, [isExpanded]);

    const statusEntries = useMemo(() => {
      const entries =
        calc.statuses && typeof calc.statuses === "object"
          ? Object.entries(calc.statuses)
          : [];

      if (entries.length === 0) {
        return [[calc.status || "Новий", null]];
      }

      return entries;
    }, [calc.statuses]);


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

    const mainStatus = statusEntries[0][0];
    const statusPanelClass = (() => {
      switch (mainStatus) {
        case "Замірник":
          return "calc-status-panel--measurement";
          case "Новий":
          return "calc-status-panel--new";
        case "Очікуємо підтвердження":
          return "calc-status-panel--waiting-confirmation";
        case "Очікуємо оплату":
          return "calc-status-panel--waiting-payment";
        case "Підтверджений":
        case "Підтверджено":
          return "calc-status-panel--confirmed";
        case "У виробництві":
          return "calc-status-panel--production";
        case "Готовий":
          return "calc-status-panel--ready";
        case "Відвантажений":
          return "calc-status-panel--shipped";
        case "Відмова":
        case "В обробці":
        default:
          return "calc-status-panel--grey";
      }
    })();

    return (
      <div
        className={`calc-item column${compact ? " calc-item--compact-mobile" : ""}`}
        style={{
          borderTop:
            calc.dealerId === calc.authorGuid
              ? "7px solid #BA523B"
              : "7px solid #6B98BF",

          paddingLeft: "12px",
        }}
      >

        <div
          className="md:hidden flex flex-col w-full"
          onClick={toggleExpanded}
        >

<div className="calc-mobile-card-header flex items-stretch justify-between mb-1 w-full gap-3 min-h-[70px] pb-1 border-bottom">
  

<div className="basis-2/5  flex flex-col justify-center items-center border-right shrink-0">
  <div className="flex flex-col w-full text-start gap-[6px]">
    <div className="w-full text-start pb-1 text-[12px] font-semibold text-WS---DarkGrey border-bottom leading-none whitespace-nowrap overflow-hidden text-ellipsis">
      {formatDateTimeShort_2(calc.date, locale)}
    </div>

    <div className="flex flex-col pt-0.5">
      <span className="text-[10px] text-grey leading-none">
        {calc.clientOrderNumber ? t("calc.client_order_number", { defaultValue: "Номер замовлення клієнта" }) : calc.isOrderOnly ? t("order_mobile.labels.order_number", { defaultValue: "Номер замовлення" }) : t("portal_calc.ui.calculation_number")}
      </span>
      <div
        className="text-[13px] font-bold text-start text-WS---DarkGrey leading-tight"
        style={{
          maxWidth: "120px",
          display: "-webkit-box",
          WebkitLineClamp: 2,
          WebkitBoxOrient: "vertical",
          overflow: "hidden",
          whiteSpace: "normal",
          wordBreak: "break-all",
        }}
        title={"№ " + displayNumber}
      >
        № {displayNumber}
        {!calc.isOrderOnly && displayNumber && <CopyNumber number={String(displayNumber).trim()} label="Копіювати номер прорахунку" />}
        {dealerNumber && <span className="calc-dealer-number">№ {dealerNumber}</span>}
      </div>
      {!isAdmin && !isManager && calc.fromMeasurement && calc.measurementUrl && <a
        href={calc.measurementUrl} target="_blank" rel="noopener noreferrer"
        className="measurement-source-link" onClick={event => event.stopPropagation()}
        style={{ display: 'inline-block', marginTop: 4, fontSize: 12, textDecoration: 'underline', color: 'inherit' }}
      >Відкрити в замірнику ↗</a>}
    </div>
  </div>
</div>


<div className={`basis-2/5 flex items-center min-w-0 border-right px-1 calc-status-panel calc-status-panel--mobile ${statusPanelClass}`}>
  {statusEntries.length > 0 && (
    <div className="calc-status-list flex flex-wrap items-center gap-x-1 gap-y-0.5">
      {statusEntries.map(([status, count]) => {
        return (
          <div key={status} title={t("calc.open_status_history", { defaultValue: "\u0412\u0456\u0434\u043a\u0440\u0438\u0442\u0438 \u0456\u0441\u0442\u043e\u0440\u0456\u044e \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u044c" })}
                    role="button"
                    tabIndex={0}
                    onClick={(event) => openStatusHistory(event, status)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        openStatusHistory(event, status);
                      }
                    }}
                    className="flex items-center gap-1 calc-status">

            <CalculationStatusLabel status={status} count={count} orders={calc.orders} label={t(`statuses.${status}`, status)} />
          </div>
        );
      })}
    </div>
  )}
</div>


  {/* <div className="flex-1 shrink-0 ml-auto" onClick={(e) => e.stopPropagation()}>
    <button
      className={`btn-delete-mobile flex items-center justify-center ${hasOrders ? "opacity-20 grayscale" : "text-danger"}`}
      onClick={(e) => {
        e.stopPropagation();
        if (!hasOrders) setIsDeleteModalOpen(true);
      }}
      disabled={hasOrders}
      style={{ background: 'transparent', border: 'none', padding: '4px' }}
    >
      <span className="icon icon-trash font-size-20"></span>
    </button>
  </div> */}

<div 
  className="flex-1 shrink-0 ml-auto flex justify-center items-center" 
  onClick={(e) => e.stopPropagation()}
>
  <div className="flex flex-col items-center gap-2">
    <button
      type="button"
      className={hasOrders ? "opacity-30 cursor-not-allowed" : "text-info active:scale-95 transition-transform"}
      onClick={handleEdit}
      title={
        hasOrders
          ? t("portal_calc.ui.edit_calc_disallowed")
          : t("portal_calc.ui.edit_calc_allowed")
      }
      aria-label={
        hasOrders
          ? t("portal_calc.ui.edit_calc_disallowed")
          : t("portal_calc.ui.edit_calc_allowed")
      }
    >
      <span className="icon icon-pencil font-size-20" />
    </button>

    <img 
      src={deleteIcon} 
      alt={
        !hasOrders
          ? t("portal_calc.ui.delete_calc_allowed")
          : refusableOrders.length > 0
            ? t("portal_calc.ui.request_order_refusal")
            : t("portal_calc.ui.order_refusal_unavailable")
      }
      onClick={(e) => {
        e.stopPropagation();
        if (!hasOrders) {
          setIsDeleteModalOpen(true);
          return;
        }

        if (refusableOrders.length > 0) {
          setIsOrderRefusalOpen(true);
        }
      }}
      className={` transition-all
        ${hasOrders && refusableOrders.length === 0
          ? "opacity-20 grayscale cursor-not-allowed" 
          : "cursor-pointer active:scale-95 hover:brightness-110 icon-calc-delete"
        }`} 
      title={
        !hasOrders
          ? t("portal_calc.ui.delete_calc_allowed")
          : refusableOrders.length > 0
            ? t("portal_calc.ui.request_order_refusal")
            : t("portal_calc.ui.order_refusal_unavailable")
      }
    />
  </div>

</div>

</div>


<div className="calc-mobile-totals mb-3 w-full min-h-[70px] border-bottom pb-1">
  

<div className="calc-mobile-order-cell flex min-w-0 flex-col items-center overflow-hidden border-right">
  {orderNumbers.length === 0 ? (
    <div className="flex items-center gap-2">
      <img src={listCalcIcon} className="mr-1 calc-summary-icon" alt="" />
      <span className="font-size-24 font-bold text-WS---DarkBlue">
        0
      </span>
    </div>
  ) : (
    <div className="flex w-full flex-col items-center overflow-hidden text-[10px] leading-tight text-WS---DarkBlue font-bold">
      {visibleOrderNumbers.map((number) => (
        <span
          key={number}
          className="block w-full overflow-hidden break-all text-center leading-[1.1]"
          style={{
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
          }}
          title={number}
        >
          {number}
        </span>
      ))}

      {hiddenOrderNumbersCount > 0 && (
        <button
          type="button"
          className="text-[8px] font-bold text-[#6B98BF] underline underline-offset-2"
          onClick={(e) => {
            e.stopPropagation();
            setIsOrderNumbersOpen(true);
          }}
        >
          +{hiddenOrderNumbersCount} {t("portal_calc.ui.more_short")}
        </button>
      )}
    </div>
  )}

  <span className="order-quantity-label text-grey">
    {t("portal_calc.ui.orders")}
  </span>
</div>

  <div className="calc-mobile-quantity-cell flex min-w-0 items-center justify-center border-right">
    <div className="order-quantities order-quantities--mobile">
      <div className="order-quantity-metric">
    <div className="order-quantity-value">
      <img src={windowsIcon} className="align-center mr-2 calc-summary-icon" alt="" />
      <span className="font-size-24 font-bold text-WS---DarkBlue">
        {compact ? `${calc.constructionsQTY ?? 0}(+${additionalItemsQuantity(calc.orders)})` : calc.constructionsQTY}
      </span>
    </div>
    <span className="order-quantity-label text-grey">{compact ? "Констр. + допи" : t("portal_calc.ui.constructions")}</span>
      </div>
      {!compact && <AdditionalItemsMetric orders={calc.orders} />}
    </div>
  </div>


  {compact && (
    <button type="button" className="calc-mobile-totals-files" aria-label={t("nav.files")} title={t("nav.files")} onClick={(event) => {
      event.stopPropagation();
      setIsFilesModalOpen(true);
    }}>
      {orderList.length > 0 && <img src={fileIcon} className="calc-summary-icon" alt="" />}
      <small>{t("nav.files")}</small>
    </button>
  )}

  <div className="calc-mobile-money flex min-w-0 items-center">
    
    <img src={moneyCalcIcon} className="mr-1 calc-summary-icon calc-summary-icon--money-green" alt="" />
    
    <div className="flex flex-col w-full">
 
      <div className="font-size-18 text-WS---DarkGreen font-bold border-bottom pb-1 mb-1">
        {formatMoney2(calc.amount, calc.currency)}
      </div>
      

      <div className="font-size-18 text-WS---DarkRed font-bold">
        {formatMoney2(calc.debt, calc.currency)}
      </div>
    </div>
  </div>

</div>




<div className="calc-mobile-card-meta flex items-stretch justify-between mb-3 w-full min-h-[70px] border-bottom pb-2 gap-4">
  

          {canShowChat && (
  <div
    className="flex pr-4 border-right flex-[1.9] cursor-pointer"
    onClick={(e) => {
      e.stopPropagation();
      handleViewComments(calc.comments || []);
    }}
    title={t("calc.comment_history")}
  > 

    <div className="flex flex-col h-full justify-between">
      <div className="comments-text-wrapper-last text-WS---DarkGrey text-[13px] mb-1" data-has-comment={Boolean(displayedComment?.trim())}>
        {displayedComment || t("calc.no_comments")}
      </div>
    </div>
  </div>
          )}

  <div className="calc-mobile-meta-links flex-1 pl-1">
    <div className="calc-mobile-meta-link-list flex flex-col h-full gap-2 justify-center">
      
  
      {!compact && (
      <div 
        className="flex items-center gap-2 pb-1"
        style={{ 
          cursor: calc.file ? "pointer" : "default", 
          borderBottom: '1px dotted var(--grey-border-color)' 
        }}
         onClick={(e) => {
          e.stopPropagation();
          setIsFilesModalOpen(true); // Відкриваємо модалку замість прямого завантаження
        }}
      >
        <img src={fileIcon} className="w-[16px] h-[20px] mr-1.5 calc-summary-icon" alt="" />
        <div className="text-[13px] text-WS---DarkGrey">
          {calc.file ? t('nav.files')
                        : t('calc.no_file')}
        </div>
      </div>
      )}

{(calc.authorName?.trim() || calc.dealer) && (
        <div 
          className="flex items-center gap-2 cursor-pointer"
          onClick={(e) => {
            e.stopPropagation();
            setIsCounterpartyOpen(true);
          }}
        >
          <img src={recipientIcon} className={`mr-1 calc-summary-icon ${recipientIconClass}`} alt="" />
          <span className="text-[13px] text-WS---DarkGrey">
            {isBackoffice ? (calc.authorName?.trim() || calc.dealer) : t("calc.delivery_address", { defaultValue: "Адреса доставки" })}
          </span>
        </div>
      )}

    </div>
  </div>
</div>
      

          {/* Статистика - Grid 2x2 */}


          {/* Статуси замовлень */}
          {/* {statusEntries.length > 0 && (
            <div className="mb-2 p-1.5 bg-gray-50 rounded">
              <div className="flex items-center gap-1.5 mb-1.5">
                <span className="icon-info-with-circle font-size-14 text-info"></span>
                <span className="text-grey font-size-11">Статуси:</span>
              </div>
              <div className="flex flex-wrap gap-1.2">
                {statusEntries.map(([status, count]) => (
                  <div
                    key={status}
                    className={`px-2 py-1 rounded font-size-10 ${getStatusClass(status)} bg-white border`}
                  >
                    {status} ({count})
                  </div>
                ))}
              </div>
            </div>
          )} */}


          <div className="calc-mobile-expand-row flex justify-center mb-2 ">
            <div className="flex items-center gap-1.5">
              <span className="text-WS---DarkBlue font-bold border-b-[2px] border-WS---DarkBlue font-['Inter'] font-size-11">
                {expanded
                  ? t("portal_calc.ui.hide_orders") 
                  : t("portal_calc.ui.show_orders", { count: orderList.length })}
              </span>
              <span
                className={`icon text-WS---DarkBlue  ${expanded ? "icon-chevron-up" : "icon-chevron-down"} font-size-12 text-grey`}
              ></span>
            </div>
          </div>
        </div>


        {expanded && (
          <div className="item-details column gap-2.5 mt-2">
            {orderList.length === 0 ? (
              <div className="order-item column gap-14 w-100 align-center !pt-3 md:!pt-8 !border-b-0">
                <div className="font-size-16 md:font-size-22 text-center text-WS---DarkGrey  uppercase text-center">
                  {t("calc.no_orders_yet")}
                </div>
              </div>
            ) : (
              orderList.map((order) => (
                <OrderItemSummaryMobile
                  compact={compact}
                  key={order.number}
                  order={order}
                  siblingOrders={orderList}
                  contractorGuid={calc.dealerId}
                  calculationDate={calc.date}
                  calculationConstructionsCount={Number(calc.constructionsQTY ?? 0)}
                  totalOrderConstructions={totalOrderConstructions}
                  isExpanded={historyOrderIds.has(order.idGuid || order.number) || expandedOrderId === (order.idGuid || order.number)}
                  onToggle={toggleOrderHistory}
                  onRefresh={reloadCalculations}
                  onOrderPaymentSuccess={onOrderPaymentSuccess}
                  onOrderConfirmationSuccess={onOrderConfirmationSuccess}
                />
              ))
            )}
          </div>
        )}

        {canShowChat && (
        <CommentsModal
          isOpen={isCommentsOpen}
          onClose={() => setIsCommentsOpen(false)}
          baseTransactionGuid={calc.applicationGuid || calc.id}
          transactionTypeId={1}
          sourceComment={calc.sourceComment}
          manager={isBackoffice ? calc.dealerId : calc.manager}
        />
        )}

        <DeleteConfirmModal
          isOpen={isDeleteModalOpen}
          onClose={() => setIsDeleteModalOpen(false)}
          onDeleted={() => {
            onDelete(calc.id);
            setIsDeleteModalOpen(false);
          }}
          itemData={calc}
          itemType="calculation"
        />

        {calc.isOrderOnly ? (isFilesModalOpen && <OrderFilesModal
          onClose={() => setIsFilesModalOpen(false)}
          orderGuid={calc.id}
          orderNumber={calc.number}
        />) : (
        <OrderFilesPreviewModal
          isOpen={isFilesModalOpen}
          onClose={() => setIsFilesModalOpen(false)}
          entityType={calc.isOrderOnly ? "order" : "calculation"}
          orderGuid={calc.id}      // GUID розрахунку для запиту до API
          orderNumber={calc.number} // Номер для заголовка
        />
        )}
        <OrderNumbersListModal
          isOpen={isOrderNumbersOpen}
          onClose={() => setIsOrderNumbersOpen(false)}
          numbers={orderNumbers}
        />
        <OrderRefusalModal
          isOpen={isOrderRefusalOpen}
          onClose={() => setIsOrderRefusalOpen(false)}
          calculationGuid={calc.id}
          recipientGuid={isBackoffice ? calc.dealerId : calc.manager}
          orders={refusableOrders}
          onSubmitted={(message) => {
            setPendingRefusal({ previousMessage: calc.message, message });
            reloadCalculations?.();
          }}
        />


<OrderDeliveryAddress
          isOpen={isCounterpartyOpen}
          onClose={() => setIsCounterpartyOpen(false)}
          hideButton
          calculation={calc}
          calculationNumber={calc.number}
          orders={calc.orders || []}
        />
      </div>
    );
  },
);
