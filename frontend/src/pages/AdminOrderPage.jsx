import useOrderPeriodDailyReset from "../hooks/useOrderPeriodDailyReset";
import { kyivCalendarDate } from "../utils/orderPeriodReset";
import { loadAdditionalDeliveryRows } from "../utils/additionalDeliveryPdf";
import OrderSearchAllDates from '../components/Orders/OrderSearchAllDates';
import { orderMonthPeriod, readOrderReportPeriod, saveOrderReportPeriod } from "../utils/orderReportPeriod";
import OrderMonthPicker, { OrderFilterYear } from "../components/Orders/OrderMonthPicker";
import React, {
  useState,
  useEffect,
  useMemo,
  useCallback,
  useRef,
} from "react";
import axiosInstance from "../api/axios";
import OrderZkzButton from "../components/Orders/OrderZkzButton";
import { matchesCalculationComment } from "../utils/orderCommentSearch";
import { useDeliveries, DeliveriesControl } from "../components/Orders/Deliveries";
import {
  CalculationItem,
} from "../components/Orders/OrderComponents";
import {
  CalculationItemMobile,
} from "../components/Orders/CalculationItemMobile";
import "../components/Portal/PortalOriginal.css";

import NewCalculationModal from "../components/Orders/NewCalculationModal";

import useWindowWidth from "../hooks/useWindowWidth";
import useCancelAllRequests from "../hooks/useCancelAllRequests";
import DealerSelectWithAll from "./DealerSelectWithAll";
import { useDealerContext } from "../hooks/useDealerContext";
import { useTranslation } from "react-i18next";
import { FaSearch } from "react-icons/fa";
import { matchesOrderNumber } from "../utils/matchesOrderNumber";
import { useLocation, useNavigate } from "react-router-dom";

const ITEMS_PER_LOAD = 100;
const DATED_ORDER_STATUSES = new Set([
  "Новий",
  "В обробці",
  "Очікуємо підтвердження",
  "Очікуємо оплату",
  "Підтверджений",
]);
const statusDateFormat = new Intl.DateTimeFormat("uk-UA", {
  timeZone: "Europe/Kyiv",
  dateStyle: "short",
  timeStyle: "short",
});
const kyivOffsetFormat = new Intl.DateTimeFormat("en", {
  timeZone: "Europe/Kyiv",
  timeZoneName: "longOffset",
});

function orderTimestamp(value) {
  if (!/^\d{4}-\d{2}-\d{2}/.test(value ?? "") || Number(value.slice(0, 4)) < 1900) return NaN;
  const iso = value.replace(" ", "T");
  if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso)) return Date.parse(iso);
  const time = iso.length === 10 ? `${iso}T00:00:00` : iso;
  const utc = Date.parse(`${time}Z`);
  if (!Number.isFinite(utc)) return NaN;
  const offset = kyivOffsetFormat.formatToParts(utc).find(part => part.type === "timeZoneName").value.slice(3);
  return Date.parse(time + offset);
}

function statusAge(timestamp, now) {
  const minutes = Math.max(0, Math.floor((now - timestamp) / 60000));
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor(minutes / 60) % 24;
  return `${days ? `${days} д ` : ""}${hours} год ${minutes % 60} хв`;
}
const ALL_DEALERS_VALUE = "__ALL__";
const isDealerGuid = (value) => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value || "");
const DEALER_GROUP_VALUES = {
  dealers: "__GROUP__DEALERS",
  ourCompany: "__GROUP__OUR_COMPANY",
  branches: "__GROUP__BRANCHES",
};

const PENDING_ADVANCE_PAYMENTS_KEY = "pending_advance_payments_v1";
const PENDING_ADVANCE_PAYMENT_TTL = 30 * 60 * 1000;

const applyPendingOrderPayments = (sourceCalculations) => {
  let pendingItems = [];
  try {
    const stored = JSON.parse(localStorage.getItem(PENDING_ADVANCE_PAYMENTS_KEY) || "[]");
    pendingItems = (Array.isArray(stored) ? stored : []).filter(
      (item) => Date.now() - Number(item?.createdAt || 0) < PENDING_ADVANCE_PAYMENT_TTL,
    );
    localStorage.setItem(PENDING_ADVANCE_PAYMENTS_KEY, JSON.stringify(pendingItems));
  } catch {
    return sourceCalculations;
  }

  return (sourceCalculations || []).map((calculation) => {
    const scope = String(calculation?.dealerId || "").trim().toLowerCase();
    const targets = pendingItems
      .filter((item) => String(item?.contractorGuid || "").trim().toLowerCase() === scope)
      .flatMap((item) => item.orders || []);
    if (!targets.length) return calculation;

    const orders = (calculation.orders || []).map((order) => {
      const orderId = String(order?.idGuid || "").trim().toLowerCase();
      const matchingTargets = targets.filter(
        (target) => String(target?.orderId || "").trim().toLowerCase() === orderId,
      );
      if (!matchingTargets.length) return order;
      const targetPaid = Math.max(
        Number(order.paid || 0),
        ...matchingTargets.map((target) => Number(target.paidAfter ?? (Number(order.amount || 0) - Number(target.debtAfter || 0)))),
      );
      return { ...order, paid: Number(Math.min(Number(order.amount || 0), targetPaid).toFixed(2)) };
    });
    const debt = orders.reduce((sum, order) => sum + Math.max(0, Number(order.amount || 0) - Number(order.paid || 0)), 0);
    return { ...calculation, orders, debt: Number(debt.toFixed(2)) };
  });
};
const DEALER_GROUP_TO_SQL_VALUE = {
  [DEALER_GROUP_VALUES.dealers]: "Дилера",
  [DEALER_GROUP_VALUES.ourCompany]: 'ТОВ "Наша фірма"',
  [DEALER_GROUP_VALUES.branches]: "Філіали",
};
const DEALER_GROUP_OPTIONS = [
  { value: DEALER_GROUP_VALUES.dealers, label: "Дилера" },
  { value: DEALER_GROUP_VALUES.ourCompany, label: "Наша фірма" },
  { value: DEALER_GROUP_VALUES.branches, label: "Філіали" },
];

const getLocalDateString = (dateValue = new Date()) => {
  const year = dateValue.getFullYear();
  const month = String(dateValue.getMonth() + 1).padStart(2, "0");
  const day = String(dateValue.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
};

const getMonthDateRange = (yearValue, monthValue) => {
  const year = Number(yearValue);
  const month = Number(monthValue);

  const firstDay = new Date(year, month - 1, 1);
  const lastDay = new Date(year, month, 0);

  return {
    dateFrom: getLocalDateString(firstDay),
    dateTo: getLocalDateString(lastDay),
  };
};

const getDefaultDateRange = () => {
  const now = new Date();

  return {
    dateFrom: getLocalDateString(
      new Date(now.getFullYear(), now.getMonth(), 1),
    ),
    dateTo: getLocalDateString(now),
  };
};

const isValidDateRange = (dateFrom, dateTo) => {
  if (!dateFrom || !dateTo) return false;

  const from = new Date(`${dateFrom}T00:00:00`);
  const to = new Date(`${dateTo}T00:00:00`);

  return (
    !Number.isNaN(from.getTime()) &&
    !Number.isNaN(to.getTime()) &&
    from <= to
  );
};

const AdminPortalOriginal = () => {
  const { dealerGuid, setDealerGuid, isAdmin, role } = useDealerContext({ allowGroups: true });
  const { register, cancelAll } = useCancelAllRequests();
  const { t } = useTranslation();
  const location = useLocation();
  const [restoredPeriod] = useState(() => readOrderReportPeriod(location.search));
  const navigate = useNavigate();
  const [calculationsData, setCalculationsData] = useState([]);

  const [filter, setFilter] = useState({
    status: "Всі",
    month: restoredPeriod?.month || 0,
    name: "",
  });

  const [selectedYear, setSelectedYear] = useState(
    restoredPeriod?.year || String(new Date().getFullYear()),
  );

  const [allDealersDateMode, setAllDealersDateMode] = useState(restoredPeriod?.mode === "period" ? "range" : "month");

  const [singleDealerDateMode, setSingleDealerDateMode] = useState(restoredPeriod?.mode || "year");

  const [singleDealerDateFrom, setSingleDealerDateFrom] = useState(
    restoredPeriod?.dateFrom || `${new Date().getFullYear()}-01-01`,
  );
  const [singleDealerDateTo, setSingleDealerDateTo] = useState(
    restoredPeriod?.dateTo || getLocalDateString(),
  );

  const [appliedSingleDealerDateFrom, setAppliedSingleDealerDateFrom] =
    useState(restoredPeriod?.dateFrom || `${new Date().getFullYear()}-01-01`);
  const [appliedSingleDealerDateTo, setAppliedSingleDealerDateTo] =
    useState(restoredPeriod?.dateTo || `${new Date().getFullYear()}-12-31`);
  const [appliedSingleDealerMode, setAppliedSingleDealerMode] =
    useState(restoredPeriod?.mode || "year");
  const [appliedSingleDealerYear, setAppliedSingleDealerYear] =
    useState(restoredPeriod?.year || String(new Date().getFullYear()));

  const previousDealerGuidRef = useRef(dealerGuid);
  const silentOrdersRefreshRef = useRef(false);

  const defaultDateRange = useMemo(() => restoredPeriod || getDefaultDateRange(), [restoredPeriod]);

  const [dateFrom, setDateFrom] = useState(defaultDateRange.dateFrom);
  const [dateTo, setDateTo] = useState(defaultDateRange.dateTo);

  const [appliedDateFrom, setAppliedDateFrom] = useState(
    defaultDateRange.dateFrom,
  );
  const [appliedDateTo, setAppliedDateTo] = useState(
    defaultDateRange.dateTo,
  );

  const [dateRangeError, setDateRangeError] = useState("");

  const [loading, setLoading] = useState(true);
  const [measurementTargetError, setMeasurementTargetError] = useState("");
  const [reloading, setReloading] = useState(false);
  const [ordersRefreshVersion, setOrdersRefreshVersion] = useState(0);

  const [expandedCalcIds, setExpandedCalcIds] = useState(() => new Set());
  const [expandedOrder, setExpandedOrder] = useState(null);

  const refreshCurrentOrders = useCallback(() => {
    silentOrdersRefreshRef.current = true;
    setOrdersRefreshVersion((version) => version + 1);
  }, []);

  const handleOrderPaymentSuccess = useCallback(({ orderIdGuid, amount, paidAfter, debtAfter, contractId, contractorGuid, balanceAfter }) => {
    const normalizedOrderId = String(orderIdGuid || "").trim().toLowerCase();
    const paymentAmount = Number(amount || 0);

    if (!normalizedOrderId || paymentAmount <= 0) return;

    try {
      const stored = JSON.parse(localStorage.getItem(PENDING_ADVANCE_PAYMENTS_KEY) || "[]");
      const pendingItems = (Array.isArray(stored) ? stored : []).filter(
        (item) => Date.now() - Number(item?.createdAt || 0) < PENDING_ADVANCE_PAYMENT_TTL,
      );
      pendingItems.push({
        contractorGuid: String(contractorGuid || "").trim().toLowerCase(),
        contractId: String(contractId || "").trim(),
        balanceAfter: Number.isFinite(Number(balanceAfter)) ? Number(balanceAfter) : null,
        orders: [{
          orderId: normalizedOrderId,
          paidAfter: Number(paidAfter || 0),
          debtAfter: Number(debtAfter || 0),
        }],
        createdAt: Date.now(),
      });
      localStorage.setItem(PENDING_ADVANCE_PAYMENTS_KEY, JSON.stringify(pendingItems));
    } catch {
      // The current React state is still updated below.
    }

    setCalculationsData((previous) =>
      previous.map((calculation) => {
        let appliedAmount = 0;
        const orders = (calculation.orders || []).map((order) => {
          if (String(order?.idGuid || "").trim().toLowerCase() !== normalizedOrderId) {
            return order;
          }

          const orderAmount = Number(order.amount || 0);
          const currentPaid = Number(order.paid || 0);
          const nextPaid = Math.min(orderAmount, currentPaid + paymentAmount);
          appliedAmount = Math.max(0, nextPaid - currentPaid);

          return { ...order, paid: Number(nextPaid.toFixed(2)) };
        });

        if (appliedAmount <= 0) return calculation;

        return {
          ...calculation,
          orders,
          debt: Number(Math.max(0, Number(calculation.debt || 0) - appliedAmount).toFixed(2)),
        };
      }),
    );
  }, []);

  const toggleOrder = useCallback((id) => {
    setExpandedOrder((previous) => (previous === id ? null : id));
  }, []);

  const [isCalcModalOpen, setIsCalcModalOpen] = useState(false);
  const [editingCalculation, setEditingCalculation] = useState(null);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const [displayLimit, setDisplayLimit] = useState(ITEMS_PER_LOAD);
  const [sortDirection, setSortDirection] = useState("newest");
  const canViewStatusTiming = Boolean(role) && !["customer", "dealer", "internal_dealer"].includes(role);

  const windowWidth = useWindowWidth();
  const isMobile = windowWidth < 1024;

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const search = params.get("search") || "";
    const from = params.get("date_from");
    const to = params.get("date_to");
    if (!search && !from && !to) return;
    setFilter({ status: "Всі", name: search, month: 0 });
    const linkedDealer = params.get("contractor_guid");
    if (isAdmin && isDealerGuid(linkedDealer)) setDealerGuid(linkedDealer);
    if (isValidDateRange(from, to)) {
      setDateFrom(from); setDateTo(to);
      setAppliedDateFrom(from); setAppliedDateTo(to);
      setAllDealersDateMode("range");
      setSingleDealerDateFrom(from); setSingleDealerDateTo(to);
      setAppliedSingleDealerDateFrom(from); setAppliedSingleDealerDateTo(to);
      setSingleDealerDateMode("period"); setAppliedSingleDealerMode("period");
    }
  }, [location.search, isAdmin, setDealerGuid]);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const dealerId = params.get("measurement_dealer");
    setMeasurementTargetError("");
    if (!dealerId || isDealerGuid(params.get("contractor_guid"))) return;
    const controller = new AbortController();
    setLoading(true);
    setCalculationsData([]);
    axiosInstance.get("/order/measurement-target/", {
      params: { measurement_dealer: dealerId }, signal: controller.signal,
    }).then(({ data }) => {
      if (controller.signal.aborted) return;
      if (!isDealerGuid(data.contractor_guid)) throw new Error("Не визначено контрагента заміру.");
      params.set("contractor_guid", data.contractor_guid);
      if (!isValidDateRange(params.get("date_from"), params.get("date_to"))) {
        const year = new Date().getFullYear();
        params.set("date_from", `${year}-01-01`);
        params.set("date_to", `${year}-12-31`);
      }
      navigate({ pathname: location.pathname, search: params.toString() }, { replace: true });
    }).catch((error) => {
      if (controller.signal.aborted) return;
      setMeasurementTargetError(error.response?.data?.detail || error.message || "Не вдалося визначити дилера заміру.");
      setLoading(false);
    });
    return () => controller.abort();
  }, [location.pathname, location.search, navigate]);

  const clearLinkedFilters = () => {
    const params = new URLSearchParams(location.search);
    ["search", "measurement_dealer", "contractor_guid", "expand"].forEach((key) => params.delete(key));
    navigate({ pathname: location.pathname, search: params.toString() }, { replace: true });
    setFilter((previous) => ({ ...previous, name: "", status: "Всі" }));
  };
  const currentMonth = Number(kyivCalendarDate().slice(5, 7));

  const currentYear = Number(kyivCalendarDate().slice(0, 4));

  const yearIcon = "/assets/icons/YearIcon.png";
  const plusIcon = "/assets/icons/PlusIcon.png";
  const searchIcon = "/assets/icons/SearchIcon.png";
  const allCalcIcon = "/assets/icons/AllCalcIcon.png";
  const newCalcIcon = "/assets/icons/NewCalcIcon.png";
  const processingIcon = "/assets/icons/InProcessingIcon.png";
  const waitingForPaymentIcon =
    "/assets/icons/WaitingForPaymentIcon.png";
  const waitingForConfirmIcon =
    "/assets/icons/WaitingForConfirmIcon.png";
  const confirmedIcon = "/assets/icons/ConfirmedIcon.png";
  const factoryIcon = "/assets/icons/FactoringIcon.png";
  const finishedIcon = "/assets/icons/FinishedIcon.png";
  const deliveredIcon = "/assets/icons/DeliveredIcon.png";
  const canceledCalcIcon = "/assets/icons/CancelCalc.png";
  const filterIcon = "/assets/icons/FiltersIcon.png";
  const closeIcon = "/assets/icons/CloseButton.png";

  const isAllDealers =
    isAdmin &&
    (
      dealerGuid === ALL_DEALERS_VALUE ||
      Object.hasOwn(DEALER_GROUP_TO_SQL_VALUE, dealerGuid)
    );

  useOrderPeriodDailyReset(() => {
    const today = kyivCalendarDate();
    const year = today.slice(0, 4);
    const month = Number(today.slice(5, 7));
    const monthStart = `${year}-${today.slice(5, 7)}-01`;
    setSelectedYear(year);
    setAllDealersDateMode("month");
    setDateFrom(monthStart); setDateTo(today);
    setAppliedDateFrom(monthStart); setAppliedDateTo(today);
    setSingleDealerDateMode("year"); setAppliedSingleDealerMode("year");
    setSingleDealerDateFrom(`${year}-01-01`); setSingleDealerDateTo(today);
    setAppliedSingleDealerDateFrom(`${year}-01-01`); setAppliedSingleDealerDateTo(`${year}-12-31`);
    setAppliedSingleDealerYear(year);
    setFilter(previous => ({ ...previous, month: isAllDealers ? month : 0 }));
    setDateRangeError("");
    setOrdersRefreshVersion(version => version + 1);
    const params = new URLSearchParams(location.search);
    ["date_from", "date_to", "year", "month"].forEach(key => params.delete(key));
    if (params.toString() !== location.search.replace(/^\?/, "")) {
      navigate({ pathname: location.pathname, search: params.toString(), hash: location.hash }, { replace: true });
    }
  });

  const canUseDealerGroups =
    role === "admin" || role === "director";

  const appliedDealerGroup = useMemo(
    () => (
      canUseDealerGroups
        ? DEALER_GROUP_TO_SQL_VALUE[dealerGuid] || undefined
        : undefined
    ),
    [canUseDealerGroups, dealerGuid],
  );

  useEffect(() => {
    if (
      !canUseDealerGroups &&
      Object.hasOwn(DEALER_GROUP_TO_SQL_VALUE, dealerGuid)
    ) {
      setDealerGuid(ALL_DEALERS_VALUE);
    }
  }, [canUseDealerGroups, dealerGuid, setDealerGuid]);

  const availableYears = useMemo(() => {
    const startYear = 2024;
    const years = [];

    for (let year = currentYear; year >= startYear; year -= 1) {
      years.push(String(year));
    }

    return years;
  }, [currentYear]);

  const getFilteredItems = useCallback(
    (status, month, name, data = []) => {
      let result = [...data];

      if (status && status !== "Всі") {
        result = result.filter((calc) => {
          const orders = calc.orders || [];

          if (orders.length === 0) {
            return status === (calc.status || "Новий");
          }

          return orders.some(
            (order) => order.status === status,
          );
        });
      }

      /*
       * Для всіх дилерів сервер уже повертає тільки потрібний
       * місяць або довільний період. Повторно фільтрувати
       * місяць на клієнті не потрібно.
       */
      if (!isAllDealers && month !== 0) {
        result = result.filter((calc) => {
          if (!calc.dateRaw) return false;

          const date = new Date(calc.dateRaw);

          return (
            !Number.isNaN(date.getTime()) &&
            date.getMonth() + 1 === month
          );
        });
      }

      const query = String(name || "")
        .toLowerCase()
        .trim();

      if (query) {
        result = result.filter(
          (calc) =>
            String(calc.measurementNumber || "").toLowerCase().includes(query) ||
            [calc.oneCNumber, calc.dealerNumber].some(value => String(value || "").toLowerCase().includes(query)) ||
            String(calc.number || "")
              .toLowerCase()
              .includes(query) ||
            String(
              calc.dealer || calc.organizationName || "",
            )
              .toLowerCase()
              .includes(query) ||
            String(calc.authorName || "").toLowerCase().includes(query) ||
            matchesCalculationComment(calc, query) ||
            (calc.orders || []).some((order) =>
              matchesOrderNumber(order.number, query),
            ),
        );
      }

      return result;
    },
    [isAllDealers],
  );

  useEffect(() => {
    if (!isAdmin) return;
    const params = new URLSearchParams(location.search);
    const linkedDealer = params.get("contractor_guid");
    if (isDealerGuid(linkedDealer)) {
      if (String(dealerGuid).toLowerCase() !== linkedDealer.toLowerCase()) setDealerGuid(linkedDealer);
      return;
    }
    if (params.has("measurement_dealer")) return;
    if (!dealerGuid) setDealerGuid(ALL_DEALERS_VALUE);
  }, [isAdmin, dealerGuid, location.search, setDealerGuid]);

  useEffect(() => {
    if (!isAllDealers) return;

    setFilter((previous) => {
      if (previous.month !== 0) return previous;

      return {
        ...previous,
        month: currentMonth,
      };
    });
  }, [isAllDealers, currentMonth]);


  const applyAllDealersMonth = useCallback(() => {
    const month = filter.month || currentMonth;
    const range = getMonthDateRange(selectedYear, month);

    setDateRangeError("");
    setAppliedDateFrom(range.dateFrom);
    setAppliedDateTo(range.dateTo);
    setDisplayLimit(ITEMS_PER_LOAD);
  }, [filter.month, currentMonth, selectedYear]);

  const applyDateRange = useCallback(() => {
    if (!dateFrom || !dateTo) {
      setDateRangeError("Оберіть обидві дати.");
      return;
    }

    if (!isValidDateRange(dateFrom, dateTo)) {
      setDateRangeError(
        "Дата початку не може бути більшою за дату завершення.",
      );
      return;
    }

    setDateRangeError("");
    saveOrderReportPeriod({ mode: "period", year: dateFrom.slice(0, 4), month: 0, dateFrom, dateTo });
    setAppliedDateFrom(dateFrom);
    setAppliedDateTo(dateTo);
    setDisplayLimit(ITEMS_PER_LOAD);
  }, [dateFrom, dateTo]);

  const handleDateModeChange = useCallback(
    (mode) => {
      setAllDealersDateMode(mode);
      setDateRangeError("");
      setDisplayLimit(ITEMS_PER_LOAD);

      if (mode === "range") {
        saveOrderReportPeriod({ mode: "period", year: appliedDateFrom.slice(0, 4), month: 0, dateFrom: appliedDateFrom, dateTo: appliedDateTo });
        setDateFrom(appliedDateFrom);
        setDateTo(appliedDateTo);
      }
    },
    [
      filter.month,
      currentMonth,
      selectedYear,
      appliedDateFrom,
      appliedDateTo,
    ],
  );


  const applySingleDealerPeriod = useCallback(() => {
    if (!singleDealerDateFrom || !singleDealerDateTo) {
      setDateRangeError("Оберіть обидві дати.");
      return;
    }

    if (
      !isValidDateRange(
        singleDealerDateFrom,
        singleDealerDateTo,
      )
    ) {
      setDateRangeError(
        "Дата початку не може бути більшою за дату завершення.",
      );
      return;
    }

    setDateRangeError("");
    saveOrderReportPeriod({ mode: "period", year: singleDealerDateFrom.slice(0, 4), month: 0, dateFrom: singleDealerDateFrom, dateTo: singleDealerDateTo });
    setAppliedSingleDealerMode("period");
    setAppliedSingleDealerDateFrom(singleDealerDateFrom);
    setAppliedSingleDealerDateTo(singleDealerDateTo);
    setFilter((previous) => ({
      ...previous,
      month: 0,
    }));
    setDisplayLimit(ITEMS_PER_LOAD);
  }, [singleDealerDateFrom, singleDealerDateTo]);

  const handleSingleDealerDateModeChange = useCallback(
    (mode) => {
      setSingleDealerDateMode(mode);
      setDateRangeError("");
      setDisplayLimit(ITEMS_PER_LOAD);

      if (mode === "period") {
        saveOrderReportPeriod({ mode, year: singleDealerDateFrom.slice(0, 4), month: 0, dateFrom: singleDealerDateFrom, dateTo: singleDealerDateTo });
        setFilter((previous) => ({
          ...previous,
          month: 0,
        }));
      }
    },
    [singleDealerDateFrom, singleDealerDateTo],
  );

  const applySingleDealerYear = useCallback(() => {
    setDateRangeError("");
    setAppliedSingleDealerMode("year");
    setAppliedSingleDealerYear(selectedYear);
    setAppliedSingleDealerDateFrom(`${selectedYear}-01-01`);
    setAppliedSingleDealerDateTo(`${selectedYear}-12-31`);
    setDisplayLimit(ITEMS_PER_LOAD);
  }, [selectedYear]);

  useEffect(() => {
    const previousDealerGuid = previousDealerGuidRef.current;

    const switchedFromAllToSingle =
      (
        previousDealerGuid === ALL_DEALERS_VALUE ||
        Object.hasOwn(DEALER_GROUP_TO_SQL_VALUE, previousDealerGuid)
      ) &&
      dealerGuid &&
      dealerGuid !== ALL_DEALERS_VALUE &&
      !Object.hasOwn(DEALER_GROUP_TO_SQL_VALUE, dealerGuid);

    if (switchedFromAllToSingle && allDealersDateMode !== "range" && !isDealerGuid(new URLSearchParams(location.search).get("contractor_guid"))) {
      setSingleDealerDateMode("year");
      setAppliedSingleDealerMode("year");
      setAppliedSingleDealerYear(selectedYear);
      setSingleDealerDateFrom(`${selectedYear}-01-01`);
      setSingleDealerDateTo(`${selectedYear}-12-31`);
      setAppliedSingleDealerDateFrom(`${selectedYear}-01-01`);
      setAppliedSingleDealerDateTo(`${selectedYear}-12-31`);
      setFilter((previous) => ({
        ...previous,
        month: 0,
      }));
      setDateRangeError("");
      setDisplayLimit(ITEMS_PER_LOAD);
    }

    previousDealerGuidRef.current = dealerGuid;
  }, [dealerGuid, selectedYear, location.search, allDealersDateMode]);

  const reloadCalculations = useCallback(async () => {
    cancelAll();

    const controller = register();
    setReloading(true);

    try {
      const now = new Date();
      const year = now.getFullYear();
      const month = now.getMonth() + 1;
      const range = getMonthDateRange(year, month);

      setDealerGuid(ALL_DEALERS_VALUE);
      setSelectedYear(String(year));
      setAllDealersDateMode("month");

      setFilter((previous) => ({
        ...previous,
        month,
      }));

      setDateFrom(range.dateFrom);
      setDateTo(range.dateTo);
      setAppliedDateFrom(range.dateFrom);
      setAppliedDateTo(range.dateTo);
      setDateRangeError("");

      const response = await axiosInstance.get(
        "/order/get_orders_info_all/",
        {
          params: {
            date_from: range.dateFrom,
            date_to: range.dateTo,
          },
          signal: controller.signal,
        },
      );

      if (controller.signal.aborted) return;

      if (response.data?.status === "success") {
        const rawData =
          response.data.data?.calculation || [];

        setCalculationsData(applyPendingOrderPayments(rawData));
        setDisplayLimit(ITEMS_PER_LOAD);
      } else {
        setCalculationsData([]);
      }
    } catch (error) {
      if (
        error.name !== "CanceledError" &&
        error.code !== "ERR_CANCELED"
      ) {
        setCalculationsData([]);
      }
    } finally {
      if (!controller.signal.aborted) {
        setReloading(false);
      }
    }
  }, [
    cancelAll,
    register,
    setDealerGuid,
  ]);

  const requestYear = isAllDealers
    ? selectedYear
    : appliedSingleDealerYear;

  useEffect(() => {
    const linkParams = new URLSearchParams(location.search);
    const linkedDealer = linkParams.get("contractor_guid");
    // Never fall back to an all-dealer request while resolving a measurement link.
    if (linkParams.has("measurement_dealer") && !isDealerGuid(linkedDealer)) return;
    if (isAdmin && isDealerGuid(linkedDealer) && String(dealerGuid).toLowerCase() !== linkedDealer.toLowerCase()) return;
    cancelAll();

    const controller = register();
    const { signal } = controller;
    const isSilentRefresh = silentOrdersRefreshRef.current;
    silentOrdersRefreshRef.current = false;

    const fetchData = async () => {
      if (!isSilentRefresh) {
        setLoading(true);
      }

      try {
        let response;

        if (isAllDealers) {
          if (
            !isValidDateRange(
              appliedDateFrom,
              appliedDateTo,
            )
          ) {
            setCalculationsData([]);
            return;
          }

          response = await axiosInstance.get(
            "/order/get_orders_info_all/",
            {
              params: {
                date_from: appliedDateFrom,
                date_to: appliedDateTo,
                ...(appliedDealerGroup
                  ? { dealer_group: appliedDealerGroup }
                  : {}),
              },
              signal,
            },
          );
        } else if (
          dealerGuid &&
          dealerGuid !== ALL_DEALERS_VALUE &&
          !Object.hasOwn(DEALER_GROUP_TO_SQL_VALUE, dealerGuid)
        ) {
          const params =
            appliedSingleDealerMode === "period"
              ? {
                  date_from: appliedSingleDealerDateFrom,
                  date_to: appliedSingleDealerDateTo,
                  contractor_guid: dealerGuid,
                }
              : {
                  year: appliedSingleDealerYear,
                  contractor_guid: dealerGuid,
                };

          response = await axiosInstance.get(
            "/order/get_orders_info/",
            {
              params,
              signal,
            },
          );
        } else if (isAdmin && !dealerGuid) {
          setCalculationsData([]);
          return;
        } else {
          response = await axiosInstance.get(
            "/order/get_orders_info/",
            {
              params: {
                year: selectedYear,
              },
              signal,
            },
          );
        }

        if (signal.aborted) return;

        if (response.data?.status === "success") {
          const rawData =
            response.data.data?.calculation || [];

          setCalculationsData(applyPendingOrderPayments(rawData));
        } else {
          setCalculationsData([]);
        }
      } catch (error) {
        if (
          error.name !== "CanceledError" &&
          error.code !== "ERR_CANCELED"
        ) {
          setCalculationsData([]);
        }
      } finally {
        if (!signal.aborted) {
          if (!isSilentRefresh) {
            setLoading(false);
          }
          setDisplayLimit(ITEMS_PER_LOAD);
        }
      }
    };

    fetchData();

    return () => {
      controller.abort();
    };

    /*
     * cancelAll і register не додаємо в залежності.
     * Якщо useCancelAllRequests повертає нові функції
     * після кожного рендера, це створює цикл GET-запитів.
     */
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    requestYear,
    dealerGuid,
    isAdmin,
    isAllDealers,
    appliedDealerGroup,
    appliedDateFrom,
    appliedDateTo,
    appliedSingleDealerMode,
    appliedSingleDealerYear,
    appliedSingleDealerDateFrom,
    appliedSingleDealerDateTo,
    ordersRefreshVersion,
    location.search,
  ]);

  const filteredItems = useMemo(() => {
    const dealer = new URLSearchParams(location.search).get("measurement_dealer");
    return getFilteredItems(
      filter.status,
      filter.month,
      filter.name,
      calculationsData,
    ).filter(
      (calc) => !dealer || String(calc.measurementDealerId) === dealer,
    );
  }, [
    filter.status,
    filter.month,
    filter.name,
    calculationsData,
    getFilteredItems,
    location.search,
  ]);

  useEffect(() => {
    setDisplayLimit(ITEMS_PER_LOAD);
  }, [filteredItems]);

  const [statusClock, setStatusClock] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setStatusClock(Date.now()), 60000);
    return () => clearInterval(timer);
  }, []);

  const { statusSummary, earliestByStatus } = useMemo(() => {
    const summary = {
      Всі: 0,
      Новий: 0,
      "Замірник": 0,
      "В обробці": 0,
      "Очікуємо оплату": 0,
      Підтверджений: 0,
      "Очікуємо підтвердження": 0,
      "У виробництві": 0,
      Готовий: 0,
      Відвантажений: 0,
      Відмова: 0,
    };

    const earliest = {};
    const trackEarliest = (status, date) => {
      if (!DATED_ORDER_STATUSES.has(status)) return;
      const timestamp = orderTimestamp(date);
      if (Number.isFinite(timestamp) && (earliest[status] === undefined || timestamp < earliest[status])) {
        earliest[status] = timestamp;
      }
    };

    calculationsData.forEach((calc) => {
      const orders = calc.orders || [];

      summary.Всі += orders.length || 1;

      if (orders.length === 0) {
        const calculationStatus = calc.status || "Новий";
        if (summary[calculationStatus] !== undefined) {
          summary[calculationStatus] += 1;
          const useCreationDate = ["Новий", "В обробці"].includes(calculationStatus);
          trackEarliest(calculationStatus, useCreationDate ? calc.dateRaw ?? calc.date : calc.statusSince);
        }
      }

      orders.forEach((order) => {
        if (
          order.status &&
          summary[order.status] !== undefined
        ) {
          summary[order.status] += 1;
          const statusSince = order.statusSince ?? (
            order.status === "Очікуємо оплату" ? order.awaitingPaymentSince : null
          );
          trackEarliest(order.status, order.status === "В обробці"
            ? order.createDate ?? order.dateRaw ?? order.date
            : statusSince);
        }
      });
    });

    return { statusSummary: summary, earliestByStatus: earliest };
  }, [calculationsData]);

  const monthSummary = useMemo(() => {
    const summary = {};

    for (let month = 1; month <= 12; month += 1) {
      summary[month] = 0;
    }

    calculationsData.forEach((calc) => {
      if (!calc.dateRaw) return;

      const date = new Date(calc.dateRaw);

      if (Number.isNaN(date.getTime())) return;

      summary[date.getMonth() + 1] += 1;
    });

    return summary;
  }, [calculationsData]);

  const handleStatusClick = (status) => {
    setFilter((previous) => ({
      ...previous,
      status,
    }));
    setDisplayLimit(ITEMS_PER_LOAD);
  };

  const handleDeleteSuccess = useCallback((id) => {
    setCalculationsData((previous) =>
      previous.filter((item) => item.id !== id),
    );

  }, []);

  const handleEditCalculation = useCallback((calculation) => {
    setEditingCalculation(calculation);
    setIsCalcModalOpen(true);
  }, []);

  const handleOpenCreateCalculation = useCallback(() => {
    setEditingCalculation(null);
    setIsCalcModalOpen(true);
  }, []);

  const selectMonth = (year, month) => {
    saveOrderReportPeriod(orderMonthPeriod(year, month));
    setSelectedYear(year);
    setFilter((previous) => ({ ...previous, month }));
    setDateRangeError("");
    if (isAllDealers) {
      const range = getMonthDateRange(year, month);
      setAppliedDateFrom(range.dateFrom);
      setAppliedDateTo(range.dateTo);
    } else {
      setAppliedSingleDealerMode("year");
      setAppliedSingleDealerYear(year);
      setAppliedSingleDealerDateFrom(`${year}-01-01`);
      setAppliedSingleDealerDateTo(`${year}-12-31`);
    }
    setDisplayLimit(ITEMS_PER_LOAD);
  };

  const handleSearchChange = (event) => {
    const name = event.target.value;

    setFilter((previous) => ({
      ...previous,
      name,
    }));

    setDisplayLimit(ITEMS_PER_LOAD);
  };

  const handleClearSearch = () => {
    clearLinkedFilters();
    setFilter((previous) => ({
      ...previous,
      name: "",
    }));

    setDisplayLimit(ITEMS_PER_LOAD);
  };

  const handleLoadMore = () => {
    setDisplayLimit(
      (previous) => previous + ITEMS_PER_LOAD,
    );
  };

  const sortedItems = useMemo(
    () =>
      [...filteredItems].sort(
        (first, second) => {
          const byStatus = canViewStatusTiming && sortDirection.startsWith("status-");
          const dateFor = (calculation) => {
            if (!byStatus) return orderTimestamp(calculation.dateRaw ?? calculation.date);
            const dates = (calculation.orders || []).map(order => orderTimestamp(
              order.statusSince ?? (order.status === "Очікуємо оплату" ? order.awaitingPaymentSince : null),
            )).filter(Number.isFinite);
            if (dates.length) return Math.max(...dates);
            if ((calculation.orders || []).length === 0 && (calculation.status || "Новий") === "Новий") {
              return orderTimestamp(calculation.dateRaw ?? calculation.date);
            }
            return orderTimestamp(calculation.statusSince);
          };
          const firstDate = dateFor(first);
          const secondDate = dateFor(second);
          if (!Number.isFinite(firstDate)) return Number.isFinite(secondDate) ? 1 : 0;
          if (!Number.isFinite(secondDate)) return -1;
          return sortDirection.endsWith("oldest") ? firstDate - secondDate : secondDate - firstDate;
        },
      ),
    [filteredItems, sortDirection, canViewStatusTiming],
  );

  const delivery = useDeliveries(sortedItems, calculationsData);
  const deliveryFilteredItems = delivery.filteredCalculations;
  const itemsToShow = deliveryFilteredItems.slice(0, displayLimit);
  const deliveryVisibleIds = itemsToShow.map((calc) => calc.id).join(",");
  useEffect(() => {
    if (!delivery.enabled) return;
    setExpandedCalcIds((previous) => new Set([...previous, ...itemsToShow.map((calc) => calc.id)]));
  }, [delivery.enabled, delivery.date, deliveryVisibleIds]);

  useEffect(() => {
    if (new URLSearchParams(location.search).get("expand") !== "1") return;
    setExpandedCalcIds((previous) => new Set([...previous, ...itemsToShow.map((calc) => calc.id)]));
  }, [location.search, deliveryVisibleIds]);

  const areAllVisibleCalculationsExpanded =
    itemsToShow.length > 0 &&
    itemsToShow.every((calc) => expandedCalcIds.has(calc.id));

  const toggleCalc = useCallback((id) => {
    setExpandedCalcIds((previous) => {
      const next = new Set(previous);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }, []);

  const toggleAllVisibleCalculations = useCallback(() => {
    setExpandedCalcIds((previous) => {
      const next = new Set(previous);
      const shouldCollapse = itemsToShow.every((calc) => next.has(calc.id));

      itemsToShow.forEach((calc) => {
        if (shouldCollapse) {
          next.delete(calc.id);
        } else {
          next.add(calc.id);
        }
      });

      return next;
    });
  }, [itemsToShow]);
  const showLoadMoreButton =
    deliveryFilteredItems.length > displayLimit;

  const nextLoadCount = Math.min(
    ITEMS_PER_LOAD,
    deliveryFilteredItems.length - displayLimit,
  );

  const remainingItems =
    deliveryFilteredItems.length - displayLimit;

  if (measurementTargetError) {
    return <div className="no-data column align-center p-6" role="alert"><p>{measurementTargetError}</p><button type="button" onClick={() => window.location.reload()}>Спробувати ще раз</button></div>;
  }

  if (loading || reloading) {
    return (
      <div className="loading-spinner-wrapper">
        <div className="loading-spinner" />

        <div className="loading-text">
          {reloading
            ? t("portal_calc.ui.reloading")
            : t("portal_calc.ui.loading")}
        </div>
      </div>
    );
  }

  return (
    <div className="column portal-body portal-orders-page">
      <div
        className="content-summary row w-100"
        style={{ justifyContent: "center" }}
      >
        <div className="by-month-pagination-wrapper row gap-4">
          <div className="pagination-container w-100 row items-center gap-2">
          <div
            className="mobile-sidebar-toggle mr-1"
            onClick={() => setIsSidebarOpen(true)}
          >
            <img
              src={filterIcon}
              alt=""
              className="align-center mr-1 min-w-[20px] h-[20px]"
            />
          </div>

          {isAllDealers ? (
            <div className="date-filter-mode-switch row">
              <button
                type="button"
                className={`date-filter-mode-button ${
                  allDealersDateMode === "month"
                    ? "active"
                    : ""
                }`}
                onClick={() =>
                  handleDateModeChange("month")
                }
              >
                Місяць
              </button>

              <button
                type="button"
                className={`date-filter-mode-button ${
                  allDealersDateMode === "range"
                    ? "active"
                    : ""
                }`}
                onClick={() =>
                  handleDateModeChange("range")
                }
              >
                Період
              </button>
            </div>
          ) : (
            <div className="date-filter-mode-switch row">
              <button
                type="button"
                className={`date-filter-mode-button ${
                  singleDealerDateMode === "year"
                    ? "active"
                    : ""
                }`}
                onClick={() =>
                  handleSingleDealerDateModeChange("year")
                }
              >
                Рік
              </button>

              <button
                type="button"
                className={`date-filter-mode-button ${
                  singleDealerDateMode === "period"
                    ? "active"
                    : ""
                }`}
                onClick={() =>
                  handleSingleDealerDateModeChange("period")
                }
              >
                Період
              </button>
            </div>
          )}

          {((isAllDealers &&
            allDealersDateMode === "month") ||
            (!isAllDealers &&
              singleDealerDateMode === "year")) && (
            <OrderMonthPicker year={isAllDealers ? selectedYear : appliedSingleDealerYear}
              month={isAllDealers ? filter.month || currentMonth : filter.month} years={availableYears}
              counts={isAllDealers ? undefined : monthSummary} allowYear={!isAllDealers} onSelect={selectMonth} />
          )}

          {!isAllDealers &&
            singleDealerDateMode === "period" && (
              <div className="date-filter-inline">
                <div className="date-filter-top-row">
                  <div className="date-period-fields">
                    <OrderFilterYear year={singleDealerDateFrom.slice(0, 4)} years={availableYears} onChange={(year) => {
                      setSingleDealerDateFrom(`${year}-01-01`);
                      setSingleDealerDateTo(`${year}-12-31`);
                    }} />
                    <label className="date-period-field">
                      <span>З</span>
                      <input
                        type="date"
                        className="date-period-input"
                        value={singleDealerDateFrom}
                        max={singleDealerDateTo || undefined}
                        onChange={(event) => {
                          const value = event.target.value;
                          setSingleDealerDateFrom(value);
                          if (
                            value &&
                            singleDealerDateTo &&
                            value > singleDealerDateTo
                          ) {
                            setSingleDealerDateTo(value);
                          }
                          setDateRangeError("");
                        }}
                      />
                    </label>

                    <label className="date-period-field">
                      <span>По</span>
                      <input
                        type="date"
                        className="date-period-input"
                        value={singleDealerDateTo}
                        min={singleDealerDateFrom || undefined}
                        onChange={(event) => {
                          setSingleDealerDateTo(
                            event.target.value,
                          );
                          setDateRangeError("");
                        }}
                      />
                    </label>
                  </div>

                  <button
                    type="button"
                    className="date-filter-search-button"
                    onClick={applySingleDealerPeriod}
                    disabled={
                      loading ||
                      reloading ||
                      !singleDealerDateFrom ||
                      !singleDealerDateTo ||
                      !isValidDateRange(
                        singleDealerDateFrom,
                        singleDealerDateTo,
                      )
                    }
                  >
                    <FaSearch className="date-filter-search-icon" />
                    <span className="date-filter-search-text">
                      {reloading
                        ? t("portal_calc.ui.searching", {
                            defaultValue: "Пошук...",
                          })
                        : t("portal_calc.ui.search", {
                            defaultValue: "Пошук",
                          })}
                    </span>
                  </button>
                </div>

                {dateRangeError && (
                  <div className="date-filter-bottom-row">
                    <span className="date-range-error">
                      {dateRangeError}
                    </span>
                  </div>
                )}
              </div>
            )}

          {isAllDealers &&
            allDealersDateMode === "range" && (
              <div className="date-filter-inline">
                <div className="date-filter-top-row">
                  <div className="date-period-fields">
                    <OrderFilterYear year={dateFrom.slice(0, 4)} years={availableYears} onChange={(year) => {
                      setDateFrom(`${year}-01-01`);
                      setDateTo(`${year}-12-31`);
                    }} />
                    <label className="date-period-field">
                      <span>З</span>

                      <input
                        type="date"
                        className="date-period-input"
                        value={dateFrom}
                        max={dateTo || undefined}
                        onChange={(event) => {
                          setDateFrom(
                            event.target.value,
                          );
                          setDateRangeError("");
                        }}
                      />
                    </label>

                    <label className="date-period-field">
                      <span>По</span>

                      <input
                        type="date"
                        className="date-period-input"
                        value={dateTo}
                        min={dateFrom || undefined}
                        onChange={(event) => {
                          setDateTo(
                            event.target.value,
                          );
                          setDateRangeError("");
                        }}
                      />
                    </label>
                  </div>

                  <button
                    type="button"
                    className="date-filter-search-button"
                    onClick={applyDateRange}
                    disabled={
                      loading ||
                      reloading ||
                      !dateFrom ||
                      !dateTo ||
                      !isValidDateRange(
                        dateFrom,
                        dateTo,
                      )
                    }
                  >
                    <FaSearch className="date-filter-search-icon" />

                    <span className="date-filter-search-text">
                      {reloading
                        ? t(
                            "portal_calc.ui.searching",
                            {
                              defaultValue: "Пошук...",
                            },
                          )
                        : t(
                            "portal_calc.ui.search",
                            {
                              defaultValue: "Пошук",
                            },
                          )}
                    </span>
                  </button>
                </div>

                {dateRangeError && (
                  <div className="date-filter-bottom-row">
                    <span className="date-range-error">
                      {dateRangeError}
                    </span>
                  </div>
                )}
              </div>
            )}
            <label className="orders-date-sort">
              <select aria-label="Сортування за датою" value={sortDirection} onChange={(event) => {
                setSortDirection(event.target.value);
                setDisplayLimit(ITEMS_PER_LOAD);
              }}>
                <option value="newest">Від нових до старих</option>
                <option value="oldest">Від старих до нових</option>
                {canViewStatusTiming && (
                  <optgroup label="За датою зміни статусу">
                    <option value="status-newest">Зміна статусу · новіші</option>
                    <option value="status-oldest">Зміна статусу · старіші</option>
                  </optgroup>
                )}
              </select>
            </label>
        </div>
        </div>
      </div>

      <div className="content-wrapper row w-100 h-100">
        <div className="row h-100 max-w-[1334px] w-100">
          {isSidebarOpen && (
            <div
              className="fixed inset-0 !z-[10001] min-[1260px]:hidden transition-opacity"
              style={{
                backgroundColor:
                  "color-mix(in srgb, var(--header-profile-bg), transparent 60%)",
              }}
              onClick={() => setIsSidebarOpen(false)}
            />
          )}

          <div
            className={`content-filter column ${
              isSidebarOpen ? "open" : "closed"
            }`}
          >
            {isSidebarOpen && (
              <div className="sidebar-header row ai-center jc-space-between min-[1260px]:!hidden">
                <span>
                  {t("portal_calc.ui.filters")}
                </span>

                <button
                  type="button"
                  onClick={() => setIsSidebarOpen(false)}
                  className="hover:opacity-70 transition-opacity"
                >
                  <img src={closeIcon} alt="" />
                </button>
              </div>
            )}

            <OrderSearchAllDates matchCount={filteredItems.length} loading={loading || reloading} number={filter.name} data={calculationsData} selection={filter} onSelection={setFilter} onResults={setCalculationsData}>
              <input
                type="text"
                className="search-orders w-full pl-10 pr-4 py-2 border rounded-md"
                placeholder={t(
                  "portal_calc.ui.search_placeholder",
                )}
                value={filter.name}
                onChange={handleSearchChange}
              />

              {!!filter.name && (
                <span
                  className="icon icon-cancel2 clear-search"
                  title="Очистити пошук"
                  onClick={handleClearSearch}
                />
              )}

            </OrderSearchAllDates>



            {isAdmin && (
              <ul className="buttons mt-2">
                <li>
                  <div className="dealer-select-wrapper text-[#44403E]">
                    <DealerSelectWithAll
                      value={dealerGuid}
                      onChange={(value) => { clearLinkedFilters(); setDealerGuid(value); }}
                      extraOptions={
                        canUseDealerGroups
                          ? DEALER_GROUP_OPTIONS
                          : []
                      }
                    />
                  </div>
                </li>
              </ul>
            )}

            <ul className="buttons">
              <li
                className="btn-add-calc"
                onClick={handleOpenCreateCalculation}
              >
                <img
                  src={plusIcon}
                  alt="+"
                  className="align-center mr-2"
                />

                <div className="text-center text-[#44403F] text-[18px] font-bold font-['Inter'] uppercase">
                  {t(
                    "portal_calc.ui.new_calculation",
                  )}
                </div>
              </li>
            </ul>

            <div className="orders-list-controls">
            <button
              type="button"
              className="orders-expand-all-button"
              onClick={toggleAllVisibleCalculations}
              disabled={itemsToShow.length === 0}
              aria-expanded={areAllVisibleCalculationsExpanded}
            >
              <span
                className={
                  areAllVisibleCalculationsExpanded
                    ? "icon icon-chevron-up"
                    : "icon icon-chevron-down"
                }
              />
              <span>
                {areAllVisibleCalculationsExpanded
                  ? "Згорнути всі"
                  : "Розгорнути всі"}
              </span>
            </button>
            <DeliveriesControl delivery={delivery} loadAdditional={(date) => loadAdditionalDeliveryRows({ aggregate: isAllDealers, contractor: !isAllDealers ? dealerGuid : undefined,
      dealerGroup: isAllDealers ? appliedDealerGroup : undefined,
      year: isAllDealers ? selectedYear : appliedSingleDealerYear,
      dateFrom: isAllDealers ? appliedDateFrom : appliedSingleDealerMode === "period" ? appliedSingleDealerDateFrom : undefined,
      dateTo: isAllDealers ? appliedDateTo : appliedSingleDealerMode === "period" ? appliedSingleDealerDateTo : undefined,
      search: filter.name, status: filter.status, month: filter.month }, date)} />
            </div>

            <ul className="filter column align-center h-full overflow-hidden">
              <div
                className="
                  w-full
                  h-full
                  min-h-full
                  bg-[#6B98BF]
                  py-[26px]
                  rounded-tl-[5px]
                  rounded-tr-[20px]
                  rounded-bl-[5px]
                  rounded-br-[20px]
                  overflow-y-auto
                  overflow-x-hidden
                "
              >
                {[
                  {
                    id: "all",
                    label: t(
                      "portal_calc.filter_labels.all",
                    ),
                    icon: allCalcIcon,
                    statusKey: "Всі",
                  },
                  {
                    id: "new",
                    label: t(
                      "portal_calc.filter_labels.new",
                    ),
                    icon: newCalcIcon,
                    statusKey: "Новий",
                  },

                  {
                    id: "processing",
                    label: t("order_status.processing"),
                    icon: processingIcon,
                    statusKey: "В обробці",
                  },
                  {
                    id: "waiting-confirm",
                    label: t(
                      "portal_calc.filter_labels.waiting_confirm",
                    ),
                    icon: waitingForConfirmIcon,
                    statusKey:
                      "Очікуємо підтвердження",
                  },
                  {
                    id: "waiting-payment",
                    label: t(
                      "portal_calc.filter_labels.waiting_payment",
                    ),
                    icon: waitingForPaymentIcon,
                    statusKey: "Очікуємо оплату",
                  },
                  {
                    id: "confirmed",
                    label: t(
                      "portal_calc.filter_labels.confirmed",
                    ),
                    icon: confirmedIcon,
                    statusKey: "Підтверджений",
                  },
                  {
                    id: "production",
                    label: t(
                      "portal_calc.filter_labels.production",
                    ),
                    icon: factoryIcon,
                    statusKey: "У виробництві",
                  },
                  {
                    id: "ready",
                    label: t(
                      "portal_calc.filter_labels.ready",
                    ),
                    icon: finishedIcon,
                    statusKey: "Готовий",
                  },
                  {
                    id: "delivered",
                    label: t(
                      "portal_calc.filter_labels.delivered",
                    ),
                    icon: deliveredIcon,
                    statusKey: "Відвантажений",
                  },
                  {
                    id: "measurement",
                    label: "Замірник",
                    icon: newCalcIcon,
                    statusKey: "Замірник",
                  },
                  {
                    id: "rejected",
                    label: t(
                      "portal_calc.filter_labels.rejected",
                    ),
                    icon: canceledCalcIcon,
                    statusKey: "Відмова",
                  },
                ].map(
                  ({
                    id,
                    label,
                    icon,
                    statusKey,
                  }) => (
                    <li
                      key={id}
                      data-status={statusKey}
                      className={`filter-item text-[#fff] row ${
                        filter.status ===
                        statusKey
                          ? "active"
                          : ""
                      }`}
                      onClick={() => {
                        handleStatusClick(statusKey);
                        if (isSidebarOpen) {
                          setIsSidebarOpen(false);
                        }
                      }}
                    >
                      <img
                        src={icon}
                        alt=""
                        className={`mr-3 object-contain ${
                          filter.status ===
                          statusKey
                            ? "opacity-70"
                            : "brightness-0 invert"
                        }`}
                      />

                      <span className="w-100">
                        {label}
                        {canViewStatusTiming && earliestByStatus[statusKey] !== undefined && (
                          <small className="order-status-since">
                            {statusDateFormat.format(earliestByStatus[statusKey])}
                            {" · "}{statusAge(earliestByStatus[statusKey], statusClock)}
                          </small>
                        )}
                      </span>

                      <span
                        className={
                          statusSummary[
                            statusKey
                          ] === 0
                            ? "disabled"
                            : ""
                        }
                      >
                        {
                          statusSummary[
                            statusKey
                          ]
                        }
                      </span>
                    </li>
                  ),
                )}
              </div>
            </ul>
          </div>

          <div
            className="content"
            id="content"
          >
            <div
              className="items-wrapper column gap-14"
              id="items-wrapper"
            >
              {itemsToShow.length === 0 ? (
                <div className="no-data column align-center h-100">
                  {/^(?:№\s*)?\d{2}-?\d{5,8}$/.test(filter.name.trim()) && !reloading && <OrderZkzButton search={filter.name} />}
                  <div className="font-size-24 text-grey">
                    {t(
                      "portal_calc.ui.no_calculations",
                    )}
                  </div>
                </div>
              ) : (
                itemsToShow.map((calc) =>
                  isMobile ? (
                    <CalculationItemMobile
                      compact
                      key={calc.id}
                      calc={calc}
                      isExpanded={
                        expandedCalcIds.has(calc.id)
                      }
                      onToggle={toggleCalc}
                      expandedOrderId={
                        expandedOrder
                      }
                      onOrderToggle={toggleOrder}
                      onDelete={
                        handleDeleteSuccess
                      }
                      onEdit={handleEditCalculation}
                      reloadCalculations={refreshCurrentOrders}
                      onOrderPaymentSuccess={handleOrderPaymentSuccess}
                    />
                  ) : (
                    <CalculationItem
                      key={calc.id}
                      calc={calc}
                      isExpanded={
                        expandedCalcIds.has(calc.id)
                      }
                      onToggle={toggleCalc}
                      expandedOrderId={
                        expandedOrder
                      }
                      onOrderToggle={toggleOrder}
                      onDelete={
                        handleDeleteSuccess
                      }
                      onEdit={handleEditCalculation}
                      reloadCalculations={refreshCurrentOrders}
                      onOrderPaymentSuccess={handleOrderPaymentSuccess}
                    />
                  ),
                )
              )}

              {showLoadMoreButton && (
                <div
                  className="row w-100"
                  style={{
                    marginTop: "20px",
                    marginBottom: "20px",
                    justifyContent: "center",
                  }}
                >
                  <button
                    className="btn btn-primary uppercase btn-load-more-big"
                    onClick={handleLoadMore}
                    style={{
                      padding: "12px 24px",
                      fontSize: "14px",
                      fontWeight: "500",
                      minWidth: "200px",
                      backgroundColor: "#5e83bf",
                      color: "#FFFFFF",
                      borderRadius: "8px",
                      boxShadow:
                        "0 4px 6px rgba(0, 0, 0, 0.1)",
                      justifySelf: "center",
                    }}
                  >
                    <span
                      className="icon icon-loop2"
                      style={{
                        marginRight: "10px",
                      }}
                    />

                    {t(
                      "portal_calc.ui.load_more_admin",
                      {
                        next: nextLoadCount,
                        total: remainingItems,
                      },
                    )}
                  </button>
                </div>
              )}

              {!showLoadMoreButton &&
                deliveryFilteredItems.length >
                  ITEMS_PER_LOAD && (
                  <div
                    className="row  text-grey"
                    style={{
                      marginTop: "20px",
                      marginBottom: "20px",
                    }}
                  >
                    {t(
                      "portal_calc.ui.all_loaded",
                      {
                        count:
                          deliveryFilteredItems.length,
                      },
                    )}
                  </div>
                )}
            </div>
          </div>
        </div>
      </div>

      <NewCalculationModal
        isOpen={isCalcModalOpen}
        onClose={() => {
          setEditingCalculation(null);
          setIsCalcModalOpen(false);
        }}
        onSave={() => {
          setEditingCalculation(null);
          setIsCalcModalOpen(false);
          silentOrdersRefreshRef.current = true;
          setOrdersRefreshVersion((version) => version + 1);
        }}
        initialCalculation={editingCalculation}
      />
    </div>
  );
};

export default AdminPortalOriginal;
