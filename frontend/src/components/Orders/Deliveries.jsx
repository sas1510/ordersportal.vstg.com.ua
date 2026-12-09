import { useDeliveryBadge } from "../../hooks/useDeliveryBadge";
import { useEffect, useMemo, useRef, useState } from "react";
import { FaTruck, FaFilePdf } from "react-icons/fa";
import axios from "../../api/axios";
import { useNotification } from "../../hooks/useNotification";
import { getDeliveryRows, sortDeliveryDates, mergeDeliveryRows } from "../../utils/deliveryRows";
import "./Deliveries.css";
import DeliveryNotice from "./DeliveryNotice";

const SHOW_DELIVERY_NOTICES = false;

export function useDeliveries(calculations, observationCalculations = calculations) {
  const observations = useMemo(() => SHOW_DELIVERY_NOTICES ? JSON.stringify(observationCalculations.flatMap((calc) => (calc.orders || []).filter((order) => order.idGuid && order.status !== "Відмова").map((order) => ({ orderGuid: order.idGuid, number: order.number, count: order.count ?? null, calculation: calc.number || calc.webNumber || "", delivery: order.plannedDeliveryDateTime || order.PlannedDeliveryDateTime || null })))) : null, [observationCalculations]);
  const [enabled, setEnabled] = useState(false);
  const [date, setDate] = useState("");
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 30000); return () => clearInterval(timer); }, []);
  const rows = useMemo(() => getDeliveryRows(calculations, now, "all"), [calculations, now]);
  const dates = useMemo(() => sortDeliveryDates([...new Set(rows.map((row) => row.day))]), [rows]);
  useEffect(() => { if (date && !dates.includes(date)) setDate(""); }, [date, dates.join(",")]);
  const selectedRows = useMemo(() => date ? rows.filter((row) => row.day === date) : rows, [rows, date]);
  const filteredCalculations = useMemo(() => {
    if (!enabled) return calculations;
    const matchingOrders = new Set(selectedRows.map((row) => row.order));
    return calculations.flatMap((calc) => {
      const orders = (calc.orders || []).filter((order) => matchingOrders.has(order));
      return orders.length ? [{ ...calc, orders }] : [];
    });
  }, [enabled, calculations, selectedRows]);
  const badgeOrders = useMemo(() => rows.flatMap(({ order }) => {
    const orderGuid = order.idGuid || order.guid;
    return /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(orderGuid || "")
      ? [{ orderGuid, delivery: order.plannedDeliveryDateTime || order.PlannedDeliveryDateTime }] : [];
  }), [rows]);
  return { enabled, setEnabled, date, setDate, dates, rows: selectedRows, filteredCalculations, observations, badgeOrders };
}

export function DeliveriesControl({ delivery, loadAdditional }) {
  const [open, setOpen] = useState(false);
  const [dateOpen, setDateOpen] = useState(false);
  const hasUnread = useDeliveryBadge(delivery.badgeOrders, open);
  const [busy, setBusy] = useState(false);
  const [includeAmounts, setIncludeAmounts] = useState(false);
  const ref = useRef(null);
  const { addNotification } = useNotification();
  useEffect(() => {
    const close = (event) => { if (!ref.current?.contains(event.target)) { setOpen(false); setDateOpen(false); } };
    const escape = (event) => { if (event.key === "Escape") { setOpen(false); setDateOpen(false); } };
    document.addEventListener("pointerdown", close); document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", escape); };
  }, []);
  const download = async () => {
    setBusy(true);
    try {
      const rows = loadAdditional ? mergeDeliveryRows(delivery.rows, await loadAdditional(delivery.date)) : delivery.rows;
      if (!rows.length) { addNotification("Немає доставок для друку за вибраний період.", "info"); return; }
      const response = await axios.post("/deliveries-pdf/", { include_amounts: includeAmounts, rows: rows.map(({ order, calc, day, time }) => ({ day, time, number: order.number, calculation: calc.number || calc.webNumber || "", dealer: calc.dealer || "", count: order.count ?? "", additional_quantity: order.additionalItemsQuantity ?? null, ...(includeAmounts ? { amount: order.amount ?? null, paid: order.paid ?? null, currency: order.currency || "" } : {}) })) }, { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a"); link.href = url; link.download = `Доставки_${delivery.date || "усі-дати"}.pdf`; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch { addNotification("Не вдалося завантажити PDF доставок. Спробуйте ще раз.", "error"); }
    finally { setBusy(false); }
  };
  return <div className="deliveries-control" ref={ref}>
    {SHOW_DELIVERY_NOTICES && <DeliveryNotice observations={delivery.observations} />}
    <button type="button" className={`orders-expand-all-button deliveries-button${delivery.enabled ? " active" : ""}`} aria-expanded={open} aria-label={hasUnread ? "Доставки — нова дата доставки" : "Доставки"} onClick={() => setOpen(!open)}><FaTruck />Доставки{hasUnread && <span className="delivery-unread-dot" aria-hidden="true" />}</button>
    {delivery.enabled && <button type="button" className="deliveries-reset" title="Зняти фільтр доставок" aria-label="Зняти фільтр доставок" onClick={() => { delivery.setEnabled(false); delivery.setDate(""); setOpen(false); setDateOpen(false); }}>×</button>}
    {open && <div className="deliveries-settings">
      <label><input type="checkbox" checked={delivery.enabled} onChange={(event) => delivery.setEnabled(event.target.checked)} />Показувати доставки</label>
      <div className="deliveries-date-select">
        <button type="button" className="deliveries-date-trigger" aria-label="Дата доставки" aria-expanded={dateOpen} aria-haspopup="menu" onClick={() => setDateOpen(!dateOpen)}>{delivery.date ? delivery.date.split("-").reverse().join(".") : "Усі дати"}<span aria-hidden="true">⌄</span></button>
        {dateOpen && <div className="deliveries-date-options" role="menu" aria-label="Дата доставки">
          {["", ...delivery.dates].map((day) => <button type="button" role="menuitemradio" aria-checked={delivery.date === day} key={day || "all"} onClick={() => { delivery.setDate(day); delivery.setEnabled(true); setDateOpen(false); }}>{day ? day.split("-").reverse().join(".") : "Усі дати"}</button>)}
        </div>}
      </div>
      <label><input type="checkbox" checked={includeAmounts} onChange={(event) => setIncludeAmounts(event.target.checked)} />Друкувати суми</label>
      <button type="button" onClick={download} disabled={busy || (!loadAdditional && !delivery.rows.length)}><FaFilePdf />{busy ? "Формування…" : "Завантажити PDF"}</button>
    </div>}
  </div>;
}

