import "./PeriodControls.css";
export { getMonthComparisonPeriod } from "../utils/comparisonPeriod";

export default function MonthComparisonControls({ comparison, setComparison, year, month, allowNoComparison = true }) {
  const mode = typeof comparison === "object" ? "custom" : comparison;
  return <div className="period-comparison" role="group" aria-label="Порівняння періодів">
    <label><span>{allowNoComparison ? "Порівняння" : "З чим порівняти"}</span>
      <select value={mode} onChange={event => setComparison(event.target.value === "custom" ? { from: "", to: "" } : event.target.value)}>
        {allowNoComparison && <option value="">Без порівняння</option>}
        <option value="previous-period">Попередній період такої ж тривалості</option>
        <option value="previous">Ті самі дні попереднього місяця</option>
        <option value="previous-year">Той самий період торік</option>
        <option value="custom">Вибрати дати вручну</option>
        {Array.from({ length: Math.max(1, year - 2025 + 1) }, (_, i) => year - i).map(y => <optgroup key={y} label={`Вибрати місяць · ${y}`}>
          {Array.from({ length: y === year ? month : 12 }, (_, i) => {
            const prefix = `${y}-${String(i + 1).padStart(2, "0")}`;
            return <option key={prefix} value={prefix}>{String(i + 1).padStart(2, "0")}.{y} · ті самі дні</option>;
          })}
        </optgroup>)}
      </select>
    </label>
    {mode === "custom" && <div className="period-custom-dates">
      <label><span>Від</span><input type="date" value={comparison.from} onChange={e => setComparison({ ...comparison, from: e.target.value })} /></label>
      <label><span>До</span><input type="date" min={comparison.from} value={comparison.to} onChange={e => setComparison({ ...comparison, to: e.target.value })} /></label>
    </div>}
  </div>;
}
