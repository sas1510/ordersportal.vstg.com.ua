export async function downloadAdditionalItemsPdf(orders, quantityFormat) {
  const { default: html2pdf } = await import("html2pdf.js");
  const documentBody = document.createElement("div");
  documentBody.style.cssText = "background:white;color:#222;font:13px/1.5 Arial,sans-serif;padding:4px 4px 16px;box-sizing:border-box;";
  const seen = new Set();

  function append(parent, tag, text) {
    const element = document.createElement(tag);
    element.textContent = text;
    parent.appendChild(element);
    return element;
  }

  const title = append(documentBody, "h1", "Допи");
  title.style.cssText = "font-size:22px;line-height:1.35;font-weight:bold;margin:0 0 14px;";
  for (const order of orders) {
    const id = order.idGuid || order.id || order.guid || order.number;
    if (seen.has(id)) continue;
    seen.add(id);
    const heading = append(documentBody, "h2", `Замовлення № ${order.number || "—"}`);
    heading.style.cssText = "font-size:16px;line-height:1.4;font-weight:bold;margin:14px 0 6px;break-after:avoid;";
    if (!order.additionalItemsDetails?.length) {
      const empty = append(documentBody, "p", "Допів немає.");
      empty.style.cssText = "margin:0;padding-bottom:4px;line-height:1.5;";
      continue;
    }

    const table = append(documentBody, "table", "");
    table.style.cssText = "width:100%;border-collapse:collapse;";
    const header = table.createTHead().insertRow();
    for (const label of ["Матеріал", "Довжина, мм", "К-сть"]) {
      const cell = append(header, "th", label);
      cell.style.cssText = "background:#eee;text-align:left;border:1px solid #ccc;padding:6px 6px 8px;vertical-align:middle;line-height:1.5;font-weight:bold;";
    }
    const rows = table.createTBody();
    for (const { name, length, quantity } of order.additionalItemsDetails) {
      const row = rows.insertRow();
      for (const value of [name, length == null ? "—" : quantityFormat.format(length), quantityFormat.format(quantity)]) {
        const cell = append(row, "td", value);
        cell.style.cssText = "border:1px solid #ccc;padding:6px 6px 8px;vertical-align:middle;line-height:1.5;";
      }
    }
  }

  const filename = orders.length === 1 ? `Допи-${orders[0].number || "замовлення"}.pdf` : "Допи-прорахунок.pdf";
  await html2pdf().set({
    filename,
    margin: [10, 10, 16, 10],
    html2canvas: { scale: 2, backgroundColor: "#ffffff" },
    jsPDF: { unit: "mm", format: "a4" },
    pagebreak: { mode: ["css"], avoid: ["tr"] },
  }).from(documentBody).save();
}
