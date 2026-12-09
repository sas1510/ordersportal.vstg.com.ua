import { useEffect, useRef } from "react";
import { CalendarDays, ChevronDown, GitCompare, Search } from "lucide-react";
import PeriodRangeControls from "./PeriodRangeControls";
import { getDashboardComparisonPeriod, periodLength } from "../utils/comparisonPeriod";

const formatPeriod = (from, to) => {
  const format = date => date.split("-").reverse().join(".");
  return from === to ? format(to) : `${format(from).slice(0, from.slice(0, 4) === to.slice(0, 4) ? 5 : 10)} — ${format(to)}`;
};

const formatDays = new Intl.NumberFormat("uk-UA", { style: "unit", unit: "day", unitDisplay: "long" });

export default function DashboardPeriodPicker({
  draftPeriod, setDraftPeriod, draftComparison = "", setDraftComparison,
  dateFrom, dateTo, today, comparisonPeriod, onApply, allowComparison = true, disabled = false,
}) {
  const periodPicker = useRef(null);
  useEffect(() => {
    const closePeriodOnOutsideClick = (event) => {
      const picker = periodPicker.current;
      if (picker?.open && !picker.contains(event.target)) picker.open = false;
    };
    document.addEventListener("click", closePeriodOnOutsideClick, true);
    return () => document.removeEventListener("click", closePeriodOnOutsideClick, true);
  }, []);
  const invalidPeriod = !draftPeriod.from || !draftPeriod.to || draftPeriod.from > draftPeriod.to || draftPeriod.to > today;
  const draftComparisonPeriod = getDashboardComparisonPeriod(draftComparison, draftPeriod.from, today, draftPeriod.to);
  const customComparison = typeof draftComparison === "object";
  const days = invalidPeriod ? 0 : periodLength(draftPeriod.from, draftPeriod.to);
  const comparisonDays = draftComparisonPeriod && periodLength(draftComparisonPeriod.from, draftComparisonPeriod.to);
  const canApply = !disabled && !invalidPeriod && (!draftComparison || Boolean(draftComparisonPeriod));
  const applyPeriod = () => {
    onApply();
    if (periodPicker.current) periodPicker.current.open = false;
  };
  const comparisonOptions = [
    ["previous-period", "Попередній період"],
    ["previous-month", "Попередній місяць"],
    ["previous", "Ті самі дні місяць тому"],
    ["previous-year", "Ті самі дні торік"],
  ];
  const defaultComparison = getDashboardComparisonPeriod("previous", draftPeriod.from, today, draftPeriod.to)
    ? "previous"
    : "previous-period";
  return <div className="dashboard-period-toolbar">
    <details ref={periodPicker} className="dashboard-period-picker">
      <summary aria-label="Налаштувати період і порівняння">
        <span className="dashboard-period-main">
          <CalendarDays size={17} aria-hidden="true" />
          <strong>{formatPeriod(dateFrom, dateTo)}</strong>
          <ChevronDown size={16} aria-hidden="true" />
        </span>
        {comparisonPeriod && <span className="dashboard-period-compared">
          <GitCompare size={14} aria-hidden="true" />
          порівняно з {formatPeriod(comparisonPeriod.from, comparisonPeriod.to)}
        </span>}
      </summary>
      <div className="dashboard-period-panel period-toolbar">
        <div className="dashboard-period-section">
          <strong>Основний період</strong>
          <PeriodRangeControls value={draftPeriod} onChange={setDraftPeriod} today={today} showPresetButtons />
        </div>
        {allowComparison && <label className="dashboard-compare-toggle">
          <input type="checkbox" checked={Boolean(draftComparison)} onChange={event => setDraftComparison(event.target.checked ? defaultComparison : "")} />
          Порівняти
        </label>}
        {draftComparison && <div className="dashboard-period-section">
          <div className="dashboard-comparison-dates period-toolbar">
            <label><span>Від</span><input aria-label="Порівняння від" type="date" max={today}
              value={customComparison ? draftComparison.from : draftComparisonPeriod?.from ?? ""}
              onChange={event => setDraftComparison({ from: event.target.value, to: (customComparison ? draftComparison : draftComparisonPeriod)?.to ?? "" })} /></label>
            <label><span>До</span><input aria-label="Порівняння до" type="date" max={today}
              min={(customComparison ? draftComparison : draftComparisonPeriod)?.from}
              value={customComparison ? draftComparison.to : draftComparisonPeriod?.to ?? ""}
              onChange={event => setDraftComparison({ from: (customComparison ? draftComparison : draftComparisonPeriod)?.from ?? "", to: event.target.value })} /></label>
          </div>
          <div className="dashboard-period-presets" role="group" aria-label="Варіанти порівняння">
            {comparisonOptions.map(([mode, label]) => <button key={mode} type="button"
              aria-pressed={draftComparison === mode && Boolean(draftComparisonPeriod)}
              disabled={invalidPeriod || !getDashboardComparisonPeriod(mode, draftPeriod.from, today, draftPeriod.to)}
              onClick={() => setDraftComparison(mode)}>{label}</button>)}
          </div>
        </div>}
        <div className="dashboard-period-footer">
          <span aria-live="polite">{days > 0 && (
            comparisonDays === days ? `По ${formatDays.format(days)} у кожному періоді`
              : comparisonDays ? `Основний період — ${formatDays.format(days)}, порівняння — ${formatDays.format(comparisonDays)}`
                : `Тривалість — ${formatDays.format(days)}`
          )}{draftComparison && !draftComparisonPeriod && <small>{customComparison
            ? "Виберіть коректні дати без перетину з основним періодом."
            : "Цей варіант недоступний для вибраних дат. Виберіть інший період порівняння."}</small>}</span>
          <button type="button" className="period-apply" disabled={!canApply} onClick={applyPeriod}>Показати</button>
        </div>
      </div>
    </details>
    <button type="button" className="dashboard-period-search" aria-label="Показати" title="Показати" disabled={!canApply} onClick={applyPeriod}><Search size={20} aria-hidden="true" /></button>
  </div>;
}
