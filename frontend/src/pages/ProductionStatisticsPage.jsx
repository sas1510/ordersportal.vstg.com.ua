import DashboardPeriodPicker from "./DashboardPeriodPicker";
import { getDashboardComparisonPeriod } from "../utils/comparisonPeriod";
import { FaBoxOpen } from "react-icons/fa";
import { dealerGroupForSelection, isAggregateDealerSelection } from "../utils/dealerReportGroups";
import DashboardV2Metrics from "./DashboardV2Metrics";
import { readOrderReportPeriod, saveOrderReportPeriod } from "../utils/orderReportPeriod";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import axiosInstance from "../api/axios";
import {
  FaBox,  FaCalendarAlt,
  FaCheckCircle,
  FaBoxes,
  FaChartLine,
  FaClipboardList,
  FaClock,
  FaCogs,
  FaCubes,
  FaExclamationTriangle,
  FaFilter,
  FaHourglassHalf,
  FaMoneyBillWave,
  FaPalette,
  FaUsers,
  FaSearch,
  FaSyncAlt,
  FaShippingFast,
  FaSlidersH,
  FaTrophy,
  FaMedal,
} from "react-icons/fa";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  LabelList,
  Line,
  ResponsiveContainer,
  ReferenceArea,
  Legend,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import OrderFilesModal from "../components/Orders/OrderFilesModal";
import "./ProductionStatisticsPage.css";
import DealerSelectWithAll from "./DealerSelectWithAll";
import { useAuthGetRole } from "../hooks/useAuthGetRole";
import { useDealerContext } from "../hooks/useDealerContext";
import ComplexityDonut from "../components/charts/ComplexityDonut";
import ComplexityTreemap from "../components/charts/ComplexityTreeMap";
import { AppIcon } from "../components/Icons/AppIcon";

const ABC_COLORS = {
  A: "#B4D947",
  B: "#6B98BF",
  C: "#ED8B33",
  Other: "#7f8c8d",
};

const ABC_PRODUCTION_HINTS = {
  A: "\u0412\u0438\u0433\u043e\u0442\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u043f\u0440\u043e\u0442\u044f\u0433\u043e\u043c 5-10 \u0440\u043e\u0431\u043e\u0447\u0438\u0445 \u0434\u043d\u0456\u0432",
  B: "\u0412\u0438\u0433\u043e\u0442\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u043f\u0440\u043e\u0442\u044f\u0433\u043e\u043c 11-20 \u0440\u043e\u0431\u043e\u0447\u0438\u0445 \u0434\u043d\u0456\u0432",
  C: "\u0412\u0438\u0433\u043e\u0442\u043e\u0432\u043b\u0435\u043d\u043d\u044f \u043f\u043e\u043d\u0430\u0434 20 \u0440\u043e\u0431\u043e\u0447\u0438\u0445 \u0434\u043d\u0456\u0432",
  Other: "\u0412\u0438\u0440\u043e\u0431\u043d\u0438\u0447\u0438\u0439 \u0433\u0440\u0430\u0444\u0456\u043a",
};

const ABC_CARD_ORDER = ["A", "B", "C"];

const CATEGORY_MAPPING = {
  "Вікна безшовне зварювання": "Вікна",
  Вікно: "Вікна",
  "Вікно вкл склопакет": "Вікна",
  "Розсувні системи SL76": "Вікна",
  "Французький балкон": "Вікна",
  "Двері безшовне зварювання": "Двері",
  Двері: "Двері",
  "Міжкімнатні двері": "Двері",
  "Технічні двері ПВХ": "Двері",
  "Двері Lampre": "Двері",
  ВходнаяДверь: "Двері",
  "Вхідні двері": "Двері",
  Лиштва: "Додатки",
  "Москітні сітки": "Додатки",
  Підвіконня: "Додатки",
  Відливи: "Додатки",
  Інше: "Додатки",
};

const PROFILE_SYSTEM_GROUPS = [
  {
    key: "windows-60",
    label: "Вікна 60 мм",
    matchers: [/^Olimpia$/i, /^WDS 5-S "GOST"$/i, /^WDS 5-S "PLUS\+"$/i, /^SL60$/i],
  },
  {
    key: "doors-60",
    label: "Двері 60 мм",
    matchers: [/^WDS 60mm \(door\)$/i, /^Proline Дверi \(60мм\)$/i],
  },
  {
    key: "windows-70",
    label: "Вікна 70 мм",
    matchers: [
      /^WDS\(70mm\) ДСТУ$/i,
      /^WDS\(70mm\) PLUS$/i,
      /^WDS 6-S "GOST"$/i,
      /^WDS 6-S "PLUS\+"$/i,
      /^Proline ECO$/i,
      /^Proline ЕСО$/i,
    ],
  },
  {
    key: "doors-70",
    label: "Двері 70 мм",
    matchers: [/^WDS 70mm \(door\)$/i, /^Proline Дверi \(70мм\)$/i],
  },
  {
    key: "windows-76",
    label: "Вікна 76 мм",
    matchers: [
      /^WDS 76 AD Pro$/i,
      /^WDS 76 AD Standart$/i,
      /^Вікна 76 AD Pro БЕЗШОВКА$/i,
      /^Вікна 76 AD Standart БЕЗШОВКА$/i,
      /^WDS 76 MD Pro$/i,
      /^WDS 76 MD Pro БЕЗШОВКА$/i,
      /^WDS SL 76$/i,
    ],
  },
  {
    key: "doors-76",
    label: "Двері 76 мм",
    matchers: [
      /^WDS AD 76 door STANDART$/i,
      /^Двері AD STANDART БЕЗШОВКА$/i,
      /^Двері AD PREMIUM БЕЗШОВКА$/i,
      /^WDS AD 76 door PREMIUM$/i,
    ],
  },
  {
    key: "windows-74",
    label: "Вікна 74 мм",
    matchers: [/^Gealan 8000 Вікна$/i],
  },
  {
    key: "doors-panel-78",
    label: "Двері / панель 78 мм",
    matchers: [/^PE78N Panel$/i],
  },
  {
    key: "other",
    label: "Інше",
    matchers: [/^Рама під склопакет$/i, /^Без конструкций$/i],
  },
];

const STATUS_LABELS = {
  all: "Усі",
  "Вчасно": "Вчасно",
  "Запізнення": "Запізнення",
  "У виробництві": "У виробництві",
};

const numberFormatter = new Intl.NumberFormat("uk-UA", {
  maximumFractionDigits: 0,
});

const percentFormatter = new Intl.NumberFormat("uk-UA", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});

const daysFormatter = new Intl.NumberFormat("uk-UA", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});

const dateFormatter = new Intl.DateTimeFormat("uk-UA");

function normalizeAnalyticsCurrency(value) {
  const currency = String(value || "грн").trim();
  return currency || "грн";
}

function formatCurrency(value, currency = "грн") {
  return `${numberFormatter.format(Number(value || 0))} ${normalizeAnalyticsCurrency(currency)}`;
}

function formatNumber(value) {
  return numberFormatter.format(Number(value || 0));
}

function formatPercent(value) {
  return `${percentFormatter.format(Number(value || 0))}%`;
}

function formatRoundedPercent(value) {
  return `${Math.round(Number(value || 0))}%`;
}

function formatDays(value) {
  return daysFormatter.format(Number(value || 0));
}

function formatDate(value, locale = "uk-UA") {
  if (!value) {
    return "—";
  }

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat(locale).format(parsed);
}

function formatDateInput(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function normalizeRegionName(value) {
  const regionName = String(value || "").trim();
  if (!regionName) {
    return "Не визначено";
  }

  if (regionName.toUpperCase().includes("РУТА МАГАЗИН")) {
    return "Чернівецька область";
  }

  return regionName;
}

function calculateDaysBetween(startValue, endValue) {
  if (!startValue || !endValue) {
    return null;
  }

  const start = new Date(startValue);
  const end = new Date(endValue);

  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
    return null;
  }

  if (end <= start) {
    return 0;
  }

  const current = new Date(start);
  current.setHours(0, 0, 0, 0);

  const target = new Date(end);
  target.setHours(0, 0, 0, 0);

  let workingDays = 0;

  while (current < target) {
    current.setDate(current.getDate() + 1);

    const dayOfWeek = current.getDay();
    const isWeekend = dayOfWeek === 0 || dayOfWeek === 6;

    if (!isWeekend) {
      workingDays += 1;
    }
  }

  return workingDays;
}

function hexToRgba(hex, alpha) {
  const clean = String(hex || "").replace("#", "");
  if (clean.length !== 6) {
    return `rgba(47, 93, 82, ${alpha})`;
  }

  const [r, g, b] = [0, 2, 4].map((index) =>
    Number.parseInt(clean.slice(index, index + 2), 16),
  );
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function formatCurrencyPlain(value, currency = "грн") {
  return `${formatNumber(Math.round(Number(value || 0)))} ${normalizeAnalyticsCurrency(currency)}`;
}

function formatCompactThousands(value) {
  const amount = Number(value || 0);
  if (!amount) {
    return "0 тис.";
  }

  return `${formatNumber(Math.round(amount / 1000))} тис.`;
}

function calculateComparisonPercent(currentValue, leaderValue) {
  const current = Number(currentValue || 0);
  const leader = Number(leaderValue || 0);

  if (leader <= 0) {
    return 0;
  }

  return Math.max(0, Math.min((current / leader) * 100, 100));
}

function formatAnalyticsMetricValue(metricKey, value, currency) {
  if (metricKey === "total_sum" || metricKey === "avg_check") {
    return formatCurrency(value, currency);
  }

  return formatNumber(value);
}

function resolveProfileSystemGroup(profileSystemName) {
  const normalizedName = String(profileSystemName || "").trim();

  const matchedGroup = PROFILE_SYSTEM_GROUPS.find((group) =>
    group.matchers.some((matcher) => matcher.test(normalizedName)),
  );

  return matchedGroup?.label || "Інше";
}

function TimelinessTooltip({ active, payload, label, isDark = true }) {
  if (!active || !payload?.length) {
    return null;
  }

  return (
    <div className={`production-stats-tooltip ${isDark ? "is-dark" : "is-light"}`}>
      <div className="production-stats-tooltip__title">Клас {label}</div>
      {payload.map((item) => (
        <div key={item.dataKey} className="production-stats-tooltip__row">
          <span>{item.name}</span>
          <strong>{formatNumber(item.value)}</strong>
        </div>
      ))}
    </div>
  );
}

function TopMetricCard({ icon, label, value, hint, tone = "default" }) {
  return (
    <div className={`production-top-metric production-top-metric--${tone}`}>
      <div className="production-top-metric__icon">{icon}</div>
      <div className="production-top-metric__label">{label}</div>
      <div className="production-top-metric__value">{value}</div>
      {hint ? <div className="production-top-metric__hint">{hint}</div> : null}
    </div>
  );
}

function ComparisonGauge({
  label,
  percent,
  valueLabel,
  color,
  iconName,
}) {
  const safePercent = Math.max(0, Math.min(Number(percent || 0), 100));

  return (
    <article
      className="production-design__dealer-gauge"
      style={{
        "--dealer-gauge-color": color,
        "--dealer-gauge-value": `${safePercent}%`,
      }}
    >
      <span className="production-design__dealer-gauge-label">{label}</span>
      <div className="production-design__dealer-gauge-ring">
        <div className="production-design__dealer-gauge-center">
          {iconName ? (
            <span className="production-design__dealer-gauge-icon">
              <AppIcon name={iconName} />
            </span>
          ) : null}
          {formatRoundedPercent(safePercent)}
        </div>
      </div>
      <strong>{valueLabel}</strong>
    </article>
  );
}

const metricChangeFormatter = new Intl.NumberFormat("uk-UA", {
  maximumFractionDigits: 1, signDisplay: "exceptZero",
});

function MetricChange({ current, previous, points = false, unit = points ? " в.п." : "%", lowerIsBetter = false, showPrevious = false, label }) {
  if (current == null || previous == null || (!points && Number(previous) === 0)) {
    return showPrevious && previous != null ? <span>{formatNumber(previous)}</span> : null;
  }
  const difference = Number(current) - Number(previous);
  const change = points ? difference : difference / Math.abs(Number(previous)) * 100;
  if (!Number.isFinite(change)) return null;
  const direction = change > 0 ? "up" : change < 0 ? "down" : "flat";
  return <span className="dashboard-metric-change" data-direction={lowerIsBetter && direction !== "flat" ? (direction === "up" ? "down" : "up") : direction} title={label}>
    <span aria-hidden="true">{direction === "up" ? "↑" : direction === "down" ? "↓" : "→"}</span>{showPrevious && <span className="dashboard-metric-previous">{formatNumber(previous)}</span>} {metricChangeFormatter.format(change)}{unit}
  </span>;
}

function TimelinessComparison({ current, previous, currentLabel, previousLabel, status, onSelectStatus }) {
  const periods = [
    { key: "main", name: "Основний", dates: currentLabel, values: current },
    { key: "reference", name: "Попередній", dates: previousLabel, values: previous },
  ];
  const showChanges = current.completed > 0 && previous?.completed > 0;
  const rows = [
    { label: "Вчасно", icon: "FactorySuccessGreenIcon", tone: "on-time", value: period => formatPercent(period.onTime), count: period => period.meta.in_time_count, days: period => period.days },
    { label: "Запізнення", icon: "FactorySuccessIcon", tone: "delayed", value: period => formatPercent(period.delayed), count: period => period.meta.delayed_count, days: period => period.meta.avg_delay_days },
    { label: "У виробництві", icon: "InFactoryIcon", tone: "production", value: period => `${formatNumber(period.meta.not_finished_count)} / ${formatNumber(period.inProductionConstructions)}` },
  ];
  return <article className="dashboard-timeliness-compare">
    <h2 className="production-design__eyebrow">Своєчасність виготовлення</h2>
    <div className="dashboard-timeliness-layout">
      <div className="dashboard-timeliness-chart">
      <div className="dashboard-timeliness-bars">
        {periods.map(({ key, name, values }) => <div key={key} className="dashboard-timeliness-bar">
          <b>{name}</b>
          <small><strong>{values ? `${formatNumber(values.meta.orders_count)} / ${formatNumber(values.meta.total_constructions)}` : "—"}</strong><br />зам./констр.</small>
          <div className={`dashboard-timeliness-bar__track${values?.completed > 0 ? " has-results" : ""}`}
            style={{ "--delayed-share": `${values?.delayed ?? 0}%` }}>
            <strong>{values ? formatPercent(values.onTime) : "—"}</strong>
          </div>
        </div>)}
      </div>
      </div>
      <div className="dashboard-timeliness-table">
        <div className="dashboard-timeliness-table__head">
          <span />{periods.map(({ key, name, dates }) => <div key={key}><b>{name}</b><small>{dates}</small></div>)}
        </div>
        {rows.map(({ label, icon, tone, value, count, days }) => <div key={tone} className={`dashboard-timeliness-row is-${tone}`}>
          <div className="dashboard-timeliness-status">
            <strong className="dashboard-timeliness-row__label"><span className="dashboard-timeliness-status-icon" aria-hidden="true"><AppIcon name={icon} /></span>{label}</strong>
            {showChanges && tone !== "production" && <MetricChange points unit="%"
              current={tone === "on-time" ? current.onTime : current.delayed}
              previous={tone === "on-time" ? previous.onTime : previous.delayed}
              lowerIsBetter={tone === "delayed"} label={`Різниця у відсоткових пунктах · ${label}`} />}
          </div>
          {periods.map(({ key, name, values }) => values
            ? <button key={key} type="button" onClick={() => onSelectStatus(label, key === "reference")} aria-label={`${name} · ${label} · ${value(values)}`}>
              <strong>{value(values)}</strong>
              <small>{count ? <>{formatNumber(count(values))} зам.{days(values) != null && ` · ${formatDays(days(values))} дн.`}</> : "зам. / констр."}</small>
            </button>
            : <span key={key} className="dashboard-timeliness-row__empty">—</span>)}
        </div>)}
      </div>
    </div>
    {!previous && <small role="status">{status}</small>}
  </article>;
}

function ProductionRingCard({
  inTimePercent,
  inTimeCount,
  averageProductionDays,
  delayedPercent,
  delayedCount,
  averageDelayDays,
  notFinishedCount,
  totalOrders,
  totalConstructions,
  notFinishedConstructions,
  onSelectStatus,
}) {
  const { t, i18n } = useTranslation();
  const [selectedSection, setSelectedSection] = useState(null);

  const STATUS = {
    inTime: "Вчасно",
    delayed: "Запізнення",
    notFinished: "У виробництві",
  };

  const inTimeValue = Number(inTimeCount || 0);
  const delayedValue = Number(delayedCount || 0);


  const statusData = [
    {
      name: STATUS.delayed,
      value: delayedValue,
      color: "#ED8B33",
    },
    {
      name: STATUS.inTime,
      value: inTimeValue,
      color: "#B4D947",
    },
  ].filter((item) => item.value > 0);

  const statusColors = statusData.map((item) => item.color);


  const selectSection = (sectionName) => {
    setSelectedSection(sectionName);
    onSelectStatus?.(sectionName);
  };

  return (
    <div className="production-ring-card production-ring-card--figma">

      {/* Вчасно */}

      <button
        type="button"
        className={`production-ring-card__figma-metric production-ring-card__figma-metric--in-time ${
          selectedSection === STATUS.inTime ? "is-selected" : ""
        }`}
        onClick={() => selectSection(STATUS.inTime)}
      >
        <span className="production-ring-card__figma-title">
          {t("production_statistics.in_time")}
        </span>

        <strong className="production-ring-card__figma-value">
          <span className="production-ring-card__figma-icon">
            <AppIcon name="FactorySuccessGreenIcon" />
          </span>

          {formatPercent(inTimePercent)}
        </strong>

        <small>
          {formatNumber(inTimeCount)} {t("production_statistics.order")}
          <br />
          {t("production_statistics.average")} {formatDays(averageProductionDays)} дн.
        </small>
      </button>

      {/* Лінія від Вчасно */}

      <span
        className="production-ring-card__figma-line production-ring-card__figma-line--left"
        aria-hidden="true"
      />

      {/* Діаграма */}

      <div className="production-ring-card__figma-chart">
        <ComplexityDonut
          data={statusData}
          colors={statusColors}
          centerLabel=""
          centerContent={
            <div className="production-ring-card__center-counts">
              <span><b><AppIcon name="listCalc" aria-hidden="true" />{formatNumber(totalOrders ?? 0)}</b><span>{t("production_statistics.orders").toLocaleLowerCase(i18n.language)}</span></span>
              <span><b><AppIcon name="windows" aria-hidden="true" />{formatNumber(totalConstructions ?? 0)}</b><span>{t("production_statistics.constructions").toLocaleLowerCase(i18n.language)}</span></span>
            </div>
          }
          showLegend={false}
          showLabels={false}
          showTooltip={false}
          selectedName={selectedSection}
          onSectorClick={selectSection}
          height="320px"
          hoverScale
          startAngle={90}
        />
      </div>

      {/* Лінія від помаранчевого сектора */}

      {delayedValue > 0 ? (
        <span
          className="production-ring-card__figma-line production-ring-card__figma-line--delay-diagonal"
          aria-hidden="true"
        />
      ) : null}

      {delayedValue > 0 ? (
        <span
          className="production-ring-card__figma-line production-ring-card__figma-line--delay-horizontal"
          aria-hidden="true"
        />
      ) : null}

      {/* Запізнення */}

      <button
        type="button"
        className={`production-ring-card__figma-metric production-ring-card__figma-metric--delayed ${
          selectedSection === STATUS.delayed ? "is-selected" : ""
        }`}
        onClick={() => selectSection(STATUS.delayed)}
      >
        <span className="production-ring-card__figma-title">
          {t("production_statistics.delayed")}
        </span>

        <strong className="production-ring-card__figma-value">
          <span className="production-ring-card__figma-icon">
            <AppIcon name="FactorySuccessIcon" />
          </span>

          {formatPercent(delayedPercent)}

        </strong>

        <small>{formatNumber(delayedCount)} {t("production_statistics.order")}{averageDelayDays != null && <><br />{t("production_statistics.average")} {formatDays(averageDelayDays)} дн.</>}</small>
      </button>

      {/* У виробництві */}

      <button
        type="button"
        className={`production-ring-card__figma-metric production-ring-card__figma-metric--not-finished ${
          selectedSection === STATUS.notFinished ? "is-selected" : ""
        }`}
        onClick={() => selectSection(STATUS.notFinished)}
      >
        <span className="production-ring-card__figma-title">
          {t("production_statistics.in_production")}
        </span>

        <strong className="production-ring-card__figma-value">
          <span className="production-ring-card__figma-icon">
            <AppIcon name="InFactoryIcon" />
          </span>

          <span className="production-ring-card__work-counts">
            {formatNumber(notFinishedCount)} / {formatNumber(notFinishedConstructions)}
          </span>
        </strong>

        <small>{t("production_statistics.orders")} / {t("production_statistics.constructions")}</small>
      </button>
    </div>
  );
}

function DashboardProfileChart({ months, portfolio, dealerGuid, dealerGroup }) {
  const [rows, setRows] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setRows(null);
    setFailed(false);
    const controller = new AbortController();
    async function loadMonth({ from, to, label }) {
      const { data } = await axiosInstance.get('/production-unified-analytics/', {
        params: { date_from: from, date_to: to, ...(portfolio ? { portfolio: 1, dealer_group: dealerGroup || undefined } : { contractor_guid: dealerGuid }) },
        signal: controller.signal,
        timeout: 60000,
      });
      const totals = new Map();
      let count = 0;
      for (const item of data.profile_systems ?? []) {
        if (!['Вікна 76 мм', 'Двері 76 мм'].includes(resolveProfileSystemGroup(item.profile_system))) continue;
        count += Number(item.total_constructions) || 0;
        const currency = normalizeAnalyticsCurrency(item.currency);
        totals.set(currency, (totals.get(currency) || 0) + (Number(item.total_sum) || 0));
      }
      return { from, label, count, totals };
    }
    async function loadYear() {
      const result = [];
      for (let index = 0; index < months.length && !controller.signal.aborted; index += 3) {
        result.push(...await Promise.all(months.slice(index, index + 3).map(loadMonth)));
      }
      return result;
    }
    loadYear().then(result => {
      if (!controller.signal.aborted) setRows(result);
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [months, portfolio, dealerGuid, dealerGroup]);

  const currencies = [...new Set(rows?.flatMap(row => [...row.totals.keys()]))];
  const currency = currencies.find(code => ["грн", "UAH"].includes(code)) || currencies[0];
  const chartRows = rows?.map(row => ({
    ...row,
    amount: row.totals.get(currency) ?? null,
  }));
  const peakCount = Math.max(0, ...(chartRows ?? []).map(row => row.count));
  const peakAmount = Math.max(0, ...(chartRows ?? []).map(row => row.amount ?? 0));
  const compactAmount = new Intl.NumberFormat("uk-UA", { notation: "compact", maximumFractionDigits: 1 });


  return <article className="dashboard-profile-chart">
    <div className="production-design__eyebrow">Система 76 мм · {months[0].from.slice(0, 4)}</div>
    {rows && <div className="dashboard-profile-chart__legend">
      <span>Конструкції</span>
      {currency && <span>Сума ({currency})</span>}
    </div>}
    {failed ? <small>Не вдалося завантажити дані.</small> : !rows ? <div className="dashboard-profile-placeholder" role="status">Завантажуємо…</div> : (
      <div className="dashboard-profile-chart__scroll">
        <div style={{ minWidth: chartRows.length * 39 }}>
          <ResponsiveContainer width="100%" height={118}>
            <ComposedChart data={chartRows} margin={{ top: 5, right: 4, bottom: 0, left: 4 }}>
              <defs>
                <linearGradient id="profile76-constructions" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#d0f65e" />
                  <stop offset="100%" stopColor="#94c91e" />
                </linearGradient>
              </defs>
              <XAxis dataKey="label" interval={0} tickLine={false} tick={{ fontSize: 10, fill: "#cbd3dc" }} axisLine={{ stroke: "#53616d" }} height={18} />
              <YAxis yAxisId="count" hide domain={[0, max => Math.max(1, max * 1.45)]} />
              <YAxis yAxisId="amount" hide domain={[0, max => Math.max(1, max * 1.2)]} />
              {chartRows.filter(row => peakCount > 0 && row.count === peakCount).map(row => (
                <ReferenceArea key={row.from} x1={row.label} x2={row.label} yAxisId="count" fill="#ffd84a" fillOpacity={0.23} stroke="#ed8b33" strokeOpacity={0.85} />
              ))}
              <Tooltip content={({ active, payload }) => {
                const row = payload?.[0]?.payload;
                if (!active || !row) return null;
                return <div className="dashboard-profile-chart__tooltip">
                  <strong>{row.label}</strong>
                  <div>{formatNumber(row.count)} конструкцій</div>
                  {[...row.totals].map(([code, total]) => <div key={code}>{formatCurrency(total, code)}</div>)}
                </div>;
              }} />
              <Bar yAxisId="count" dataKey="count" fill="url(#profile76-constructions)" radius={[5, 5, 4, 4]} maxBarSize={28} isAnimationActive={false}>
                <LabelList dataKey="count" position="insideTop" fill="#252e13" fontSize={9} formatter={value => value > 0 ? value : ""} />
              </Bar>
              {currency && <Line yAxisId="amount" dataKey="amount" stroke="#50c9ec" strokeWidth={2} dot={{ r: 2.5, fill: "#233441", strokeWidth: 1.5 }} isAnimationActive={false}>
                <LabelList dataKey="amount" content={({ x, y, value }) => {
                  if (value == null || x == null || y == null) return null;
                  const label = compactAmount.format(value);
                  const isPeak = peakAmount > 0 && value === peakAmount;
                  const width = label.length * 5.5 + 8;
                  return <g>
                    {isPeak && <rect x={x - width / 2} y={y - 17} width={width} height={13} rx={3} fill="#19586a" />}
                    <text x={x} y={y - 7} textAnchor="middle" fill={isPeak ? "#d5f8ff" : "#e1edf4"} fontSize={9} fontWeight={isPeak ? 700 : 400}>{label}</text>
                  </g>;
                }} />
              </Line>}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>
    )}

  </article>;
}

function getAverageCheckCurrencyRows(meta) {
    const rows = Array.isArray(meta.currency_totals) && meta.currency_totals.length
      ? meta.currency_totals
      : [{ currency: "грн", avg_check: meta.avg_check, total_sum: meta.total_sum, orders_count: meta.orders_count, total_constructions: meta.total_constructions }];

    return rows
      .map((item) => {
        const ordersCount = Number(item.orders_count || 0);
        const avgCheck = item.avg_check !== undefined && item.avg_check !== null
          ? Number(item.avg_check || 0)
          : ordersCount
            ? Number(item.total_sum || 0) / ordersCount
            : 0;

        return {
          currency: normalizeAnalyticsCurrency(item.currency),
          avg_check: avgCheck,
          avg_construction: Number(item.total_constructions) > 0 ? Number(item.total_sum || 0) / Number(item.total_constructions) : null,
          orders_count: ordersCount,
        };
      })
      .filter((item) => item.avg_check > 0 || item.orders_count > 0);
}

function getTurnoverRows(meta) {
  return meta.currency_totals?.length ? meta.currency_totals : [{ currency: "грн", total_sum: meta.total_sum }];
}

const averageCheckMetrics = [
  { key: "avg_check", label: "На замовлення" },
  { key: "avg_construction", label: "На конструкцію" },
];

function AverageCheckComparison({ currentRows, previousRows, status }) {
  const sharedCurrency = currentRows.length === 1 && previousRows.length === 1
    && currentRows[0].currency === previousRows[0].currency;
  return <table className="dashboard-average-comparison">
    <thead><tr>
      <th scope="col"><span className="sr-only">Період</span></th>
      {averageCheckMetrics.map(({ key, label }) => <th key={key} scope="col">{label}</th>)}
    </tr></thead>
    <tbody>
      <tr className="dashboard-average-comparison__current">
        <th scope="row">Основний</th>
        {averageCheckMetrics.map(({ key }) => <td key={key}>
          {currentRows.length ? currentRows.map(row => <div key={row.currency}>
            {row[key] == null ? "—" : formatCurrency(row[key], row.currency)}
          </div>) : "—"}
        </td>)}
      </tr>
      <tr>
        <th scope="row">Попередній</th>
        {previousRows.length ? averageCheckMetrics.map(({ key, label }) => <td key={key}>
          {previousRows.map(row => <div className="dashboard-average-comparison__previous" key={row.currency}>
            <b>{row[key] == null ? "—" : sharedCurrency ? <>
              {formatNumber(row[key])}<span className="sr-only"> {row.currency}</span>
            </> : formatCurrency(row[key], row.currency)}</b>
            <MetricChange current={currentRows.find(current => current.currency === row.currency)?.[key]} previous={row[key]} label={`Зміна середнього чека · ${label.toLowerCase()}`} />
          </div>)}
        </td>) : <td colSpan={2}><small role="status">{status || "—"}</small></td>}
      </tr>
    </tbody>
  </table>;
}

export default function ProductionStatisticsPage({ portfolio = false, allDealers = false, summaryOnly = portfolio, summaryVariant = "classic", summaryPeriod = "month", dashboardPeriod, monthControls, compactPeriodToolbar = false, comparisonPeriod: dashboardComparisonPeriod, profileMonths }) {
  const { t, i18n } = useTranslation();
  const getProductionStatusLabel = (status) => {
    const key = {
      "Вчасно": "in_time",
      "Запізнення": "delayed",
      "У виробництві": "in_production",
      all: "all_abc",
    }[status];
    return key ? t(`production_statistics.${key}`) : status;
  };
  const [queryParams] = useSearchParams();
  const now = new Date();
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Kiev" }).format(now);
  const monthStart = new Date(now.getFullYear(), now.getMonth(), 1);
  const monthEnd = new Date(now.getFullYear(), now.getMonth() + 1, 0);

  const { dealerGuid, setDealerGuid, isAdmin, isLoading: dealerContextLoading } =
    useDealerContext({ defaultAll: portfolio, allowGroups: true });
  const { role } = useAuthGetRole();
  const dealerGroup = portfolio ? "" : dealerGroupForSelection(dealerGuid) || "";
  const aggregateDealers = portfolio || (isAdmin && isAggregateDealerSelection(dealerGuid));
  const loadDealerDetails = !summaryOnly;
  const [savedPeriod] = useState(() => readOrderReportPeriod());
  const initialFrom = dashboardPeriod?.from || (summaryOnly ? savedPeriod?.dateFrom || formatDateInput(summaryPeriod === "year" ? new Date(now.getFullYear(), 0, 1) : monthStart) : queryParams.get("date_from") || savedPeriod?.dateFrom || formatDateInput(monthStart));
  const requestedTo = dashboardPeriod?.to || (summaryOnly ? savedPeriod?.dateTo || formatDateInput(summaryPeriod === "year" ? new Date(now.getFullYear(), 11, 31) : monthEnd) : queryParams.get("date_to") || savedPeriod?.dateTo || today);
  const initialTo = !summaryOnly && requestedTo > today ? today : requestedTo;
  const requestedDealerGuid = queryParams.get("contractor_guid") || "";
  const pageRootRef = useRef(null);
  const orderDetailsRef = useRef(null);
  const constructionDetailsRef = useRef(null);
  const timelinessChartRef = useRef(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [dashboardData, setDashboardData] = useState(null);
  const [unifiedData, setUnifiedData] = useState(null);
  const [comparisonData, setComparisonData] = useState(null);
  const [selectedAbc, setSelectedAbc] = useState("all");
  const [selectedStatus, setSelectedStatus] = useState("all");
  const [detailsComparisonFrom, setDetailsComparisonFrom] = useState(null);
  const [showOrderDetails, setShowOrderDetails] = useState(false);
  const [pdfOrder, setPdfOrder] = useState(null);
  const [activeConstructionCategory, setActiveConstructionCategory] = useState(null);
  const [activeConstructionSubCategory, setActiveConstructionSubCategory] =
    useState(null);
  const [activeAnalyticsSection, setActiveAnalyticsSection] = useState("systems");
  const [activeAnalyticsMetric, setActiveAnalyticsMetric] = useState("total_constructions");
  const [selectedAnalyticsCurrency, setSelectedAnalyticsCurrency] = useState("грн");
  const [timelinessChartWidth, setTimelinessChartWidth] = useState(0);
  const [isDarkTheme, setIsDarkTheme] = useState(() => {
    if (typeof document === "undefined") {
      return true;
    }

    return document.body.classList.contains("dark-theme");
  });

  const [dateInputs, setDateInputs] = useState({
    from: initialFrom,
    to: initialTo,
  });
  const [searchParams, setSearchParams] = useState({
    from: initialFrom,
    to: initialTo,
  });

  useEffect(() => {
    if (!portfolio && !dealerContextLoading && isAdmin && requestedDealerGuid) {
      setDealerGuid(requestedDealerGuid);
    }
  }, [dealerContextLoading, isAdmin, portfolio, requestedDealerGuid, setDealerGuid]);

  useEffect(() => {
    if (typeof document === "undefined") {
      return undefined;
    }

    const syncTheme = () => {
      setIsDarkTheme(document.body.classList.contains("dark-theme"));
    };

    syncTheme();

    const observer = new MutationObserver(syncTheme);
    observer.observe(document.body, {
      attributes: true,
      attributeFilter: ["class"],
    });

    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = timelinessChartRef.current;

    if (!element) {
      return undefined;
    }

    const updateWidth = () => {
      setTimelinessChartWidth(Math.max(Math.floor(element.clientWidth || 0), 0));
    };

    updateWidth();

    let observer;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(() => {
        updateWidth();
      });
      observer.observe(element);
    }

    window.addEventListener("resize", updateWidth);
    const frameId = requestAnimationFrame(updateWidth);

    return () => {
      if (observer) {
        observer.disconnect();
      }
      window.removeEventListener("resize", updateWidth);
      cancelAnimationFrame(frameId);
    };
  }, [dashboardData]);

  useEffect(() => {
    if (dealerContextLoading) {
      return;
    }

    if (!portfolio && isAdmin && !dealerGuid) {
      setDashboardData(null);
      setUnifiedData(null);
      setComparisonData(null);
      setLoading(false);
      return;
    }

    let isCancelled = false;

    async function loadDashboard() {
      setLoading(true);
      setError(null);

      try {
        const params = {
          date_from: searchParams.from,
          date_to: searchParams.to,
          ...(aggregateDealers ? { portfolio: 1, dealer_group: dealerGroup || undefined } : { contractor_guid: dealerGuid }),
        };
        const [timelinessResponse, unifiedResponse, comparisonResponse] = await Promise.all([
          axiosInstance.get("/production-timeliness/", { params, timeout: 60000 }),
          !loadDealerDetails ? null : axiosInstance.get("/production-unified-analytics/", { params, timeout: 60000 }),
          !loadDealerDetails ? null : axiosInstance.get("/dealer-portal-comparison/", { params, timeout: 60000 }),
        ]);

        if (!isCancelled) {
          setDashboardData(timelinessResponse.data);
          setUnifiedData(unifiedResponse?.data);
          setComparisonData(comparisonResponse?.data);
        }
      } catch (err) {
        if (isCancelled) {
          return;
        }

        const message =
          err?.response?.data?.detail ||
          err?.response?.data?.error ||
          t("production_statistics.load_error");
        setError(message);
        setDashboardData(null);
        setUnifiedData(null);
        setComparisonData(null);
      } finally {
        if (!isCancelled) {
          setLoading(false);
        }
      }
    }

    loadDashboard();

    return () => {
      isCancelled = true;
    };
  }, [aggregateDealers, dealerGroup, dealerContextLoading, dealerGuid, isAdmin, loadDealerDetails, portfolio, searchParams, t]);

  const canCompareMonths = role === "admin";
  const [analyticsComparison, setAnalyticsComparison] = useState(() => queryParams.get("compare_from") && queryParams.get("compare_to") ? { from: queryParams.get("compare_from"), to: queryParams.get("compare_to") } : queryParams.get("compare_month") || "");
  const [appliedAnalyticsComparison, setAppliedAnalyticsComparison] = useState(analyticsComparison);
  const comparisonPeriod = canCompareMonths
    ? (summaryOnly ? dashboardComparisonPeriod : getDashboardComparisonPeriod(appliedAnalyticsComparison, searchParams.from, today, searchParams.to))
    : null;
  const comparisonFrom = comparisonPeriod?.from;
  const comparisonTo = comparisonPeriod?.to;
  const [monthlyComparison, setMonthlyComparison] = useState(null);

  useEffect(() => {
    if (!comparisonFrom || !comparisonTo || dealerContextLoading || (!aggregateDealers && !dealerGuid)) return;
    const controller = new AbortController();
    setMonthlyComparison(null);
    axiosInstance.get("/production-timeliness/", {
      params: {
        date_from: comparisonFrom,
        date_to: comparisonTo,
        ...(aggregateDealers ? { portfolio: 1, dealer_group: dealerGroup || undefined } : { contractor_guid: dealerGuid }),
      },
      signal: controller.signal,
      timeout: 60000,
    }).then(({ data }) => {
      if (!controller.signal.aborted) setMonthlyComparison({ from: comparisonFrom, to: comparisonTo, data });
    }).catch(() => {
      if (!controller.signal.aborted) setMonthlyComparison({ from: comparisonFrom, to: comparisonTo, error: true });
    });
    return () => controller.abort();
  }, [comparisonFrom, comparisonTo, aggregateDealers, dealerGroup, dealerGuid, dealerContextLoading]);

  const comparisonResult = monthlyComparison?.from === comparisonFrom && monthlyComparison?.to === comparisonTo ? monthlyComparison : null;
  const comparisonMeta = comparisonResult?.data?.meta;
  const comparisonCompleted = Number(comparisonMeta?.in_time_count || 0) + Number(comparisonMeta?.delayed_count || 0);
  const comparisonOnTimeDays = (comparisonResult?.data?.orders ?? [])
    .filter(order => order.production_status === "Вчасно")
    .map(order => calculateDaysBetween(order.order_date, order.ready_production_max))
    .filter(days => days !== null);
  const comparisonAverageDays = comparisonOnTimeDays.length
    ? comparisonOnTimeDays.reduce((sum, days) => sum + days, 0) / comparisonOnTimeDays.length
    : null;
  const comparisonDelayedPercent = comparisonCompleted ? 100 * comparisonMeta.delayed_count / comparisonCompleted : 0;
  const comparisonLabel = comparisonFrom && `${formatDate(comparisonFrom, i18n.language)}–${formatDate(comparisonTo, i18n.language)}`;
  const currentLabel = `${formatDate(searchParams.from, i18n.language)}–${formatDate(searchParams.to, i18n.language)}`;
  const comparisonStatus = comparisonResult?.error ? "Не вдалося завантажити порівняння."
    : !comparisonMeta ? "Завантажуємо порівняння…" : "За період порівняння даних немає.";

  const summary = dashboardData?.summary || [];
  const orders = dashboardData?.orders || [];
  const showDealer = dashboardData?.show_dealer === true;
  const notFinishedConstructions = orders.reduce((total, order) => (
    order.production_status === "У виробництві" ? total + (Number(order.constructions_count) || 0) : total
  ), 0);
  const meta = dashboardData?.meta || {};
  const completedTopOrdersCount = Number(meta.in_time_count || 0) + Number(meta.delayed_count || 0);
  const topInTimePercent = completedTopOrdersCount > 0 ? (Number(meta.in_time_count || 0) / completedTopOrdersCount) * 100 : 0;
  const topDelayedPercent = completedTopOrdersCount > 0 ? (Number(meta.delayed_count || 0) / completedTopOrdersCount) * 100 : 0;
  const averageCheckCurrencyRows = getAverageCheckCurrencyRows(meta);

  const profileSystems = unifiedData?.profile_systems || [];
  const furniture = unifiedData?.furniture || [];
  const profileColors = unifiedData?.profile_colors || [];
  const volumeDynamics = unifiedData?.volume_dynamics || [];
  const efficiencyDynamics = unifiedData?.efficiency_dynamics || [];
  const constructionPortfolio = unifiedData?.construction_portfolio || [];

  const analyticsCurrencies = useMemo(() => {
    const values = [
      ...(meta.currency_totals || []).map((item) => item.currency),
      ...orders.map((item) => item.currency),
      ...profileSystems.map((item) => item.currency),
      ...furniture.map((item) => item.currency),
      ...profileColors.map((item) => item.currency),
      ...(comparisonData?.selected_dealers || []).map((item) => item.currency),
    ].filter(Boolean).map(normalizeAnalyticsCurrency);
    return Array.from(new Set(values.length ? values : ["грн"]));
  }, [comparisonData, furniture, meta.currency_totals, orders, profileColors, profileSystems]);

  useEffect(() => {
    if (!analyticsCurrencies.includes(selectedAnalyticsCurrency)) {
      setSelectedAnalyticsCurrency(analyticsCurrencies[0] || "грн");
    }
  }, [analyticsCurrencies, selectedAnalyticsCurrency]);

  const isMoneyAnalyticsMetric = activeAnalyticsMetric === "total_sum" || activeAnalyticsMetric === "avg_check";

  const showingComparisonDetails = Boolean(comparisonFrom && detailsComparisonFrom === comparisonFrom && comparisonResult?.data);
  const detailsOrders = showingComparisonDetails ? comparisonResult.data.orders ?? [] : orders;
  const detailsSummary = showingComparisonDetails ? comparisonResult.data.summary ?? [] : summary;
  const detailsShowDealer = showingComparisonDetails ? comparisonResult.data.show_dealer === true : showDealer;

  const abcTabs = useMemo(() => {
    const present = Array.from(new Set(detailsSummary.map((item) => item.abc).filter(Boolean)));
    return ["all", ...present];
  }, [detailsSummary]);

  const filteredOrders = useMemo(() => {
    return detailsOrders.filter((order) => {
      const abcMatch = selectedAbc === "all" || order.abc === selectedAbc;
      const statusMatch =
        selectedStatus === "all" || order.production_status === selectedStatus;
      return abcMatch && statusMatch;
    }).map((order) => ({
      ...order,
      production_days: calculateDaysBetween(order.order_date, order.ready_production_max),
    }));
  }, [detailsOrders, selectedAbc, selectedStatus]);

  const chartData = useMemo(() => {
    return summary.map((item) => ({
      abc: item.abc,
      "Вчасно": item.in_time_count,
      "Запізнення": item.delayed_count,
      "У виробництві": item.not_finished_count,
    }));
  }, [summary]);

  const timelinessChartHeight = useMemo(() => {
    if (timelinessChartWidth <= 420) {
      return 430;
    }
    if (timelinessChartWidth <= 720) {
      return 500;
    }
    return 560;
  }, [timelinessChartWidth]);

  const timelinessTheme = useMemo(() => {
    if (isDarkTheme) {
      return {
        grid: "#585450",
        axis: "#aeaeae",
        ticks: "#ffffff",
        legend: "#aeaeae",
      };
    }

    return {
      grid: "#d8dee7",
      axis: "#8a97a8",
      ticks: "#314154",
      legend: "#5f6d7e",
    };
  }, [isDarkTheme]);

  const completedOrders = useMemo(() => {
    return [...orders]
      .map((item) => ({
        ...item,
        production_days: calculateDaysBetween(item.order_date, item.ready_production_max),
      }))
      .filter((item) => item.production_days !== null);
  }, [orders]);

  const fastestByAbc = useMemo(() => {
    const groups = {};

    completedOrders.forEach((order) => {
      const abcKey = order.abc || "Other";
      if (!groups[abcKey]) {
        groups[abcKey] = [];
      }
      groups[abcKey].push(order);
    });

    return Object.entries(groups)
      .sort(([abcA], [abcB]) => {
        const order = { A: 1, B: 2, C: 3, Other: 4 };
        return (order[abcA] || 99) - (order[abcB] || 99);
      })
      .map(([abc, items]) => ({
        abc,
        items: [...items]
          .sort((a, b) => Number(a.production_days || 0) - Number(b.production_days || 0))
          .slice(0, 1),
      }));
  }, [completedOrders]);

  const fastestCards = useMemo(() => {
    return ["A", "B", "C"].map((abcKey) => {
      const group = fastestByAbc.find((item) => item.abc === abcKey);
      return {
        abc: abcKey,
        order: group?.items?.[0] || null,
      };
    });
  }, [fastestByAbc]);

  const inTimeProductionDays = useMemo(() => {
    const stats = completedOrders
      .filter((order) => order.production_status === "Вчасно")
      .reduce(
        (accumulator, order) => {
          const abcKey = order.abc || "Other";
          const days = Number(order.production_days || 0);

          accumulator.totalDays += days;
          accumulator.totalCount += 1;

          if (!accumulator.byAbc[abcKey]) {
            accumulator.byAbc[abcKey] = { totalDays: 0, totalCount: 0 };
          }

          accumulator.byAbc[abcKey].totalDays += days;
          accumulator.byAbc[abcKey].totalCount += 1;

          return accumulator;
        },
        { totalDays: 0, totalCount: 0, byAbc: {} },
      );

    const overallAverage =
      stats.totalCount > 0 ? stats.totalDays / stats.totalCount : null;

    const averageByAbc = Object.fromEntries(
      Object.entries(stats.byAbc).map(([abcKey, value]) => [
        abcKey,
        value.totalCount > 0 ? value.totalDays / value.totalCount : null,
      ]),
    );

    return { overallAverage, averageByAbc };
  }, [completedOrders]);

  const abcSummaryCards = useMemo(() => {
    const summaryMap = new Map(summary.map((item) => [item.abc, item]));

    return ABC_CARD_ORDER.map((abcKey) => {
      const existing = summaryMap.get(abcKey);
      return (
        existing || {
          abc: abcKey,
          in_time_percent: 0,
          orders_count: 0,
          in_time_count: 0,
          delayed_count: 0,
          not_finished_count: 0,
        }
      );
    });
  }, [summary]);

  const profileSystemsForChart = useMemo(
    () =>
      profileSystems.map((item) => ({
        ProfileSystem: item.profile_system,
        OrdersCount: item.orders_count,
      })),
    [profileSystems],
  );

  const profileColorsForChart = useMemo(
    () =>
      profileColors.map((item) => ({
        ProfileColor: item.name,
        OrdersCount: item.orders_count,
      })),
    [profileColors],
  );

  const profileSystemsSorted = useMemo(
    () => [...profileSystems].sort((a, b) => b.total_constructions - a.total_constructions),
    [profileSystems],
  );

  const groupedProfileSystems = useMemo(() => {
    const groupsMap = new Map(
      PROFILE_SYSTEM_GROUPS.map((group) => [
        group.label,
        {
          key: group.key,
          label: group.label,
          items: [],
        },
      ]),
    );

    profileSystemsSorted.forEach((item) => {
      const groupLabel = resolveProfileSystemGroup(item.profile_system);
      const targetGroup = groupsMap.get(groupLabel) || groupsMap.get("Інше");

      if (!targetGroup) {
        return;
      }

      targetGroup.items.push({
        label: item.profile_system,
        total_constructions: Number(item.total_constructions || 0),
        orders_count: Number(item.orders_count || 0),
        total_sum: Number(item.total_sum || 0),
        avg_check: Number(item.avg_check || 0),
        currency: normalizeAnalyticsCurrency(item.currency),
      });
    });

    return Array.from(groupsMap.values())
      .map((group) => ({
        ...group,
        displayLabel:
          group.label === "Інше"
            ? `Інше (${Array.from(
                new Set(group.items.map((item) => item.label).filter(Boolean)),
              ).join(", ")})`
            : group.label,
        items: [...group.items].sort(
          (left, right) => Number(right.total_constructions || 0) - Number(left.total_constructions || 0),
        ),
      }))
      .filter((group) => group.items.length > 0);
  }, [profileSystemsSorted]);

  const analyticsSections = useMemo(
    () => [
      {
        key: "systems",
        label: t("production_statistics.profile_systems"),
        icon: "windows",
        iconKind: "app",
        eyebrow: "Profile systems",
        count: profileSystems.length,
        countLabel: t("production_statistics.systems"),
        groupedItems: groupedProfileSystems,
        items: profileSystemsSorted.map((item) => ({
          label: item.profile_system,
          total_constructions: Number(item.total_constructions || 0),
          orders_count: Number(item.orders_count || 0),
          total_sum: Number(item.total_sum || 0),
          avg_check: Number(item.avg_check || 0),
          currency: normalizeAnalyticsCurrency(item.currency),
        })),
        metrics: [
          { key: "total_constructions", label: t("production_statistics.constructions"), icon: "windows", accent: "#B4D947" },
          { key: "orders_count", label: t("production_statistics.orders"), icon: "listCalc", accent: "#6B98BF" },
          { key: "avg_check", label: t("production_statistics.average_check"), icon: "moneyGreen", accent: "#6B98BF" },
          { key: "total_sum", label: t("production_statistics.turnover"), icon: "money", accent: "#6B98BF" },
        ],
      },
      {
        key: "colors",
        label: t("production_statistics.profile_colors"),
        icon: "filters",
        iconKind: "app",
        eyebrow: "Profile colors",
        count: profileColors.length,
        countLabel: t("production_statistics.colors"),
        items: profileColors.map((item) => ({
          label: item.name,
          total_constructions: Number(item.total_constructions || 0),
          orders_count: Number(item.orders_count || 0),
          total_sum: Number(item.total_sum || 0),
          currency: normalizeAnalyticsCurrency(item.currency),
        })),
        metrics: [
          { key: "total_constructions", label: t("production_statistics.constructions"), icon: "windows", accent: "#B4D947" },
          { key: "orders_count", label: t("production_statistics.orders"), icon: "listCalc", accent: "#6B98BF" },
          { key: "total_sum", label: t("production_statistics.turnover"), icon: "money", accent: "#6B98BF" },
        ],
      },
      {
        key: "hardware",
        label: t("production_statistics.hardware"),
        iconKind: "fa",
        eyebrow: "Hardware and extras",
        count: furniture.length,
        countLabel: t("production_statistics.positions"),
        items: furniture.map((item) => ({
          label: item.name,
          total_constructions: Number(item.total_constructions || 0),
          orders_count: Number(item.orders_count || 0),
          total_sum: Number(item.total_sum || 0),
          currency: normalizeAnalyticsCurrency(item.currency),
        })),
        metrics: [
          { key: "total_constructions", label: t("production_statistics.constructions"), icon: "windows", accent: "#B4D947" },
          { key: "orders_count", label: t("production_statistics.orders"), icon: "listCalc", accent: "#6B98BF" },
          { key: "total_sum", label: t("production_statistics.turnover"), icon: "money", accent: "#6B98BF" },
        ],
      },
    ],
    [furniture, groupedProfileSystems, profileColors, profileSystems.length, profileSystemsSorted, t],
  );

  const activeAnalyticsConfig = useMemo(() => {
    return (
      analyticsSections.find((item) => item.key === activeAnalyticsSection) ||
      analyticsSections[0] ||
      null
    );
  }, [activeAnalyticsSection, analyticsSections]);

  useEffect(() => {
    if (!activeAnalyticsConfig) {
      return;
    }

    const hasMetric = activeAnalyticsConfig.metrics.some(
      (metric) => metric.key === activeAnalyticsMetric,
    );

    if (!hasMetric) {
      setActiveAnalyticsMetric(activeAnalyticsConfig.metrics[0]?.key || "total_constructions");
    }
  }, [activeAnalyticsConfig, activeAnalyticsMetric]);

  const activeAnalyticsMetricConfig = useMemo(() => {
    return (
      activeAnalyticsConfig?.metrics.find((item) => item.key === activeAnalyticsMetric) ||
      activeAnalyticsConfig?.metrics[0] ||
      null
    );
  }, [activeAnalyticsConfig, activeAnalyticsMetric]);

  const analyticsDisplayItems = useMemo(() => {
    if (!activeAnalyticsConfig || !activeAnalyticsMetricConfig) {
      return [];
    }

    const items = isMoneyAnalyticsMetric
      ? activeAnalyticsConfig.items.filter((item) => normalizeAnalyticsCurrency(item.currency) === selectedAnalyticsCurrency)
      : activeAnalyticsConfig.items;

    return [...items]
      .sort(
        (left, right) =>
          Number(right[activeAnalyticsMetricConfig.key] || 0) -
          Number(left[activeAnalyticsMetricConfig.key] || 0),
      )
      .slice(0, 17);
  }, [activeAnalyticsConfig, activeAnalyticsMetricConfig, isMoneyAnalyticsMetric, selectedAnalyticsCurrency]);

  const analyticsGroupedDisplayItems = useMemo(() => {
    if (activeAnalyticsSection !== "systems" || !activeAnalyticsConfig?.groupedItems?.length) {
      return [];
    }

    return activeAnalyticsConfig.groupedItems.map((group) => {
      const items = isMoneyAnalyticsMetric
        ? group.items.filter((item) => normalizeAnalyticsCurrency(item.currency) === selectedAnalyticsCurrency)
        : group.items;
      const ordersCount = items.reduce(
        (sum, item) => sum + Number(item.orders_count || 0),
        0,
      );
      const totalSum = items.reduce(
        (sum, item) => sum + Number(item.total_sum || 0),
        0,
      );
      return {
      ...group,
      total_constructions: items.reduce(
        (sum, item) => sum + Number(item.total_constructions || 0),
        0,
      ),
      orders_count: ordersCount,
      total_sum: totalSum,
      avg_check: ordersCount ? totalSum / ordersCount : 0,
      currency: selectedAnalyticsCurrency,
    };
    }).filter((group) => !isMoneyAnalyticsMetric || Number(group[activeAnalyticsMetric] || 0) > 0);
  }, [activeAnalyticsConfig, activeAnalyticsMetric, activeAnalyticsSection, isMoneyAnalyticsMetric, selectedAnalyticsCurrency]);

  const analyticsMaxValue = useMemo(() => {
    const sourceItems =
      activeAnalyticsSection === "systems" && analyticsGroupedDisplayItems.length
        ? analyticsGroupedDisplayItems
        : analyticsDisplayItems;

    return Math.max(
      ...sourceItems.map((item) => Number(item[activeAnalyticsMetric] || 0)),
      1,
    );
  }, [
    activeAnalyticsMetric,
    activeAnalyticsSection,
    analyticsDisplayItems,
    analyticsGroupedDisplayItems,
  ]);

  const analyticsScaleValues = useMemo(() => {
    return Array.from({ length: 6 }, (_, index) =>
      Math.round((analyticsMaxValue / 5) * index),
    );
  }, [analyticsMaxValue]);

  const groupedConstructionPortfolio = useMemo(() => {
    const groups = {};

    constructionPortfolio.forEach((item) => {
      const type = item.construction_type_name_ua?.trim();
      const isUnspecifiedConstruction = (!CATEGORY_MAPPING[type] || type === "Інше") && /м\/п конструкц/i.test(item.item_name_ua || "");
      const category = isUnspecifiedConstruction
        ? /двер/i.test(`${type || ""} ${item.complexity_ua || ""}`) ? "Двері"
          : /вік|окн/i.test(`${type || ""} ${item.complexity_ua || ""}`) ? "Вікна" : "Інші конструкції"
        : CATEGORY_MAPPING[type] || "Додатки";

      if (!groups[category]) {
        groups[category] = {
          name: category,
          total_quantity: 0,
          unique_orders_count: 0,
          items: [],
        };
      }

      groups[category].total_quantity += Number(item.total_quantity || 0);
      groups[category].unique_orders_count += Number(item.unique_orders_count || 0);
      groups[category].items.push(item);
    });

    return Object.values(groups)
      .map((group) => ({
        ...group,
        items: [...group.items].sort(
          (a, b) => Number(b.total_quantity || 0) - Number(a.total_quantity || 0),
        ),
      }))
      .sort((a, b) => b.total_quantity - a.total_quantity);
  }, [constructionPortfolio]);

  const constructionDonutData = useMemo(
    () =>
      groupedConstructionPortfolio.map((group) => ({
        name: group.name,
        value: group.total_quantity,
      })),
    [groupedConstructionPortfolio],
  );

  const activeConstructionGroup = useMemo(
    () =>
      groupedConstructionPortfolio.find(
        (group) => group.name === activeConstructionCategory,
      ) || null,
    [groupedConstructionPortfolio, activeConstructionCategory],
  );

  const constructionSubCategories = useMemo(() => {
    if (!activeConstructionGroup) {
      return [];
    }

    return Array.from(
      new Set(
        activeConstructionGroup.items
          .map((item) => item.construction_type_name_ua)
          .filter(Boolean),
      ),
    );
  }, [activeConstructionGroup]);

  const constructionTreemapData = useMemo(() => {
    if (!activeConstructionGroup) {
      return [];
    }

    return activeConstructionGroup.items
      .filter((item) => {
        if (!activeConstructionSubCategory) {
          return true;
        }
        return item.construction_type_name_ua === activeConstructionSubCategory;
      })
      .map((item) => ({
        name: `${item.construction_type_name_ua || item.item_name_ua} (${item.complexity_ua || "Стандарт"})`,
        value: Number(item.total_quantity || 0),
      }))
      .filter((item) => item.value > 0);
  }, [activeConstructionGroup, activeConstructionSubCategory]);

  const latestVolumePoint = useMemo(
    () => (volumeDynamics.length ? volumeDynamics[volumeDynamics.length - 1] : null),
    [volumeDynamics],
  );

  const latestEfficiencyPoint = useMemo(
    () =>
      efficiencyDynamics.length
        ? efficiencyDynamics[efficiencyDynamics.length - 1]
        : null,
    [efficiencyDynamics],
  );

  const comparisonSelectedDealer = useMemo(() => {
    if (aggregateDealers) return null;
    const rows = comparisonData?.selected_dealers || [];
    return rows.find((item) => normalizeAnalyticsCurrency(item.currency) === selectedAnalyticsCurrency)
      || comparisonData?.selected_dealer
      || null;
  }, [aggregateDealers, comparisonData, selectedAnalyticsCurrency]);
  const comparisonTotals = useMemo(() => {
    const rows = comparisonData?.totals_by_currency || [];
    return rows.find((item) => normalizeAnalyticsCurrency(item.currency) === selectedAnalyticsCurrency)
      || comparisonData?.totals
      || {};
  }, [comparisonData, selectedAnalyticsCurrency]);
  const comparisonInsights = useMemo(() => {
    const rows = comparisonData?.insights_by_currency || [];
    return rows.find((item) => normalizeAnalyticsCurrency(item.currency) === selectedAnalyticsCurrency)
      || comparisonData?.insights
      || {};
  }, [comparisonData, selectedAnalyticsCurrency]);
  const comparisonLeaderboard = useMemo(() => {
    return Array.isArray(comparisonData?.leaderboard)
      ? comparisonData.leaderboard
      : [];
  }, [comparisonData]);

  const comparisonLeader = useMemo(() => {
    if (!comparisonLeaderboard.length || !comparisonSelectedDealer) {
      return null;
    }

    const selectedRegion = normalizeRegionName(comparisonSelectedDealer.region_name || "");
    const currencyLeaderboard = comparisonLeaderboard.filter((item) => {
      return normalizeAnalyticsCurrency(item.currency) === normalizeAnalyticsCurrency(comparisonSelectedDealer.currency);
    });
    const regionalLeaderboard = currencyLeaderboard.filter((item) => {
      return normalizeRegionName(item.region_name || "") === selectedRegion;
    });
    const source = regionalLeaderboard.length ? regionalLeaderboard : currencyLeaderboard;

    return [...source].sort((left, right) => {
      const leftRegionalRank = Number(left.region_turnover_rank || Number.MAX_SAFE_INTEGER);
      const rightRegionalRank = Number(right.region_turnover_rank || Number.MAX_SAFE_INTEGER);
      if (regionalLeaderboard.length && leftRegionalRank !== rightRegionalRank) {
        return leftRegionalRank - rightRegionalRank;
      }

      const leftRank = Number(left.turnover_rank || Number.MAX_SAFE_INTEGER);
      const rightRank = Number(right.turnover_rank || Number.MAX_SAFE_INTEGER);

      if (leftRank !== rightRank) {
        return leftRank - rightRank;
      }

      return Number(right.total_turnover || 0) - Number(left.total_turnover || 0);
    })[0];
  }, [comparisonLeaderboard, comparisonSelectedDealer]);

  const comparisonMetricCards = useMemo(() => {
    if (!comparisonSelectedDealer) {
      return [];
    }

    return [
      {
        key: "turnover",
        label: t("production_statistics.turnover"),
        color: "#5CCCBD",
        iconName: "money",
        percent: calculateComparisonPercent(
          comparisonSelectedDealer.total_turnover,
          comparisonLeader?.total_turnover,
        ),
        valueLabel: formatCurrencyPlain(comparisonSelectedDealer.total_turnover, comparisonSelectedDealer.currency),
      },
      {
        key: "orders",
        label: t("production_statistics.orders"),
        color: "#F28A29",
        iconName: "listCalc",
        percent: calculateComparisonPercent(
          comparisonSelectedDealer.orders_count,
          comparisonLeader?.orders_count,
        ),
        valueLabel: `${formatNumber(comparisonSelectedDealer.orders_count)} ${t("production_statistics.orders")}`,
      },
      {
        key: "constructions",
        label: t("production_statistics.constructions"),
        color: "#6B99BF",
        iconName: "windows",
        percent: calculateComparisonPercent(
          comparisonSelectedDealer.total_constructions,
          comparisonLeader?.total_constructions,
        ),
        valueLabel: `${formatNumber(comparisonSelectedDealer.total_constructions)} ${t("production_statistics.constructions")}`,
      },
      {
        key: "avg-check",
        label: t("production_statistics.average_check"),
        color: "#944FD1",
        iconName: "moneyGreen",
        percent: calculateComparisonPercent(
          comparisonSelectedDealer.avg_check,
          comparisonLeader?.avg_check,
        ),
        valueLabel: formatCurrencyPlain(comparisonSelectedDealer.avg_check, comparisonSelectedDealer.currency),
      },
    ];
  }, [comparisonLeader, comparisonSelectedDealer, t]);

  const comparisonOverallPercent = useMemo(() => {
    if (!comparisonMetricCards.length) {
      return 0;
    }

    const totalPercent = comparisonMetricCards.reduce(
      (sum, item) => sum + Number(item.percent || 0),
      0,
    );

    return totalPercent / comparisonMetricCards.length;
  }, [comparisonMetricCards]);

  const handleSearch = () => {
    setSelectedAbc("all");
    setSelectedStatus("all");
    setShowOrderDetails(false);
    setActiveConstructionCategory(null);
    setActiveConstructionSubCategory(null);
    const { from, to } = dateInputs;
    saveOrderReportPeriod({ mode: "period", year: from.slice(0, 4), month: 0, dateFrom: from, dateTo: to });
    setSearchParams({ ...dateInputs });
  };

  const handleGenerate = () => {
    if (!dateInputs.from || !dateInputs.to || dateInputs.from > dateInputs.to) return;
    if (canCompareMonths && analyticsComparison && !getDashboardComparisonPeriod(analyticsComparison, dateInputs.from, today, dateInputs.to)) return;
    setAppliedAnalyticsComparison(canCompareMonths ? analyticsComparison : "");
    handleSearch();
  };

  const handleRingStatusClick = (statusLabel, isComparison = false) => {
    setDetailsComparisonFrom(isComparison === true ? comparisonFrom : null);
    setSelectedAbc("all");
    setSelectedStatus(statusLabel);
    setShowOrderDetails(true);

    requestAnimationFrame(() => {
      orderDetailsRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
  };

  const handleTimelinessBarClick = (entry, statusLabel) => {
    const abc = entry?.payload?.abc;
    if (!abc) {
      return;
    }

    setDetailsComparisonFrom(null);
    setSelectedAbc(abc);
    setSelectedStatus(statusLabel);
    setShowOrderDetails(true);

    requestAnimationFrame(() => {
      orderDetailsRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
  };

  const renderOrderPdfLink = (order) => order.order_id ? (
    <button
      type="button"
      className="production-design__order-pdf-link"
      aria-label={`PDF — ${order.order_number}`}
      onClick={() => setPdfOrder(order)}
    >
      {order.order_number}
    </button>
  ) : <strong>{order.order_number}</strong>;

  const hasData = summary.length > 0 || orders.length > 0;

  const handleConstructionCategorySelect = (categoryName) => {
    setActiveConstructionCategory(categoryName);
    setActiveConstructionSubCategory(null);
  };

  useEffect(() => {
    if (!activeConstructionCategory) {
      return;
    }

    requestAnimationFrame(() => {
      constructionDetailsRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
  }, [activeConstructionCategory]);

  const handleScrollToTop = () => {
    pageRootRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const analyticsLink = (
    <Link className="production-design__analytics-link" to={{
      pathname: "/statistics",
      search: new URLSearchParams({
        date_from: searchParams.from,
        date_to: searchParams.to,
        ...(comparisonFrom ? { compare_from: comparisonFrom, compare_to: comparisonTo } : {}),
      }).toString(),
    }}>
            {t("production_statistics.open_analytics", { defaultValue: "\u041f\u0435\u0440\u0435\u0439\u0442\u0438 \u0434\u043e \u0430\u043d\u0430\u043b\u0456\u0442\u0438\u043a\u0438" })}
          </Link>
  );

  const mainPeriodCaption = comparisonPeriod && <div className="dashboard-amount-period">Основний</div>;
  const comparisonPeriodCaption = <div className="dashboard-amount-period">Попередній</div>;
  const averageComparison = comparisonPeriod && <>
    {comparisonPeriodCaption}
    <div className="dashboard-comparison-metric">
              {comparisonMeta?.orders_count > 0 ? <>
                <strong className="production-design__average-value production-design__average-value--currencies">
                  <span>{getAverageCheckCurrencyRows(comparisonMeta).map(item => <b key={item.currency}>{formatNumber(item.avg_check)} / {item.avg_construction == null ? "—" : formatNumber(item.avg_construction)} {item.currency}
                    <MetricChange current={averageCheckCurrencyRows.find(row => normalizeAnalyticsCurrency(row.currency) === normalizeAnalyticsCurrency(item.currency))?.avg_check} previous={item.avg_check} label="Зміна середнього чека на замовлення" />
                    <MetricChange current={averageCheckCurrencyRows.find(row => normalizeAnalyticsCurrency(row.currency) === normalizeAnalyticsCurrency(item.currency))?.avg_construction} previous={item.avg_construction} label="Зміна середнього чека на конструкцію" />
                  </b>)}</span>
                </strong>
              </> : <small role="status">{comparisonStatus}</small>}
            </div>
  </>;
  const currentTurnoverRows = getTurnoverRows(meta);
  const previousTurnoverRows = comparisonPeriod && comparisonMeta?.orders_count > 0 ? getTurnoverRows(comparisonMeta) : [];
  const turnoverComparison = comparisonPeriod && <>
    {comparisonPeriodCaption}
    <div className="dashboard-turnover-comparison">
                {previousTurnoverRows.length ? previousTurnoverRows.map(item => <div key={item.currency} className="dashboard-reference-strip">
                  <b>{formatCurrency(item.total_sum, item.currency)}</b>
                  <MetricChange
                    current={currentTurnoverRows.find(row => normalizeAnalyticsCurrency(row.currency) === normalizeAnalyticsCurrency(item.currency))?.total_sum}
                    previous={item.total_sum} label={`Зміна обороту · ${item.currency}`} />
                </div>) : <small role="status">{comparisonStatus}</small>}
              </div>
  </>;
  const turnoverChanges = previousTurnoverRows.flatMap(previous => {
    const currency = normalizeAnalyticsCurrency(previous.currency);
    const current = currentTurnoverRows.find(row => normalizeAnalyticsCurrency(row.currency) === currency);
    if (current?.total_sum == null || previous.total_sum == null) return [];
    const change = Number(current.total_sum) - Number(previous.total_sum);
    return Number.isFinite(change) ? [{ currency, change }] : [];
  });
  const turnoverSummary = turnoverChanges.length ? <div className="dashboard-turnover-summary">
    {turnoverChanges.map(({ currency, change }) => <div key={currency}>
      {change === 0 ? `Оборот у ${currency} без змін` : <>
        Оборот {change < 0 ? "зменшився" : "зріс"} на <b>{formatCurrency(Math.abs(change), currency)}</b>
      </>}
    </div>)}
  </div> : t("production_statistics.turnover_hint");

  return (
    <main ref={pageRootRef} className={`production-design ${isDarkTheme ? "is-dark" : "is-light"}`}>
      <section className="production-design__hero">
        <div>
          <div className="production-design__eyebrow">ABC production timeline</div>
          <h1>{summaryOnly ? t("production_statistics.key_metrics", { defaultValue: "\u041e\u0441\u043d\u043e\u0432\u043d\u0456 \u043f\u043e\u043a\u0430\u0437\u043d\u0438\u043a\u0438" }) : t("production_statistics.title")}</h1>
          <p>{portfolio && !allDealers ? t("production_statistics.assigned_dealers", { defaultValue: "\u0423\u0441\u0456 \u0437\u0430\u043a\u0440\u0456\u043f\u043b\u0435\u043d\u0456 \u0434\u0438\u043b\u0435\u0440\u0438" }) : t("production_statistics.subtitle")}</p>
        </div>
        {summaryOnly && <div className="dashboard-summary-actions">
          {monthControls}
          {analyticsLink}
          {!compactPeriodToolbar && dashboardPeriod && comparisonPeriod && <div className="dashboard-summary-period">
            {t("production_statistics.for_period")}{" "}
            <b>{formatDate(searchParams.from, i18n.language)}–{formatDate(searchParams.to, i18n.language)}</b>
          </div>}
        </div>}
        {!summaryOnly && <div className="production-design__statistics-controls">
          {isAdmin && !portfolio && <div className="production-design__filters"><div className="production-design__filters-stack"><div className="production-design__dealer"><span>{t("production_statistics.dealer")}</span><DealerSelectWithAll showGroupFilter unifiedGroupSelection group={dealerGroup} value={dealerGroup ? "__ALL__" : dealerGuid} onChange={setDealerGuid} /></div></div></div>}
          <DashboardPeriodPicker
            draftPeriod={dateInputs} setDraftPeriod={setDateInputs}
            draftComparison={canCompareMonths ? analyticsComparison : ""}
            setDraftComparison={setAnalyticsComparison}
            dateFrom={searchParams.from} dateTo={searchParams.to} today={today}
            comparisonPeriod={comparisonPeriod} allowComparison={canCompareMonths}
            disabled={loading || (!portfolio && isAdmin && !dealerGuid)}
            onApply={handleGenerate}
          />
        </div>}
      </section>

      {error ? <section className="production-design__state"><FaExclamationTriangle /><h2>{t("production_statistics.data_unavailable")}</h2><p>{error}</p><button type="button" onClick={handleSearch}>{t("production_statistics.retry")}</button></section> : null}
      {!error && loading ? <section className="production-design__state"><div className="loading-spinner" /><h2>{t("production_statistics.generating_statistics")}</h2></section> : null}
      {!error && !portfolio && isAdmin && !dealerGuid && !loading ? <section className="production-design__state"><FaFilter /><h2>{t("production_statistics.select_dealer")}</h2><p>{t("production_statistics.select_dealer_hint")}</p></section> : null}

      {!error && !loading && dashboardData && !hasData && !aggregateDealers ? (
        <section className="production-design__state" role="status">
          <h2>{t("production_statistics.no_period_data", { defaultValue: "\u0417\u0430 \u0446\u0435\u0439 \u043f\u0435\u0440\u0456\u043e\u0434 \u0434\u0430\u043d\u0438\u0445 \u043d\u0435\u043c\u0430\u0454" })}</h2>
        </section>
      ) : null}

      {!error && !loading && (hasData || (aggregateDealers && dashboardData)) ? <>
        {summaryVariant === "v2" ? <DashboardV2Metrics meta={meta} averageRows={averageCheckCurrencyRows} mainPeriodCaption={mainPeriodCaption} averageComparison={averageComparison} turnoverComparison={turnoverComparison} period={`${formatDate(searchParams.from, i18n.language)} — ${formatDate(searchParams.to, i18n.language)}`} inTimePercent={topInTimePercent} delayedPercent={topDelayedPercent} averageProductionDays={inTimeProductionDays.overallAverage} onSelectStatus={handleRingStatusClick} /> : <section className={`production-design__kpi${profileMonths ? " dashboard-kpi-with-profile" : ""}${comparisonPeriod ? " dashboard-kpi-comparing" : ""}`}>
          <article className="production-design__average-card">
            <div className="production-design__eyebrow dashboard-finance-heading dashboard-finance-heading--average">
              {comparisonPeriod && <span aria-hidden="true"><AppIcon name="money" /></span>}
              {t("production_statistics.average_check")}
            </div>
            {comparisonPeriod ? <AverageCheckComparison
              currentRows={averageCheckCurrencyRows}
              previousRows={comparisonMeta?.orders_count > 0 ? getAverageCheckCurrencyRows(comparisonMeta) : []}
              status={comparisonStatus}
            /> : <>
            <strong className="production-design__average-value production-design__average-value--currencies">
              <AppIcon name="money" className="w-[30px] h-[27px] color-[#B4D947] mt-1.5 mr-2" />
              <span>
                {averageCheckCurrencyRows.map((item) => (
                  <b key={item.currency}>
                    {formatNumber(item.avg_check)}
                    {" / "}{item.avg_construction == null ? "—" : formatNumber(item.avg_construction)} {item.currency}
                    
                  </b>
                ))}
              </span>
            </strong>
            <small>На замовлення / на конструкцію</small>
            </>}
            {!(summaryOnly && dashboardPeriod && comparisonPeriod) && <div className="production-design__period"><AppIcon name="CalendarIcon" className="w-[30px] h-[27px]" /><span>{t("production_statistics.for_period")}<b>{formatDate(searchParams.from, i18n.language)} - {formatDate(searchParams.to, i18n.language)}</b></span></div>}
            <div className="production-design__counts">
  <span className="production-design__count-item">
    <small>{t("production_statistics.orders")}</small>

    <div className="production-design__count-value">
      <AppIcon
        name="listCalc"
        className="w-[20px] h-[20px]"
      />
      <b>{formatNumber(meta.orders_count)}</b>
    </div>
    {comparisonMeta?.orders_count != null && <span className="dashboard-reference-strip">
      <MetricChange showPrevious current={meta.orders_count} previous={comparisonMeta.orders_count} label="Зміна кількості" />
    </span>}
  </span>

  <span className="production-design__count-item">
    <small>{t("production_statistics.constructions")}</small>

    <div className="production-design__count-value">
      <AppIcon
        name="windows"
        className="w-[20px] h-[20px]"
      />
      <b>{formatNumber(meta.total_constructions)}</b>
    </div>
    {comparisonMeta?.total_constructions != null && <span className="dashboard-reference-strip">
      <MetricChange showPrevious current={meta.total_constructions} previous={comparisonMeta.total_constructions} label="Зміна кількості" />
    </span>}
  </span>
  <span className="production-design__count-item">
    <small>Допів</small>
    <div className="production-design__count-value">
      <FaBoxOpen aria-hidden="true" />
      <b>{meta.total_additional_items == null ? "—" : meta.total_additional_items.toLocaleString("uk-UA", { maximumFractionDigits: 3 })}</b>
    </div>
    {comparisonMeta?.total_additional_items != null && <span className="dashboard-reference-strip">
      <MetricChange showPrevious current={meta.total_additional_items} previous={comparisonMeta.total_additional_items} label="Зміна кількості" />
    </span>}
  </span>
</div>
          </article>
          {comparisonPeriod ? <TimelinessComparison
            currentLabel={currentLabel}
            previousLabel={comparisonLabel}
            current={{ meta, inProductionConstructions: notFinishedConstructions, onTime: topInTimePercent, delayed: topDelayedPercent, completed: completedTopOrdersCount, days: inTimeProductionDays.overallAverage }}
            previous={comparisonMeta?.orders_count > 0 ? {
              meta: comparisonMeta,
              inProductionConstructions: (comparisonResult.data.orders ?? []).reduce(
                (sum, order) => order.production_status === "У виробництві" ? sum + (Number(order.constructions_count) || 0) : sum, 0
              ),
              onTime: comparisonCompleted ? 100 - comparisonDelayedPercent : 0,
              delayed: comparisonDelayedPercent,
              completed: comparisonCompleted,
              days: comparisonAverageDays,
            } : null}
            status={comparisonStatus}
            onSelectStatus={handleRingStatusClick}
          /> : <ProductionRingCard
                inTimePercent={topInTimePercent} inTimeCount={meta.in_time_count} averageProductionDays={inTimeProductionDays.overallAverage} delayedPercent={topDelayedPercent} delayedCount={meta.delayed_count} averageDelayDays={dashboardPeriod ? meta.avg_delay_days : null} notFinishedCount={meta.not_finished_count} totalOrders={meta.orders_count} totalConstructions={meta.total_constructions} notFinishedConstructions={notFinishedConstructions} onSelectStatus={handleRingStatusClick} />}

          <div className="production-design__summary-stack">
            <article className="dashboard-turnover-card">
              <div className="production-design__eyebrow dashboard-finance-heading dashboard-finance-heading--turnover">
                {comparisonPeriod && <span aria-hidden="true"><AppIcon name="money" /></span>}
                {t("production_statistics.turnover")}
              </div>
              <div className="dashboard-turnover-current">
                {mainPeriodCaption}
                <strong className="production-design__currency-total">
                <span>{currentTurnoverRows.map(item => <b key={item.currency}>{formatCurrency(item.total_sum, item.currency)}</b>)}</span>
                </strong>
              </div>
              {turnoverComparison && <div className="dashboard-turnover-previous">{turnoverComparison}</div>}
              {typeof turnoverSummary === "string" ? <span>{turnoverSummary}</span> : turnoverSummary}
            </article>
            {profileMonths && <DashboardProfileChart dealerGroup={dealerGroup} months={profileMonths} portfolio={aggregateDealers} dealerGuid={aggregateDealers ? undefined : dealerGuid} />}
            {!profileMonths && <article><div className="production-design__eyebrow">{t("production_statistics.average_delay")}</div><strong><AppIcon name="AverageWaitingIcon" className="w-[33px] h-[30px]" />{formatDays(meta.avg_delay_days)} дн.</strong><span>{t("production_statistics.max_delay", { days: formatDays(meta.max_delay_days) })}</span></article>}
          </div>

        </section>}

        {loadDealerDetails ? <>
        <section className="production-design__dashboard-grid">
          <article className="production-design__panel production-design__panel--profile-donut">
            <div className="production-design__panel-heading"><div><div className="production-design__eyebrow">Portfolio by category</div><h2 className="uppercase font-bold">{t("production_statistics.categories")}</h2></div></div>
            {constructionDonutData.length ? <ComplexityDonut data={constructionDonutData}
    centerLabel="Всього за період"
    innerRadius="24%"
    outerRadius="44%"
    labelFormatter={(params) => `{name|${params.name}}\n{val|${formatNumber(params.value)} шт.}\n{val|${Number(params.percent || 0).toFixed(1)}%}`}

    colors={[
        "#B4D947",
        "#ED8B33",
        "#9FD3FF",
        "#A8A8A8",
        "#D7C53B",
        "#7EBAF2",
    ]}
   onSectorClick={handleConstructionCategorySelect} height="560px" /> : <div className="production-design__empty">{t("production_statistics.no_data")}</div>}
          </article>
          <div className="production-design__abc-column">
            {abcSummaryCards.map((item) => <article key={item.abc} className="production-design__abc-card" style={{ "--abc": ABC_COLORS[item.abc] || ABC_COLORS.Other }}>
              <header>
                <b>{t("production_statistics.class", { value: item.abc })}</b>
                <p>{ABC_PRODUCTION_HINTS[item.abc] || ABC_PRODUCTION_HINTS.Other}</p>
                <span>{formatPercent(item.in_time_percent)}</span>
              </header>
              <div className="production-design__abc-volume"><strong>{formatNumber(item.orders_count)}</strong><small>{t("production_statistics.orders_in_progress").split("\n").map((line, index) => <span key={index}>{line}{index === 0 ? <br /> : null}</span>)}</small></div>
              <div className="production-design__progress"><i style={{ width: Math.min(Number(item.in_time_percent || 0), 100) + "%" }} /></div>
              <footer>
                <div><span>{t("production_statistics.in_time")}:</span><b>{formatNumber(item.in_time_count)}{inTimeProductionDays.averageByAbc[item.abc] !== null && inTimeProductionDays.averageByAbc[item.abc] !== undefined ? ` • ${formatDays(inTimeProductionDays.averageByAbc[item.abc])} дн.` : ""}</b></div>
                <div><span>{t("production_statistics.delayed")}:</span><b>{formatNumber(item.delayed_count)}</b></div>
                <div><span>{t("production_statistics.in_production")}:</span><b>{formatNumber(item.not_finished_count)}</b></div>
              </footer>
            </article>)}
          </div>
          <article className="production-design__panel production-design__panel--timeliness">
            <div className="production-design__panel-heading"><div><div className="production-design__eyebrow">Timeliness mix</div><h2 className="uppercase font-bold mb-3">{t("production_statistics.timeliness_abc")}</h2></div></div>
            <div ref={timelinessChartRef} className="production-design__timeliness-chart-shell">
              {timelinessChartWidth > 0 ? (
                <BarChart width={timelinessChartWidth} height={timelinessChartHeight} data={chartData} barCategoryGap="32%" barSize={timelinessChartWidth <= 420 ? 34 : timelinessChartWidth <= 720 ? 44 : 64}>
                  <CartesianGrid strokeDasharray="3 3" stroke={timelinessTheme.grid} vertical={false} />
                  <XAxis dataKey="abc" tickLine={false} axisLine={{ stroke: timelinessTheme.axis }} stroke={timelinessTheme.ticks} />
                  <YAxis tickLine={false} axisLine={{ stroke: timelinessTheme.axis }} stroke={timelinessTheme.axis} allowDecimals={false} />
                  <Tooltip content={<TimelinessTooltip isDark={isDarkTheme} />} />
                  <Legend verticalAlign="bottom" iconType="square" iconSize={10} formatter={(value) => getProductionStatusLabel(value)} wrapperStyle={{ paddingTop: 12, color: timelinessTheme.legend, fontSize: 12 }} />
                  <Bar dataKey="Вчасно" stackId="production-status" fill="#b4d947" onClick={(entry) => handleTimelinessBarClick(entry, "Вчасно")} cursor="pointer" />
                  <Bar dataKey="Запізнення" stackId="production-status" fill="#ed8b33" onClick={(entry) => handleTimelinessBarClick(entry, "Запізнення")} cursor="pointer" />
                  <Bar dataKey="У виробництві" stackId="production-status" fill="#6b98bf" radius={[4, 4, 0, 0]} onClick={(entry) => handleTimelinessBarClick(entry, "У виробництві")} cursor="pointer" />
                </BarChart>
              ) : null}
            </div>
            <p>{t("production_statistics.timeliness_hint")}</p>
          </article>
        </section>

               <section className="production-design__panel production-design__fastest">
          <div className="production-design__panel-heading"><div><div className="production-design__eyebrow">Fastest orders</div><h2 className="uppercase font-bold">{t("production_statistics.fastest_abc")}</h2></div></div>
          <div className="production-design__fastest-grid">
            {fastestCards.map(({ abc, order }) => (
              <div key={abc} className="production-design__fastest-col">
                <span
                  className="production-design__fastest-badge"
                  style={{ "--fastest-color": ABC_COLORS[abc] || ABC_COLORS.Other }}
                >
                  Клас {abc}
                </span>
                <article className="production-design__fastest-card">
                  <div>
                    <b>{order?.order_number || "—"}</b>
                    <small>
                      {order
                        ? t("production_statistics.order_ready", { orderDate: formatDate(order.order_date, i18n.language), readyDate: formatDate(order.ready_production_max, i18n.language) })
                        : t("production_statistics.no_orders")}
                    </small>
                  </div>
                  <strong style={{ color: "#B4D947" }}>
                    {order ? `${formatDays(order.production_days)} дн.` : "—"}
                  </strong>
                </article>
              </div>
            ))}
          </div>
        </section>

 

        {comparisonSelectedDealer ? <section className="production-design__dealer-comparison">
          <div className="production-design__dealer-shell">
            <header className="production-design__dealer-head">
              <div className="production-design__dealer-head-copy">
                <div className="production-design__eyebrow">{t("production_statistics.dealer_comparison")}</div>
                <div className="production-design__dealer-head-title">
                  <h2>{comparisonSelectedDealer.dealer_name}</h2>
                  <span>{t("production_statistics.comparison_top")}</span>
                </div>
              </div>
              {!aggregateDealers && <div className="production-design__dealer-ranks">
                <div>
                  <strong>
                    <FaTrophy />
                    {formatNumber(comparisonSelectedDealer.region_turnover_rank)}
                  </strong>
                  <small>{t("production_statistics.in_region")}</small>
                </div>
              </div>}
            </header>

            <div className="production-design__dealer-main">
              <article className="production-design__dealer-panel production-design__dealer-panel--metrics">
                <div className="production-design__dealer-panel-head">
                  <h3>{t("production_statistics.comparison_top")}</h3>
                  <span>{t("production_statistics.comparison_hint")}</span>
                </div>
                <div className="production-design__dealer-gauges">
                  {comparisonMetricCards.map((item) => (
                    <ComparisonGauge
                      key={item.key}
                      label={item.label}
                      percent={item.percent}
                      valueLabel={item.valueLabel}
                      color={item.color}
                      iconName={item.iconName}
                    />
                  ))}
                </div>
              </article>

              <aside className="production-design__dealer-panel production-design__dealer-panel--overall">
                <span className="production-design__dealer-overall-label">
                  {t("production_statistics.overall_level")}
                </span>
                <div
                  className="production-design__dealer-overall-ring"
                  style={{ "--dealer-overall-value": `${comparisonOverallPercent}%` }}
                >
                  <div className="production-design__dealer-overall-center">
                    <span className="production-design__dealer-gauge-icon">
                      <FaMedal />
                    </span>
                    {formatRoundedPercent(comparisonOverallPercent)}
                  </div>
                </div>
                <p>{t("production_statistics.average_vs_leader")}</p>
                {!aggregateDealers && <div className="production-design__dealer-profit-card">
                  <span>{t("production_statistics.expected_profit")}</span>
                  <strong>+{formatCurrencyPlain(comparisonInsights.extra_profit_vs_region_20 || 0, comparisonSelectedDealer.currency)}</strong>
                 <small>{t("production_statistics.profit_hint")}</small>
                </div>}
              </aside>
            </div>

          </div>
        </section> : null}

        <section className="production-design__panel production-design__analytics-switcher">
          <div className="production-design__analytics-head">
            <div>
              <div className="production-design__eyebrow">
                {activeAnalyticsConfig?.eyebrow || "Profile systems"}
              </div>
              <h2>{activeAnalyticsConfig?.label || t("production_statistics.profile_systems")}</h2>
            </div>
            <span>
              {formatNumber(activeAnalyticsConfig?.count || 0)} {activeAnalyticsConfig?.countLabel || ""}
            </span>
          </div>

          <div className="production-design__analytics-tabs">
            {analyticsSections.map((section) => (
              <button
                key={section.key}
                type="button"
                className={section.key === activeAnalyticsSection ? "is-active" : ""}
                onClick={() => setActiveAnalyticsSection(section.key)}
              >
                {section.iconKind === "app" ? (
                  <AppIcon name={section.icon} />
                ) : (
                  <FaCogs />
                )}
                {section.label}
              </button>
            ))}
          </div>

          {activeAnalyticsSection === "systems" && analyticsGroupedDisplayItems.length ? (
            <div className="production-design__analytics-chart">
              <div className="production-design__analytics-rows">
                {[...analyticsGroupedDisplayItems]
                  .sort(
                    (left, right) =>
                      Number(right[activeAnalyticsMetric] || 0) -
                      Number(left[activeAnalyticsMetric] || 0),
                  )
                  .map((group) => {
                    const metricValue = Number(group[activeAnalyticsMetric] || 0);
                    return (
                      <article
                        key={`${activeAnalyticsSection}-${group.label}`}
                        className="production-design__analytics-row"
                      >
                        <b title={group.displayLabel || group.label}>{group.displayLabel || group.label}</b>
                        <div className="production-design__analytics-row-track">
                          <i
                            style={{
                              width: `${(metricValue / analyticsMaxValue) * 100}%`,
                            }}
                          />
                        </div>
                        <span>{formatAnalyticsMetricValue(activeAnalyticsMetric, metricValue, group.currency)}</span>
                      </article>
                    );
                  })}
              </div>

              <div className="production-design__analytics-scale">
                {analyticsScaleValues.map((value, index) => (
                  <span key={`${value}-${index}`}>
                    {activeAnalyticsMetric === "avg_check"
                      ? formatCurrency(value, selectedAnalyticsCurrency)
                      : activeAnalyticsMetric === "total_sum"
                        ? formatCurrency(value, selectedAnalyticsCurrency)
                        : activeAnalyticsMetric === "orders_count"
                          ? `${formatNumber(value)} ${t("production_statistics.units_orders")}`
                          : `${formatNumber(value)} ${t("production_statistics.units_pieces")}`}
                  </span>
                ))}
              </div>
            </div>
          ) : analyticsDisplayItems.length ? (
            <div className="production-design__analytics-chart">
              <div className="production-design__analytics-rows">
                {analyticsDisplayItems.map((item) => {
                  const metricValue = Number(item[activeAnalyticsMetric] || 0);
                  return (
                    <article key={`${activeAnalyticsSection}-${item.label}`} className="production-design__analytics-row">
                      <b title={item.label}>{item.label}</b>
                      <div className="production-design__analytics-row-track">
                        <i
                          style={{
                            width: `${(metricValue / analyticsMaxValue) * 100}%`,
                          }}
                        />
                      </div>
                      <span>{formatAnalyticsMetricValue(activeAnalyticsMetric, metricValue, item.currency)}</span>
                    </article>
                  );
                })}
              </div>

              <div className="production-design__analytics-scale">
                {analyticsScaleValues.map((value, index) => (
                  <span key={`${value}-${index}`}>
                    {isMoneyAnalyticsMetric ? formatCurrency(value, selectedAnalyticsCurrency) : formatNumber(value)}
                  </span>
                ))}
              </div>

              <div className="production-design__analytics-axis-label">
                {activeAnalyticsMetric === "avg_check"
                  ? t("production_statistics.average_check")
                  : activeAnalyticsMetric === "total_sum"
                    ? `${t("production_statistics.turnover")}, ${selectedAnalyticsCurrency}`
                    : activeAnalyticsMetric === "orders_count"
                      ? `${t("production_statistics.orders")}, ${t("production_statistics.units_pieces")}`
                      : `${t("production_statistics.constructions")}, ${t("production_statistics.units_pieces")}`}
              </div>
            </div>
          ) : (
            <div className="production-design__empty">{t("production_statistics.no_data")}</div>
          )}

          <div className="production-design__analytics-metrics">
            {(activeAnalyticsConfig?.metrics || []).map((metric) => (
              <button
                key={metric.key}
                type="button"
                className={metric.key === activeAnalyticsMetric ? "is-active" : ""}
                onClick={() => setActiveAnalyticsMetric(metric.key)}
              >
                <AppIcon name={metric.icon} />
                {metric.label}
              </button>
            ))}
            {isMoneyAnalyticsMetric && analyticsCurrencies.length > 1 ? (
              <label className="production-design__analytics-currency">
                Валюта
                <select value={selectedAnalyticsCurrency} onChange={(event) => setSelectedAnalyticsCurrency(event.target.value)}>
                  {analyticsCurrencies.map((currency) => <option key={currency} value={currency}>{currency}</option>)}
                </select>
              </label>
            ) : null}
          </div>
        </section>

        {activeConstructionGroup ? <section ref={constructionDetailsRef} className="production-design__panel production-design__details"><button type="button" onClick={() => { setActiveConstructionCategory(null); setActiveConstructionSubCategory(null); }}>×</button><div className="production-design__panel-heading"><div><div className="production-design__eyebrow">Construction details</div><h2>{t("production_statistics.order_details")}: {activeConstructionGroup.name}</h2></div></div><ComplexityTreemap data={constructionTreemapData} activeGroup={activeConstructionGroup.name} height="520px" /></section> : null}

        </> : null}

        {showOrderDetails ? <section ref={orderDetailsRef} className="production-design__panel production-design__orders">
          <button type="button" className="production-design__orders-close" onClick={() => setShowOrderDetails(false)} aria-label={t("production_statistics.close_details")}>×</button>
          <div className="production-design__panel-heading"><div><div className="production-design__eyebrow">Order details</div><h2>{t("production_statistics.order_details")}{comparisonPeriod && ` · ${showingComparisonDetails ? comparisonLabel : currentLabel}`}</h2><p className="production-design__orders-caption">{t("production_statistics.opened_for", { scope: selectedAbc === "all" ? t("production_statistics.all_classes") : t("production_statistics.class_scope", { value: selectedAbc }), status: selectedStatus === "all" ? t("production_statistics.all_statuses") : getProductionStatusLabel(selectedStatus).toLowerCase() })}</p></div></div>
          <div className="production-design__order-filters">
            <div>{abcTabs.map((tab) => <button key={tab} type="button" className={selectedAbc === tab ? "is-active" : ""} onClick={() => setSelectedAbc(tab)}>{tab === "all" ? t("production_statistics.all_abc") : t("production_statistics.class", { value: tab })}</button>)}</div>
            <div>{Object.entries(STATUS_LABELS).map(([key, label]) => <button key={key} type="button" className={selectedStatus === key ? "is-active" : ""} onClick={() => setSelectedStatus(key)}>{getProductionStatusLabel(label)}</button>)}</div>
          </div>
          <table><thead><tr><th>ABC</th><th>{t("production_statistics.orders")}</th>{detailsShowDealer && <th>{t("production_statistics.dealer", { defaultValue: "Дилер" })}</th>}<th>{t("production_statistics.date")}</th><th>{t("production_statistics.plan")}</th><th>{t("production_statistics.fact")}</th><th>{t("production_statistics.status")}</th><th>{t("production_statistics.delay")}</th><th>{t("production_statistics.sum")}</th></tr></thead><tbody>{filteredOrders.length ? filteredOrders.map((order) => <tr key={order.order_id || order.order_number}><td><b className="production-design__abc-pill">{order.abc}</b></td><td>{renderOrderPdfLink(order)}<small>{order.client_order_number || ""}</small></td>{detailsShowDealer && <td>{order.dealer_name || "—"}</td>}<td>{formatDate(order.order_date, i18n.language)}</td><td>{formatDate(order.planned_production_date, i18n.language)}</td><td>{formatDate(order.ready_production_max, i18n.language)}</td><td><div className="production-design__status-stack"><span className={`production-design__status production-design__status--${order.production_status === "Вчасно" ? "good" : order.production_status === "Запізнення" ? "late" : "idle"}`}>{getProductionStatusLabel(order.production_status)}</span>{order.production_status === "Вчасно" && order.production_days !== null ? <small className="production-design__status-caption">{t("production_statistics.made_in", { days: formatDays(order.production_days) })}</small> : null}</div></td><td>{order.delay_bucket || "—"}</td><td>{formatCurrency(order.order_sum, order.currency)}</td></tr>) : <tr><td colSpan={detailsShowDealer ? 9 : 8} className="production-design__orders-empty">{t("production_statistics.orders_empty")}</td></tr>}</tbody></table>
          <div className="production-design__orders-mobile-list">
            {filteredOrders.length ? filteredOrders.map((order) => <article key={`mobile-${order.order_id || order.order_number}`} className="production-design__order-card">
              <div className="production-design__order-card-head">
                <b className="production-design__abc-pill">{order.abc}</b>
                <div>
                  {renderOrderPdfLink(order)}
                  {order.client_order_number ? <small>{order.client_order_number}</small> : null}
                </div>
                <div className="production-design__status-stack">
                  <span className={`production-design__status production-design__status--${order.production_status === "Вчасно" ? "good" : order.production_status === "Запізнення" ? "late" : "idle"}`}>{getProductionStatusLabel(order.production_status)}</span>
                  {order.production_status === "Вчасно" && order.production_days !== null ? <small className="production-design__status-caption">{t("production_statistics.made_in", { days: formatDays(order.production_days) })}</small> : null}
                </div>
              </div>
              <div className="production-design__order-card-grid">
                {detailsShowDealer && <div className="is-wide"><span>{t("production_statistics.dealer", { defaultValue: "Дилер" })}</span><strong>{order.dealer_name || "—"}</strong></div>}
                <div><span>{t("production_statistics.date")}</span><strong>{formatDate(order.order_date, i18n.language)}</strong></div>
                <div><span>{t("production_statistics.plan")}</span><strong>{formatDate(order.planned_production_date, i18n.language)}</strong></div>
                <div><span>{t("production_statistics.fact")}</span><strong>{formatDate(order.ready_production_max, i18n.language)}</strong></div>
                <div><span>{t("production_statistics.delay")}</span><strong>{order.delay_bucket || "—"}</strong></div>
                <div className="is-wide"><span>{t("production_statistics.sum")}</span><strong>{formatCurrency(order.order_sum, order.currency)}</strong></div>
              </div>
            </article>) : <div className="production-design__orders-empty production-design__orders-empty--mobile">{t("production_statistics.orders_empty")}</div>}
          </div>
        </section> : null}
        {pdfOrder && (
          <OrderFilesModal
            key={pdfOrder.order_id}
            orderGuid={pdfOrder.order_id}
            orderNumber={pdfOrder.order_number}
            orderAmount={pdfOrder.order_sum}
            orderCurrency={pdfOrder.currency}
            autoOpenPdf
            hideZkzFiles
            onClose={() => setPdfOrder(null)}
          />
        )}
        {(showOrderDetails || Boolean(activeConstructionGroup)) ? <button type="button" className="production-design__return-button" onClick={handleScrollToTop} aria-label={t("production_statistics.return_up", { defaultValue: "\u041d\u0430\u0433\u043e\u0440\u0443" })}><span>↑</span></button> : null}
      </> : null}
    </main>
  );
}
