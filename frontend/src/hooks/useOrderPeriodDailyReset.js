import { useEffect, useRef } from "react";
import { subscribeOrderPeriodDailyReset } from "../utils/orderPeriodReset";

export default function useOrderPeriodDailyReset(onReset) {
  const callback = useRef(onReset);
  callback.current = onReset;
  useEffect(() => subscribeOrderPeriodDailyReset(() => callback.current()), []);
}
