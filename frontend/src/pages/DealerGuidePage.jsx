import { useLayoutEffect, useState } from "react";
import { useLocation } from "react-router-dom";

export default function DealerGuidePage() {
  const { hash } = useLocation();
  const [offset, setOffset] = useState(100);
  useLayoutEffect(() => {
    const header = document.querySelector("[data-portal-header]");
    if (!header) return;
    const update = () => setOffset(Math.ceil(header.getBoundingClientRect().bottom));
    const observer = new ResizeObserver(update);
    update();
    observer.observe(header);
    window.addEventListener("resize", update);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", update);
    };
  }, []);
  return (
    <iframe
      title="Інструкція для дилера"
      src={`/order-guide/index.html?embedded=1${hash}`}
      style={{ position: "fixed", top: offset, left: 0, width: "100%", height: `calc(100dvh - ${offset}px)`, border: 0 }}
    />
  );
}
