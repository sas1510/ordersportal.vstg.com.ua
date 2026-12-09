import { useNotification } from "../../hooks/useNotification";
import { useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { FaBoxOpen, FaCopy, FaFilePdf, FaTimes } from "react-icons/fa";

const quantityFormat = new Intl.NumberFormat("uk-UA", { maximumFractionDigits: 12 });

function orderQuantitySuffix(constructions, additionalItems) {
  const count = Number(constructions);
  const additional = Number(additionalItems);
  const constructionText = Number.isFinite(count) && count > 0 ? quantityFormat.format(count) : "";
  const additionalText = Number.isFinite(additional) && additional > 0 ? `+${quantityFormat.format(additional)}` : "";
  return constructionText || additionalText ? `(${constructionText}${additionalText})` : "";
}

export function orderNumberWithAdditionalItems(number, quantity, constructions) {
  return number + orderQuantitySuffix(constructions, quantity);
}

function CopyValue({ value, label, title, successMessage, errorMessage, className = "" }) {
  const { addNotification } = useNotification();

  const copy = async (event) => {
    event.stopPropagation();
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      } else {
        const field = document.createElement("textarea");
        field.value = value;
        field.style.cssText = "position:fixed;opacity:0;pointer-events:none";
        document.body.appendChild(field);
        try {
          field.select();
          if (!document.execCommand("copy")) throw new Error("Copy unavailable");
        } finally {
          field.remove();
        }
      }
      addNotification(successMessage, "success");
    } catch {
      addNotification(errorMessage, "error");
    }
  };

  return (
    <button type="button" className={`order-number-copy ${className}`} aria-label={label} title={title} onClick={copy}>
      <FaCopy aria-hidden="true" />
    </button>
  );
}

export function CopyNumber({ number, label }) {
  return (
    <CopyValue value={number} label={label} title="Копіювати номер"
      successMessage="Номер скопійовано" errorMessage="Не вдалося скопіювати номер" />
  );
}

export function CopyOrderAmount({ amount }) {
  if (amount == null || String(amount).trim() === "" || !Number.isFinite(Number(amount))) return null;

  return (
    <CopyValue value={String(amount).trim()} label="Копіювати суму замовлення" title="Копіювати суму" className="order-amount-copy"
      successMessage="Суму замовлення скопійовано" errorMessage="Не вдалося скопіювати суму" />
  );
}

export function CopyOrderNumber({ order }) {
  const number = orderNumberWithAdditionalItems(String(order.number || "").trim(), order.additionalItemsQuantity, order.count);
  return <CopyNumber number={number} label="Копіювати номер замовлення" />;
}

export function additionalItemsQuantity(orders) {
  const seen = new Set();
  let quantity = 0;
  for (const order of orders ?? []) {
    const id = order.idGuid || order.id || order.guid || order.number;
    if (id && seen.has(id)) continue;
    const value = Number(order.additionalItemsQuantity);
    if (!Number.isFinite(value)) continue;
    if (id) seen.add(id);
    quantity += value;
  }
  return quantity;
}

export default function AdditionalItemsMetric({ orders, calculationOrders, compact = false, showDetails = false, suffix = false }) {
  const dialog = useRef(null);
  const titleId = useId();
  const { addNotification } = useNotification();
  const [pdfScope, setPdfScope] = useState("current");
  const [exporting, setExporting] = useState(false);
  const quantity = additionalItemsQuantity(orders);
  const formatted = quantityFormat.format(quantity);

  const order = orders?.[0];
  const details = order?.additionalItemsDetails ?? [];
  const canOpen = showDetails && details.length > 0;
  const hasMultipleOrders = new Set(calculationOrders?.map((item) => item.idGuid || item.id || item.guid || item.number)).size > 1;
  const pdfOrders = [...new Map([order, ...(calculationOrders ?? [])]
    .filter((item) => item?.additionalItemsDetails?.length)
    .map((item) => [item.idGuid || item.id || item.guid || item.number, item])).values()];
  const showPdfScope = pdfOrders.length > 1;
  const downloadPdf = async (allOrders = false) => {
    setExporting(true);
    try {
      const { downloadAdditionalItemsPdf } = await import("./additionalItemsPdf");
      await downloadAdditionalItemsPdf(allOrders ? pdfOrders : [order], quantityFormat);
    } catch {
      addNotification("Не вдалося завантажити PDF", "error");
    } finally {
      setExporting(false);
    }
  };
  const value = (
    <>
      <FaBoxOpen className="order-quantity-box order-summary-icon" aria-hidden="true" />
      <span className={`${compact ? "text-[16px]" : "font-size-24"} font-bold text-WS---DarkBlue calc-primary-text`}>
        {formatted}
      </span>
    </>
  );

  const openDetails = (event) => {
    event.stopPropagation();
    dialog.current?.showModal();
  };
  const metric = (
    <div className="order-quantity-metric">
      <span className="order-quantity-label text-grey" aria-hidden="true">Допи</span>
      {canOpen ? (
        <button
          type="button"
          className="order-quantity-value additional-items-trigger cursor-pointer"
          aria-label={`Допи: ${formatted}. Показати деталі`}
          aria-haspopup="dialog"
          onClick={openDetails}
        >
          {value}
        </button>
      ) : (
        <span className="order-quantity-value" aria-label={`Допи: ${formatted}`}>{value}</span>
      )}
    </div>
  );

  const suffixText = suffix ? orderQuantitySuffix(order?.count, quantity) : "";
  if (suffix && !suffixText) return null;

  return (
    <>
      {suffix
        ? canOpen
          ? <button type="button" className="additional-items-suffix" aria-label={`Допи: ${formatted}. Показати деталі`} aria-haspopup="dialog" onClick={openDetails}>{suffixText}</button>
          : <span className="additional-items-suffix">{suffixText}</span>
        : metric}
      {canOpen && createPortal(
        <dialog
          ref={dialog}
          aria-labelledby={titleId}
          className="additional-items-dialog"
          onClose={() => setPdfScope("current")}
          onClick={(event) => event.stopPropagation()}
        >
          <div className="additional-items-dialog-header">
            <h2 id={titleId}><FaBoxOpen aria-hidden="true" /> Допи {order.number || ""}</h2>
            <form method="dialog">
              <button type="submit" aria-label="Закрити"><FaTimes aria-hidden="true" /></button>
            </form>
          </div>
          <table className="additional-items-table">
            <thead>
              <tr>
                <th scope="col">Матеріал</th>
                <th scope="col">Довжина, мм</th>
                <th scope="col">К-сть</th>
              </tr>
            </thead>
            <tbody>
              {details.map(({ code, name, length, quantity: count }) => (
                <tr key={`${code}:${length}`}>
                  <td>{name}</td>
                  <td>{length == null ? "—" : quantityFormat.format(length)}</td>
                  <td>{quantityFormat.format(count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="additional-items-pdf-actions">
            {hasMultipleOrders && (
              <select aria-label="Замовлення для PDF" value={pdfScope} disabled={exporting} onChange={(event) => setPdfScope(event.target.value)}>
                <option value="current">Лише дане замовлення</option>
                <option value="all">Усі замовлення прорахунку</option>
              </select>
            )}
            <button type="button" disabled={exporting} onClick={() => downloadPdf(hasMultipleOrders && pdfScope === "all")}>
              <FaFilePdf aria-hidden="true" /> {exporting ? "Створюємо PDF…" : "Завантажити PDF"}
            </button>
          </div>
        </dialog>,
        document.body,
      )}
    </>
  );
}
