const iso = date => date.toISOString().slice(0, 10);
const shiftMonth = (value, delta) => {
  const [y, m, d] = value.split("-").map(Number);
  const target = new Date(Date.UTC(y, m - 1 + delta, 1));
  const last = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  target.setUTCDate(Math.min(d, last));
  return iso(target);
};
export function getMonthComparisonPeriod(selection, from, today, to = from) {
  if (!selection || !from || !to || from > to) return null;
  let result;
  if (typeof selection === "object") result = { from: selection.from, to: selection.to };
  else if (selection === "previous-period") {
    const days = (Date.parse(to) - Date.parse(from)) / 86400000 + 1;
    result = { from: iso(new Date(Date.parse(from) - days * 86400000)), to: iso(new Date(Date.parse(from) - 86400000)) };
  } else {
    let delta;
    if (selection === "previous") delta = -1;
    else if (selection === "previous-year") delta = -12;
    else {
      if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(selection)) return null;
      const [y, m] = selection.split("-").map(Number);
      const [fy, fm] = from.split("-").map(Number);
      delta = (y - fy) * 12 + m - fm;
    }
    result = { from: shiftMonth(from, delta), to: shiftMonth(to, delta) };
  }
  const valid = value => /^\d{4}-\d{2}-\d{2}$/.test(value || "") && !Number.isNaN(Date.parse(value)) && iso(new Date(value)) === value;
  if (!valid(result.from) || !valid(result.to) || result.from > result.to || result.to > today) return null;
  if (result.from === from && result.to === to) return null;
  return result;
}

export const periodLength = (from, to) => (Date.parse(to) - Date.parse(from)) / 86400000 + 1;

export function getDashboardComparisonPeriod(selection, from, today, to) {
  let comparison = selection;
  if (selection === "previous-month" && from) {
    const end = new Date(from.slice(0, 7) + "-01T00:00:00Z");
    end.setUTCDate(0);
    const last = iso(end);
    comparison = { from: last.slice(0, 7) + "-01", to: last };
  }
  const range = getMonthComparisonPeriod(comparison, from, today, to);
  if (!range || (range.from <= to && from <= range.to)) return null;
  return range;
}
