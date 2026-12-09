const formatter = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/Kiev", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});
const parts = (now) => Object.fromEntries(formatter.formatToParts(now)
  .filter(part => part.type !== "literal").map(part => [part.type, Number(part.value)]));
const dayText = (year, month, day) => new Date(Date.UTC(year, month - 1, day)).toISOString().slice(0, 10);

export function kyivCalendarDate(now = new Date()) {
  const p = parts(now);
  return dayText(p.year, p.month, p.day);
}

// A cache day starts at 08:00 Kyiv time, including DST transitions.
export function orderPeriodResetCycle(now = new Date()) {
  const p = parts(now);
  return dayText(p.year, p.month, p.day - (p.hour < 8 ? 1 : 0));
}

export function nextOrderPeriodResetAt(now = new Date()) {
  const p = parts(now);
  const target = Date.UTC(p.year, p.month - 1, p.day + (p.hour >= 8 ? 1 : 0), 8);
  let candidate = target;
  for (let i = 0; i < 3; i++) {
    const actual = parts(new Date(candidate));
    candidate += target - Date.UTC(actual.year, actual.month - 1, actual.day, actual.hour, actual.minute, actual.second);
  }
  return candidate;
}

export function clearSavedOrderReportPeriods(key) {
  for (const storageName of ["localStorage", "sessionStorage"]) {
    try {
      const storage = globalThis[storageName];
      const keys = key ? [key] : Array.from({ length: storage.length }, (_, index) => storage.key(index))
        .filter(value => value?.startsWith("portal.orderReportPeriod:shared"));
      keys.forEach(value => storage.removeItem(value));
    } catch { /* A blocked storage must not prevent date filters from resetting. */ }
  }
}

export function subscribeOrderPeriodDailyReset(onReset) {
  let cycle = orderPeriodResetCycle();
  let timer;
  const schedule = () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(check, Math.max(1, nextOrderPeriodResetAt() - Date.now() + 50));
  };
  const check = () => {
    const current = orderPeriodResetCycle();
    if (cycle !== current) {
      cycle = current;
      clearSavedOrderReportPeriods();
      onReset();
    }
    schedule();
  };
  const visible = () => { if (!document.hidden) check(); };
  const storageChanged = event => {
    if (event.key?.startsWith("portal.orderReportPeriod:shared")) check();
  };
  window.addEventListener("focus", check);
  window.addEventListener("storage", storageChanged);
  document.addEventListener("visibilitychange", visible);
  schedule();
  return () => {
    window.clearTimeout(timer);
    window.removeEventListener("focus", check);
    window.removeEventListener("storage", storageChanged);
    document.removeEventListener("visibilitychange", visible);
  };
}
