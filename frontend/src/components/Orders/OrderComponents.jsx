import AdditionalItemsMetric, { CopyNumber } from "./AdditionalItemsMetric";
import { calculationNumber, calculationDealerNumber } from "../../utils/calculationNumber";
import CalculationStatusLabel from "./CalculationStatusLabel";
import OrderFilesModal from "./OrderFilesModal";
// ================= CalculationItem.jsx (Final Optimization) =================
import React, { useState, useCallback, useMemo, useEffect } from "react";
import { formatMoney, formatMoney2} from "../../utils/formatMoney";
import CommentsModal from "./CommentsModal";
import CounterpartyInfoModal from "./CounterpartyInfoModal";
import { CalculationMenu } from "./CalculationMenu";
import axiosInstance from "../../api/axios";
import OrderItemSummaryDesktop from "./OrderItemSummaryDesktop";
import OrderDeliveryAddress from "./OrderDeliveryAddress";
import {
  formatDateTimeShort, formatDateTimeShort_2
} from "../../utils/formatters";
import "./Orders.css";
import OrderFilesPreviewModal from "./OrderFilesPreviewModal";
import OrderNumbersListModal from "./OrderNumbersListModal";
import OrderRefusalModal from "./OrderRefusalModal";
import { useNotification } from "../../hooks/useNotification";
import { useAuthGetRole } from "../../hooks/useAuthGetRole";
import { useTranslation } from "react-i18next";
// import (useTranslation)




export const CalculationItem = React.memo(
  ({ calc, isExpanded, onToggle, expandedOrderId, onOrderToggle, onDelete, onEdit, onMarkAsRead , reloadCalculations, onOrderPaymentSuccess, onOrderConfirmationSuccess}) => {
    const { t, i18n } = useTranslation();
    const [expanded, setExpanded] = useState(false);
    const [historyOrderIds, setHistoryOrderIds] = useState(() => new Set());
    const [isCommentsOpen, setIsCommentsOpen] = useState(false);
    const canShowChat = !calc.isOrderOnly || Boolean(calc.applicationGuid);
    const [_selectedComments, setSelectedComments] = useState([]);
    const [isCounterpartyOpen, setIsCounterpartyOpen] = useState(false);
    const { addNotification } = useNotification();

    const [isFilesModalOpen, setIsFilesModalOpen] = useState(false);
    const [isOrderNumbersOpen, setIsOrderNumbersOpen] = useState(false);
    const [isOrderRefusalOpen, setIsOrderRefusalOpen] = useState(false);
    const [pendingRefusal, setPendingRefusal] = useState(null);
    const displayedComment = pendingRefusal && calc.message === pendingRefusal.previousMessage
      ? pendingRefusal.message
      : calc.message?.trim() || calc.sourceComment?.trim();

    const windowsIcon = "/assets/icons/WindowsIconCalc.png";
    const listCalcIcon = "/assets/icons/ListCalcIcon.png";
    const moneyCalcIcon = "/assets/icons/MoneyCalcIcon.png";
    const historyOfMessage = "/assets/icons/HistoryOfMessageIcon.png";
    const fileIcon = "/assets/icons/FileIcon.png";
    const recipientIcon = "/assets/icons/RecipientIcon.png";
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

    // const recipientLabel =
    //   ? "Отримувач"
    //   : calc.dealer || "Контрагент";


    const toggleExpanded = useCallback(() => {
      if (onToggle) {
        onToggle(calc.id);
        return;
      }

      setExpanded((prev) => !prev);
    }, [calc.id, onToggle]);
    const handleEdit = useCallback(
      (updatedCalc) => {
        if (onEdit) onEdit(updatedCalc);
      },
      [onEdit],
    );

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
        addNotification(t('calc.error_download'), "error");
      }
    }, [calc.id, calc.fileGuid, calc.file, calc.number, addNotification, t]);

    const handleDelete = useCallback(async () => {
      if (onDelete) await onDelete(calc.id);
    }, [onDelete, calc.id]);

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

        // Якщо замовлень і статусів немає — це новий прорахунок
        if (entries.length === 0) {
          return [[calc.status || "Новий", null]];
        }

        return entries;
      }, [calc.statuses]);

    // const getStatusClass = useCallback((status) => {
    //     switch (status) {
    //       case "Новий":
    
    
    //         return "text-WS---DarkBlue";
            
    //       case "Очікуємо підтвердження":
    //         return "text-WS---Orange";
    //       case "Очікуємо оплату":
    //         return "text-WS---DarkRed";
    
    //       case "Підтверджений":
    //         return "text-WS---DarkGrey";
    
    //       case "У виробництві":
    //         return "text-WS---DarkBlueProfile"
    //       case "В обробці":
    
    
    //       case "Відмова":
    //         return "text-WS---MiddleGrey";
    
    //       case "Готовий":
    //         return "text-WS---DarkGreen";
    //       case "Відвантажений":
    //         return "text-WS---DarkPurple";
    
    //       default:
    //         return "text-WS---MiddleGrey ";
    //     }
    //   }, []);

    
    const getStatusClass = useCallback((status) => {
        switch (status) {
          case "Замірник":
            return "order-status--measurement";
          case "Новий":
    
    
            return "text-WS-Yellow-Status";
            
          case "Очікуємо підтвердження":
            return "text-WS-Yellow-Status";
          case "Очікуємо оплату":
            return "text-WS-Yellow-Status";
    
          case "Підтверджений":
            return "text-WS-Yellow-Status";
    
          case "У виробництві":
            return "text-WS-Green-Status"
          case "В обробці":
    
    
          case "Відмова":
            return "text-WS---MiddleGrey";
    
          case "Готовий":
            return "text-WS-Green-Status";
          case "Відвантажений":
            return "text-WS-Green-Status";
    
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
        className={`calc-item calc-item-soft${calc.isOrderOnly && !calc.applicationGuid ? " calc-item-aligned" : ""} column`}
        style={{
          borderLeft:
            calc.dealerId === calc.authorGuid
              ? "7px solid #BA523B"
              : "7px solid #6B98BF",

          paddingLeft: "12px",
        }}
      >
        {/* ============ CALC SUMMARY ============ */}
        <div className="item-summary justify-between row w-100" onClick={toggleExpanded}>
          {/* <div className="summary-item row no-wrap">
            <span className="icon icon-calculator font-size-24 text-success"></span>
          </div> */}

          <div
  className="summary-item justify-between row w-9 no-wrap"
  style={{ minWidth: "150px" }}
>
  <div className="column">
    {/* Блок Номера замовлення */}
    <div className="column border-bottom pb-0.5">
      {/* <span className="text-[10px] text-grey leading-none">{calc.clientOrderNumber ? t("calc.client_order_number", { defaultValue: "Номер замовлення клієнта" }) : calc.isOrderOnly ? t("order_mobile.labels.order_number", { defaultValue: "Номер замовлення" }) : t("portal_calc.ui.calculation_number")}</span> */}
      <div className="text-[14px] m text-bold text-WS---DarkGrey mt-0.5 calc-primary-text">
        {formatDateTimeShort_2(calc.date, i18n.language)} 
      </div>
    </div>
    
    {/* Блок Дати створення */}
    <div className="column pt-1">
      {/* <span className="text-[10px] text-grey leading-none">Дата </span> */}
      <span className="text-[10px] text-grey leading-none">{calc.clientOrderNumber ? t("calc.client_order_number", { defaultValue: "Номер замовлення клієнта" }) : calc.isOrderOnly ? t("order_mobile.labels.order_number", { defaultValue: "Номер замовлення" }) : t("portal_calc.ui.calculation_number")}</span>
      <div className="text-[13px] text-bold text-WS---DarkGrey mt-0.5 calc-primary-text">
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

<div
  className="summary-item calc-metric calc-summary-orders !gap-0 flex min-w-0 flex-col w-8 !p-0 overflow-hidden"
  style={{
    minWidth: "78px",
    flex: "0 0 78px",
  }}
  title={t("portal_calc.ui.orders")}
>
  <span className="order-quantity-label text-grey">
    {t("portal_calc.ui.orders")}
  </span>

  {orderNumbers.length === 0 ? (
    <div className="flex items-center">
      <img
        src={listCalcIcon}
        alt={t("portal_calc.ui.orders")}
        className="mr-1 calc-summary-icon"
      />
      <div className="font-size-24 text-WS---DarkBlue font-bold calc-primary-text">
        0
      </div>
    </div>
  ) : (
    <div className="calc-orders-list flex w-full flex-col items-start overflow-hidden text-[12px] leading-tight text-WS---DarkBlue font-semibold">
      {visibleOrderNumbers.map((number) => (
        <div key={number} className="w-full truncate">
          {number}
        </div>
      ))}

      {hiddenOrderNumbersCount > 0 && (
        <button
          type="button"
          className="text-left text-[8px] font-bold text-[#6B98BF] underline underline-offset-2"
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
</div>

<div
  className="summary-item calc-metric calc-summary-quantities flex flex-col w-8"
       title={t("portal_calc.ui.constructions")}
>

    <div className="order-quantities">
      <div className="order-quantity-metric">
  <span className="order-quantity-label text-grey">
    {t("portal_calc.ui.constructions")}
  </span>
  

  <div className="order-quantity-value">
                  <img 
                  src={windowsIcon} 
     
                  className="align-center mr-1 calc-summary-icon" 
                
                />
    <div className="font-size-24 text-WS---DarkBlue font-bold calc-primary-text">
      {calc.constructionsQTY}
    </div>
  </div>
      </div>
      <AdditionalItemsMetric orders={calc.orders} />
    </div>
</div>

          {/* <div
            className="summary-item row w-8 no-wrap"
            title="Кількість конструкцій"
          >
              <img 
                  src={windowsIcon} 
     
                  className="align-center mr-2" 
                
                />

            <div className="font-size-24 text-WS---DarkBlue">
              {calc.constructionsQTY}
            </div>
          </div> */}


<div className="summary-item calc-metric calc-money-summary row w-16 no-wrap items-center">
  <div className="flex flex-row items-center gap-2"> 
    {/* Іконка монет */}
    <img 
      src={moneyCalcIcon} 
      alt="Іконка грошей" 
      className="w-[30px] h-[30px] mr-1 calc-summary-icon calc-summary-icon--money" 
    />
    
    {/* Контейнер для обох сум із мінімальним вертикальним відступом */}
    <div className="flex flex-col justify-center space-y-1">
      
      {/* Блок суми замовлення */}
      <div className="flex flex-col leading-none">
        <span className="text-[10px] text-grey-400 mb-0.5">{t("order_mobile.labels.order_amount")}</span>
        <div className="text-[15px] text-WS---DarkGreen font-bold">
          { formatMoney2(calc.amount, calc.currency) }
        </div>
      </div>

      {/* Розділова лінія (за бажанням, тоненька і акуратна) */}
      <div className="border-bottom w-full"></div>

      {/* Блок суми боргу */}
      <div className="flex flex-col leading-none">
        <span className="text-[10px] text-grey-400 mb-0.5">{t("order_mobile.labels.debt_amount")}</span>
        <div className="text-[15px] text-WS---DarkRed font-bold">
          { formatMoney2(calc.debt, calc.currency) }
        </div>
      </div>

    </div>
  </div>
</div>

          {canShowChat && (
          <div
            className="summary-item expandable row w-20 align-start space-between cursor-pointer"
            onClick={(e) => {
              e.stopPropagation();
              handleViewComments(calc.comments || []);
            }}
            title={t('calc.comment_history')}
          >
            <div className="column" style={{ flex: 1, minWidth: 0 }}>
              <div className="comments-text-wrapper-last " data-has-comment={Boolean(displayedComment?.trim())}>
               {displayedComment || t('calc.no_comments')}
              </div>
            </div>
          </div>
          )}

          <div className="summary-item row w-12 no-wrap">
            <div
              className="column gap-1 align-start mr-3"
            
            >
            
              {(!calc.isOrderOnly || calc.applicationGuid || calc.file) && <div className="row align-start" style={{ gap: 0 }}>
                <div
                  className="row file-download"
                  style={{
                    borderBottom: "1px dotted var(--grey-border-color)",
                    paddingBottom: "2px",
                    gap: "3px",
                    cursor:
                    calc.file && calc.file !== "" ? "pointer" : "default",
                    width: "100%",
                  }}
                 onClick={(e) => {
                    e.stopPropagation();
                    setIsFilesModalOpen(true); // Відкриваємо модалку замість прямого завантаження
                  }}
                >
                  {/* <div className="icon-document-file-numbers font-size-20 text-WS---DarkGrey mr-0" /> */}
                  <img 
                    src={fileIcon} 
                    // alt="Вікно" 
                    className="w-[16px] h-[20px] align-center mr-0.5 calc-summary-icon" 
                  
                  />
                  <div className="text-[12px] text-WS---DarkGrey ml-0">
                    <div className="order-number">
                      {calc.file && calc.file !== ""
                        ? t('nav.files')
                        : t('calc.no_file')}
                    </div>
                  </div>
                </div>
              </div>}

{(calc.authorName?.trim() || calc.dealer) && (
                <div className="text-WS---DarkGrey  row align-start gap-1">

                  {isBackoffice ? (
                      <span></span>
                    ) : (
                       <img 
                    src={recipientIcon} 
                    alt="" 
                    className={`w-[20px] h-[20px] mr-0.5 object-contain inline-block align-middle calc-summary-icon ${recipientIconClass}`} 
                    title={
                      isDealerRecipient
                        ? t('calc.recipient_dealer') : t('calc.recipient_other')}
                  />

                    )}
                 
                  <span
                    className="text-dark text-[12px] dealer-wrap dealer-clickable"
                    onClick={(e) => {
                      e.stopPropagation();
                      setIsCounterpartyOpen(true);
                    }}
                  >
                    {isBackoffice ? (
                      <span className="order-summary-dealer-name" title={calc.authorName?.trim() || calc.dealer}>{calc.authorName?.trim() || calc.dealer}</span>
                    ) : (
                      <span>{calc.isOrderOnly && !calc.applicationGuid ? "Адреса доставки" : t('calc.recipient_label')}</span>
                    )}
                  </span>
                </div>
              )}

            </div>
          </div>

         <div className={`summary-item row w-16 calc-status-panel ${statusPanelClass}`}>
          <div className="row gap-2 align-center">

            <div
              className="icon-info-with-circle font-size-24 calc-status-icon cursor-pointer"
              role="button"
              tabIndex={0}
              title={t("calc.open_status_history", { defaultValue: "\u0412\u0456\u0434\u043a\u0440\u0438\u0442\u0438 \u0456\u0441\u0442\u043e\u0440\u0456\u044e \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u044c" })}
              onClick={(event) => openStatusHistory(event)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  openStatusHistory(event);
                }
              }}
            />

            <div className="column gap-3 text-[13px] flex-wrap scroll-y">
              {statusEntries.length > 0 ? (
                statusEntries.map(([status, count]) => (
                  <div
                    key={status}
                    title={t("calc.open_status_history", { defaultValue: "\u0412\u0456\u0434\u043a\u0440\u0438\u0442\u0438 \u0456\u0441\u0442\u043e\u0440\u0456\u044e \u0437\u0430\u043c\u043e\u0432\u043b\u0435\u043d\u044c" })}
                    role="button"
                    tabIndex={0}
                    onClick={(event) => openStatusHistory(event, status)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        openStatusHistory(event, status);
                      }
                    }}
                    className={`row gap-3 left  calc-status ${getStatusClass(status)}`}
                  >
                    <CalculationStatusLabel status={status} count={count} orders={calc.orders} label={t(`statuses.${status}`, status)} />
                  </div>
                ))
              ) : (
                <div className="row gap-3 left no-wrap calc-status text-warning">
                  <div>{t('statuses.Новий')}</div>
                </div>
              )}
            </div>
          </div>
        </div>
          <div onClick={(e) => e.stopPropagation()}>
              <CalculationMenu
                calc={calc}
                onEdit={handleEdit}
                onDelete={handleDelete}
                hasOrders={orderList.length > 0}
                hasRefusableOrders={refusableOrders.length > 0}
                onRequestRefusal={() => setIsOrderRefusalOpen(true)}
              />
            </div>
        </div>

  
        {expanded && (
          <div className="item-details  column gap-14">
            {orderList.length === 0 ? (
              <div className="order-item !border-b-0 column gap-14 w-100 align-center">
                <div className="font-size-22 text-grey uppercase float-center">
                  {t('calc.no_orders_yet')}
                </div>
              </div>
            ) : (
              orderList.map((order) => (
                <OrderItemSummaryDesktop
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
        {calc.isOrderOnly ? (isFilesModalOpen && <OrderFilesModal
          onClose={() => setIsFilesModalOpen(false)}
          orderGuid={calc.id}
          orderNumber={calc.number}
        />) : (
        <OrderFilesPreviewModal
          isOpen={isFilesModalOpen}
          onClose={() => setIsFilesModalOpen(false)}
          orderGuid={calc.id}      // GUID розрахунку для запиту до API
          entityType={calc.isOrderOnly ? "order" : "calculation"}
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
