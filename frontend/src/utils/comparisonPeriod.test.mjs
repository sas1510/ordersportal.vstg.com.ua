import test from "node:test";
import assert from "node:assert/strict";
import { getMonthComparisonPeriod as period, getDashboardComparisonPeriod as dashboardPeriod } from "./comparisonPeriod.js";
test("selected month preserves both day boundaries", () => assert.deepEqual(period("2026-10", "2026-11-05", "2026-12-03", "2026-11-20"), { from: "2026-10-05", to: "2026-10-20" }));
test("short months and leap years clamp days", () => {
 assert.deepEqual(period("previous", "2026-03-31", "2026-12-03", "2026-03-31"), { from: "2026-02-28", to: "2026-02-28" });
 assert.deepEqual(period("previous-year", "2024-02-29", "2026-12-03", "2024-02-29"), { from: "2023-02-28", to: "2023-02-28" });
});
test("previous interval has same inclusive length", () => assert.deepEqual(period("previous-period", "2026-11-05", "2026-12-03", "2026-11-20"), { from: "2026-10-20", to: "2026-11-04" }));
test("multi-month interval keeps its span", () => assert.deepEqual(period("2026-08", "2026-10-10", "2026-12-03", "2026-11-20"), { from: "2026-08-10", to: "2026-09-20" }));
test("custom invalid, identical and future intervals are rejected", () => {
 for (const selection of [{from:"",to:""},{from:"2026-02-30",to:"2026-03-03"},{from:"2026-11-01",to:"2026-11-20"},{from:"2026-11-20",to:"2026-11-01"},{from:"2026-12-01",to:"2026-12-20"}]) assert.equal(period(selection,"2026-11-01","2026-12-03","2026-11-20"),null);
});

test("dashboard rejects overlapping calendar shifts and accepts adjacent periods", () => {
 const today = "2026-12-03";
 assert.equal(dashboardPeriod("previous", "2026-01-01", today, "2026-11-30"), null);
 assert.equal(dashboardPeriod("previous-year", "2025-01-01", today, "2026-11-30"), null);
 assert.deepEqual(dashboardPeriod("previous", "2026-11-01", today, "2026-11-30"), {from:"2026-10-01",to:"2026-10-30"});
 assert.deepEqual(dashboardPeriod("previous-period", "2026-01-01", today, "2026-11-30"), {from:"2025-02-01",to:"2025-12-31"});
});
test("dashboard custom comparison allows different lengths and rejects shared days", () => {
 const today = "2026-12-03";
 assert.deepEqual(dashboardPeriod({from:"2026-11-28",to:"2026-11-29"}, "2026-12-01", today, today), {from:"2026-11-28",to:"2026-11-29"});
 assert.equal(dashboardPeriod({from:"2026-11-29",to:"2026-12-01"}, "2026-12-01", today, today), null);
 assert.deepEqual(dashboardPeriod({from:"2026-11-28",to:"2026-11-30"}, "2026-12-01", today, today), {from:"2026-11-28",to:"2026-11-30"});
});

test("dashboard previous month returns the full calendar month before the main period", () => {
 assert.deepEqual(dashboardPeriod("previous-month", "2026-11-01", "2026-12-03", "2026-11-30"), {from:"2026-10-01",to:"2026-10-31"});
 assert.deepEqual(dashboardPeriod("previous-month", "2024-03-01", "2026-12-03", "2024-03-05"), {from:"2024-02-01",to:"2024-02-29"});
});
