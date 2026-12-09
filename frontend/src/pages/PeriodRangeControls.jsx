import { useState } from "react";
import "./PeriodControls.css";
export default function PeriodRangeControls({ value, onChange, today, label = "Основний період", quickChoiceLabel = "Власний діапазон / швидкий вибір", showPresetButtons = false }) {
  const [selectedPreset, setSelectedPreset] = useState("");
  const end = value.to || today;
  const previousEnd = new Date(today.slice(0, 7) + "-01T00:00:00Z");
  previousEnd.setUTCDate(0);
  const previousTo = previousEnd.toISOString().slice(0, 10);
  const presets = {
    day: { from: end, to: end },
    month: { from: end.slice(0, 7) + "-01", to: end },
    previous: { from: previousTo.slice(0, 7) + "-01", to: previousTo },
    year: { from: end.slice(0, 4) + "-01-01", to: end },
  };
  const matches = mode => presets[mode].from === value.from && presets[mode].to === value.to;
  const activePreset = selectedPreset && matches(selectedPreset)
    ? selectedPreset
    : ["previous", "month", "day", "year"].find(matches);
  const choose = mode => {
    if (!mode) return;
    setSelectedPreset(mode);
    onChange(presets[mode]);
  };
  return <div className="period-toolbar">
    {!showPresetButtons && <label><span>{label}</span><select value="" onChange={e => choose(e.target.value)}>
      <option value="">{quickChoiceLabel}</option><option value="day">День</option><option value="month">Місяць до вибраної дати</option><option value="year">Рік до вибраної дати</option>
    </select></label>}
    <label><span>Від</span><input type="date" max={today} value={value.from} onChange={e => onChange({ ...value, from: e.target.value })} /></label>
    <label><span>До</span><input type="date" min={value.from} max={today} value={value.to} onChange={e => onChange({ ...value, to: e.target.value })} /></label>
    {showPresetButtons && <div className="dashboard-period-presets">
      {[
        ["day", "День"],
        ["month", "З початку місяця"],
        ["previous", "Попередній місяць"],
        ["year", "З початку року"],
      ].map(([mode, title]) => <button key={mode} type="button" aria-pressed={activePreset === mode} onClick={() => choose(mode)}>{title}</button>)}
    </div>}
  </div>;
}
