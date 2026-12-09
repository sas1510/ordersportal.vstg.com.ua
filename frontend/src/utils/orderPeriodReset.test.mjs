import test, { afterEach } from "node:test";
import assert from "node:assert/strict";
import { orderPeriodResetCycle, nextOrderPeriodResetAt, subscribeOrderPeriodDailyReset } from "./orderPeriodReset.js";
import { readOrderReportPeriod, saveOrderReportPeriod } from "./orderReportPeriod.js";

const RealDate = Date;
const originals = Object.fromEntries(["window", "document", "localStorage", "sessionStorage"].map(key => [key, globalThis[key]]));
afterEach(() => { globalThis.Date = RealDate; Object.assign(globalThis, originals); });
const storage = () => {
  const map = new Map();
  return { getItem: key => map.get(key) ?? null, setItem: (key, value) => map.set(key, String(value)),
    removeItem: key => map.delete(key), key: index => [...map.keys()][index], get length() { return map.size; } };
};
function clock(iso) {
  let now = RealDate.parse(iso);
  globalThis.Date = class extends RealDate {
    constructor(...args) { super(...(args.length ? args : [now])); }
    static now() { return now; }
  };
  return iso => { now = RealDate.parse(iso); };
}
function stores() {
  globalThis.localStorage = storage(); globalThis.sessionStorage = storage();
  localStorage.setItem("user", JSON.stringify({ id: 1 }));
}
const range = { mode: "period", year: "2025", month: 0, dateFrom: "2025-04-01", dateTo: "2025-04-30" };

test("reset boundary is 08:00 Kyiv in winter, summer, and year rollover", () => {
  assert.equal(orderPeriodResetCycle(new RealDate("2026-12-02T05:59:59Z")), "2026-12-01");
  assert.equal(orderPeriodResetCycle(new RealDate("2026-12-02T06:00:00Z")), "2026-12-02");
  assert.equal(orderPeriodResetCycle(new RealDate("2026-07-02T04:59:59Z")), "2026-07-01");
  assert.equal(orderPeriodResetCycle(new RealDate("2026-07-02T05:00:00Z")), "2026-07-02");
  assert.equal(orderPeriodResetCycle(new RealDate("2027-01-01T05:59:00Z")), "2026-12-31");
});

test("next reset follows Kyiv DST instead of adding 24 hours", () => {
  assert.equal(new RealDate(nextOrderPeriodResetAt(new RealDate("2026-03-28T06:00:00Z"))).toISOString(), "2026-03-29T05:00:00.000Z");
  assert.equal(new RealDate(nextOrderPeriodResetAt(new RealDate("2026-10-24T05:00:00Z"))).toISOString(), "2026-10-25T06:00:00.000Z");
});

test("saved date range expires in both stores after 08:00 while login remains", () => {
  stores(); const advance = clock("2026-12-02T05:59:00Z");
  localStorage.setItem("access", "keep-login");
  saveOrderReportPeriod(range, { persistent: true });
  assert.equal(readOrderReportPeriod("", { persistent: true }).dateFrom, range.dateFrom);
  advance("2026-12-02T06:00:00Z");
  assert.equal(readOrderReportPeriod("", { persistent: true }), null);
  assert.equal(readOrderReportPeriod(""), null);
  assert.equal(localStorage.getItem("access"), "keep-login");
  saveOrderReportPeriod(range, { persistent: true });
  assert.equal(readOrderReportPeriod("", { persistent: true }).dateTo, range.dateTo);
});

test("explicit report link still opens its requested dates", () => {
  stores(); clock("2026-12-02T07:00:00Z");
  assert.equal(readOrderReportPeriod("?date_from=2025-04-01&date_to=2025-04-30").dateFrom, "2025-04-01");
});

test("old legacy periods expire, a recent period is migrated only until next reset", () => {
  stores(); const advance = clock("2026-12-02T05:59:00Z");
  const key = "portal.orderReportPeriod:shared:1";
  sessionStorage.setItem(key, JSON.stringify({ ...range, savedOn: "2026-12-01" }));
  assert.equal(readOrderReportPeriod("").dateFrom, range.dateFrom);
  advance("2026-12-02T06:00:00Z"); assert.equal(readOrderReportPeriod(""), null);
  sessionStorage.setItem(key, JSON.stringify({ ...range, savedOn: "2026-11-01" }));
  assert.equal(readOrderReportPeriod(""), null);
});

test("open tab resets once, and focus catches up after sleep", () => {
  stores(); const advance = clock("2026-12-02T05:59:00Z");
  let job; let resets = 0;
  const events = new Map(); const documentEvents = new Map();
  globalThis.window = { setTimeout(fn) { job = fn; return 1; }, clearTimeout() {},
    addEventListener(name, fn) { events.set(name, fn); }, removeEventListener(name) { events.delete(name); } };
  globalThis.document = { hidden: false, addEventListener(name, fn) { documentEvents.set(name, fn); }, removeEventListener(name) { documentEvents.delete(name); } };
  saveOrderReportPeriod(range);
  const stop = subscribeOrderPeriodDailyReset(() => { resets++; });
  advance("2026-12-02T06:00:00Z"); job(); events.get("focus")();
  assert.equal(resets, 1);
  assert.equal(readOrderReportPeriod(""), null);
  advance("2026-12-05T10:00:00Z"); documentEvents.get("visibilitychange")();
  assert.equal(resets, 2);
  stop(); assert.equal(events.size, 0); assert.equal(documentEvents.size, 0);
});
